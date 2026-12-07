from datetime import date
from decimal import ROUND_HALF_UP, Decimal

import pandas as pd
from sqlalchemy import text

from db.conexao import consultar, get_engine, registrar_log
from services.util import hoje, momento

MILI = Decimal("0.001")

ORIGENS = {
    "compra": "Compra",
    "producao": "Produção",
    "venda": "Venda",
    "ajuste": "Ajuste de inventário",
    "perda": "Perda / desperdício",
}

# chave: (rótulo, origem gravada, tipo da movimentação)
LANCAMENTOS = {
    "entrada_inventario": ("Entrada por inventário / contagem", "ajuste", "entrada"),
    "saida_inventario": ("Saída por correção de inventário", "ajuste", "saida"),
    "perda": ("Perda ou desperdício", "perda", "saida"),
}

# tabelas fixas (nunca vêm da tela): evita montar SQL com texto do usuário
_ALVOS = {
    "insumo": ("insumos", "mov_estoque_insumos", "insumo_id", "v_estoque_insumos"),
    "produto": ("produtos", "mov_estoque_produtos", "produto_id", "v_estoque_produtos"),
}


# ---------------- saldos ----------------
def saldos_insumos() -> pd.DataFrame:
    """Saldo de cada insumo e valor estimado (saldo x último custo de compra)."""
    df = consultar(
        """
        WITH ultimo_custo AS (
            SELECT DISTINCT ON (ci.insumo_id) ci.insumo_id, ci.custo_unitario
            FROM compra_itens ci
            JOIN compras c ON c.id = ci.compra_id
            WHERE c.status = 'recebida'
            ORDER BY ci.insumo_id, c.created_at DESC, ci.id DESC
        )
        SELECT i.id, i.nome, i.unidade, i.estoque_minimo, i.ativo,
               COALESCE(v.saldo, 0) AS saldo,
               COALESCE(uc.custo_unitario, 0) AS ultimo_custo,
               COALESCE(v.saldo, 0) * COALESCE(uc.custo_unitario, 0) AS valor_estoque
        FROM insumos i
        LEFT JOIN v_estoque_insumos v ON v.id = i.id
        LEFT JOIN ultimo_custo uc ON uc.insumo_id = i.id
        ORDER BY i.nome
        """
    )
    for col in ["estoque_minimo", "saldo", "ultimo_custo", "valor_estoque"]:
        df[col] = df[col].astype(float)
    return df


# ---------------- movimentações ----------------
def movimentacoes(item_tipo: str, inicio: date, fim: date) -> pd.DataFrame:
    tabela_item, tabela_mov, coluna, _ = _ALVOS[item_tipo]
    unidade = "i.unidade" if item_tipo == "insumo" else "'un'::text"
    df = consultar(
        f"""
        SELECT m.id,
               (m.created_at AT TIME ZONE 'America/Recife') AS data_hora,
               i.nome AS item, {unidade} AS unidade, m.tipo, m.quantidade,
               m.origem, m.origem_id, m.motivo, m.usuario_email
        FROM {tabela_mov} m
        JOIN {tabela_item} i ON i.id = m.{coluna}
        WHERE (m.created_at AT TIME ZONE 'America/Recife')::date BETWEEN :ini AND :fim
        ORDER BY m.created_at DESC, m.id DESC
        LIMIT 2000
        """,
        {"ini": inicio, "fim": fim},
    )
    df["quantidade"] = df["quantidade"].astype(float)
    return df


# ---------------- ajustes e perdas ----------------
def registrar_ajuste(
    item_tipo: str,
    item_id: int,
    lancamento: str,
    quantidade: float,
    motivo: str,
    data_mov: date,
    usuario: str,
):
    """Lançamento manual de inventário ou perda, sempre com motivo."""
    if item_tipo not in _ALVOS:
        raise ValueError("Tipo de item inválido.")
    if lancamento not in LANCAMENTOS:
        raise ValueError("Tipo de lançamento inválido.")

    motivo = (motivo or "").strip()
    if len(motivo) < 3:
        raise ValueError("Informe o motivo do lançamento.")
    if data_mov > hoje():
        raise ValueError("A data do lançamento não pode ser futura.")

    _, origem, tipo = LANCAMENTOS[lancamento]
    tabela_item, tabela_mov, coluna, view = _ALVOS[item_tipo]

    if item_tipo == "insumo":
        qtd = Decimal(str(quantidade)).quantize(MILI, ROUND_HALF_UP)
    else:
        if float(quantidade) != int(quantidade):
            raise ValueError("Produtos são controlados em unidades inteiras.")
        qtd = Decimal(int(quantidade))
    if qtd <= 0:
        raise ValueError("A quantidade deve ser maior que zero.")

    item = consultar(
        f"SELECT nome, ativo FROM {tabela_item} WHERE id = :i", {"i": item_id}
    )
    if item.empty:
        raise ValueError("Item não encontrado.")
    # Regra: item inativo só pode ter saída (baixar o saldo para poder inativar)
    if tipo == "entrada" and not bool(item.iloc[0]["ativo"]):
        raise ValueError("Não é possível dar entrada em um item inativo.")

    ts = momento(data_mov)

    with get_engine().begin() as conn:
        if tipo == "saida":
            # trava a linha do item: evita duas saídas gastando o mesmo saldo
            conn.execute(
                text(f"SELECT id FROM {tabela_item} WHERE id = :i FOR UPDATE"),
                {"i": item_id},
            )
            saldo = Decimal(
                str(
                    conn.execute(
                        text(f"SELECT COALESCE(saldo, 0) FROM {view} WHERE id = :i"),
                        {"i": item_id},
                    ).scalar()
                )
            )
            if saldo < qtd:
                raise ValueError(
                    f"Saldo insuficiente: há {saldo} em estoque e a saída é de {qtd}."
                )

        conn.execute(
            text(
                f"""
                INSERT INTO {tabela_mov}
                    ({coluna}, tipo, quantidade, origem, origem_id, motivo,
                     usuario_email, created_at)
                VALUES (:i, :t, :q, :o, NULL, :m, :u, COALESCE(:ts, now()))
                """
            ),
            {"i": item_id, "t": tipo, "q": qtd, "o": origem, "m": motivo, "u": usuario, "ts": ts},
        )
        registrar_log(
            conn,
            usuario,
            "ajuste_estoque",
            f"{item_tipo}={item_id} {lancamento} qtd={qtd} motivo={motivo}",
        )