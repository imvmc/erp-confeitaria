from datetime import date, datetime, time, timedelta, timezone

try:
    from zoneinfo import ZoneInfo

    _TZ = ZoneInfo("America/Recife")
except Exception:  # sem base de fusos instalada: usa UTC-3 fixo
    _TZ = timezone(timedelta(hours=-3))


def hoje() -> date:
    """Data de hoje no horário de Pernambuco (o servidor do Streamlit usa UTC)."""
    return datetime.now(_TZ).date()


def momento(data: date):
    """None = agora (now() do banco). Data passada = meio-dia daquele dia.

    Permite lançamentos retroativos (para formar histórico), mas o
    log_operacoes sempre guarda o momento real do registro.
    """
    if data == hoje():
        return None
    return datetime.combine(data, time(12, 0))


def brl(valor) -> str:
    """Formata como moeda brasileira: R$ 1.234,56."""
    s = f"{float(valor):,.2f}"
    return "R$ " + s.replace(",", "X").replace(".", ",").replace("X", ".")