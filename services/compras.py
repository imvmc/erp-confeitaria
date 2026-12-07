from datetime import date, datetime, time
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import text

from db.conexao import consultar, get_engine, registrar_log
from services.util import hoje

CENT = Decimal("0.01")
MILI = Decimal("0.001")


def _momento(data: date):
    """None = agora (now() do banco). Data passada = meio-dia daquele dia.

    Permite lançar compras retroativas (ex.: para formar histórico), mas o
    log_operacoes sempre guarda o momento real do registro.
    """
    if data == hoje():
        return None
    return datetime.combine(data, time(12, 0))


# ---------------- consultas ----------------
def listar_compras():
    return consultar(
        """
        SELECT c.id, c.data_compra, f.nome AS fornecedor, c.total, c.status,
               cp.vencimento, cp.status AS status_pagamento, c.usuario_email
        FROM compras c
        JOIN fornecedores f ON f.id = c.fornecedor_id
        LEFT JOIN contas_pagar cp ON cp.compra_id = c.id
        ORDER BY c.data_compra DESC, c.id DESC
        """
    )


def itens_da_compra(compra_id: int):
    return consultar(
        """
        SELECT ci.insumo_id, i.nome, i.unidade, ci.quantidade, ci.custo_unitario,
               ROUND(ci.quantidade * ci.custo_unitario, 2) AS subtotal
        FROM compra_itens ci
        JOIN insumos i ON i.id = ci.insumo_id
        WHERE ci.compra_id = :c
        ORDER BY i.nome
        """,
        {"c": compra_id},
    )


# ---------------- registrar ----------------
def registrar_compra(
    fornecedor_id: int,
    data_compra: date,
    vencimento: date,
    itens: list[tuple[int, float, float]],
    usuario: str,
):
    """itens = [(insumo_id, quantidade, custo_unitario), ...]. Retorna (id, total)."""
    # ---- regras de negócio ----
    if not itens:
        raise ValueError("Adicione ao menos um item à compra.")
    if data_compra > hoje():
        raise ValueError("A data da compra não pode ser futura.")
    if vencimento < data_compra:
        raise ValueError("O vencimento não pode ser anterior à data da compra.")

    forn = consultar(
        "SELECT ativo FROM fornecedores WHERE id = :i", {"i": fornecedor_id}
    )
    if forn.empty or not bool(forn.iloc[0]["ativo"]):
        raise ValueError("Fornecedor inválido ou inativo.")

    ids = [int(i[0]) for i in itens]
    if len(set(ids)) != len(ids):
        raise ValueError("Há insumos repetidos na compra.")

    linhas = []
    total = Decimal("0")
    for insumo_id, qtd, custo in itens:
        qtd = Decimal(str(qtd)).quantize(MILI, ROUND_HALF_UP)
        custo = Decimal(str(custo)).quantize(CENT, ROUND_HALF_UP)
        if qtd <= 0:
            raise ValueError("A quantidade de cada item deve ser maior que zero.")
        if custo <= 0:
            raise ValueError("O custo unitário de cada item deve ser maior que zero.")

        ins = consultar(
            "SELECT nome, ativo FROM insumos WHERE id = :i", {"i": int(insumo_id)}
        )
        if ins.empty or not bool(ins.iloc[0]["ativo"]):
            raise ValueError("A compra contém um insumo inválido ou inativo.")

        total += (qtd * custo).quantize(CENT, ROUND_HALF_UP)
        linhas.append((int(insumo_id), qtd, custo))

    ts = _momento(data_compra)

    # ---- uma única transação: ou grava tudo, ou nada ----
    with get_engine().begin() as conn:
        compra_id = conn.execute(
            text(
                """
                INSERT INTO compras
                    (fornecedor_id, data_compra, total, status, usuario_email, created_at)
                VALUES (:f, :d, :t, 'recebida', :u, COALESCE(:ts, now()))
                RETURNING id
                """
            ),
            {"f": fornecedor_id, "d": data_compra, "t": total, "u": usuario, "ts": ts},
        ).scalar()

        for insumo_id, qtd, custo in linhas:
            conn.execute(
                text(
                    "INSERT INTO compra_itens (compra_id, insumo_id, quantidade, custo_unitario) "
                    "VALUES (:c, :i, :q, :k)"
                ),
                {"c": compra_id, "i": insumo_id, "q": qtd, "k": custo},
            )
            # Integração com ESTOQUE: entrada do insumo
            conn.execute(
                text(
                    """
                    INSERT INTO mov_estoque_insumos
                        (insumo_id, tipo, quantidade, origem, origem_id,
                         usuario_email, created_at)
                    VALUES (:i, 'entrada', :q, 'compra', :c, :u, COALESCE(:ts, now()))
                    """
                ),
                {"i": insumo_id, "q": qtd, "c": compra_id, "u": usuario, "ts": ts},
            )

        # Integração com FINANCEIRO: conta a pagar
        conn.execute(
            text(
                """
                INSERT INTO contas_pagar (compra_id, valor, vencimento, created_at)
                VALUES (:c, :v, :venc, COALESCE(:ts, now()))
                """
            ),
            {"c": compra_id, "v": total, "venc": vencimento, "ts": ts},
        )

        registrar_log(
            conn,
            usuario,
            "compra_registrada",
            f"compra={compra_id} fornecedor={fornecedor_id} total={total} data={data_compra}",
        )

    return compra_id, total


# ---------------- cancelar ----------------
def cancelar_compra(compra_id: int, usuario: str):
    compra = consultar(
        "SELECT status FROM compras WHERE id = :c", {"c": compra_id}
    )
    if compra.empty:
        raise ValueError("Compra não encontrada.")
    if compra.iloc[0]["status"] != "recebida":
        raise ValueError("Essa compra já está cancelada.")

    conta = consultar(
        "SELECT status FROM contas_pagar WHERE compra_id = :c", {"c": compra_id}
    )
    if not conta.empty and conta.iloc[0]["status"] == "paga":
        raise ValueError(
            "Não é possível cancelar uma compra cuja conta a pagar já foi paga."
        )

    itens = itens_da_compra(compra_id)

    # Regra: só estorna se o insumo ainda estiver em estoque
    for _, it in itens.iterrows():
        saldo = consultar(
            "SELECT saldo FROM v_estoque_insumos WHERE id = :i",
            {"i": int(it["insumo_id"])},
        ).iloc[0]["saldo"]
        if Decimal(str(saldo)) < Decimal(str(it["quantidade"])):
            raise ValueError(
                f"Não é possível cancelar: o insumo '{it['nome']}' já foi "
                "consumido e não há saldo para estornar a entrada."
            )

    with get_engine().begin() as conn:
        conn.execute(
            text("UPDATE compras SET status = 'cancelada' WHERE id = :c"),
            {"c": compra_id},
        )
        conn.execute(
            text("UPDATE contas_pagar SET status = 'cancelada' WHERE compra_id = :c"),
            {"c": compra_id},
        )
        for _, it in itens.iterrows():
            # movimentação INVERSA (o histórico original é preservado)
            conn.execute(
                text(
                    """
                    INSERT INTO mov_estoque_insumos
                        (insumo_id, tipo, quantidade, origem, origem_id, usuario_email)
                    VALUES (:i, 'saida', :q, 'compra', :c, :u)
                    """
                ),
                {
                    "i": int(it["insumo_id"]),
                    "q": Decimal(str(it["quantidade"])),
                    "c": compra_id,
                    "u": usuario,
                },
            )
        registrar_log(conn, usuario, "compra_cancelada", f"compra={compra_id}")