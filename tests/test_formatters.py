import pytest
from utils.formatters import format_ticker_for_display, escape_html, format_brl, infer_asset_type

def test_format_ticker_for_display():
    assert format_ticker_for_display("PETR4.SA") == "PETR4"
    assert format_ticker_for_display("AAPL") == "AAPL"
    assert format_ticker_for_display(None) is None
    assert format_ticker_for_display(123) == 123

def test_escape_html():
    assert escape_html("hello") == "hello"
    assert escape_html("<script>alert(1)</script>") == "&lt;script&gt;alert(1)&lt;/script&gt;"
    assert escape_html(None) == ""

def test_format_brl():
    assert format_brl(100.0) == "R$ 100,00"
    assert format_brl(1234.56) == "R$ 1.234,56"
    assert format_brl(0.0) == "R$ 0,00"
    assert format_brl(-50.5) == "R$ -50,50"
    assert format_brl("invalid") == "invalid"

def test_infer_asset_type_crypto():
    assert infer_asset_type("BTC-USD") == "Cripto"
    assert infer_asset_type("BTC") == "Cripto"
    assert infer_asset_type("ETH") == "Cripto"

def test_infer_asset_type_reits():
    assert infer_asset_type("AAPL") == "Reits"
    assert infer_asset_type("MSFT") == "Reits"

def test_infer_asset_type_crypto_etf():
    assert infer_asset_type("HASH11.SA") == "ETF"
    assert infer_asset_type("HASH11") == "ETF"
    assert infer_asset_type("QBTC11.SA") == "ETF"

def test_infer_asset_type_fii_fallback():
    # Se falhar no yfinance, deve retornar Fiis pelo sufixo 11.SA
    assert infer_asset_type("INVALID11.SA") == "Fiis"

def test_infer_asset_type_fii_keywords(monkeypatch):
    class MockTicker:
        def __init__(self, ticker):
            pass
        @property
        def info(self):
            return {
                "sector": None,
                "industry": None,
                "longName": "Fundo Investimento Imobiliario Iridium Recebiveis Imobiliarios"
            }
    import yfinance as yf
    monkeypatch.setattr(yf, "Ticker", MockTicker)
    assert infer_asset_type("IRDM11.SA") == "Fiis"

def test_get_annual_proventos_summary():
    import pandas as pd
    import datetime
    from utils.formatters import get_annual_proventos_summary

    current_date = datetime.date.today()
    current_year = current_date.year
    current_month = current_date.month

    data = [
        # Past year (always divided by 12)
        {"ticker": "PETR4", "ano": current_year - 1, "mes": 1, "valor": 120.0},
        # Current year (divided by current_month)
        {"ticker": "PETR4", "ano": current_year, "mes": 1, "valor": 120.0 * current_month},
    ]
    if current_month < 12:
        # Add a dividend in a future month of the current year (should not affect Valor Mensal)
        data.append({"ticker": "PETR4", "ano": current_year, "mes": current_month + 1, "valor": 500.0})

    df = pd.DataFrame(data)

    resumo = get_annual_proventos_summary(df, [current_year - 1, current_year])

    # Assert past year values
    row_past = resumo[resumo["Ano"] == str(current_year - 1)].iloc[0]
    assert row_past["Valor Anual"] == 120.0
    assert row_past["Valor Mensal"] == 10.0  # 120 / 12

    # Assert current year values
    row_current = resumo[resumo["Ano"] == str(current_year)].iloc[0]
    expected_anual = 120.0 * current_month
    if current_month < 12:
        expected_anual += 500.0
    assert row_current["Valor Anual"] == expected_anual
    assert row_current["Valor Mensal"] == 120.0  # (120 * current_month) / current_month
    assert row_past["Cresc %"] == 0.0
    assert row_current["Cresc %"] == pytest.approx(((expected_anual - 120.0) / 120.0) * 100.0)


