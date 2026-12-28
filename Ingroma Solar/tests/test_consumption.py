import datetime as dt

import pytest

from engine.consumption import (
    ElectricBill,
    analyze_bills,
    build_load_series,
    compute_energy_balance,
    monthly_from_annual,
    parse_bills_csv,
    split_bill_by_month,
)
from engine.formatting import parse_number, read_number


def _bill(start, end, kwh, amount=None, injected=0.0):
    return ElectricBill(
        period_start=dt.date.fromisoformat(start), period_end=dt.date.fromisoformat(end),
        kwh=kwh, amount=amount, injected_kwh=injected,
    )


def test_bill_rejects_inverted_or_huge_period():
    with pytest.raises(ValueError):
        _bill("2025-03-10", "2025-03-01", 100)
    with pytest.raises(ValueError):
        _bill("2024-01-01", "2025-06-01", 100)


def test_bimonthly_bill_is_split_by_days():
    parts = split_bill_by_month(_bill("2025-01-16", "2025-03-15", 590))
    assert set(parts) == {(2025, 1), (2025, 2), (2025, 3)}
    assert sum(kwh for _, kwh in parts.values()) == pytest.approx(590)
    assert parts[(2025, 1)][0] == 16  # 16..31 de enero
    assert parts[(2025, 2)][0] == 28


def test_full_year_of_bimonthly_bills_gives_annual_total():
    bills = [
        _bill("2025-01-01", "2025-02-28", 600, 90_000),
        _bill("2025-03-01", "2025-04-30", 500, 75_000),
        _bill("2025-05-01", "2025-06-30", 700, 105_000),
        _bill("2025-07-01", "2025-08-31", 900, 135_000),
        _bill("2025-09-01", "2025-10-31", 400, 60_000),
        _bill("2025-11-01", "2025-12-31", 500, 75_000),
    ]
    analysis = analyze_bills(bills)
    assert analysis.annual_kwh == pytest.approx(3600, rel=0.01)
    assert analysis.complete_year
    assert analysis.missing_months == []
    assert analysis.avg_price_per_kwh == pytest.approx(150)
    assert analysis.seasonality_ratio > 1.0
    assert analysis.warnings == []


def test_partial_year_fills_missing_months_and_warns():
    analysis = analyze_bills([_bill("2025-01-01", "2025-01-31", 310)])
    assert analysis.missing_months == list(range(2, 13))
    assert analysis.annual_kwh == pytest.approx(10 * 365)
    assert any("Sin facturas" in w for w in analysis.warnings)
    assert not analysis.complete_year


def test_overlapping_bills_warn():
    analysis = analyze_bills([_bill("2025-01-01", "2025-01-31", 300), _bill("2025-01-20", "2025-02-20", 300)])
    assert any("superponen" in w for w in analysis.warnings)


def test_two_years_of_bills_are_averaged_per_month():
    analysis = analyze_bills([_bill("2024-01-01", "2024-01-31", 300), _bill("2025-01-01", "2025-01-31", 500)])
    assert analysis.monthly_kwh[0] == pytest.approx(400)


def test_analyze_requires_bills():
    with pytest.raises(ValueError):
        analyze_bills([])


def test_parse_number_handles_argentine_and_us_formats():
    assert parse_number("1.234,56") == pytest.approx(1234.56)
    assert parse_number("1,234.56") == pytest.approx(1234.56)
    assert parse_number("$ 98.500") == pytest.approx(98500)
    assert parse_number("620,5") == pytest.approx(620.5)
    assert parse_number("12.5") == pytest.approx(12.5)
    assert parse_number("0,125") == parse_number("0.125") == pytest.approx(0.125)  # con parte entera nula no hay miles


def test_read_number_is_forgiving_with_what_the_user_types():
    assert read_number("1.500") == 1500 and read_number(" 2,5 ") == 2.5
    assert read_number("-31.420", lone_separator_is_decimal=True) == pytest.approx(-31.42)
    assert [read_number(text) for text in ("", "abc", "12 kW", "nan", "inf", "1e400")] == [None] * 6


def test_csv_with_header_period_column_and_bad_row():
    text = "Mes;Consumo kWh;Importe\n2025-01;300;45.000,50\nmal;1;2\n03/2025;250;\n"
    bills, errors = parse_bills_csv(text)
    assert len(bills) == 2
    assert bills[0].amount == pytest.approx(45000.5)
    assert bills[1].period_end == dt.date(2025, 3, 31)
    assert len(errors) == 1 and "Línea 3" in errors[0]


def test_csv_without_header_uses_positional_columns():
    bills, errors = parse_bills_csv("01/01/2025,28/02/2025,620,98500\n")
    assert errors == []
    assert bills[0].kwh == 620 and bills[0].days == 59


def test_csv_empty_reports_error():
    assert parse_bills_csv("  \n") == ([], ["El archivo está vacío"])


def test_monthly_from_annual_sums_to_total():
    assert sum(monthly_from_annual(3650)) == pytest.approx(3650)


def test_load_series_sums_to_monthly_totals(representative_year_weather):
    monthly = [100.0 * (m + 1) for m in range(12)]
    index = representative_year_weather.data.index
    load = build_load_series(monthly, index, "America/Argentina/Buenos_Aires")
    assert load.sum() == pytest.approx(sum(monthly))
    january = load[load.index.tz_convert("America/Argentina/Buenos_Aires").month == 1]
    assert january.sum() == pytest.approx(100.0)
    with pytest.raises(ValueError):
        build_load_series([1.0] * 11, index, "UTC")


def test_load_shape_puts_more_load_in_the_evening_than_at_night(representative_year_weather):
    index = representative_year_weather.data.index
    load = build_load_series([300.0] * 12, index, "America/Argentina/Buenos_Aires")
    hours = load.index.tz_convert("America/Argentina/Buenos_Aires").hour
    assert load[hours == 21].mean() > load[hours == 3].mean()


def test_energy_balance_conserves_energy(representative_year_weather):
    index = representative_year_weather.data.index
    tz = "America/Argentina/Buenos_Aires"
    production = representative_year_weather.data["ghi"] / 1000.0
    load = build_load_series([production.sum() / 12] * 12, index, tz)
    balance = compute_energy_balance(production, load, tz)
    assert balance.self_consumed_kwh + balance.exported_kwh == pytest.approx(balance.production_kwh)
    assert balance.self_consumed_kwh + balance.imported_kwh == pytest.approx(balance.consumption_kwh)
    assert 0 < balance.self_consumption_ratio < 1
    assert balance.monthly["production"].sum() == pytest.approx(balance.production_kwh)
    assert len(balance.monthly) == 12


def test_energy_balance_requires_same_index(representative_year_weather):
    data = representative_year_weather.data["ghi"]
    with pytest.raises(ValueError):
        compute_energy_balance(data, data.iloc[:-1], "UTC")
