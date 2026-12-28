import pandas as pd
import pytest

from engine.catalog import Battery
from engine.consumption import (
    ElectricBill,
    analyze_load_curve,
    build_load_series,
    estimate_tariff_from_bills,
    parse_load_curve_csv,
)
from engine.financial import (
    CompensationScheme,
    TariffStructure,
    make_monthly_value_fn,
    monthly_energy_savings,
)
from engine.models import InstallationType
from engine.simulation import LossParameters, simulate_battery_dispatch, simulate_system
from engine.sizing import UtilityLayoutParams, size_residential_on_grid, size_system

TZ = "America/Argentina/Buenos_Aires"


# --- multi-inversor -------------------------------------------------------


def test_residential_splits_big_array_across_inverters(representative_year_weather, sample_panel, sample_inverter):
    res = size_residential_on_grid(30000, representative_year_weather, sample_panel, sample_inverter, 0.9)
    assert res.n_inverters > 1
    assert res.dc_ac_ratio <= 1.45
    assert res.n_panels == res.string_configuration.n_panels * res.n_inverters


def test_residential_small_array_keeps_single_inverter(representative_year_weather, sample_panel, sample_inverter):
    res = size_residential_on_grid(3000, representative_year_weather, sample_panel, sample_inverter, 0.8)
    assert res.n_inverters == 1


@pytest.mark.parametrize(
    "kind",
    [InstallationType.RESIDENTIAL, InstallationType.COMMERCIAL_INDUSTRIAL, InstallationType.UTILITY_SCALE,
     InstallationType.OFF_GRID, InstallationType.HYBRID],
)
def test_size_and_simulate_every_installation_type(
    kind, representative_year_weather, sample_panel, sample_inverter, sample_battery
):
    sizing = size_system(
        kind, representative_year_weather, sample_panel, sample_inverter, annual_consumption_kwh=8000,
        target_coverage=0.8, target_kwp=500.0 if kind == InstallationType.UTILITY_SCALE else None,
        battery=sample_battery, autonomy_hours=12, autonomy_days=1, utility=UtilityLayoutParams(),
    )
    assert sizing.n_panels > 0 and sizing.n_inverters >= 1
    assert sizing.estimated_annual_production_kwh > 0
    if kind in (InstallationType.OFF_GRID, InstallationType.HYBRID):
        assert sizing.n_batteries >= 1
    if kind == InstallationType.UTILITY_SCALE:
        assert sizing.layout is not None and sizing.tracker_gain > 1
    sim = simulate_system(representative_year_weather, sizing, sample_panel, sample_inverter, LossParameters())
    assert sim.n_panels == sizing.n_panels
    assert sim.timeseries["ac_power_w"].sum() > 0


def test_off_grid_and_hybrid_require_battery(representative_year_weather, sample_panel, sample_inverter):
    with pytest.raises(ValueError):
        size_system(InstallationType.OFF_GRID, representative_year_weather, sample_panel, sample_inverter, 4000)
    with pytest.raises(ValueError):
        size_system(InstallationType.HYBRID, representative_year_weather, sample_panel, sample_inverter, 4000)
    with pytest.raises(ValueError):
        size_system(InstallationType.UTILITY_SCALE, representative_year_weather, sample_panel, sample_inverter, 4000)


# --- batería ------------------------------------------------------------------


def test_battery_dispatch_conserves_energy_and_raises_self_consumption(representative_year_weather):
    index = representative_year_weather.data.index
    production = representative_year_weather.data["ghi"] / 1000.0 * 3
    load = build_load_series([production.sum() / 12] * 12, index, TZ)
    battery = Battery(name="b", nominal_capacity_kwh=10, nominal_voltage_v=48, max_dod=0.9,
                      max_charge_power_kw=5, max_discharge_power_kw=5)
    no_battery = (production.clip(upper=load)).sum()
    balance = simulate_battery_dispatch(production, load, battery, 2, TZ)
    assert balance.self_consumed_kwh > no_battery
    assert balance.self_consumed_kwh <= balance.consumption_kwh + 1e-6
    assert balance.self_consumed_kwh + balance.imported_kwh == pytest.approx(balance.consumption_kwh)
    # lo que se pierde al cargar y descargar no se aprovecha ni se inyecta: va aparte
    assert balance.battery_losses_kwh > 0
    assert balance.self_consumed_kwh + balance.exported_kwh + balance.battery_losses_kwh == pytest.approx(
        balance.production_kwh)
    assert balance.battery_losses_kwh == pytest.approx(
        balance.battery_discharged_kwh * (1 / battery.round_trip_efficiency - 1), rel=0.01)
    with pytest.raises(ValueError):
        simulate_battery_dispatch(production, load, battery, 0, TZ)


