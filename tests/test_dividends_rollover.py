import pytest
from datetime import datetime
from zoneinfo import ZoneInfo
from unittest.mock import patch, MagicMock
from db.dividends import check_and_create_next_year_dashboard


def test_check_and_create_next_year_dashboard_not_december():
    # Quando o mês não for dezembro (ex: novembro), não deve fazer nada e retornar False
    fake_now = datetime(2026, 11, 20, 10, 0, 0, tzinfo=ZoneInfo("America/Sao_Paulo"))
    with patch("db.dividends.datetime") as mock_dt, \
         patch("db.dividends.get_db_connection") as mock_conn:
        mock_dt.now.return_value = fake_now
        
        result = check_and_create_next_year_dashboard(user_id=1)
        assert result is False
        mock_conn.assert_not_called()


def test_check_and_create_next_year_dashboard_already_exists():
    # Em dezembro, mas o próximo ano já possui registros na tabela proventos
    fake_now = datetime(2026, 12, 1, 9, 0, 0, tzinfo=ZoneInfo("America/Sao_Paulo"))
    mock_cursor = MagicMock()
    mock_cursor.fetchone.return_value = (99,)  # Já existe registro
    mock_connection = MagicMock()
    mock_connection.__enter__.return_value = mock_connection
    mock_connection.cursor.return_value = mock_cursor

    with patch("db.dividends.datetime") as mock_dt, \
         patch("db.dividends.get_db_connection", return_value=mock_connection), \
         patch("db.dividends.clear_db_cache") as mock_clear:
        mock_dt.now.return_value = fake_now

        result = check_and_create_next_year_dashboard(user_id=1)
        assert result is False
        mock_connection.commit.assert_not_called()
        mock_clear.assert_not_called()


def test_check_and_create_next_year_dashboard_filtering_active_and_sold_assets():
    # Em dezembro, criando o ano seguinte:
    # 1. Ativos ativos em carteira (quantity > 0): 'BBAS3.SA' e 'AAPL'
    # 2. Ativo vendido com provento provisionado para o próximo ano: 'VALE3.SA'
    # 3. Ativo vendido SEM provento para o próximo ano (ex: 'PETR4.SA') não deve ser incluído
    fake_now = datetime(2026, 12, 5, 14, 0, 0, tzinfo=ZoneInfo("America/Sao_Paulo"))
    
    mock_cursor = MagicMock()
    # 1a chamada fetchone: SELECT id FROM proventos WHERE ano = next_year -> None (não existe)
    mock_cursor.fetchone.side_effect = [None]
    
    # fetchall side effects:
    # 1a: SELECT DISTINCT ticker FROM assets WHERE user_id = %s AND quantity > 0
    # 2a: SELECT DISTINCT COALESCE(a.ticker, p.ticker) FROM proventos_provisionados ...
    mock_cursor.fetchall.side_effect = [
        [('BBAS3.SA',), ('AAPL',)],       # Ativos em custódia com quantity > 0
        [('VALE3.SA',)],                  # Ativo vendido que tem provento provisionado no próximo ano
    ]
    
    mock_connection = MagicMock()
    mock_connection.__enter__.return_value = mock_connection
    mock_connection.cursor.return_value = mock_cursor

    with patch("db.dividends.datetime") as mock_dt, \
         patch("db.dividends.get_db_connection", return_value=mock_connection), \
         patch("db.dividends.sync_proventos_from_provisionados") as mock_sync, \
         patch("db.dividends.clear_db_cache") as mock_clear:
        mock_dt.now.return_value = fake_now

        result = check_and_create_next_year_dashboard(user_id=1)
        assert result is True

        # Valida que inseriu para 2027 apenas os elegíveis: AAPL, BBAS3.SA e VALE3.SA
        insert_calls = [
            c for c in mock_cursor.execute.call_args_list
            if "INSERT INTO proventos" in c[0][0]
        ]
        inserted_tickers = [c[0][1][1] for c in insert_calls]
        assert sorted(inserted_tickers) == ['AAPL', 'BBAS3.SA', 'VALE3.SA']
        
        # Cada insert deve ter ano 2027, ticker elegivel, user_id 1
        for c in insert_calls:
            params = c[0][1]
            assert params[0] == 2027
            assert params[2] == 1

        mock_connection.commit.assert_called_once()
        mock_clear.assert_called_once()
        mock_sync.assert_called_once_with(1)


