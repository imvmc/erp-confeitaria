import streamlit as st

from services.auth import exigir_acesso

st.set_page_config(page_title="Confeitaria ERP", page_icon="🧁", layout="wide")

# Bloqueia tudo até haver login Google + e-mail autorizado
email = exigir_acesso()

paginas = {
    "Geral": [
        st.Page("pages/inicio.py", title="Início", icon="🏠", default=True),
    ],
    "Cadastros": [
        st.Page("pages/insumos.py", title="Insumos", icon="🥚"),
        st.Page("pages/produtos.py", title="Produtos e receitas", icon="🎂"),
        st.Page("pages/fornecedores.py", title="Fornecedores", icon="🚚"),
        st.Page("pages/clientes.py", title="Clientes", icon="🧑"),
    ],
    "Operações": [
        st.Page("pages/compras.py", title="Compras", icon="🛒"),
        st.Page("pages/producao.py", title="Produção", icon="🧁"),
        st.Page("pages/vendas.py", title="Vendas", icon="💰"),
        st.Page("pages/estoque.py", title="Estoque", icon="📦"),
    ],
    "Gestão": [
        st.Page("pages/financeiro.py", title="Financeiro", icon="🏦"),
    ],
}

pg = st.navigation(paginas)

st.sidebar.write(f"👤 {email}")
st.sidebar.button("Sair", on_click=st.logout)

pg.run()