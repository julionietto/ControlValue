import pytest
from unittest.mock import patch, MagicMock
from vg_research_service import (
    parse_vg_carteira_html,
    fetch_vg_research_prices,
    VG_PAGES,
)
from db.ativos_precos import upsert_ativos_precos_batch


SAMPLE_VG_HTML = """
<html>
<body>
    <!-- Tabela auxiliar (simulador) que deve ser ignorada -->
    <table class="table table-sm">
        <thead>
            <tr><th># Fila</th><th>Ativo</th><th>Meta %</th><th>Cotação</th></tr>
        </thead>
        <tbody>
            <tr><td>1</td><td>ITSA4</td><td>10%</td><td>R$ 14,34</td></tr>
        </tbody>
    </table>

    <!-- Tabela 1: Ações (com Rank., Código, Preço Teto e Preço Justo) -->
    <table id="table-wallet-53" class="display table">
        <thead>
            <tr>
                <th>Rank.</th><th>Empresa</th><th>Setor</th><th>Código</th>
                <th>Preço</th><th>Var. Dia</th><th>Preço Teto</th><th>Preço Justo</th>
            </tr>
        </thead>
        <tbody>
            <tr>
                <td>1</td><td>ITAUSA</td><td>Holding</td>
                <td>
                    <!--[if BLOCK]><![endif]-->ITSA4<!--[if ENDBLOCK]><![endif]-->
                    <small class="txp-9"><a href="/relatorios?search=ITSA4">Ver Relatórios</a></small>
                </td>
                <td>R$ 14,34</td><td>1,77%</td><td>R$ 15,00</td><td>R$ 18,00</td>
            </tr>
            <tr>
                <td>2</td><td>VALE</td><td>Mineração</td>
                <td>
                    VALE3
                    <small class="txp-9"><a href="/relatorios?search=VALE3">Ver Relatórios</a></small>
                </td>
                <td>R$ 57,79</td><td>1,04%</td><td>R$ 65,00</td><td>R$ 82,50</td>
            </tr>
            <tr>
                <td>12</td><td>BANCO DO BRASIL</td><td>Bancos</td>
                <td>
                    BBAS3
                    <small class="txp-9"><a href="/relatorios?search=BBAS3">Ver Relatórios</a></small>
                </td>
                <td>R$ 16,84</td><td>-0,35%</td><td>R$ 16,00</td><td>R$ 20,00</td>
            </tr>
            <!-- Ativo sem preço teto -> NÃO deve ser coletado -->
            <tr>
                <td>13</td><td>SEM TETO SA</td><td>Outros</td>
                <td>SEMT3</td>
                <td>R$ 10,00</td><td>0,00%</td><td>-</td><td>R$ 12,00</td>
            </tr>
        </tbody>
    </table>

    <!-- Tabela 2: FIIs (tem Preço Teto mas não tem Preço Justo) -->
    <table id="table-wallet-2" class="display table">
        <thead>
            <tr>
                <th>Rank.</th><th>Empresa</th><th>Setor</th><th>Código</th>
                <th>Preço</th><th>Var. Dia</th><th>Preço Teto</th><th>PVP</th>
            </tr>
        </thead>
        <tbody>
            <tr>
                <td>8</td><td>BRC RENDA CORPORATIVA</td><td>Lajes</td>
                <td>FATN11 <small><a href="/relatorios?search=FATN11">Ver Relatórios</a></small></td>
                <td>R$ 79,87</td><td>0,47%</td><td>R$ 107,77</td><td>0,81%</td>
            </tr>
        </tbody>
    </table>

    <!-- Tabela 3: Sem coluna Rank. e com VALE3 duplicado (deve preservar 65,00 da carteira principal) -->
    <table id="table-wallet-12" class="display table">
        <thead>
            <tr>
                <th>Empresa</th><th>Setor</th><th>Código</th>
                <th>Preço</th><th>Var. Dia</th><th>Preço Teto</th><th>Preço Justo</th>
            </tr>
        </thead>
        <tbody>
            <tr>
                <td>VALE ON NM</td><td>Mineração</td>
                <td>VALE3 <small><a href="/relatorios?search=VALE3">Ver Relatórios</a></small></td>
                <td>R$ 57,79</td><td>1,04%</td><td>R$ 64,00</td><td>R$ 82,50</td>
            </tr>
            <tr>
                <td>ALUPAR</td><td>Energia</td>
                <td>ALUP11 <small><a href="/relatorios?search=ALUP11">Ver Relatórios</a></small></td>
                <td>R$ 34,94</td><td>1,15%</td><td>R$ 32,00</td><td>R$ 35,50</td>
            </tr>
        </tbody>
    </table>
</body>
</html>
"""