def test_check_and_create_next_year_dashboard_sold_without_proventos_excluded():
    # Cenário onde não há proventos provisionados futuros para ativos vendidos
    fake_now = datetime(2026, 12, 10, 8, 0, 0, tzinfo=ZoneInfo("America/Sao_Paulo"))
    
    mock_cursor = MagicMock()
    mock_cursor.fetchone.side_effect = [None]
    mock_cursor.fetchall.side_effect = [
        [('ITUB4.SA',)],  # Apenas 1 ativo ativo em custódia
        [],               # Nenhum provento provisionado para o próximo ano
    ]
    
    mock_connection = MagicMock()
    mock_connection.__enter__.return_value = mock_connection
    mock_connection.cursor.return_value = mock_cursor

    with patch("db.dividends.datetime") as mock_dt, \
         patch("db.dividends.get_db_connection", return_value=mock_connection), \
         patch("db.dividends.sync_proventos_from_provisionados") as mock_sync, \
         patch("db.dividends.clear_db_cache") as mock_clear:
        mock_dt.now.return_value = fake_now

        result = check_and_create_next_year_dashboard(user_id=42)
        assert result is True

        insert_calls = [
            c for c in mock_cursor.execute.call_args_list
            if "INSERT INTO proventos" in c[0][0]
        ]
        assert len(insert_calls) == 1
        assert insert_calls[0][0][1][1] == 'ITUB4.SA'
        assert insert_calls[0][0][1][2] == 42


def test_check_and_create_next_year_dashboard_filters_asset_classes_and_excludes_crypto_etfs():
    # Garante que a query restringe às classes Ações, Fiis, Stocks, Reits e ETF (excluindo Renda Fixa/Cripto)
    # e exclui ETFs de Cripto (ex: HASH11.SA)
    fake_now = datetime(2026, 12, 1, 9, 0, 0, tzinfo=ZoneInfo("America/Sao_Paulo"))

    mock_cursor = MagicMock()
    mock_cursor.fetchone.side_effect = [None]
    mock_cursor.fetchall.side_effect = [
        [('BBAS3.SA',), ('HGLG11.SA',), ('O',), ('HASH11.SA',)],
        [],
    ]

    mock_connection = MagicMock()
    mock_connection.__enter__.return_value = mock_connection
    mock_connection.cursor.return_value = mock_cursor

    with patch("db.dividends.datetime") as mock_dt, \
         patch("db.dividends.get_db_connection", return_value=mock_connection), \
         patch("db.dividends.sync_proventos_from_provisionados"), \
         patch("db.dividends.clear_db_cache"):
        mock_dt.now.return_value = fake_now

        result = check_and_create_next_year_dashboard(user_id=7)
        assert result is True

        # Verifica que a query em assets filtra explicitamente por asset_type elegíveis (sem Renda Fixa / Cripto)
        assets_query = mock_cursor.execute.call_args_list[1][0][0]
        assert "asset_type IN ('Ações', 'Fiis', 'Stocks', 'Reits', 'ETF')" in assets_query
        assert "Renda Fixa" not in assets_query

        # Verifica que HASH11.SA (ETF de cripto) foi filtrado fora dos inserts
        insert_calls = [
            c for c in mock_cursor.execute.call_args_list
            if "INSERT INTO proventos" in c[0][0]
        ]
        inserted_tickers = sorted([c[0][1][1] for c in insert_calls])
        assert inserted_tickers == ['BBAS3.SA', 'HGLG11.SA', 'O']


