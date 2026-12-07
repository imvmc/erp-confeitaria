from services.auth import exigir_acesso

exigir_acesso()  # nenhuma página funciona sem login Google + e-mail autorizado

import plotly.graph_objects as go
import streamlit as st

from services import insumos as insumos_svc
from services import produtos as svc
from services import ui
from services.util import brl

ui.cabecalho("Produtos e receitas", "Preço, custo, margem, estoque e a composição de cada produto", "🎂")

if msg := st.session_state.pop("flash", None):
    st.success(msg)

usuario = st.user.email
df = svc.listar_produtos()

# ---- indicadores calculados uma vez e reaproveitados ----
if not df.empty:
    df = df.copy()
    for col in ["preco_venda", "custo_unitario", "saldo"]:
        df[col] = df[col].astype(float)
    df["n_insumos"] = df["n_insumos"].astype(int)
    df["margem"] = df.apply(
        lambda r: (r["preco_venda"] - r["custo_unitario"]) / r["preco_venda"] * 100
        if r["preco_venda"] > 0 and r["custo_unitario"] > 0 else None,
        axis=1,
    )

ativos = df[df["ativo"]] if not df.empty else df


def situacao(r) -> str:
    if int(r["n_insumos"]) == 0:
        return "⚠️ Sem receita"
    if r["custo_unitario"] > 0 and r["preco_venda"] < r["custo_unitario"]:
        return "🔴 Preço abaixo do custo"
    if r["saldo"] < r["estoque_minimo"]:
        return "🟠 Estoque baixo"
    return "🟢 OK"


if not ativos.empty:
    com_margem = ativos["margem"].dropna()
    ui.metricas([
        dict(rotulo="Produtos ativos", valor=len(ativos)),
        dict(rotulo="Margem média", valor=f"{com_margem.mean():.0f}%" if len(com_margem) else "—",
             ajuda="Média das margens (preço − custo estimado) dos produtos com receita."),
        dict(rotulo="Sem receita", valor=int((ativos["n_insumos"] == 0).sum()), inverso=True,
             ajuda="Produtos que ainda não podem ser produzidos."),
        dict(rotulo="Estoque baixo", valor=int((ativos["saldo"] < ativos["estoque_minimo"]).sum()),
             inverso=True),
    ])
    st.write("")

aba_lista, aba_ficha, aba_novo, aba_editar, aba_receita = st.tabs(
    ["📋 Lista", "🔎 Ficha do produto", "➕ Novo produto", "✏️ Editar", "📝 Receita"]
)

# ---------- LISTA ----------
with aba_lista:
    c1, c2 = st.columns([3, 1])
    busca = c1.text_input("Buscar", placeholder="Digite parte do nome", key="prod_busca")
    mostrar_inativos = c2.checkbox("Mostrar inativos", value=False)
    vis = df if mostrar_inativos else ativos

    if vis.empty:
        ui.vazio("Nenhum produto cadastrado ainda. Use a aba “Novo produto”.", "🎂")
    else:
        vis = vis.copy()
        vis["situacao"] = vis.apply(situacao, axis=1)
        if busca:
            vis = vis[vis["nome"].str.contains(busca, case=False, na=False)]
        st.dataframe(
            vis[["nome", "preco_venda", "custo_unitario", "margem", "saldo", "estoque_minimo",
                 "situacao", "ativo"]],
            hide_index=True,
            width="stretch",
            column_config={
                "nome": "Produto",
                "preco_venda": st.column_config.NumberColumn("Preço", format="R$ %.2f"),
                "custo_unitario": st.column_config.NumberColumn("Custo estimado", format="R$ %.2f"),
                "margem": st.column_config.ProgressColumn(
                    "Margem", min_value=0, max_value=100, format="%.0f%%"),
                "saldo": st.column_config.NumberColumn("Estoque (un)", format="%.0f"),
                "estoque_minimo": "Mínimo",
                "situacao": "Situação",
                "ativo": "Ativo",
            },
        )
        st.caption("O custo estimado usa o último custo de compra de cada insumo da receita.")