SAMPLE_VG_RADAR_BR_HTML = """
<html><body>
    <table id="table-wallet-54">
        <thead>
            <tr>
                <th>Empresa</th><th>Setor</th><th>Código</th><th>Preço</th>
                <th>Var. Dia</th><th>Preço Teto</th><th>Preço Justo</th><th>&lt; Preço teto</th>
            </tr>
        </thead>
        <tbody>
            <tr>
                <td>SANEPAR</td><td>Saneamento</td>
                <td>SAPR4 <small><a href="/relatorios?search=SAPR4">Ver Relatórios</a></small></td>
                <td>R$ 6,92</td><td>1,31%</td><td>R$ 5,70</td><td>R$ 7,20</td><td>NÃO</td>
            </tr>
        </tbody>
    </table>
</body></html>
"""

SAMPLE_USD_CARTEIRA_HTML = """
<html><body>
    <table id="table-wallet-36">
        <thead>
            <tr>
                <th>Rank.</th><th>Empresa</th><th>Setor</th><th>Código</th><th>BDR</th>
                <th>Preço</th><th>Var. Dia</th><th>Preço Teto</th><th>Preço Justo</th>
            </tr>
        </thead>
        <tbody>
            <tr>
                <td>7</td><td>AGREE REALTY CORP.</td><td>Varejo</td>
                <td>ADC <small><a href="/relatorios?search=ADC">Ver Relatórios</a></small></td>
                <td>-</td><td>$ 72,04</td><td>-1,61%</td><td>$ 83,60</td><td>$ 88,00</td>
            </tr>
            <tr>
                <td>1</td><td>REALTY INCOME</td><td>Varejo</td>
                <td>O <small><a href="/relatorios?search=O">Ver Relatórios</a></small></td>
                <td>R1IN34</td><td>$ 55,00</td><td>0,10%</td><td>$ 60,00</td><td>$ 70,00</td>
            </tr>
        </tbody>
    </table>
</body></html>
"""

SAMPLE_USD_RADAR_HTML = """
<html><body>
    <table id="table-wallet-13">
        <thead>
            <tr>
                <th>Empresa</th><th>Setor</th><th>Código</th><th>BDR</th>
                <th>Preço</th><th>Var. Dia</th><th>Preço Teto</th><th>Preço Justo</th><th>&lt; Preço teto</th>
            </tr>
        </thead>
        <tbody>
            <tr>
                <td>DOMINION ENERGY</td><td>Energia</td>
                <td>D <small><a href="/relatorios?search=D">Ver Relatórios</a></small></td>
                <td>D1OM34</td><td>$ 68,16</td><td>0,16%</td><td>$ 67,50</td><td>$ 75,00</td><td>NÃO</td>
            </tr>
        </tbody>
    </table>
    <!-- Tabela de ETFs SEM coluna Preço Teto (apenas '< Preço teto') -> NÃO deve ser coletada -->
    <table id="table-wallet-61">
        <thead>
            <tr>
                <th>Empresa</th><th>Código</th><th>Preço</th><th>Var. Dia</th><th>&lt; Preço teto</th><th>DY</th>
            </tr>
        </thead>
        <tbody>
            <tr>
                <td>VANGUARD HIGH DIVIDEND YIELD ETF</td>
                <td>VYM <small><a href="/relatorios?search=VYM">Ver Relatórios</a></small></td>
                <td>$ 160,85</td><td>0,17%</td><td>SIM</td><td>2,17%</td>
            </tr>
        </tbody>
    </table>
</body></html>
"""