def test_compute_yoy_growth_pct_and_formatting():
    import pandas as pd
    from utils.formatters import compute_yoy_growth_pct, format_growth_pct

    # Exemplo do usuário: 2018 = 1900 (0%), 2019 = 6650 (+250%), 2020 = 3325 (-50%), 2021 = 0, 2022 = 1000 (prev 0 -> 0%)
    s = pd.Series([1900.0, 6650.0, 3325.0, 0.0, 1000.0])
    growth = compute_yoy_growth_pct(s)

    assert growth.iloc[0] == 0.0
    assert growth.iloc[1] == pytest.approx(250.0)
    assert growth.iloc[2] == pytest.approx(-50.0)
    assert growth.iloc[3] == pytest.approx(-100.0)
    assert growth.iloc[4] == 0.0

    # Formatação BR e modo privacidade
    assert format_growth_pct(0.0) == "0,00%"
    assert format_growth_pct(None) == "0,00%"
    assert format_growth_pct(250.0) == "+250,00%"
    assert format_growth_pct(1234.56) == "+1.234,56%"
    assert format_growth_pct(-96.1) == "-96,10%"
    assert format_growth_pct(250.0, hide_values=True) == "••••••"


def test_build_proventos_dolarizados_table_and_chart():
    import pandas as pd
    from views.proventos_resumo import (
        build_proventos_dolarizados_table_html,
        build_proventos_dolarizados_chart,
    )

    df_us = pd.DataFrame([
        {"Ano": "2022", "Valor": 405.43, "Cresc %": 0.0},
        {"Ano": "2023", "Valor": 1929.15, "Cresc %": 375.83},
        {"Ano": "2026", "Valor": 5218.18, "Cresc %": 88.02},
        {"Ano": "2027", "Valor": 349.28, "Cresc %": -93.31},
    ])

    html = build_proventos_dolarizados_table_html(df_us, hide_values=False)
    assert "\n    " not in html  # Evita parse como bloco de código Markdown no st.markdown
    assert "R$ 5.218,18" in html
    assert "▲ +375,83%" in html
    assert "▼ -93,31%" in html
    assert "0,00%" in html
    assert "R$ 7.902,04" in html  # Total acumulado
    assert "4 anos" in html

    html_hidden = build_proventos_dolarizados_table_html(df_us, hide_values=True)
    assert "R$ 5.218,18" not in html_hidden
    assert "R$ ••••••" in html_hidden

    fig = build_proventos_dolarizados_chart(df_us, hide_values=False)
    assert len(fig.data) == 1
    assert list(fig.data[0].x) == ["2022", "2023", "2026", "2027"]
    assert list(fig.data[0].y) == [405.43, 1929.15, 5218.18, 349.28]
    # Ano recorde (2026) destacado em verde esmeralda
    assert fig.data[0].marker.color[2] == "#00CC96"

    fig_hidden = build_proventos_dolarizados_chart(df_us, hide_values=True)
    assert all(t == "••••" for t in fig_hidden.data[0].text)