# ---------- FICHA ----------
with aba_ficha:
    if ativos.empty:
        ui.vazio("Cadastre um produto para ver a ficha.", "🎂")
    else:
        nomes = dict(zip(ativos["id"], ativos["nome"]))
        pid = int(st.selectbox("Produto", list(nomes.keys()), format_func=lambda i: nomes[i],
                               key="prod_ficha"))
        r = df[df["id"] == pid].iloc[0]
        ficha = svc.ficha_produto(pid)

        margem_txt = f"{r['margem']:.0f}%" if r["margem"] == r["margem"] and r["margem"] is not None else "—"
        lucro = r["preco_venda"] - r["custo_unitario"] if r["custo_unitario"] > 0 else None
        ui.metricas([
            dict(rotulo="Preço de venda", valor=brl(r["preco_venda"])),
            dict(rotulo="Custo estimado", valor=brl(r["custo_unitario"]) if r["custo_unitario"] > 0 else "—"),
            dict(rotulo="Margem", valor=margem_txt,
                 delta=brl(lucro) + " por un" if lucro is not None else None),
            dict(rotulo="Estoque atual", valor=f"{r['saldo']:.0f} un",
                 ajuda=f"Mínimo cadastrado: {r['estoque_minimo']} un."),
        ])
        preco_medio = ficha["receita_90d"] / ficha["unidades_90d"] if ficha["unidades_90d"] else 0
        desconto = ui.delta_pct(preco_medio, r["preco_venda"]) if preco_medio else None
        st.write("")
        ui.metricas([
            dict(rotulo="Vendidos (90 dias)", valor=f"{ficha['unidades_90d']:.0f} un"),
            dict(rotulo="Receita (90 dias)", valor=brl(ficha["receita_90d"])),
            dict(rotulo="Preço médio praticado", valor=brl(preco_medio) if preco_medio else "—",
                 delta=desconto, ajuda="Variação em relação ao preço de tabela (descontos)."),
        ])

        esq, dir_ = st.columns(2)
        with esq:
            ui.secao("Composição do custo", "por unidade")
            comp = ficha["composicao"].copy()
            if comp.empty:
                ui.vazio("Este produto ainda não tem receita.", "📝")
            else:
                for col in ["quantidade", "custo_unitario", "custo_item"]:
                    comp[col] = comp[col].astype(float)
                graf = comp.sort_values("custo_item")
                fig = go.Figure(go.Bar(
                    x=graf["custo_item"], y=graf["nome"], orientation="h",
                    marker_color=ui.COR["primaria"], marker_cornerradius=5,
                    hovertemplate="%{y}<br>R$ %{x:,.3f} por unidade<extra></extra>",
                ))
                fig.update_layout(showlegend=False)
                ui.estilo_plotly(fig, 300)
                fig.update_xaxes(tickprefix="R$ ")
                ui.grafico(fig)
                st.dataframe(
                    comp[["nome", "quantidade", "unidade", "custo_unitario", "custo_item"]],
                    hide_index=True, width="stretch",
                    column_config={
                        "nome": "Insumo",
                        "quantidade": st.column_config.NumberColumn("Qtd.", format="%.4f"),
                        "unidade": "Unid.",
                        "custo_unitario": st.column_config.NumberColumn("Último custo", format="R$ %.2f"),
                        "custo_item": st.column_config.NumberColumn("No produto", format="R$ %.3f"),
                    },
                )
        with dir_:
            ui.secao("Vendas por semana", "últimos 6 meses")
            sem = ficha["semanal"].copy()
            if sem.empty:
                ui.vazio("Sem vendas no período.", "💰")
            else:
                sem["unidades"] = sem["unidades"].astype(float)
                fig = go.Figure(go.Bar(
                    x=sem["semana"], y=sem["unidades"], marker_color=ui.COR["rosa"],
                    marker_cornerradius=4,
                    hovertemplate="Semana de %{x|%d/%m/%Y}<br>%{y:.0f} un<extra></extra>",
                ))
                fig.update_layout(showlegend=False)
                ui.grafico(ui.estilo_plotly(fig, 300))
            ui.secao("Produções recentes")
            prods = ficha["producoes"].copy()
            if prods.empty:
                ui.vazio("Nenhuma produção registrada.", "🧁")
            else:
                prods["custo_total"] = prods["custo_total"].astype(float)
                st.dataframe(
                    prods, hide_index=True, width="stretch",
                    column_config={
                        "data": st.column_config.DateColumn("Data", format="DD/MM/YYYY"),
                        "quantidade": "Quantidade",
                        "custo_total": st.column_config.NumberColumn("Custo do lote", format="R$ %.2f"),
                        "status": "Situação",
                    },
                )

