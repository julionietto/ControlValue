import math
import os
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date, datetime, timedelta
from typing import Callable, Optional
from zoneinfo import ZoneInfo

import holidays
import requests
from bs4 import BeautifulSoup
from curl_cffi import requests as cffi_requests
from dotenv import load_dotenv

LOGIN_FORM_URL = "https://opcoes.net.br/login?ctrlsOnly=true"
LOGIN_POST_URL = "https://opcoes.net.br/login"
OPTIONS_LIST_URL = "https://opcoes.net.br/listaopcoes/completa"
HOME_URL = "https://opcoes.net.br/"
B3_QUOTATION_URL = "https://cotacao.b3.com.br/mds/api/v1/InstrumentQuotation/{symbol}"

DEFAULT_RISK_FREE_RATE = 0.1425
DEFAULT_MAX_TRADE_AGE_DAYS = 10
DEFAULT_ASSET_PAUSE_SECONDS = 2.0
DEFAULT_B3_MAX_CANDIDATES_PER_GROUP = 10

# Letras oficiais da B3 para séries de CALL por mês (Jan=A ... Dez=L)
CALL_MONTH_LETTERS = {
    1: "A",
    2: "B",
    3: "C",
    4: "D",
    5: "E",
    6: "F",
    7: "G",
    8: "H",
    9: "I",
    10: "J",
    11: "K",
    12: "L",
}

# Letras oficiais da B3 para séries de PUT por mês (Jan=M ... Dez=X)
PUT_MONTH_LETTERS = {
    1: "M",
    2: "N",
    3: "O",
    4: "P",
    5: "Q",
    6: "R",
    7: "S",
    8: "T",
    9: "U",
    10: "V",
    11: "W",
    12: "X",
}

load_dotenv()


def get_sao_paulo_today() -> date:
    """Retorna a data atual no fuso horário de São Paulo (America/Sao_Paulo)."""
    return datetime.now(ZoneInfo("America/Sao_Paulo")).date()


def _get_b3_holidays(years: list[int]):
    """Retorna o calendário oficial de feriados da B3 (BVMF — São Paulo, Brasil)."""
    try:
        return holidays.financial_holidays("BVMF", years=years)
    except Exception:
        return holidays.country_holidays("BR", subdiv="SP", years=years)


def get_third_friday_b3(year: int, month: int) -> date:
    """
    Calcula a data de vencimento mensal de opções na B3:
    terceira sexta-feira do mês; se cair em feriado da B3 (São Paulo),
    antecipa para o dia útil imediatamente anterior.
    """
    first_day = date(year, month, 1)
    # weekday(): Monday=0 ... Friday=4
    days_until_first_friday = (4 - first_day.weekday()) % 7
    third_friday = first_day + timedelta(days=days_until_first_friday + 14)

    b3_cal = _get_b3_holidays([year - 1, year, year + 1])
    exp_date = third_friday
    while exp_date.weekday() >= 5 or exp_date in b3_cal:
        exp_date -= timedelta(days=1)
    return exp_date


def get_next_monthly_expirations(
    reference_date: Optional[date] = None,
    count: int = 2,
) -> list[date]:
    """
    Retorna os próximos `count` vencimentos mensais futuros de opções na B3
    estritamente posteriores a `reference_date`.
    """
    ref = reference_date or get_sao_paulo_today()
    expirations: list[date] = []
    year, month = ref.year, ref.month

    while len(expirations) < count:
        exp = get_third_friday_b3(year, month)
        if exp > ref:
            expirations.append(exp)
        month += 1
        if month > 12:
            month = 1
            year += 1

    return expirations


def get_call_month_letter(month: int) -> str:
    """Retorna a letra da série B3 para opções de CALL do mês informado (1-12)."""
    return CALL_MONTH_LETTERS[month]


def get_put_month_letter(month: int) -> str:
    """Retorna a letra da série B3 para opções de PUT do mês informado (1-12)."""
    return PUT_MONTH_LETTERS[month]


def extract_series_letter(option_ticker: str) -> str:
    """Extrai a letra da série (mês de vencimento) do código da opção B3 (ex: BBASM140 -> M)."""
    clean = str(option_ticker or "").split("_")[0].strip().upper()
    m = re.match(r"^[A-Z0-9]{4}([A-Z])\d+", clean)
    if m:
        return m.group(1)
    if len(clean) >= 6 and clean[4].isalpha():
        return clean[4]
    return ""


def normalize_and_validate_tickers(raw_tickers: list[str]) -> tuple[list[str], list[str]]:
    """
    Normaliza e valida códigos de ativos da B3 informados pelo usuário (ex: 'bbas3', 'PETR4.SA', 'KLBN11').
    Retorna (valid_tickers, invalid_tickers), removendo duplicados preservando a ordem.
    """
    valid: list[str] = []
    invalid: list[str] = []
    seen_valid: set[str] = set()
    seen_invalid: set[str] = set()

    for raw in raw_tickers or []:
        text = str(raw or "").strip().upper()
        if not text:
            continue
        clean = text[:-3] if text.endswith(".SA") else text
        # Padrão B3 para ações/units/ETFs/BDRs: 4 caracteres alfanuméricos (começando por letra) + 1 ou 2 dígitos
        if re.match(r"^[A-Z][A-Z0-9]{3}\d{1,2}$", clean):
            if clean not in seen_valid:
                seen_valid.add(clean)
                valid.append(clean)
        else:
            if text not in seen_invalid:
                seen_invalid.add(text)
                invalid.append(text)

    return valid, invalid


