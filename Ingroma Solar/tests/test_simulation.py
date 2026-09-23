import pytest

from engine.simulation import (
    LossParameters,
    Scenario,
    compare_scenarios,
    project_multi_year_production,
    run_hourly_simulation,
    summarize_annual_production,
)
from engine.sizing.string_config import (
    StringConfiguration,
    compute_string_limits,
    pick_string_configuration,
)

# --- losses -----------------------------------------------------------


def test_loss_parameters_rejects_out_of_range():
    with pytest.raises(ValueError):
        LossParameters(soiling=1.5)


def test_loss_parameters_derates_are_between_zero_and_one():
    losses = LossParameters()
    assert 0 < losses.irradiance_derate < 1
    assert 0 < losses.dc_power_derate < 1
    assert 0 < losses.ac_power_derate < 1


def test_zero_losses_give_derate_of_one():
    losses = LossParameters(
        soiling=0, mismatch=0, dc_wiring=0, ac_wiring=0, availability=0,
        light_induced_degradation=0, annual_degradation=0,
    )
    assert losses.irradiance_derate == pytest.approx(1.0)
    assert losses.dc_power_derate == pytest.approx(1.0)
    assert losses.ac_power_derate == pytest.approx(1.0)


# --- simulación horaria -----------------------------------------------


@pytest.fixture
def string_configuration(sample_panel, sample_inverter) -> StringConfiguration:
    limits = compute_string_limits(sample_panel, sample_inverter)
    return pick_string_configuration(limits.min_panels_per_string, limits)


def test_run_hourly_simulation_produces_expected_columns(
    representative_year_weather, sample_panel, sample_inverter, string_configuration
):
    result = run_hourly_simulation(
        weather=representative_year_weather,
        tilt_deg=33,
        azimuth_deg=0,
        panel=sample_panel,
        inverter=sample_inverter,
        string_configuration=string_configuration,
    )
    expected_columns = {
        "poa_global_w_m2",
        "effective_irradiance_w_m2",
        "cell_temperature_c",
        "dc_power_w",
        "ac_power_w",
    }
    assert expected_columns.issubset(result.timeseries.columns)
    assert len(result.timeseries) == len(representative_year_weather.data)
    assert result.n_panels == string_configuration.n_panels


def test_ac_power_never_exceeds_inverter_rating(
    representative_year_weather, sample_panel, sample_inverter, string_configuration
):
    result = run_hourly_simulation(
        weather=representative_year_weather,
        tilt_deg=33,
        azimuth_deg=0,
        panel=sample_panel,
        inverter=sample_inverter,
        string_configuration=string_configuration,
    )
    assert result.timeseries["ac_power_w"].max() <= sample_inverter.pac_max_w * 1.02


def test_ac_power_is_never_negative(
    representative_year_weather, sample_panel, sample_inverter, string_configuration
):
    result = run_hourly_simulation(
        weather=representative_year_weather,
        tilt_deg=33,
        azimuth_deg=0,
        panel=sample_panel,
        inverter=sample_inverter,
        string_configuration=string_configuration,
    )
    assert (result.timeseries["ac_power_w"] >= 0).all()


def test_more_losses_reduce_total_production(
    representative_year_weather, sample_panel, sample_inverter, string_configuration
):
    low_losses = run_hourly_simulation(
        weather=representative_year_weather,
        tilt_deg=33,
        azimuth_deg=0,
        panel=sample_panel,
        inverter=sample_inverter,
        string_configuration=string_configuration,
        losses=LossParameters(
            soiling=0, mismatch=0, dc_wiring=0, ac_wiring=0, availability=0,
            light_induced_degradation=0,
        ),
    )
    high_losses = run_hourly_simulation(
        weather=representative_year_weather,
        tilt_deg=33,
        azimuth_deg=0,
        panel=sample_panel,
        inverter=sample_inverter,
        string_configuration=string_configuration,
        losses=LossParameters(
            soiling=0.1, mismatch=0.05, dc_wiring=0.03, ac_wiring=0.03, availability=0.05,
            light_induced_degradation=0.02,
        ),
    )
    assert high_losses.timeseries["ac_power_w"].sum() < low_losses.timeseries["ac_power_w"].sum()


def test_n_inverters_scales_production(
    representative_year_weather, sample_panel, sample_inverter, string_configuration
):
    one = run_hourly_simulation(
        weather=representative_year_weather,
        tilt_deg=33,
        azimuth_deg=0,
        panel=sample_panel,
        inverter=sample_inverter,
        string_configuration=string_configuration,
        n_inverters=1,
    )
    two = run_hourly_simulation(
        weather=representative_year_weather,
        tilt_deg=33,
        azimuth_deg=0,
        panel=sample_panel,
        inverter=sample_inverter,
        string_configuration=string_configuration,
        n_inverters=2,
    )
    assert two.array_kwp == pytest.approx(one.array_kwp * 2)
    assert two.timeseries["ac_power_w"].sum() == pytest.approx(one.timeseries["ac_power_w"].sum() * 2)


# --- performance ------------------------------------------------------


def test_performance_ratio_is_plausible(
    representative_year_weather, sample_panel, sample_inverter, string_configuration
):
    result = run_hourly_simulation(
        weather=representative_year_weather,
        tilt_deg=33,
        azimuth_deg=0,
        panel=sample_panel,
        inverter=sample_inverter,
        string_configuration=string_configuration,
    )
    summary = summarize_annual_production(result)
    assert 0.5 < summary.performance_ratio < 1.0
    assert summary.specific_yield_kwh_per_kwp > 0
    assert summary.total_ac_energy_kwh > 0
    assert 0 < summary.capacity_factor < 1


# --- degradación multi-año -------------------------------------------------


def test_multi_year_production_decreases_each_year():
    series = project_multi_year_production(1000.0, annual_degradation=0.005, years=25)
    assert len(series) == 25
    assert series.iloc[0] == pytest.approx(1000.0)
    assert series.is_monotonic_decreasing
    assert series.iloc[-1] < series.iloc[0]


def test_multi_year_production_zero_degradation_is_flat():
    series = project_multi_year_production(1000.0, annual_degradation=0.0, years=10)
    assert (series == 1000.0).all()


def test_multi_year_production_rejects_invalid_degradation():
    with pytest.raises(ValueError):
        project_multi_year_production(1000.0, annual_degradation=1.0)


# --- comparación de escenarios ----------------------------------------


def test_compare_scenarios_ranks_by_specific_yield(
    representative_year_weather, sample_panel, sample_inverter, string_configuration
):
    scenarios = [
        Scenario(
            name="Óptimo (33°N)",
            tilt_deg=33,
            azimuth_deg=0,
            panel=sample_panel,
            inverter=sample_inverter,
            string_configuration=string_configuration,
        ),
        Scenario(
            name="Subóptimo (0°, este)",
            tilt_deg=0,
            azimuth_deg=90,
            panel=sample_panel,
            inverter=sample_inverter,
            string_configuration=string_configuration,
        ),
    ]
    table = compare_scenarios(representative_year_weather, scenarios)
    assert next(iter(table["scenario"])) == "Óptimo (33°N)"
    assert table["specific_yield_kwh_per_kwp"].is_monotonic_decreasing


def test_compare_scenarios_rejects_empty_list(representative_year_weather):
    with pytest.raises(ValueError):
        compare_scenarios(representative_year_weather, [])