def test_proventos_historico_edit_selector_opens_dialog_even_if_refresh_id_changes():
    from streamlit.testing.v1 import AppTest

    code = """
import streamlit as st
import pandas as pd
from unittest.mock import patch
from views.proventos_historico import render_proventos_historico_view

st.session_state.setdefault('user_id', 1)
st.session_state.setdefault('refresh_id', 0)
st.session_state.setdefault('username', 'julio')
st.session_state.setdefault('authenticated', True)
# Simula refresh_id sendo alterado antes da view (cenário que quebrava o selectbox antigo)
st.session_state.refresh_id += 1

df_prov = pd.DataFrame([
    {'id': 1, 'ano': 2027, 'mes': 1, 'ticker': 'TESOURO IPCA 2032', 'valor': 0.0, 'user_id': 1},
    {'id': 2, 'ano': 2027, 'mes': 1, 'ticker': 'BBAS3.SA', 'valor': 0.0, 'user_id': 1},
    {'id': 3, 'ano': 2026, 'mes': 1, 'ticker': 'BBAS3.SA', 'valor': 100.0, 'user_id': 1},
])
df_assets = pd.DataFrame([
    {'id': 1, 'ticker': 'BBAS3.SA', 'asset_type': 'Ações', 'quantity': 100},
    {'id': 2, 'ticker': 'TESOURO IPCA 2032', 'asset_type': 'Renda Fixa', 'quantity': 1},
])

with patch('db.get_last_sync_log', return_value=None), \\
     patch('db.get_proventos', return_value=df_prov), \\
     patch('db.get_all_assets', return_value=df_assets):
    render_proventos_historico_view()
"""
    at = AppTest.from_string(code, default_timeout=30)
    at.run()
    assert len(at.exception) == 0

    edit_sb = [sb for sb in at.selectbox if sb.key and sb.key.startswith("sel_edit_ticker_")][0]
    edit_sb.select("TESOURO IPCA 2032").run()

    assert len(at.exception) == 0
    assert at.session_state["editing_provento"] == {"ano": 2027, "ticker": "TESOURO IPCA 2032"}
    button_labels = [b.label for b in at.button]
    assert "💾 Salvar" in button_labels
    assert "🗑️ Excluir" in button_labels
    assert "Cancelar" in button_labels


def test_get_max_sync_proventos_year():
    from db.dividends import get_max_sync_proventos_year

    sp = ZoneInfo("America/Sao_Paulo")
    assert get_max_sync_proventos_year(datetime(2026, 1, 15, 10, 0, tzinfo=sp)) == 2026
    assert get_max_sync_proventos_year(datetime(2026, 11, 30, 23, 59, tzinfo=sp)) == 2026
    assert get_max_sync_proventos_year(datetime(2026, 12, 1, 0, 1, tzinfo=sp)) == 2027
    assert get_max_sync_proventos_year(datetime(2026, 12, 20, 19, 30, tzinfo=sp)) == 2027
    assert get_max_sync_proventos_year(datetime(2027, 1, 1, 0, 1, tzinfo=sp)) == 2027


def test_sync_proventos_from_provisionados_blocks_two_years_ahead_in_december():
    import pandas as pd
    from db.dividends import sync_proventos_from_provisionados

    fake_now = datetime(2026, 12, 20, 19, 30, 0, tzinfo=ZoneInfo("America/Sao_Paulo"))
    prov_df = pd.DataFrame([
        {"ticker": "BBDC4.SA", "data_pagamento": "2026-12-28", "valor": 0.10, "quantidade_elegivel": 1000.0},
        {"ticker": "BBDC4.SA", "data_pagamento": "2027-01-04", "valor": 0.10, "quantidade_elegivel": 1000.0},
        {"ticker": "BBDC4.SA", "data_pagamento": "2028-01-03", "valor": 0.10, "quantidade_elegivel": 1000.0},
    ])

    mock_cursor = MagicMock()
    mock_cursor.fetchone.return_value = None  # Força INSERT para os anos permitidos
    mock_connection = MagicMock()
    mock_connection.__enter__.return_value = mock_connection
    mock_connection.cursor.return_value = mock_cursor

    with patch("db.dividends.datetime") as mock_dt, \
         patch("db.dividends.get_db_connection", return_value=mock_connection), \
         patch("db.dividends._query_to_df", return_value=prov_df), \
         patch("db.dividends.clear_db_cache") as mock_clear:
        mock_dt.now.return_value = fake_now

        sync_proventos_from_provisionados(user_id=1)

        insert_calls = [
            c for c in mock_cursor.execute.call_args_list
            if "INSERT INTO proventos" in c[0][0]
        ]
        inserted_years = sorted([c[0][1][0] for c in insert_calls])
        assert inserted_years == [2026, 2027]
        assert 2028 not in inserted_years
        mock_connection.commit.assert_called_once()
        mock_clear.assert_called_once()


