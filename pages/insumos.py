import streamlit as st

from services import insumos as svc

st.title("🥚 Insumos")

# Mensagem de sucesso que sobrevive ao st.rerun()
if msg := st.session_state.pop("flash", None):
    st.success(msg)

usuario = st.user.email
df = svc.listar_insumos()

aba_lista, aba_novo, aba_editar = st.tabs(["Lista", "Novo insumo", "Editar"])

# ---------- LISTA ----------
with aba_lista:
    mostrar_inativos = st.checkbox("Mostrar inativos", value=False)
    vis = df if mostrar_inativos else df[df["ativo"]]

    if vis.empty:
        st.info("Nenhum insumo cadastrado ainda.")
    else:
        vis = vis.copy()
        vis["saldo"] = vis["saldo"].astype(float)
        vis["estoque_minimo"] = vis["estoque_minimo"].astype(float)
        vis["situacao"] = vis.apply(
            lambda r: "⚠️ Abaixo do mínimo" if r["saldo"] < r["estoque_minimo"] else "OK",
            axis=1,
        )
        st.dataframe(
            vis[["nome", "unidade", "saldo", "estoque_minimo", "situacao", "ativo"]],
            hide_index=True,
            use_container_width=True,
            column_config={
                "nome": "Insumo",
                "unidade": "Unidade",
                "saldo": "Saldo atual",
                "estoque_minimo": "Estoque mínimo",
                "situacao": "Situação",
                "ativo": "Ativo",
            },
        )

# ---------- NOVO ----------
with aba_novo:
    with st.form("form_novo", clear_on_submit=True):
        nome = st.text_input("Nome do insumo")
        c1, c2 = st.columns(2)
        unidade = c1.selectbox("Unidade de medida", svc.UNIDADES)
        minimo = c2.number_input("Estoque mínimo", min_value=0.0, step=0.5, format="%.3f")
        salvar = st.form_submit_button("Cadastrar")

    if salvar:
        try:
            svc.criar_insumo(nome, unidade, minimo, usuario)
            st.session_state["flash"] = f"Insumo '{nome.strip()}' cadastrado."
            st.rerun()
        except ValueError as e:
            st.error(str(e))

# ---------- EDITAR ----------
with aba_editar:
    if df.empty:
        st.info("Cadastre um insumo primeiro.")
    else:
        nomes = dict(zip(df["id"], df["nome"]))
        escolhido = int(
            st.selectbox("Insumo", list(nomes.keys()), format_func=lambda i: nomes[i])
        )
        atual = df[df["id"] == escolhido].iloc[0]

        with st.form(f"form_editar_{escolhido}"):
            novo_nome = st.text_input("Nome do insumo", value=atual["nome"])
            c1, c2 = st.columns(2)
            nova_un = c1.selectbox(
                "Unidade de medida",
                svc.UNIDADES,
                index=svc.UNIDADES.index(atual["unidade"]),
            )
            novo_min = c2.number_input(
                "Estoque mínimo",
                min_value=0.0,
                step=0.5,
                format="%.3f",
                value=float(atual["estoque_minimo"]),
            )
            ativo = st.checkbox("Ativo", value=bool(atual["ativo"]))
            atualizar = st.form_submit_button("Salvar alterações")

        if atualizar:
            try:
                svc.atualizar_insumo(escolhido, novo_nome, nova_un, novo_min, ativo, usuario)
                st.session_state["flash"] = "Insumo atualizado."
                st.rerun()
            except ValueError as e:
                st.error(str(e))