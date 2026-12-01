# pyrefly: ignore[missing-import]
import holidays  # type: ignore
from datetime import datetime
from zoneinfo import ZoneInfo

def is_market_open(market_type='BR'):
    """
    Verifica se o pregão está aberto no momento atual.
    
    Regra unificada (horário America/Sao_Paulo):
    - Dias úteis (segunda a sexta), excluindo feriados em SP.
    - Horário do pregão: 10:00 às 18:30 (America/Sao_Paulo) para todos os mercados (BR, US e CRYPTO).
    """
    if market_type not in ('BR', 'US', 'CRYPTO'):
        return False

    tz = ZoneInfo("America/Sao_Paulo")
    now = datetime.now(tz)

    # Dias úteis (Segunda=0, Sexta=4)
    if now.weekday() > 4:
        return False

    # Horário do pregão: 10:00 às 18:30 (America/Sao_Paulo)
    open_time = now.replace(hour=10, minute=0, second=0, microsecond=0)
    close_time = now.replace(hour=18, minute=30, second=0, microsecond=0)

    if not (open_time <= now <= close_time):
        return False

    # Feriados em SP
    br_holidays = holidays.BR(subdiv='SP')
    if now.date() in br_holidays:
        return False

    return True

def get_market_status():
    """Retorna um dicionário com o status de cada mercado."""
    market_open = is_market_open('BR')
    return {
        'BR': market_open,
        'US': market_open,
        'CRYPTO': market_open
    }
