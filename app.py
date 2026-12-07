import html
from pathlib import Path

import streamlit as st

from services import ui
from services.auth import exigir_acesso

RAIZ = Path(__file__).resolve().parent

st.set_page_config(page_title="Confeitaria ERP", page_icon="🧁", layout="wide")
ui.aplicar_estilo()
st.logo(
    str(RAIZ / "assets" / "logo.svg"),
    icon_image=str(RAIZ / "assets" / "icone.svg"),
    size="large",
)

# Bloqueia tudo até haver login Google + e-mail autorizado
email = exigir_acesso()

# Para criar um novo módulo: crie o arquivo em paginas/ e registre aqui.
paginas = {
    "Geral": [
        st.Page("paginas/inicio.py", title="Painel geral", icon="📊", default=True),
    ],
    "Cadastros": [
        st.Page("paginas/insumos.py", title="Insumos", icon="🥚"),
        st.Page("paginas/produtos.py", title="Produtos e receitas", icon="🎂"),
        st.Page("paginas/fornecedores.py", title="Fornecedores", icon="🚚"),
        st.Page("paginas/clientes.py", title="Clientes", icon="🧑"),
    ],
    "Operações": [
        st.Page("paginas/compras.py", title="Compras", icon="🛒"),
        st.Page("paginas/producao.py", title="Produção", icon="🧁"),
        st.Page("paginas/vendas.py", title="Vendas", icon="💰"),
        st.Page("paginas/estoque.py", title="Estoque", icon="📦"),
    ],
    "Gestão": [
        st.Page("paginas/financeiro.py", title="Financeiro", icon="🏦"),
    ],
}

pg = st.navigation(paginas)

nome = getattr(st.user, "name", None) or email
with st.sidebar:
    st.markdown(
        f'<div class="usuario">👤 <b>{html.escape(str(nome))}</b><br>'
        f"<span>{html.escape(email)}</span></div>",
        unsafe_allow_html=True,
    )
    st.button("Sair", on_click=st.logout, icon=":material/logout:", width="stretch")
    st.caption("Projeto acadêmico · UFAPE · 2026.2")

ui.banner("Confeitaria ERP", "Compras, produção, vendas, estoque e finanças em um só lugar")
pg.run()