def test_parse_vg_carteira_html_extracts_all_tables_alphabetically():
    records = parse_vg_carteira_html(SAMPLE_VG_HTML, default_mercado="Brasil")

    # Deve ordenar alfabeticamente pelo código e ignorar SEMT3 (sem preço teto)
    codigos = [r["codigo"] for r in records]
    assert codigos == ["ALUP11", "BBAS3", "FATN11", "ITSA4", "VALE3"]
    assert "SEMT3" not in codigos

    by_code = {r["codigo"]: r for r in records}

    # ITSA4
    assert by_code["ITSA4"]["preco_teto"] == 15.00
    assert by_code["ITSA4"]["preco_justo"] == 18.00
    assert by_code["ITSA4"]["mercado"] == "Brasil"

    # BBAS3
    assert by_code["BBAS3"]["preco_teto"] == 16.00
    assert by_code["BBAS3"]["preco_justo"] == 20.00

    # FII sem coluna Preço Justo -> calcula Preço Justo = Preço Teto * 1.20 (arredondado para 2 casas)
    assert by_code["FATN11"]["preco_teto"] == 107.77
    assert by_code["FATN11"]["preco_justo"] == round(107.77 * 1.20, 2)

    # VALE3 duplicado -> preserva o primeiro valor (65,00)
    assert by_code["VALE3"]["preco_teto"] == 65.00
    assert by_code["VALE3"]["preco_justo"] == 82.50

    # Tabela sem Rank. (ALUP11)
    assert by_code["ALUP11"]["preco_teto"] == 32.00
    assert by_code["ALUP11"]["preco_justo"] == 35.50


def test_parse_vg_usd_radar_skips_tables_without_preco_teto_and_keeps_single_letter_ticker():
    records = parse_vg_carteira_html(SAMPLE_USD_RADAR_HTML, default_mercado="EUA")
    codigos = [r["codigo"] for r in records]

    # Deve incluir 'D' (1 letra) em EUA e ignorar 'VYM' (não tem coluna Preço Teto, apenas '< Preço teto')
    assert codigos == ["D"]
    assert records[0]["preco_teto"] == 67.50
    assert records[0]["preco_justo"] == 75.00
    assert records[0]["mercado"] == "EUA"


def test_fetch_vg_research_prices_missing_credentials():
    with patch("vg_research_service.get_vg_research_credentials", return_value=("", "")):
        ok, msg, records = fetch_vg_research_prices()
        assert ok is False
        assert "credenciais" in msg.lower()
        assert records == []


def test_fetch_vg_research_prices_success_all_four_pages_mocked():
    mock_session = MagicMock()

    def make_resp(url, html):
        r = MagicMock()
        r.status_code = 200
        r.url = url
        r.text = html
        return r

    login_get_resp = make_resp(
        "https://www.vgresearch.com.br/login",
        '<form action="https://www.vgresearch.com.br/login" method="POST"><input type="hidden" name="_token" value="csrf123"></form>',
    )
    login_post_resp = make_resp("https://www.vgresearch.com.br/portal-do-cliente", "")

    page_htmls = [
        SAMPLE_VG_HTML,
        SAMPLE_VG_RADAR_BR_HTML,
        SAMPLE_USD_CARTEIRA_HTML,
        SAMPLE_USD_RADAR_HTML,
    ]
    page_resps = [make_resp(url, html) for (url, _), html in zip(VG_PAGES, page_htmls)]

    mock_session.get.side_effect = [login_get_resp] + page_resps
    mock_session.post.return_value = login_post_resp

    with patch("vg_research_service.cffi_requests.Session", return_value=mock_session):
        ok, msg, records = fetch_vg_research_prices(email="test@example.com", password="secret")
        assert ok is True
        assert len(records) == 9
        assert [r["codigo"] for r in records] == [
            "ADC", "ALUP11", "BBAS3", "D", "FATN11", "ITSA4", "O", "SAPR4", "VALE3"
        ]

        by_code = {r["codigo"]: r for r in records}
        # Moeda / Mercado EUA garantidos nas 2 últimas páginas
        assert by_code["ADC"]["mercado"] == "EUA"
        assert by_code["O"]["mercado"] == "EUA"
        assert by_code["D"]["mercado"] == "EUA"
        # Brasil nas 2 primeiras páginas
        assert by_code["SAPR4"]["mercado"] == "Brasil"
        assert by_code["ITSA4"]["mercado"] == "Brasil"
        # Ativos sem preço teto ignorados
        assert "VYM" not in by_code
        assert "SEMT3" not in by_code

        # Garante que todas as 4 URLs foram requisitadas após o login
        requested_urls = [c.args[0] for c in mock_session.get.call_args_list]
        assert requested_urls == ["https://www.vgresearch.com.br/login"] + [u for u, _ in VG_PAGES]


