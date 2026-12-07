"""Identidade visual e componentes compartilhados das telas"""
import html
from datetime import date

import pandas as pd
import streamlit as st

COR = {
    "primaria": "#FF2E93",
    "cacau": "#5A1741",
    "cacau_claro": "#C2188A",
    "rosa": "#FF85D0",
    "borda": "#FFA6D9",
    "ok": "#1E9E5A",
    "aviso": "#F59F00",
    "erro": "#D9480F",
}
PALETA = ["#FF2E93", "#FF85D0", "#C2188A", "#F59F00", "#7B2CBF", "#00A896", "#5A1741"]
MESES = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"]
MESES_NOME = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho",
              "agosto", "setembro", "outubro", "novembro", "dezembro"]

_CSS = """<style>
/* fontes incluídas no projeto (static/fonts): funcionam mesmo sem internet */
@font-face { font-family: 'Chewy'; src: url('app/static/fonts/Chewy-Regular.ttf') format('truetype'); font-display: swap; }
@font-face { font-family: 'Chicle'; src: url('app/static/fonts/Chicle-Regular.ttf') format('truetype'); font-display: swap; }

/* títulos no estilo "bolha" (Chewy) e título do site em Chicle */
h1, h2, h3, h4 { font-family: 'Chewy', 'Trebuchet MS', cursive !important; color: #E6007E;
  text-transform: uppercase; letter-spacing: .02em; font-weight: 400 !important; }
.block-container { padding-top: 3.4rem; max-width: 1300px; }
footer { visibility: hidden; }

/* banner do site */
.banner { background: linear-gradient(110deg, #FF66B8 0%, #FF8AD8 100%); border-radius: 26px;
  padding: 22px 36px 20px 36px; margin-bottom: 18px; box-shadow: 0 8px 22px rgba(230, 0, 126, .22); }
.banner .titulo { font-family: 'Chicle', 'Trebuchet MS', cursive; font-size: 3.4rem; line-height: 1.05;
  color: #fff; text-shadow: 3px 3px 0 rgba(194, 24, 138, .45); }
.banner .sub { color: #fff; font-weight: 700; opacity: .95; margin-top: 4px; }

/* cabeçalho de cada página */
.hero { background: #fff; border: 3px solid #FF85D0; border-radius: 22px; padding: 14px 24px;
  margin-bottom: 20px; display: flex; align-items: center; gap: 16px; }
.hero .hero-icone { font-size: 2.1rem; line-height: 1; background: #FFE6F5; border-radius: 16px; padding: 10px 12px; }
.hero h1 { margin: 0; padding: 0; font-size: 2rem; color: #FF2E93; }
.hero p { margin: 2px 0 0 0; color: #7A2A5C; font-size: .98rem; font-weight: 600; }

/* cartões de indicadores: rosa com letras brancas */
[data-testid="stMetric"] { background: linear-gradient(135deg, #FF5CB8 0%, #FF85D0 100%); border: none;
  border-radius: 20px; padding: 14px 20px; box-shadow: 0 6px 16px rgba(230, 0, 126, .22); }
[data-testid="stMetricLabel"] p { font-family: 'Chewy', cursive !important; text-transform: uppercase;
  letter-spacing: .03em; font-size: .95rem; color: #fff; white-space: normal !important; }
[data-testid="stMetricLabel"] { overflow: visible; }
[data-testid="stMetricLabel"] svg { fill: #fff; color: #fff; }
[data-testid="stMetricValue"] { font-family: 'Chewy', cursive !important; font-size: 1.8rem; color: #fff; }
[data-testid="stMetricValue"] div { overflow: visible !important; text-overflow: clip !important; }
[data-testid="stMetricDelta"] { background: #fff; border-radius: 999px; padding: 0 10px; width: fit-content; }

/* abas */
.stTabs [data-baseweb="tab-list"] { gap: 6px; border-bottom: 3px solid #FF85D0; }
.stTabs [data-baseweb="tab"] { padding: 8px 18px; font-weight: 800; border-radius: 14px 14px 0 0; color: #7A2A5C; }
.stTabs [aria-selected="true"] { background: #fff; color: #FF2E93; }

/* tabelas, gráficos e botões */
[data-testid="stDataFrame"] { border: 3px solid #FF85D0; border-radius: 18px; overflow: hidden; background: #fff; }
[data-testid="stPlotlyChart"] { background: #fff; border: 3px solid #FF85D0; border-radius: 20px; padding: 8px; }
.stButton > button, .stFormSubmitButton > button, .stDownloadButton > button {
  border-radius: 14px; font-weight: 800; border: 2px solid #FF85D0; }
.stButton > button[kind="primary"], .stFormSubmitButton > button[kind="primaryFormSubmit"] {
  background: linear-gradient(135deg, #FF2E93, #E6007E); border: none; color: #fff;
  box-shadow: 0 5px 14px rgba(230, 0, 126, .35); }

/* seções, selos, alertas e cartões */
.secao { font-family: 'Chewy', cursive; font-size: 1.45rem; text-transform: uppercase; color: #E6007E;
  margin: 24px 0 10px 0; letter-spacing: .02em; }
.secao small { font-family: 'Nunito', 'Segoe UI', sans-serif; text-transform: none; font-weight: 700;
  font-size: .85rem; color: #7A2A5C; margin-left: 10px; }
.badge { display: inline-block; padding: 2px 11px; border-radius: 999px; font-size: .78rem; font-weight: 800; }
.badge.ok { background: #DFF7E8; color: #137A43; }
.badge.aviso { background: #FFF1CC; color: #8A5A00; }
.badge.erro { background: #FFE0D6; color: #B23A0B; }
.badge.info { background: #E7EEFF; color: #2F4FB3; }
.badge.neutro { background: #F6E2EE; color: #7A2A5C; }
.alerta { background: #fff; border: 2px solid #FFA6D9; border-left: 8px solid #1E88E5;
  border-radius: 16px; padding: 10px 16px; margin-bottom: 10px; }
.alerta.alta { border-left-color: #D9480F; }
.alerta.media { border-left-color: #F59F00; }
.alerta.ok { border-left-color: #1E9E5A; }
.alerta .t { font-weight: 800; color: #5A1741; }
.alerta .d { color: #7A2A5C; font-size: .88rem; margin-top: 2px; }
.cartao { background: #fff; border: 3px solid #FF85D0; border-radius: 20px; padding: 16px 20px; margin-bottom: 12px; }
.cartao .rotulo { color: #C2188A; font-size: .8rem; font-weight: 800; text-transform: uppercase; letter-spacing: .04em; }
.cartao .valor { font-size: 1.15rem; font-weight: 800; color: #5A1741; }

/* menu lateral: rosa forte, letras brancas */
[data-testid="stNavSectionHeader"] p { font-family: 'Chewy', cursive !important; text-transform: uppercase;
  font-size: 1.25rem; color: #fff; letter-spacing: .03em; }
[data-testid="stSidebarNavLink"] { border-radius: 12px; }
[data-testid="stSidebarNavLink"] p { color: #fff; font-weight: 800; }
[data-testid="stSidebarNavLink"][aria-current="page"] { background: rgba(255, 255, 255, .30); }
[data-testid="stSidebarNavLink"]:hover { background: rgba(255, 255, 255, .20); }
.usuario { background: rgba(255, 255, 255, .25); border: 2px solid rgba(255, 255, 255, .55); border-radius: 16px;
  padding: 10px 14px; margin-bottom: 10px; font-size: .9rem; color: #fff; }
.usuario span { color: #FFE6F5; font-size: .8rem; word-break: break-all; }
</style>"""


