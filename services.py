import yfinance as yf  # type: ignore # pyrefly: ignore[missing-import]
import pandas as pd  # type: ignore
# pyrefly: ignore[missing-import]
import streamlit as st  # type: ignore
from utils.refresh_manager import is_market_open
import socket
from zoneinfo import ZoneInfo

# Timeout seguro a nível de socket para acomodar buscas em lote sem estourar em conexões iniciais
socket.setdefaulttimeout(15.0)

def _chunk_list(lst, chunk_size=20):
    """Divide uma lista em sublistas de no máximo chunk_size elementos."""
    return [lst[i:i + chunk_size] for i in range(0, len(lst), chunk_size)]

def _normalize_ticker_for_yf(ticker):
    """Retorna o ticker formatado para consulta no Yahoo Finance e suas chaves equivalentes (aliases)."""
    t = str(ticker).strip().upper()
    if not t:
        return "", []
    
    if t.endswith('.SA'):
        base = t[:-3]
        return t, [t, base]
    elif '=' in t or '^' in t or '-' in t or '.' in t:
        base = t.split('-')[0].split('.')[0]
        return t, [t, base] if base != t else [t]
    elif t in ['BTC', 'ETH', 'SOL', 'USDT', 'USDC']:
        yf_t = f"{t}-USD"
        return yf_t, [yf_t, t]
    elif any(char.isdigit() for char in t):
        # Padrão B3 (Ações, FIIs, ETFs contêm dígitos ex: MGLU3, PETR4, MXRF11, HASH11)
        yf_t = f"{t}.SA"
        return yf_t, [yf_t, t]
    else:
        # Stocks / Reits americanos sem sufixo ou caracteres especiais (ex: NHI, AAPL, MSFT, O)
        return t, [t]

@st.cache_data(ttl=300)
def _fetch_prices_batch(tickers_tuple, refresh_id=0):
    prices = {}
    if not tickers_tuple:
        return prices

    # Mapeamento bidirecional: ticker YFinance -> conjunto de aliases (solicitado, sem .SA, com .SA)
    yf_to_aliases = {}
    input_to_yf = {}
    
    for t in tickers_tuple:
        yf_t, aliases = _normalize_ticker_for_yf(t)
        if not yf_t:
            continue
        input_to_yf[t] = yf_t
        if yf_t not in yf_to_aliases:
            yf_to_aliases[yf_t] = set()
        yf_to_aliases[yf_t].add(t)
        for a in aliases:
            yf_to_aliases[yf_t].add(a)

    def set_price_for_yf_ticker(yf_t, price_val):
        if price_val is not None and not pd.isna(price_val):
            try:
                p_float = float(price_val)
                if p_float > 0.0:
                    for alias in yf_to_aliases.get(yf_t, [yf_t]):
                        prices[alias] = p_float
                    return True
            except (ValueError, TypeError):
                pass
        return False

    unique_yf_tickers = list(yf_to_aliases.keys())

    # -----------------------------------------------------------------
    # FASE 1: Busca em lotes de no máximo 20 ativos por vez no YFinance
    # -----------------------------------------------------------------
    chunks = _chunk_list(unique_yf_tickers, 20)
    failed_yf_tickers = []

    for chunk in chunks:
        chunk_str = " ".join(chunk)
        try:
            data = yf.download(chunk_str, period="5d", threads=True, progress=False, ignore_tz=True)
            if not data.empty:
                close_df = data['Close'] if 'Close' in data else data
                for yf_t in chunk:
                    val = 0.0
                    try:
                        if len(chunk) == 1:
                            s = close_df.dropna() if isinstance(close_df, pd.Series) else close_df.iloc[:, 0].dropna()
                            if not s.empty:
                                val = float(s.iloc[-1])
                        else:
                            if isinstance(close_df, pd.DataFrame) and yf_t in close_df.columns:
                                s = close_df[yf_t].dropna()
                                if not s.empty:
                                    val = float(s.iloc[-1])
                    except Exception:
                        val = 0.0

                    if not set_price_for_yf_ticker(yf_t, val):
                        failed_yf_tickers.append(yf_t)
            else:
                failed_yf_tickers.extend(chunk)
        except Exception as e:
            print(f"Falha no lote YF: {e}")
            failed_yf_tickers.extend(chunk)

    # -----------------------------------------------------------------
    # FASE 2: Segunda rodada de pesquisa em lote para os ativos que falharam
    # -----------------------------------------------------------------
    if failed_yf_tickers:
        failed_chunks = _chunk_list(failed_yf_tickers, 20)
        still_failed = []

        for chunk in failed_chunks:
            chunk_str = " ".join(chunk)
            try:
                data = yf.download(chunk_str, period="5d", threads=True, progress=False, ignore_tz=True)
                if not data.empty:
                    close_df = data['Close'] if 'Close' in data else data
                    for yf_t in chunk:
                        val = 0.0
                        try:
                            if len(chunk) == 1:
                                s = close_df.dropna() if isinstance(close_df, pd.Series) else close_df.iloc[:, 0].dropna()
                                if not s.empty:
                                    val = float(s.iloc[-1])
                            else:
                                if isinstance(close_df, pd.DataFrame) and yf_t in close_df.columns:
                                    s = close_df[yf_t].dropna()
                                    if not s.empty:
                                        val = float(s.iloc[-1])
                        except Exception:
                            val = 0.0

                        if not set_price_for_yf_ticker(yf_t, val):
                            still_failed.append(yf_t)
                else:
                    still_failed.extend(chunk)
            except Exception:
                still_failed.extend(chunk)
        failed_yf_tickers = still_failed

    # -----------------------------------------------------------------
    # FASE 3: Buscas individuais dedicadas com múltiplos fallbacks no YFinance
    # -----------------------------------------------------------------
    for yf_t in unique_yf_tickers:
        if prices.get(yf_t, 0.0) <= 0.0:
            val = 0.0
            ticker_obj = yf.Ticker(yf_t)

            # Tentar fast_info (lastPrice, previousClose, regularMarketPreviousClose)
            try:
                fi = ticker_obj.fast_info
                val = float(fi.get('lastPrice', 0.0) or fi.get('previousClose', 0.0) or fi.get('regularMarketPreviousClose', 0.0) or 0.0)
            except Exception:
                val = 0.0

            # Tentar history
            if pd.isna(val) or val <= 0.0:
                try:
                    h_df = ticker_obj.history(period="5d")
                    if not h_df.empty:
                        s = h_df['Close'].dropna()
                        if not s.empty:
                            val = float(s.iloc[-1])
                except Exception:
                    val = 0.0

            # Tentar info (currentPrice, regularMarketPrice, previousClose)
            if pd.isna(val) or val <= 0.0:
                try:
                    inf = ticker_obj.info
                    val = float(inf.get('currentPrice') or inf.get('regularMarketPrice') or inf.get('previousClose') or 0.0)
                except Exception:
                    val = 0.0

            # Fallback alternando formato (.SA) caso original tenha falhado
            if pd.isna(val) or val <= 0.0:
                alt_yf_t = yf_t[:-3] if yf_t.endswith('.SA') else f"{yf_t}.SA"
                try:
                    alt_obj = yf.Ticker(alt_yf_t)
                    val = float(alt_obj.fast_info.get('lastPrice', 0.0) or 0.0)
                    if pd.isna(val) or val <= 0.0:
                        h_df2 = alt_obj.history(period="5d")
                        if not h_df2.empty:
                            s2 = h_df2['Close'].dropna()
                            if not s2.empty:
                                val = float(s2.iloc[-1])
                except Exception:
                    val = 0.0

            if not pd.isna(val) and val > 0.0:
                set_price_for_yf_ticker(yf_t, val)

    # -----------------------------------------------------------------
    # FASE 4: Fallback no Banco de Dados (preço médio de assets)
    # -----------------------------------------------------------------
    for t in tickers_tuple:
        if prices.get(t, 0.0) <= 0.0:
            yf_t = input_to_yf.get(t, t)
            base_t = t[:-3] if t.endswith('.SA') else t
            try:
                from db.connection import get_db_connection
                with get_db_connection() as conn:
                    cursor = conn.cursor()
                    cursor.execute("""
                        SELECT average_price FROM assets 
                        WHERE (ticker = %s OR ticker = %s OR ticker = %s) AND average_price > 0 
                        ORDER BY id DESC LIMIT 1
                    """, (t, yf_t, base_t))
                    row = cursor.fetchone()
                    if row and row[0] > 0:
                        val = float(row[0])
                        set_price_for_yf_ticker(yf_t, val)
                        prices[t] = val
                        prices[base_t] = val
            except Exception:
                pass

    # Garante que todo ticker na tupla solicitada tenha entrada no dicionário retornado
    for t in tickers_tuple:
        if t not in prices:
            prices[t] = 0.0

    return prices

