import streamlit as st
from sqlalchemy import create_engine, text

st.set_page_config(page_title="Confeitaria ERP", layout="wide")

if not st.user.is_logged_in:
    st.title("Confeitaria ERP")
    st.button("Entrar com Google", on_click=st.login)
    st.stop()

st.sidebar.write(f"👤 {st.user.email}")
st.sidebar.button("Sair", on_click=st.logout)

engine = create_engine(st.secrets["db"]["url"])
with engine.connect() as c:
    n = c.execute(text("select count(*) from insumos")).scalar()
st.success(f"Conectado ao banco. Insumos cadastrados: {n}")