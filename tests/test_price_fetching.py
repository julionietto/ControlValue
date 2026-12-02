import pytest
import pandas as pd
from services import _normalize_ticker_for_yf, fetch_current_prices

def test_normalize_ticker_for_yf():
    yf_t, aliases = _normalize_ticker_for_yf("MGLU3")
    assert yf_t == "MGLU3.SA"
    assert "MGLU3" in aliases
    assert "MGLU3.SA" in aliases

    yf_t_sa, aliases_sa = _normalize_ticker_for_yf("PETR4.SA")
    assert yf_t_sa == "PETR4.SA"
    assert "PETR4" in aliases_sa
    assert "PETR4.SA" in aliases_sa

    yf_t_crypto, aliases_crypto = _normalize_ticker_for_yf("BTC")
    assert yf_t_crypto == "BTC-USD"
    assert "BTC" in aliases_crypto
    assert "BTC-USD" in aliases_crypto

    yf_t_us, aliases_us = _normalize_ticker_for_yf("AAPL")
    assert yf_t_us == "AAPL"
    assert "AAPL" in aliases_us

    yf_t_reit, aliases_reit = _normalize_ticker_for_yf("NHI")
    assert yf_t_reit == "NHI"
    assert "NHI" in aliases_reit

    yf_t_ind, aliases_ind = _normalize_ticker_for_yf("^BVSP")
    assert yf_t_ind == "^BVSP"
    assert "^BVSP" in aliases_ind


def test_fetch_current_prices_alias_mapping(monkeypatch):
    """Testa se fetch_current_prices mapeia os preços para ambas as versões do ticker (com e sem .SA)."""
    
    def mock_download(tickers, **kwargs):
        close_df = pd.DataFrame({'TESTM3.SA': [2.15]}, index=[pd.Timestamp('2026-09-01')])
        return pd.concat({'Close': close_df}, axis=1)

    monkeypatch.setattr("yfinance.download", mock_download)

    prices = fetch_current_prices(["TESTM3", "TESTM3.SA"], refresh_id=99999)
    assert "TESTM3" in prices
    assert "TESTM3.SA" in prices
    assert prices["TESTM3"] == 2.15
    assert prices["TESTM3.SA"] == 2.15

def test_fetch_dividend_yields(monkeypatch):
    """Testa se fetch_dividend_yields prioriza trailingAnnualDividendYield e faz fallback para dividendYield."""
    from services import fetch_dividend_yields

    class MockTicker:
        def __init__(self, ticker):
            self.ticker = ticker
            if 'PETR4' in ticker:
                self.info = {'trailingAnnualDividendYield': 0.0757, 'dividendYield': 0.0896}
            elif 'VALE3' in ticker:
                self.info = {'dividendYield': 0.0792}
            else:
                self.info = {}
            self.fast_info = {'lastPrice': 100.0}
            self.dividends = pd.Series([2.0, 3.0], index=[pd.Timestamp.now(), pd.Timestamp.now()])

    monkeypatch.setattr("yfinance.Ticker", MockTicker)

    dys = fetch_dividend_yields(["PETR4", "VALE3", "AAPL"], refresh_id=99999)
    assert "PETR4" in dys
    assert abs(dys["PETR4"] - 7.57) < 1e-4
    assert "VALE3" in dys
    assert abs(dys["VALE3"] - 7.92) < 1e-4
    assert "AAPL" in dys


def test_get_bcb_history_date_types(monkeypatch):
    """Testa se get_bcb_history aceita str, datetime.date e pd.Timestamp sem fallback para o ano atual."""
    import datetime
    from services import get_bcb_history
    
    captured_urls = []
    
    class MockResponse:
        status_code = 200
        def json(self):
            return [
                {"data": "15/01/2019", "valor": "0.024620"},
                {"data": "16/01/2019", "valor": "0.024620"}
            ]

    def mock_get(url, **kwargs):
        captured_urls.append(url)
        return MockResponse()

    monkeypatch.setattr("requests.get", mock_get)

    # 1. str YYYY-MM-DD
    res_str = get_bcb_history(12, "2019-01-15")
    assert "dataInicial=15/01/2019" in captured_urls[-1]
    assert not res_str.empty

    # 2. datetime.date
    captured_urls.clear()
    res_date = get_bcb_history(12, datetime.date(2019, 1, 15))
    assert "dataInicial=15/01/2019" in captured_urls[-1]
    assert not res_date.empty

    # 3. pd.Timestamp
    captured_urls.clear()
    res_ts = get_bcb_history(12, pd.Timestamp("2019-01-15"))
    assert "dataInicial=15/01/2019" in captured_urls[-1]
    assert not res_ts.empty