def fetch_current_prices(tickers, refresh_id=0, is_first_load=False, respect_market_hours=False, session_cache=None):
    """
    Busca os preços atuais para uma lista de tickers usando yfinance em Lote (Batch).
    Retorna um dicionário mapeando o ticker para seu preço atual.
    Quando respect_market_hours=True:
    - Na 1a execução após o login (is_first_load=True) ou com pregão aberto (10:00-18:30 America/Sao_Paulo),
      busca as cotações e atualiza o cache de sessão.
    - Com o mercado fechado após a 1a carga, reutiliza o cache de sessão sem novas requisições externas
      (consultando apenas eventuais tickers novos ainda ausentes no cache).
    """
    if not tickers:
        return {}

    if respect_market_hours:
        cache = session_cache if session_cache is not None else st.session_state.setdefault('_session_prices_cache', {})
        if not is_first_load and not is_market_open('BR'):
            missing = [t for t in tickers if t not in cache]
            if missing:
                fetched = _fetch_prices_batch(tuple(missing), refresh_id)
                cache.update(fetched)
            return dict(cache)

        fetched = _fetch_prices_batch(tuple(tickers), refresh_id)
        cache.update(fetched)
        return dict(cache)
    
    # Tupla é hashable permitindo que o Streamlit faça cache de chamadas semelhantes
    return _fetch_prices_batch(tuple(tickers), refresh_id)

@st.cache_data(ttl=3600)
def _fetch_dy_batch(tickers_tuple, refresh_id=0):
    dy_dict = {}
    if not tickers_tuple:
        return dy_dict
        
    for t in tickers_tuple:
        yf_t, aliases = _normalize_ticker_for_yf(t)
        if not yf_t:
            continue
        val = 0.0
        try:
            ticker_obj = yf.Ticker(yf_t)
            info = {}
            try:
                info = ticker_obj.info or {}
            except Exception:
                info = {}
                
            raw_dy = info.get('trailingAnnualDividendYield')
            if raw_dy is None or pd.isna(raw_dy) or raw_dy == 0:
                raw_dy = info.get('dividendYield')
                
            if raw_dy is not None and not pd.isna(raw_dy) and float(raw_dy) > 0:
                val = float(raw_dy)
                if val <= 1.0:
                    val = val * 100.0
            else:
                try:
                    h_divs = ticker_obj.dividends
                    if h_divs is not None and not h_divs.empty:
                        now = pd.Timestamp.now(tz=h_divs.index.tz) if h_divs.index.tz else pd.Timestamp.now()
                        one_yr_ago = now - pd.DateOffset(years=1)
                        recent_divs = h_divs[h_divs.index >= one_yr_ago]
                        sum_divs = float(recent_divs.sum())
                        curr_price = float(ticker_obj.fast_info.get('lastPrice', 0.0) or 0.0)
                        if curr_price > 0 and sum_divs > 0:
                            val = (sum_divs / curr_price) * 100.0
                except Exception:
                    pass
        except Exception:
            pass

        for alias in set([t, yf_t] + list(aliases)):
            dy_dict[alias] = val

    for t in tickers_tuple:
        if t not in dy_dict:
            dy_dict[t] = 0.0

    return dy_dict

def fetch_dividend_yields(tickers, refresh_id=0, is_first_load=False, respect_market_hours=False, session_cache=None):
    """
    Busca o Dividend Yield (%) para uma lista de tickers usando yfinance.
    Retorna um dicionário mapeando o ticker para seu Dividend Yield em percentual (ex: 6.54 para 6.54%).
    Quando respect_market_hours=True:
    - Na 1a execução após o login (is_first_load=True) ou com pregão aberto (10:00-18:30 America/Sao_Paulo),
      busca o DY (com cache de 1h) e atualiza o cache de sessão.
    - Com o mercado fechado após a 1a carga, reutiliza o cache de sessão sem novas requisições externas
      (consultando apenas eventuais tickers novos ainda ausentes no cache).
    """
    if not tickers:
        return {}

    if respect_market_hours:
        cache = session_cache if session_cache is not None else st.session_state.setdefault('_session_dy_cache', {})
        if not is_first_load and not is_market_open('BR'):
            missing = [t for t in tickers if t not in cache]
            if missing:
                fetched = _fetch_dy_batch(tuple(missing), 0)
                cache.update(fetched)
            return dict(cache)

        fetched = _fetch_dy_batch(tuple(tickers), 0)
        cache.update(fetched)
        return dict(cache)

    return _fetch_dy_batch(tuple(tickers), refresh_id)