def test_build_consolidado_anual_table_html():
    import pandas as pd
    from views.proventos_resumo import build_consolidado_anual_table_html

    resumo_df = pd.DataFrame([
        {
            "Ano": "2018",
            "Jan": 100.0, "Fev": 0.0, "Mar": 200.0, "Abr": 0.0, "Mai": 0.0, "Jun": 0.0,
            "Jul": 0.0, "Ago": 0.0, "Set": 0.0, "Out": 0.0, "Nov": 600.0, "Dez": 1000.0,
            "Valor Mensal": 158.33, "Valor Anual": 1900.0, "Cresc %": 0.0,
        },
        {
            "Ano": "2019",
            "Jan": 500.0, "Fev": 500.0, "Mar": 500.0, "Abr": 500.0, "Mai": 500.0, "Jun": 500.0,
            "Jul": 500.0, "Ago": 500.0, "Set": 500.0, "Out": 500.0, "Nov": 500.0, "Dez": 1150.0,
            "Valor Mensal": 554.17, "Valor Anual": 6650.0, "Cresc %": 250.0,
        },
        {
            "Ano": "2020",
            "Jan": 100.0, "Fev": 0.0, "Mar": 0.0, "Abr": 0.0, "Mai": 0.0, "Jun": 0.0,
            "Jul": 0.0, "Ago": 0.0, "Set": 0.0, "Out": 0.0, "Nov": 0.0, "Dez": 0.0,
            "Valor Mensal": 8.33, "Valor Anual": 100.0, "Cresc %": -98.50,
        },
    ])

    html = build_consolidado_anual_table_html(resumo_df, hide_values=False)
    assert "\n    " not in html  # Não pode gerar bloco de código Markdown no st.markdown
    assert "Valor Mensal" in html
    assert "Valor Anual" in html
    assert "Cresc %" in html
    assert "1.150,00" in html  # Mês recorde
    assert "▲ +250,00%" in html
    assert "▼ -98,50%" in html
    assert "0,00%" in html
    assert "8.650,00" in html  # Total acumulado anual
    assert "3 anos" in html

    html_hidden = build_consolidado_anual_table_html(resumo_df, hide_values=True)
    assert "6.650,00" not in html_hidden
    assert "••••••" in html_hidden


def test_build_ranking_pagadores_table_and_chart():
    import pandas as pd
    from views.proventos_ranking import (
        build_ranking_pagadores_table_html,
        build_ranking_pagadores_chart,
    )

    ranking_df = pd.DataFrame([
        {"Posição": 1, "Ativo": "BBAS3", "Valor Anual": 5000.0},
        {"Posição": 2, "Ativo": "PETR4", "Valor Anual": 3000.0},
        {"Posição": 3, "Ativo": "VALE3", "Valor Anual": 1500.0},
        {"Posição": 4, "Ativo": "ITSA4", "Valor Anual": 500.0},
    ])

    html = build_ranking_pagadores_table_html(ranking_df, hide_values=False)
    assert "\n    " not in html  # Não pode gerar bloco de código Markdown
    assert "🥇 #1" in html
    assert "🥈 #2" in html
    assert "🥉 #3" in html
    assert "#4" in html
    assert "R$ 5.000,00" in html
    assert "50,00%" in html
    assert "30,00%" in html
    assert "R$ 10.000,00" in html  # Total acumulado
    assert "4 ativos" in html
    assert "100,00%" in html

    html_hidden = build_ranking_pagadores_table_html(ranking_df, hide_values=True)
    assert "R$ 5.000,00" not in html_hidden
    assert "R$ ••••••" in html_hidden

    fig = build_ranking_pagadores_chart(ranking_df, hide_values=False)
    assert len(fig.data) == 1
    assert fig.data[0].orientation == "h"
    assert list(fig.data[0].y) == ["BBAS3", "PETR4", "VALE3", "ITSA4"]
    assert list(fig.data[0].x) == [5000.0, 3000.0, 1500.0, 500.0]
    assert fig.data[0].marker.color[0] == "#00CC96"

    fig_hidden = build_ranking_pagadores_chart(ranking_df, hide_values=True)
    assert all(t == "••••" for t in fig_hidden.data[0].text)


def test_build_proventos_provisionados_table_html():
    import pandas as pd
    from views.proventos_futuro import build_proventos_provisionados_table_html

    prov_df = pd.DataFrame([
        {
            "ticker": "BBAS3.SA",
            "tipo": "JCP",
            "data_com": "2026-12-10",
            "data_pagamento": "2026-12-22",
            "valor": 0.4521,
            "quantidade_elegivel": 1000,
        },
        {
            "ticker": "HGLG11.SA",
            "tipo": "Rendimento",
            "data_com": "2026-11-30",
            "data_pagamento": "2026-12-15",
            "valor": 1.1000,
            "quantidade_elegivel": 100,
        },
    ])

    html = build_proventos_provisionados_table_html(prov_df, hide_values=False)
    assert "\n    " not in html
    assert "BBAS3" in html
    assert "HGLG11" in html
    assert "JCP" in html
    assert "Rendimento" in html
    assert "10/12/2026" in html
    assert "22/12/2026" in html
    assert "R$ 0,4521" in html
    assert "1.000" in html
    assert "R$ 452,10" in html
    assert "R$ 562,10" in html  # Total: 452.10 + 110.00
    assert "2 proventos" in html

    html_hidden = build_proventos_provisionados_table_html(prov_df, hide_values=True)
    assert "R$ 452,10" not in html_hidden
    assert "R$ ••••••" in html_hidden


