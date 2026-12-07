from services.auth import exigir_acesso

exigir_acesso()  # nenhuma página funciona sem login Google + e-mail autorizado

from datetime import timedelta

import pandas as pd
import streamlit as st

from services import clientes as cli_svc
from services import produtos as prod_svc
from services import vendas as svc
from services import ui
from services.util import brl, hoje, janela_30d

ui.cabecalho("Vendas", "Pedidos, pagamentos, comprovantes e o que está a receber", "💰")

if msg := st.session_state.pop("flash", None):
    st.success(msg)

usuario = st.user.email

_ini, _fim, _pini, _pfim = janela_30d()

_hist = svc.listar_vendas()
_ok = _hist[_hist["status"] == "concluida"].copy()
_ok["total"] = _ok["total"].astype(float)
_cur = ui.no_periodo(_ok, "data_venda", _ini, _fim)
_ant = ui.no_periodo(_ok, "data_venda", _pini, _pfim)
_fat = _cur["total"].sum()
_aberto = _hist[_hist["status_recebimento"] == "aberta"]["total"].astype(float).sum()
ui.metricas([
    dict(rotulo="Vendas (30 dias)", valor=len(_cur), delta=ui.delta_pct(len(_cur), len(_ant))),
    dict(rotulo="Faturamento (30 dias)", valor=brl(_fat), delta=ui.delta_pct(_fat, _ant["total"].sum())),
    dict(rotulo="Ticket médio", valor=brl(_fat / len(_cur) if len(_cur) else 0)),
    dict(rotulo="Fiado a receber", valor=brl(_aberto), ajuda="Vendas a prazo ainda não recebidas."),
])
st.write("")

aba_nova, aba_hist, aba_cancelar = st.tabs(
    ["💰 Nova venda", "🧾 Histórico e comprovante", "↩️ Cancelar venda"]
)

# ---------- NOVA VENDA ----------
with aba_nova:
    prods = prod_svc.listar_produtos()
    prods = prods[prods["ativo"]]
    clientes = cli_svc.listar_clientes()
    clientes = clientes[clientes["ativo"]]

    if prods.empty:
        st.warning("Cadastre produtos e produza antes de registrar vendas.")
    else:
        nomes_c = dict(zip(clientes["id"], clientes["nome"]))
        opcoes_c = [None] + list(nomes_c.keys())

        c1, c2, c3 = st.columns(3)
        cliente_id = c1.selectbox(
            "Cliente",
            opcoes_c,
            format_func=lambda i: "Consumidor final" if i is None else nomes_c[i],
            key="venda_cliente",
        )
        cliente_id = None if cliente_id is None else int(cliente_id)
        forma = c2.selectbox(
            "Forma de pagamento",
            list(svc.FORMAS.keys()),
            format_func=lambda f: svc.FORMAS[f],
            key="venda_forma",
        )
        data_venda = c3.date_input(
            "Data da venda", value=hoje(), max_value=hoje(), key="venda_data"
        )
        if forma == "fiado":
            vencimento = st.date_input(
                "Vencimento do pagamento",
                value=hoje() + timedelta(days=15),
                key="venda_vencimento",
            )
            if cliente_id is None:
                st.warning("Venda fiado exige um cliente cadastrado.")
        else:
            vencimento = data_venda

        carrinho = st.session_state.setdefault("carrinho_venda", [])

        st.subheader("Itens da venda")
        nomes_p = dict(zip(prods["id"], prods["nome"]))
        saldos = dict(zip(prods["id"], prods["saldo"]))
        precos = dict(zip(prods["id"], prods["preco_venda"]))

        pid = int(
            st.selectbox(
                "Produto",
                list(nomes_p.keys()),
                format_func=lambda i: f"{nomes_p[i]} (estoque: {float(saldos[i]):.0f})",
                key="venda_produto",
            )
        )

        with st.form("form_item_venda", clear_on_submit=True):
            f1, f2 = st.columns(2)
            qtd = f1.number_input("Quantidade", min_value=1, step=1, value=1)
            preco = f2.number_input(
                "Preço unitário (R$)",
                min_value=0.0,
                step=0.5,
                format="%.2f",
                value=float(precos[pid]),
                key=f"venda_preco_{pid}",
            )
            adicionar = st.form_submit_button("Adicionar item")

        if adicionar:
            if any(i["produto_id"] == pid for i in carrinho):
                st.error("Esse produto já está na venda. Remova o item antes de lançá-lo de novo.")
            elif int(qtd) > float(saldos[pid]):
                st.error(f"Estoque insuficiente: há {float(saldos[pid]):.0f} un de {nomes_p[pid]}.")
            else:
                carrinho.append(
                    {
                        "produto_id": pid,
                        "produto": nomes_p[pid],
                        "quantidade": int(qtd),
                        "preco": float(preco),
                    }
                )
                st.rerun()

        if not carrinho:
            st.info("Nenhum item adicionado ainda.")
        else:
            cart = pd.DataFrame(carrinho)
            cart["subtotal"] = cart["quantidade"] * cart["preco"]
            st.dataframe(
                cart[["produto", "quantidade", "preco", "subtotal"]],
                hide_index=True,
                width="stretch",
                column_config={
                    "produto": "Produto",
                    "quantidade": "Quantidade",
                    "preco": st.column_config.NumberColumn("Preço unitário", format="R$ %.2f"),
                    "subtotal": st.column_config.NumberColumn("Subtotal", format="R$ %.2f"),
                },
            )
            st.metric("Total da venda", brl(cart["subtotal"].sum()))

            b1, b2, b3 = st.columns(3)
            if b1.button("Remover último item"):
                carrinho.pop()
                st.rerun()
            if b2.button("Limpar itens"):
                st.session_state["carrinho_venda"] = []
                st.rerun()
            if b3.button("Registrar venda", type="primary"):
                try:
                    venda_id, total = svc.registrar_venda(
                        cliente_id,
                        data_venda,
                        forma,
                        vencimento,
                        [(i["produto_id"], i["quantidade"], i["preco"]) for i in carrinho],
                        usuario,
                    )
                    st.session_state["carrinho_venda"] = []
                    situacao = (
                        "Conta a receber aberta."
                        if forma == "fiado"
                        else "Pagamento registrado."
                    )
                    st.session_state["flash"] = (
                        f"Venda #{venda_id} registrada ({brl(total)}). "
                        f"Estoque atualizado. {situacao}"
                    )
                    st.rerun()
                except ValueError as e:
                    st.error(str(e))