# --- tarifa --------------------------------------------------------------------


def test_tariff_structure_tiers_fixed_and_taxes():
    t = TariffStructure(100, fixed_charge_per_month=1000, tier1_limit_kwh_per_month=200, tier2_price_per_kwh=150,
                        tax_rate=0.21)
    assert t.monthly_bill(100) == pytest.approx((10_000 + 1000) * 1.21)
    assert t.monthly_bill(300) == pytest.approx((20_000 + 15_000 + 1000) * 1.21)
    assert t.monthly_bill(250) - t.monthly_bill(249) == pytest.approx(150 * 1.21)
    with pytest.raises(ValueError):
        TariffStructure(100, tier1_limit_kwh_per_month=200)


def test_savings_ignore_fixed_charge_and_top_tier_first():
    t = TariffStructure(100, fixed_charge_per_month=5000, tier1_limit_kwh_per_month=200, tier2_price_per_kwh=200)
    cons = [300.0] * 12
    imported = [200.0] * 12  # el sistema se lleva los 100 kWh del tramo caro
    savings = monthly_energy_savings(cons, imported, [0.0] * 12, t, CompensationScheme.SELF_CONSUMPTION_ONLY)
    assert savings == pytest.approx(12 * 100 * 200)


def test_net_metering_carries_credit_between_months_and_net_billing_pays_export_price():
    t = TariffStructure(100)
    cons = [100.0, 100.0] + [100.0] * 10
    imported = [0.0, 100.0] + [100.0] * 10
    exported = [150.0, 0.0] + [0.0] * 10  # crédito de 150 en el mes 1 cubre 100 del mes 2
    nm = monthly_energy_savings(cons, imported, exported, t, CompensationScheme.NET_METERING)
    assert nm == pytest.approx(250 * 100)  # 100 propios del mes 1 + 150 de crédito
    nb = monthly_energy_savings(cons, imported, exported, t, CompensationScheme.NET_BILLING, 40)
    assert nb == pytest.approx(100 * 100 + 150 * 40)


def test_monthly_value_fn_degrades_with_production_and_escalates_prices():
    monthly = pd.DataFrame({"production": [100.0] * 12, "consumption": [200.0] * 12, "self_consumed": [100.0] * 12,
                            "exported": [0.0] * 12})
    fn = make_monthly_value_fn(monthly, TariffStructure(100), CompensationScheme.SELF_CONSUMPTION_ONLY,
                               annual_escalation=0.1)
    assert fn(1, 1200.0) == pytest.approx(120_000)
    assert fn(2, 1200.0) == pytest.approx(132_000)
    assert fn(1, 600.0) == pytest.approx(60_000)


def test_monthly_value_fn_does_not_sell_battery_losses():
    monthly = pd.DataFrame({"production": [100.0] * 12, "consumption": [60.0] * 12, "self_consumed": [60.0] * 12,
                            "exported": [30.0] * 12})  # 10 kWh por mes se pierden en la batería
    fn = make_monthly_value_fn(monthly, TariffStructure(100), CompensationScheme.NET_BILLING, export_price_per_kwh=50)
    assert fn(1, 1200.0) == pytest.approx(12 * (60 * 100 + 30 * 50))


def test_estimate_tariff_separates_fixed_and_variable():
    bills = []
    for i, kwh in enumerate([200, 350, 500, 650, 300, 420]):
        start = pd.Timestamp(2025, 1, 1) + pd.Timedelta(days=60 * i)
        end = start + pd.Timedelta(days=59)
        bills.append(ElectricBill(period_start=start.date(), period_end=end.date(), kwh=kwh,
                                  amount=3000 + 150 * kwh))
    est = estimate_tariff_from_bills(bills)
    assert est.price_per_kwh == pytest.approx(150, rel=0.01)
    assert est.fixed_charge_per_month == pytest.approx(1500, rel=0.02)


def test_estimate_tariff_fallbacks():
    assert estimate_tariff_from_bills([ElectricBill(period_start="2025-01-01", period_end="2025-01-31", kwh=100)]) is None
    one = ElectricBill(period_start="2025-01-01", period_end="2025-01-31", kwh=100, amount=15000)
    est = estimate_tariff_from_bills([one])
    assert est.fixed_charge_per_month == 0 and est.price_per_kwh == 150