def format_cpf(raw: str) -> str:
    """Formata CPF de 11 dígitos no padrão esperado pelo formulário (000.000.000-00)."""
    digits = re.sub(r"\D", "", str(raw or ""))
    if len(digits) == 11:
        return f"{digits[:3]}.{digits[3:6]}.{digits[6:9]}-{digits[9:]}"
    return str(raw or "").strip()


def get_opcoes_net_credentials() -> tuple[str, str]:
    """
    Obtém as credenciais do opcoes.net.br na seguinte ordem de prioridade:
    1. st.secrets (Streamlit Cloud)
    2. Variáveis de ambiente / .env (OPCOES_NET_CPF e OPCOES_NET_PASSWORD)
    """
    # 1. Streamlit Secrets
    try:
        import streamlit as st
        if "OPCOES_NET_CPF" in st.secrets and "OPCOES_NET_PASSWORD" in st.secrets:
            cpf = str(st.secrets["OPCOES_NET_CPF"]).strip()
            password = str(st.secrets["OPCOES_NET_PASSWORD"]).strip()
            if cpf and password:
                return cpf, password
    except Exception:
        pass

    # 2. Variáveis de ambiente / .env
    load_dotenv()
    cpf = os.getenv("OPCOES_NET_CPF", "").strip()
    password = os.getenv("OPCOES_NET_PASSWORD", "").strip()
    if cpf and password:
        return cpf, password

    return "", ""


def parse_num(val) -> Optional[float]:
    """Converte número retornado pela API do opcoes.net.br para float, ignorando imagens borradas e vazios."""
    if val is None:
        return None
    if isinstance(val, (int, float)):
        if math.isnan(val) or math.isinf(val):
            return None
        return float(val)
    s = str(val).strip()
    if not s or "<img" in s.lower() or "blur" in s.lower() or s in ("-", "--", "N/A"):
        return None
    s = s.replace("%", "").replace("R$", "").strip()
    if "," in s and "." in s:
        s = s.replace(".", "").replace(",", ".")
    elif "," in s:
        s = s.replace(",", ".")
    try:
        return float(s)
    except ValueError:
        return None


def is_recent_trade(
    dt_str,
    reference_date: Optional[date] = None,
    max_age_days: int = DEFAULT_MAX_TRADE_AGE_DAYS,
) -> tuple[bool, str]:
    """
    Verifica se o último negócio registrado da opção é recente (intraday HH:MM ou
    dentro da janela de `max_age_days` dias corridos) para evitar preços defasados.
    """
    if dt_str is None:
        return False, ""
    s = str(dt_str).strip()
    if not s:
        return False, ""

    # Negócio intraday no pregão atual (ex: "10:35" ou "10:35:12")
    if ":" in s and "-" not in s and "/" not in s:
        return True, s

    ref = reference_date or get_sao_paulo_today()
    cutoff = ref - timedelta(days=max_age_days)

    m_iso = re.match(r"^(\d{4}-\d{2}-\d{2})", s)
    if m_iso:
        try:
            d = datetime.strptime(m_iso.group(1), "%Y-%m-%d").date()
            return d >= cutoff, d.strftime("%d/%m/%Y")
        except ValueError:
            pass

    m_br = re.match(r"^(\d{2}/\d{2}/\d{4})", s)
    if m_br:
        try:
            d = datetime.strptime(m_br.group(1), "%d/%m/%Y").date()
            return d >= cutoff, m_br.group(1)
        except ValueError:
            pass

    return False, s


def _norm_cdf(x: float) -> float:
    return 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))


def _bs_put_price(S: float, K: float, T: float, r: float, sigma: float) -> float:
    if T <= 0 or sigma <= 0 or S <= 0 or K <= 0:
        return max(K - S, 0.0)
    d1 = (math.log(S / K) + (r + 0.5 * sigma * sigma) * T) / (sigma * math.sqrt(T))
    d2 = d1 - sigma * math.sqrt(T)
    return K * math.exp(-r * T) * _norm_cdf(-d2) - S * _norm_cdf(-d1)


def _bs_call_price(S: float, K: float, T: float, r: float, sigma: float) -> float:
    if T <= 0 or sigma <= 0 or S <= 0 or K <= 0:
        return max(S - K, 0.0)
    d1 = (math.log(S / K) + (r + 0.5 * sigma * sigma) * T) / (sigma * math.sqrt(T))
    d2 = d1 - sigma * math.sqrt(T)
    return S * _norm_cdf(d1) - K * math.exp(-r * T) * _norm_cdf(d2)


def bs_call_delta_from_price(
    S: float,
    K: float,
    T: float,
    market_price: float,
    r: float = DEFAULT_RISK_FREE_RATE,
) -> tuple[Optional[float], Optional[float]]:
    """
    Fallback por inversão Black-Scholes para estimar Delta e Volatilidade Implícita
    de uma CALL quando o campo Delta vem vazio ou após atualização intraday na B3.
    """
    if T <= 0 or S <= 0 or K <= 0 or market_price <= 0:
        return None, None
    intrinsic = max(S - K * math.exp(-r * T), 0.0)
    if market_price <= intrinsic + 1e-6:
        return None, None

    lo, hi = 0.01, 4.0
    for _ in range(60):
        mid = 0.5 * (lo + hi)
        if _bs_call_price(S, K, T, r, mid) > market_price:
            hi = mid
        else:
            lo = mid

    sigma = 0.5 * (lo + hi)
    d1 = (math.log(S / K) + (r + 0.5 * sigma * sigma) * T) / (sigma * math.sqrt(T))
    delta = _norm_cdf(d1)  # Positivo para CALL
    return delta, sigma


