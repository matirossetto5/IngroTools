import pytest

from engine.consumption import build_load_series
from engine.models import InstallationType
from engine.reports.summaries import (
    daily_profile_kw,
    loss_rows,
    monthly_hourly_matrix,
    system_summary_rows,
)
from engine.simulation import (
    LossParameters,
    simulate_system,
    summarize_annual_production,
)
from engine.sizing import size_system

TZ = "America/Argentina/Buenos_Aires"


def test_system_summary_and_profiles(representative_year_weather, sample_panel, sample_inverter, sample_battery):
    sizing = size_system(
        InstallationType.HYBRID, representative_year_weather, sample_panel, sample_inverter, 6000,
        battery=sample_battery, autonomy_hours=12,
    )
    rows = system_summary_rows(sizing, sample_panel, sample_inverter, sample_battery)
    assert "Baterías" in rows and "Relación DC/AC" in rows
    sim = simulate_system(representative_year_weather, sizing, sample_panel, sample_inverter)
    index = sim.timeseries.index
    production = sim.timeseries["ac_power_w"] * 3 / 1000  # intervalos de 3 h
    load = build_load_series([500.0] * 12, index, TZ)
    profile = daily_profile_kw({"Producción": production, "Consumo": load}, TZ)
    assert len(profile["Producción"]) == 24
    assert max(profile["Producción"]) > 0 and profile["Producción"][2] == pytest.approx(0, abs=0.01)
    matrix = monthly_hourly_matrix(production, TZ)
    assert len(matrix) == 12 and all(len(r) == 24 for r in matrix)
    summary = summarize_annual_production(sim)
    assert loss_rows(LossParameters(), summary)[-1][0] == "Performance Ratio resultante"
