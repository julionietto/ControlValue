from datetime import date
import pytest
import opcoes_net_service as ons


class TestB3Calendar:
    def test_third_friday_regular_months(self):
        # Dezembro 2026: 3a sexta-feira é 18/12/2026 (dia útil)
        assert ons.get_third_friday_b3(2026, 12) == date(2026, 12, 18)
        # Janeiro 2027: 3a sexta-feira é 15/01/2027 (dia útil)
        assert ons.get_third_friday_b3(2027, 1) == date(2027, 1, 15)

    def test_third_friday_holiday_rolls_back_to_previous_business_day(self):
        # Novembro 2026: 3a sexta-feira é 20/11/2026 (Consciência Negra - feriado B3) -> antecipa para 19/11/2026
        assert ons.get_third_friday_b3(2026, 11) == date(2026, 11, 19)
        # Abril 2025: 3a sexta-feira é 18/04/2025 (Sexta-feira Santa) -> antecipa para 17/04/2025
        assert ons.get_third_friday_b3(2025, 4) == date(2025, 4, 17)

    def test_get_next_monthly_expirations_standard(self):
        exps = ons.get_next_monthly_expirations(reference_date=date(2026, 12, 3), count=2)
        assert exps == [date(2026, 12, 18), date(2027, 1, 15)]

    def test_get_next_monthly_expirations_on_expiry_day_rolls_to_next(self):
        exps = ons.get_next_monthly_expirations(reference_date=date(2026, 12, 18), count=2)
        assert exps == [date(2027, 1, 15), date(2027, 2, 19)]


class TestParsingHelpers:
    def test_format_cpf(self):
        assert ons.format_cpf("12345678901") == "123.456.789-01"
        assert ons.format_cpf("123.456.789-01") == "123.456.789-01"

    def test_extract_series_letter(self):
        assert ons.extract_series_letter("BBASM140_2027") == "M"
        assert ons.extract_series_letter("BBASX14") == "X"
        assert ons.extract_series_letter("PETRX7") == "X"
        assert ons.extract_series_letter("TAEEM405") == "M"
        assert ons.extract_series_letter("KLBNX151") == "X"

    def test_parse_num(self):
        assert ons.parse_num(14.2) == 14.2
        assert ons.parse_num("-0,134") == pytest.approx(-0.134)
        assert ons.parse_num("1.234,56") == pytest.approx(1234.56)
        assert ons.parse_num('<img src="/images/volblur.png"/>') is None
        assert ons.parse_num(None) is None
        assert ons.parse_num("-") is None

    def test_is_recent_trade(self):
        ref = date(2026, 12, 3)
        assert ons.is_recent_trade("10:15", reference_date=ref) == (True, "10:15")
        assert ons.is_recent_trade("2026-12-02", reference_date=ref) == (True, "02/12/2026")
        assert ons.is_recent_trade("2026-02-25", reference_date=ref) == (False, "25/02/2026")
        assert ons.is_recent_trade("", reference_date=ref) == (False, "")

    def test_normalize_and_validate_tickers(self):
        valid, invalid = ons.normalize_and_validate_tickers([
            "bbas3", "PETR4.SA", "BBAS3", "klbn11", "B3SA3", "mglu3", "invalido", "12345", "  "
        ])
        assert valid == ["BBAS3", "PETR4", "KLBN11", "B3SA3", "MGLU3"]
        assert invalid == ["INVALIDO", "12345"]

    def test_six_monthly_expirations_have_unique_put_letters(self):
        exps = ons.get_next_monthly_expirations(reference_date=date(2026, 12, 3), count=6)
        assert len(exps) == 6
        letters = [ons.get_put_month_letter(e.month) for e in exps]
        assert len(set(letters)) == 6