def bs_put_delta_from_price(
    S: float,
    K: float,
    T: float,
    market_price: float,
    r: float = DEFAULT_RISK_FREE_RATE,
) -> tuple[Optional[float], Optional[float]]:
    """
    Fallback por inversão Black-Scholes para estimar Delta e Volatilidade Implícita
    de uma PUT quando o campo Delta vem vazio na resposta do portal.
    """
    if T <= 0 or S <= 0 or K <= 0 or market_price <= 0:
        return None, None
    intrinsic = max(K * math.exp(-r * T) - S, 0.0)
    if market_price <= intrinsic + 1e-6:
        return None, None

    lo, hi = 0.01, 4.0
    for _ in range(60):
        mid = 0.5 * (lo + hi)
        if _bs_put_price(S, K, T, r, mid) > market_price:
            hi = mid
        else:
            lo = mid

    sigma = 0.5 * (lo + hi)
    d1 = (math.log(S / K) + (r + 0.5 * sigma * sigma) * T) / (sigma * math.sqrt(T))
    delta = _norm_cdf(d1) - 1.0  # Negativo para PUT
    return delta, sigma


def create_authenticated_session(
    cpf: Optional[str] = None,
    password: Optional[str] = None,
) -> tuple[cffi_requests.Session, bool, str]:
    """
    Cria uma sessão HTTP autenticada no opcoes.net.br para acesso às gregas (Delta) sem borrão.
    Retorna (session, logged_in, mensagem).
    """
    if not cpf or not password:
        cpf, password = get_opcoes_net_credentials()

    sess = cffi_requests.Session(impersonate="chrome")
    if not cpf or not password:
        return (
            sess,
            False,
            "Credenciais OPCOES_NET_CPF / OPCOES_NET_PASSWORD não configuradas (usando estimativa Black-Scholes).",
        )

    for cpf_variant in [format_cpf(cpf), re.sub(r"\D", "", cpf)]:
        try:
            r_form = sess.get(LOGIN_FORM_URL, timeout=25)
            r_form.raise_for_status()
            soup = BeautifulSoup(r_form.text, "html.parser")
            tok_inp = soup.find("input", {"name": "__RequestVerificationToken"})
            token = tok_inp["value"] if tok_inp and tok_inp.has_attr("value") else ""

            payload = {
                "CPF": cpf_variant,
                "Password": password,
                "RememberMe": "true",
                "__RequestVerificationToken": token,
            }
            r_post = sess.post(
                LOGIN_POST_URL,
                data=payload,
                headers={
                    "Referer": LOGIN_POST_URL,
                    "Origin": "https://opcoes.net.br",
                    "Content-Type": "application/x-www-form-urlencoded",
                },
                allow_redirects=True,
                timeout=25,
            )
            if "__loggedIn__=true" in r_post.text or "__loggedIn__ = true" in r_post.text:
                return sess, True, "Autenticado no opcoes.net.br com sucesso."

            r_home = sess.get(HOME_URL, timeout=25)
            if "__loggedIn__=true" in r_home.text or "__loggedIn__ = true" in r_home.text:
                return sess, True, "Autenticado no opcoes.net.br com sucesso."
        except Exception as exc:
            return sess, False, f"Falha na autenticação do opcoes.net.br: {exc}"

    return sess, False, "Não foi possível autenticar no opcoes.net.br com as credenciais configuradas."


def fetch_options_multi_expiry(
    sess: cffi_requests.Session,
    ticker: str,
    expirations: list[date],
    max_retries: int = 2,
) -> tuple[list, int]:
    """
    Consulta todos os contratos dos vencimentos solicitados em uma única requisição por ativo,
    com retry/backoff automático caso ocorra HTTP 429.
    """
    clean_ticker = str(ticker).replace(".SA", "").strip().upper()
    venc_param = ",".join(exp.strftime("%Y-%m-%d") for exp in expirations)
    url = (
        f"{OPTIONS_LIST_URL}?au=False&uinhc=0&idLista=ML&idAcao={clean_ticker}"
        f"&listarVencimentos=false&cotacoes=true&vencimentos={venc_param}"
    )

    last_status = 0
    for attempt in range(max_retries + 1):
        try:
            r = sess.get(
                url,
                headers={"Referer": "https://opcoes.net.br/opcoes/bovespa"},
                timeout=25,
            )
            last_status = r.status_code
            if r.status_code == 200:
                payload = r.json()
                return payload.get("data", {}).get("cotacoesOpcoes", []), 200
            if r.status_code == 429 and attempt < max_retries:
                time.sleep(15 * (attempt + 1))
                continue
            return [], r.status_code
        except Exception:
            if attempt < max_retries:
                time.sleep(3)
                continue
            return [], last_status
    return [], last_status


