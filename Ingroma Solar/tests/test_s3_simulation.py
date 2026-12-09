"""Fase S3: consumo en espera del inversor, cableado desde los cables
calculados, vida/reemplazo de baterías y ganancia bifacial."""

import pandas as pd
import pytest

from engine.catalog.battery import BatteryChemistry
from engine.climate.weather import infer_step_hours
from engine.electrical.system_design import design_electrical_system
from engine.financial.costs import OpexParameters
from engine.models import InstallationType
from engine.reports.summaries import loss_rows
from engine.simulation import (
    battery_life_years,
    battery_replacement_years,
    simulate_battery_dispatch,
)
from engine.simulation.bifacial import BifacialParameters
from engine.simulation.cell_temperature import ThermalMounting
from engine.simulation.hourly_simulation import inverter_standby_power_w
from engine.simulation.losses import LossParameters
from engine.simulation.performance import summarize_annual_production
from engine.simulation.system_simulation import bifacial_parameters, simulate_system
from engine.sizing import size_system
from engine.sizing.string_config import StringConfiguration

TZ = "America/Argentina/Buenos_Aires"


# --- consumo en espera -------------------------------------------------------

def test_standby_only_below_start_threshold(sample_inverter):
    idx = pd.date_range("2024-01-01", periods=3, freq="h", tz=TZ)
    dc = pd.Series([0.0, 20.0, 3000.0], index=idx)  # Pso = 15 W por inversor
    standby = inverter_standby_power_w(dc, sample_inverter, n_inverters=2)
    # 20 W en total = 10 W por inversor < 15 W: en espera.
    assert standby.tolist() == [2.0, 2.0, 0.0]


@pytest.fixture
def _sized(representative_year_weather, sample_panel, sample_inverter):
    inverter = sample_inverter
    sizing = size_system(InstallationType.RESIDENTIAL, representative_year_weather, sample_panel, inverter, 6000)
    return sizing, inverter


def test_annual_energy_is_net_of_standby(representative_year_weather, sample_panel, _sized):
    sizing, inverter = _sized
    result = simulate_system(representative_year_weather, sizing, sample_panel, inverter)
    summary = summarize_annual_production(result)
    step = infer_step_hours(result.timeseries.index)
    gross = result.timeseries["ac_power_w"].sum() * step / 1000.0
    # Pnt = 1 W, ~la mitad de las horas del año de noche.
    assert 3 < summary.inverter_standby_kwh < 6
    assert summary.total_ac_energy_kwh == pytest.approx(gross - summary.inverter_standby_kwh)
    rows = loss_rows(LossParameters(), summary)
    assert any(r[0] == "Consumo nocturno de los inversores" for r in rows)


# --- cableado desde los cables calculados -----------------------------------

def test_wiring_loss_fractions_follow_cable_voltage_drop(sample_panel, sample_inverter):
    cfg = StringConfiguration(panels_per_string=8, strings_per_inverter=2, n_panels=16)
    design = design_electrical_system(sample_panel, sample_inverter, [(cfg, 1)])
    dc, ac = design.wiring_loss_fractions()
    group = design.groups[0]
    assert dc == pytest.approx(group.dc_cable.voltage_drop_pct / 100)
    assert ac == pytest.approx(group.ac_cable.voltage_drop_pct / 100)
    assert 0 < dc < 0.05 and 0 < ac < 0.05


def test_loss_rows_note_cable_origin(representative_year_weather, sample_panel, _sized):
    sizing, inverter = _sized
    summary = summarize_annual_production(simulate_system(representative_year_weather, sizing, sample_panel, inverter))
    rows = {r[0]: r[2] for r in loss_rows(LossParameters(), summary, wiring_from_cables=True)}
    assert "cables calculados" in rows["Cableado DC"]
    assert "cables calculados" in rows["Cableado AC"]


# --- vida y reemplazo de baterías -------------------------------------------

def test_dispatch_reports_discharged_energy(sample_battery):
    idx = pd.date_range("2024-01-01", periods=24, freq="h", tz=TZ)
    production = pd.Series([0.0] * 8 + [3.0] * 8 + [0.0] * 8, index=idx)
    load = pd.Series([0.5] * 24, index=idx)
    balance = simulate_battery_dispatch(production, load, sample_battery, 1, TZ)
    assert balance.battery_discharged_kwh > 0


