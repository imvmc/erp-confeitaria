from sqlalchemy import text

from db.conexao import consultar, get_engine, registrar_log


def listar_produtos():
    """Produtos com saldo, nº de insumos na receita e custo estimado.

    Custo estimado = soma (quantidade na receita x último custo de compra
    do insumo). Insumos nunca comprados não entram no custo.
    """
    return consultar(
        """
        WITH ultimo_custo AS (
            SELECT DISTINCT ON (ci.insumo_id)
                   ci.insumo_id, ci.custo_unitario
            FROM compra_itens ci
            JOIN compras c ON c.id = ci.compra_id
            WHERE c.status = 'recebida'
            ORDER BY ci.insumo_id, c.created_at DESC, ci.id DESC
        )
        SELECT p.id, p.nome, p.preco_venda, p.estoque_minimo, p.ativo,
               COALESCE(v.saldo, 0) AS saldo,
               (SELECT COUNT(*) FROM receita_itens r
                 WHERE r.produto_id = p.id) AS n_insumos,
               COALESCE((SELECT SUM(r.quantidade * uc.custo_unitario)
                           FROM receita_itens r
                           JOIN ultimo_custo uc ON uc.insumo_id = r.insumo_id
                          WHERE r.produto_id = p.id), 0) AS custo_unitario
        FROM produtos p
        LEFT JOIN v_estoque_produtos v ON v.id = p.id
        ORDER BY p.nome
        """
    )


def _nome_existe(nome: str, ignorar_id: int = -1) -> bool:
    df = consultar(
        "SELECT 1 FROM produtos WHERE lower(nome) = lower(:n) AND id <> :i",
        {"n": nome, "i": ignorar_id},
    )
    return not df.empty


def _validar(nome: str, preco_venda: float, estoque_minimo: int):
    if not nome:
        raise ValueError("Informe o nome do produto.")
    if preco_venda < 0:
        raise ValueError("O preço de venda não pode ser negativo.")
    if estoque_minimo < 0:
        raise ValueError("O estoque mínimo não pode ser negativo.")


def criar_produto(
    nome: str, preco_venda: float, estoque_minimo: int, usuario: str
) -> int:
    nome = nome.strip()
    _validar(nome, preco_venda, estoque_minimo)
    if _nome_existe(nome):
        raise ValueError(f"Já existe um produto chamado '{nome}'.")

    with get_engine().begin() as conn:
        novo_id = conn.execute(
            text(
                "INSERT INTO produtos (nome, preco_venda, estoque_minimo) "
                "VALUES (:n, :p, :m) RETURNING id"
            ),
            {"n": nome, "p": preco_venda, "m": estoque_minimo},
        ).scalar()
        registrar_log(conn, usuario, "produto_criado", f"id={novo_id} nome={nome}")
    return novo_id


def atualizar_produto(
    produto_id: int,
    nome: str,
    preco_venda: float,
    estoque_minimo: int,
    ativo: bool,
    usuario: str,
):
    nome = nome.strip()
    _validar(nome, preco_venda, estoque_minimo)
    if _nome_existe(nome, ignorar_id=produto_id):
        raise ValueError(f"Já existe outro produto chamado '{nome}'.")

    # Regra: não inativar produto com saldo em estoque
    if not ativo:
        saldo = consultar(
            "SELECT COALESCE(saldo, 0) AS saldo FROM v_estoque_produtos WHERE id = :i",
            {"i": produto_id},
        ).iloc[0]["saldo"]
        if float(saldo) > 0:
            raise ValueError("Não é possível inativar um produto com saldo em estoque.")

    with get_engine().begin() as conn:
        conn.execute(
            text(
                "UPDATE produtos SET nome=:n, preco_venda=:p, estoque_minimo=:m, "
                "ativo=:a WHERE id=:i"
            ),
            {"n": nome, "p": preco_venda, "m": estoque_minimo, "a": ativo, "i": produto_id},
        )
        registrar_log(conn, usuario, "produto_atualizado", f"id={produto_id} nome={nome}")


# ---------------- receita ----------------
def listar_receita(produto_id: int):
    return consultar(
        """
        SELECT r.id, r.insumo_id, i.nome, i.unidade, r.quantidade
        FROM receita_itens r
        JOIN insumos i ON i.id = r.insumo_id
        WHERE r.produto_id = :p
        ORDER BY i.nome
        """,
        {"p": produto_id},
    )