class TestOptionParsingAndSelection:
    def test_parse_multi_expiry_rows_separates_by_series_letter(self):
        exps = [date(2026, 12, 18), date(2027, 1, 15)]
        raw_rows = [
            # CALL deve ser ignorada
            ["BBASL170_2026", "", "CALL", "A", "OTM", 17.0, 4.0, 1.0, 0.30, 50, 10000.0, "2026-12-02", 0.45, 0.35],
            # PUT Dezembro (X)
            ["BBASX14_2026", "", "PUT", "E", "OTM", 14.70, -9.9, 0.8, 0.13, 86, 32624.0, "2026-12-02", 0.51, -0.1246],
            # PUT Janeiro (M)
            ["BBASM140_2027", "", "PUT", "E", "OTM", 14.20, -13.0, 1.2, 0.20, 93, 8848.0, "2026-12-02", 0.49, -0.1343],
        ]
        parsed = ons.parse_put_rows_for_asset(
            raw_rows=raw_rows,
            ticker="BBAS3.SA",
            spot=16.32,
            expirations=exps,
            reference_date=date(2026, 12, 3),
        )
        assert len(parsed) == 2
        by_code = {p["opcao"]: p for p in parsed}
        assert by_code["BBASX14"]["expiry"] == "2026-12-18"
        assert by_code["BBASM140"]["expiry"] == "2027-01-15"
        assert by_code["BBASM140"]["ativo"] == "BBAS3"

    def test_select_best_puts_single_closest_delta_and_multiples_of_100(self):
        raw_puts = [
            # BBAS3 Jan: 3 PUTs -> 0.18 (acima limite), 0.134 (vencedora!), 0.08 (mais distante)
            {
                "ativo": "BBAS3", "spot": 16.32, "expiry": "2027-01-15", "opcao": "BBASM145",
                "mod": "E", "strike": 14.70, "ultimo": 0.30, "negocios": 50, "volume": 5000.0,
                "data_ult": "02/12/2026", "is_recent": True, "delta_site": -0.18, "iv_site": 0.49,
            },
            {
                "ativo": "BBAS3", "spot": 16.32, "expiry": "2027-01-15", "opcao": "BBASM140",
                "mod": "E", "strike": 14.20, "ultimo": 0.20, "negocios": 93, "volume": 8848.0,
                "data_ult": "02/12/2026", "is_recent": True, "delta_site": -0.1343, "iv_site": 0.49,
            },
            {
                "ativo": "BBAS3", "spot": 16.32, "expiry": "2027-01-15", "opcao": "BBASM132",
                "mod": "E", "strike": 13.20, "ultimo": 0.09, "negocios": 40, "volume": 2000.0,
                "data_ult": "02/12/2026", "is_recent": True, "delta_site": -0.08, "iv_site": 0.49,
            },
            # Opção defasada (is_recent=False) deve ser descartada
            {
                "ativo": "PETR4", "spot": 41.81, "expiry": "2027-01-15", "opcao": "PETRM380",
                "mod": "E", "strike": 38.00, "ultimo": 0.50, "negocios": 10, "volume": 1000.0,
                "data_ult": "25/02/2026", "is_recent": False, "delta_site": -0.145, "iv_site": 0.35,
            },
            # PETR4 recente válida
            {
                "ativo": "PETR4", "spot": 41.81, "expiry": "2027-01-15", "opcao": "PETRM379",
                "mod": "E", "strike": 37.94, "ultimo": 0.37, "negocios": 45, "volume": 48193.0,
                "data_ult": "02/12/2026", "is_recent": True, "delta_site": -0.1471, "iv_site": 0.34,
            },
        ]

        res = ons.select_best_puts(
            raw_puts=raw_puts,
            expirations=["2027-01-15"],
            capital=30000.0,
            max_abs_delta=0.15,
            min_negocios=1,
            only_recent=True,
            reference_date=date(2026, 12, 3),
        )
        jan = res["2027-01-15"]
        assert len(jan) == 2

        # Ordenado por maior prêmio: BBASM140 (420) antes de PETRM379 (259)
        assert jan[0]["opcao"] == "BBASM140"
        assert jan[0]["qtd"] == 2100  # 30000 // 14.20 = 2112 -> múltiplo de 100 = 2100
        assert jan[0]["premio"] == pytest.approx(420.0)
        assert jan[0]["retorno_pct"] == pytest.approx(1.40)

        assert jan[1]["opcao"] == "PETRM379"
        assert jan[1]["qtd"] == 700
        assert jan[1]["premio"] == pytest.approx(259.0)

        # Recálculo dinâmico ao dobrar o capital para R$ 60.000
        res_60k = ons.select_best_puts(
            raw_puts=raw_puts,
            expirations=["2027-01-15"],
            capital=60000.0,
            max_abs_delta=0.15,
            min_negocios=1,
            only_recent=True,
            reference_date=date(2026, 12, 3),
        )
        assert res_60k["2027-01-15"][0]["qtd"] == 4200
        assert res_60k["2027-01-15"][0]["premio"] == pytest.approx(840.0)

    def test_select_best_puts_bs_fallback_when_site_delta_missing(self):
        raw_puts = [
            {
                "ativo": "CPFE3", "spot": 43.94, "expiry": "2026-12-18", "opcao": "CPFEX410",
                "mod": "E", "strike": 40.98, "ultimo": 0.20, "negocios": 9, "volume": 19304.0,
                "data_ult": "01/12/2026", "is_recent": True, "delta_site": None, "iv_site": None,
            }
        ]
        res = ons.select_best_puts(
            raw_puts=raw_puts,
            expirations=["2026-12-18"],
            capital=30000.0,
            max_abs_delta=0.15,
            min_negocios=1,
            only_recent=True,
            reference_date=date(2026, 12, 3),
        )
        dec = res["2026-12-18"]
        assert len(dec) == 1
        assert dec[0]["opcao"] == "CPFEX410"
        assert dec[0]["delta_source"] == "BS*"
        assert -0.15 <= dec[0]["delta"] < 0
        assert dec[0]["qtd"] == 700
        assert dec[0]["premio"] == pytest.approx(140.0)


