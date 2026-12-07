from services.auth import exigir_acesso

exigir_acesso()  # nenhuma página funciona sem login Google + e-mail autorizado

import plotly.graph_objects as go
import streamlit as st

from services import fornecedores as svc
from services import ui
from services.util import brl

ui.cabecalho("Fornecedores", "De quem você compra, quanto gasta e o que está a pagar", "🚚")

if msg := st.session_state.pop("flash", None):
    st.success(msg)

usuario = st.user.email
df = svc.listar_fornecedores_detalhado()
ativos = df[df["ativo"]]


def situacao(r) -> str:
    if r["vencido"] > 0:
        return "🔴 Em atraso"
    if r["a_pagar"] > 0:
        return "🟡 A vencer"
    if r["compras"] == 0:
        return "⚪ Sem compras"
    return "🟢 Em dia"


if not ativos.empty:
    ui.metricas([
        dict(rotulo="Fornecedores ativos", valor=len(ativos)),
        dict(rotulo="Total comprado", valor=brl(ativos["total_comprado"].sum())),
        dict(rotulo="A pagar (em aberto)", valor=brl(ativos["a_pagar"].sum())),
        dict(rotulo="Vencido", valor=brl(ativos["vencido"].sum()), inverso=True),
    ])
    st.write("")

aba_lista, aba_ficha, aba_novo, aba_editar = st.tabs(
    ["📋 Lista", "🔎 Ficha do fornecedor", "➕ Novo fornecedor", "✏️ Editar"]
)

# ---------- LISTA ----------
with aba_lista:
    c1, c2 = st.columns([3, 1])
    busca = c1.text_input("Buscar", placeholder="Nome ou telefone", key="forn_busca")
    mostrar_inativos = c2.checkbox("Mostrar inativos", value=False)
    vis = df if mostrar_inativos else ativos

    if vis.empty:
        ui.vazio("Nenhum fornecedor cadastrado ainda. Use a aba “Novo fornecedor”.", "🚚")
    else:
        vis = vis.copy()
        vis["situacao"] = vis.apply(situacao, axis=1)
        if busca:
            alvo = vis["nome"].fillna("") + " " + vis["telefone"].fillna("")
            vis = vis[alvo.str.contains(busca, case=False, na=False)]
        st.dataframe(
            vis[["nome", "telefone", "compras", "total_comprado", "ultima_compra", "a_pagar",
                 "vencido", "situacao", "ativo"]],
            hide_index=True,
            width="stretch",
            column_config={
                "nome": "Fornecedor",
                "telefone": "Telefone",
                "compras": "Compras",
                "total_comprado": st.column_config.NumberColumn("Total comprado", format="R$ %.2f"),
                "ultima_compra": st.column_config.DateColumn("Última compra", format="DD/MM/YYYY"),
                "a_pagar": st.column_config.NumberColumn("A pagar", format="R$ %.2f"),
                "vencido": st.column_config.NumberColumn("Vencido", format="R$ %.2f"),
                "situacao": "Situação",
                "ativo": "Ativo",
            },
        )
        st.caption(f"{len(vis)} fornecedor(es) exibido(s).")