def salvar_item_receita(
    produto_id: int, insumo_id: int, quantidade: float, usuario: str
):
    """Adiciona o insumo à receita ou atualiza a quantidade se já existir."""
    if quantidade <= 0:
        raise ValueError("A quantidade deve ser maior que zero.")

    insumo = consultar("SELECT ativo FROM insumos WHERE id = :i", {"i": insumo_id})
    if insumo.empty:
        raise ValueError("Insumo não encontrado.")
    if not bool(insumo.iloc[0]["ativo"]):
        raise ValueError("Não é possível usar um insumo inativo na receita.")

    with get_engine().begin() as conn:
        conn.execute(
            text(
                """
                INSERT INTO receita_itens (produto_id, insumo_id, quantidade)
                VALUES (:p, :i, :q)
                ON CONFLICT (produto_id, insumo_id)
                DO UPDATE SET quantidade = EXCLUDED.quantidade
                """
            ),
            {"p": produto_id, "i": insumo_id, "q": quantidade},
        )
        registrar_log(
            conn,
            usuario,
            "receita_atualizada",
            f"produto={produto_id} insumo={insumo_id} qtd={quantidade}",
        )


def remover_item_receita(item_id: int, produto_id: int, usuario: str):
    with get_engine().begin() as conn:
        conn.execute(
            text("DELETE FROM receita_itens WHERE id = :i AND produto_id = :p"),
            {"i": item_id, "p": produto_id},
        )
        registrar_log(
            conn, usuario, "receita_item_removido", f"produto={produto_id} item={item_id}"
        )


def ficha_produto(produto_id: int) -> dict:
    """Composição do custo, vendas recentes e produções do produto."""
    composicao = consultar(
        """
        WITH ultimo_custo AS (
            SELECT DISTINCT ON (ci.insumo_id) ci.insumo_id, ci.custo_unitario
            FROM compra_itens ci
            JOIN compras c ON c.id = ci.compra_id
            WHERE c.status = 'recebida'
            ORDER BY ci.insumo_id, c.created_at DESC, ci.id DESC
        )
        SELECT i.nome, i.unidade, r.quantidade,
               COALESCE(uc.custo_unitario, 0) AS custo_unitario,
               r.quantidade * COALESCE(uc.custo_unitario, 0) AS custo_item
        FROM receita_itens r
        JOIN insumos i ON i.id = r.insumo_id
        LEFT JOIN ultimo_custo uc ON uc.insumo_id = r.insumo_id
        WHERE r.produto_id = :p
        ORDER BY custo_item DESC
        """,
        {"p": produto_id},
    )
    semanal = consultar(
        """
        SELECT date_trunc('week', v.data_venda::timestamp)::date AS semana,
               SUM(vi.quantidade) AS unidades,
               SUM(vi.quantidade * vi.preco_unitario) AS receita
        FROM venda_itens vi JOIN vendas v ON v.id = vi.venda_id
        WHERE vi.produto_id = :p AND v.status = 'concluida'
          AND v.data_venda >= CURRENT_DATE - 182
        GROUP BY 1 ORDER BY 1
        """,
        {"p": produto_id},
    )
    resumo = consultar(
        """
        SELECT COALESCE(SUM(vi.quantidade), 0) AS unidades,
               COALESCE(SUM(vi.quantidade * vi.preco_unitario), 0) AS receita
        FROM venda_itens vi JOIN vendas v ON v.id = vi.venda_id
        WHERE vi.produto_id = :p AND v.status = 'concluida'
          AND v.data_venda >= CURRENT_DATE - 90
        """,
        {"p": produto_id},
    ).iloc[0]
    producoes = consultar(
        """
        SELECT (created_at AT TIME ZONE 'America/Recife')::date AS data,
               quantidade, custo_total, status
        FROM producoes WHERE produto_id = :p
        ORDER BY created_at DESC, id DESC LIMIT 8
        """,
        {"p": produto_id},
    )
    return {
        "composicao": composicao,
        "semanal": semanal,
        "unidades_90d": float(resumo["unidades"]),
        "receita_90d": float(resumo["receita"]),
        "producoes": producoes,
    }