class TestB3IntradayEnrichment:
    def test_fetch_b3_instrument_quote_ok_and_nok(self):
        class DummyResp:
            def __init__(self, status_code, payload):
                self.status_code = status_code
                self._payload = payload

            def json(self):
                return self._payload

        class DummySess:
            def __init__(self, mapping):
                self.mapping = mapping

            def get(self, url, headers=None, timeout=10):
                for sym, resp in self.mapping.items():
                    if url.endswith(sym):
                        return resp
                return DummyResp(404, {})

        sess = DummySess({
            "BBASM140": DummyResp(200, {
                "BizSts": {"cd": "OK"},
                "Msg": {"dtTm": "2026-12-03 18:16:25"},
                "Trad": [{
                    "scty": {"SctyQtn": {"opngPric": 0.23, "minPric": 0.21, "maxPric": 0.33, "curPrc": 0.33, "prcFlcn": 65.0}},
                    "ttlQty": 66,
                }],
            }),
            "CPLEM145": DummyResp(200, {
                "BizSts": {"cd": "NOK", "desc": "Quotation not available."},
                "Msg": {"dtTm": "2026-12-03 18:16:25"},
            }),
        })

        q_ok = ons.fetch_b3_instrument_quote("BBASM140", sess=sess)
        assert q_ok is not None
        assert q_ok["cur_prc"] == pytest.approx(0.33)
        assert q_ok["negocios"] == 66
        assert q_ok["prc_flcn"] == pytest.approx(65.0)

        assert ons.fetch_b3_instrument_quote("CPLEM145", sess=sess) is None

    def test_enrich_puts_with_b3_intraday_updates_spot_price_and_recalculates_delta(self):
        raw_puts = [
            # BBASM140 ontem tinha Delta -0.134 (R$ 0.20), hoje BBAS3 caiu para 15.63 e BBASM140 subiu para 0.33 (Delta > 0.15!)
            {
                "ativo": "BBAS3", "spot": 16.32, "expiry": "2027-01-15", "opcao": "BBASM140",
                "mod": "E", "strike": 14.20, "ultimo": 0.20, "negocios": 93, "volume": 8848.0,
                "data_ult": "02/12/2026", "is_recent": True, "delta_site": -0.1343, "iv_site": 0.49,
            },
            # Strike mais baixo (R$ 13.20) hoje negociado a R$ 0.14 -> entra no limite |Delta| <= 0.15!
            {
                "ativo": "BBAS3", "spot": 16.32, "expiry": "2027-01-15", "opcao": "BBASM132",
                "mod": "E", "strike": 13.20, "ultimo": 0.08, "negocios": 20, "volume": 1000.0,
                "data_ult": "02/12/2026", "is_recent": True, "delta_site": -0.065, "iv_site": 0.49,
            },
            # Opção sem negócio hoje na B3 -> mantém fechamento
            {
                "ativo": "BBAS3", "spot": 16.32, "expiry": "2027-01-15", "opcao": "BBASM125",
                "mod": "E", "strike": 12.50, "ultimo": 0.05, "negocios": 5, "volume": 200.0,
                "data_ult": "02/12/2026", "is_recent": True, "delta_site": -0.04, "iv_site": 0.49,
            },
        ]

        mock_b3 = {
            "BBAS3": {"symbol": "BBAS3", "cur_prc": 15.63, "negocios": 38851, "prc_flcn": -4.23},
            "BBASM140": {"symbol": "BBASM140", "cur_prc": 0.33, "negocios": 66, "prc_flcn": 65.0},
            "BBASM132": {"symbol": "BBASM132", "cur_prc": 0.14, "negocios": 35, "prc_flcn": 75.0},
        }

        enriched, updated_spots, count = ons.enrich_puts_with_b3_intraday(
            raw_puts=raw_puts,
            spots={"BBAS3": 16.32},
            reference_date=date(2026, 12, 3),
            quote_fetcher=lambda syms: {s: mock_b3[s] for s in syms if s in mock_b3},
        )

        assert updated_spots["BBAS3"] == pytest.approx(15.63)
        assert count == 2
        by_code = {p["opcao"]: p for p in enriched}

        assert by_code["BBASM140"]["quote_source"] == "B3 Intraday"
        assert by_code["BBASM140"]["ultimo"] == pytest.approx(0.33)
        assert by_code["BBASM140"]["negocios"] == 66
        assert by_code["BBASM140"]["delta_intraday"] is not None
        assert abs(by_code["BBASM140"]["delta_intraday"]) > 0.15  # Subiu acima do limite hoje!

        assert by_code["BBASM132"]["quote_source"] == "B3 Intraday"
        assert by_code["BBASM132"]["ultimo"] == pytest.approx(0.14)
        assert by_code["BBASM132"]["delta_intraday"] is not None
        assert abs(by_code["BBASM132"]["delta_intraday"]) <= 0.15

        assert by_code["BBASM125"]["quote_source"] == "Fechamento"

        # select_best_puts deve escolher BBASM132 (intraday dentro do limite), descartando BBASM140 (estourou 0.15 hoje)
        res = ons.select_best_puts(
            raw_puts=enriched,
            expirations=["2027-01-15"],
            capital=30000.0,
            max_abs_delta=0.15,
            min_negocios=1,
            only_recent=True,
            reference_date=date(2026, 12, 3),
        )
        jan = res["2027-01-15"]
        assert len(jan) == 1
        assert jan[0]["opcao"] == "BBASM132"
        assert jan[0]["quote_source"] == "B3 Intraday"
        assert jan[0]["delta_source"] == "B3 Intraday"
        assert jan[0]["ultimo"] == pytest.approx(0.14)
        assert jan[0]["qtd"] == 2200  # 30000 // 13.20 = 2272 -> 2200
        assert jan[0]["premio"] == pytest.approx(308.0)