def test_battery_life_is_limited_by_cycles_or_calendar(sample_battery):
    usable = sample_battery.usable_capacity_kwh
    lfp = sample_battery.model_copy(update={"chemistry": BatteryChemistry.LFP, "cycle_life": None})
    # Un ciclo diario: 6000 ciclos / 365 = 16 años, pero la vida calendario LFP es 15.
    assert battery_life_years(lfp, 1, usable * 365) == pytest.approx(15)
    # Dos ciclos diarios: los ciclos mandan.
    assert battery_life_years(lfp, 1, usable * 730) == pytest.approx(6000 / 730)
    # El dato de la ficha reemplaza al típico.
    datasheet = lfp.model_copy(update={"cycle_life": 3000})
    assert battery_life_years(datasheet, 1, usable * 365) == pytest.approx(3000 / 365)
    # Sin uso solo cuenta el calendario.
    lead = lfp.model_copy(update={"chemistry": BatteryChemistry.LEAD_ACID})
    assert battery_life_years(lead, 1, 0) == 6


def test_battery_replacement_years():
    assert battery_replacement_years(8.2, 25) == (8, 16, 24)
    assert battery_replacement_years(15, 25) == (15,)
    assert battery_replacement_years(30, 25) == ()


def test_opex_includes_battery_replacements():
    opex = OpexParameters(annual_om_cost=100, battery_replacement_years=(10,), battery_replacement_cost=5000)
    assert opex.annual_cost(0, 9) == pytest.approx(100)
    assert opex.annual_cost(0, 10) == pytest.approx(5100)
    with pytest.raises(ValueError):
        OpexParameters(annual_om_cost=0, battery_replacement_years=(0,))


# --- bifaciales --------------------------------------------------------------

def test_design_bifaciality(sample_panel):
    assert sample_panel.design_bifaciality == 0
    bifacial = sample_panel.model_copy(update={"bifacial": True})
    assert bifacial.design_bifaciality == pytest.approx(0.70)
    assert bifacial.model_copy(update={"bifaciality": 0.85}).design_bifaciality == pytest.approx(0.85)


def test_bifacial_parameters_validation():
    with pytest.raises(ValueError):
        BifacialParameters(gcr=1.2)
    assert BifacialParameters(gcr=0.5, collector_width_m=2.0).pitch_m == pytest.approx(4.0)


def test_bifacial_panel_gains_on_open_rack_only(representative_year_weather, sample_panel, _sized):
    sizing, inverter = _sized
    bifacial = sample_panel.model_copy(update={"bifacial": True})
    assert bifacial_parameters(sizing, sample_panel, ThermalMounting.OPEN_RACK) is None
    assert bifacial_parameters(sizing, bifacial, ThermalMounting.ROOF_VENTILATED) is None

    def energy(panel, thermal):
        return summarize_annual_production(
            simulate_system(representative_year_weather, sizing, panel, inverter, thermal_mounting=thermal)
        )

    mono = energy(sample_panel, ThermalMounting.OPEN_RACK)
    bi = energy(bifacial, ThermalMounting.OPEN_RACK)
    roof = energy(bifacial, ThermalMounting.ROOF_VENTILATED)
    mono_roof = energy(sample_panel, ThermalMounting.ROOF_VENTILATED)
    gain = bi.total_ac_energy_kwh / mono.total_ac_energy_kwh - 1
    assert 0.02 < gain < 0.15
    assert 0.02 < bi.bifacial_gain < 0.15
    assert roof.total_ac_energy_kwh == pytest.approx(mono_roof.total_ac_energy_kwh)
    assert roof.bifacial_gain == 0
    rows = loss_rows(LossParameters(), bi)
    assert rows[0][0] == "Ganancia bifacial (cara trasera)"


def test_custom_bifacial_panel_survives_save_and_table(sample_panel, tmp_path):
    from engine.catalog.browse import panel_table
    from engine.catalog.catalog import ComponentCatalog
    from engine.diagrams.datasheet import build_pv_module_datasheet

    panel = sample_panel.model_copy(update={"name": "Bifacial X", "bifacial": True, "bifaciality": 0.8})
    catalog = ComponentCatalog()
    catalog.panels.add_custom(panel)
    catalog.save_custom_to(tmp_path)
    reloaded = ComponentCatalog()
    reloaded.load_custom_from(tmp_path)
    assert reloaded.panels.get("Bifacial X").bifaciality == pytest.approx(0.8)
    table = panel_table(reloaded.panels)
    assert table.loc[table["name"] == "Bifacial X", "bifaciality"].iloc[0] == pytest.approx(0.8)
    assert "Bifacialidad" in str(build_pv_module_datasheet(panel))