# ---------- HISTÓRICO E COMPROVANTE ----------
with aba_hist:
    hist = svc.listar_vendas()
    if hist.empty:
        st.info("Nenhuma venda registrada ainda.")
    else:
        vis = hist.copy()
        vis["total"] = vis["total"].astype(float)
        vis["forma_pagamento"] = vis["forma_pagamento"].map(svc.FORMAS)
        st.dataframe(
            vis[
                [
                    "id",
                    "data_venda",
                    "cliente",
                    "forma_pagamento",
                    "total",
                    "status",
                    "status_recebimento",
                    "vencimento",
                    "usuario_email",
                ]
            ],
            hide_index=True,
            width="stretch",
            column_config={
                "id": "Nº",
                "data_venda": "Data",
                "cliente": "Cliente",
                "forma_pagamento": "Pagamento",
                "total": st.column_config.NumberColumn("Total", format="R$ %.2f"),
                "status": "Venda",
                "status_recebimento": "Recebimento",
                "vencimento": "Vencimento",
                "usuario_email": "Registrada por",
            },
        )

        escolhida = int(
            st.selectbox(
                "Comprovante da venda",
                hist["id"].tolist(),
                format_func=lambda i: f"Venda #{i}",
                key="hist_venda",
            )
        )
        texto = svc.comprovante_texto(escolhida)
        st.code(texto, language=None)
        st.download_button(
            "Baixar comprovante",
            data=texto,
            file_name=f"comprovante_venda_{escolhida}.txt",
            mime="text/plain",
        )

# ---------- CANCELAR ----------
with aba_cancelar:
    hist = svc.listar_vendas()
    ativas = hist[hist["status"] == "concluida"] if not hist.empty else hist

    if ativas.empty:
        st.info("Não há vendas para cancelar.")
    else:
        rotulos = {
            int(r["id"]): f"#{r['id']} · {r['data_venda']} · {r['cliente']} · {brl(r['total'])}"
            for _, r in ativas.iterrows()
        }
        alvo = int(
            st.selectbox(
                "Venda",
                list(rotulos.keys()),
                format_func=lambda i: rotulos[i],
                key="cancelar_venda",
            )
        )
        st.caption(
            "O cancelamento não apaga a venda: ela fica com status 'cancelada', "
            "a conta a receber é cancelada e os produtos voltam ao estoque."
        )
        confirmo = st.checkbox("Confirmo o cancelamento desta venda")
        if st.button("Cancelar venda", disabled=not confirmo):
            try:
                svc.cancelar_venda(alvo, usuario)
                st.session_state["flash"] = f"Venda #{alvo} cancelada e estoque estornado."
                st.rerun()
            except ValueError as e:
                st.error(str(e))