# ---------- NOVO ----------
with aba_novo:
    with st.form("form_novo", clear_on_submit=True):
        nome = st.text_input("Nome do produto")
        c1, c2 = st.columns(2)
        preco = c1.number_input("Preço de venda (R$)", min_value=0.0, step=0.5, format="%.2f")
        minimo = c2.number_input("Estoque mínimo (unidades)", min_value=0, step=1)
        salvar = st.form_submit_button("Cadastrar", type="primary")

    if salvar:
        try:
            svc.criar_produto(nome, preco, int(minimo), usuario)
            st.session_state["flash"] = (
                f"Produto '{nome.strip()}' cadastrado. Agora monte a receita na aba Receita."
            )
            st.rerun()
        except ValueError as e:
            st.error(str(e))

# ---------- EDITAR ----------
with aba_editar:
    if df.empty:
        ui.vazio("Cadastre um produto primeiro.", "🎂")
    else:
        nomes = dict(zip(df["id"], df["nome"]))
        escolhido = int(
            st.selectbox("Produto", list(nomes.keys()), format_func=lambda i: nomes[i],
                         key="editar_produto")
        )
        atual = df[df["id"] == escolhido].iloc[0]

        with st.form(f"form_editar_{escolhido}"):
            novo_nome = st.text_input("Nome do produto", value=atual["nome"])
            c1, c2 = st.columns(2)
            novo_preco = c1.number_input(
                "Preço de venda (R$)", min_value=0.0, step=0.5, format="%.2f",
                value=float(atual["preco_venda"]),
            )
            novo_min = c2.number_input(
                "Estoque mínimo (unidades)", min_value=0, step=1,
                value=int(atual["estoque_minimo"]),
            )
            ativo = st.checkbox("Ativo", value=bool(atual["ativo"]))
            atualizar = st.form_submit_button("Salvar alterações", type="primary")

        if atualizar:
            try:
                svc.atualizar_produto(
                    escolhido, novo_nome, novo_preco, int(novo_min), ativo, usuario
                )
                st.session_state["flash"] = "Produto atualizado."
                st.rerun()
            except ValueError as e:
                st.error(str(e))

# ---------- RECEITA ----------
with aba_receita:
    if df.empty:
        ui.vazio("Cadastre um produto primeiro.", "🎂")
    else:
        nomes_p = dict(zip(df["id"], df["nome"]))
        pid = int(
            st.selectbox("Produto", list(nomes_p.keys()), format_func=lambda i: nomes_p[i],
                         key="receita_produto")
        )

        receita = svc.listar_receita(pid)
        if receita.empty:
            st.info("Este produto ainda não tem receita. Adicione os insumos abaixo.")
        else:
            r = receita.copy()
            r["quantidade"] = r["quantidade"].astype(float)
            st.dataframe(
                r[["nome", "quantidade", "unidade"]], hide_index=True, width="stretch",
                column_config={
                    "nome": "Insumo",
                    "quantidade": st.column_config.NumberColumn("Quantidade por unidade", format="%.4f"),
                    "unidade": "Unidade",
                },
            )

        st.caption(
            "A quantidade é para produzir 1 unidade do produto, na unidade do "
            "insumo (ex.: 0,050 kg de farinha)."
        )

        insumos = insumos_svc.listar_insumos()
        insumos = insumos[insumos["ativo"]]
        if insumos.empty:
            st.warning("Cadastre insumos antes de montar a receita.")
        else:
            n_ins = dict(zip(insumos["id"], insumos["nome"]))
            u_ins = dict(zip(insumos["id"], insumos["unidade"]))
            with st.form(f"form_receita_{pid}", clear_on_submit=True):
                ins_id = st.selectbox(
                    "Insumo", list(n_ins.keys()),
                    format_func=lambda i: f"{n_ins[i]} ({u_ins[i]})",
                )
                qtd = st.number_input(
                    "Quantidade por unidade", min_value=0.0, step=0.001, format="%.4f"
                )
                adicionar = st.form_submit_button("Adicionar / atualizar item", type="primary")

            if adicionar:
                try:
                    svc.salvar_item_receita(pid, int(ins_id), float(qtd), usuario)
                    st.session_state["flash"] = "Receita atualizada."
                    st.rerun()
                except ValueError as e:
                    st.error(str(e))

        if not receita.empty:
            st.divider()
            itens = dict(zip(receita["id"], receita["nome"]))
            item = int(
                st.selectbox("Remover item da receita", list(itens.keys()),
                             format_func=lambda i: itens[i], key=f"remover_{pid}")
            )
            if st.button("Remover item"):
                svc.remover_item_receita(item, pid, usuario)
                st.session_state["flash"] = "Item removido da receita."
                st.rerun()