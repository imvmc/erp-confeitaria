"""Consultas do painel geral (tela Início)."""
from datetime import timedelta

import pandas as pd

from db.conexao import consultar
from services.util import hoje

USUARIO_CARGA = "carga.dados@sistema"   # registros gerados pelo script de carga

ACOES = {
    "venda_registrada": ("💰", "Venda registrada"),
    "venda_cancelada": ("↩️", "Venda cancelada"),
    "compra_registrada": ("🛒", "Compra registrada"),
    "compra_cancelada": ("↩️", "Compra cancelada"),
    "producao_registrada": ("🧁", "Produção registrada"),
    "producao_cancelada": ("↩️", "Produção cancelada"),
    "ajuste_estoque": ("📦", "Ajuste de estoque"),
    "conta_paga": ("🏦", "Conta paga"),
    "conta_recebida": ("🏦", "Conta recebida"),
    "insumo_criado": ("🥚", "Insumo cadastrado"),
    "insumo_atualizado": ("🥚", "Insumo atualizado"),
    "produto_criado": ("🎂", "Produto cadastrado"),
    "produto_atualizado": ("🎂", "Produto atualizado"),
    "receita_atualizada": ("📝", "Receita atualizada"),
    "receita_item_removido": ("📝", "Item de receita removido"),
    "cliente_criado": ("🧑", "Cliente cadastrado"),
    "cliente_atualizado": ("🧑", "Cliente atualizado"),
    "fornecedor_criado": ("🚚", "Fornecedor cadastrado"),
    "fornecedor_atualizado": ("🚚", "Fornecedor atualizado"),
}


def comparativo_vendas(ini, fim, pini, pfim) -> dict:
    df = consultar(
        """
        SELECT COALESCE(SUM(total) FILTER (WHERE data_venda BETWEEN :ini AND :fim), 0) AS fat,
               COALESCE(SUM(total) FILTER (WHERE data_venda BETWEEN :pini AND :pfim), 0) AS fat_ant,
               COUNT(*) FILTER (WHERE data_venda BETWEEN :ini AND :fim) AS vendas,
               COUNT(*) FILTER (WHERE data_venda BETWEEN :pini AND :pfim) AS vendas_ant
        FROM vendas WHERE status = 'concluida'
        """,
        {"ini": ini, "fim": fim, "pini": pini, "pfim": pfim},
    )
    return {k: float(v) for k, v in df.iloc[0].items()}


def faturamento_mensal(meses: int = 12) -> pd.DataFrame:
    """Faturamento (vendas) e compras por mês, nos últimos `meses` meses."""
    ini = hoje().replace(day=1)
    for _ in range(meses - 1):
        ini = (ini - timedelta(days=1)).replace(day=1)
    df = consultar(
        """
        WITH v AS (
            SELECT date_trunc('month', data_venda::timestamp)::date AS mes,
                   SUM(total) AS faturamento, COUNT(*) AS vendas
            FROM vendas WHERE status = 'concluida' AND data_venda >= :ini GROUP BY 1
        ), c AS (
            SELECT date_trunc('month', data_compra::timestamp)::date AS mes,
                   SUM(total) AS compras
            FROM compras WHERE status = 'recebida' AND data_compra >= :ini GROUP BY 1
        )
        SELECT COALESCE(v.mes, c.mes) AS mes,
               COALESCE(v.faturamento, 0) AS faturamento,
               COALESCE(v.vendas, 0) AS vendas,
               COALESCE(c.compras, 0) AS compras
        FROM v FULL OUTER JOIN c ON c.mes = v.mes
        ORDER BY 1
        """,
        {"ini": ini},
    )
    for col in ["faturamento", "vendas", "compras"]:
        df[col] = df[col].astype(float)
    df["mes"] = pd.to_datetime(df["mes"]).dt.date
    return df


def top_produtos(ini, fim, limite: int = 6) -> pd.DataFrame:
    df = consultar(
        """
        SELECT p.nome, SUM(vi.quantidade) AS unidades,
               SUM(vi.quantidade * vi.preco_unitario) AS receita
        FROM venda_itens vi
        JOIN vendas v ON v.id = vi.venda_id
        JOIN produtos p ON p.id = vi.produto_id
        WHERE v.status = 'concluida' AND v.data_venda BETWEEN :ini AND :fim
        GROUP BY p.nome
        ORDER BY receita DESC
        LIMIT :n
        """,
        {"ini": ini, "fim": fim, "n": limite},
    )
    for col in ["unidades", "receita"]:
        df[col] = df[col].astype(float)
    return df


def formas_pagamento(ini, fim) -> pd.DataFrame:
    df = consultar(
        """
        SELECT forma_pagamento, SUM(total) AS total, COUNT(*) AS vendas
        FROM vendas
        WHERE status = 'concluida' AND data_venda BETWEEN :ini AND :fim
        GROUP BY forma_pagamento ORDER BY total DESC
        """,
        {"ini": ini, "fim": fim},
    )
    df["total"] = df["total"].astype(float)
    return df