@st.cache_data(ttl=300)
def _fetch_indicators_batch(refresh_id=0):
    """
    Busca em lote as cotações de Dólar (BRL=X), Bitcoin (BTC-USD) e IBOVESPA (^BVSP).
    """
    res = {'USD': 0.0, 'BTC': 0.0, 'IBOV': 0.0}
    try:
        df = yf.download(['BRL=X', 'BTC-USD', '^BVSP'], period='5d', progress=False, ignore_tz=True)
        if not df.empty:
            close = df['Close'] if 'Close' in df else df
            for symbol, key in [('BRL=X', 'USD'), ('BTC-USD', 'BTC'), ('^BVSP', 'IBOV')]:
                try:
                    if isinstance(close, pd.DataFrame) and symbol in close.columns:
                        s = close[symbol].dropna()
                        if not s.empty:
                            v = float(s.iloc[-1])
                            if v > 0: res[key] = v
                    elif isinstance(close, pd.Series):
                        v = float(close.dropna().iloc[-1])
                        if v > 0: res[key] = v
                except Exception:
                    pass
    except Exception as e:
        print(f"Erro no download em lote de indicadores: {e}")
        
    for symbol, key in [('BRL=X', 'USD'), ('BTC-USD', 'BTC'), ('^BVSP', 'IBOV')]:
        if res[key] <= 0.0:
            try:
                v = float(yf.Ticker(symbol).fast_info.get('lastPrice', 0.0) or 0.0)
                if v > 0: res[key] = v
            except Exception:
                pass
                
    return res

def get_usd_brl_rate(refresh_id=0, is_first_load=False):
    """
    Busca a cotação atual do Dólar em Reais usando o ticker BRL=X.
    Respeita as regras de mercado (10:00-18:30 America/Sao_Paulo), exceto na primeira carga após o login.
    """
    current_val = st.session_state.get('last_usd_rate', 0.0)
    
    if not is_market_open('BR') and not is_first_load and current_val > 0:
        return current_val

    indicators = _fetch_indicators_batch(refresh_id)
    val = indicators.get('USD', 0.0)
    
    if val > 0:
        st.session_state.last_usd_rate = val
        return val
        
    if current_val > 0:
        return current_val
        
    return 5.15

def get_btc_usd_rate(refresh_id=0, is_first_load=False):
    """
    Busca a cotação atual do Bitcoin em Dólar usando o ticker BTC-USD.
    Respeita as regras de mercado (10:00-18:30 America/Sao_Paulo), exceto na primeira carga após o login.
    """
    current_val = st.session_state.get('last_btc_rate', 0.0)

    if not is_market_open('BR') and not is_first_load and current_val > 0:
        return current_val
    
    indicators = _fetch_indicators_batch(refresh_id)
    val = indicators.get('BTC', 0.0)
    
    if val > 0:
        st.session_state.last_btc_rate = val
        return val
        
    if current_val > 0:
        return current_val
        
    return 79000.0

def get_ibov(refresh_id=0, is_first_load=False):
    """
    Busca a pontuação atual do IBOVESPA usando o ticker ^BVSP.
    Respeita as regras de mercado (10:00-18:30 America/Sao_Paulo), exceto na primeira carga após o login.
    """
    current_val = st.session_state.get('last_ibov_points', 0.0)
    
    if not is_market_open('BR') and not is_first_load and current_val > 0:
        return current_val

    indicators = _fetch_indicators_batch(refresh_id)
    val = indicators.get('IBOV', 0.0)
    
    if val > 0:
        st.session_state.last_ibov_points = val
        return val
        
    if current_val > 0:
        return current_val
        
    return 187000.0



SECTOR_TRANSLATION = {
    "Basic Materials": "Materiais Básicos",
    "Communication Services": "Serviços de Comunicação",
    "Consumer Cyclical": "Consumo Cíclico",
    "Consumer Defensive": "Consumo Defensivo",
    "Energy": "Óleo e Gás",  # Padrão solicitado para Energy global
    "Financial Services": "Serviços Financeiros",
    "Healthcare": "Saúde",
    "Industrials": "Industrial",
    "Real Estate": "Reits-USA",
    "Technology": "Tecnologia",
    "Utilities": "Elétricas" # Renomeando Utilidades Públicas para Elétricas
}

FII_SECTOR_MAP = {
    'REIT - Industrial': 'Logística',
    'REIT - Retail': 'Shoppings',
    'REIT - Diversified': 'Renda Urbana / Híbrido',
    'Asset Management': 'Recebíveis',
    'REIT - Office': 'Lajes Corporativas',
    'REIT - Specialty': 'Renda Urbana',
    'REIT - Hotel & Motel': 'Hotéis',
    'REIT - Residential': 'Residencial'
}

FII_TICKER_OVERRIDE = {
    'FATN11.SA': 'Lajes Corporativas', 'PVBI11.SA': 'Lajes Corporativas', 'HGRE11.SA': 'Lajes Corporativas', 'KNRI11.SA': 'Lajes Corporativas', 'BRCR11.SA': 'Lajes Corporativas', 'VINO11.SA': 'Lajes Corporativas', 'RBRP11.SA': 'Lajes Corporativas', 'RECT11.SA': 'Lajes Corporativas', 'SARE11.SA': 'Lajes Corporativas',
    'MCRE11.SA': 'Recebíveis', 'KNCA11.SA': 'Recebíveis', 'RBRY11.SA': 'Recebíveis', 'KNIP11.SA': 'Recebíveis', 'KNCR11.SA': 'Recebíveis', 'IRDM11.SA': 'Recebíveis', 'CPTS11.SA': 'Recebíveis', 'HCTR11.SA': 'Recebíveis', 'MXRF11.SA': 'Recebíveis', 'VGHF11.SA': 'Recebíveis', 'CVBI11.SA': 'Recebíveis', 'HGCR11.SA': 'Recebíveis', 'MCCI11.SA': 'Recebíveis', 'URPR11.SA': 'Recebíveis', 'KNSC11.SA': 'Recebíveis', 'RBRR11.SA': 'Recebíveis', 'KNHY11.SA': 'Recebíveis', 'BARR11.SA': 'Recebíveis', 'VRTA11.SA': 'Recebíveis', 'HABT11.SA': 'Recebíveis', 'KNUQ11.SA': 'Recebíveis',
    'HGLG11.SA': 'Logística', 'BTLG11.SA': 'Logística', 'XPLG11.SA': 'Logística', 'VILG11.SA': 'Logística', 'ALZR11.SA': 'Logística', 'GGRC11.SA': 'Logística', 'LVBI11.SA': 'Logística', 'BRCO11.SA': 'Logística', 'RBRL11.SA': 'Logística', 'HSLG11.SA': 'Logística', 'GALG11.SA': 'Logística',
    'VISC11.SA': 'Shoppings', 'XPML11.SA': 'Shoppings', 'HSML11.SA': 'Shoppings', 'MALL11.SA': 'Shoppings', 'HGBS11.SA': 'Shoppings', 'VSHO11.SA': 'Shoppings',
    'TRXF11.SA': 'Renda Urbana', 'HGRU11.SA': 'Renda Urbana', 'RBVA11.SA': 'Renda Urbana', 'GARE11.SA': 'Renda Urbana',
    'KNHF11.SA': 'Hedge Funds', 'VGIA11.SA': 'Fiagro', 'SNAG11.SA': 'Fiagro', 'RZAG11.SA': 'Fiagro', 'CPTR11.SA': 'Fiagro'
}

