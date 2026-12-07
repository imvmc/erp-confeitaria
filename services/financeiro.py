from datetime import date, timedelta

import pandas as pd
from sqlalchemy import text

from db.conexao import consultar, get_engine, registrar_log
from services.util import hoje, momento


def _datas(df: pd.DataFrame, colunas: list[str]) -> pd.DataFrame:
    """Padroniza colunas de data como datetime.date."""
    for col in colunas:
        df[col] = pd.to_datetime(df[col]).dt.date
    return df


# ---------------- listagens ----------------
def listar_contas_pagar() -> pd.DataFrame:
    df = consultar(
        """
        SELECT cp.id, cp.compra_id, f.nome AS fornecedor, c.data_compra,
               cp.valor, cp.vencimento, cp.status,
               (cp.pago_em AT TIME ZONE 'America/Recife')::date AS pago_em
        FROM contas_pagar cp
        JOIN compras c ON c.id = cp.compra_id
        JOIN fornecedores f ON f.id = c.fornecedor_id
        ORDER BY cp.vencimento, cp.id
        """
    )
    return _datas(df, ["data_compra", "vencimento", "pago_em"])


def listar_contas_receber() -> pd.DataFrame:
    df = consultar(
        """
        SELECT cr.id, cr.venda_id, COALESCE(c.nome, 'Consumidor final') AS cliente,
               v.forma_pagamento, v.data_venda, cr.valor, cr.vencimento, cr.status,
               (cr.recebido_em AT TIME ZONE 'America/Recife')::date AS recebido_em
        FROM contas_receber cr
        JOIN vendas v ON v.id = cr.venda_id
        LEFT JOIN clientes c ON c.id = v.cliente_id
        ORDER BY cr.vencimento, cr.id
        """
    )
    return _datas(df, ["data_venda", "vencimento", "recebido_em"])


# ---------------- baixas ----------------
def pagar_conta(conta_id: int, data_pagamento: date, usuario: str):
    c = consultar(
        """
        SELECT cp.status, c.data_compra
        FROM contas_pagar cp JOIN compras c ON c.id = cp.compra_id
        WHERE cp.id = :i
        """,
        {"i": conta_id},
    )
    if c.empty:
        raise ValueError("Conta a pagar não encontrada.")
    c = c.iloc[0]
    if c["status"] == "paga":
        raise ValueError("Essa conta já foi paga.")
    if c["status"] == "cancelada":
        raise ValueError("Essa conta foi cancelada (compra cancelada).")
    if data_pagamento > hoje():
        raise ValueError("A data do pagamento não pode ser futura.")
    if data_pagamento < pd.to_datetime(c["data_compra"]).date():
        raise ValueError("A data do pagamento não pode ser anterior à data da compra.")

    ts = momento(data_pagamento)
    with get_engine().begin() as conn:
        res = conn.execute(
            text(
                "UPDATE contas_pagar SET status = 'paga', pago_em = COALESCE(:ts, now()) "
                "WHERE id = :i AND status = 'aberta'"
            ),
            {"ts": ts, "i": conta_id},
        )
        if res.rowcount != 1:
            raise ValueError("Essa conta não está mais em aberto.")
        registrar_log(
            conn, usuario, "conta_paga", f"conta_pagar={conta_id} data={data_pagamento}"
        )


def receber_conta(conta_id: int, data_recebimento: date, usuario: str):
    c = consultar(
        """
        SELECT cr.status, v.data_venda
        FROM contas_receber cr JOIN vendas v ON v.id = cr.venda_id
        WHERE cr.id = :i
        """,
        {"i": conta_id},
    )
    if c.empty:
        raise ValueError("Conta a receber não encontrada.")
    c = c.iloc[0]
    if c["status"] == "paga":
        raise ValueError("Essa conta já foi recebida.")
    if c["status"] == "cancelada":
        raise ValueError("Essa conta foi cancelada (venda cancelada).")
    if data_recebimento > hoje():
        raise ValueError("A data do recebimento não pode ser futura.")
    if data_recebimento < pd.to_datetime(c["data_venda"]).date():
        raise ValueError("A data do recebimento não pode ser anterior à data da venda.")

    ts = momento(data_recebimento)
    with get_engine().begin() as conn:
        res = conn.execute(
            text(
                "UPDATE contas_receber SET status = 'paga', recebido_em = COALESCE(:ts, now()) "
                "WHERE id = :i AND status = 'aberta'"
            ),
            {"ts": ts, "i": conta_id},
        )
        if res.rowcount != 1:
            raise ValueError("Essa conta não está mais em aberto.")
        registrar_log(
            conn, usuario, "conta_recebida", f"conta_receber={conta_id} data={data_recebimento}"
        )


