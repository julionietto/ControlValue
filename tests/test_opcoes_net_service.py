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
