from datetime import date
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import text

from db.conexao import consultar, get_engine, registrar_log
from services.util import brl, hoje, momento

CENT = Decimal("0.01")

FORMAS = {
    "pix": "Pix",
    "dinheiro": "Dinheiro",
    "cartao": "Cartão",
    "fiado": "Fiado (a prazo)",
}


# ---------------- consultas ----------------
def listar_vendas():
    return consultar(
        """
        SELECT v.id, v.data_venda,
               COALESCE(c.nome, 'Consumidor final') AS cliente,
               v.forma_pagamento, v.total, v.status,
               cr.status AS status_recebimento, cr.vencimento,
               v.usuario_email
        FROM vendas v
        LEFT JOIN clientes c ON c.id = v.cliente_id
        LEFT JOIN contas_receber cr ON cr.venda_id = v.id
        ORDER BY v.data_venda DESC, v.id DESC
        """
    )


def itens_da_venda(venda_id: int):
    return consultar(
        """
        SELECT vi.produto_id, p.nome, vi.quantidade, vi.preco_unitario,
               ROUND(vi.quantidade * vi.preco_unitario, 2) AS subtotal
        FROM venda_itens vi
        JOIN produtos p ON p.id = vi.produto_id
        WHERE vi.venda_id = :v
        ORDER BY p.nome
        """,
        {"v": venda_id},
    )


def comprovante_texto(venda_id: int) -> str:
    v = consultar(
        """
        SELECT v.id, v.data_venda, COALESCE(c.nome, 'Consumidor final') AS cliente,
               v.forma_pagamento, v.total, v.status, v.usuario_email,
               cr.vencimento
        FROM vendas v
        LEFT JOIN clientes c ON c.id = v.cliente_id
        LEFT JOIN contas_receber cr ON cr.venda_id = v.id
        WHERE v.id = :i
        """,
        {"i": venda_id},
    )
    if v.empty:
        raise ValueError("Venda não encontrada.")
    v = v.iloc[0]
    itens = itens_da_venda(venda_id)

    linhas = [
        "CONFEITARIA ERP",
        "COMPROVANTE DE VENDA",
        "=" * 44,
        f"Venda nº {v['id']}" + ("  (CANCELADA)" if v["status"] == "cancelada" else ""),
        f"Data: {v['data_venda'].strftime('%d/%m/%Y')}",
        f"Cliente: {v['cliente']}",
        f"Pagamento: {FORMAS.get(v['forma_pagamento'], v['forma_pagamento'])}",
    ]
    if v["forma_pagamento"] == "fiado" and v["vencimento"] is not None:
        linhas.append(f"Vencimento: {v['vencimento'].strftime('%d/%m/%Y')}")
    linhas.append("-" * 44)
    for _, it in itens.iterrows():
        desc = f"{int(it['quantidade'])}x {it['nome']}"[:26]
        linhas.append(f"{desc:<26}{brl(it['subtotal']):>18}")
    linhas += [
        "-" * 44,
        f"{'TOTAL':<26}{brl(v['total']):>18}",
        "=" * 44,
        f"Atendido por: {v['usuario_email']}",
    ]
    return "\n".join(linhas)