def parse_option_rows_for_asset(
    raw_rows: list,
    ticker: str,
    spot: float,
    expirations: list[date],
    option_type: str = "PUT",
    reference_date: Optional[date] = None,
    max_trade_age_days: int = DEFAULT_MAX_TRADE_AGE_DAYS,
) -> list[dict]:
    """
    Extrai e normaliza opções de PUT ou CALL das linhas retornadas pelo opcoes.net.br,
    associando cada contrato ao respectivo vencimento mensal pela letra da série B3.
    """
    opt_type = str(option_type or "PUT").strip().upper()
    if opt_type not in ("PUT", "CALL"):
        raise ValueError(f"Tipo de opção inválido: {option_type}")

    clean_ticker = str(ticker).replace(".SA", "").strip().upper()
    letter_fn = get_call_month_letter if opt_type == "CALL" else get_put_month_letter
    letter_to_expiry = {letter_fn(exp.month): exp for exp in expirations}
    ref = reference_date or get_sao_paulo_today()
    parsed: list[dict] = []

    for row in raw_rows:
        if not isinstance(row, list) or len(row) < 14:
            continue
        tipo = str(row[2]).strip().upper()
        if tipo != opt_type:
            continue

        opcao_code = str(row[0]).split("_")[0].strip().upper()
        series_letter = extract_series_letter(opcao_code)
        exp_date = letter_to_expiry.get(series_letter)
        if exp_date is None:
            continue

        strike = parse_num(row[5])
        ultimo = parse_num(row[8])
        negocios = int(parse_num(row[9]) or 0)
        volume = float(parse_num(row[10]) or 0.0)
        is_recent, dt_fmt = is_recent_trade(row[11], reference_date=ref, max_age_days=max_trade_age_days)
        iv_site = parse_num(row[12])
        delta_site = parse_num(row[13])

        if strike is None or strike <= 0 or ultimo is None or ultimo <= 0:
            continue

        if delta_site is not None:
            norm_delta = abs(delta_site) if opt_type == "CALL" else -abs(delta_site)
        else:
            norm_delta = None

        parsed.append({
            "ativo": clean_ticker,
            "tipo": opt_type,
            "spot": float(spot or 0.0),
            "expiry": exp_date.isoformat(),
            "opcao": opcao_code,
            "mod": str(row[3]).strip().upper(),
            "strike": round(strike, 2),
            "ultimo": round(ultimo, 2),
            "negocios": negocios,
            "volume": round(volume, 2),
            "data_ult": dt_fmt,
            "is_recent": is_recent,
            "delta_site": norm_delta,
            "iv_site": iv_site,
        })

    return parsed


def parse_put_rows_for_asset(
    raw_rows: list,
    ticker: str,
    spot: float,
    expirations: list[date],
    reference_date: Optional[date] = None,
    max_trade_age_days: int = DEFAULT_MAX_TRADE_AGE_DAYS,
) -> list[dict]:
    """
    Extrai e normaliza apenas as opções de PUT das linhas retornadas pelo opcoes.net.br,
    associando cada contrato ao respectivo vencimento mensal pela letra da série B3.
    """
    return parse_option_rows_for_asset(
        raw_rows=raw_rows,
        ticker=ticker,
        spot=spot,
        expirations=expirations,
        option_type="PUT",
        reference_date=reference_date,
        max_trade_age_days=max_trade_age_days,
    )


def parse_call_rows_for_asset(
    raw_rows: list,
    ticker: str,
    spot: float,
    expirations: list[date],
    reference_date: Optional[date] = None,
    max_trade_age_days: int = DEFAULT_MAX_TRADE_AGE_DAYS,
) -> list[dict]:
    """
    Extrai e normaliza apenas as opções de CALL das linhas retornadas pelo opcoes.net.br,
    associando cada contrato ao respectivo vencimento mensal pela letra da série B3.
    """
    return parse_option_rows_for_asset(
        raw_rows=raw_rows,
        ticker=ticker,
        spot=spot,
        expirations=expirations,
        option_type="CALL",
        reference_date=reference_date,
        max_trade_age_days=max_trade_age_days,
    )


def fetch_b3_instrument_quote(
    symbol: str,
    sess: Optional[requests.Session] = None,
    timeout: int = 10,
) -> Optional[dict]:
    """
    Consulta a cotação intraday oficial (atraso padrão ~15 min) de uma ação ou opção
    diretamente na API pública da B3 (cotacao.b3.com.br).
    Retorna None caso o contrato não tenha registrado negócios no pregão atual.
    """
    clean_symbol = str(symbol or "").replace(".SA", "").strip().upper()
    if not clean_symbol:
        return None

    client = sess or requests
    url = B3_QUOTATION_URL.format(symbol=clean_symbol)
    try:
        r = client.get(
            url,
            headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"},
            timeout=timeout,
        )
        if r.status_code != 200:
            return None
        payload = r.json()
    except Exception:
        return None

    if payload.get("BizSts", {}).get("cd") != "OK":
        return None

    trad_list = payload.get("Trad") or []
    if not trad_list or not isinstance(trad_list, list):
        return None

    trad0 = trad_list[0] or {}
    scty = trad0.get("scty") or {}
    qtn = scty.get("SctyQtn") or {}
    cur_prc = parse_num(qtn.get("curPrc"))
    if cur_prc is None or cur_prc <= 0:
        return None

    return {
        "symbol": clean_symbol,
        "cur_prc": round(cur_prc, 4),
        "opng_prc": parse_num(qtn.get("opngPric")),
        "min_prc": parse_num(qtn.get("minPric")),
        "max_prc": parse_num(qtn.get("maxPric")),
        "prc_flcn": parse_num(qtn.get("prcFlcn")),
        "negocios": int(parse_num(trad0.get("ttlQty")) or 0),
        "msg_dt": str(payload.get("Msg", {}).get("dtTm", "")).strip(),
    }