def test_build_historico_mensal_table_html():
    import pandas as pd
    from views.proventos_historico import build_historico_mensal_table_html

    meses = [
        'Janeiro', 'Fevereiro', 'Março', 'Abril', 'Maio', 'Junho',
        'Julho', 'Agosto', 'Setembro', 'Outubro', 'Novembro', 'Dezembro',
    ]
    pivot_df = pd.DataFrame(
        [
            [200.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 300.0, 41.67, 500.0],
            [50.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 4.17, 50.0],
        ],
        index=["BBAS3.SA", "SOLD3.SA"],
        columns=meses + ["Valor Mensal", "Valor Anual"],
    )
    totais_row = pivot_df.sum(axis=0)
    proventos_df = pd.DataFrame([
        {"ano": 2025, "mes": 1, "ticker": "BBAS3.SA", "valor": 100.0},
        {"ano": 2026, "mes": 1, "ticker": "BBAS3.SA", "valor": 200.0},
        {"ano": 2026, "mes": 1, "ticker": "SOLD3.SA", "valor": 50.0},
        {"ano": 2026, "mes": 12, "ticker": "BBAS3.SA", "valor": 300.0},
    ])

    html = build_historico_mensal_table_html(
        pivot_df=pivot_df,
        totais_row=totais_row,
        active_tickers={"BBAS3.SA"},
        ano=2026,
        anos_disponiveis=[2025, 2026],
        proventos_df=proventos_df,
        hide_values=False,
        now_dt=pd.Timestamp("2026-12-04"),
    )
    assert "\n    " not in html
    assert "BBAS3" in html
    assert "SOLD3" in html
    assert "#EF553B" in html  # Ativo vendido em vermelho no ano corrente
    assert "#FFA726" in html  # Mês corrente (Dezembro) em laranja
    assert "550,00" in html  # Total anual
    assert "+150,00%" in html  # Janeiro 250 vs 100 -> +150%
    assert "Valor Médio" in html

    html_hidden = build_historico_mensal_table_html(
        pivot_df=pivot_df,
        totais_row=totais_row,
        active_tickers={"BBAS3.SA"},
        ano=2026,
        anos_disponiveis=[2025, 2026],
        proventos_df=proventos_df,
        hide_values=True,
        now_dt=pd.Timestamp("2026-12-04"),
    )
    assert "550,00" not in html_hidden
    assert "••••••" in html_hidden


