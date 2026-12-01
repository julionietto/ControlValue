import pytest
from unittest.mock import patch, MagicMock
from vg_research_service import (
    parse_vg_carteira_html,
    fetch_vg_research_prices,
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


def test_parse_vg_carteira_html_extracts_all_tables_alphabetically():
    records = parse_vg_carteira_html(SAMPLE_VG_HTML)

    # Deve ordenar alfabeticamente pelo código
    codigos = [r["codigo"] for r in records]
    assert codigos == ["ALUP11", "BBAS3", "FATN11", "ITSA4", "VALE3"]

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


def test_fetch_vg_research_prices_missing_credentials():
    with patch("vg_research_service.get_vg_research_credentials", return_value=("", "")):
        ok, msg, records = fetch_vg_research_prices()
        assert ok is False
        assert "credenciais" in msg.lower()
        assert records == []


def test_fetch_vg_research_prices_success_mocked():
    mock_session = MagicMock()

    login_get_resp = MagicMock()
    login_get_resp.status_code = 200
    login_get_resp.text = '<form action="https://www.vgresearch.com.br/login" method="POST"><input type="hidden" name="_token" value="csrf123"></form>'

    login_post_resp = MagicMock()
    login_post_resp.status_code = 200
    login_post_resp.url = "https://www.vgresearch.com.br/portal-do-cliente"

    carteira_resp = MagicMock()
    carteira_resp.status_code = 200
    carteira_resp.url = "https://www.vgresearch.com.br/portal-do-cliente/vg-vip/carteira"
    carteira_resp.text = SAMPLE_VG_HTML

    mock_session.get.side_effect = [login_get_resp, carteira_resp]
    mock_session.post.return_value = login_post_resp

    with patch("vg_research_service.cffi_requests.Session", return_value=mock_session):
        ok, msg, records = fetch_vg_research_prices(email="test@example.com", password="secret")
        assert ok is True
        assert len(records) == 5
        assert [r["codigo"] for r in records] == ["ALUP11", "BBAS3", "FATN11", "ITSA4", "VALE3"]

        # Garante que o POST enviou _token, email e password
        post_call = mock_session.post.call_args
        assert post_call.kwargs["data"]["_token"] == "csrf123"
        assert post_call.kwargs["data"]["email"] == "test@example.com"
        assert post_call.kwargs["data"]["password"] == "secret"


def test_fetch_vg_research_prices_login_failure():
    mock_session = MagicMock()

    login_get_resp = MagicMock()
    login_get_resp.status_code = 200
    login_get_resp.text = '<form action="/login" method="POST"><input type="hidden" name="_token" value="tok"></form>'

    login_post_resp = MagicMock()
    login_post_resp.status_code = 200
    login_post_resp.url = "https://www.vgresearch.com.br/login"  # Redirecionou de volta para login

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
        {"codigo": "ITSA4", "preco_teto": 15.0, "preco_justo": 18.0, "mercado": "Brasil"},
    ]

    with patch("db.ativos_precos.get_db_connection", return_value=mock_conn), \
         patch("db.ativos_precos.clear_db_cache") as mock_clear:
        ok, msg, total = upsert_ativos_precos_batch(records, replace_existing=False)
        assert ok is True
        assert total == 2
        mock_conn.commit.assert_called_once()
        mock_clear.assert_called_once()

        # Deve inserir em ordem alfabética (ITSA4 depois VALE3)
        executed_codigos = [call.args[1][0] for call in mock_cursor.execute.call_args_list]
        assert executed_codigos == ["ITSA4", "VALE3"]
