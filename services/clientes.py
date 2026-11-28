from sqlalchemy import text

from db.conexao import consultar, get_engine, registrar_log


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