STOCK_TICKER_OVERRIDE = {
    'PETR4.SA': 'Óleo e Gás', 'PETR3.SA': 'Óleo e Gás', 'PRIO3.SA': 'Óleo e Gás', 'RRRP3.SA': 'Óleo e Gás', 'RECV3.SA': 'Óleo e Gás', 'ENAT3.SA': 'Óleo e Gás', 'BRAV3.SA': 'Óleo e Gás',
    'VALE3.SA': 'Materiais Básicos', 'CSNA3.SA': 'Materiais Básicos', 'USIM5.SA': 'Materiais Básicos', 'GGBR4.SA': 'Materiais Básicos', 'GOAU4.SA': 'Materiais Básicos', 'SUZB3.SA': 'Materiais Básicos', 'KLBN11.SA': 'Materiais Básicos', 'KLBN4.SA': 'Materiais Básicos', 'KLBN3.SA': 'Materiais Básicos', 'CBAV3.SA': 'Materiais Básicos',
    'ITUB4.SA': 'Serviços Financeiros', 'ITUB3.SA': 'Serviços Financeiros', 'BBDC4.SA': 'Serviços Financeiros', 'BBDC3.SA': 'Serviços Financeiros', 'BBAS3.SA': 'Serviços Financeiros', 'SANB11.SA': 'Serviços Financeiros', 'SANB3.SA': 'Serviços Financeiros', 'SANB4.SA': 'Serviços Financeiros', 'BPAC11.SA': 'Serviços Financeiros', 'B3SA3.SA': 'Serviços Financeiros', 'BMGB4.SA': 'Serviços Financeiros', 'BRBI11.SA': 'Serviços Financeiros', 'INBR34.SA': 'Serviços Financeiros', 'ABCB4.SA': 'Serviços Financeiros', 'CXSE3.SA': 'Seguros', 'BBSE3.SA': 'Seguros', 'PSSA3.SA': 'Seguros', 'IRBR3.SA': 'Seguros',
    'WEGE3.SA': 'Industrial', 'EMBR3.SA': 'Industrial', 'TUPY3.SA': 'Industrial', 'POMO4.SA': 'Industrial', 'RAPT4.SA': 'Industrial', 'CSAN3.SA': 'Industrial', 'ECOR3.SA': 'Industrial', 'CCRO3.SA': 'Industrial', 'MOTV3.SA': 'Industrial',
    'ELET3.SA': 'Elétricas', 'ELET6.SA': 'Elétricas', 'AXIA3.SA': 'Elétricas', 'EQTL3.SA': 'Elétricas', 'TAEE11.SA': 'Elétricas', 'TAEE3.SA': 'Elétricas', 'TAEE4.SA': 'Elétricas', 'TRPL4.SA': 'Elétricas', 'ISAE4.SA': 'Elétricas', 'ISAE3.SA': 'Elétricas', 'CPLE3.SA': 'Elétricas', 'CPLE5.SA': 'Elétricas', 'CPLE6.SA': 'Elétricas', 'CPLE11.SA': 'Elétricas', 'CMIG4.SA': 'Elétricas', 'CMIG3.SA': 'Elétricas', 'EGIE3.SA': 'Elétricas', 'ENBR3.SA': 'Elétricas', 'ENGI11.SA': 'Elétricas', 'ENGI3.SA': 'Elétricas', 'ENGI4.SA': 'Elétricas', 'ALUP11.SA': 'Elétricas', 'ALUP3.SA': 'Elétricas', 'ALUP4.SA': 'Elétricas', 'AURE3.SA': 'Elétricas', 'NEOE3.SA': 'Elétricas', 'CPFE3.SA': 'Elétricas',
    'SBSP3.SA': 'Saneamento / Outras Utilidades', 'CSMG3.SA': 'Saneamento / Outras Utilidades', 'SAPR11.SA': 'Saneamento / Outras Utilidades', 'SAPR4.SA': 'Saneamento / Outras Utilidades', 'SAPR3.SA': 'Saneamento / Outras Utilidades',
    'RENT3.SA': 'Consumo Cíclico', 'VAMO3.SA': 'Consumo Cíclico', 'LREN3.SA': 'Consumo Cíclico', 'ALOS3.SA': 'Consumo Cíclico', 'SOMA3.SA': 'Consumo Cíclico', 'ARZZ3.SA': 'Consumo Cíclico', 'CEAB3.SA': 'Consumo Cíclico', 'AMOB3.SA': 'Consumo Cíclico', 'SMFT3.SA': 'Consumo Cíclico', 'SBFG3.SA': 'Consumo Cíclico', 'VIVA3.SA': 'Consumo Cíclico', 'IGTI11.SA': 'Consumo Cíclico', 'MOVI3.SA': 'Consumo Cíclico', 'JHSF3.SA': 'Consumo Cíclico', 'COGN3.SA': 'Educação', 'YDUQ3.SA': 'Educação', 'VTRU3.SA': 'Educação',
    'RADL3.SA': 'Consumo Defensivo', 'CRFB3.SA': 'Consumo Defensivo', 'ASAI3.SA': 'Consumo Defensivo', 'NTCO3.SA': 'Consumo Defensivo', 'ABEV3.SA': 'Consumo Defensivo', 'JBSS3.SA': 'Consumo Defensivo', 'MRFG3.SA': 'Consumo Defensivo', 'BEEF3.SA': 'Consumo Defensivo', 'BRFS3.SA': 'Consumo Defensivo', 'SMTO3.SA': 'Consumo Defensivo', 'SOJA3.SA': 'Consumo Defensivo', 'JALL3.SA': 'Consumo Defensivo', 'TTEN3.SA': 'Consumo Defensivo', 'AGRO3.SA': 'Consumo Defensivo', 'SLCE3.SA': 'Consumo Defensivo',
    'HYPE3.SA': 'Saúde', 'FLRY3.SA': 'Saúde', 'RDOR3.SA': 'Saúde', 'HAPV3.SA': 'Saúde', 'MATD3.SA': 'Saúde', 'PNVL3.SA': 'Saúde', 'ODPV3.SA': 'Saúde', 'SAUD3.SA': 'Saúde',
    'VIVT3.SA': 'Serviços de Comunicação', 'TIMS3.SA': 'Serviços de Comunicação', 'FIQE3.SA': 'Serviços de Comunicação',
    'EZTC3.SA': 'Construção Civil', 'CYRE3.SA': 'Construção Civil', 'MRVE3.SA': 'Construção Civil', 'TEND3.SA': 'Construção Civil', 'DIRR3.SA': 'Construção Civil', 'TRIS3.SA': 'Construção Civil',
    'ITSA4.SA': 'Holdings', 'ITSA3.SA': 'Holdings', 'BRAP4.SA': 'Holdings', 'BRAP3.SA': 'Holdings'
}

