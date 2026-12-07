from services.auth import exigir_acesso

exigir_acesso()  # nenhuma página funciona sem login Google + e-mail autorizado

from datetime import timedelta

import streamlit as st

from services import estoque as svc
from services import insumos as ins_svc
from services import produtos as prod_svc
from services import ui
from services.util import brl, hoje

ui.cabecalho("Estoque", "Saldos, movimentações e ajustes de insumos e produtos acabados", "📦")

if msg := st.session_state.pop("flash", None):
    st.success(msg)

usuario = st.user.email

aba_saldos, aba_mov, aba_ajuste = st.tabs(
    ["📊 Saldos", "🔁 Movimentações", "🛠️ Ajuste / perda"]
)

# ---------- SALDOS ----------
with aba_saldos:
    c1, c2 = st.columns([2, 1])
    tipo = c1.radio(
        "Estoque de", ["Insumos", "Produtos acabados"], horizontal=True, key="saldo_tipo"
    )
    inativos = c2.checkbox("Mostrar inativos", value=False, key="saldo_inativos")

    if tipo == "Insumos":
        df = svc.saldos_insumos()
        vis = df if inativos else df[df["ativo"]]
        if vis.empty:
            st.info("Nenhum insumo cadastrado.")
        else:
            vis = vis.copy()
            vis["situacao"] = vis.apply(
                lambda r: "⚠️ Abaixo do mínimo" if r["saldo"] < r["estoque_minimo"] else "OK",
                axis=1,
            )
            m1, m2 = st.columns(2)
            m1.metric("Itens abaixo do mínimo", int((vis["situacao"] != "OK").sum()))
            m2.metric("Valor estimado em estoque", brl(vis["valor_estoque"].sum()))
            st.dataframe(
                vis[
                    [
                        "nome",
                        "unidade",
                        "saldo",
                        "estoque_minimo",
                        "ultimo_custo",
                        "valor_estoque",
                        "situacao",
                        "ativo",
                    ]
                ],
                hide_index=True,
                width="stretch",
                column_config={
                    "nome": "Insumo",
                    "unidade": "Unidade",
                    "saldo": st.column_config.NumberColumn("Saldo", format="%.3f"),
                    "estoque_minimo": st.column_config.NumberColumn("Mínimo", format="%.3f"),
                    "ultimo_custo": st.column_config.NumberColumn(
                        "Último custo", format="R$ %.2f"
                    ),
                    "valor_estoque": st.column_config.NumberColumn(
                        "Valor em estoque", format="R$ %.2f"
                    ),
                    "situacao": "Situação",
                    "ativo": "Ativo",
                },
            )
            st.caption("O valor em estoque usa o último custo de compra de cada insumo.")
    else:
        df = prod_svc.listar_produtos()
        vis = df if inativos else df[df["ativo"]]
        if vis.empty:
            st.info("Nenhum produto cadastrado.")
        else:
            vis = vis.copy()
            for col in ["saldo", "custo_unitario", "preco_venda"]:
                vis[col] = vis[col].astype(float)
            vis["valor_estoque"] = vis["saldo"] * vis["custo_unitario"]
            vis["situacao"] = vis.apply(
                lambda r: "⚠️ Abaixo do mínimo" if r["saldo"] < r["estoque_minimo"] else "OK",
                axis=1,
            )
            m1, m2 = st.columns(2)
            m1.metric("Itens abaixo do mínimo", int((vis["situacao"] != "OK").sum()))
            m2.metric("Valor estimado em estoque (custo)", brl(vis["valor_estoque"].sum()))
            st.dataframe(
                vis[
                    [
                        "nome",
                        "saldo",
                        "estoque_minimo",
                        "custo_unitario",
                        "valor_estoque",
                        "situacao",
                        "ativo",
                    ]
                ],
                hide_index=True,
                width="stretch",
                column_config={
                    "nome": "Produto",
                    "saldo": st.column_config.NumberColumn("Saldo (un)", format="%.0f"),
                    "estoque_minimo": "Mínimo",
                    "custo_unitario": st.column_config.NumberColumn(
                        "Custo estimado", format="R$ %.2f"
                    ),
                    "valor_estoque": st.column_config.NumberColumn(
                        "Valor em estoque", format="R$ %.2f"
                    ),
                    "situacao": "Situação",
                    "ativo": "Ativo",
                },
            )

