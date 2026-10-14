"""Motor de las mejoras de IngroSolar: exploración/filtrado del catálogo,
resumen mensual del clima y análisis del consumo."""

import pandas as pd
import pytest

from engine.catalog import ComponentCatalog, Inverter, InverterType
from engine.catalog.browse import (
    filter_table,
    inverter_table,
    panel_table,
    split_manufacturers,
)
from engine.climate import hourly_matrix, monthly_climate
from engine.consumption.analysis import (
    appliance_shares,
    consumption_overview,
    hourly_rows,
    mean_day_kw,
    monthly_rows,
    typical_day_kw,
)


@pytest.fixture(scope="module")
def catalog():
    return ComponentCatalog()


def test_split_manufacturers_groups_multiword_brands():
    names = [f"Canadian_Solar_Inc__CS6K_{n}" for n in range(280, 290)] + ["Trina_Solar_TSM_250"] * 1 + [
        f"Trina_Solar_TSM_{n}" for n in range(1, 8)
    ]
    brands = split_manufacturers(names)
    assert brands["Canadian_Solar_Inc__CS6K_280"] == "Canadian Solar Inc"
    assert brands["Trina_Solar_TSM_3"] == "Trina Solar"  # TSM ya es del modelo


def test_panel_table_covers_cec(catalog):
    table = panel_table(catalog.panels)
    assert len(table) > 10_000
    assert {"name", "manufacturer", "stc_power_w", "technology", "origin"} <= set(table.columns)
    assert table["stc_power_w"].notna().all()
    assert (table["origin"] == "Base CEC").all()


def test_inverter_table_includes_custom_items():
    catalog = ComponentCatalog()
    catalog.inverters.add_custom(Inverter(
        name="Propio 5k", manufacturer="Acme", inverter_type=InverterType.HYBRID, pac_max_w=5000, pdc0_w=5200,
        vdc0_v=360, pso_w=5, c0=0, c1=0, c2=0, c3=0, pnt_w=1, vdc_max_v=550, idc_max_a=20,
        mppt_low_v=200, mppt_high_v=500, vac_nominal_v=230,
    ))
    table = inverter_table(catalog.inverters)
    row = table[table["name"] == "Propio 5k"].iloc[0]
    assert row["origin"] == "Propio"
    assert row["inverter_type"] == "Híbrido"
    assert row["pac_w"] == 5000
    assert len(table) > 3000


def test_filter_table_text_choice_and_ranges(catalog):
    table = panel_table(catalog.panels)
    by_text = filter_table(table, "canadian solar")
    assert len(by_text) > 0
    assert by_text["name"].str.lower().str.contains("canadian").all()

    ranged = filter_table(table, "", ranges={"stc_power_w": (400, 450)})
    assert len(ranged) > 0
    assert ranged["stc_power_w"].between(400, 450).all()

    combined = filter_table(table, "canadian", {"technology": "Monocristalino"}, {"stc_power_w": (None, 450)})
    assert (combined["technology"] == "Monocristalino").all()
    assert (combined["stc_power_w"] <= 450).all()

    assert filter_table(table, "zzz_no_existe").empty


def test_filter_table_nan_fails_active_range():
    table = pd.DataFrame({"name": ["a", "b"], "x": [1.0, float("nan")]})
    assert list(filter_table(table, ranges={"x": (0, 5)})["name"]) == ["a"]
    assert len(filter_table(table)) == 2


def test_monthly_climate_totals_match_annual():
    from pvlib.location import Location

    from engine.climate import WeatherSeries
    from engine.climate.weather import summarize_climate
    from engine.models import CountryCode, Site

    site = Site(name="R", latitude=-32.95, longitude=-60.64, altitude_m=25, country=CountryCode.ARGENTINA)
    times = pd.date_range("2023-01-01", "2024-01-01", freq="1h", tz="UTC", inclusive="left")
    data = Location(site.latitude, site.longitude).get_clearsky(times)
    data["temp_air"] = 20.0
    data["wind_speed"] = 3.0
    weather = WeatherSeries(data=data, source="pvgis_tmy", site=site)

    monthly = monthly_climate(weather)
    assert len(monthly.ghi_kwh_m2) == 12
    assert sum(monthly.ghi_kwh_m2) == pytest.approx(summarize_climate(weather).annual_ghi_kwh_m2, rel=0.02)
    assert monthly.ghi_kwh_m2[11] > monthly.ghi_kwh_m2[5]  # hemisferio sur: diciembre > junio
    assert monthly.temp_avg_c[0] == pytest.approx(20.0)
    assert len(monthly.rows()) == 12 and len(monthly.rows()[0]) == 9

    matrix = hourly_matrix(weather, "ghi")
    assert len(matrix) == 12 and len(matrix[0]) == 24
    assert max(matrix[11]) > 500
    assert matrix[11][0] == pytest.approx(0.0)  # medianoche local


def test_consumption_analysis_is_consistent():
    monthly = [400.0, 380, 350, 320, 330, 360, 475, 470, 340, 330, 350, 400]
    day = typical_day_kw(monthly)
    assert len(day) == 12 and all(len(r) == 24 for r in day)
    from engine.consumption.bills import DAYS_IN_MONTH
    # Cada día típico reparte exactamente el consumo diario del mes.
    for m in range(12):
        assert sum(day[m]) == pytest.approx(monthly[m] / DAYS_IN_MONTH[m])
    ov = consumption_overview(monthly, day)
    assert ov.annual_kwh == pytest.approx(sum(monthly))
    assert ov.peak_month == 6 and ov.low_month == 3
    assert len(mean_day_kw(day)) == 24
    assert len(monthly_rows(monthly)) == 12 and len(hourly_rows(day)) == 24
    assert monthly_rows([0.0] * 12)[0][3] == "0.0 %"  # sin dividir por cero


def test_typical_day_uses_measured_profile():
    monthly = [300.0] * 12
    profile = [[0.0] * 23 + [1.0] for _ in range(12)]  # todo el consumo a las 23 h
    day = typical_day_kw(monthly, profile_12x24=profile)
    assert day[0][23] == pytest.approx(300 / 31) and day[0][0] == 0


def test_appliance_shares_groups_and_collapses():
    rows = [("A", 100.0), ("B", 50.0), ("A", 20.0)] + [(f"x{i}", 1.0) for i in range(10)]
    shares = appliance_shares(rows, top=3)
    assert shares[0] == ("A", 120.0)
    assert shares[-1][0] == "Otros"
    assert sum(v for _, v in shares) == pytest.approx(180.0)