@st.cache_data(ttl=300)
def _fetch_single_sector(ticker, a_type):
    if a_type == 'Cripto':
        return 'Criptomoedas'
    elif a_type == 'Renda Fixa':
        return 'Renda Fixa'
    elif a_type == 'Fundo CETIP':
        return 'Fundo CETIP'
    elif a_type == 'ETF':
        return 'ETF'
    elif a_type == 'Reits':
        return 'Reits-USA'
    else:
        ticker_clean = str(ticker).strip().upper()
        yf_ticker, aliases = _normalize_ticker_for_yf(ticker_clean)
        lookup_keys = [ticker_clean] + ([yf_ticker] if yf_ticker else []) + list(aliases)

        # Prioridade 1: Dicionários locais de Override (aceita ticker com ou sem .SA)
        if a_type == 'Fiis':
            for k in lookup_keys:
                if k in FII_TICKER_OVERRIDE:
                    return FII_TICKER_OVERRIDE[k]
        if a_type == 'Ações':
            for k in lookup_keys:
                if k in STOCK_TICKER_OVERRIDE:
                    return STOCK_TICKER_OVERRIDE[k]

        # Prioridade 2: Tentar yfinance (autenticação automática com crumb/cookie) com fallback para quoteSummary
        raw_sector = 'Outros'
        raw_industry = 'N/A'
        query_ticker = yf_ticker or ticker_clean

        try:
            info = yf.Ticker(query_ticker).info or {}
            if info:
                raw_sector = info.get('sector') or 'Outros'
                raw_industry = info.get('industry') or 'N/A'
        except Exception:
            pass

        if raw_sector == 'Outros':
            import requests
            url = f"https://query2.finance.yahoo.com/v10/finance/quoteSummary/{query_ticker}?modules=assetProfile"
            headers = {
                'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
                'Accept': 'application/json'
            }
            try:
                resp = requests.get(url, headers=headers, timeout=4)
                if resp.status_code == 200:
                    data = resp.json()
                    res = data.get('quoteSummary', {}).get('result', [])
                    if res and len(res) > 0 and res[0] is not None:
                        profile = res[0].get('assetProfile', {})
                        if profile:
                            raw_sector = profile.get('sector', 'Outros')
                            raw_industry = profile.get('industry', 'N/A')
            except Exception:
                pass

        if a_type == 'Fiis':
            return FII_SECTOR_MAP.get(raw_industry, 'Fiis - Outros')

        raw_industry_lower = raw_industry.lower()
        
        if raw_sector == 'Utilities':
            if any(term in raw_industry_lower for term in ['power', 'electric', 'renewable', 'utility']):
                return "Elétricas"
            else:
                return "Saneamento / Outras Utilidades"
                
        elif raw_sector == 'Energy':
            if any(term in raw_industry_lower for term in ['oil', 'gas', 'exploration', 'drilling', 'petroleum']):
                return "Óleo e Gás"
            else:
                return "Energia (Outros)"
                
        elif raw_sector in ['Industrials', 'Financial Services']:
            if any(term in raw_industry_lower for term in ['conglomerate', 'holding']):
                return "Holdings"
            else:
                return SECTOR_TRANSLATION.get(raw_sector, raw_sector)
        else:
            return SECTOR_TRANSLATION.get(raw_sector, raw_sector)

def fetch_asset_sectors(df_assets_tuple, is_auto_refresh=False):
    """
    Recebe uma tupla de (tickers, asset_types) e retorna um dicionário mapeando ticker -> setor.
    """
    if 'sector_cache_dict' not in st.session_state:
        st.session_state.sector_cache_dict = {}
        
    tickers, asset_types = df_assets_tuple
    sectors = {}
    for ticker, a_type in zip(tickers, asset_types):
        if ticker in sectors:
            continue
            
        if a_type in ['Cripto', 'Renda Fixa', 'Fundo CETIP']:
            sectors[ticker] = _fetch_single_sector(ticker, a_type)
            st.session_state.sector_cache_dict[ticker] = sectors[ticker]
        else:
            if ticker in st.session_state.sector_cache_dict:
                sectors[ticker] = st.session_state.sector_cache_dict[ticker]
            else:
                if is_auto_refresh:
                    fetched = _fetch_single_sector(ticker, a_type)
                    sectors[ticker] = fetched
                    st.session_state.sector_cache_dict[ticker] = fetched
                else:
                    sectors[ticker] = "Pendente (Auto-update)"
                    
    return sectors

@st.cache_data(ttl=3600)
def get_index_history(ticker, period="1y"):
    """Busca histórico de um índice via yfinance."""
    try:
        data = yf.Ticker(ticker).history(period=period)
        if not data.empty:
            return data['Close']
    except Exception as e:
        print(f"Erro ao buscar histórico de {ticker}: {e}")
    return pd.Series()