# ---------- FICHA ----------
with aba_ficha:
    if ativos.empty:
        ui.vazio("Cadastre um fornecedor para ver a ficha.", "🚚")
    else:
        nomes = dict(zip(ativos["id"], ativos["nome"]))
        fid = int(st.selectbox("Fornecedor", list(nomes.keys()), format_func=lambda i: nomes[i],
                               key="forn_ficha"))
        r = df[df["id"] == fid].iloc[0]
        ficha = svc.ficha_fornecedor(fid)

        media = r["total_comprado"] / r["compras"] if r["compras"] else 0
        st.markdown(
            f"**{r['nome']}** &nbsp; {r['telefone'] or ''} &nbsp; "
            + ui.badge(situacao(r).split(" ", 1)[1],
                       "erro" if r["vencido"] > 0 else "aviso" if r["a_pagar"] > 0 else "ok"),
            unsafe_allow_html=True,
        )
        ui.metricas([
            dict(rotulo="Total comprado", valor=brl(r["total_comprado"])),
            dict(rotulo="Compras", valor=r["compras"]),
            dict(rotulo="Valor médio por compra", valor=brl(media)),
            dict(rotulo="Última compra",
                 valor=r["ultima_compra"].strftime("%d/%m/%Y") if r["compras"] else "—"),
        ])

        esq, dir_ = st.columns(2)
        with esq:
            ui.secao("Insumos mais comprados", "por valor")
            ins = ficha["insumos"].copy()
            if ins.empty:
                ui.vazio("Sem compras registradas.", "🛒")
            else:
                ins["valor"] = ins["valor"].astype(float)
                ins["quantidade"] = ins["quantidade"].astype(float)
                graf = ins.sort_values("valor")
                fig = go.Figure(go.Bar(
                    x=graf["valor"], y=graf["nome"], orientation="h",
                    marker_color=ui.COR["primaria"], marker_cornerradius=5,
                    customdata=graf[["quantidade", "unidade"]],
                    hovertemplate="%{y}<br>R$ %{x:,.2f}<br>%{customdata[0]:.1f} %{customdata[1]}<extra></extra>",
                ))
                fig.update_layout(showlegend=False)
                ui.estilo_plotly(fig, 280)
                fig.update_xaxes(tickprefix="R$ ")
                ui.grafico(fig)
        with dir_:
            ui.secao("Gasto por mês")
            mensal = ficha["mensal"].copy()
            if mensal.empty:
                ui.vazio("Sem compras registradas.", "📅")
            else:
                mensal["total"] = mensal["total"].astype(float)
                fig = go.Figure(go.Bar(
                    x=[ui.rotulo_mes(d) for d in mensal["mes"]], y=mensal["total"],
                    marker_color=ui.COR["rosa"], marker_cornerradius=5,
                    hovertemplate="%{x}<br>R$ %{y:,.2f}<extra></extra>",
                ))
                fig.update_layout(showlegend=False)
                ui.grafico(ui.estilo_plotly(fig, 280, "R$ "))

        ui.secao("Últimas compras")
        hist = ficha["historico"].copy()
        if hist.empty:
            ui.vazio("Nenhuma compra registrada neste fornecedor.", "🛒")
        else:
            hist["total"] = hist["total"].astype(float)
            st.dataframe(
                hist[["id", "data_compra", "total", "status", "status_pagamento", "vencimento"]],
                hide_index=True, width="stretch",
                column_config={
                    "id": "Compra",
                    "data_compra": st.column_config.DateColumn("Data", format="DD/MM/YYYY"),
                    "total": st.column_config.NumberColumn("Total", format="R$ %.2f"),
                    "status": "Compra",
                    "status_pagamento": "Pagamento",
                    "vencimento": st.column_config.DateColumn("Vencimento", format="DD/MM/YYYY"),
                },
            )

# ---------- NOVO ----------
with aba_novo:
    with st.form("form_novo", clear_on_submit=True):
        nome = st.text_input("Nome do fornecedor")
        telefone = st.text_input("Telefone (opcional)")
        salvar = st.form_submit_button("Cadastrar", type="primary")

    if salvar:
        try:
            svc.criar_fornecedor(nome, telefone, usuario)
            st.session_state["flash"] = f"Fornecedor '{nome.strip()}' cadastrado."
            st.rerun()
        except ValueError as e:
            st.error(str(e))

# ---------- EDITAR ----------
with aba_editar:
    if df.empty:
        ui.vazio("Cadastre um fornecedor primeiro.", "🚚")
    else:
        nomes = dict(zip(df["id"], df["nome"]))
        escolhido = int(
            st.selectbox("Fornecedor", list(nomes.keys()), format_func=lambda i: nomes[i],
                         key="forn_editar")
        )
        atual = df[df["id"] == escolhido].iloc[0]

        with st.form(f"form_editar_{escolhido}"):
            novo_nome = st.text_input("Nome do fornecedor", value=atual["nome"])
            novo_tel = st.text_input("Telefone (opcional)", value=atual["telefone"] or "")
            ativo = st.checkbox("Ativo", value=bool(atual["ativo"]))
            atualizar = st.form_submit_button("Salvar alterações", type="primary")

        if atualizar:
            try:
                svc.atualizar_fornecedor(escolhido, novo_nome, novo_tel, ativo, usuario)
                st.session_state["flash"] = "Fornecedor atualizado."
                st.rerun()
            except ValueError as e:
                st.error(str(e))