# ---------------- fluxo de caixa ----------------
_MOVIMENTOS = """
    WITH mov AS (
        SELECT (recebido_em AT TIME ZONE 'America/Recife')::date AS dia,
               valor AS entrada, 0::numeric AS saida
        FROM contas_receber WHERE status = 'paga'
        UNION ALL
        SELECT (pago_em AT TIME ZONE 'America/Recife')::date AS dia,
               0::numeric AS entrada, valor AS saida
        FROM contas_pagar WHERE status = 'paga'
    )
"""


def fluxo_caixa(inicio: date, fim: date, agrupar: str) -> pd.DataFrame:
    """Entradas e saídas REALIZADAS (contas pagas/recebidas) no período."""
    unidade = "month" if agrupar == "month" else "day"
    df = consultar(
        _MOVIMENTOS
        + """
        SELECT date_trunc(:g, dia::timestamp)::date AS periodo,
               SUM(entrada) AS entradas, SUM(saida) AS saidas,
               SUM(entrada) - SUM(saida) AS saldo
        FROM mov
        WHERE dia BETWEEN :ini AND :fim
        GROUP BY 1
        ORDER BY 1
        """,
        {"g": unidade, "ini": inicio, "fim": fim},
    )
    for col in ["entradas", "saidas", "saldo"]:
        df[col] = df[col].astype(float)
    return _datas(df, ["periodo"])


def saldo_anterior(inicio: date) -> float:
    """Saldo de caixa acumulado até o dia anterior ao início do período."""
    df = consultar(
        _MOVIMENTOS
        + "SELECT COALESCE(SUM(entrada) - SUM(saida), 0) AS saldo FROM mov WHERE dia < :ini",
        {"ini": inicio},
    )
    return float(df.iloc[0]["saldo"])


def projecao() -> pd.DataFrame:
    """Contas em aberto agrupadas pelo mês de vencimento."""
    df = consultar(
        """
        SELECT date_trunc('month', vencimento::timestamp)::date AS mes,
               COALESCE(SUM(valor) FILTER (WHERE tipo = 'receber'), 0) AS a_receber,
               COALESCE(SUM(valor) FILTER (WHERE tipo = 'pagar'), 0) AS a_pagar
        FROM (
            SELECT vencimento, valor, 'receber'::text AS tipo
            FROM contas_receber WHERE status = 'aberta'
            UNION ALL
            SELECT vencimento, valor, 'pagar'::text AS tipo
            FROM contas_pagar WHERE status = 'aberta'
        ) t
        GROUP BY 1
        ORDER BY 1
        """
    )
    for col in ["a_receber", "a_pagar"]:
        df[col] = df[col].astype(float)
    return _datas(df, ["mes"])


# ---------------- resumo ----------------
def resumo(inicio: date, fim: date) -> dict:
    df = consultar(
        """
        SELECT
          COALESCE((SELECT SUM(total) FROM vendas
                     WHERE status = 'concluida'
                       AND data_venda BETWEEN :ini AND :fim), 0) AS faturamento,
          COALESCE((SELECT SUM(total) FROM compras
                     WHERE status = 'recebida'
                       AND data_compra BETWEEN :ini AND :fim), 0) AS compras,
          COALESCE((SELECT SUM(valor) FROM contas_receber
                     WHERE status = 'paga'
                       AND (recebido_em AT TIME ZONE 'America/Recife')::date
                           BETWEEN :ini AND :fim), 0) AS recebido,
          COALESCE((SELECT SUM(valor) FROM contas_pagar
                     WHERE status = 'paga'
                       AND (pago_em AT TIME ZONE 'America/Recife')::date
                           BETWEEN :ini AND :fim), 0) AS pago,
          COALESCE((SELECT SUM(valor) FROM contas_receber
                     WHERE status = 'aberta'), 0) AS a_receber,
          COALESCE((SELECT SUM(valor) FROM contas_pagar
                     WHERE status = 'aberta'), 0) AS a_pagar,
          COALESCE((SELECT SUM(valor) FROM contas_receber
                     WHERE status = 'aberta' AND vencimento < :hoje), 0) AS receber_vencido,
          COALESCE((SELECT SUM(valor) FROM contas_pagar
                     WHERE status = 'aberta' AND vencimento < :hoje), 0) AS pagar_vencido
        """,
        {"ini": inicio, "fim": fim, "hoje": hoje()},
    )
    return {k: float(v) for k, v in df.iloc[0].items()}