@st.cache_data(ttl=3600)
def get_bcb_history(code, start_date):
    """Busca histórico de uma série do BCB (SGS). Suporta paginação automática para períodos superiores a 8 anos."""
    import requests
    from datetime import datetime, timedelta
    
    # Converte start_date (date, datetime, Timestamp ou string) para pd.Timestamp tz-naive
    try:
        dt_obj = pd.to_datetime(start_date)
        start_dt = dt_obj.tz_localize(None) if hasattr(dt_obj, 'tz_localize') and dt_obj.tzinfo else dt_obj
    except Exception:
        sp_tz = ZoneInfo("America/Sao_Paulo")
        now_sp = datetime.now(sp_tz)
        start_dt = pd.to_datetime(f"{now_sp.year}-01-01")

    headers = {
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
        'Accept': 'application/json'
    }

    try:
        end_dt = pd.to_datetime("today").tz_localize(None)
        dfs = []
        curr_start = start_dt
        
        # O BCB SGS rejeita consultas de séries diárias acima de 10 anos (HTTP 406).
        # Fatiamos períodos longos em blocos de até 8 anos (2920 dias).
        while curr_start <= end_dt:
            curr_end = min(curr_start + timedelta(days=2920), end_dt)
            ini_str = curr_start.strftime('%d/%m/%Y')
            fim_str = curr_end.strftime('%d/%m/%Y')
            url = f"https://api.bcb.gov.br/dados/serie/bcdata.sgs.{code}/dados?formato=json&dataInicial={ini_str}&dataFinal={fim_str}"
            
            response = requests.get(url, timeout=30, headers=headers)
            if response.status_code == 200:
                data = response.json()
                if data:
                    dfs.append(pd.DataFrame(data))
            else:
                print(f"Erro BCB {code} [{ini_str} a {fim_str}]: Status {response.status_code}")
                
            curr_start = curr_end + timedelta(days=1)
            
        if not dfs:
            return pd.Series()
            
        df = pd.concat(dfs, ignore_index=True).drop_duplicates(subset=['data'])
        df['data'] = pd.to_datetime(df['data'], dayfirst=True)
        if hasattr(df['data'].dt, 'tz') and df['data'].dt.tz is not None:
            df['data'] = df['data'].dt.tz_localize(None)
        df['valor'] = df['valor'].astype(float)
        
        df = df[df['data'] >= start_dt]
        return df.set_index('data')['valor']
    except Exception as e:
        print(f"Erro ao buscar BCB {code}: {e}")
    return pd.Series()

def get_major_indices_history(months=18):
    """Retorna um DataFrame com o histórico acumulado dos principais índices."""
    from datetime import datetime, timedelta
    sp_tz = ZoneInfo("America/Sao_Paulo")
    start_date = (datetime.now(sp_tz).replace(tzinfo=None) - timedelta(days=months*31)).strftime('%Y-%m-%d')
    
    # 1. IBOV
    ibov = get_index_history("^BVSP", period="2y")
    
    # 2. IFIX
    # Usamos o XFIX11.SA (Trend ETF IFIX) como proxy altamente fidedigna pois IFIX.SA quebrou no YahooFinance
    ifix = get_index_history("XFIX11.SA", period="2y")
    
    # 3. CDI (4391) e 4. IPCA (433 - Variação Mensal %)
    cdi_mensal = get_bcb_history(4391, start_date)
    ipca_mensal = get_bcb_history(433, start_date)
    
    return {
        'ibov': ibov,
        'ifix': ifix,
        'cdi': cdi_mensal,
        'ipca': ipca_mensal
    }

@st.cache_data(ttl=3600)
def get_asset_price_history(ticker, start_date):
    """Busca o histórico de fechamento diário de um ativo."""
    try:
        start_str = pd.to_datetime(start_date).strftime('%Y-%m-%d')
        data = yf.download(ticker, start=start_str, progress=False)
        if not data.empty:
            if 'Close' in data:
                return data['Close']
            return data.iloc[:, 0] # Fallback
    except Exception as e:
        print(f"Erro ao buscar histórico de {ticker}: {e}")
    return pd.Series()

@st.cache_data(ttl=86400)
def get_master_cdi_history():
    """Busca a série histórica do CDI (SGS 12) dos últimos 5 anos e armazena em cache global."""
    from datetime import datetime, timedelta
    # O BCB limita consultas de séries diárias a janelas de no máximo 10 anos.
    # Usamos 5 anos como um compromisso entre performance e histórico.
    start_dt = (datetime.now() - timedelta(days=1825)).strftime('%Y-%m-%d')
    series = get_bcb_history(12, start_dt)
    if not series.empty:
        # Converte de % a.d. para fator diário (1 + taxa/100)
        return (1 + series / 100)
    return pd.Series()

@st.cache_data(ttl=86400)
def get_master_usd_history():
    """Busca a série histórica do USD/BRL desde 2000 e armazena em cache global."""
    try:
        data = yf.download("BRL=X", start="2000-01-01", progress=False)
        if not data.empty:
            # Garante que o índice seja datetime para facilitar o slicing
            data.index = pd.to_datetime(data.index).tz_localize(None)
            if 'Close' in data:
                return data['Close']
            return data.iloc[:, 0]
    except Exception as e:
        print(f"Erro ao buscar master USD: {e}")
    return pd.Series()

def get_daily_cdi_history(start_date):
    """Retorna a série de CDI fatiada do master ou busca especificamente se necessário."""
    dt = pd.to_datetime(start_date).tz_localize(None)
    
    # 1. Tentar usar o Master Cache
    master = get_master_cdi_history()
    if not master.empty:
        # Verifica se o Master Cache cobre a data solicitada (dt >= data inicial do cache)
        if master.index.min() <= dt:
            sliced = master[master.index >= dt]
            if not sliced.empty:
                return sliced
            
    # 2. Fallback: Busca específica se o master falhar ou se a data for anterior a 2010
    start_str = dt.strftime('%Y-%m-%d')
    series = get_bcb_history(12, start_str)
    if not series.empty:
        return (1 + series / 100)
    return pd.Series()

def get_usd_brl_history(start_date):
    """Retorna a série de USD/BRL fatiada do master ou busca especificamente se necessário."""
    dt = pd.to_datetime(start_date).tz_localize(None)
    
    # 1. Tentar usar o Master Cache
    master = get_master_usd_history()
    if not master.empty:
        # Verifica se o Master Cache cobre a data solicitada
        if master.index.min() <= dt:
            sliced = master[master.index >= dt]
            if not sliced.empty:
                return sliced
            
    # 2. Fallback: Busca específica
    try:
        start_str = dt.strftime('%Y-%m-%d')
        data = yf.download("BRL=X", start=start_str, progress=False)
        if not data.empty:
            data.index = pd.to_datetime(data.index).tz_localize(None)
            if 'Close' in data:
                return data['Close']
            return data.iloc[:, 0]
    except Exception as e:
        print(f"Erro ao buscar fallback USD: {e}")
    return pd.Series()