def fetch_b3_quotes_batch(
    symbols: list[str],
    max_workers: int = 5,
    timeout: int = 10,
) -> dict[str, dict]:
    """
    Consulta múltiplos símbolos (ações e opções) na API pública da B3 em paralelo,
    reutilizando conexões HTTP por thread.
    """
    unique_symbols = list(dict.fromkeys(
        str(s).replace(".SA", "").strip().upper() for s in (symbols or []) if str(s).strip()
    ))
    if not unique_symbols:
        return {}

    thread_local = threading.local()

    def _get_session() -> requests.Session:
        s = getattr(thread_local, "session", None)
        if s is None:
            s = requests.Session()
            s.headers.update({"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"})
            thread_local.session = s
        return s

    def _worker(sym: str) -> tuple[str, Optional[dict]]:
        return sym, fetch_b3_instrument_quote(sym, sess=_get_session(), timeout=timeout)

    results: dict[str, dict] = {}
    workers = max(1, min(max_workers, len(unique_symbols)))
    with ThreadPoolExecutor(max_workers=workers) as executor:
        futures = [executor.submit(_worker, sym) for sym in unique_symbols]
        for fut in as_completed(futures):
            try:
                sym, data = fut.result()
                if data is not None:
                    results[sym] = data
            except Exception:
                continue

    return results


def _select_b3_enrichment_candidates(
    raw_options: list[dict],
    max_candidates_per_group: int = DEFAULT_B3_MAX_CANDIDATES_PER_GROUP,
    default_option_type: str = "PUT",
) -> list[str]:
    """
    Seleciona para cada (ativo, vencimento, tipo) os contratos OTM (PUT ou CALL) mais relevantes
    próximos da faixa de Delta operacional (|Delta| entre 0,02 e 0,35) para enriquecimento
    intraday na B3, evitando consultas desnecessárias em strikes muito profundos/distantes.
    """
    grouped: dict[tuple[str, str, str], list[tuple]] = {}
    for item in raw_options:
        spot = float(item.get("spot") or 0.0)
        strike = float(item.get("strike") or 0.0)
        item_tipo = str(item.get("tipo") or default_option_type).strip().upper()
        if strike <= 0:
            continue
        if spot > 0:
            if item_tipo == "CALL" and strike <= spot:
                continue
            if item_tipo != "CALL" and strike >= spot:
                continue

        delta_site = item.get("delta_site")
        if delta_site is not None:
            abs_d = abs(float(delta_site))
            if not (0.02 <= abs_d <= 0.35):
                continue
            score = abs(abs_d - 0.15)
        elif spot > 0:
            otm_pct = ((strike - spot) / spot) if item_tipo == "CALL" else ((spot - strike) / spot)
            if not (0.015 <= otm_pct <= 0.25):
                continue
            score = abs(otm_pct - 0.09)
        else:
            score = 1.0

        rec_priority = 0 if item.get("is_recent") else 1
        neg = int(item.get("negocios") or 0)
        key = (str(item.get("ativo", "")), str(item.get("expiry", "")), item_tipo)
        grouped.setdefault(key, []).append((rec_priority, score, -neg, item["opcao"]))

    selected_codes: list[str] = []
    seen: set[str] = set()
    for _key, entries in grouped.items():
        entries.sort(key=lambda e: (e[0], e[1], e[2]))
        for entry in entries[:max_candidates_per_group]:
            code = entry[3]
            if code not in seen:
                seen.add(code)
                selected_codes.append(code)

    return selected_codes


