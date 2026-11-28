import streamlit as st

from services import fornecedores as svc

st.title("🚚 Fornecedores")

if msg := st.session_state.pop("flash", None):
    st.success(msg)

usuario = st.user.email
df = svc.listar_fornecedores()

aba_lista, aba_novo, aba_editar = st.tabs(["Lista", "Novo fornecedor", "Editar"])

# ---------- LISTA ----------
with aba_lista:
    mostrar_inativos = st.checkbox("Mostrar inativos", value=False)
    vis = df if mostrar_inativos else df[df["ativo"]]

    if vis.empty:
        st.info("Nenhum fornecedor cadastrado ainda.")
    else:
        st.dataframe(
            vis[["nome", "telefone", "ativo"]],
            hide_index=True,
            use_container_width=True,
            column_config={"nome": "Fornecedor", "telefone": "Telefone", "ativo": "Ativo"},
        )

# ---------- NOVO ----------
with aba_novo:
    with st.form("form_novo", clear_on_submit=True):
        nome = st.text_input("Nome do fornecedor")
        telefone = st.text_input("Telefone (opcional)")
        salvar = st.form_submit_button("Cadastrar")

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
        st.info("Cadastre um fornecedor primeiro.")
    else:
        nomes = dict(zip(df["id"], df["nome"]))
        escolhido = int(
            st.selectbox("Fornecedor", list(nomes.keys()), format_func=lambda i: nomes[i])
        )
        atual = df[df["id"] == escolhido].iloc[0]

        with st.form(f"form_editar_{escolhido}"):
            novo_nome = st.text_input("Nome do fornecedor", value=atual["nome"])
            novo_tel = st.text_input("Telefone (opcional)", value=atual["telefone"] or "")
            ativo = st.checkbox("Ativo", value=bool(atual["ativo"]))
            atualizar = st.form_submit_button("Salvar alterações")

        if atualizar:
            try:
                svc.atualizar_fornecedor(escolhido, novo_nome, novo_tel, ativo, usuario)
                st.session_state["flash"] = "Fornecedor atualizado."
                st.rerun()
            except ValueError as e:
                st.error(str(e))