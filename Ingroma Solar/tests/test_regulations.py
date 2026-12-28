import pytest

from engine.catalog.cabling import CableSpec, ProtectionDevice, ProtectionType
from engine.models import CountryCode, InstallationType, Project, Site
from engine.regulations import DesignContext, get_regulation_package
from engine.sizing.string_config import StringConfiguration


def _sample_project() -> Project:
    site = Site(
        name="Sitio de prueba",
        latitude=-32.9468,
        longitude=-60.6393,
        country=CountryCode.ARGENTINA,
    )
    return Project(
        name="Proyecto de prueba",
        installation_type=InstallationType.RESIDENTIAL,
        site=site,
    )


def _bare_context(array_kwp: float = 5.0) -> DesignContext:
    return DesignContext(project=_sample_project(), array_kwp=array_kwp)


def test_argentina_package_is_registered():
    package = get_regulation_package(CountryCode.ARGENTINA)
    assert package.country == CountryCode.ARGENTINA


def test_check_compliance_with_no_design_data_yields_no_issues():
    package = get_regulation_package(CountryCode.ARGENTINA)
    issues = package.check_compliance(_bare_context())
    assert issues == []


def test_unregistered_country_raises():
    with pytest.raises(ValueError):
        get_regulation_package("XX")  # type: ignore[arg-type]


# --- puesta a tierra ----------------------------------------------------


def test_grounding_flags_undersized_conductor():
    package = get_regulation_package(CountryCode.ARGENTINA)
    context = _bare_context()
    context.dc_cable = CableSpec(name="Cu 25mm2", cross_section_mm2=25, max_current_a=100, max_voltage_v=1000)
    context.grounding_cable = CableSpec(name="Cu 6mm2", cross_section_mm2=6, max_current_a=41, max_voltage_v=1000)

    issues = package.check_compliance(context)
    assert any(issue.code == "ar_grounding_undersized" for issue in issues)


def test_grounding_passes_when_adequate():
    package = get_regulation_package(CountryCode.ARGENTINA)
    context = _bare_context()
    context.dc_cable = CableSpec(name="Cu 25mm2", cross_section_mm2=25, max_current_a=100, max_voltage_v=1000)
    context.grounding_cable = CableSpec(name="Cu 16mm2", cross_section_mm2=16, max_current_a=76, max_voltage_v=1000)

    issues = package.check_compliance(context)
    assert not any(issue.code == "ar_grounding_undersized" for issue in issues)


# --- protección de strings ----------------------------------------------


def test_missing_string_fuse_flagged_when_three_or_more_strings():
    package = get_regulation_package(CountryCode.ARGENTINA)
    context = _bare_context()
    context.string_configuration = StringConfiguration(panels_per_string=8, strings_per_inverter=3, n_panels=24)

    issues = package.check_compliance(context)
    assert any(issue.code == "ar_missing_string_fuse" for issue in issues)


def test_string_fuse_not_required_with_two_strings():
    package = get_regulation_package(CountryCode.ARGENTINA)
    context = _bare_context()
    context.string_configuration = StringConfiguration(panels_per_string=8, strings_per_inverter=2, n_panels=16)

    issues = package.check_compliance(context)
    assert not any(issue.code == "ar_missing_string_fuse" for issue in issues)


def test_string_fuse_present_clears_the_issue():
    package = get_regulation_package(CountryCode.ARGENTINA)
    context = _bare_context()
    context.string_configuration = StringConfiguration(panels_per_string=8, strings_per_inverter=3, n_panels=24)
    context.protections = [
        ProtectionDevice(name="Fusible string", protection_type=ProtectionType.FUSE, rated_current_a=15)
    ]

    issues = package.check_compliance(context)
    assert not any(issue.code == "ar_missing_string_fuse" for issue in issues)


# --- seccionador y DPS ----------------------------------------------------


def test_missing_disconnect_switch_flagged_when_protections_present():
    package = get_regulation_package(CountryCode.ARGENTINA)
    context = _bare_context()
    context.protections = [
        ProtectionDevice(name="Fusible string", protection_type=ProtectionType.FUSE, rated_current_a=15)
    ]

    issues = package.check_compliance(context)
    assert any(issue.code == "ar_missing_disconnect_switch" for issue in issues)


def test_disconnect_switch_present_clears_the_issue():
    package = get_regulation_package(CountryCode.ARGENTINA)
    context = _bare_context()
    context.protections = [
        ProtectionDevice(name="Seccionador", protection_type=ProtectionType.DISCONNECT_SWITCH, rated_current_a=32)
    ]

    issues = package.check_compliance(context)
    assert not any(issue.code == "ar_missing_disconnect_switch" for issue in issues)


def test_surge_protection_recommended_above_threshold():
    package = get_regulation_package(CountryCode.ARGENTINA)
    context = _bare_context(array_kwp=20)
    context.protections = [
        ProtectionDevice(name="Seccionador", protection_type=ProtectionType.DISCONNECT_SWITCH, rated_current_a=32)
    ]

    issues = package.check_compliance(context)
    surge_issues = [issue for issue in issues if issue.code == "ar_missing_surge_protection"]
    assert len(surge_issues) == 1
    assert surge_issues[0].severity == "warning"