def enrich_options_with_b3_intraday(
    raw_options: list[dict],
    spots: dict[str, float],
    reference_date: Optional[date] = None,
    max_candidates_per_group: int = DEFAULT_B3_MAX_CANDIDATES_PER_GROUP,
    quote_fetcher: Optional[Callable[[list[str]], dict[str, dict]]] = None,
    default_option_type: str = "PUT",
) -> tuple[list[dict], dict[str, float], int]:
    """
    Enriquece opções (PUTs e/ou CALLs vindas do opcoes.net.br) com cotações intraday oficiais
    da B3 (atraso ~15 min), atualizando também o spot das ações e recalculando o Delta
    intraday via Black-Scholes com base no spot e prêmio do pregão atual.
    """
    ref = reference_date or get_sao_paulo_today()
    fetcher = quote_fetcher or fetch_b3_quotes_batch

    updated_spots = {k: float(v) for k, v in (spots or {}).items()}
    stock_tickers = sorted({str(p.get("ativo", "")).upper() for p in raw_options if p.get("ativo")} | set(updated_spots.keys()))

    # 1. Atualiza o spot intraday das ações pela B3 (mantém fallback se sem negócio hoje)
    b3_stock_quotes = fetcher(stock_tickers) if stock_tickers else {}
    for tk, q in b3_stock_quotes.items():
        if q and q.get("cur_prc", 0) > 0:
            updated_spots[tk] = round(float(q["cur_prc"]), 2)

    for item in raw_options:
        tk = str(item.get("ativo", "")).upper()
        if tk in updated_spots and updated_spots[tk] > 0:
            item["spot"] = updated_spots[tk]

    # 2. Seleciona strikes candidatos e consulta preços intraday na B3 em lote paralelo
    candidate_codes = _select_b3_enrichment_candidates(
        raw_options,
        max_candidates_per_group=max_candidates_per_group,
        default_option_type=default_option_type,
    )
    b3_opt_quotes = fetcher(candidate_codes) if candidate_codes else {}

    # 3. Aplica cotação B3 do dia e recalcula Delta intraday
    b3_updated_count = 0
    for item in raw_options:
        code = str(item.get("opcao", "")).upper()
        item_tipo = str(item.get("tipo") or default_option_type).strip().upper()
        b3_q = b3_opt_quotes.get(code)
        if b3_q and b3_q.get("cur_prc", 0) > 0:
            cur_prc = round(float(b3_q["cur_prc"]), 2)
            item["ultimo"] = cur_prc
            if int(b3_q.get("negocios") or 0) > 0:
                item["negocios"] = int(b3_q["negocios"])
            item["data_ult"] = ref.strftime("%d/%m/%Y")
            item["is_recent"] = True
            item["quote_source"] = "B3 Intraday"
            item["prc_flcn"] = b3_q.get("prc_flcn")

            # Recalcula o Delta intraday coerente com o spot e o prêmio atual da B3
            spot_val = float(item.get("spot") or 0.0)
            strike_val = float(item.get("strike") or 0.0)
            try:
                exp_dt = datetime.strptime(str(item.get("expiry", "")), "%Y-%m-%d").date()
                T = max((exp_dt - ref).days, 1) / 365.0
                if item_tipo == "CALL":
                    bs_d, _ = bs_call_delta_from_price(spot_val, strike_val, T, cur_prc)
                else:
                    bs_d, _ = bs_put_delta_from_price(spot_val, strike_val, T, cur_prc)
            except Exception:
                bs_d = None
            item["delta_intraday"] = round(bs_d, 4) if bs_d is not None else None
            b3_updated_count += 1
        else:
            item.setdefault("quote_source", "Fechamento")
            item.setdefault("delta_intraday", None)

    return raw_options, updated_spots, b3_updated_count


def enrich_puts_with_b3_intraday(
    raw_puts: list[dict],
    spots: dict[str, float],
    reference_date: Optional[date] = None,
    max_candidates_per_group: int = DEFAULT_B3_MAX_CANDIDATES_PER_GROUP,
    quote_fetcher: Optional[Callable[[list[str]], dict[str, dict]]] = None,
) -> tuple[list[dict], dict[str, float], int]:
    """Alias retrocompatível para enriquecimento intraday de PUTs na B3."""
    return enrich_options_with_b3_intraday(
        raw_options=raw_puts,
        spots=spots,
        reference_date=reference_date,
        max_candidates_per_group=max_candidates_per_group,
        quote_fetcher=quote_fetcher,
        default_option_type="PUT",
    )


def scan_portfolio_options(
    tickers: list[str],
    spots: dict[str, float],
    expirations: Optional[list[date]] = None,
    pause_seconds: float = DEFAULT_ASSET_PAUSE_SECONDS,
    progress_callback: Optional[Callable[[int, int, str], None]] = None,
    enrich_b3_intraday: bool = True,
) -> dict:
    """
    Autentica no opcoes.net.br para obter a grade completa de PUTs e CALLs dos ativos
    informados (uma requisição por ativo) e, por padrão, enriquece as cotações e o spot
    com preços intraday oficiais da B3 (atraso ~15 min).
    """
    ref_date = get_sao_paulo_today()
    exps = expirations or get_next_monthly_expirations(reference_date=ref_date, count=2)
    clean_tickers = sorted({str(t).replace(".SA", "").strip().upper() for t in tickers if str(t).strip()})

    sess, logged_in, auth_msg = create_authenticated_session()
    all_puts: list[dict] = []
    all_calls: list[dict] = []
    errors: list[str] = []

    total = len(clean_tickers)
    clean_spots = {
        tk: round(float(spots.get(tk) or spots.get(f"{tk}.SA") or 0.0), 2)
        for tk in clean_tickers
    }

    for idx, tk in enumerate(clean_tickers):
        if progress_callback:
            progress_callback(idx, total, tk)

        spot_val = clean_spots.get(tk, 0.0)
        raw_rows, status_code = fetch_options_multi_expiry(sess, tk, exps)
        if status_code != 200:
            errors.append(f"{tk}: HTTP {status_code}")
        else:
            parsed_puts = parse_put_rows_for_asset(
                raw_rows=raw_rows,
                ticker=tk,
                spot=spot_val,
                expirations=exps,
                reference_date=ref_date,
            )
            parsed_calls = parse_call_rows_for_asset(
                raw_rows=raw_rows,
                ticker=tk,
                spot=spot_val,
                expirations=exps,
                reference_date=ref_date,
            )
            all_puts.extend(parsed_puts)
            all_calls.extend(parsed_calls)

        if idx < total - 1 and pause_seconds > 0:
            time.sleep(pause_seconds)

    b3_updated_count = 0
    if enrich_b3_intraday and (all_puts or all_calls):
        if progress_callback:
            progress_callback(total, total + 1, "B3 Intraday (~15 min)")
        combined = all_puts + all_calls
        combined, clean_spots, b3_updated_count = enrich_options_with_b3_intraday(
            raw_options=combined,
            spots=clean_spots,
            reference_date=ref_date,
        )
        all_puts = [item for item in combined if item.get("tipo") == "PUT"]
        all_calls = [item for item in combined if item.get("tipo") == "CALL"]

    if progress_callback:
        progress_callback(total, total, "Concluído")

    return {
        "fetched_at": datetime.now(ZoneInfo("America/Sao_Paulo")).strftime("%d/%m/%Y %H:%M:%S"),
        "reference_date": ref_date.isoformat(),
        "logged_in": logged_in,
        "auth_message": auth_msg,
        "b3_updated_count": b3_updated_count,
        "expirations": [e.isoformat() for e in exps],
        "tickers": clean_tickers,
        "spots": clean_spots,
        "raw_puts": all_puts,
        "raw_calls": all_calls,
        "errors": errors,
    }