def aplicar_estilo():
    st.markdown(_CSS, unsafe_allow_html=True)


def _e(x) -> str:
    return html.escape(str(x))

def banner(titulo: str = "Confeitaria ERP", subtitulo: str = ""):
    sub = f'<div class="sub">{_e(subtitulo)}</div>' if subtitulo else ""
    st.markdown(
        f'<div class="banner"><div class="titulo">{_e(titulo)}</div>{sub}</div>',
        unsafe_allow_html=True,
    )


def cabecalho(titulo: str, subtitulo: str = "", icone: str = ""):
    st.markdown(
        f'<div class="hero"><div class="hero-icone">{_e(icone)}</div>'
        f"<div><h1>{_e(titulo)}</h1><p>{_e(subtitulo)}</p></div></div>",
        unsafe_allow_html=True,
    )


def secao(titulo: str, detalhe: str = ""):
    extra = f"<small>{_e(detalhe)}</small>" if detalhe else ""
    st.markdown(f'<div class="secao">{_e(titulo)}{extra}</div>', unsafe_allow_html=True)


def badge(texto: str, tom: str = "neutro") -> str:
    """HTML de um selo colorido (tons: ok, aviso, erro, info, neutro)."""
    return f'<span class="badge {tom}">{_e(texto)}</span>'


