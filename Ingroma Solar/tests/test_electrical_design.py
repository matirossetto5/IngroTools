"""Cables y protecciones de un diseño concreto (engine.electrical.system_design)."""

import math

import pytest

from engine.catalog.cabling import ProtectionType
from engine.electrical.system_design import (
    AC_AMPACITY_IN_CONDUIT_A,
    WiringInputs,
    design_electrical_system,
)
from engine.electrical.voltage_drop import compute_voltage_drop_percent
from engine.sizing.string_config import StringConfiguration


def _design(panel, inverter, panels=8, strings=1, n_inverters=1, **inputs):
    cfg = StringConfiguration(panels, strings, panels * strings)
    return design_electrical_system(panel, inverter, [(cfg, n_inverters)], WiringInputs(**inputs))


def test_single_phase_ac_respects_ib_in_iz(sample_panel, sample_inverter):
    inverter = sample_inverter.model_copy(update={"vac_nominal_v": 220.0})
    group = _design(sample_panel, inverter).groups[0]
    ib = inverter.pac_max_w / 220.0
    breaker = next(p.device for p in group.protections if p.device.name.startswith("Interruptor termo"))
    assert ib <= breaker.rated_current_a <= group.ac_cable.ampacity_a
    assert group.ac_cable.phases == 1
    assert group.ac_cable.ampacity_a == pytest.approx(
        AC_AMPACITY_IN_CONDUIT_A[2][group.ac_cable.section_mm2] * 0.8
    )
    assert group.ac_cable.voltage_drop_pct <= 1.5


def test_long_dc_run_is_governed_by_voltage_drop(sample_panel, sample_inverter):
    short = _design(sample_panel, sample_inverter, dc_length_m=10).groups[0].dc_cable
    long = _design(sample_panel, sample_inverter, dc_length_m=150).groups[0].dc_cable
    assert short.section_mm2 == 4 and short.governed_by == "sección mínima"
    assert long.section_mm2 > 4 and long.governed_by == "caída de tensión"
    vmp = sample_panel.v_mp_ref * 8
    assert compute_voltage_drop_percent(sample_panel.i_mp_ref, 150, long.section_mm2, vmp) <= 1.5


def test_three_strings_in_parallel_need_string_fuses_rated_for_cold_voc(sample_panel, sample_inverter):
    inverter = sample_inverter.model_copy(update={"idc_max_a": 40.0})
    two = _design(sample_panel, inverter, strings=2).groups[0]
    three = _design(sample_panel, inverter, strings=3).groups[0]
    assert not any(p.device.protection_type == ProtectionType.FUSE for p in two.protections)
    fuse = next(p for p in three.protections if p.device.protection_type == ProtectionType.FUSE)
    assert 1.5 * sample_panel.i_sc_ref <= fuse.device.rated_current_a <= 2.4 * sample_panel.i_sc_ref
    assert fuse.device.rated_voltage_v >= three.string_voc_cold_v
    assert fuse.count == 3 * 2  # un fusible por polo de cada string
    # el cable del string soporta el calibre del fusible
    assert three.dc_cable.ampacity_a >= fuse.device.rated_current_a


def test_colder_site_raises_dc_equipment_voltage(sample_panel, sample_inverter):
    mild = _design(sample_panel, sample_inverter).groups[0]
    cold = design_electrical_system(
        sample_panel, sample_inverter, [(StringConfiguration(8, 1, 8), 1)], min_cell_temp_c=-30
    ).groups[0]
    assert cold.string_voc_cold_v > mild.string_voc_cold_v
    switch = lambda g: next(p.device for p in g.protections if p.device.protection_type == ProtectionType.DISCONNECT_SWITCH)
    assert switch(cold).rated_voltage_v >= cold.string_voc_cold_v > switch(mild).rated_voltage_v


def test_three_phase_inverter_and_grounding(sample_panel, sample_inverter):
    inverter = sample_inverter.model_copy(update={"pac_max_w": 30000.0, "vac_nominal_v": 380.0})
    design = _design(sample_panel, inverter, n_inverters=2, ac_length_m=60)
    ac = design.groups[0].ac_cable
    assert ac.phases == 3 and ac.count == 2
    ib = 30000 / (math.sqrt(3) * 380)
    assert ac.operating_current_a == pytest.approx(ib)
    assert design.pe_section_mm2 >= 6
    assert design.grounding_cable.cross_section_mm2 == design.pe_section_mm2
    assert any("4 polos" in d.name for d in design.protection_devices)


def test_invalid_inputs_are_rejected(sample_panel, sample_inverter):
    with pytest.raises(ValueError):
        _design(sample_panel, sample_inverter, derating=0)
    with pytest.raises(ValueError):
        _design(sample_panel, sample_inverter, ac_length_m=0)


def test_extremely_long_run_does_not_crash_and_reports_the_excess_drop(sample_panel, sample_inverter):
    group = _design(sample_panel, sample_inverter, dc_length_m=50000.0).groups[0]
    assert group.dc_cable.voltage_drop_pct > 1.5  # la regla normativa lo avisa; antes: KeyError
