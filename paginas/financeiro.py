from services.auth import exigir_acesso

exigir_acesso()  # nenhuma página funciona sem login Google + e-mail autorizado

import streamlit as st

from services import financeiro as svc
from services import ui
from services.util import brl, hoje

ui.cabecalho("Financeiro", "Contas a pagar e a receber, fluxo de caixa e resultado do período", "🏦")

if msg := st.session_state.pop("flash", None):
    st.success(msg)

usuario = st.user.email

aba_resumo, aba_pagar, aba_receber, aba_fluxo = st.tabs(
    ["📈 Resumo", "💸 Contas a pagar", "💵 Contas a receber", "🌊 Fluxo de caixa"]
)


def situacao(r) -> str:
    if r["status"] == "aberta":
        return "⚠️ Atrasada" if r["vencimento"] < hoje() else "Em aberto"
    return {"paga": "✅ Paga", "cancelada": "Cancelada"}[r["status"]]


def filtrar(df, opcao: str):
    if opcao == "Em aberto":
        return df[df["status"] == "aberta"]
    if opcao == "Pagas":
        return df[df["status"] == "paga"]
    return df


# ---------- RESUMO ----------
with aba_resumo:
    c1, c2 = st.columns(2)
    ini = c1.date_input("De", value=hoje().replace(day=1), key="resumo_ini")
    fim = c2.date_input("Até", value=hoje(), key="resumo_fim")

    if ini > fim:
        st.error("A data inicial não pode ser depois da final.")
    else:
        r = svc.resumo(ini, fim)

        st.subheader("No período")
        m1, m2, m3, m4 = st.columns(4)
        m1.metric("Faturamento (vendas)", brl(r["faturamento"]))
        m2.metric("Compras", brl(r["compras"]))
        m3.metric("Recebido", brl(r["recebido"]))
        m4.metric("Pago", brl(r["pago"]))
        st.metric("Saldo de caixa do período (recebido − pago)", brl(r["recebido"] - r["pago"]))

        st.subheader("Situação atual")
        n1, n2 = st.columns(2)
        n1.metric("A receber (em aberto)", brl(r["a_receber"]))
        n2.metric("A pagar (em aberto)", brl(r["a_pagar"]))
        if r["receber_vencido"] > 0:
            st.warning(f"Há {brl(r['receber_vencido'])} a receber com vencimento atrasado.")
        if r["pagar_vencido"] > 0:
            st.warning(f"Há {brl(r['pagar_vencido'])} a pagar com vencimento atrasado.")
        st.caption(
            "Faturamento e compras mostram o que foi vendido e comprado no período. "
            "Recebido e pago mostram o dinheiro que realmente entrou e saiu."
        )

# ---------- CONTAS A PAGAR ----------
with aba_pagar:
    contas = svc.listar_contas_pagar()
    if contas.empty:
        st.info("Nenhuma conta a pagar ainda. Elas são geradas automaticamente pelas compras.")
    else:
        c = contas.copy()
        c["valor"] = c["valor"].astype(float)
        c["situacao"] = c.apply(situacao, axis=1)
        abertas = c[c["status"] == "aberta"]

        m1, m2 = st.columns(2)
        m1.metric("Total em aberto", brl(abertas["valor"].sum()))
        m2.metric(
            "Vencido",
            brl(abertas.loc[abertas["situacao"] == "⚠️ Atrasada", "valor"].sum()),
        )

        filtro = st.radio(
            "Mostrar", ["Em aberto", "Pagas", "Todas"], horizontal=True, key="filtro_pagar"
        )
        vis = filtrar(c, filtro)
        st.dataframe(
            vis[["id", "compra_id", "fornecedor", "valor", "vencimento", "situacao", "pago_em"]],
            hide_index=True,
            width="stretch",
            column_config={
                "id": "Conta",
                "compra_id": "Compra",
                "fornecedor": "Fornecedor",
                "valor": st.column_config.NumberColumn("Valor", format="R$ %.2f"),
                "vencimento": "Vencimento",
                "situacao": "Situação",
                "pago_em": "Pago em",
            },
        )

        st.subheader("Registrar pagamento")
        if abertas.empty:
            st.info("Não há contas em aberto.")
        else:
            rotulos = {
                int(x["id"]): (
                    f"#{x['id']} · {x['fornecedor']} · {brl(x['valor'])} · "
                    f"vence {x['vencimento'].strftime('%d/%m/%Y')}"
                )
                for _, x in abertas.iterrows()
            }
            alvo = int(
                st.selectbox(
                    "Conta",
                    list(rotulos.keys()),
                    format_func=lambda i: rotulos[i],
                    key="pagar_conta",
                )
            )
            data_pg = st.date_input(
                "Data do pagamento", value=hoje(), max_value=hoje(), key="pagar_data"
            )
            if st.button("Confirmar pagamento", type="primary"):
                try:
                    svc.pagar_conta(alvo, data_pg, usuario)
                    st.session_state["flash"] = f"Conta a pagar #{alvo} paga."
                    st.rerun()
                except ValueError as e:
                    st.error(str(e))

