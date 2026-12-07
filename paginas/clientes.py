from services.auth import exigir_acesso

exigir_acesso()  # nenhuma página funciona sem login Google + e-mail autorizado

import plotly.graph_objects as go
import streamlit as st

from services import clientes as svc
from services import ui
from services.util import brl

ui.cabecalho("Clientes", "Quem compra, quanto gasta e a situação do que está a receber", "🧑")

if msg := st.session_state.pop("flash", None):
    st.success(msg)

usuario = st.user.email
df = svc.listar_clientes_detalhado()
ativos = df[df["ativo"]]


def situacao(r) -> str:
    if r["vencido"] > 0:
        return "🔴 Em atraso"
    if r["em_aberto"] > 0:
        return "🟡 A vencer"
    if r["compras"] == 0:
        return "⚪ Sem compras"
    return "🟢 Em dia"


if not ativos.empty:
    com_compra = ativos[ativos["compras"] > 0]
    ui.metricas([
        dict(rotulo="Clientes ativos", valor=len(ativos)),
        dict(rotulo="Compraram alguma vez", valor=len(com_compra)),
        dict(rotulo="Fiado em aberto", valor=brl(ativos["em_aberto"].sum()),
             ajuda="Total a receber de clientes cadastrados."),
        dict(rotulo="Vencido", valor=brl(ativos["vencido"].sum()), inverso=True,
             ajuda=f"{int((ativos['vencido'] > 0).sum())} cliente(s) com conta em atraso."),
    ])
    st.write("")

aba_lista, aba_ficha, aba_novo, aba_editar = st.tabs(
    ["📋 Lista", "🔎 Ficha do cliente", "➕ Novo cliente", "✏️ Editar"]
)

# ---------- LISTA ----------
with aba_lista:
    c1, c2, c3 = st.columns([2, 2, 1])
    busca = c1.text_input("Buscar", placeholder="Nome, telefone ou e-mail", key="cli_busca")
    filtro = c2.segmented_control(
        "Mostrar", ["Todos", "Em atraso", "Melhores clientes"], default="Todos", key="cli_filtro"
    )
    mostrar_inativos = c3.checkbox("Mostrar inativos", value=False)

    vis = df if mostrar_inativos else ativos
    if vis.empty:
        ui.vazio("Nenhum cliente cadastrado ainda. Use a aba “Novo cliente”.", "🧑")
    else:
        vis = vis.copy()
        vis["situacao"] = vis.apply(situacao, axis=1)
        if busca:
            alvo = (vis["nome"].fillna("") + " " + vis["telefone"].fillna("")
                    + " " + vis["email"].fillna(""))
            vis = vis[alvo.str.contains(busca, case=False, na=False)]
        if filtro == "Em atraso":
            vis = vis[vis["vencido"] > 0]
        elif filtro == "Melhores clientes":
            vis = vis.sort_values("total_gasto", ascending=False).head(10)

        st.dataframe(
            vis[["nome", "telefone", "compras", "total_gasto", "ultima_compra", "em_aberto",
                 "vencido", "situacao", "ativo"]],
            hide_index=True,
            width="stretch",
            column_config={
                "nome": "Cliente",
                "telefone": "Telefone",
                "compras": "Compras",
                "total_gasto": st.column_config.NumberColumn("Total gasto", format="R$ %.2f"),
                "ultima_compra": st.column_config.DateColumn("Última compra", format="DD/MM/YYYY"),
                "em_aberto": st.column_config.NumberColumn("Em aberto", format="R$ %.2f"),
                "vencido": st.column_config.NumberColumn("Vencido", format="R$ %.2f"),
                "situacao": "Situação",
                "ativo": "Ativo",
            },
        )
        st.caption(f"{len(vis)} cliente(s) exibido(s).")