def atividade_recente(n: int = 8) -> pd.DataFrame:
    """Últimas ações registradas por pessoas (exclui o script de carga)."""
    df = consultar(
        """
        SELECT (created_at AT TIME ZONE 'America/Recife') AS quando,
               usuario_email, acao, detalhe
        FROM log_operacoes
        WHERE usuario_email <> :u AND acao NOT LIKE 'carga%'
        ORDER BY id DESC
        LIMIT :n
        """,
        {"u": USUARIO_CARGA, "n": n},
    )
    if not df.empty:
        df["evento"] = df["acao"].map(
            lambda a: " ".join(ACOES.get(a, ("•", a.replace("_", " ").capitalize())))
        )
    return df


def pontos_de_atencao() -> list[dict]:
    """Itens que pedem ação: estoque, contas vencidas, produtos sem receita etc."""
    from services import produtos as prod_svc

    itens = []

    ins = consultar(
        """
        SELECT i.nome, i.unidade, COALESCE(v.saldo, 0) AS saldo, i.estoque_minimo
        FROM insumos i LEFT JOIN v_estoque_insumos v ON v.id = i.id
        WHERE i.ativo AND COALESCE(v.saldo, 0) < i.estoque_minimo
        ORDER BY COALESCE(v.saldo, 0) / NULLIF(i.estoque_minimo, 0) NULLS LAST
        """
    )
    if not ins.empty:
        nomes = ", ".join(
            f"{r.nome} ({float(r.saldo):g} {r.unidade})" for r in ins.head(3).itertuples()
        )
        zerado = bool((ins["saldo"].astype(float) <= 0).any())
        itens.append(dict(
            gravidade="alta" if zerado else "media",
            titulo=f"{len(ins)} insumo(s) abaixo do estoque mínimo",
            detalhe=nomes + ("…" if len(ins) > 3 else ""),
        ))

    prod = prod_svc.listar_produtos()
    ativos = prod[prod["ativo"]].copy()
    if not ativos.empty:
        for col in ["preco_venda", "custo_unitario", "saldo"]:
            ativos[col] = ativos[col].astype(float)
        sem_receita = ativos[ativos["n_insumos"].astype(int) == 0]
        if not sem_receita.empty:
            itens.append(dict(
                gravidade="media",
                titulo=f"{len(sem_receita)} produto(s) sem receita",
                detalhe=", ".join(sem_receita["nome"].head(4)) + " — não podem ser produzidos.",
            ))
        prejuizo = ativos[(ativos["custo_unitario"] > 0)
                          & (ativos["preco_venda"] < ativos["custo_unitario"])]
        if not prejuizo.empty:
            itens.append(dict(
                gravidade="alta",
                titulo=f"{len(prejuizo)} produto(s) com preço abaixo do custo",
                detalhe=", ".join(prejuizo["nome"].head(4)),
            ))
        com_custo = ativos[ativos["custo_unitario"] > 0].copy()
        com_custo["margem"] = (com_custo["preco_venda"] - com_custo["custo_unitario"]) \
            / com_custo["preco_venda"] * 100
        baixa = com_custo[(com_custo["margem"] >= 0) & (com_custo["margem"] < 40)]
        if not baixa.empty:
            itens.append(dict(
                gravidade="baixa",
                titulo=f"{len(baixa)} produto(s) com margem abaixo de 40%",
                detalhe=", ".join(f"{r.nome} ({r.margem:.0f}%)" for r in baixa.head(3).itertuples()),
            ))
        abaixo = ativos[(ativos["saldo"] < ativos["estoque_minimo"].astype(float))
                        & (ativos["n_insumos"].astype(int) > 0)]
        if not abaixo.empty:
            itens.append(dict(
                gravidade="baixa",
                titulo=f"{len(abaixo)} produto(s) com estoque baixo",
                detalhe=", ".join(abaixo["nome"].head(4)) + " — hora de produzir.",
            ))

    hoje_ = hoje()
    for tabela, rotulo, verbo in [("contas_receber", "a receber", "cobrar"),
                                  ("contas_pagar", "a pagar", "pagar")]:
        v = consultar(
            f"""SELECT COUNT(*) AS n, COALESCE(SUM(valor), 0) AS total
                FROM {tabela} WHERE status = 'aberta' AND vencimento < :h""",
            {"h": hoje_},
        ).iloc[0]
        if int(v["n"]) > 0:
            from services.util import brl
            itens.append(dict(
                gravidade="alta",
                titulo=f"{int(v['n'])} conta(s) {rotulo} vencida(s)",
                detalhe=f"Total de {brl(v['total'])} para {verbo}.",
            ))

    ordem = {"alta": 0, "media": 1, "baixa": 2}
    return sorted(itens, key=lambda i: ordem[i["gravidade"]])