def _send_smtp_email(to_email, subject, html_content):
    """Função auxiliar centralizada para envio de e-mails via SMTP Gmail."""
    import smtplib
    from email.mime.text import MIMEText
    from email.mime.multipart import MIMEMultipart
    import os
    # pyrefly: ignore [missing-import]
    import streamlit as st
    
    # Busca credenciais de forma idêntica ao que funciona na recuperação de senha
    smtp_email = ""
    smtp_password = ""
    try:
        if "SMTP_EMAIL" in st.secrets:
            smtp_email = st.secrets["SMTP_EMAIL"]
            smtp_password = st.secrets["SMTP_PASSWORD"]
    except:
        pass
        
    if not smtp_email or not smtp_password:
        smtp_email = os.getenv("SMTP_EMAIL", "controlvalueoficial@gmail.com")
        smtp_password = os.getenv("SMTP_PASSWORD", "")

    if not smtp_email or not smtp_password:
        print("SMTP Credentials missing")
        return False, "Credenciais SMTP não encontradas."
        
    msg = MIMEMultipart("alternative")
    msg['Subject'] = subject
    msg['From'] = smtp_email
    msg['To'] = to_email
    msg.attach(MIMEText(html_content, 'html'))
    
    try:
        server = smtplib.SMTP('smtp.gmail.com', 587)
        server.starttls()
        server.login(smtp_email, smtp_password)
        server.send_message(msg)
        server.quit()
        return True, "E-mail enviado com sucesso."
    except Exception as e:
        print(f"SMTP erro: {e}")
        return False, str(e)

def send_password_reset_email(to_email, reset_link):
    html = f"""
    <html>
      <body style="font-family: Arial, sans-serif; color: #333;">
        <div style="max-width: 600px; margin: 0 auto; padding: 20px; border: 1px solid #eee; border-radius: 10px;">
            <h2 style="color: #3b82f6; text-align: center;">ControlValue</h2>
            <p>Olá,</p>
            <p>Recebemos uma solicitação para redefinir a senha da sua conta.</p>
            <p>Para redefinir sua senha, clique no botão abaixo (válido por 30 minutos):</p>
            <div style="text-align: center; margin: 30px 0;">
                <a href="{reset_link}" style="background-color: #3b82f6; color: white; padding: 12px 24px; text-decoration: none; border-radius: 5px; font-weight: bold; display: inline-block;">Redefinir Minha Senha</a>
            </div>
            <p style="font-size: 12px; color: #999;">Ou copie e cole este link no seu navegador:</p>
            <p style="font-size: 12px; color: #999; word-break: break-all;">{reset_link}</p>
        </div>
      </body>
    </html>
    """
    return _send_smtp_email(to_email, "Recuperação de Senha - ControlValue", html)

def send_exception_report_email(exception_details):
    # pyrefly: ignore [missing-import]
    import streamlit as st
    user_info = ""
    if 'user_id' in st.session_state:
        user_info = f"<p><b>User ID:</b> {st.session_state.user_id}</p>"
    
    html = f"""
    <html>
      <body style="font-family: 'Courier New', Courier, monospace; color: #333; background-color: #f9f9f9; padding: 20px;">
        <div style="max-width: 800px; margin: 0 auto; padding: 20px; border: 2px solid #ff4b4b; border-radius: 10px; background-color: white;">
            <h2 style="color: #ff4b4b; text-align: center;">🚨 Exception Capturada</h2>
            <p>Ocorreu um erro inesperado na aplicação ControlValue.</p>
            {user_info}
            <hr style="border: 0; border-top: 1px solid #eee;">
            <p><b>Detalhes da Exception:</b></p>
            <pre style="background-color: #1e1e1e; color: #d4d4d4; padding: 15px; border-radius: 5px; overflow-x: auto; white-space: pre-wrap;">{exception_details}</pre>
        </div>
      </body>
    </html>
    """
    target_email = os.getenv("ADMIN_EMAIL", os.getenv("SMTP_EMAIL", "controlvalueoficial@gmail.com"))
    success, msg = _send_smtp_email(target_email, "Exception capturada no App ControlValue", html)
    return success


def send_vg_precos_error_email(error_stage, error_details, to_email="julionietto@gmail.com"):
    """Envia um e-mail de alerta com o relato do erro ocorrido na rotina mensal automática de Ativos e Preços."""
    import html as html_lib
    from datetime import datetime

    now_sp = datetime.now(ZoneInfo("America/Sao_Paulo")).strftime("%d/%m/%Y às %H:%M:%S (BRT)")
    safe_stage = html_lib.escape(str(error_stage or "Rotina Mensal Ativos e Preços"))
    safe_details = html_lib.escape(str(error_details or "Erro não detalhado."))

    html_body = f"""
    <html>
      <body style="font-family: Arial, sans-serif; color: #333; background-color: #f9f9f9; padding: 20px;">
        <div style="max-width: 750px; margin: 0 auto; padding: 20px; border: 2px solid #dc2626; border-radius: 10px; background-color: #ffffff;">
            <h2 style="color: #dc2626; text-align: center;">🚨 Erro na Rotina Automática de Ativos e Preços</h2>
            <p>Ocorreu uma falha durante a execução agendada de fim de mês no <b>ControlValue</b> (<code>sync_job.py</code>).</p>
            <p><b>Data/Hora:</b> {now_sp}</p>
            <p><b>Etapa da Falha:</b> {safe_stage}</p>
            <hr style="border: 0; border-top: 1px solid #eee;">
            <p><b>Relato do Erro:</b></p>
            <pre style="background-color: #1e1e1e; color: #f8fafc; padding: 15px; border-radius: 6px; overflow-x: auto; white-space: pre-wrap; font-size: 13px;">{safe_details}</pre>
            <p style="font-size: 12px; color: #666; margin-top: 16px;">
                A atualização global das carteiras dos usuários foi protegida e não foi concluída devido a esta falha.
                Você pode reexecutar manualmente pelo menu <b>Admin &gt; Ativos e Preços</b>.
            </p>
        </div>
      </body>
    </html>
    """
    subject = f"🚨 Erro na Rotina Mensal Ativos e Preços ({safe_stage}) - ControlValue"
    return _send_smtp_email(to_email, subject, html_body)

