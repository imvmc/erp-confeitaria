from datetime import date
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import text

from db.conexao import consultar, get_engine, registrar_log
from services.util import hoje, momento

CENT = Decimal("0.01")
MILI = Decimal("0.001")


# ---------------- consultas ----------------
def calcular_necessidade(produto_id: int, quantidade: int):
    """Insumos necessários para produzir `quantidade` unidades, com o saldo atual."""
    return consultar(
        """
        SELECT i.id AS insumo_id, i.nome, i.unidade,
               r.quantidade AS por_unidade,
               ROUND(r.quantidade * :q, 3) AS necessario,
               COALESCE(v.saldo, 0) AS saldo
        FROM receita_itens r
        JOIN insumos i ON i.id = r.insumo_id
        LEFT JOIN v_estoque_insumos v ON v.id = i.id
        WHERE r.produto_id = :p
        ORDER BY i.nome
        """,
        {"p": produto_id, "q": int(quantidade)},
    )


def listar_producoes():
    return consultar(
        """
        SELECT p.id,
               (p.created_at AT TIME ZONE 'America/Recife')::date AS data,
               pr.nome AS produto, p.quantidade, p.custo_total,
               ROUND(p.custo_total / p.quantidade, 2) AS custo_unitario,
               p.status, p.usuario_email
        FROM producoes p
        JOIN produtos pr ON pr.id = p.produto_id
        ORDER BY p.created_at DESC, p.id DESC
        """
    )


def consumo_da_producao(producao_id: int):
    """Insumos efetivamente consumidos, lidos das movimentações de saída."""
    return consultar(
        """
        SELECT m.insumo_id, i.nome, i.unidade, m.quantidade
        FROM mov_estoque_insumos m
        JOIN insumos i ON i.id = m.insumo_id
        WHERE m.origem = 'producao' AND m.origem_id = :p AND m.tipo = 'saida'
        ORDER BY i.nome
        """,
        {"p": producao_id},
    )


def _custo_unitario(conn, insumo_id: int, data: date) -> Decimal:
    """Último custo de compra do insumo até a data da produção.

    Se não houver compra até a data, usa a compra mais recente; sem
    nenhuma compra, o custo é zero.
    """
    q_ate_data = text(
        """
        SELECT ci.custo_unitario
        FROM compra_itens ci JOIN compras c ON c.id = ci.compra_id
        WHERE ci.insumo_id = :i AND c.status = 'recebida' AND c.data_compra <= :d
        ORDER BY c.data_compra DESC, c.id DESC, ci.id DESC LIMIT 1
        """
    )
    custo = conn.execute(q_ate_data, {"i": insumo_id, "d": data}).scalar()
    if custo is None:
        custo = conn.execute(
            text(
                """
                SELECT ci.custo_unitario
                FROM compra_itens ci JOIN compras c ON c.id = ci.compra_id
                WHERE ci.insumo_id = :i AND c.status = 'recebida'
                ORDER BY c.data_compra DESC, c.id DESC, ci.id DESC LIMIT 1
                """
            ),
            {"i": insumo_id},
        ).scalar()
    return Decimal(str(custo)) if custo is not None else Decimal("0")


