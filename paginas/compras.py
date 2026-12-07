from services.auth import exigir_acesso

exigir_acesso()  # nenhuma página funciona sem login Google + e-mail autorizado

from datetime import timedelta

import pandas as pd
import streamlit as st

from services import compras as svc
from services import fornecedores as forn_svc
from services import insumos as ins_svc
from services import ui
from services.util import brl, hoje, janela_30d

ui.cabecalho("Compras", "Entrada de insumos no estoque e geração das contas a pagar", "🛒")

if msg := st.session_state.pop("flash", None):
    st.success(msg)

usuario = st.user.email

_ini, _fim, _pini, _pfim = janela_30d()

_hist = svc.listar_compras()
_ok = _hist[_hist["status"] == "recebida"].copy()
_ok["total"] = _ok["total"].astype(float)
_cur = ui.no_periodo(_ok, "data_compra", _ini, _fim)
_ant = ui.no_periodo(_ok, "data_compra", _pini, _pfim)
_abertas = _hist[_hist["status_pagamento"] == "aberta"]
ui.metricas([
    dict(rotulo="Compras (30 dias)", valor=len(_cur), delta=ui.delta_pct(len(_cur), len(_ant))),
    dict(rotulo="Valor comprado (30 dias)", valor=brl(_cur["total"].sum()),
         delta=ui.delta_pct(_cur["total"].sum(), _ant["total"].sum()), inverso=True),
    dict(rotulo="Valor médio por compra", valor=brl(_cur["total"].mean() if len(_cur) else 0)),
    dict(rotulo="A pagar (em aberto)", valor=brl(_abertas["total"].astype(float).sum())),
])
st.write("")

aba_nova, aba_hist, aba_cancelar = st.tabs(
    ["🛒 Nova compra", "📋 Histórico", "↩️ Cancelar compra"]
)

# ---------- NOVA COMPRA ----------
with aba_nova:
    forn = forn_svc.listar_fornecedores()
    forn = forn[forn["ativo"]]
    ins = ins_svc.listar_insumos()
    ins = ins[ins["ativo"]]

    if forn.empty or ins.empty:
        st.warning(
            "Cadastre ao menos um fornecedor e um insumo antes de registrar compras."
        )
    else:
        nomes_f = dict(zip(forn["id"], forn["nome"]))
        c1, c2, c3 = st.columns(3)
        fornecedor_id = int(
            c1.selectbox(
                "Fornecedor",
                list(nomes_f.keys()),
                format_func=lambda i: nomes_f[i],
                key="compra_fornecedor",
            )
        )
        data_compra = c2.date_input(
            "Data da compra", value=hoje(), max_value=hoje(), key="compra_data"
        )
        vencimento = c3.date_input(
            "Vencimento do pagamento",
            value=hoje() + timedelta(days=15),
            key="compra_vencimento",
        )

        carrinho = st.session_state.setdefault("carrinho_compra", [])

        st.subheader("Itens da compra")
        n_ins = dict(zip(ins["id"], ins["nome"]))
        u_ins = dict(zip(ins["id"], ins["unidade"]))

        with st.form("form_item_compra", clear_on_submit=True):
            f1, f2, f3 = st.columns([3, 1, 1])
            ins_id = f1.selectbox(
                "Insumo",
                list(n_ins.keys()),
                format_func=lambda i: f"{n_ins[i]} ({u_ins[i]})",
            )
            qtd = f2.number_input("Quantidade", min_value=0.0, step=0.5, format="%.3f")
            custo = f3.number_input(
                "Custo unitário (R$)", min_value=0.0, step=0.5, format="%.2f"
            )
            adicionar = st.form_submit_button("Adicionar item")

        if adicionar:
            if qtd <= 0 or custo <= 0:
                st.error("Informe quantidade e custo unitário maiores que zero.")
            elif any(i["insumo_id"] == int(ins_id) for i in carrinho):
                st.error(
                    "Esse insumo já está na compra. Remova o item antes de lançá-lo de novo."
                )
            else:
                carrinho.append(
                    {
                        "insumo_id": int(ins_id),
                        "insumo": n_ins[ins_id],
                        "unidade": u_ins[ins_id],
                        "quantidade": float(qtd),
                        "custo": float(custo),
                    }
                )
                st.rerun()

        if not carrinho:
            st.info("Nenhum item adicionado ainda.")
        else:
            cart = pd.DataFrame(carrinho)
            cart["subtotal"] = cart["quantidade"] * cart["custo"]
            st.dataframe(
                cart[["insumo", "quantidade", "unidade", "custo", "subtotal"]],
                hide_index=True,
                width="stretch",
                column_config={
                    "insumo": "Insumo",
                    "quantidade": st.column_config.NumberColumn("Quantidade", format="%.3f"),
                    "unidade": "Unidade",
                    "custo": st.column_config.NumberColumn("Custo unitário", format="R$ %.2f"),
                    "subtotal": st.column_config.NumberColumn("Subtotal", format="R$ %.2f"),
                },
            )
            st.metric("Total da compra", brl(cart["subtotal"].sum()))

            b1, b2, b3 = st.columns(3)
            if b1.button("Remover último item"):
                carrinho.pop()
                st.rerun()
            if b2.button("Limpar itens"):
                st.session_state["carrinho_compra"] = []
                st.rerun()
            if b3.button("Registrar compra", type="primary"):
                try:
                    compra_id, total = svc.registrar_compra(
                        fornecedor_id,
                        data_compra,
                        vencimento,
                        [(i["insumo_id"], i["quantidade"], i["custo"]) for i in carrinho],
                        usuario,
                    )
                    st.session_state["carrinho_compra"] = []
                    st.session_state["flash"] = (
                        f"Compra #{compra_id} registrada ({brl(total)}). "
                        "Estoque atualizado e conta a pagar gerada."
                    )
                    st.rerun()
                except ValueError as e:
                    st.error(str(e))

