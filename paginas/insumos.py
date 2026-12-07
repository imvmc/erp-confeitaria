from services.auth import exigir_acesso

exigir_acesso()  # nenhuma página funciona sem login Google + e-mail autorizado

import plotly.graph_objects as go
import streamlit as st

from services import estoque as est_svc
from services import insumos as svc
from services import ui
from services.util import brl, hoje

from datetime import timedelta

ui.cabecalho("Insumos", "Matérias-primas: estoque, mínimos, custos e histórico de compras", "🥚")

# Mensagem de sucesso que sobrevive ao st.rerun()
if msg := st.session_state.pop("flash", None):
    st.success(msg)

usuario = st.user.email
df = est_svc.saldos_insumos()   # id, nome, unidade, saldo, mínimo, último custo, valor...


def situacao(r) -> str:
    if r["saldo"] <= 0:
        return "🔴 Sem estoque"
    if r["saldo"] < r["estoque_minimo"]:
        return "🟠 Abaixo do mínimo"
    if r["saldo"] < r["estoque_minimo"] * 1.25:
        return "🟡 Perto do mínimo"
    return "🟢 OK"


ativos = df[df["ativo"]]
if not df.empty:
    sit = df.apply(situacao, axis=1)
    ui.metricas([
        dict(rotulo="Insumos ativos", valor=len(ativos)),
        dict(rotulo="Abaixo do mínimo", valor=int(sit[df["ativo"]].str.contains("Abaixo|Sem").sum()),
             inverso=True, ajuda="Insumos com saldo menor que o estoque mínimo."),
        dict(rotulo="Valor em estoque", valor=brl(ativos["valor_estoque"].sum()),
             ajuda="Saldo × último custo de compra."),
        dict(rotulo="Custo médio por item", valor=brl(ativos["ultimo_custo"].mean() if len(ativos) else 0)),
    ])
    st.write("")

aba_lista, aba_ficha, aba_novo, aba_editar = st.tabs(
    ["📋 Lista", "🔎 Ficha do insumo", "➕ Novo insumo", "✏️ Editar"]
)

# ---------- LISTA ----------
with aba_lista:
    c1, c2, c3 = st.columns([2, 2, 1])
    busca = c1.text_input("Buscar", placeholder="Digite parte do nome", key="ins_busca")
    filtro = c2.segmented_control(
        "Situação", ["Todos", "Precisam de compra", "OK"], default="Todos", key="ins_filtro"
    )
    mostrar_inativos = c3.checkbox("Mostrar inativos", value=False)

    vis = df if mostrar_inativos else ativos
    if vis.empty:
        ui.vazio("Nenhum insumo cadastrado ainda. Use a aba “Novo insumo”.", "🥚")
    else:
        vis = vis.copy()
        vis["situacao"] = vis.apply(situacao, axis=1)
        vis["nivel"] = vis.apply(
            lambda r: 1.0 if r["estoque_minimo"] <= 0
            else max(0.0, min(1.0, r["saldo"] / (2 * r["estoque_minimo"]))),
            axis=1,
        )
        if busca:
            vis = vis[vis["nome"].str.contains(busca, case=False, na=False)]
        if filtro == "Precisam de compra":
            vis = vis[vis["situacao"].str.contains("Abaixo|Sem|Perto")]
        elif filtro == "OK":
            vis = vis[vis["situacao"] == "🟢 OK"]

        st.dataframe(
            vis[["nome", "unidade", "saldo", "nivel", "estoque_minimo", "ultimo_custo",
                 "valor_estoque", "situacao", "ativo"]],
            hide_index=True,
            width="stretch",
            column_config={
                "nome": "Insumo",
                "unidade": "Unid.",
                "saldo": st.column_config.NumberColumn("Saldo", format="%.2f"),
                "nivel": st.column_config.ProgressColumn(
                    "Nível", min_value=0, max_value=1, format="percent",
                    help="100% = o dobro do estoque mínimo ou mais."),
                "estoque_minimo": st.column_config.NumberColumn("Mínimo", format="%.2f"),
                "ultimo_custo": st.column_config.NumberColumn("Último custo", format="R$ %.2f"),
                "valor_estoque": st.column_config.NumberColumn("Valor em estoque", format="R$ %.2f"),
                "situacao": "Situação",
                "ativo": "Ativo",
            },
        )
        st.caption(f"{len(vis)} insumo(s) exibido(s).")

