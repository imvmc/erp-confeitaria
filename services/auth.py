import streamlit as st

from services import ui


def exigir_acesso() -> str:
    """Garante login + e-mail autorizado. Retorna o e-mail do usuário."""
    if not st.user.is_logged_in:
        ui.banner("Confeitaria ERP", "Compras, produção, vendas, estoque e finanças em um só lugar")
        _, centro, _ = st.columns([1, 2, 1])
        with centro:
            with st.container(border=True):
                st.markdown("#### Acesse com a sua conta Google")
                st.caption("Somente e-mails autorizados conseguem entrar no sistema.")
                st.button("Entrar com Google", on_click=st.login, type="primary",
                          icon=":material/login:", width="stretch")
        st.stop()

    email = (st.user.email or "").strip().lower()
    permitidos = [
        e.strip().lower()
        for e in st.secrets.get("acesso", {}).get("emails", [])
    ]

    if email not in permitidos:
        ui.banner("Confeitaria ERP", "Acesso restrito")
        _, centro, _ = st.columns([1, 2, 1])
        with centro:
            with st.container(border=True):
                st.error(f"A conta {email} não está autorizada.")
                st.caption("Peça ao responsável para incluir este e-mail na lista de acesso.")
                st.button("Sair", on_click=st.logout, icon=":material/logout:", width="stretch")
        st.stop()

    return email