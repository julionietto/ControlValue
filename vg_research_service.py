import json
import os
import unicodedata
from pathlib import Path
from bs4 import BeautifulSoup, Comment
from curl_cffi import requests as cffi_requests
from dotenv import load_dotenv
from db.ativos_precos import _parse_price_value

LOGIN_URL = "https://www.vgresearch.com.br/login"
CARTEIRA_URL = "https://www.vgresearch.com.br/portal-do-cliente/vg-vip/carteira"

load_dotenv()


def _normalize_header(text: str) -> str:
    """Normaliza cabeçalhos HTML removendo acentos, espaços extras e deixando em minúsculas."""
    if not text:
        return ""
    clean = " ".join(str(text).strip().lower().split())
    nfkd = unicodedata.normalize("NFKD", clean)
    return "".join(c for c in nfkd if not unicodedata.combining(c))


def get_vg_research_credentials() -> tuple[str, str]:
    """
    Obtém as credenciais da VG Research na seguinte ordem de prioridade:
    1. st.secrets (Streamlit Cloud)
    2. Variáveis de ambiente / .env (VG_RESEARCH_EMAIL e VG_RESEARCH_PASSWORD)
    3. Arquivo local opcional vg_credentials.json (ignorado pelo git)
    """
    email = ""
    password = ""

    # 1. Streamlit Secrets
    try:
        import streamlit as st
        if "VG_RESEARCH_EMAIL" in st.secrets and "VG_RESEARCH_PASSWORD" in st.secrets:
            email = str(st.secrets["VG_RESEARCH_EMAIL"]).strip()
            password = str(st.secrets["VG_RESEARCH_PASSWORD"]).strip()
            if email and password:
                return email, password
    except Exception:
        pass

    # 2. Variáveis de ambiente / .env
    load_dotenv()
    email = os.getenv("VG_RESEARCH_EMAIL", "").strip()
    password = os.getenv("VG_RESEARCH_PASSWORD", "").strip()
    if email and password:
        return email, password

    # 3. Arquivo local opcional vg_credentials.json
    cred_path = Path(__file__).resolve().parent / "vg_credentials.json"
    if cred_path.exists():
        try:
            data = json.loads(cred_path.read_text(encoding="utf-8"))
            email = str(data.get("email", "")).strip()
            password = str(data.get("password", "")).strip()
            if email and password:
                return email, password
        except Exception:
            pass

    return "", ""


def _extract_ticker_from_cell(td) -> str:
    """Extrai apenas o código do ativo da célula, ignorando comentários HTML (Livewire) e links auxiliares como 'Ver Relatórios'."""
    direct_texts = [
        str(node).strip()
        for node in td.find_all(string=True, recursive=False)
        if not isinstance(node, Comment) and str(node).strip()
    ]
    if direct_texts:
        raw = direct_texts[0]
    else:
        raw = td.get_text(" ", strip=True)

    tokens = raw.split()
    if not tokens:
        return ""
    return tokens[0].strip().upper()


def _detect_mercado_from_price_text(price_text: str) -> str:
    """Detecta o mercado com base no símbolo de moeda exibido no preço."""
    txt = str(price_text or "").upper()
    if "US$" in txt or ("$" in txt and "R$" not in txt):
        return "EUA"
    return "Brasil"