def test_build_geral_and_report_executivo_tables_html():
    import pandas as pd
    from views.geral import (
        build_meus_ativos_table_html,
        build_performance_ativos_table_html,
        build_radar_ativos_table_html,
        build_salario_minimo_table_html,
    )
    from views.report_executivo import build_resumo_composicao_table_html
    from views.crescimento_patrimonial import build_crescimento_patrimonial_table_html

    # 1. Meus Ativos (com clique na linha via data-row-id e botão ✏️)
    unified_df = pd.DataFrame([
        {
            "id": 1, "ticker": "BBAS3.SA", "Tipo": "Ações", "Quantidade": 1000.0,
            "Cotação Atual": 16.50, "Valor atualizado": 16500.0, "Orientação": "COMPRA",
            "Peso %": 66.0, "currency": "BRL",
        },
        {
            "id": 2, "ticker": "AAPL", "Tipo": "Stocks", "Quantidade": 10.0,
            "Cotação Atual": 170.0, "Valor atualizado": 8500.0, "Orientação": "AGUARDE",
            "Peso %": 34.0, "currency": "USD",
        },
    ])
    html_meus = build_meus_ativos_table_html(unified_df, hide_values=False)
    assert "\n    " not in html_meus
    assert "overflow-y: auto" in html_meus
    assert "max-height: 490px" in html_meus
    assert "position: sticky; top: 0;" in html_meus
    assert "position: sticky; bottom: 0;" in html_meus
    assert 'data-row-id="1"' in html_meus and 'data-row-id="2"' in html_meus
    assert "cv-edit-btn" in html_meus
    assert "BBAS3" in html_meus and "AAPL" in html_meus
    assert "COMPRA" in html_meus and "AGUARDE" in html_meus
    assert "R$ 25.000,00" in html_meus
    assert "$ 170,00" in html_meus
    assert "2 ativos" in html_meus
    assert "R$ 25.000,00" not in build_meus_ativos_table_html(unified_df, hide_values=True)

    # 1b. Performance de Ativos (com clique na linha, scroll 10 registros e rodapé consolidado)
    perf_df = pd.DataFrame([
        {
            "id": 1, "Ativo": "BBAS3.SA", "valor_investido": 10000.0, "valor_atual": 12000.0,
            "total_proventos": 1500.0, "retorno_total": 3500.0, "retorno_pct": 35.0,
            "yoc_pct": 15.0, "dy_pct": 10.5,
        },
        {
            "id": 2, "Ativo": "MGLU3.SA", "valor_investido": 5000.0, "valor_atual": 3000.0,
            "total_proventos": 0.0, "retorno_total": -2000.0, "retorno_pct": -40.0,
            "yoc_pct": 0.0, "dy_pct": 0.0,
        },
    ])
    html_perf = build_performance_ativos_table_html(perf_df, hide_values=False)
    assert "\n    " not in html_perf
    assert "overflow-y: auto" in html_perf
    assert "max-height: 490px" in html_perf
    assert "position: sticky; top: 0;" in html_perf
    assert "position: sticky; bottom: 0;" in html_perf
    assert 'data-row-id="1"' in html_perf and 'data-row-id="2"' in html_perf
    assert "cv-edit-btn" in html_perf
    assert "▲ +35,00%" in html_perf
    assert "▼ -40,00%" in html_perf
    assert "R$ 15.000,00" in html_perf  # Total investido
    assert "R$ 1.500,00" in html_perf   # Total retorno / proventos
    assert "R$ 15.000,00" not in build_performance_ativos_table_html(perf_df, hide_values=True)

    # 2. Radar Brasil (com scroll vertical de 6 registros + Total fixo) & EUA
    radar_br = pd.DataFrame([
        {"ticker": "BBAS3.SA", "current_value": 10000.0, "Indicação de Compra": "Melhor Compra"},
        {"ticker": "PETR4.SA", "current_value": 20000.0, "Indicação de Compra": "Aguardar"},
    ])
    html_r_br = build_radar_ativos_table_html(radar_br, show_usd=False, hide_values=False, max_visible_rows=6)
    assert "\n    " not in html_r_br
    assert "overflow-y: auto" in html_r_br
    assert "max-height: 320px" in html_r_br
    assert "position: sticky; top: 0;" in html_r_br
    assert "position: sticky; bottom: 0;" in html_r_br
    assert "★ Melhor Compra" in html_r_br
    assert "R$ 30.000,00" in html_r_br

    radar_us = pd.DataFrame([
        {"ticker": "O", "current_value": 15000.0, "current_value_usd": 3000.0, "Indicação de Compra": "Melhor Compra"},
    ])
    html_r_us = build_radar_ativos_table_html(radar_us, show_usd=True, hide_values=False)
    assert "\n    " not in html_r_us
    assert "Valor em Dólar" in html_r_us
    assert "$ 3.000,00" in html_r_us

    # 3. Salário Mínimo
    df_sm = pd.DataFrame([
        {"Ano": "2025", "Salário Minimo": 1518.0, "Dividendo Mensal": 759.0, "Relação Div / Sal Minimo": 0.50},
        {"Ano": "2026", "Salário Minimo": 1621.0, "Dividendo Mensal": 8105.0, "Relação Div / Sal Minimo": 5.00},
    ])
    html_sm = build_salario_minimo_table_html(df_sm, hide_values=False)
    assert "\n    " not in html_sm
    assert "R$ 1.621,00" in html_sm
    assert "5,00x" in html_sm
    assert "2 anos" in html_sm

    # 4. Resumo da Composição (Report Executivo)
    summary_df = pd.DataFrame([
        {"Classe": "Ações", "Total (R$)": 120000.0, "Nº Ativos": 10, "Peso (%)": 60.0},
        {"Classe": "Fiis", "Total (R$)": 80000.0, "Nº Ativos": 8, "Peso (%)": 40.0},
    ])
    html_comp = build_resumo_composicao_table_html(summary_df, hide_values=False)
    assert "\n    " not in html_comp
    assert "R$ 200.000,00" in html_comp
    assert "60,0%" in html_comp
    assert "100,0%" in html_comp

    # 5. Histórico Anual de Valor Patrimonial (clicável)
    df_pat = pd.DataFrame([
        {"id": 2, "ano": 2026, "valor_final": 500000.0, "crescimento_pct": 25.0, "variacao_brl": 100000.0},
        {"id": 1, "ano": 2025, "valor_final": 400000.0, "crescimento_pct": None, "variacao_brl": None},
    ])
    html_pat = build_crescimento_patrimonial_table_html(df_pat, hide_values=False, current_year=2026)
    assert "\n    " not in html_pat
    assert 'data-row-id="2"' in html_pat
    assert "cv-edit-btn" in html_pat
    assert "● Atual" in html_pat
    assert "▲ +25,00%" in html_pat
    assert "+R$ 100.000,00" in html_pat
    assert "Pico: R$ 500.000,00" in html_pat
    assert "R$ 500.000,00" not in build_crescimento_patrimonial_table_html(df_pat, hide_values=True, current_year=2026)


