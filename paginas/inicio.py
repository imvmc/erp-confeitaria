from services.auth import exigir_acesso

exigir_acesso()  # nenhuma página funciona sem login Google + e-mail autorizado

import plotly.graph_objects as go
import streamlit as st

from services import financeiro as fin_svc
from services import painel, ui
from services.util import brl, hoje, janela_30d

ini, fim, pini, pfim = janela_30d()

ui.cabecalho(
    "Painel geral",
    f"Últimos 30 dias ({ini:%d/%m} a {fim:%d/%m}) comparados aos 30 dias anteriores",
    "📊",
)

comp = painel.comparativo_vendas(ini, fim, pini, pfim)
caixa = fin_svc.resumo(ini, fim)
caixa_ant = fin_svc.resumo(pini, pfim)

ticket = comp["fat"] / comp["vendas"] if comp["vendas"] else 0.0
ticket_ant = comp["fat_ant"] / comp["vendas_ant"] if comp["vendas_ant"] else 0.0
saldo = caixa["recebido"] - caixa["pago"]
saldo_ant = caixa_ant["recebido"] - caixa_ant["pago"]

ui.metricas([
    dict(rotulo="Faturamento", valor=brl(comp["fat"]), delta=ui.delta_pct(comp["fat"], comp["fat_ant"]),
         ajuda="Soma das vendas concluídas no período."),
    dict(rotulo="Vendas realizadas", valor=f"{comp['vendas']:.0f}",
         delta=ui.delta_pct(comp["vendas"], comp["vendas_ant"])),
    dict(rotulo="Ticket médio", valor=brl(ticket), delta=ui.delta_pct(ticket, ticket_ant),
         ajuda="Faturamento dividido pelo número de vendas."),
    dict(rotulo="Saldo de caixa", valor=brl(saldo), delta=ui.delta_pct(saldo, saldo_ant),
         ajuda="Recebido menos pago no período."),
])
st.write("")
ui.metricas([
    dict(rotulo="A receber (em aberto)", valor=brl(caixa["a_receber"])),
    dict(rotulo="Vencido a receber", valor=brl(caixa["receber_vencido"]), inverso=True,
         ajuda="Contas de clientes com o prazo vencido."),
    dict(rotulo="A pagar (em aberto)", valor=brl(caixa["a_pagar"])),
    dict(rotulo="Vencido a pagar", valor=brl(caixa["pagar_vencido"]), inverso=True),
])

mensal = painel.faturamento_mensal(12)

if mensal.empty:
    st.write("")
    ui.vazio("Ainda não há vendas registradas. Comece por Compras, Produção e Vendas no menu.")
else:
    esq, dir_ = st.columns([2, 1])

    with esq:
        ui.secao("Faturamento e compras", "últimos 12 meses")
        rotulos = [ui.rotulo_mes(d) for d in mensal["mes"]]
        fig = go.Figure()
        fig.add_bar(x=rotulos, y=mensal["faturamento"], name="Faturamento",
                    marker_color=ui.COR["primaria"], marker_cornerradius=6,
                    hovertemplate="%{x}<br>Faturamento: R$ %{y:,.2f}<extra></extra>")
        fig.add_scatter(x=rotulos, y=mensal["compras"], name="Compras", mode="lines+markers",
                        line=dict(color=ui.COR["cacau_claro"], width=3),
                        hovertemplate="%{x}<br>Compras: R$ %{y:,.2f}<extra></extra>")
        ui.grafico(ui.estilo_plotly(fig, 330, "R$ "))

    with dir_:
        ui.secao("Formas de pagamento", "30 dias")
        formas = painel.formas_pagamento(ini, fim)
        if formas.empty:
            ui.vazio("Sem vendas no período.")
        else:
            nomes = {"pix": "Pix", "dinheiro": "Dinheiro", "cartao": "Cartão", "fiado": "Fiado"}
            fig = go.Figure(go.Pie(
                labels=[nomes.get(f, f) for f in formas["forma_pagamento"]],
                values=formas["total"], hole=0.6, sort=False,
                marker=dict(colors=ui.PALETA, line=dict(color="#fff", width=2)),
                textinfo="percent",
                hovertemplate="%{label}<br>R$ %{value:,.2f}<extra></extra>",
            ))
            ui.estilo_plotly(fig, 330)
            fig.update_layout(legend=dict(orientation="h", yanchor="top", y=-0.02,
                                          xanchor="center", x=0.5))
            ui.grafico(fig)

    esq, dir_ = st.columns(2)
    with esq:
        ui.secao("Produtos mais vendidos", "últimos 30 dias")
        top = painel.top_produtos(ini, fim, 6)
        if top.empty:
            ui.vazio("Sem vendas no período.")
        else:
            top = top.sort_values("receita")
            fig = go.Figure(go.Bar(
                x=top["receita"], y=top["nome"], orientation="h",
                marker_color=ui.COR["primaria"], marker_cornerradius=6,
                text=[brl(v) for v in top["receita"]], textposition="outside", cliponaxis=False,
                customdata=top["unidades"],
                hovertemplate="%{y}<br>R$ %{x:,.2f}<br>%{customdata:.0f} un<extra></extra>",
            ))
            fig.update_layout(showlegend=False)
            fig.update_xaxes(visible=False)
            ui.grafico(ui.estilo_plotly(fig, 320))

    with dir_:
        ui.secao("Pontos de atenção", "o que pede ação")
        pontos = painel.pontos_de_atencao()
        if not pontos:
            ui.alerta("Tudo em ordem", "Nenhum alerta de estoque, receita, preço ou contas vencidas.", "ok")
        for p in pontos[:6]:
            ui.alerta(p["titulo"], p["detalhe"], p["gravidade"])

atividade = painel.atividade_recente(8)
if not atividade.empty:
    ui.secao("Atividade recente", "ações registradas no sistema")
    st.dataframe(
        atividade[["quando", "evento", "usuario_email", "detalhe"]],
        hide_index=True,
        width="stretch",
        column_config={
            "quando": st.column_config.DatetimeColumn("Quando", format="DD/MM/YYYY HH:mm"),
            "evento": "Evento",
            "usuario_email": "Usuário",
            "detalhe": "Detalhe",
        },
    )