# --- curva medida ----------------------------------------------------------------


def _curve_csv(days=30, month="01"):
    lines = ["fecha_hora;kw"]
    for d in range(1, days + 1):
        for h in range(24):
            for m in (0, 30):
                kw = 1.0 if 18 <= h <= 22 else 0.2
                lines.append(f"{d:02d}/{month}/2025 {h:02d}:{m:02d};{str(kw).replace('.', ',')}")
    return "\n".join(lines)


def test_parse_power_curve_converts_to_energy():
    series, errors = parse_load_curve_csv(_curve_csv(2))
    assert errors == []
    assert series.iloc[0] == pytest.approx(0.1)  # 0,2 kW durante 30 min
    assert series.sum() == pytest.approx(2 * (5 * 1.0 + 19 * 0.2))


def test_curve_analysis_profile_and_missing_months():
    series, _ = parse_load_curve_csv(_curve_csv(30))
    analysis = analyze_load_curve(series)
    assert analysis.measured_months == [1]
    assert len(analysis.missing_months) == 11
    assert analysis.profile_12x24[0][20] == pytest.approx(1.0)
    assert analysis.profile_12x24[0][3] == pytest.approx(0.2)
    assert analysis.monthly_kwh[0] == pytest.approx(31 * (5 + 19 * 0.2))
    assert analysis.peak_kw == pytest.approx(1.0)
    assert any("Sin datos suficientes" in w for w in analysis.warnings)


def test_curve_errors_and_missing_columns():
    assert parse_load_curve_csv("a;b\n1;2\n")[1]
    series, errors = parse_load_curve_csv("fecha_hora;kwh\nmal;1\n01/01/2025 00:00;2\n")
    assert len(series) == 1 and len(errors) == 1


def test_load_curve_reads_three_decimals_as_decimals():
    """Un medidor con tres decimales escribe «1,234 kW»; en una factura eso serían miles."""
    for value, expected in (("1,234", 1.234), ("1.234", 1.234), ("0,042", 0.042), ("1.234,5", 1234.5), ("12", 12.0)):
        series, errors = parse_load_curve_csv(f"fecha_hora;kwh\n01/01/2025 00:00;{value}\n01/01/2025 01:00;{value}\n")
        assert not errors and series.tolist() == [expected, expected]


def test_load_series_uses_measured_profile(representative_year_weather):
    index = representative_year_weather.data.index
    profile = [[0.0] * 21 + [1.0, 0.0, 0.0] for _ in range(12)]  # todo el consumo a las 21 h locales
    load = build_load_series([310.0] * 12, index, TZ, profile_12x24=profile)
    hours = load.index.tz_convert(TZ).hour
    assert load[hours != 21].sum() == pytest.approx(0)
    assert load.sum() == pytest.approx(3720)
    with pytest.raises(ValueError):
        build_load_series([1.0] * 12, index, TZ, profile_12x24=[[1.0] * 24])


# --- seguidores y orientación -------------------------------------------------


def _utility(kind, weather, panel, inverter):
    from engine.catalog.structure import MountingType

    mounting = {"fixed": MountingType.GROUND_FIXED, "1axis": MountingType.TRACKER_1AXIS,
                "2axis": MountingType.TRACKER_2AXIS}[kind]
    sizing = size_system(
        InstallationType.UTILITY_SCALE, weather, panel, inverter, annual_consumption_kwh=0, target_kwp=100.0,
        utility=UtilityLayoutParams(mounting_type=mounting),
    )
    return sizing, simulate_system(weather, sizing, panel, inverter, LossParameters())


def test_trackers_are_simulated_with_their_geometry(representative_year_weather, sample_panel, sample_inverter):
    from engine.simulation import summarize_annual_production

    results = {k: _utility(k, representative_year_weather, sample_panel, sample_inverter) for k in ("fixed", "1axis", "2axis")}
    energy = {k: summarize_annual_production(sim).total_ac_energy_kwh for k, (_, sim) in results.items()}
    assert energy["fixed"] < energy["1axis"] < energy["2axis"]
    for kind, (sizing, sim) in results.items():
        summary = summarize_annual_production(sim)
        # Antes la ganancia del seguidor se multiplicaba después del inversor: el PR
        # quedaba inflado (~0,95) y la potencia AC superaba la nominal del inversor.
        assert 0.6 < summary.performance_ratio < 0.9, kind
        peak_per_inverter = sim.timeseries["ac_power_w"].max() / sizing.n_inverters
        assert peak_per_inverter <= sample_inverter.pac_max_w + 1e-6, kind
    assert results["fixed"][0].tracker_gain == 1.0
    assert results["2axis"][0].tracker_gain > results["1axis"][0].tracker_gain > 1.0
    assert "Seguidor" in results["1axis"][0].orientation_label