def test_fetch_current_prices_respects_market_hours_and_first_load(monkeypatch):
    """Testa que cotações são buscadas na 1a carga após login e congeladas quando o mercado está fechado."""
    import services as svc

    calls = []

    def fake_batch(tickers_tuple, refresh_id=0):
        calls.append(tickers_tuple)
        return {t: 50.0 + len(calls) for t in tickers_tuple}

    monkeypatch.setattr(svc, "_fetch_prices_batch", fake_batch)
    monkeypatch.setattr(svc, "is_market_open", lambda m='BR': False)

    session_cache = {}

    # 1a carga após login (mesmo com mercado fechado) -> deve buscar
    res1 = svc.fetch_current_prices(["PETR4.SA", "AAPL"], refresh_id=1, is_first_load=True, respect_market_hours=True, session_cache=session_cache)
    assert len(calls) == 1
    assert res1["PETR4.SA"] == 51.0

    # 2a execução com mercado fechado -> NÃO deve refazer busca externa
    res2 = svc.fetch_current_prices(["PETR4.SA", "AAPL"], refresh_id=2, is_first_load=False, respect_market_hours=True, session_cache=session_cache)
    assert len(calls) == 1
    assert res2["PETR4.SA"] == 51.0

    # Se um novo ativo entrar na carteira com mercado fechado -> busca APENAS o ativo novo
    res3 = svc.fetch_current_prices(["PETR4.SA", "AAPL", "VALE3.SA"], refresh_id=2, is_first_load=False, respect_market_hours=True, session_cache=session_cache)
    assert len(calls) == 2
    assert calls[-1] == ("VALE3.SA",)
    assert res3["VALE3.SA"] == 52.0
    assert res3["PETR4.SA"] == 51.0

    # Quando o mercado abre (10:00-18:30 BRT) -> deve atualizar normalmente
    monkeypatch.setattr(svc, "is_market_open", lambda m='BR': True)
    res4 = svc.fetch_current_prices(["PETR4.SA", "AAPL"], refresh_id=3, is_first_load=False, respect_market_hours=True, session_cache=session_cache)
    assert len(calls) == 3
    assert res4["PETR4.SA"] == 53.0


def test_fetch_dividend_yields_respects_market_hours_and_first_load(monkeypatch):
    """Testa que DY é buscado na 1a carga após login e congelado quando o mercado está fechado."""
    import services as svc

    calls = []

    def fake_dy_batch(tickers_tuple, refresh_id=0):
        calls.append((tickers_tuple, refresh_id))
        return {t: 8.5 for t in tickers_tuple}

    monkeypatch.setattr(svc, "_fetch_dy_batch", fake_dy_batch)
    monkeypatch.setattr(svc, "is_market_open", lambda m='BR': False)

    session_cache = {}

    # 1a carga após login (mercado fechado) -> busca normalmente
    res1 = svc.fetch_dividend_yields(["BBAS3.SA"], refresh_id=1, is_first_load=True, respect_market_hours=True, session_cache=session_cache)
    assert len(calls) == 1
    assert res1["BBAS3.SA"] == 8.5

    # Execução posterior com mercado fechado -> NÃO busca novamente
    res2 = svc.fetch_dividend_yields(["BBAS3.SA"], refresh_id=2, is_first_load=False, respect_market_hours=True, session_cache=session_cache)
    assert len(calls) == 1
    assert res2["BBAS3.SA"] == 8.5

    # Durante o pregão aberto -> consulta respeitando cache de 1h (refresh_id=0)
    monkeypatch.setattr(svc, "is_market_open", lambda m='BR': True)
    res3 = svc.fetch_dividend_yields(["BBAS3.SA"], refresh_id=5, is_first_load=False, respect_market_hours=True, session_cache=session_cache)
    assert len(calls) == 2
    assert calls[-1] == (("BBAS3.SA",), 0)
    assert res3["BBAS3.SA"] == 8.5


def test_fetch_single_sector_cple3_and_yfinance_fallback(monkeypatch):
    """Testa classificação de CPLE3 (com e sem .SA) como Elétricas e fallback via yfinance.Ticker.info."""
    import services as svc

    # CPLE3 e CPLE3.SA devem ser classificados como Elétricas imediatamente pelo override
    assert svc._fetch_single_sector("CPLE3.SA", "Ações") == "Elétricas"
    assert svc._fetch_single_sector("CPLE3", "Ações") == "Elétricas"
    assert svc._fetch_single_sector("AXIA3.SA", "Ações") == "Elétricas"

    # Ativo fora do override (ex: Stock americana) deve usar yfinance.Ticker.info
    class MockSectorTicker:
        def __init__(self, t):
            self.info = {"sector": "Utilities", "industry": "Utilities - Regulated Electric"}

    monkeypatch.setattr("yfinance.Ticker", MockSectorTicker)
    assert svc._fetch_single_sector("DUK", "Stocks") == "Elétricas"