def alerta(titulo: str, detalhe: str = "", gravidade: str = "baixa"):
    d = f'<div class="d">{_e(detalhe)}</div>' if detalhe else ""
    st.markdown(
        f'<div class="alerta {gravidade}"><div class="t">{_e(titulo)}</div>{d}</div>',
        unsafe_allow_html=True,
    )


def cartao(rotulo: str, valor: str):
    st.markdown(
        f'<div class="cartao"><div class="rotulo">{_e(rotulo)}</div>'
        f'<div class="valor">{_e(valor)}</div></div>',
        unsafe_allow_html=True,
    )


def vazio(mensagem: str, icone: str = "🍰"):
    st.markdown(
        f'<div class="cartao" style="text-align:center;color:#8D6E63">'
        f'<div style="font-size:2rem">{_e(icone)}</div>{_e(mensagem)}</div>',
        unsafe_allow_html=True,
    )


def metricas(itens: list[dict], colunas: int | None = None):
    """Faixa de indicadores. Cada item: rotulo, valor, delta (opcional),
    ajuda (opcional), inverso=True quando 'subir' é ruim (ex.: contas vencidas)."""
    cols = st.columns(colunas or len(itens))
    for col, it in zip(cols, itens):
        col.metric(
            it["rotulo"],
            it["valor"],
            delta=it.get("delta"),
            delta_color="inverse" if it.get("inverso") else "normal",
            help=it.get("ajuda"),
        )


# ---------------- apoio a dados ----------------
def delta_pct(atual: float, anterior: float) -> str | None:
    """Variação percentual formatada (ex.: '+12,5%'), ou None sem base de comparação."""
    if not anterior:
        return None
    return f"{(atual - anterior) / anterior * 100:+.1f}%".replace(".", ",")


def rotulo_mes(d: date) -> str:
    return f"{MESES[d.month - 1]}/{d.year % 100:02d}"


def no_periodo(df: pd.DataFrame, coluna: str, ini: date, fim: date) -> pd.DataFrame:
    if df.empty:
        return df
    datas = pd.to_datetime(df[coluna]).dt.date
    return df[(datas >= ini) & (datas <= fim)]


def estilo_plotly(fig, altura: int = 330, prefixo_y: str = ""):
    fig.update_layout(
        height=altura,
        margin=dict(l=8, r=8, t=28, b=8),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font=dict(family="Segoe UI, Arial, sans-serif", color=COR["cacau"], size=13),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="left", x=0),
        separators=",.",
        hoverlabel=dict(bgcolor="white"),
        colorway=PALETA,
    )
    fig.update_xaxes(showgrid=False, linecolor=COR["borda"])
    fig.update_yaxes(gridcolor="#FFE0F1", zeroline=False, tickprefix=prefixo_y)
    return fig


def grafico(fig):
    st.plotly_chart(fig, width="stretch", config={"displayModeBar": False})