# ---------------- registrar ----------------
def registrar_producao(
    produto_id: int, quantidade: int, data_producao: date, usuario: str
):
    """Retorna (producao_id, custo_total)."""
    # ---- regras de negócio ----
    if int(quantidade) <= 0:
        raise ValueError("A quantidade a produzir deve ser maior que zero.")
    if data_producao > hoje():
        raise ValueError("A data da produção não pode ser futura.")

    prod = consultar(
        "SELECT nome, ativo FROM produtos WHERE id = :i", {"i": produto_id}
    )
    if prod.empty or not bool(prod.iloc[0]["ativo"]):
        raise ValueError("Produto inválido ou inativo.")

    receita = consultar(
        """
        SELECT r.insumo_id, i.nome, i.unidade, r.quantidade
        FROM receita_itens r JOIN insumos i ON i.id = r.insumo_id
        WHERE r.produto_id = :p
        """,
        {"p": produto_id},
    )
    if receita.empty:
        raise ValueError(
            "Este produto não tem receita. Monte a receita em Produtos e receitas."
        )

    qtd = int(quantidade)
    ts = momento(data_producao)

    # ---- uma única transação: ou grava tudo, ou nada ----
    with get_engine().begin() as conn:
        consumos = []
        faltas = []
        custo_total = Decimal("0")

        for _, r in receita.iterrows():
            insumo_id = int(r["insumo_id"])
            # trava a linha do insumo: evita duas produções gastando o mesmo saldo
            conn.execute(
                text("SELECT id FROM insumos WHERE id = :i FOR UPDATE"),
                {"i": insumo_id},
            )
            saldo = Decimal(
                str(
                    conn.execute(
                        text("SELECT COALESCE(saldo, 0) FROM v_estoque_insumos WHERE id = :i"),
                        {"i": insumo_id},
                    ).scalar()
                )
            )
            necessario = (Decimal(str(r["quantidade"])) * qtd).quantize(MILI, ROUND_HALF_UP)
            if necessario <= 0:
                raise ValueError(
                    f"Quantidade de '{r['nome']}' muito pequena para este lote. "
                    "Aumente a quantidade a produzir."
                )
            if saldo < necessario:
                faltas.append(
                    f"{r['nome']}: precisa de {necessario} {r['unidade']}, "
                    f"há {saldo} {r['unidade']}"
                )
            custo = _custo_unitario(conn, insumo_id, data_producao)
            custo_total += (necessario * custo).quantize(CENT, ROUND_HALF_UP)
            consumos.append((insumo_id, necessario))

        if faltas:
            raise ValueError("Estoque insuficiente de insumos: " + "; ".join(faltas) + ".")

        producao_id = conn.execute(
            text(
                """
                INSERT INTO producoes
                    (produto_id, quantidade, custo_total, usuario_email, created_at)
                VALUES (:p, :q, :c, :u, COALESCE(:ts, now()))
                RETURNING id
                """
            ),
            {"p": produto_id, "q": qtd, "c": custo_total, "u": usuario, "ts": ts},
        ).scalar()

        # Integração com ESTOQUE (insumos): saída do que foi consumido
        for insumo_id, necessario in consumos:
            conn.execute(
                text(
                    """
                    INSERT INTO mov_estoque_insumos
                        (insumo_id, tipo, quantidade, origem, origem_id,
                         usuario_email, created_at)
                    VALUES (:i, 'saida', :q, 'producao', :p, :u, COALESCE(:ts, now()))
                    """
                ),
                {"i": insumo_id, "q": necessario, "p": producao_id, "u": usuario, "ts": ts},
            )

        # Integração com ESTOQUE (produto acabado): entrada do lote
        conn.execute(
            text(
                """
                INSERT INTO mov_estoque_produtos
                    (produto_id, tipo, quantidade, origem, origem_id,
                     usuario_email, created_at)
                VALUES (:p, 'entrada', :q, 'producao', :pid, :u, COALESCE(:ts, now()))
                """
            ),
            {"p": produto_id, "q": qtd, "pid": producao_id, "u": usuario, "ts": ts},
        )

        registrar_log(
            conn,
            usuario,
            "producao_registrada",
            f"producao={producao_id} produto={produto_id} qtd={qtd} custo={custo_total}",
        )

    return producao_id, custo_total


# ---------------- cancelar ----------------
def cancelar_producao(producao_id: int, usuario: str):
    p = consultar(
        "SELECT produto_id, quantidade, status FROM producoes WHERE id = :i",
        {"i": producao_id},
    )
    if p.empty:
        raise ValueError("Produção não encontrada.")
    p = p.iloc[0]
    if p["status"] != "concluida":
        raise ValueError("Essa produção já está cancelada.")

    produto_id = int(p["produto_id"])
    qtd = int(p["quantidade"])

    # Regra: só estorna se o lote ainda estiver em estoque
    saldo = consultar(
        "SELECT COALESCE(saldo, 0) AS saldo FROM v_estoque_produtos WHERE id = :i",
        {"i": produto_id},
    ).iloc[0]["saldo"]
    if Decimal(str(saldo)) < qtd:
        raise ValueError(
            "Não é possível cancelar: parte do lote já foi vendida ou baixada do estoque."
        )

    consumo = consumo_da_producao(producao_id)

    with get_engine().begin() as conn:
        conn.execute(
            text("UPDATE producoes SET status = 'cancelada' WHERE id = :i"),
            {"i": producao_id},
        )
        # movimentações INVERSAS (o histórico original é preservado)
        for _, c in consumo.iterrows():
            conn.execute(
                text(
                    """
                    INSERT INTO mov_estoque_insumos
                        (insumo_id, tipo, quantidade, origem, origem_id, usuario_email)
                    VALUES (:i, 'entrada', :q, 'producao', :p, :u)
                    """
                ),
                {
                    "i": int(c["insumo_id"]),
                    "q": Decimal(str(c["quantidade"])),
                    "p": producao_id,
                    "u": usuario,
                },
            )
        conn.execute(
            text(
                """
                INSERT INTO mov_estoque_produtos
                    (produto_id, tipo, quantidade, origem, origem_id, usuario_email)
                VALUES (:p, 'saida', :q, 'producao', :pid, :u)
                """
            ),
            {"p": produto_id, "q": qtd, "pid": producao_id, "u": usuario},
        )
        registrar_log(conn, usuario, "producao_cancelada", f"producao={producao_id}")