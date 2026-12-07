from services.auth import exigir_acesso

exigir_acesso()  # nenhuma página funciona sem login Google + e-mail autorizado

import streamlit as st

from services import producao as svc
from services import produtos as prod_svc
from services import ui
from services.util import brl, hoje, janela_30d

ui.cabecalho("Produção", "Transforma insumos em produtos acabados, com o custo de cada lote", "🧁")

if msg := st.session_state.pop("flash", None):
    st.success(msg)

usuario = st.user.email

_ini, _fim, _pini, _pfim = janela_30d()

_hist = svc.listar_producoes()
_ok = _hist[_hist["status"] == "concluida"].copy()
_ok["quantidade"] = _ok["quantidade"].astype(float)
_ok["custo_total"] = _ok["custo_total"].astype(float)
_cur = ui.no_periodo(_ok, "data", _ini, _fim)
_ant = ui.no_periodo(_ok, "data", _pini, _pfim)
_un = _cur["quantidade"].sum()
ui.metricas([
    dict(rotulo="Lotes (30 dias)", valor=len(_cur), delta=ui.delta_pct(len(_cur), len(_ant))),
    dict(rotulo="Unidades produzidas", valor=f"{_un:.0f}",
         delta=ui.delta_pct(_un, _ant["quantidade"].sum())),
    dict(rotulo="Custo da produção", valor=brl(_cur["custo_total"].sum()), inverso=True,
         delta=ui.delta_pct(_cur["custo_total"].sum(), _ant["custo_total"].sum())),
    dict(rotulo="Custo médio por unidade", valor=brl(_cur["custo_total"].sum() / _un if _un else 0)),
])
st.write("")

aba_nova, aba_hist, aba_cancelar = st.tabs(
    ["🧁 Nova produção", "📋 Histórico", "↩️ Cancelar produção"]
)

# ---------- NOVA PRODUÇÃO ----------
with aba_nova:
    prods = prod_svc.listar_produtos()
    prods = prods[prods["ativo"]]

    if prods.empty:
        st.warning("Cadastre um produto (com receita) antes de registrar produções.")
    else:
        nomes = dict(zip(prods["id"], prods["nome"]))
        saldos = dict(zip(prods["id"], prods["saldo"]))

        c1, c2, c3 = st.columns([3, 1, 1])
        pid = int(
            c1.selectbox(
                "Produto",
                list(nomes.keys()),
                format_func=lambda i: nomes[i],
                key="producao_produto",
            )
        )
        qtd = int(
            c2.number_input(
                "Quantidade (un)", min_value=1, step=1, value=10, key="producao_qtd"
            )
        )
        data = c3.date_input(
            "Data da produção", value=hoje(), max_value=hoje(), key="producao_data"
        )
        st.caption(f"Estoque atual de {nomes[pid]}: {float(saldos[pid]):.0f} un")

        nec = svc.calcular_necessidade(pid, qtd)
        pode = False
        if nec.empty:
            st.warning(
                "Este produto não tem receita. Monte a receita em "
                "**Produtos e receitas** antes de produzir."
            )
        else:
            nec = nec.copy()
            for col in ["por_unidade", "necessario", "saldo"]:
                nec[col] = nec[col].astype(float)
            nec["falta"] = (nec["necessario"] - nec["saldo"]).clip(lower=0)
            nec["situacao"] = nec["falta"].apply(
                lambda f: "❌ Falta estoque" if f > 0 else "✅ OK"
            )
            st.subheader("Insumos necessários")
            st.dataframe(
                nec[["nome", "unidade", "necessario", "saldo", "situacao"]],
                hide_index=True,
                width="stretch",
                column_config={
                    "nome": "Insumo",
                    "unidade": "Unidade",
                    "necessario": st.column_config.NumberColumn("Necessário", format="%.3f"),
                    "saldo": st.column_config.NumberColumn("Em estoque", format="%.3f"),
                    "situacao": "Situação",
                },
            )
            pode = bool((nec["falta"] <= 0).all())
            if not pode:
                st.error(
                    "Estoque de insumos insuficiente. Registre uma compra em "
                    "**Compras** antes de produzir."
                )

        if st.button("Registrar produção", type="primary", disabled=not pode):
            try:
                producao_id, custo = svc.registrar_producao(pid, qtd, data, usuario)
                st.session_state["flash"] = (
                    f"Produção #{producao_id} registrada: {qtd} un de {nomes[pid]}. "
                    f"Custo do lote {brl(custo)} ({brl(custo / qtd)} por unidade)."
                )
                st.rerun()
            except ValueError as e:
                st.error(str(e))

# ---------- HISTÓRICO ----------
with aba_hist:
    hist = svc.listar_producoes()
    if hist.empty:
        st.info("Nenhuma produção registrada ainda.")
    else:
        vis = hist.copy()
        vis["custo_total"] = vis["custo_total"].astype(float)
        vis["custo_unitario"] = vis["custo_unitario"].astype(float)
        st.dataframe(
            vis[
                [
                    "id",
                    "data",
                    "produto",
                    "quantidade",
                    "custo_total",
                    "custo_unitario",
                    "status",
                    "usuario_email",
                ]
            ],
            hide_index=True,
            width="stretch",
            column_config={
                "id": "Nº",
                "data": "Data",
                "produto": "Produto",
                "quantidade": "Quantidade",
                "custo_total": st.column_config.NumberColumn("Custo do lote", format="R$ %.2f"),
                "custo_unitario": st.column_config.NumberColumn(
                    "Custo unitário", format="R$ %.2f"
                ),
                "status": "Situação",
                "usuario_email": "Registrada por",
            },
        )

        escolhida = int(
            st.selectbox(
                "Ver insumos consumidos",
                hist["id"].tolist(),
                format_func=lambda i: f"Produção #{i}",
                key="hist_producao",
            )
        )
        cons = svc.consumo_da_producao(escolhida).copy()
        cons["quantidade"] = cons["quantidade"].astype(float)
        st.dataframe(
            cons[["nome", "quantidade", "unidade"]],
            hide_index=True,
            width="stretch",
            column_config={
                "nome": "Insumo",
                "quantidade": st.column_config.NumberColumn("Consumido", format="%.3f"),
                "unidade": "Unidade",
            },
        )

# ---------- CANCELAR ----------
with aba_cancelar:
    hist = svc.listar_producoes()
    ativas = hist[hist["status"] == "concluida"] if not hist.empty else hist

    if ativas.empty:
        st.info("Não há produções para cancelar.")
    else:
        rotulos = {
            int(r["id"]): f"#{r['id']} · {r['data']} · {r['quantidade']} un de {r['produto']}"
            for _, r in ativas.iterrows()
        }
        alvo = int(
            st.selectbox(
                "Produção",
                list(rotulos.keys()),
                format_func=lambda i: rotulos[i],
                key="cancelar_producao",
            )
        )
        st.caption(
            "O cancelamento não apaga a produção: ela fica com status 'cancelada', "
            "os insumos voltam ao estoque e o lote sai do estoque de produtos."
        )
        confirmo = st.checkbox("Confirmo o cancelamento desta produção")
        if st.button("Cancelar produção", disabled=not confirmo):
            try:
                svc.cancelar_producao(alvo, usuario)
                st.session_state["flash"] = f"Produção #{alvo} cancelada e estoque estornado."
                st.rerun()
            except ValueError as e:
                st.error(str(e))