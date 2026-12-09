"""Temperaturas de celda de diseño a partir del clima del sitio (antes eran
-10 °C / 70 °C fijos para cualquier lugar del país)."""

import pytest

from engine.climate.weather import WeatherSeries
from engine.models import InstallationType
from engine.regulations import DesignContext, get_regulation_package
from engine.sizing.string_config import (
    DEFAULT_MAX_CELL_TEMP_C,
    DEFAULT_MIN_CELL_TEMP_C,
    compute_string_limits,
    design_cell_temperatures,
)
from engine.sizing.system import size_system


def _with_temps(weather: WeatherSeries, low: float, high: float) -> WeatherSeries:
    data = weather.data.copy()
    data["temp_air"] = 20.0
    data.iloc[0, data.columns.get_loc("temp_air")] = low
    data.iloc[1, data.columns.get_loc("temp_air")] = high
    return WeatherSeries(data=data, source=weather.source, site=weather.site)


def test_mild_site_keeps_the_usual_design_temperatures(representative_year_weather):
    assert design_cell_temperatures(representative_year_weather) == (DEFAULT_MIN_CELL_TEMP_C, DEFAULT_MAX_CELL_TEMP_C)


def test_cold_and_hot_sites_tighten_the_design_temperatures(representative_year_weather):
    weather = _with_temps(representative_year_weather, low=-18.4, high=44.2)
    t_min, t_max = design_cell_temperatures(weather)
    assert t_min == -24  # floor(-18.4 - 5)
    assert t_max == 75   # ceil(44.2 + 30)


def test_a_cold_site_gets_shorter_strings_that_stay_below_the_inverter_maximum(
    representative_year_weather, sample_panel, sample_inverter
):
    # Techo MPPT igual a la tensión máxima: la que limita el string es la Voc en frío.
    # (520 V: 10 paneles a -10 °C, 9 a -35 °C con el panel de prueba).
    sample_inverter = sample_inverter.model_copy(update={"vdc_max_v": 520.0, "mppt_high_v": 520.0})
    mild = compute_string_limits(sample_panel, sample_inverter)
    cold_weather = _with_temps(representative_year_weather, low=-30, high=30)
    sizing = size_system(
        InstallationType.COMMERCIAL_INDUSTRIAL, cold_weather, sample_panel, sample_inverter,
        annual_consumption_kwh=0, target_kwp=20,
    )
    assert sizing.min_cell_temp_c == -35
    longest = max(g.string_configuration.panels_per_string for g in sizing.inverter_groups)
    voc_cold = sample_panel.v_oc_ref + sample_panel.beta_oc * (sizing.min_cell_temp_c - 25)
    assert longest * voc_cold <= sample_inverter.vdc_max_v
    assert compute_string_limits(sample_panel, sample_inverter, -35).max_panels_per_string < mild.max_panels_per_string
    assert any("-35 °C" in note for note in sizing.notes)


def test_manual_minimum_temperature_overrides_the_climate(representative_year_weather, sample_panel, sample_inverter):
    sizing = size_system(
        InstallationType.RESIDENTIAL, representative_year_weather, sample_panel, sample_inverter,
        annual_consumption_kwh=6000, min_cell_temp_c=-20,
    )
    assert sizing.min_cell_temp_c == -20
    assert any("indicada" in note for note in sizing.notes)


def test_compliance_flags_a_string_that_only_fails_at_the_site_minimum(site_rosario, sample_panel, sample_inverter):
    from engine.models import Project
    from engine.sizing.string_config import StringConfiguration

    limits_default = compute_string_limits(sample_panel, sample_inverter)
    n = limits_default.max_panels_per_string  # válido a -10 °C ...
    project = Project(name="Frío", installation_type=InstallationType.RESIDENTIAL, site=site_rosario)
    cfg = StringConfiguration(panels_per_string=n, strings_per_inverter=1, n_panels=n)

    def issues(t_min):
        context = DesignContext(
            project=project, array_kwp=n * sample_panel.stc_power_w / 1000, panel=sample_panel,
            inverter=sample_inverter, string_configuration=cfg, min_cell_temp_c=t_min,
        )
        return {i.code for i in get_regulation_package(project.site.country).check_compliance(context)}

    voc_cold = lambda t: n * (sample_panel.v_oc_ref + sample_panel.beta_oc * (t - 25))
    assert voc_cold(-10) <= sample_inverter.vdc_max_v
    t_fail = next(t for t in range(-10, -80, -1) if voc_cold(t) > sample_inverter.vdc_max_v)
    assert "ar_string_overvoltage" not in issues(-10)
    assert "ar_string_overvoltage" in issues(t_fail)
    assert t_fail >= -60 or pytest.skip("panel de prueba sin margen")