def test_fetch_vg_research_prices_login_failure():
    mock_session = MagicMock()

    login_get_resp = MagicMock()
    login_get_resp.status_code = 200
    login_get_resp.text = '<form action="/login" method="POST"><input type="hidden" name="_token" value="tok"></form>'

    login_post_resp = MagicMock()
    login_post_resp.status_code = 200
    login_post_resp.url = "https://www.vgresearch.com.br/login"

    mock_session.get.return_value = login_get_resp
    mock_session.post.return_value = login_post_resp

    with patch("vg_research_service.cffi_requests.Session", return_value=mock_session):
        ok, msg, records = fetch_vg_research_prices(email="wrong@example.com", password="bad")
        assert ok is False
        assert "falha ao autenticar" in msg.lower()
        assert records == []


def test_upsert_ativos_precos_batch_mocked():
    mock_cursor = MagicMock()
    mock_conn = MagicMock()
    mock_conn.__enter__.return_value = mock_conn
    mock_conn.cursor.return_value = mock_cursor

    records = [
        {"codigo": "VALE3", "preco_teto": 65.0, "preco_justo": 82.5, "mercado": "Brasil"},
        {"codigo": "ADC", "preco_teto": 83.6, "preco_justo": 88.0, "mercado": "EUA"},
    ]

    with patch("db.ativos_precos.get_db_connection", return_value=mock_conn), \
         patch("db.ativos_precos.clear_db_cache") as mock_clear:
        ok, msg, total = upsert_ativos_precos_batch(records, replace_existing=False)
        assert ok is True
        assert total == 2
        mock_conn.commit.assert_called_once()
        mock_clear.assert_called_once()

        # Deve inserir em ordem alfabética (ADC depois VALE3)
        executed_codigos = [call.args[1][0] for call in mock_cursor.execute.call_args_list]
        assert executed_codigos == ["ADC", "VALE3"]


def test_is_last_day_of_month_all_calendar_cases():
    from datetime import datetime
    from zoneinfo import ZoneInfo
    from sync_job import is_last_day_of_month

    sp = ZoneInfo("America/Sao_Paulo")

    # Mês de 30 dias (novembro)
    assert is_last_day_of_month(datetime(2026, 11, 29, 18, 23, tzinfo=sp)) is False
    assert is_last_day_of_month(datetime(2026, 11, 30, 18, 23, tzinfo=sp)) is True

    # Mês de 31 dias (dezembro)
    assert is_last_day_of_month(datetime(2026, 12, 30, 18, 23, tzinfo=sp)) is False
    assert is_last_day_of_month(datetime(2026, 12, 31, 18, 23, tzinfo=sp)) is True

    # Fevereiro normal (2026 = 28 dias) e bissexto (2028 = 29 dias)
    assert is_last_day_of_month(datetime(2026, 2, 27, 18, 23, tzinfo=sp)) is False
    assert is_last_day_of_month(datetime(2026, 2, 28, 18, 23, tzinfo=sp)) is True
    assert is_last_day_of_month(datetime(2028, 2, 28, 18, 23, tzinfo=sp)) is False
    assert is_last_day_of_month(datetime(2028, 2, 29, 18, 23, tzinfo=sp)) is True

    # Atraso do GitHub Actions após meia-noite (00:20 do dia 01/01 pertence ao ciclo de 31/12)
    assert is_last_day_of_month(datetime(2027, 1, 1, 0, 20, tzinfo=sp)) is True
    # Após 06:00 do dia 01/01 já pertence ao ciclo do dia 01/01
    assert is_last_day_of_month(datetime(2027, 1, 1, 6, 5, tzinfo=sp)) is False


def test_run_monthly_ativos_precos_sync_skips_when_not_last_day():
    from datetime import datetime
    from zoneinfo import ZoneInfo
    from sync_job import run_monthly_ativos_precos_sync

    sp = ZoneInfo("America/Sao_Paulo")
    mid_month = datetime(2026, 12, 15, 18, 23, tzinfo=sp)

    with patch("vg_research_service.fetch_vg_research_prices") as mock_scrape, \
         patch("sync_job.svc.send_vg_precos_error_email") as mock_mail:
        ok, msg = run_monthly_ativos_precos_sync(mid_month)
        assert ok is True
        assert msg == "SKIPPED"
        mock_scrape.assert_not_called()
        mock_mail.assert_not_called()


