import pandas as pd
from sqlalchemy import text

from db.conexao import consultar, get_engine, registrar_log
from services.util import hoje


def listar_fornecedores():
    return consultar(
        "SELECT id, nome, telefone, ativo FROM fornecedores ORDER BY nome"
    )


def _nome_existe(nome: str, ignorar_id: int = -1) -> bool:
    df = consultar(
        "SELECT 1 FROM fornecedores WHERE lower(nome) = lower(:n) AND id <> :i",
        {"n": nome, "i": ignorar_id},
    )
    return not df.empty


def _limpar(valor: str | None) -> str | None:
    valor = (valor or "").strip()
    return valor or None


def criar_fornecedor(nome: str, telefone: str, usuario: str) -> int:
    nome = nome.strip()
    if not nome:
        raise ValueError("Informe o nome do fornecedor.")
    if _nome_existe(nome):
        raise ValueError(f"Já existe um fornecedor chamado '{nome}'.")

    with get_engine().begin() as conn:
        novo_id = conn.execute(
            text(
                "INSERT INTO fornecedores (nome, telefone) "
                "VALUES (:n, :t) RETURNING id"
            ),
            {"n": nome, "t": _limpar(telefone)},
        ).scalar()
        registrar_log(conn, usuario, "fornecedor_criado", f"id={novo_id} nome={nome}")
    return novo_id


def atualizar_fornecedor(
    fornecedor_id: int, nome: str, telefone: str, ativo: bool, usuario: str
):
    nome = nome.strip()
    if not nome:
        raise ValueError("Informe o nome do fornecedor.")
    if _nome_existe(nome, ignorar_id=fornecedor_id):
        raise ValueError(f"Já existe outro fornecedor chamado '{nome}'.")

    # Regra: não inativar fornecedor com contas a pagar em aberto
    if not ativo:
        abertas = consultar(
            """
            SELECT COUNT(*) AS n
            FROM contas_pagar cp
            JOIN compras c ON c.id = cp.compra_id
            WHERE c.fornecedor_id = :i AND cp.status = 'aberta'
            """,
            {"i": fornecedor_id},
        ).iloc[0]["n"]
        if int(abertas) > 0:
            raise ValueError(
                "Não é possível inativar um fornecedor com contas a pagar em aberto."
            )

    with get_engine().begin() as conn:
        conn.execute(
            text(
                "UPDATE fornecedores SET nome=:n, telefone=:t, ativo=:a WHERE id=:i"
            ),
            {"n": nome, "t": _limpar(telefone), "a": ativo, "i": fornecedor_id},
        )
        registrar_log(
            conn, usuario, "fornecedor_atualizado", f"id={fornecedor_id} nome={nome}"
        )


def listar_fornecedores_detalhado() -> pd.DataFrame:
    """Fornecedores com histórico de compras e situação das contas a pagar."""
    df = consultar(
        """
        SELECT f.id, f.nome, f.telefone, f.ativo,
               COUNT(c.id) FILTER (WHERE c.status = 'recebida') AS compras,
               COALESCE(SUM(c.total) FILTER (WHERE c.status = 'recebida'), 0) AS total_comprado,
               MAX(c.data_compra) FILTER (WHERE c.status = 'recebida') AS ultima_compra,
               COALESCE((SELECT SUM(cp.valor) FROM contas_pagar cp
                           JOIN compras c2 ON c2.id = cp.compra_id
                          WHERE c2.fornecedor_id = f.id AND cp.status = 'aberta'), 0) AS a_pagar,
               COALESCE((SELECT SUM(cp.valor) FROM contas_pagar cp
                           JOIN compras c2 ON c2.id = cp.compra_id
                          WHERE c2.fornecedor_id = f.id AND cp.status = 'aberta'
                            AND cp.vencimento < :hoje), 0) AS vencido
        FROM fornecedores f
        LEFT JOIN compras c ON c.fornecedor_id = f.id
        GROUP BY f.id
        ORDER BY f.nome
        """,
        {"hoje": hoje()},
    )
    for col in ["total_comprado", "a_pagar", "vencido"]:
        df[col] = df[col].astype(float)
    df["compras"] = df["compras"].astype(int)
    df["ultima_compra"] = pd.to_datetime(df["ultima_compra"]).dt.date
    return df


def ficha_fornecedor(fornecedor_id: int) -> dict:
    """Histórico de compras, insumos mais comprados e gasto mensal."""
    historico = consultar(
        """
        SELECT c.id, c.data_compra, c.total, c.status,
               cp.status AS status_pagamento, cp.vencimento
        FROM compras c LEFT JOIN contas_pagar cp ON cp.compra_id = c.id
        WHERE c.fornecedor_id = :f
        ORDER BY c.data_compra DESC, c.id DESC LIMIT 15
        """,
        {"f": fornecedor_id},
    )
    insumos = consultar(
        """
        SELECT i.nome, i.unidade, SUM(ci.quantidade) AS quantidade,
               SUM(ci.quantidade * ci.custo_unitario) AS valor
        FROM compra_itens ci
        JOIN compras c ON c.id = ci.compra_id
        JOIN insumos i ON i.id = ci.insumo_id
        WHERE c.fornecedor_id = :f AND c.status = 'recebida'
        GROUP BY i.nome, i.unidade ORDER BY valor DESC LIMIT 6
        """,
        {"f": fornecedor_id},
    )
    mensal = consultar(
        """
        SELECT date_trunc('month', data_compra::timestamp)::date AS mes, SUM(total) AS total
        FROM compras WHERE fornecedor_id = :f AND status = 'recebida'
        GROUP BY 1 ORDER BY 1
        """,
        {"f": fornecedor_id},
    )
    return {"historico": historico, "insumos": insumos, "mensal": mensal}