def test_clickable_table_lazy_registration_and_fallback():
    from streamlit.testing.v1 import AppTest

    code = """
import streamlit as st
from components.clickable_table import render_clickable_table

html = '<div><table><tr data-row-id="10"><td>BBAS3</td></tr></table></div>'
clicked = render_clickable_table(html, key="test_clickable_1")
st.write("CLICKED:", clicked)
"""
    at = AppTest.from_string(code, default_timeout=25)
    at.run()
    assert len(at.exception) == 0
    assert any("BBAS3" in m.value for m in at.markdown)


def test_empty_unified_df_columns():
    import pandas as pd
    from utils.formatters import format_ticker_for_display
    
    all_rows = []
    cols = [
        'id', 'ticker', 'Tipo', 'Quantidade', 'Preço', 'Valor da operação',
        'Cotação Atual', 'Valor atualizado', 'Orientação', 'Lucro / Prejuízo',
        'Peso %', 'currency'
    ]
    unified_df = pd.DataFrame(all_rows, columns=cols)
    assert not unified_df.columns.empty
    assert 'ticker' in unified_df.columns

    display_unified = unified_df.copy()
    display_unified['ticker'] = display_unified['ticker'].apply(format_ticker_for_display)
    assert 'ticker' in display_unified.columns
    assert len(display_unified) == 0