# ---------- FICHA ----------
with aba_ficha:
    if ativos.empty:
        ui.vazio("Cadastre um cliente para ver a ficha.", "🧑")
    else:
        nomes = dict(zip(ativos["id"], ativos["nome"]))
        cid = int(st.selectbox("Cliente", list(nomes.keys()), format_func=lambda i: nomes[i],
                               key="cli_ficha"))
        r = df[df["id"] == cid].iloc[0]
        ficha = svc.ficha_cliente(cid)

        ticket = r["total_gasto"] / r["compras"] if r["compras"] else 0
        st.markdown(
            f"**{r['nome']}** &nbsp; {r['telefone'] or ''} &nbsp; {r['email'] or ''} &nbsp; "
            + ui.badge(situacao(r).split(" ", 1)[1],
                       "erro" if r["vencido"] > 0 else "aviso" if r["em_aberto"] > 0 else "ok"),
            unsafe_allow_html=True,
        )
        ui.metricas([
            dict(rotulo="Total gasto", valor=brl(r["total_gasto"])),
            dict(rotulo="Compras", valor=r["compras"]),
            dict(rotulo="Ticket médio", valor=brl(ticket)),
            dict(rotulo="Última compra",
                 valor=r["ultima_compra"].strftime("%d/%m/%Y") if r["compras"] else "—"),
        ])

        esq, dir_ = st.columns(2)
        with esq:
            ui.secao("Produtos favoritos")
            fav = ficha["favoritos"].copy()
            if fav.empty:
                ui.vazio("Sem compras registradas.", "🛍️")
            else:
                for col in ["unidades", "receita"]:
                    fav[col] = fav[col].astype(float)
                fav = fav.sort_values("receita")
                fig = go.Figure(go.Bar(
                    x=fav["receita"], y=fav["nome"], orientation="h",
                    marker_color=ui.COR["primaria"], marker_cornerradius=5,
                    customdata=fav["unidades"],
                    hovertemplate="%{y}<br>R$ %{x:,.2f}<br>%{customdata:.0f} un<extra></extra>",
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
            ui.vazio("Este cliente ainda não comprou.", "🛍️")
        else:
            hist["total"] = hist["total"].astype(float)
            hist["forma_pagamento"] = hist["forma_pagamento"].map(
                {"pix": "Pix", "dinheiro": "Dinheiro", "cartao": "Cartão", "fiado": "Fiado"})
            st.dataframe(
                hist[["id", "data_venda", "forma_pagamento", "total", "status",
                      "status_recebimento", "vencimento"]],
                hide_index=True, width="stretch",
                column_config={
                    "id": "Venda",
                    "data_venda": st.column_config.DateColumn("Data", format="DD/MM/YYYY"),
                    "forma_pagamento": "Pagamento",
                    "total": st.column_config.NumberColumn("Total", format="R$ %.2f"),
                    "status": "Venda",
                    "status_recebimento": "Recebimento",
                    "vencimento": st.column_config.DateColumn("Vencimento", format="DD/MM/YYYY"),
                },
            )

# ---------- NOVO ----------
with aba_novo:
    with st.form("form_novo", clear_on_submit=True):
        nome = st.text_input("Nome do cliente")
        c1, c2 = st.columns(2)
        telefone = c1.text_input("Telefone (opcional)")
        email = c2.text_input("E-mail (opcional)")
        salvar = st.form_submit_button("Cadastrar", type="primary")

    if salvar:
        try:
            svc.criar_cliente(nome, telefone, email, usuario)
            st.session_state["flash"] = f"Cliente '{nome.strip()}' cadastrado."
            st.rerun()
        except ValueError as e:
            st.error(str(e))

# ---------- EDITAR ----------
with aba_editar:
    if df.empty:
        ui.vazio("Cadastre um cliente primeiro.", "🧑")
    else:
        nomes = dict(zip(df["id"], df["nome"]))
        escolhido = int(
            st.selectbox("Cliente", list(nomes.keys()), format_func=lambda i: nomes[i],
                         key="cli_editar")
        )
        atual = df[df["id"] == escolhido].iloc[0]

        with st.form(f"form_editar_{escolhido}"):
            novo_nome = st.text_input("Nome do cliente", value=atual["nome"])
            c1, c2 = st.columns(2)
            novo_tel = c1.text_input("Telefone (opcional)", value=atual["telefone"] or "")
            novo_email = c2.text_input("E-mail (opcional)", value=atual["email"] or "")
            ativo = st.checkbox("Ativo", value=bool(atual["ativo"]))
            atualizar = st.form_submit_button("Salvar alterações", type="primary")

        if atualizar:
            try:
                svc.atualizar_cliente(
                    escolhido, novo_nome, novo_tel, novo_email, ativo, usuario
                )
                st.session_state["flash"] = "Cliente atualizado."
                st.rerun()
            except ValueError as e:
                st.error(str(e))