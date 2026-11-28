import streamlit as st

from services import insumos as insumos_svc
from services import produtos as svc

st.title("🎂 Produtos e receitas")

if msg := st.session_state.pop("flash", None):
    st.success(msg)

usuario = st.user.email
df = svc.listar_produtos()

aba_lista, aba_novo, aba_editar, aba_receita = st.tabs(
    ["Lista", "Novo produto", "Editar", "Receita"]
)

# ---------- LISTA ----------
with aba_lista:
    mostrar_inativos = st.checkbox("Mostrar inativos", value=False)
    vis = df if mostrar_inativos else df[df["ativo"]]

    if vis.empty:
        st.info("Nenhum produto cadastrado ainda.")
    else:
        vis = vis.copy()
        for col in ["preco_venda", "custo_unitario", "saldo"]:
            vis[col] = vis[col].astype(float)

        def situacao(r):
            if int(r["n_insumos"]) == 0:
                return "⚠️ Sem receita"
            if r["custo_unitario"] > 0 and r["preco_venda"] < r["custo_unitario"]:
                return "⚠️ Preço abaixo do custo"
            if r["saldo"] < r["estoque_minimo"]:
                return "⚠️ Estoque baixo"
            return "OK"

        vis["situacao"] = vis.apply(situacao, axis=1)
        vis["margem"] = vis.apply(
            lambda r: (r["preco_venda"] - r["custo_unitario"]) / r["preco_venda"] * 100
            if r["preco_venda"] > 0 and r["custo_unitario"] > 0
            else None,
            axis=1,
        )
        st.dataframe(
            vis[
                [
                    "nome",
                    "preco_venda",
                    "custo_unitario",
                    "margem",
                    "saldo",
                    "estoque_minimo",
                    "situacao",
                    "ativo",
                ]
            ],
            hide_index=True,
            use_container_width=True,
            column_config={
                "nome": "Produto",
                "preco_venda": st.column_config.NumberColumn("Preço", format="R$ %.2f"),
                "custo_unitario": st.column_config.NumberColumn(
                    "Custo estimado", format="R$ %.2f"
                ),
                "margem": st.column_config.NumberColumn("Margem", format="%.0f%%"),
                "saldo": "Estoque atual",
                "estoque_minimo": "Estoque mínimo",
                "situacao": "Situação",
                "ativo": "Ativo",
            },
        )
        st.caption(
            "O custo estimado usa o último custo de compra de cada insumo da receita."
        )

# ---------- NOVO ----------
with aba_novo:
    with st.form("form_novo", clear_on_submit=True):
        nome = st.text_input("Nome do produto")
        c1, c2 = st.columns(2)
        preco = c1.number_input("Preço de venda (R$)", min_value=0.0, step=0.5, format="%.2f")
        minimo = c2.number_input("Estoque mínimo (unidades)", min_value=0, step=1)
        salvar = st.form_submit_button("Cadastrar")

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
        st.info("Cadastre um produto primeiro.")
    else:
        nomes = dict(zip(df["id"], df["nome"]))
        escolhido = int(
            st.selectbox(
                "Produto",
                list(nomes.keys()),
                format_func=lambda i: nomes[i],
                key="editar_produto",
            )
        )
        atual = df[df["id"] == escolhido].iloc[0]

        with st.form(f"form_editar_{escolhido}"):
            novo_nome = st.text_input("Nome do produto", value=atual["nome"])
            c1, c2 = st.columns(2)
            novo_preco = c1.number_input(
                "Preço de venda (R$)",
                min_value=0.0,
                step=0.5,
                format="%.2f",
                value=float(atual["preco_venda"]),
            )
            novo_min = c2.number_input(
                "Estoque mínimo (unidades)",
                min_value=0,
                step=1,
                value=int(atual["estoque_minimo"]),
            )
            ativo = st.checkbox("Ativo", value=bool(atual["ativo"]))
            atualizar = st.form_submit_button("Salvar alterações")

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
        st.info("Cadastre um produto primeiro.")
    else:
        nomes_p = dict(zip(df["id"], df["nome"]))
        pid = int(
            st.selectbox(
                "Produto",
                list(nomes_p.keys()),
                format_func=lambda i: nomes_p[i],
                key="receita_produto",
            )
        )

        receita = svc.listar_receita(pid)
        if receita.empty:
            st.info("Este produto ainda não tem receita. Adicione os insumos abaixo.")
        else:
            r = receita.copy()
            r["quantidade"] = r["quantidade"].astype(float)
            st.dataframe(
                r[["nome", "quantidade", "unidade"]],
                hide_index=True,
                use_container_width=True,
                column_config={
                    "nome": "Insumo",
                    "quantidade": st.column_config.NumberColumn(
                        "Quantidade por unidade", format="%.4f"
                    ),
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
                    "Insumo",
                    list(n_ins.keys()),
                    format_func=lambda i: f"{n_ins[i]} ({u_ins[i]})",
                )
                qtd = st.number_input(
                    "Quantidade por unidade", min_value=0.0, step=0.001, format="%.4f"
                )
                adicionar = st.form_submit_button("Adicionar / atualizar item")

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
                st.selectbox(
                    "Remover item da receita",
                    list(itens.keys()),
                    format_func=lambda i: itens[i],
                    key=f"remover_{pid}",
                )
            )
            if st.button("Remover item"):
                svc.remover_item_receita(item, pid, usuario)
                st.session_state["flash"] = "Item removido da receita."
                st.rerun()