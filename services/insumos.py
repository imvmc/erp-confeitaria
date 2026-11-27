"""Regras de negócio do cadastro de insumos."""
from sqlalchemy import text

from db.conexao import consultar, get_engine, registrar_log

UNIDADES = ["kg", "g", "l", "ml", "un"]


def listar_insumos():
    return consultar(
        """
        SELECT i.id, i.nome, i.unidade, i.estoque_minimo, i.ativo,
               COALESCE(v.saldo, 0) AS saldo
        FROM insumos i
        LEFT JOIN v_estoque_insumos v ON v.id = i.id
        ORDER BY i.nome
        """
    )


def _nome_existe(nome: str, ignorar_id: int = -1) -> bool:
    df = consultar(
        "SELECT 1 FROM insumos WHERE lower(nome) = lower(:n) AND id <> :i",
        {"n": nome, "i": ignorar_id},
    )
    return not df.empty


def _validar(nome: str, unidade: str, estoque_minimo: float):
    if not nome:
        raise ValueError("Informe o nome do insumo.")
    if unidade not in UNIDADES:
        raise ValueError("Unidade inválida.")
    if estoque_minimo < 0:
        raise ValueError("O estoque mínimo não pode ser negativo.")


def criar_insumo(nome: str, unidade: str, estoque_minimo: float, usuario: str) -> int:
    nome = nome.strip()
    _validar(nome, unidade, estoque_minimo)
    if _nome_existe(nome):
        raise ValueError(f"Já existe um insumo chamado '{nome}'.")

    with get_engine().begin() as conn:
        novo_id = conn.execute(
            text(
                "INSERT INTO insumos (nome, unidade, estoque_minimo) "
                "VALUES (:n, :u, :m) RETURNING id"
            ),
            {"n": nome, "u": unidade, "m": estoque_minimo},
        ).scalar()
        registrar_log(conn, usuario, "insumo_criado", f"id={novo_id} nome={nome}")
    return novo_id


def atualizar_insumo(
    insumo_id: int,
    nome: str,
    unidade: str,
    estoque_minimo: float,
    ativo: bool,
    usuario: str,
):
    nome = nome.strip()
    _validar(nome, unidade, estoque_minimo)
    if _nome_existe(nome, ignorar_id=insumo_id):
        raise ValueError(f"Já existe outro insumo chamado '{nome}'.")

    atual = consultar(
        """
        SELECT i.unidade, COALESCE(v.saldo, 0) AS saldo,
               (SELECT COUNT(*) FROM mov_estoque_insumos m
                WHERE m.insumo_id = i.id) AS movs
        FROM insumos i
        LEFT JOIN v_estoque_insumos v ON v.id = i.id
        WHERE i.id = :i
        """,
        {"i": insumo_id},
    ).iloc[0]

    # Regras de negócio
    if unidade != atual["unidade"] and int(atual["movs"]) > 0:
        raise ValueError(
            "Não é possível trocar a unidade de um insumo que já tem "
            "movimentações de estoque."
        )
    if not ativo and float(atual["saldo"]) > 0:
        raise ValueError(
            "Não é possível inativar um insumo com saldo em estoque."
        )

    with get_engine().begin() as conn:
        conn.execute(
            text(
                "UPDATE insumos SET nome=:n, unidade=:u, estoque_minimo=:m, "
                "ativo=:a WHERE id=:i"
            ),
            {"n": nome, "u": unidade, "m": estoque_minimo, "a": ativo, "i": insumo_id},
        )
        registrar_log(conn, usuario, "insumo_atualizado", f"id={insumo_id} nome={nome}")