def scan_portfolio_puts(
    tickers: list[str],
    spots: dict[str, float],
    expirations: Optional[list[date]] = None,
    pause_seconds: float = DEFAULT_ASSET_PAUSE_SECONDS,
    progress_callback: Optional[Callable[[int, int, str], None]] = None,
    enrich_b3_intraday: bool = True,
) -> dict:
    """Alias retrocompatível que executa o scanner completo de PUTs e CALLs."""
    return scan_portfolio_options(
        tickers=tickers,
        spots=spots,
        expirations=expirations,
        pause_seconds=pause_seconds,
        progress_callback=progress_callback,
        enrich_b3_intraday=enrich_b3_intraday,
    )


def select_best_puts(
    raw_puts: list[dict],
    expirations: list[str],
    capital: float = 30000.0,
    max_abs_delta: float = 0.15,
    min_negocios: int = 1,
    only_recent: bool = True,
    reference_date: Optional[date] = None,
) -> dict[str, list[dict]]:
    """
    A partir do snapshot bruto de PUTs, seleciona para cada (ativo, vencimento) apenas a
    opção OTM mais próxima de |Delta| <= max_abs_delta, calcula lotes múltiplos de 100,
    prêmio estimado e retorno sobre o capital informado, ordenando por maior prêmio.
    """
    ref = reference_date or get_sao_paulo_today()
    grouped: dict[tuple[str, str], list[dict]] = {}

    for item in raw_puts:
        exp_iso = str(item.get("expiry", ""))
        if exp_iso not in expirations:
            continue

        spot = float(item.get("spot") or 0.0)
        strike = float(item.get("strike") or 0.0)
        ultimo = float(item.get("ultimo") or 0.0)
        negocios = int(item.get("negocios") or 0)

        if strike <= 0 or ultimo <= 0:
            continue
        if spot > 0 and strike >= spot:
            continue
        if only_recent and not item.get("is_recent", False):
            continue
        if negocios < min_negocios:
            continue

        quote_source = item.get("quote_source", "Fechamento")
        delta_intraday = item.get("delta_intraday")
        delta_site = item.get("delta_site")

        if quote_source == "B3 Intraday" and delta_intraday is not None:
            delta_val = delta_intraday
            delta_source = "B3 Intraday"
        elif delta_site is not None:
            delta_val = delta_site
            delta_source = "opcoes.net"
        else:
            try:
                exp_dt = datetime.strptime(exp_iso, "%Y-%m-%d").date()
            except ValueError:
                continue
            T = max((exp_dt - ref).days, 1) / 365.0
            bs_delta, _ = bs_put_delta_from_price(spot, strike, T, ultimo)
            if bs_delta is None:
                continue
            delta_val = bs_delta
            delta_source = "BS*"

        abs_delta = abs(float(delta_val))
        if not (0.005 <= abs_delta <= max_abs_delta):
            continue

        qtd = (int(capital // strike) // 100) * 100
        if qtd <= 0:
            continue

        capital_alocado = round(qtd * strike, 2)
        premio = round(qtd * ultimo, 2)
        retorno_pct = round((premio / capital) * 100.0, 2) if capital > 0 else 0.0
        dist_pct = round(((strike / spot) - 1.0) * 100.0, 2) if spot > 0 else 0.0

        candidate = {
            "ativo": item["ativo"],
            "spot": round(spot, 2),
            "expiry": exp_iso,
            "opcao": item["opcao"],
            "mod": item.get("mod", ""),
            "strike": round(strike, 2),
            "dist_pct": dist_pct,
            "ultimo": round(ultimo, 2),
            "delta": round(-abs_delta, 4),
            "abs_delta": abs_delta,
            "delta_source": delta_source,
            "quote_source": quote_source,
            "prc_flcn": item.get("prc_flcn"),
            "qtd": qtd,
            "capital_alocado": capital_alocado,
            "premio": premio,
            "retorno_pct": retorno_pct,
            "negocios": negocios,
            "data_ult": item.get("data_ult", ""),
        }
        grouped.setdefault((item["ativo"], exp_iso), []).append(candidate)

    results_by_expiry: dict[str, list[dict]] = {exp_iso: [] for exp_iso in expirations}

    for (_ativo, exp_iso), candidates in grouped.items():
        # Escolhe a única opção mais próxima do limite de |Delta| <= max_abs_delta
        candidates.sort(key=lambda c: (c["abs_delta"], c["premio"], c["negocios"]), reverse=True)
        results_by_expiry[exp_iso].append(candidates[0])

    # Ordena cada vencimento do maior para o menor Prêmio Estimado
    for exp_iso in results_by_expiry:
        results_by_expiry[exp_iso].sort(key=lambda r: (r["premio"], r["negocios"]), reverse=True)

    return results_by_expiry


def select_best_calls(
    raw_calls: list[dict],
    expirations: list[str],
    portfolio_quantities: dict[str, float],
    portfolio_avg_prices: Optional[dict[str, float]] = None,
    require_strike_gte_avg_price: bool = True,
    max_abs_delta: float = 0.15,
    min_negocios: int = 1,
    only_recent: bool = True,
    reference_date: Optional[date] = None,
) -> dict[str, list[dict]]:
    """
    A partir do snapshot bruto de CALLs, seleciona para cada (ativo, vencimento) apenas a
    opção OTM (strike > spot) mais próxima de Delta <= max_abs_delta, respeitando:
      - quantidade em posição do ativo na carteira em lotes múltiplos de 100 arredondados para baixo
        (ex.: 1.043 ações -> 1.000 opções);
      - proteção opcional de Preço Médio (strike >= preço médio da carteira);
      - cálculo de prêmio estimado e retorno (%) sobre o valor da posição em garantia.
    """
    ref = reference_date or get_sao_paulo_today()
    norm_qtys = {
        str(k).replace(".SA", "").strip().upper(): float(v or 0.0)
        for k, v in (portfolio_quantities or {}).items()
    }
    norm_avgs = {
        str(k).replace(".SA", "").strip().upper(): float(v or 0.0)
        for k, v in (portfolio_avg_prices or {}).items()
    }
    grouped: dict[tuple[str, str], list[dict]] = {}

    for item in raw_calls:
        exp_iso = str(item.get("expiry", ""))
        if exp_iso not in expirations:
            continue

        ativo = str(item.get("ativo", "")).replace(".SA", "").strip().upper()
        spot = float(item.get("spot") or 0.0)
        strike = float(item.get("strike") or 0.0)
        ultimo = float(item.get("ultimo") or 0.0)
        negocios = int(item.get("negocios") or 0)

        if strike <= 0 or ultimo <= 0:
            continue
        # CALL OTM: strike estritamente acima do spot
        if spot > 0 and strike <= spot:
            continue
        if only_recent and not item.get("is_recent", False):
            continue
        if negocios < min_negocios:
            continue

        # Quantidade sempre baseada na posição em carteira, múltiplo de 100 arredondado para baixo
        raw_qty = norm_qtys.get(ativo, 0.0)
        qtd = (int(raw_qty) // 100) * 100
        if qtd <= 0:
            continue

        # Proteção opcional de Preço Médio
        avg_price = norm_avgs.get(ativo, 0.0)
        if require_strike_gte_avg_price and avg_price > 0 and strike < avg_price:
            continue

        quote_source = item.get("quote_source", "Fechamento")
        delta_intraday = item.get("delta_intraday")
        delta_site = item.get("delta_site")

        if quote_source == "B3 Intraday" and delta_intraday is not None:
            delta_val = delta_intraday
            delta_source = "B3 Intraday"
        elif delta_site is not None:
            delta_val = delta_site
            delta_source = "opcoes.net"
        else:
            try:
                exp_dt = datetime.strptime(exp_iso, "%Y-%m-%d").date()
            except ValueError:
                continue
            T = max((exp_dt - ref).days, 1) / 365.0
            bs_delta, _ = bs_call_delta_from_price(spot, strike, T, ultimo)
            if bs_delta is None:
                continue
            delta_val = bs_delta
            delta_source = "BS*"

        abs_delta = abs(float(delta_val))
        if not (0.005 <= abs_delta <= max_abs_delta):
            continue

        valor_posicao = round(qtd * spot, 2) if spot > 0 else round(qtd * strike, 2)
        premio = round(qtd * ultimo, 2)
        retorno_pct = round((premio / valor_posicao) * 100.0, 2) if valor_posicao > 0 else 0.0
        dist_pct = round(((strike / spot) - 1.0) * 100.0, 2) if spot > 0 else 0.0

        candidate = {
            "ativo": ativo,
            "tipo": "CALL",
            "spot": round(spot, 2),
            "avg_price": round(avg_price, 2),
            "expiry": exp_iso,
            "opcao": item["opcao"],
            "mod": item.get("mod", ""),
            "strike": round(strike, 2),
            "dist_pct": dist_pct,
            "ultimo": round(ultimo, 2),
            "delta": round(abs_delta, 4),
            "abs_delta": abs_delta,
            "delta_source": delta_source,
            "quote_source": quote_source,
            "prc_flcn": item.get("prc_flcn"),
            "qtd": qtd,
            "qtd_carteira": int(raw_qty),
            "capital_alocado": valor_posicao,
            "valor_posicao": valor_posicao,
            "premio": premio,
            "retorno_pct": retorno_pct,
            "negocios": negocios,
            "data_ult": item.get("data_ult", ""),
        }
        grouped.setdefault((ativo, exp_iso), []).append(candidate)

    results_by_expiry: dict[str, list[dict]] = {exp_iso: [] for exp_iso in expirations}

    for (_ativo, exp_iso), candidates in grouped.items():
        # Escolhe a única opção mais próxima do limite de Delta <= max_abs_delta
        candidates.sort(key=lambda c: (c["abs_delta"], c["premio"], c["negocios"]), reverse=True)
        results_by_expiry[exp_iso].append(candidates[0])

    # Ordena cada vencimento do maior para o menor Prêmio Estimado
    for exp_iso in results_by_expiry:
        results_by_expiry[exp_iso].sort(key=lambda r: (r["premio"], r["negocios"]), reverse=True)

    return results_by_expiry