# ---------- FICHA ----------
with aba_ficha:
    if ativos.empty:
        ui.vazio("Cadastre um insumo para ver a ficha.", "🥚")
    else:
        nomes = dict(zip(ativos["id"], ativos["nome"]))
        iid = int(st.selectbox("Insumo", list(nomes.keys()), format_func=lambda i: nomes[i],
                               key="ins_ficha"))
        r = df[df["id"] == iid].iloc[0]
        ficha = svc.ficha_insumo(iid)
        hist = ficha["historico"].copy()

        diario = ficha["consumo_30d"] / 30
        cobertura = f"{r['saldo'] / diario:.0f} dias" if diario > 0 else "—"
        variacao = None
        if len(hist) >= 2:
            primeiro = float(hist.iloc[0]["custo_unitario"])
            ultimo = float(hist.iloc[-1]["custo_unitario"])
            variacao = ui.delta_pct(ultimo, primeiro)

        ui.metricas([
            dict(rotulo="Saldo atual", valor=f"{r['saldo']:.2f} {r['unidade']}"),
            dict(rotulo="Estoque mínimo", valor=f"{r['estoque_minimo']:.2f} {r['unidade']}"),
            dict(rotulo="Cobertura estimada", valor=cobertura,
                 ajuda="Quantos dias o saldo dura, pelo consumo médio dos últimos 30 dias."),
            dict(rotulo="Último custo", valor=brl(r["ultimo_custo"]), delta=variacao, inverso=True,
                 ajuda="Variação desde a primeira compra registrada."),
        ])
        st.markdown(ui.badge(situacao(r).split(" ", 1)[1], "ok" if "OK" in situacao(r) else "aviso"),
                    unsafe_allow_html=True)

        esq, dir_ = st.columns([3, 2])
        with esq:
            ui.secao("Evolução do custo de compra")
            if hist.empty:
                ui.vazio("Este insumo ainda não foi comprado.", "🛒")
            else:
                hist["custo_unitario"] = hist["custo_unitario"].astype(float)
                fig = go.Figure(go.Scatter(
                    x=hist["data_compra"], y=hist["custo_unitario"], mode="lines+markers",
                    line=dict(color=ui.COR["primaria"], width=3), marker=dict(size=7),
                    customdata=hist["fornecedor"],
                    hovertemplate="%{x|%d/%m/%Y}<br>R$ %{y:,.2f}<br>%{customdata}<extra></extra>",
                ))
                ui.grafico(ui.estilo_plotly(fig, 300, "R$ "))
        with dir_:
            ui.secao("Onde é usado")
            uso = ficha["usado_em"].copy()
            if uso.empty:
                ui.vazio("Nenhuma receita usa este insumo.", "📝")
            else:
                uso["quantidade"] = uso["quantidade"].astype(float)
                st.dataframe(
                    uso, hide_index=True, width="stretch",
                    column_config={
                        "produto": "Produto",
                        "quantidade": st.column_config.NumberColumn(
                            f"Qtd. por unidade ({r['unidade']})", format="%.4f"),
                    },
                )

        ui.secao("Últimas movimentações", "60 dias")
        mov = est_svc.movimentacoes("insumo", hoje() - timedelta(days=60), hoje())
        mov = mov[mov["item"] == r["nome"]].head(10).copy()
        if mov.empty:
            ui.vazio("Sem movimentações nos últimos 60 dias.", "📦")
        else:
            mov["origem"] = mov["origem"].map(est_svc.ORIGENS)
            mov["tipo"] = mov["tipo"].map({"entrada": "⬆️ Entrada", "saida": "⬇️ Saída"})
            st.dataframe(
                mov[["data_hora", "tipo", "quantidade", "origem", "motivo"]],
                hide_index=True, width="stretch",
                column_config={
                    "data_hora": st.column_config.DatetimeColumn("Data e hora", format="DD/MM/YYYY HH:mm"),
                    "tipo": "Tipo",
                    "quantidade": st.column_config.NumberColumn("Quantidade", format="%.3f"),
                    "origem": "Origem",
                    "motivo": "Motivo",
                },
            )

# ---------- NOVO ----------
with aba_novo:
    with st.form("form_novo", clear_on_submit=True):
        nome = st.text_input("Nome do insumo")
        c1, c2 = st.columns(2)
        unidade = c1.selectbox("Unidade de medida", svc.UNIDADES)
        minimo = c2.number_input("Estoque mínimo", min_value=0.0, step=0.5, format="%.3f")
        salvar = st.form_submit_button("Cadastrar", type="primary")

    if salvar:
        try:
            svc.criar_insumo(nome, unidade, minimo, usuario)
            st.session_state["flash"] = f"Insumo '{nome.strip()}' cadastrado."
            st.rerun()
        except ValueError as e:
            st.error(str(e))

# ---------- EDITAR ----------
with aba_editar:
    if df.empty:
        ui.vazio("Cadastre um insumo primeiro.", "🥚")
    else:
        nomes = dict(zip(df["id"], df["nome"]))
        escolhido = int(
            st.selectbox("Insumo", list(nomes.keys()), format_func=lambda i: nomes[i],
                         key="ins_editar")
        )
        atual = df[df["id"] == escolhido].iloc[0]

        with st.form(f"form_editar_{escolhido}"):
            novo_nome = st.text_input("Nome do insumo", value=atual["nome"])
            c1, c2 = st.columns(2)
            nova_un = c1.selectbox(
                "Unidade de medida", svc.UNIDADES,
                index=svc.UNIDADES.index(atual["unidade"]),
            )
            novo_min = c2.number_input(
                "Estoque mínimo", min_value=0.0, step=0.5, format="%.3f",
                value=float(atual["estoque_minimo"]),
            )
            ativo = st.checkbox("Ativo", value=bool(atual["ativo"]))
            atualizar = st.form_submit_button("Salvar alterações", type="primary")

        if atualizar:
            try:
                svc.atualizar_insumo(escolhido, novo_nome, nova_un, novo_min, ativo, usuario)
                st.session_state["flash"] = "Insumo atualizado."
                st.rerun()
            except ValueError as e:
                st.error(str(e))