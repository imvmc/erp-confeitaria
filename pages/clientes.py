import streamlit as st

from services import clientes as svc

st.title("🧑 Clientes")

if msg := st.session_state.pop("flash", None):
    st.success(msg)

usuario = st.user.email
df = svc.listar_clientes()

aba_lista, aba_novo, aba_editar = st.tabs(["Lista", "Novo cliente", "Editar"])

# ---------- LISTA ----------
with aba_lista:
    mostrar_inativos = st.checkbox("Mostrar inativos", value=False)
    vis = df if mostrar_inativos else df[df["ativo"]]

    if vis.empty:
        st.info("Nenhum cliente cadastrado ainda.")
    else:
        st.dataframe(
            vis[["nome", "telefone", "email", "ativo"]],
            hide_index=True,
            use_container_width=True,
            column_config={
                "nome": "Cliente",
                "telefone": "Telefone",
                "email": "E-mail",
                "ativo": "Ativo",
            },
        )

# ---------- NOVO ----------
with aba_novo:
    with st.form("form_novo", clear_on_submit=True):
        nome = st.text_input("Nome do cliente")
        c1, c2 = st.columns(2)
        telefone = c1.text_input("Telefone (opcional)")
        email = c2.text_input("E-mail (opcional)")
        salvar = st.form_submit_button("Cadastrar")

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
        st.info("Cadastre um cliente primeiro.")
    else:
        nomes = dict(zip(df["id"], df["nome"]))
        escolhido = int(
            st.selectbox("Cliente", list(nomes.keys()), format_func=lambda i: nomes[i])
        )
        atual = df[df["id"] == escolhido].iloc[0]

        with st.form(f"form_editar_{escolhido}"):
            novo_nome = st.text_input("Nome do cliente", value=atual["nome"])
            c1, c2 = st.columns(2)
            novo_tel = c1.text_input("Telefone (opcional)", value=atual["telefone"] or "")
            novo_email = c2.text_input("E-mail (opcional)", value=atual["email"] or "")
            ativo = st.checkbox("Ativo", value=bool(atual["ativo"]))
            atualizar = st.form_submit_button("Salvar alterações")

        if atualizar:
            try:
                svc.atualizar_cliente(
                    escolhido, novo_nome, novo_tel, novo_email, ativo, usuario
                )
                st.session_state["flash"] = "Cliente atualizado."
                st.rerun()
            except ValueError as e:
                st.error(str(e))