def parse_vg_carteira_html(html_content: str) -> list[dict]:
    """
    Analisa o HTML da página de carteiras da VG Research e extrai Código, Preço Teto e Preço Justo
    de todas as tabelas que contenham essas colunas.

    Retorna uma lista de dicionários ordenada alfabeticamente por 'codigo'.
    """
    if not html_content:
        return []

    soup = BeautifulSoup(html_content, "html.parser")
    extracted = {}

    for table in soup.find_all("table"):
        thead = table.find("thead")
        header_cells = thead.find_all("th") if thead else table.find_all("th")
        if not header_cells:
            continue

        norm_headers = [_normalize_header(th.get_text(" ", strip=True)) for th in header_cells]

        idx_codigo = next((i for i, h in enumerate(norm_headers) if "codigo" in h or "ticker" in h), None)
        idx_teto = next((i for i, h in enumerate(norm_headers) if "preco teto" in h or h == "teto"), None)
        idx_justo = next((i for i, h in enumerate(norm_headers) if "preco justo" in h or h == "justo"), None)

        # Ignora tabelas auxiliares (ex: simuladores) que não tenham coluna de Código e Preço Teto/Justo
        if idx_codigo is None or (idx_teto is None and idx_justo is None):
            continue

        tbody = table.find("tbody")
        rows = tbody.find_all("tr") if tbody else table.find_all("tr")[1:]

        for tr in rows:
            tds = tr.find_all("td")
            if not tds or idx_codigo >= len(tds):
                continue

            codigo = _extract_ticker_from_cell(tds[idx_codigo])
            if not codigo or len(codigo) < 2:
                continue

            raw_teto = tds[idx_teto].get_text(" ", strip=True) if (idx_teto is not None and idx_teto < len(tds)) else ""
            raw_justo = tds[idx_justo].get_text(" ", strip=True) if (idx_justo is not None and idx_justo < len(tds)) else ""

            preco_teto = _parse_price_value(raw_teto)
            preco_justo = _parse_price_value(raw_justo)
            mercado = _detect_mercado_from_price_text(raw_teto or raw_justo)

            if codigo not in extracted:
                extracted[codigo] = {
                    "codigo": codigo,
                    "preco_teto": preco_teto,
                    "preco_justo": preco_justo,
                    "mercado": mercado,
                }
            else:
                # Preserva os valores da primeira tabela (carteira principal), preenchendo apenas campos zerados
                if extracted[codigo]["preco_teto"] <= 0.0 and preco_teto > 0.0:
                    extracted[codigo]["preco_teto"] = preco_teto
                if extracted[codigo]["preco_justo"] <= 0.0 and preco_justo > 0.0:
                    extracted[codigo]["preco_justo"] = preco_justo

    # Regra de negócio: ativos sem Preço Justo coletado do site usam Preço Teto * 1.20
    for item in extracted.values():
        if item["preco_justo"] <= 0.0 and item["preco_teto"] > 0.0:
            item["preco_justo"] = round(item["preco_teto"] * 1.20, 2)

    return sorted(extracted.values(), key=lambda item: item["codigo"])


def fetch_vg_research_prices(email: str = None, password: str = None) -> tuple[bool, str, list[dict]]:
    """
    Realiza login na plataforma VG Research e extrai os códigos, preços teto e preços justo
    das tabelas da carteira VG VIP.

    Retorna: (sucesso: bool, mensagem: str, registros: list[dict])
    """
    if not email or not password:
        cred_email, cred_password = get_vg_research_credentials()
        email = email or cred_email
        password = password or cred_password

    if not email or not password:
        return (
            False,
            "Credenciais da VG Research não configuradas. Defina VG_RESEARCH_EMAIL e VG_RESEARCH_PASSWORD no .env ou nos Secrets do Streamlit.",
            [],
        )

    try:
        session = cffi_requests.Session(impersonate="chrome")

        # 1. Acessa a página de login e obtém o CSRF token
        login_page = session.get(LOGIN_URL, timeout=30)
        if login_page.status_code != 200:
            return False, f"Erro ao acessar página de login da VG Research (HTTP {login_page.status_code}).", []

        login_soup = BeautifulSoup(login_page.text, "html.parser")
        token_input = login_soup.find("input", {"name": "_token"})
        csrf_token = token_input.get("value") if token_input else None

        form = login_soup.find("form")
        post_url = form.get("action") if form and form.get("action") else LOGIN_URL
        if post_url.startswith("/"):
            post_url = f"https://www.vgresearch.com.br{post_url}"

        payload = {
            "email": email,
            "password": password,
        }
        if csrf_token:
            payload["_token"] = csrf_token

        # 2. Submete o formulário de autenticação ("Acessar Conta")
        login_resp = session.post(post_url, data=payload, allow_redirects=True, timeout=30)
        if login_resp.status_code != 200 or "/login" in str(login_resp.url).lower():
            return False, "Falha ao autenticar na VG Research. Verifique o e-mail e a senha configurados.", []

        # 3. Acessa a página das carteiras VG VIP
        carteira_resp = session.get(CARTEIRA_URL, allow_redirects=True, timeout=30)
        if carteira_resp.status_code != 200 or "/login" in str(carteira_resp.url).lower():
            return False, f"Não foi possível acessar a página da carteira VG VIP (HTTP {carteira_resp.status_code}).", []

        # 4. Faz o parse de todas as tabelas de ativos
        records = parse_vg_carteira_html(carteira_resp.text)
        if not records:
            return False, "Nenhum ativo encontrado nas tabelas da carteira VG Research.", []

        return True, f"{len(records)} ativo(s) extraído(s) com sucesso da VG Research.", records

    except Exception as e:
        return False, f"Erro durante o web scraping da VG Research: {str(e)}", []
