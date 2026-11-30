"""Recomendación de panel e inversor según la guía del paso Catálogo."""

import pandas as pd
import pytest

from engine.catalog.browse import inverter_table, panel_table
from engine.catalog.catalog import ComponentCatalog
from engine.catalog.recommend import (
    DC_AC_MAX,
    DC_AC_MIN,
    GRID_SINGLE,
    GRID_THREE,
    HOT_SITE_MIN_GAMMA,
    MIN_PANEL_EFFICIENCY_PCT,
    RecommendationCriteria,
    inverter_criteria_text,
    recommend_inverters,
    recommend_panels,
)
from engine.models.enums import InstallationType


@pytest.fixture(scope="module")
def tables():
    catalog = ComponentCatalog()
    return panel_table(catalog.panels), inverter_table(catalog.inverters)


def test_inverters_respect_dc_ac_ratio_and_grid(tables):
    _, inverters = tables
    criteria = RecommendationCriteria(target_kwp=2.75, grid=GRID_SINGLE)
    rec = recommend_inverters(inverters, criteria)
    assert len(rec) > 0
    assert rec["dc_ac"].between(DC_AC_MIN - 1e-9, DC_AC_MAX + 1e-9).all()
    assert (pd.to_numeric(rec["vac_v"]) < 300).all()
    assert (rec["inverter_type"] != "Microinversor").all()
    # menos inversores primero
    assert list(rec["units"]) == sorted(rec["units"])
    assert "DC/AC" in rec.iloc[0]["reason"]


def test_large_plant_uses_three_phase_and_several_inverters_if_needed(tables):
    _, inverters = tables
    criteria = RecommendationCriteria(
        target_kwp=2000, grid=GRID_THREE, installation_type=InstallationType.UTILITY_SCALE
    )
    rec = recommend_inverters(inverters, criteria)
    assert len(rec) > 0
    assert (pd.to_numeric(rec["vac_v"]) >= 300).all()
    total_ac = rec["units"] * pd.to_numeric(rec["pac_w"]) / 1000
    assert ((2000 / total_ac) <= DC_AC_MAX + 1e-9).all()


def test_battery_systems_need_hybrid_inverter(tables):
    _, inverters = tables
    rec = recommend_inverters(inverters, RecommendationCriteria(target_kwp=5, installation_type=InstallationType.HYBRID))
    assert (rec["inverter_type"] == "Híbrido").all()
    assert any("batería" in line for line in inverter_criteria_text(
        RecommendationCriteria(installation_type=InstallationType.OFF_GRID), None))


def test_panels_filter_power_efficiency_and_heat(tables):
    panels, _ = tables
    rec = recommend_panels(panels, RecommendationCriteria(max_air_temp_c=40))
    assert len(rec) > 0
    assert pd.to_numeric(rec["stc_power_w"]).between(350, 650).all()
    assert (pd.to_numeric(rec["efficiency_pct"]) >= MIN_PANEL_EFFICIENCY_PCT).all()
    assert (pd.to_numeric(rec["gamma_pmp"]) >= HOT_SITE_MIN_GAMMA).all()
    eff = pd.to_numeric(rec["efficiency_pct"]).tolist()
    assert eff == sorted(eff, reverse=True)


def test_panel_and_inverter_recommendations_are_string_compatible(tables):
    panels, inverters = tables
    criteria = RecommendationCriteria(target_kwp=2.75, grid=GRID_SINGLE)
    inverter = recommend_inverters(inverters, criteria).iloc[0].to_dict()
    rec_panels = recommend_panels(panels, criteria, inverter)
    assert len(rec_panels) > 0
    assert "strings de" in rec_panels.iloc[0]["reason"]
    panel = rec_panels.iloc[0].to_dict()
    rec_inverters = recommend_inverters(inverters, criteria, panel)
    assert inverter["name"] in set(rec_inverters["name"])


def test_without_target_power_no_dc_ac_filter(tables):
    _, inverters = tables
    rec = recommend_inverters(inverters, RecommendationCriteria())
    assert rec["dc_ac"].isna().all()
    assert len(rec) > 1000