# ---------- HISTÓRICO ----------
with aba_hist:
    hist = svc.listar_compras()
    if hist.empty:
        st.info("Nenhuma compra registrada ainda.")
    else:
        vis = hist.copy()
        vis["total"] = vis["total"].astype(float)
        st.dataframe(
            vis[
                [
                    "id",
                    "data_compra",
                    "fornecedor",
                    "total",
                    "status",
                    "vencimento",
                    "status_pagamento",
                    "usuario_email",
                ]
            ],
            hide_index=True,
            width="stretch",
            column_config={
                "id": "Nº",
                "data_compra": "Data",
                "fornecedor": "Fornecedor",
                "total": st.column_config.NumberColumn("Total", format="R$ %.2f"),
                "status": "Compra",
                "vencimento": "Vencimento",
                "status_pagamento": "Pagamento",
                "usuario_email": "Registrada por",
            },
        )

        ids = hist["id"].tolist()
        escolhida = int(
            st.selectbox(
                "Ver itens da compra",
                ids,
                format_func=lambda i: f"Compra #{i}",
                key="hist_compra",
            )
        )
        itens = svc.itens_da_compra(escolhida).copy()
        for col in ["quantidade", "custo_unitario", "subtotal"]:
            itens[col] = itens[col].astype(float)
        st.dataframe(
            itens[["nome", "quantidade", "unidade", "custo_unitario", "subtotal"]],
            hide_index=True,
            width="stretch",
            column_config={
                "nome": "Insumo",
                "quantidade": st.column_config.NumberColumn("Quantidade", format="%.3f"),
                "unidade": "Unidade",
                "custo_unitario": st.column_config.NumberColumn(
                    "Custo unitário", format="R$ %.2f"
                ),
                "subtotal": st.column_config.NumberColumn("Subtotal", format="R$ %.2f"),
            },
        )

# ---------- CANCELAR ----------
with aba_cancelar:
    hist = svc.listar_compras()
    abertas = hist[hist["status"] == "recebida"] if not hist.empty else hist

    if abertas.empty:
        st.info("Não há compras para cancelar.")
    else:
        rotulos = {
            int(r["id"]): f"#{r['id']} · {r['data_compra']} · {r['fornecedor']} · {brl(r['total'])}"
            for _, r in abertas.iterrows()
        }
        alvo = int(
            st.selectbox(
                "Compra",
                list(rotulos.keys()),
                format_func=lambda i: rotulos[i],
                key="cancelar_compra",
            )
        )
        st.caption(
            "O cancelamento não apaga a compra: ela fica com status 'cancelada', "
            "a conta a pagar é cancelada e o estoque recebe a movimentação inversa."
        )
        confirmo = st.checkbox("Confirmo o cancelamento desta compra")
        if st.button("Cancelar compra", disabled=not confirmo):
            try:
                svc.cancelar_compra(alvo, usuario)
                st.session_state["flash"] = f"Compra #{alvo} cancelada e estoque estornado."
                st.rerun()
            except ValueError as e:
                st.error(str(e))