# ---------- MOVIMENTAÇÕES ----------
with aba_mov:
    m1, m2, m3 = st.columns(3)
    tipo_m = m1.radio(
        "Movimentações de",
        ["Insumos", "Produtos acabados"],
        horizontal=True,
        key="mov_tipo",
    )
    ini = m2.date_input("De", value=hoje() - timedelta(days=30), key="mov_ini")
    fim = m3.date_input("Até", value=hoje(), key="mov_fim")

    if ini > fim:
        st.error("A data inicial não pode ser depois da final.")
    else:
        mov = svc.movimentacoes("insumo" if tipo_m == "Insumos" else "produto", ini, fim)
        origens = st.multiselect(
            "Origem",
            list(svc.ORIGENS.keys()),
            default=list(svc.ORIGENS.keys()),
            format_func=lambda o: svc.ORIGENS[o],
            key="mov_origens",
        )
        mov = mov[mov["origem"].isin(origens)] if not mov.empty else mov

        if mov.empty:
            st.info("Nenhuma movimentação no período.")
        else:
            vis = mov.copy()
            vis["origem"] = vis["origem"].map(svc.ORIGENS)
            vis["tipo"] = vis["tipo"].map({"entrada": "⬆️ Entrada", "saida": "⬇️ Saída"})
            st.dataframe(
                vis[
                    [
                        "data_hora",
                        "item",
                        "tipo",
                        "quantidade",
                        "unidade",
                        "origem",
                        "origem_id",
                        "motivo",
                        "usuario_email",
                    ]
                ],
                hide_index=True,
                width="stretch",
                column_config={
                    "data_hora": st.column_config.DatetimeColumn(
                        "Data e hora", format="DD/MM/YYYY HH:mm"
                    ),
                    "item": "Item",
                    "tipo": "Tipo",
                    "quantidade": st.column_config.NumberColumn("Quantidade", format="%.3f"),
                    "unidade": "Unidade",
                    "origem": "Origem",
                    "origem_id": "Nº origem",
                    "motivo": "Motivo",
                    "usuario_email": "Registrada por",
                },
            )
            st.download_button(
                "Baixar movimentações (CSV)",
                data=mov.to_csv(index=False).encode("utf-8-sig"),
                file_name="movimentacoes_estoque.csv",
                mime="text/csv",
            )
            st.caption("Mostra no máximo as 2000 movimentações mais recentes do período.")

# ---------- AJUSTE / PERDA ----------
with aba_ajuste:
    st.caption(
        "Use para registrar inventário (contagem), correções e perdas. "
        "O saldo nunca é editado: cada lançamento vira uma movimentação com motivo."
    )
    item_tipo = st.radio(
        "Item", ["Insumo", "Produto"], horizontal=True, key="ajuste_item_tipo"
    )
    eh_insumo = item_tipo == "Insumo"

    itens = ins_svc.listar_insumos() if eh_insumo else prod_svc.listar_produtos()

    if itens.empty:
        st.info("Nenhum item cadastrado.")
    else:
        nomes = dict(zip(itens["id"], itens["nome"]))
        saldos = dict(zip(itens["id"], itens["saldo"]))
        ativos = dict(zip(itens["id"], itens["ativo"]))
        unidades = (
            dict(zip(itens["id"], itens["unidade"]))
            if eh_insumo
            else {i: "un" for i in itens["id"]}
        )

        item_id = int(
            st.selectbox(
                item_tipo,
                list(nomes.keys()),
                format_func=lambda i: (
                    f"{nomes[i]}{'' if ativos[i] else ' (inativo)'} — "
                    f"saldo {float(saldos[i]):.3f} {unidades[i]}"
                ),
                key=f"ajuste_item_{item_tipo}",
            )
        )

        with st.form(f"form_ajuste_{item_tipo}", clear_on_submit=True):
            lanc = st.selectbox(
                "Lançamento",
                list(svc.LANCAMENTOS.keys()),
                format_func=lambda k: svc.LANCAMENTOS[k][0],
            )
            if eh_insumo:
                qtd = st.number_input(
                    f"Quantidade ({unidades[item_id]})",
                    min_value=0.0,
                    step=0.5,
                    format="%.3f",
                )
            else:
                qtd = st.number_input("Quantidade (un)", min_value=0, step=1)
            motivo = st.text_input(
                "Motivo (obrigatório)",
                placeholder="ex.: contagem inicial, validade vencida, bolo queimado",
            )
            data_mov = st.date_input("Data", value=hoje(), max_value=hoje())
            enviar = st.form_submit_button("Registrar lançamento", type="primary")

        if enviar:
            try:
                svc.registrar_ajuste(
                    "insumo" if eh_insumo else "produto",
                    item_id,
                    lanc,
                    float(qtd),
                    motivo,
                    data_mov,
                    usuario,
                )
                st.session_state["flash"] = (
                    f"Lançamento registrado: {svc.LANCAMENTOS[lanc][0].lower()} "
                    f"de {nomes[item_id]}."
                )
                st.rerun()
            except ValueError as e:
                st.error(str(e))