class TestCallOptionsAndHtmlTable:
    def test_call_month_letters_mapping(self):
        assert ons.get_call_month_letter(1) == "A"
        assert ons.get_call_month_letter(12) == "L"
        exps = ons.get_next_monthly_expirations(reference_date=date(2026, 12, 3), count=6)
        letters = [ons.get_call_month_letter(e.month) for e in exps]
        assert len(set(letters)) == 6

    def test_parse_call_rows_separates_by_series_letter(self):
        exps = [date(2026, 12, 18), date(2027, 1, 15)]
        raw_rows = [
            # PUT deve ser ignorada
            ["TAEEX360_2026", "", "PUT", "E", "OTM", 36.0, -5.0, 0.8, 0.25, 40, 10000.0, "2026-12-02", 0.30, -0.14],
            # CALL Dezembro (L)
            ["TAEEL410_2026", "", "CALL", "A", "OTM", 41.0, 7.8, 0.9, 0.35, 55, 19250.0, "2026-12-02", 0.28, 0.132],
            # CALL Janeiro (A)
            ["TAEEA420_2027", "", "CALL", "A", "OTM", 42.0, 10.5, 1.1, 0.48, 70, 33600.0, "2026-12-02", 0.29, 0.145],
        ]
        parsed = ons.parse_call_rows_for_asset(
            raw_rows=raw_rows,
            ticker="TAEE11.SA",
            spot=38.00,
            expirations=exps,
            reference_date=date(2026, 12, 3),
        )
        assert len(parsed) == 2
        by_code = {p["opcao"]: p for p in parsed}
        assert by_code["TAEEL410"]["expiry"] == "2026-12-18"
        assert by_code["TAEEA420"]["expiry"] == "2027-01-15"
        assert by_code["TAEEA420"]["tipo"] == "CALL"
        assert by_code["TAEEA420"]["delta_site"] == pytest.approx(0.145)

    def test_select_best_calls_portfolio_qty_floor_100_and_avg_price_protection(self):
        raw_calls = [
            # TAEE11 (spot=38, PM=40.50, carteira=1043 -> qtd=1000):
            # Strike 39.50 < PM (40.50) -> descartada com trava de PM, aceita sem trava
            {
                "ativo": "TAEE11", "tipo": "CALL", "spot": 38.00, "expiry": "2027-01-15", "opcao": "TAEEA395",
                "mod": "A", "strike": 39.50, "ultimo": 0.65, "negocios": 50, "volume": 15000.0,
                "data_ult": "02/12/2026", "is_recent": True, "delta_site": 0.145, "iv_site": 0.28,
            },
            # Strike 41.00 >= PM (40.50) -> vencedora com trava de PM
            {
                "ativo": "TAEE11", "tipo": "CALL", "spot": 38.00, "expiry": "2027-01-15", "opcao": "TAEEA410",
                "mod": "A", "strike": 41.00, "ultimo": 0.42, "negocios": 40, "volume": 12000.0,
                "data_ult": "02/12/2026", "is_recent": True, "delta_site": 0.125, "iv_site": 0.28,
            },
            # Ativo com menos de 100 ações (99 ações) -> não pode lançar CALL coberta
            {
                "ativo": "PETR4", "tipo": "CALL", "spot": 40.00, "expiry": "2027-01-15", "opcao": "PETRA440",
                "mod": "A", "strike": 44.00, "ultimo": 0.50, "negocios": 100, "volume": 50000.0,
                "data_ult": "02/12/2026", "is_recent": True, "delta_site": 0.14, "iv_site": 0.32,
            },
            # CALL ITM (strike <= spot) -> descartada
            {
                "ativo": "TAEE11", "tipo": "CALL", "spot": 38.00, "expiry": "2027-01-15", "opcao": "TAEEA370",
                "mod": "A", "strike": 37.00, "ultimo": 2.10, "negocios": 80, "volume": 40000.0,
                "data_ult": "02/12/2026", "is_recent": True, "delta_site": 0.14, "iv_site": 0.28,
            },
        ]

        # Com trava Strike >= Preço Médio (padrão)
        res_protected = ons.select_best_calls(
            raw_calls=raw_calls,
            expirations=["2027-01-15"],
            portfolio_quantities={"TAEE11": 1043, "PETR4": 99},
            portfolio_avg_prices={"TAEE11": 40.50, "PETR4": 35.00},
            require_strike_gte_avg_price=True,
            max_abs_delta=0.15,
            min_negocios=1,
            only_recent=True,
            reference_date=date(2026, 12, 3),
        )
        jan = res_protected["2027-01-15"]
        assert len(jan) == 1
        assert jan[0]["opcao"] == "TAEEA410"
        assert jan[0]["qtd"] == 1000  # 1043 arredondado para baixo em múltiplo de 100
        assert jan[0]["qtd_carteira"] == 1043
        assert jan[0]["valor_posicao"] == pytest.approx(38000.0)
        assert jan[0]["premio"] == pytest.approx(420.0)
        assert jan[0]["retorno_pct"] == pytest.approx(round(420.0 / 38000.0 * 100.0, 2))
        assert jan[0]["delta"] == pytest.approx(0.125)
        assert jan[0]["dist_pct"] > 0

        # Sem trava de Preço Médio -> aceita TAEEA395 (delta mais próximo de 0.15)
        res_unprotected = ons.select_best_calls(
            raw_calls=raw_calls,
            expirations=["2027-01-15"],
            portfolio_quantities={"TAEE11": 1043},
            portfolio_avg_prices={"TAEE11": 40.50},
            require_strike_gte_avg_price=False,
            max_abs_delta=0.15,
            min_negocios=1,
            only_recent=True,
            reference_date=date(2026, 12, 3),
        )
        assert res_unprotected["2027-01-15"][0]["opcao"] == "TAEEA395"
        assert res_unprotected["2027-01-15"][0]["qtd"] == 1000
        assert res_unprotected["2027-01-15"][0]["premio"] == pytest.approx(650.0)

    def test_select_best_calls_bs_fallback_and_b3_intraday(self):
        raw_calls = [
            {
                "ativo": "BBAS3", "tipo": "CALL", "spot": 16.32, "expiry": "2027-01-15", "opcao": "BBASA190",
                "mod": "A", "strike": 19.00, "ultimo": 0.18, "negocios": 30, "volume": 5000.0,
                "data_ult": "02/12/2026", "is_recent": True, "delta_site": None, "iv_site": None,
            },
        ]

        # 1. Fallback Black-Scholes sem B3
        res_bs = ons.select_best_calls(
            raw_calls=raw_calls,
            expirations=["2027-01-15"],
            portfolio_quantities={"BBAS3": 1580},
            portfolio_avg_prices={"BBAS3": 17.50},
            require_strike_gte_avg_price=True,
            max_abs_delta=0.25,
            min_negocios=1,
            only_recent=True,
            reference_date=date(2026, 12, 3),
        )
        assert len(res_bs["2027-01-15"]) == 1
        assert res_bs["2027-01-15"][0]["delta_source"] == "BS*"
        assert 0 < res_bs["2027-01-15"][0]["delta"] <= 0.25
        assert res_bs["2027-01-15"][0]["qtd"] == 1500

        # 2. Enriquecimento intraday na B3 para CALL
        mock_b3 = {
            "BBAS3": {"symbol": "BBAS3", "cur_prc": 16.60, "negocios": 25000, "prc_flcn": 1.72},
            "BBASA190": {"symbol": "BBASA190", "cur_prc": 0.21, "negocios": 48, "prc_flcn": 16.67},
        }
        enriched, spots, count = ons.enrich_options_with_b3_intraday(
            raw_options=raw_calls,
            spots={"BBAS3": 16.32},
            reference_date=date(2026, 12, 3),
            quote_fetcher=lambda syms: {s: mock_b3[s] for s in syms if s in mock_b3},
            default_option_type="CALL",
        )
        assert count == 1
        assert spots["BBAS3"] == pytest.approx(16.60)
        assert enriched[0]["quote_source"] == "B3 Intraday"
        assert enriched[0]["delta_intraday"] is not None
        assert enriched[0]["delta_intraday"] > 0

    def test_build_derivativos_futuros_table_html_put_and_call(self):
        from views.derivativos_futuros import build_derivativos_futuros_table_html

        call_rows = [
            {
                "ativo": "TAEE11", "spot": 38.00, "avg_price": 40.50, "opcao": "TAEEA410",
                "strike": 41.00, "dist_pct": 7.89, "ultimo": 0.42, "delta": 0.125,
                "delta_source": "B3 Intraday", "quote_source": "B3 Intraday",
                "qtd": 1000, "qtd_carteira": 1043, "valor_posicao": 38000.0,
                "premio": 420.0, "retorno_pct": 1.11, "negocios": 40, "data_ult": "08/12/2026",
            }
        ]
        html_call = build_derivativos_futuros_table_html(call_rows, option_type="CALL", hide_values=False)
        assert "\n    " not in html_call
        assert "overflow-x: hidden" in html_call
        assert "position: sticky; top: 0;" in html_call
        assert "position: sticky; bottom: 0;" in html_call
        assert "Preço Médio" in html_call
        assert "R$ 40,50" in html_call
        assert "TAEEA410" in html_call
        assert "+0,125" in html_call
        assert "1.000" in html_call
        assert "R$ 38.000,00" in html_call
        assert "R$ 420,00" in html_call
        assert "🟢 B3 (~15m)" in html_call
        assert "1 ativo coberto" in html_call

        html_call_hidden = build_derivativos_futuros_table_html(call_rows, option_type="CALL", hide_values=True)
        assert "R$ 420,00" not in html_call_hidden
        assert "R$ ••••••" in html_call_hidden

        put_rows = [
            {
                "ativo": "BBAS3", "spot": 16.32, "opcao": "BBASM140",
                "strike": 14.20, "dist_pct": -12.99, "ultimo": 0.20, "delta": -0.134,
                "delta_source": "opcoes.net", "quote_source": "Fechamento",
                "qtd": 2100, "capital_alocado": 29820.0,
                "premio": 420.0, "retorno_pct": 1.40, "negocios": 93, "data_ult": "08/12/2026",
            }
        ]
        html_put = build_derivativos_futuros_table_html(put_rows, option_type="PUT", hide_values=False)
        assert "\n    " not in html_put
        assert "Capital Aloc." in html_put
        assert "Preço Médio" not in html_put
        assert "⚪ Fech." in html_put
        assert "Melhor" in html_put
        assert "R$ 420,00" in html_put