def test_radar_winner_and_priority_comparison():
    import pandas as pd
    from views.geral import get_target_class_key_for_asset, compute_radar_winner, compare_radar_priorities

    # Test get_target_class_key_for_asset mapping
    assert get_target_class_key_for_asset({'asset_type': 'Ações', 'ticker': 'PETR4.SA'}) == 'Ações'
    assert get_target_class_key_for_asset({'asset_type': 'ETF', 'ticker': 'HASH11.SA'}) == 'Criptos'
    assert get_target_class_key_for_asset({'asset_type': 'ETF', 'ticker': 'BOVA11.SA'}) == 'Ações'
    assert get_target_class_key_for_asset({'asset_type': 'Fiis', 'ticker': 'HGLG11.SA'}) == 'Fiis'
    assert get_target_class_key_for_asset({'asset_type': 'Renda Fixa', 'ticker': 'TESOURO SELIC'}) == 'Renda Fixa'
    assert get_target_class_key_for_asset({'asset_type': 'Stocks', 'ticker': 'AAPL'}) == 'Ativos Internacionais'
    assert get_target_class_key_for_asset({'asset_type': 'Reits', 'ticker': 'O'}) == 'Ativos Internacionais'

    # Setup mock portfolio
    df = pd.DataFrame([
        {
            'ticker': 'BBAS3.SA',
            'asset_type': 'Ações',
            'quantity': 100.0,
            'current_value': 2500.0,
            'original_current_price': 25.0,
            'price_ceiling': 30.0
        },
        {
            'ticker': 'VALE3.SA',
            'asset_type': 'Ações',
            'quantity': 100.0,
            'current_value': 6000.0,
            'original_current_price': 60.0,
            'price_ceiling': 70.0
        },
        {
            'ticker': 'AAPL',
            'asset_type': 'Stocks',
            'quantity': 10.0,
            'current_value': 5000.0,
            'original_current_price': 180.0,
            'price_ceiling': 200.0
        },
        {
            'ticker': 'O',
            'asset_type': 'Reits',
            'quantity': 20.0,
            'current_value': 3000.0,
            'original_current_price': 55.0,
            'price_ceiling': 60.0
        }
    ])

    user_targets = {
        'Ações': 40.0,
        'Fiis': 20.0,
        'Criptos': 5.0,
        'Renda Fixa': 15.0,
        'Ativos Internacionais': 20.0
    }
    # Case 1: Ações has a 10% deficit (R$ 10.000), Ativos Internacionais has a 5% deficit (R$ 5.000)
    current_allocs_pct = {
        'Ações': 30.0,
        'Fiis': 25.0,
        'Criptos': 5.0,
        'Renda Fixa': 25.0,
        'Ativos Internacionais': 15.0
    }
    total_val = 100000.0

    br_winner = compute_radar_winner(df, ['Ações', 'ETF', 'Fiis', 'Renda Fixa', 'Fundo CETIP'], user_targets, current_allocs_pct, total_val)
    us_winner = compute_radar_winner(df, ['Stocks', 'Reits'], user_targets, current_allocs_pct, total_val)

    assert br_winner is not None
    assert br_winner['ticker'] == 'BBAS3'
    assert br_winner['deficit_pct'] == 10.0
    assert br_winner['deficit_brl'] == 10000.0

    assert us_winner is not None
    assert us_winner['ticker'] == 'O'  # smaller current_value than AAPL
    assert us_winner['deficit_pct'] == 5.0
    assert us_winner['deficit_brl'] == 5000.0

    priority_region, details = compare_radar_priorities(br_winner, us_winner)
    assert priority_region == 'BR'
    assert details['primary']['ticker'] == 'BBAS3'
    assert details['secondary']['ticker'] == 'O'

    # Case 2: Ativos Internacionais has a larger deficit (12% = R$ 12.000) than Ações (5% = R$ 5.000)
    current_allocs_pct_2 = {
        'Ações': 35.0,
        'Fiis': 25.0,
        'Criptos': 5.0,
        'Renda Fixa': 27.0,
        'Ativos Internacionais': 8.0
    }
    br_winner_2 = compute_radar_winner(df, ['Ações', 'ETF', 'Fiis', 'Renda Fixa', 'Fundo CETIP'], user_targets, current_allocs_pct_2, total_val)
    us_winner_2 = compute_radar_winner(df, ['Stocks', 'Reits'], user_targets, current_allocs_pct_2, total_val)

    priority_region_2, details_2 = compare_radar_priorities(br_winner_2, us_winner_2)
    assert priority_region_2 == 'US'
    assert details_2['primary']['ticker'] == 'O'
    assert details_2['secondary']['ticker'] == 'BBAS3'