def fetch_investidor10_proventos(tickers_with_types, max_workers=5):
    """
    Busca dados de proventos provisionados via scraping do Investidor10 de forma concorrente (multithread).
    Recebe uma lista de dicionários [{'ticker': 'PETR4', 'type': 'Ações'}, ...]
    Retorna (DataFrame, error_message, raw_json_list).
    """
    import os
    import time
    import random
    from datetime import datetime
    import pandas as pd
    # pyrefly: ignore [missing-import]
    from bs4 import BeautifulSoup
    from concurrent.futures import ThreadPoolExecutor, as_completed
    
    if not tickers_with_types:
        return pd.DataFrame(), "", []
        
    type_to_endpoint = {
        'Ações': 'acoes',
        'Fiis': 'fiis',
        'ETF': 'etfs',
        'Stocks': 'stocks',
        'Reits': 'reits'
    }

    all_dividends = []
    full_raw_response = []
    
    hoje = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
    
    try:
        # pyrefly: ignore [missing-import]
        from curl_cffi import requests as cffi_requests
    except Exception as e:
        print(f"Erro ao importar curl_cffi: {e}")
        return pd.DataFrame(), "", []

    custom_headers = {
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8",
        "Accept-Language": "pt-BR,pt;q=0.9,en-US;q=0.8,en;q=0.7",
        "Referer": "https://investidor10.com.br/",
        "Sec-Ch-Ua": '"Not_A Brand";v="8", "Chromium";v="120", "Google Chrome";v="120"',
        "Sec-Ch-Ua-Mobile": "?0",
        "Sec-Ch-Ua-Platform": '"Windows"',
        "Sec-Fetch-Dest": "document",
        "Sec-Fetch-Mode": "navigate",
        "Sec-Fetch-Site": "same-origin",
        "Upgrade-Insecure-Requests": "1"
    }

    def fetch_single_ticker(item):
        t = item['ticker']
        a_type = item['type']
        
        clean_t = t.strip().upper().replace(".SA", "")
        if not clean_t:
            return [], {clean_t: "Ticker inválido"}
            
        ep = type_to_endpoint.get(a_type, 'acoes')
        urls_to_try = [f"https://investidor10.com.br/{ep}/{clean_t.lower()}/"]
        if a_type == 'Stocks':
            urls_to_try.append(f"https://investidor10.com.br/bdrs/{clean_t.lower()}/")
            
        ticker_dividends = []
        raw_info = None
        
        try:
            session = cffi_requests.Session(impersonate='chrome120')
            session.headers.update(custom_headers)
        except Exception as e:
            return [], {clean_t: f"Erro ao criar sessão curl_cffi: {e}"}

        success = False
        for url in urls_to_try:
            if success:
                break
            try:
                response = session.get(url, timeout=12)
                if response.status_code == 200:
                    html = response.text
                    soup = BeautifulSoup(html, "html.parser")
                    
                    table = soup.find('table', id='table-dividends-history')
                    if not table:
                        raw_info = {clean_t: "Tabela de dividendos não encontrada na página."}
                        success = True
                        break
                        
                    rows = table.find('tbody').find_all('tr')
                    raw_info = {clean_t: f"Tabela encontrada com {len(rows)} proventos históricos/futuros."}
                    
                    for row in rows:
                        cols = row.find_all('td')
                        if len(cols) >= 4:
                            tipo_prov = cols[0].text.strip()
                            dt_com_str = cols[1].text.strip()
                            dt_pag_str = cols[2].text.strip()
                            valor_str = cols[3].text.strip().replace('R$', '').replace('$', '').strip()
                            
                            if dt_pag_str in ['N/A', '-', '']:
                                continue
                                
                            try:
                                dt_pag_obj = datetime.strptime(dt_pag_str, '%d/%m/%Y')
                            except:
                                continue
                                
                            if dt_pag_obj >= hoje:
                                try:
                                    valor = float(valor_str.replace('.', '').replace(',', '.'))
                                except:
                                    valor = 0.0
                                    
                                if valor > 0:
                                    ticker_dividends.append({
                                        'Ativo': clean_t,
                                        'Tipo': tipo_prov,
                                        'Data Com': dt_com_str,
                                        'Data Pagamento': dt_pag_str,
                                        'Valor': valor,
                                        'dt_pag_raw': dt_pag_obj
                                    })
                    success = True
                else:
                    raw_info = {clean_t: f"Erro HTTP {response.status_code}"}
            except Exception as e:
                raw_info = {clean_t: f"Exception: {str(e)}"}

        time.sleep(random.uniform(0.2, 0.6))
        return ticker_dividends, raw_info

    workers = min(max_workers, len(tickers_with_types))
    with ThreadPoolExecutor(max_workers=workers) as executor:
        futures = {executor.submit(fetch_single_ticker, item): item for item in tickers_with_types}
        for future in as_completed(futures):
            try:
                t_divs, raw_info = future.result()
                if t_divs:
                    all_dividends.extend(t_divs)
                if raw_info:
                    full_raw_response.append(raw_info)
            except Exception as exc:
                print(f"Exceção no worker de scraping do Investidor10: {exc}")

    if not all_dividends:
        return pd.DataFrame(), "", full_raw_response
        
    df = pd.DataFrame(all_dividends)
    
    # Agrupa por chaves únicas e soma o valor para evitar duplicidades no mesmo evento (Ex: TAEE11)
    df = df.groupby(['Ativo', 'Tipo', 'Data Com', 'Data Pagamento'], as_index=False).agg({
        'Valor': 'sum',
        'dt_pag_raw': 'first'
    })
    
    df = df.sort_values(by=['dt_pag_raw', 'Ativo'], ascending=[True, True])
    df = df.drop(columns=['dt_pag_raw'])
    
    return df, "", full_raw_response


def fetch_option_strike_opcoes_net(ticker):
    """
    Busca o valor atualizado do strike de uma opção no portal opcoes.net.br.
    Retorna o valor como float ou None se não encontrado.
    """
    import requests
    import re
    
    url = f"https://opcoes.net.br/{ticker}"
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    }
    
    try:
        response = requests.get(url, headers=headers, timeout=10)
        if response.status_code == 200:
            # Tenta extrair do título da página via regex
            # Ex: <title>EGIEE407 - Strike R$ 40,25 - Vencimento 15/05/2026</title>
            match = re.search(r"Strike R\$ ([\d,.]+)", response.text)
            if match:
                val_str = match.group(1).replace('.', '').replace(',', '.')
                return float(val_str)
    except Exception as e:
        print(f"Erro ao buscar strike de {ticker}: {e}")
        
    return None