# ---------------- registrar ----------------
def registrar_venda(
    cliente_id: int | None,
    data_venda: date,
    forma_pagamento: str,
    vencimento: date,
    itens: list[tuple[int, int, float]],
    usuario: str,
):
    """itens = [(produto_id, quantidade, preco_unitario), ...]. Retorna (id, total)."""
    # ---- regras de negócio ----
    if not itens:
        raise ValueError("Adicione ao menos um item à venda.")
    if forma_pagamento not in FORMAS:
        raise ValueError("Forma de pagamento inválida.")
    if data_venda > hoje():
        raise ValueError("A data da venda não pode ser futura.")

    if forma_pagamento == "fiado":
        if cliente_id is None:
            raise ValueError("Venda fiado exige um cliente cadastrado.")
        if vencimento < data_venda:
            raise ValueError("O vencimento não pode ser anterior à data da venda.")
    else:
        vencimento = data_venda  # pago na hora

    if cliente_id is not None:
        cli = consultar("SELECT ativo FROM clientes WHERE id = :i", {"i": cliente_id})
        if cli.empty or not bool(cli.iloc[0]["ativo"]):
            raise ValueError("Cliente inválido ou inativo.")

    ids = [int(i[0]) for i in itens]
    if len(set(ids)) != len(ids):
        raise ValueError("Há produtos repetidos na venda.")

    linhas = []
    total = Decimal("0")
    for produto_id, qtd, preco in itens:
        qtd = int(qtd)
        preco = Decimal(str(preco)).quantize(CENT, ROUND_HALF_UP)
        if qtd <= 0:
            raise ValueError("A quantidade de cada item deve ser maior que zero.")
        if preco < 0:
            raise ValueError("O preço unitário não pode ser negativo.")

        prod = consultar(
            "SELECT nome, ativo FROM produtos WHERE id = :i", {"i": int(produto_id)}
        )
        if prod.empty or not bool(prod.iloc[0]["ativo"]):
            raise ValueError("A venda contém um produto inválido ou inativo.")

        total += (qtd * preco).quantize(CENT, ROUND_HALF_UP)
        linhas.append((int(produto_id), prod.iloc[0]["nome"], qtd, preco))

    ts = momento(data_venda)
    pago = forma_pagamento != "fiado"

    # ---- uma única transação: ou grava tudo, ou nada ----
    with get_engine().begin() as conn:
        faltas = []
        for produto_id, nome, qtd, _ in linhas:
            # trava a linha do produto: evita duas vendas vendendo o mesmo estoque
            conn.execute(
                text("SELECT id FROM produtos WHERE id = :i FOR UPDATE"),
                {"i": produto_id},
            )
            saldo = Decimal(
                str(
                    conn.execute(
                        text("SELECT COALESCE(saldo, 0) FROM v_estoque_produtos WHERE id = :i"),
                        {"i": produto_id},
                    ).scalar()
                )
            )
            if saldo < qtd:
                faltas.append(f"{nome}: pedido {qtd}, em estoque {int(saldo)}")
        if faltas:
            raise ValueError("Estoque insuficiente: " + "; ".join(faltas) + ".")

        venda_id = conn.execute(
            text(
                """
                INSERT INTO vendas
                    (cliente_id, data_venda, forma_pagamento, total, status,
                     usuario_email, created_at)
                VALUES (:c, :d, :f, :t, 'concluida', :u, COALESCE(:ts, now()))
                RETURNING id
                """
            ),
            {
                "c": cliente_id,
                "d": data_venda,
                "f": forma_pagamento,
                "t": total,
                "u": usuario,
                "ts": ts,
            },
        ).scalar()

        for produto_id, _, qtd, preco in linhas:
            conn.execute(
                text(
                    "INSERT INTO venda_itens (venda_id, produto_id, quantidade, preco_unitario) "
                    "VALUES (:v, :p, :q, :k)"
                ),
                {"v": venda_id, "p": produto_id, "q": qtd, "k": preco},
            )
            # Integração com ESTOQUE: saída do produto acabado
            conn.execute(
                text(
                    """
                    INSERT INTO mov_estoque_produtos
                        (produto_id, tipo, quantidade, origem, origem_id,
                         usuario_email, created_at)
                    VALUES (:p, 'saida', :q, 'venda', :v, :u, COALESCE(:ts, now()))
                    """
                ),
                {"p": produto_id, "q": qtd, "v": venda_id, "u": usuario, "ts": ts},
            )

        # Integração com FINANCEIRO: conta a receber
        conn.execute(
            text(
                """
                INSERT INTO contas_receber
                    (venda_id, valor, vencimento, status, recebido_em, created_at)
                VALUES (:v, :valor, :venc, :st,
                        CASE WHEN :pago THEN COALESCE(:ts, now()) END,
                        COALESCE(:ts, now()))
                """
            ),
            {
                "v": venda_id,
                "valor": total,
                "venc": vencimento,
                "st": "paga" if pago else "aberta",
                "pago": pago,
                "ts": ts,
            },
        )

        registrar_log(
            conn,
            usuario,
            "venda_registrada",
            f"venda={venda_id} cliente={cliente_id} forma={forma_pagamento} "
            f"total={total} data={data_venda}",
        )

    return venda_id, total


# ---------------- cancelar ----------------
def cancelar_venda(venda_id: int, usuario: str):
    venda = consultar(
        "SELECT status, forma_pagamento FROM vendas WHERE id = :i", {"i": venda_id}
    )
    if venda.empty:
        raise ValueError("Venda não encontrada.")
    venda = venda.iloc[0]
    if venda["status"] != "concluida":
        raise ValueError("Essa venda já está cancelada.")

    conta = consultar(
        "SELECT status FROM contas_receber WHERE venda_id = :i", {"i": venda_id}
    )
    # Regra: venda a prazo já recebida não pode ser cancelada
    if (
        venda["forma_pagamento"] == "fiado"
        and not conta.empty
        and conta.iloc[0]["status"] == "paga"
    ):
        raise ValueError(
            "Não é possível cancelar: a conta a receber desta venda fiado já foi recebida."
        )

    itens = itens_da_venda(venda_id)

    with get_engine().begin() as conn:
        conn.execute(
            text("UPDATE vendas SET status = 'cancelada' WHERE id = :i"),
            {"i": venda_id},
        )
        conn.execute(
            text("UPDATE contas_receber SET status = 'cancelada' WHERE venda_id = :i"),
            {"i": venda_id},
        )
        for _, it in itens.iterrows():
            # movimentação INVERSA (o histórico original é preservado)
            conn.execute(
                text(
                    """
                    INSERT INTO mov_estoque_produtos
                        (produto_id, tipo, quantidade, origem, origem_id, usuario_email)
                    VALUES (:p, 'entrada', :q, 'venda', :v, :u)
                    """
                ),
                {
                    "p": int(it["produto_id"]),
                    "q": int(it["quantidade"]),
                    "v": venda_id,
                    "u": usuario,
                },
            )
        registrar_log(conn, usuario, "venda_cancelada", f"venda={venda_id}")