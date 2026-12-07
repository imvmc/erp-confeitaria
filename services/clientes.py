import pandas as pd
from sqlalchemy import text

from db.conexao import consultar, get_engine, registrar_log
from services.util import hoje


def listar_clientes():
    return consultar(
        "SELECT id, nome, telefone, email, ativo FROM clientes ORDER BY nome"
    )


def _nome_existe(nome: str, ignorar_id: int = -1) -> bool:
    df = consultar(
        "SELECT 1 FROM clientes WHERE lower(nome) = lower(:n) AND id <> :i",
        {"n": nome, "i": ignorar_id},
    )
    return not df.empty


def _limpar(valor: str | None) -> str | None:
    valor = (valor or "").strip()
    return valor or None


def _validar(nome: str, email: str | None):
    if not nome:
        raise ValueError("Informe o nome do cliente.")
    if email and ("@" not in email or "." not in email.split("@")[-1]):
        raise ValueError("E-mail inválido.")


def criar_cliente(nome: str, telefone: str, email: str, usuario: str) -> int:
    nome = nome.strip()
    email = _limpar(email)
    _validar(nome, email)
    if _nome_existe(nome):
        raise ValueError(f"Já existe um cliente chamado '{nome}'.")

    with get_engine().begin() as conn:
        novo_id = conn.execute(
            text(
                "INSERT INTO clientes (nome, telefone, email) "
                "VALUES (:n, :t, :e) RETURNING id"
            ),
            {"n": nome, "t": _limpar(telefone), "e": email},
        ).scalar()
        registrar_log(conn, usuario, "cliente_criado", f"id={novo_id} nome={nome}")
    return novo_id


def atualizar_cliente(
    cliente_id: int, nome: str, telefone: str, email: str, ativo: bool, usuario: str
):
    nome = nome.strip()
    email = _limpar(email)
    _validar(nome, email)
    if _nome_existe(nome, ignorar_id=cliente_id):
        raise ValueError(f"Já existe outro cliente chamado '{nome}'.")

    # Regra: não inativar cliente com contas a receber em aberto
    if not ativo:
        abertas = consultar(
            """
            SELECT COUNT(*) AS n
            FROM contas_receber cr
            JOIN vendas v ON v.id = cr.venda_id
            WHERE v.cliente_id = :i AND cr.status = 'aberta'
            """,
            {"i": cliente_id},
        ).iloc[0]["n"]
        if int(abertas) > 0:
            raise ValueError(
                "Não é possível inativar um cliente com contas a receber em aberto."
            )

    with get_engine().begin() as conn:
        conn.execute(
            text(
                "UPDATE clientes SET nome=:n, telefone=:t, email=:e, ativo=:a "
                "WHERE id=:i"
            ),
            {
                "n": nome,
                "t": _limpar(telefone),
                "e": email,
                "a": ativo,
                "i": cliente_id,
            },
        )
        registrar_log(conn, usuario, "cliente_atualizado", f"id={cliente_id} nome={nome}")


def listar_clientes_detalhado() -> pd.DataFrame:
    """Clientes com histórico de compras e situação das contas a receber."""
    df = consultar(
        """
        SELECT c.id, c.nome, c.telefone, c.email, c.ativo,
               COUNT(v.id) FILTER (WHERE v.status = 'concluida') AS compras,
               COALESCE(SUM(v.total) FILTER (WHERE v.status = 'concluida'), 0) AS total_gasto,
               MAX(v.data_venda) FILTER (WHERE v.status = 'concluida') AS ultima_compra,
               COALESCE((SELECT SUM(cr.valor) FROM contas_receber cr
                           JOIN vendas v2 ON v2.id = cr.venda_id
                          WHERE v2.cliente_id = c.id AND cr.status = 'aberta'), 0) AS em_aberto,
               COALESCE((SELECT SUM(cr.valor) FROM contas_receber cr
                           JOIN vendas v2 ON v2.id = cr.venda_id
                          WHERE v2.cliente_id = c.id AND cr.status = 'aberta'
                            AND cr.vencimento < :hoje), 0) AS vencido
        FROM clientes c
        LEFT JOIN vendas v ON v.cliente_id = c.id
        GROUP BY c.id
        ORDER BY c.nome
        """,
        {"hoje": hoje()},
    )
    for col in ["total_gasto", "em_aberto", "vencido"]:
        df[col] = df[col].astype(float)
    df["compras"] = df["compras"].astype(int)
    df["ultima_compra"] = pd.to_datetime(df["ultima_compra"]).dt.date
    return df


def ficha_cliente(cliente_id: int) -> dict:
    """Histórico, produtos favoritos e gasto mensal de um cliente."""
    historico = consultar(
        """
        SELECT v.id, v.data_venda, v.forma_pagamento, v.total, v.status,
               cr.status AS status_recebimento, cr.vencimento
        FROM vendas v LEFT JOIN contas_receber cr ON cr.venda_id = v.id
        WHERE v.cliente_id = :c
        ORDER BY v.data_venda DESC, v.id DESC LIMIT 15
        """,
        {"c": cliente_id},
    )
    favoritos = consultar(
        """
        SELECT p.nome, SUM(vi.quantidade) AS unidades,
               SUM(vi.quantidade * vi.preco_unitario) AS receita
        FROM venda_itens vi
        JOIN vendas v ON v.id = vi.venda_id
        JOIN produtos p ON p.id = vi.produto_id
        WHERE v.cliente_id = :c AND v.status = 'concluida'
        GROUP BY p.nome ORDER BY receita DESC LIMIT 5
        """,
        {"c": cliente_id},
    )
    mensal = consultar(
        """
        SELECT date_trunc('month', data_venda::timestamp)::date AS mes, SUM(total) AS total
        FROM vendas WHERE cliente_id = :c AND status = 'concluida'
        GROUP BY 1 ORDER BY 1
        """,
        {"c": cliente_id},
    )
    return {"historico": historico, "favoritos": favoritos, "mensal": mensal}