def test_two_axis_tracker_points_at_the_sun(representative_year_weather):
    from engine.catalog.structure import MountingType
    from engine.climate.plane_of_array import plane_of_array_irradiance

    poa = plane_of_array_irradiance(representative_year_weather, 0, 0, MountingType.TRACKER_2AXIS)
    sunny = representative_year_weather.data["dni"] > 50
    assert poa.loc[sunny, "aoi"].abs().max() < 1e-3  # grados


def test_fixed_orientation_is_respected_and_reported(representative_year_weather, sample_panel, sample_inverter):
    optimal = size_system(InstallationType.RESIDENTIAL, representative_year_weather, sample_panel, sample_inverter, 6000)
    east = size_system(
        InstallationType.RESIDENTIAL, representative_year_weather, sample_panel, sample_inverter, 6000,
        tilt_deg=20, azimuth_deg=90,
    )
    assert (east.tilt_deg, east.azimuth_deg) == (20, 90)
    assert east.specific_yield_kwh_per_kwp < optimal.specific_yield_kwh_per_kwp
    # Peor orientación -> más paneles para la misma cobertura.
    assert east.n_panels >= optimal.n_panels
    assert any("Orientación fija" in note for note in east.notes)


def test_off_grid_tilts_for_the_worst_month(representative_year_weather, sample_panel, sample_inverter, sample_battery):
    from engine.climate.optimal_angle import find_optimal_tilt_azimuth
    from engine.sizing import estimate_monthly_specific_yield_kwh_per_kwp_day

    sizing = size_system(
        InstallationType.OFF_GRID, representative_year_weather, sample_panel, sample_inverter, 3650,
        battery=sample_battery, autonomy_days=1,
    )
    annual_opt = find_optimal_tilt_azimuth(representative_year_weather)
    assert sizing.tilt_deg > annual_opt.tilt_deg  # hemisferio sur: invierno -> más inclinado
    def worst_at(tilt, az):
        return estimate_monthly_specific_yield_kwh_per_kwp_day(representative_year_weather, tilt, az).min()

    assert worst_at(sizing.tilt_deg, sizing.azimuth_deg) > worst_at(annual_opt.tilt_deg, annual_opt.azimuth_deg)


def test_commercial_split_never_leaves_an_inverter_below_a_string(representative_year_weather, sample_panel, sample_inverter):
    from engine.sizing import compute_string_limits

    limits = compute_string_limits(sample_panel, sample_inverter)
    for kwp in (3.0, 7.5, 11.0, 23.3, 41.0):
        sizing = size_system(
            InstallationType.COMMERCIAL_INDUSTRIAL, representative_year_weather, sample_panel, sample_inverter,
            annual_consumption_kwh=0, target_kwp=kwp, max_dc_ac_ratio=1.3,
        )
        for group in sizing.inverter_groups:
            cfg = group.string_configuration
            assert limits.min_panels_per_string <= cfg.panels_per_string <= limits.max_panels_per_string
            dc_ac = cfg.n_panels * sample_panel.stc_power_w / sample_inverter.pac_max_w
            assert dc_ac <= 1.3 + 1e-9 or cfg.panels_per_string == limits.min_panels_per_string
        # No se pasa del objetivo por más de un string por inversor.
        assert sizing.array_kwp <= kwp + sizing.n_inverters * limits.max_panels_per_string * sample_panel.stc_power_w / 1000


def test_utility_warns_when_the_table_cannot_hold_its_panels(representative_year_weather, sample_panel, sample_inverter):
    tight = UtilityLayoutParams(panels_per_table=28, table_length_m=14.0, table_width_m=2.3)
    sizing = size_system(
        InstallationType.UTILITY_SCALE, representative_year_weather, sample_panel, sample_inverter, 0,
        target_kwp=200.0, utility=tight,
    )
    assert any("no alcanza" in note for note in sizing.notes)
    default = size_system(
        InstallationType.UTILITY_SCALE, representative_year_weather, sample_panel, sample_inverter, 0,
        target_kwp=200.0, utility=UtilityLayoutParams(),
    )
    assert not any("no alcanza" in note for note in default.notes)