def test_run_monthly_ativos_precos_sync_full_success_on_last_day():
    from datetime import datetime
    from zoneinfo import ZoneInfo
    from sync_job import run_monthly_ativos_precos_sync

    sp = ZoneInfo("America/Sao_Paulo")
    last_day = datetime(2026, 12, 31, 18, 23, tzinfo=sp)
    sample_records = [{"codigo": "ITSA4", "preco_teto": 15.0, "preco_justo": 18.0, "mercado": "Brasil"}]

    with patch("vg_research_service.fetch_vg_research_prices", return_value=(True, "1 ativo extraído", sample_records)) as mock_scrape, \
         patch("sync_job.db.upsert_ativos_precos_batch", return_value=(True, "1 salvo", 1)) as mock_save, \
         patch("sync_job.db.update_user_assets_from_ativos_precos", return_value=(True, "3 ativos atualizados", 3, 2)) as mock_upd, \
         patch("sync_job.svc.send_vg_precos_error_email") as mock_mail:
        ok, msg = run_monthly_ativos_precos_sync(last_day)
        assert ok is True
        assert "3 ativos atualizados" in msg
        mock_scrape.assert_called_once()
        mock_save.assert_called_once_with(sample_records, replace_existing=False)
        mock_upd.assert_called_once()
        mock_mail.assert_not_called()


def test_run_monthly_ativos_precos_sync_sends_email_on_scrape_error():
    from datetime import datetime
    from zoneinfo import ZoneInfo
    from sync_job import run_monthly_ativos_precos_sync

    sp = ZoneInfo("America/Sao_Paulo")
    last_day = datetime(2026, 12, 31, 18, 23, tzinfo=sp)

    with patch("vg_research_service.fetch_vg_research_prices", return_value=(False, "Falha HTTP 500 na VG Research", [])), \
         patch("sync_job.db.upsert_ativos_precos_batch") as mock_save, \
         patch("sync_job.db.update_user_assets_from_ativos_precos") as mock_upd, \
         patch("sync_job.svc.send_vg_precos_error_email", return_value=(True, "ok")) as mock_mail:
        ok, msg = run_monthly_ativos_precos_sync(last_day)
        assert ok is False
        assert "HTTP 500" in msg
        mock_save.assert_not_called()
        mock_upd.assert_not_called()
        mock_mail.assert_called_once()
        assert mock_mail.call_args.kwargs["to_email"] == "julionietto@gmail.com"
        assert "HTTP 500" in mock_mail.call_args.args[1]


def test_run_monthly_ativos_precos_sync_sends_email_on_unexpected_exception():
    from datetime import datetime
    from zoneinfo import ZoneInfo
    from sync_job import run_monthly_ativos_precos_sync

    sp = ZoneInfo("America/Sao_Paulo")
    last_day = datetime(2026, 12, 31, 18, 23, tzinfo=sp)

    with patch("vg_research_service.fetch_vg_research_prices", side_effect=RuntimeError("Timeout inesperado")), \
         patch("sync_job.svc.send_vg_precos_error_email", return_value=(True, "ok")) as mock_mail:
        ok, msg = run_monthly_ativos_precos_sync(last_day)
        assert ok is False
        assert "Timeout inesperado" in msg
        mock_mail.assert_called_once()
        assert mock_mail.call_args.kwargs["to_email"] == "julionietto@gmail.com"
        assert "Timeout inesperado" in mock_mail.call_args.args[1]


def test_send_vg_precos_error_email_formats_and_targets_julio():
    import services as svc

    with patch("services._send_smtp_email", return_value=(True, "E-mail enviado")) as mock_smtp:
        ok, msg = svc.send_vg_precos_error_email("Buscar Preços", "Erro <critico> de conexão")
        assert ok is True
        mock_smtp.assert_called_once()
        to_addr, subject, html_body = mock_smtp.call_args.args
        assert to_addr == "julionietto@gmail.com"
        assert "Ativos e Preços" in subject
        assert "Erro &lt;critico&gt; de conexão" in html_body
