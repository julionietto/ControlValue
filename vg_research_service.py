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

VG_PAGES = [
    ("https://www.vgresearch.com.br/portal-do-cliente/vg-vip/carteira", "Brasil"),
    ("https://www.vgresearch.com.br/portal-do-cliente/vg-vip/radar", "Brasil"),
    ("https://www.vgresearch.com.br/portal-do-cliente/dividendos-em-dolar/carteira", "EUA"),
    ("https://www.vgresearch.com.br/portal-do-cliente/dividendos-em-dolar/radar", "EUA"),
]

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


def parse_vg_carteira_html(html_content: str, default_mercado: str = None) -> list[dict]:
    """
    Analisa o HTML de uma página da VG Research (carteira ou radar) e extrai
    Código, Preço Teto e Preço Justo das tabelas que possuam Preço Teto.

    Regras de negócio:
    - Ativos sem Preço Teto válido (<= 0) ou tabelas sem coluna 'Preço Teto' são ignorados.
    - Ativos sem Preço Justo coletado do site utilizam: Preço Justo = round(Preço Teto * 1.20, 2).
    - Se default_mercado for informado (ex: 'Brasil' ou 'EUA'), é aplicado aos registros extraídos.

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

        idx_codigo = next((i for i, h in enumerate(norm_headers) if h in ("codigo", "ticker") or "codigo" in h), None)
        idx_teto = next((i for i, h in enumerate(norm_headers) if h in ("preco teto", "teto")), None)
        idx_justo = next((i for i, h in enumerate(norm_headers) if h in ("preco justo", "justo")), None)

        # Ignora tabelas auxiliares ou tabelas que não possuam coluna 'Código' e 'Preço Teto'
        if idx_codigo is None or idx_teto is None:
            continue

        tbody = table.find("tbody")
        rows = tbody.find_all("tr") if tbody else table.find_all("tr")[1:]

        for tr in rows:
            tds = tr.find_all("td")
            if not tds or idx_codigo >= len(tds) or idx_teto >= len(tds):
                continue

            codigo = _extract_ticker_from_cell(tds[idx_codigo])
            if not codigo or not any(ch.isalnum() for ch in codigo):
                continue

            raw_teto = tds[idx_teto].get_text(" ", strip=True)
            preco_teto = _parse_price_value(raw_teto)

            # Regra: ativos sem preço teto válido não devem ser coletados
            if preco_teto <= 0.0:
                continue

            raw_justo = tds[idx_justo].get_text(" ", strip=True) if (idx_justo is not None and idx_justo < len(tds)) else ""
            preco_justo = _parse_price_value(raw_justo)
            mercado = default_mercado if default_mercado else _detect_mercado_from_price_text(raw_teto or raw_justo)

            if codigo not in extracted:
                extracted[codigo] = {
                    "codigo": codigo,
                    "preco_teto": preco_teto,
                    "preco_justo": preco_justo,
                    "mercado": mercado,
                }
            else:
                # Preserva os valores da primeira ocorrência (carteira principal), preenchendo apenas campos zerados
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
    das páginas configuradas em VG_PAGES:
    - VG VIP: carteira e radar (Brasil / BRL)
    - Dividendos em Dólar: carteira e radar (EUA / USD)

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

        # 3. Percorre todas as páginas configuradas (VG VIP + Dividendos em Dólar)
        consolidated = {}
        pages_ok = 0

        for page_url, default_mercado in VG_PAGES:
            resp = session.get(page_url, allow_redirects=True, timeout=30)
            if resp.status_code != 200 or "/login" in str(resp.url).lower():
                continue

            pages_ok += 1
            page_records = parse_vg_carteira_html(resp.text, default_mercado=default_mercado)
            for rec in page_records:
                codigo = rec["codigo"]
                if codigo not in consolidated:
                    consolidated[codigo] = rec
                else:
                    if consolidated[codigo]["preco_justo"] <= 0.0 and rec["preco_justo"] > 0.0:
                        consolidated[codigo]["preco_justo"] = rec["preco_justo"]

        if pages_ok == 0:
            return False, "Não foi possível acessar as páginas de carteiras/radar da VG Research.", []

        records = sorted(consolidated.values(), key=lambda item: item["codigo"])
        if not records:
            return False, "Nenhum ativo com Preço Teto válido encontrado nas páginas da VG Research.", []

        br_count = sum(1 for r in records if r["mercado"] == "Brasil")
        us_count = sum(1 for r in records if r["mercado"] == "EUA")
        return (
            True,
            f"{len(records)} ativo(s) extraído(s) com sucesso da VG Research ({br_count} Brasil / {us_count} EUA).",
            records,
        )

    except Exception as e:
        return False, f"Erro durante o web scraping da VG Research: {str(e)}", []