# ---------- CONTAS A RECEBER ----------
with aba_receber:
    contas = svc.listar_contas_receber()
    if contas.empty:
        st.info("Nenhuma conta a receber ainda. Elas são geradas automaticamente pelas vendas.")
    else:
        c = contas.copy()
        c["valor"] = c["valor"].astype(float)
        c["situacao"] = c.apply(situacao, axis=1)
        abertas = c[c["status"] == "aberta"]

        m1, m2 = st.columns(2)
        m1.metric("Total em aberto", brl(abertas["valor"].sum()))
        m2.metric(
            "Vencido",
            brl(abertas.loc[abertas["situacao"] == "⚠️ Atrasada", "valor"].sum()),
        )

        filtro = st.radio(
            "Mostrar", ["Em aberto", "Pagas", "Todas"], horizontal=True, key="filtro_receber"
        )
        vis = filtrar(c, filtro)
        st.dataframe(
            vis[["id", "venda_id", "cliente", "valor", "vencimento", "situacao", "recebido_em"]],
            hide_index=True,
            width="stretch",
            column_config={
                "id": "Conta",
                "venda_id": "Venda",
                "cliente": "Cliente",
                "valor": st.column_config.NumberColumn("Valor", format="R$ %.2f"),
                "vencimento": "Vencimento",
                "situacao": "Situação",
                "recebido_em": "Recebido em",
            },
        )

        st.subheader("Registrar recebimento")
        if abertas.empty:
            st.info("Não há contas em aberto.")
        else:
            rotulos = {
                int(x["id"]): (
                    f"#{x['id']} · {x['cliente']} · {brl(x['valor'])} · "
                    f"vence {x['vencimento'].strftime('%d/%m/%Y')}"
                )
                for _, x in abertas.iterrows()
            }
            alvo = int(
                st.selectbox(
                    "Conta",
                    list(rotulos.keys()),
                    format_func=lambda i: rotulos[i],
                    key="receber_conta",
                )
            )
            data_rc = st.date_input(
                "Data do recebimento", value=hoje(), max_value=hoje(), key="receber_data"
            )
            if st.button("Confirmar recebimento", type="primary"):
                try:
                    svc.receber_conta(alvo, data_rc, usuario)
                    st.session_state["flash"] = f"Conta a receber #{alvo} recebida."
                    st.rerun()
                except ValueError as e:
                    st.error(str(e))

# ---------- FLUXO DE CAIXA ----------
with aba_fluxo:
    f1, f2, f3 = st.columns(3)
    ini = f1.date_input("De", value=hoje().replace(day=1), key="fluxo_ini")
    fim = f2.date_input("Até", value=hoje(), key="fluxo_fim")
    agrup = f3.radio("Agrupar por", ["Dia", "Mês"], horizontal=True, key="fluxo_agrup")

    if ini > fim:
        st.error("A data inicial não pode ser depois da final.")
    else:
        fluxo = svc.fluxo_caixa(ini, fim, "day" if agrup == "Dia" else "month")
        anterior = svc.saldo_anterior(ini)

        if fluxo.empty:
            st.info("Nenhuma movimentação de caixa no período.")
        else:
            fluxo = fluxo.copy()
            fluxo["saldo_acumulado"] = anterior + fluxo["saldo"].cumsum()

            k1, k2, k3, k4 = st.columns(4)
            k1.metric("Entradas", brl(fluxo["entradas"].sum()))
            k2.metric("Saídas", brl(fluxo["saidas"].sum()))
            k3.metric("Saldo do período", brl(fluxo["saldo"].sum()))
            k4.metric("Saldo acumulado", brl(fluxo["saldo_acumulado"].iloc[-1]))

            formato = "DD/MM/YYYY" if agrup == "Dia" else "MM/YYYY"
            st.dataframe(
                fluxo[["periodo", "entradas", "saidas", "saldo", "saldo_acumulado"]],
                hide_index=True,
                width="stretch",
                column_config={
                    "periodo": st.column_config.DateColumn("Período", format=formato),
                    "entradas": st.column_config.NumberColumn("Entradas", format="R$ %.2f"),
                    "saidas": st.column_config.NumberColumn("Saídas", format="R$ %.2f"),
                    "saldo": st.column_config.NumberColumn("Saldo", format="R$ %.2f"),
                    "saldo_acumulado": st.column_config.NumberColumn(
                        "Saldo acumulado", format="R$ %.2f"
                    ),
                },
            )

            graf = fluxo.set_index("periodo")
            st.caption("Entradas e saídas")
            st.bar_chart(graf[["entradas", "saidas"]], color=["#1E9E5A", "#FF2E93"])
            st.caption("Saldo acumulado")
            st.line_chart(graf[["saldo_acumulado"]], color="#C2188A")

    st.divider()
    st.subheader("Previsão: contas em aberto por mês de vencimento")
    prev = svc.projecao()
    if prev.empty:
        st.info("Não há contas em aberto.")
    else:
        prev = prev.copy()
        prev["saldo_previsto"] = prev["a_receber"] - prev["a_pagar"]
        st.dataframe(
            prev,
            hide_index=True,
            width="stretch",
            column_config={
                "mes": st.column_config.DateColumn("Mês", format="MM/YYYY"),
                "a_receber": st.column_config.NumberColumn("A receber", format="R$ %.2f"),
                "a_pagar": st.column_config.NumberColumn("A pagar", format="R$ %.2f"),
                "saldo_previsto": st.column_config.NumberColumn(
                    "Saldo previsto", format="R$ %.2f"
                ),
            },
        )
        st.bar_chart(prev.set_index("mes")[["a_receber", "a_pagar"]], color=["#1E9E5A", "#FF2E93"])