from sqlalchemy import text

from db.conexao import consultar, get_engine, registrar_log


def listar_fornecedores():
    return consultar(
        "SELECT id, nome, telefone, ativo FROM fornecedores ORDER BY nome"
    )


def _nome_existe(nome: str, ignorar_id: int = -1) -> bool:
    df = consultar(
        "SELECT 1 FROM fornecedores WHERE lower(nome) = lower(:n) AND id <> :i",
        {"n": nome, "i": ignorar_id},
    )
    return not df.empty


def _limpar(valor: str | None) -> str | None:
    valor = (valor or "").strip()
    return valor or None


def criar_fornecedor(nome: str, telefone: str, usuario: str) -> int:
    nome = nome.strip()
    if not nome:
        raise ValueError("Informe o nome do fornecedor.")
    if _nome_existe(nome):
        raise ValueError(f"Já existe um fornecedor chamado '{nome}'.")

    with get_engine().begin() as conn:
        novo_id = conn.execute(
            text(
                "INSERT INTO fornecedores (nome, telefone) "
                "VALUES (:n, :t) RETURNING id"
            ),
            {"n": nome, "t": _limpar(telefone)},
        ).scalar()
        registrar_log(conn, usuario, "fornecedor_criado", f"id={novo_id} nome={nome}")
    return novo_id


def atualizar_fornecedor(
    fornecedor_id: int, nome: str, telefone: str, ativo: bool, usuario: str
):
    nome = nome.strip()
    if not nome:
        raise ValueError("Informe o nome do fornecedor.")
    if _nome_existe(nome, ignorar_id=fornecedor_id):
        raise ValueError(f"Já existe outro fornecedor chamado '{nome}'.")

    # Regra: não inativar fornecedor com contas a pagar em aberto
    if not ativo:
        abertas = consultar(
            """
            SELECT COUNT(*) AS n
            FROM contas_pagar cp
            JOIN compras c ON c.id = cp.compra_id
            WHERE c.fornecedor_id = :i AND cp.status = 'aberta'
            """,
            {"i": fornecedor_id},
        ).iloc[0]["n"]
        if int(abertas) > 0:
            raise ValueError(
                "Não é possível inativar um fornecedor com contas a pagar em aberto."
            )

    with get_engine().begin() as conn:
        conn.execute(
            text(
                "UPDATE fornecedores SET nome=:n, telefone=:t, ativo=:a WHERE id=:i"
            ),
            {"n": nome, "t": _limpar(telefone), "a": ativo, "i": fornecedor_id},
        )
        registrar_log(
            conn, usuario, "fornecedor_atualizado", f"id={fornecedor_id} nome={nome}"
        )