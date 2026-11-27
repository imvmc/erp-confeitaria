import pandas as pd
import streamlit as st
from sqlalchemy import create_engine, text


@st.cache_resource
def get_engine():
    return create_engine(
        st.secrets["db"]["url"],
        pool_pre_ping=True,
        pool_size=3,
        max_overflow=2,
    )


def consultar(sql: str, params: dict | None = None) -> pd.DataFrame:
    """Executa um SELECT e devolve um DataFrame."""
    with get_engine().connect() as conn:
        return pd.read_sql(text(sql), conn, params=params or {})


def registrar_log(conn, usuario_email: str, acao: str, detalhe: str | None = None):
    conn.execute(
        text(
            "INSERT INTO log_operacoes (usuario_email, acao, detalhe) "
            "VALUES (:u, :a, :d)"
        ),
        {"u": usuario_email, "a": acao, "d": detalhe},
    )