def test_sync_proventos_from_provisionados_blocks_next_year_before_december():
    import pandas as pd
    from db.dividends import sync_proventos_from_provisionados

    fake_now = datetime(2026, 11, 20, 19, 30, 0, tzinfo=ZoneInfo("America/Sao_Paulo"))
    prov_df = pd.DataFrame([
        {"ticker": "BBDC4.SA", "data_pagamento": "2026-12-01", "valor": 0.10, "quantidade_elegivel": 1000.0},
        {"ticker": "BBDC4.SA", "data_pagamento": "2027-01-04", "valor": 0.10, "quantidade_elegivel": 1000.0},
        {"ticker": "BBDC4.SA", "data_pagamento": "2028-01-03", "valor": 0.10, "quantidade_elegivel": 1000.0},
    ])

    mock_cursor = MagicMock()
    mock_cursor.fetchone.return_value = None
    mock_connection = MagicMock()
    mock_connection.__enter__.return_value = mock_connection
    mock_connection.cursor.return_value = mock_cursor

    with patch("db.dividends.datetime") as mock_dt, \
         patch("db.dividends.get_db_connection", return_value=mock_connection), \
         patch("db.dividends._query_to_df", return_value=prov_df), \
         patch("db.dividends.clear_db_cache"):
        mock_dt.now.return_value = fake_now

        sync_proventos_from_provisionados(user_id=1)

        insert_calls = [
            c for c in mock_cursor.execute.call_args_list
            if "INSERT INTO proventos" in c[0][0]
        ]
        inserted_years = sorted([c[0][1][0] for c in insert_calls])
        assert inserted_years == [2026]


def test_proventos_historico_add_ativo_dialog_has_cancel_button():
    from streamlit.testing.v1 import AppTest

    code = """
import streamlit as st
import pandas as pd
from unittest.mock import patch
from views.proventos_historico import render_proventos_historico_view

curr_year = pd.Timestamp.now().year
st.session_state.setdefault('user_id', 1)
st.session_state.setdefault('refresh_id', 0)
st.session_state.setdefault('username', 'julio')
st.session_state.setdefault('authenticated', True)

df_prov = pd.DataFrame([
    {'id': 1, 'ano': curr_year, 'mes': 1, 'ticker': 'BBAS3.SA', 'valor': 100.0, 'user_id': 1},
])
df_assets = pd.DataFrame([
    {'id': 1, 'ticker': 'BBAS3.SA', 'asset_type': 'Ações', 'quantity': 100},
])

with patch('db.get_last_sync_log', return_value=None), \\
     patch('db.get_proventos', return_value=df_prov), \\
     patch('db.get_all_assets', return_value=df_assets):
    render_proventos_historico_view()
"""
    at = AppTest.from_string(code, default_timeout=30)
    at.run()
    assert len(at.exception) == 0

    add_btn = [b for b in at.button if b.label == "➕ Adicionar Ativo"][0]
    add_btn.click().run()
    assert len(at.exception) == 0
    assert at.session_state["editing_provento"]["ticker"] == "__NOVO__"

    dialog_labels = [b.label for b in at.button]
    assert "✅ Adicionar" in dialog_labels
    assert "Cancelar" in dialog_labels

    cancel_btn = [b for b in at.button if b.label == "Cancelar"][0]
    cancel_btn.click().run()
    assert len(at.exception) == 0
    assert "editing_provento" not in at.session_state


