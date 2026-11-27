"""Autenticação (login Google) e controle de acesso por e-mail."""
import streamlit as st


def exigir_acesso() -> str:
    """Garante login + e-mail autorizado. Retorna o e-mail do usuário."""
    if not st.user.is_logged_in:
        st.title("🧁 Confeitaria ERP")
        st.caption("Faça login para acessar o sistema.")
        st.button("Entrar com Google", on_click=st.login)
        st.stop()

    email = (st.user.email or "").strip().lower()
    permitidos = [
        e.strip().lower()
        for e in st.secrets.get("acesso", {}).get("emails", [])
    ]

    if email not in permitidos:
        st.title("🧁 Confeitaria ERP")
        st.error(f"A conta {email} não tem autorização para usar este sistema.")
        st.button("Sair", on_click=st.logout)
        st.stop()

    return email