def test_surge_protection_not_evaluated_below_threshold():
    package = get_regulation_package(CountryCode.ARGENTINA)
    context = _bare_context(array_kwp=3)
    context.protections = [
        ProtectionDevice(name="Seccionador", protection_type=ProtectionType.DISCONNECT_SWITCH, rated_current_a=32)
    ]

    issues = package.check_compliance(context)
    assert not any(issue.code == "ar_missing_surge_protection" for issue in issues)


# --- techo de potencia (Ley 27.424) ----------------------------------------


def test_distributed_generation_threshold_not_exceeded():
    package = get_regulation_package(CountryCode.ARGENTINA)
    issues = package.check_compliance(_bare_context(array_kwp=50))
    assert not any(issue.code == "ar_exceeds_simplified_regime" for issue in issues)


def test_distributed_generation_threshold_exceeded():
    package = get_regulation_package(CountryCode.ARGENTINA)
    issues = package.check_compliance(_bare_context(array_kwp=500))
    matches = [issue for issue in issues if issue.code == "ar_exceeds_simplified_regime"]
    assert len(matches) == 1
    assert matches[0].severity == "warning"


# --- límites eléctricos del string ------------------------------------------


def _codes(context) -> set[str]:
    return {issue.code for issue in get_regulation_package(CountryCode.ARGENTINA).check_compliance(context)}


def test_valid_string_passes_electrical_checks(sample_panel, sample_inverter):
    from engine.sizing.string_config import (
        compute_string_limits,
        pick_string_configuration,
    )

    limits = compute_string_limits(sample_panel, sample_inverter)
    cfg = pick_string_configuration(limits.max_panels_per_string, limits)
    context = _bare_context()
    context.panel, context.inverter, context.string_configuration = sample_panel, sample_inverter, cfg
    codes = _codes(context)
    assert not codes & {"ar_string_overvoltage", "ar_string_below_mppt", "ar_string_above_mppt"}


def test_too_long_string_is_an_overvoltage_error(sample_panel, sample_inverter):
    context = _bare_context()
    context.panel, context.inverter = sample_panel, sample_inverter
    n = int(sample_inverter.vdc_max_v // sample_panel.v_oc_ref) + 1  # supera Vdc máx. aun a 25 °C
    context.string_configuration = StringConfiguration(panels_per_string=n, strings_per_inverter=1, n_panels=n)
    assert "ar_string_overvoltage" in _codes(context)


def test_too_short_string_is_below_mppt(sample_panel, sample_inverter):
    context = _bare_context()
    high_mppt = sample_inverter.model_copy(update={"mppt_low_v": 300})
    context.panel, context.inverter = sample_panel, high_mppt
    context.string_configuration = StringConfiguration(panels_per_string=2, strings_per_inverter=1, n_panels=2)
    assert "ar_string_below_mppt" in _codes(context)


def test_every_inverter_group_is_checked(sample_panel, sample_inverter):
    context = _bare_context()
    context.panel, context.inverter = sample_panel, sample_inverter
    ok = StringConfiguration(panels_per_string=6, strings_per_inverter=1, n_panels=6)
    many_parallel = StringConfiguration(panels_per_string=6, strings_per_inverter=3, n_panels=18)
    context.string_configuration = ok
    context.string_configurations = [ok, many_parallel]
    codes = _codes(context)
    assert "ar_dc_current_exceeds_inverter" in codes  # 3 x 1,25 x Isc > 20 A
    context.protections = [ProtectionDevice(name="Seccionador", protection_type=ProtectionType.DISCONNECT_SWITCH)]
    assert "ar_missing_string_fuse" in _codes(context)  # el segundo grupo tiene 3 strings en paralelo


# --- caída de tensión ------------------------------------------------


def _electrical_context(panel, inverter, **wiring):
    from engine.electrical.system_design import WiringInputs, design_electrical_system

    cfg = StringConfiguration(8, 1, 8)
    design = design_electrical_system(panel, inverter, [(cfg, 1)], WiringInputs(**wiring))
    context = _bare_context()
    context.electrical = design
    return context


def test_voltage_drop_within_limit_raises_no_issue(sample_panel, sample_inverter):
    context = _electrical_context(sample_panel, sample_inverter)
    assert "ar_voltage_drop_exceeds_limit" not in _codes(context)


def test_voltage_drop_above_limit_is_flagged_for_dc_and_ac(sample_panel, sample_inverter):
    # tendidos tan largos que ni la mayor sección normalizada cumple el 1,5 %
    context = _electrical_context(sample_panel, sample_inverter, dc_length_m=50000.0, ac_length_m=50000.0)
    package = get_regulation_package(CountryCode.ARGENTINA)
    issues = [i for i in package.check_compliance(context) if i.code == "ar_voltage_drop_exceeds_limit"]
    assert {"DC" in i.message for i in issues} == {True, False}
    assert all(i.severity == "warning" and "1,5 %" in i.message for i in issues)


def test_voltage_drop_uses_the_limit_the_user_chose(sample_panel, sample_inverter):
    strict = _electrical_context(sample_panel, sample_inverter, dc_length_m=500.0, dc_max_drop_pct=0.0001)
    assert "ar_voltage_drop_exceeds_limit" in _codes(strict)
    loose = _electrical_context(sample_panel, sample_inverter, dc_length_m=500.0, dc_max_drop_pct=5.0)
    assert "ar_voltage_drop_exceeds_limit" not in _codes(loose)
