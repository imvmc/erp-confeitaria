import streamlit as st

from services import insumos as svc

st.title("🧁 Confeitaria ERP")
st.caption("Use o menu lateral para navegar entre os módulos.")

df = svc.listar_insumos()
ativos = df[df["ativo"]]
abaixo = ativos[ativos["saldo"].astype(float) < ativos["estoque_minimo"].astype(float)]

c1, c2 = st.columns(2)
c1.metric("Insumos ativos", len(ativos))
c2.metric("Abaixo do estoque mínimo", len(abaixo))