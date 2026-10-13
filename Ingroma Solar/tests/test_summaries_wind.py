import pytest

from engine.consumption import build_load_series
from engine.models import InstallationType
from engine.reports.summaries import (
    daily_profile_kw,
    loss_rows,
    monthly_hourly_matrix,
    system_summary_rows,
)
from engine.simulation import LossParameters, simulate_system, summarize_annual_production
from engine.sizing import size_system
from engine.structural import wind_cirsoc102
from engine.structural.wind_design import WindInputs, evaluate_panel_wind

TZ = "America/Argentina/Buenos_Aires"
pytestmark_wind = pytest.mark.skipif(not wind_cirsoc102.is_available(), reason="sin núcleo viento102")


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


@pytestmark_wind
def test_wind_roof_and_ground_results():
    roof = evaluate_panel_wind(WindInputs(mount="roof", basic_speed_ms=45, height_m=8, tilt_deg=15, zone=2))
    assert roof.uplift_pa > 0 and roof.qh_pa > 0
    assert roof.design_speed_kmh == pytest.approx(162)
    assert "Succión de diseño (levantamiento)" in roof.rows
    ground = evaluate_panel_wind(WindInputs(mount="ground", basic_speed_ms=45, height_m=2, tilt_deg=25, zone=1,
                                            panel_length_m=2.2, panels_in_area=4))
    assert "Fuerza normal Fn (estática)" in ground.rows and ground.warnings
    stronger = evaluate_panel_wind(WindInputs(mount="roof", basic_speed_ms=60, height_m=8, tilt_deg=15, zone=2))
    assert stronger.uplift_pa > roof.uplift_pa


@pytestmark_wind
def test_wind_rejects_bad_inputs():
    with pytest.raises(ValueError):
        evaluate_panel_wind(WindInputs(mount="otro", basic_speed_ms=40))
    with pytest.raises(ValueError):
        evaluate_panel_wind(WindInputs(mount="roof", basic_speed_ms=40, exposure="A"))
    with pytest.raises(ValueError):
        evaluate_panel_wind(WindInputs(mount="roof", basic_speed_ms=40, panels_in_area=0))