def test_build_derivativos_operacoes_table_html():
    import pandas as pd
    from views.derivativos import build_derivativos_operacoes_table_html

    df_ops = pd.DataFrame([
        {
            "id": 10.0,
            "Ativo": "PETR4",
            "Cotação Atual": 38.50,
            "Strike": 38.00,
            "Diferença": 0.50,  # CALL com diff > 0 -> alerta laranja (#FFA726)
            "Tp Opção": "CALL",
            "Dt Operação": "01/11/2026",
            "Dt Vencimento": "20/11/2026",
            "Derivativo": "PETRK380",
            "Saldo Qtd": 1000,
            "Vl Opção": 0.85,
            "Vl Operação": 850.00,
            "Oper": "Venda",
            "Taxa": 0.85 / 38.00,
            "Cobertura PUT": None,
            "Status": "Aberta",
        },
        {
            "id": 11.0,
            "Ativo": "BBAS3",
            "Cotação Atual": 25.30,
            "Strike": 25.00,
            "Diferença": 0.30,  # PUT com 0 < diff < 0.51 -> alerta amarelo (#FACC15)
            "Tp Opção": "PUT",
            "Dt Operação": "02/11/2026",
            "Dt Vencimento": "20/11/2026",
            "Derivativo": "BBASW250",
            "Saldo Qtd": 500,
            "Vl Opção": 0.40,
            "Vl Operação": 200.00,
            "Oper": "Venda",
            "Taxa": 0.40 / 25.00,
            "Cobertura PUT": 12500.00,
            "Status": "Aberta",
        },
        {
            "id": 12.0,
            "Ativo": "VALE3",
            "Cotação Atual": 60.00,
            "Strike": 62.00,
            "Diferença": -2.00,  # PUT com diff < 0.01 -> alerta laranja (#FFA726)
            "Tp Opção": "PUT",
            "Dt Operação": "03/11/2026",
            "Dt Vencimento": "18/12/2026",
            "Derivativo": "VALEX620",
            "Saldo Qtd": 200,
            "Vl Opção": 1.50,
            "Vl Operação": -150.00,
            "Oper": "Compra",
            "Taxa": 1.50 / 62.00,
            "Cobertura PUT": 12400.00,
            "Status": "Encerrada",
        },
    ])

    html = build_derivativos_operacoes_table_html(df_ops, hide_values=False, max_visible_rows=10)
    assert "\n    " not in html
    assert "overflow-y: auto" in html
    assert "overflow-x: hidden" in html
    assert "max-height: 490px" in html
    assert "position: sticky; top: 0;" in html
    assert "position: sticky; bottom: 0;" in html
    assert 'data-row-id="10"' in html
    assert 'data-row-id="11"' in html
    assert 'data-row-id="12"' in html
    assert "cv-edit-btn" in html
    assert "PETRK380" in html
    assert "CALL" in html and "PUT" in html
    assert "#FFA726" in html  # ITM alerta laranja
    assert "#FACC15" in html  # Próximo do strike alerta amarelo
    assert "2,24%" in html    # Taxa PETR4 (0.85 / 38.00)
    assert "R$ 900,00" in html       # Total Vl Operação (850 + 200 - 150)
    assert "R$ 24.900,00" in html    # Total Cobertura PUT (12500 + 12400)
    assert "3 operações" in html

    # Modo privacidade
    html_hidden = build_derivativos_operacoes_table_html(df_ops, hide_values=True, max_visible_rows=10)
    assert "\n    " not in html_hidden
    assert "R$ ••••••" in html_hidden
    assert "R$ 900,00" not in html_hidden
    assert "R$ 24.900,00" not in html_hidden
    assert "2,24%" not in html_hidden




