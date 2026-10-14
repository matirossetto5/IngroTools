import pandas as pd
import pytest

from engine.financial import (
    CapexBreakdown,
    CompensationScheme,
    ElectricityTariff,
    OpexParameters,
    TariffStructure,
    build_debt_service_schedule,
    build_lease_payment_schedule,
    compute_annual_energy_value,
    compute_discounted_payback_years,
    compute_irr,
    compute_lcoe,
    compute_loan_annual_payment,
    compute_npv,
    compute_simple_payback_years,
    evaluate_project_economics,
    monthly_energy_savings,
)

# --- costos -------------------------------------------------------------


def test_capex_breakdown_total_sums_all_fields():
    capex = CapexBreakdown(
        modules=5000, inverters=1500, structure=800, electrical_bos=600,
        installation_labor=1200, engineering=300, other=100,
    )
    assert capex.total == pytest.approx(9500)


def test_capex_breakdown_rejects_negative():
    with pytest.raises(ValueError):
        CapexBreakdown(modules=-100)


def test_opex_annual_cost_includes_escalation_and_insurance():
    opex = OpexParameters(annual_om_cost=100, om_cost_escalation=0.1, insurance_rate_of_capex=0.01)
    year1 = opex.annual_cost(capex_total=10000, year=1)
    year2 = opex.annual_cost(capex_total=10000, year=2)
    assert year1 == pytest.approx(100 + 100)  # om + 1% de 10000
    assert year2 > year1  # el om escala, el seguro es constante sobre el mismo capex


# --- tarifa / valor de energía ------------------------------------------


def test_energy_value_self_consumption_only_ignores_surplus():
    tariff = ElectricityTariff(
        energy_price_per_kwh=100, compensation_scheme=CompensationScheme.SELF_CONSUMPTION_ONLY
    )
    value = compute_annual_energy_value(production_kwh=1000, consumption_kwh=600, tariff=tariff, year=1)
    assert value == pytest.approx(600 * 100)


def test_energy_value_net_metering_compensates_up_to_consumption():
    tariff = ElectricityTariff(
        energy_price_per_kwh=100, compensation_scheme=CompensationScheme.NET_METERING
    )
    # Con autoconsumo parcial, el excedente compensa al precio pleno lo que se compra a la red...
    value = compute_annual_energy_value(
        production_kwh=1000, consumption_kwh=1500, tariff=tariff, year=1, self_consumption_ratio=0.4
    )
    assert value == pytest.approx(1000 * 100)
    # ...pero no más que el consumo: los 400 kWh por encima de los 600 de consumo no se pagan
    # (antes se valorizaban 1000 x 100, inconsistente con la valorización mensual).
    value = compute_annual_energy_value(production_kwh=1000, consumption_kwh=600, tariff=tariff, year=1)
    assert value == pytest.approx(600 * 100)


def test_annual_and_monthly_net_metering_agree():
    """Sin tramos ni cargo fijo, las dos valorizaciones del motor deben coincidir."""
    tariff = ElectricityTariff(energy_price_per_kwh=100, compensation_scheme=CompensationScheme.NET_METERING)
    consumption, production, self_consumed = [50.0] * 12, [80.0] * 12, [30.0] * 12
    imported = [c - s for c, s in zip(consumption, self_consumed, strict=True)]
    exported = [p - s for p, s in zip(production, self_consumed, strict=True)]
    monthly = monthly_energy_savings(
        consumption, imported, exported, TariffStructure(100), CompensationScheme.NET_METERING
    )
    annual = compute_annual_energy_value(
        sum(production), sum(consumption), tariff, year=1, self_consumption_ratio=sum(self_consumed) / sum(production)
    )
    assert annual == pytest.approx(monthly)


def test_inverter_replacement_is_charged_once_and_escalates():
    opex = OpexParameters(
        annual_om_cost=100, om_cost_escalation=0.1, inverter_replacement_year=3, inverter_replacement_cost=1000
    )
    assert opex.annual_cost(0, 2) == pytest.approx(110)
    assert opex.annual_cost(0, 3) == pytest.approx(121 + 1210)
    assert opex.annual_cost(0, 4) == pytest.approx(133.1)
    with pytest.raises(ValueError):
        OpexParameters(annual_om_cost=0, inverter_replacement_year=0)


def test_energy_value_net_billing_pays_surplus_at_export_price():
    tariff = ElectricityTariff(
        energy_price_per_kwh=100,
        export_price_per_kwh=40,
        compensation_scheme=CompensationScheme.NET_BILLING,
    )
    value = compute_annual_energy_value(production_kwh=1000, consumption_kwh=600, tariff=tariff, year=1)
    assert value == pytest.approx(600 * 100 + 400 * 40)


def test_energy_value_applies_tariff_escalation():
    tariff = ElectricityTariff(energy_price_per_kwh=100, annual_escalation=0.1)
    year1 = compute_annual_energy_value(1000, 1000, tariff, year=1)
    year2 = compute_annual_energy_value(1000, 1000, tariff, year=2)
    assert year2 == pytest.approx(year1 * 1.1)


def test_energy_value_respects_explicit_self_consumption_ratio():
    tariff = ElectricityTariff(
        energy_price_per_kwh=100, compensation_scheme=CompensationScheme.SELF_CONSUMPTION_ONLY
    )
    value = compute_annual_energy_value(
        production_kwh=1000, consumption_kwh=5000, tariff=tariff, year=1, self_consumption_ratio=0.5
    )
    assert value == pytest.approx(500 * 100)


# --- financiamiento -----------------------------------------------------


def test_loan_annual_payment_zero_interest_is_linear():
    payment = compute_loan_annual_payment(principal=10000, annual_interest_rate=0, term_years=10)
    assert payment == pytest.approx(1000)


def test_loan_annual_payment_matches_amortization_formula():
    payment = compute_loan_annual_payment(principal=10000, annual_interest_rate=0.08, term_years=5)
    # Verificar que el capital se amortiza exactamente en el plazo dado.
    balance = 10000.0
    for _ in range(5):
        interest = balance * 0.08
        balance = balance + interest - payment
    assert balance == pytest.approx(0.0, abs=0.01)


def test_debt_service_schedule_zero_after_term():
    schedule = build_debt_service_schedule(
        principal=10000, annual_interest_rate=0.05, term_years=5, lifetime_years=10
    )
    assert (schedule.loc[1:5] > 0).all()
    assert (schedule.loc[6:10] == 0).all()


def test_debt_service_schedule_zero_principal_is_zero_schedule():
    schedule = build_debt_service_schedule(
        principal=0, annual_interest_rate=0.05, term_years=5, lifetime_years=10
    )
    assert (schedule == 0).all()


def test_lease_payment_schedule_with_escalation():
    schedule = build_lease_payment_schedule(
        annual_payment=1000, lifetime_years=5, lease_term_years=3, annual_escalation=0.1
    )
    assert schedule.loc[1] == pytest.approx(1000)
    assert schedule.loc[2] == pytest.approx(1100)
    assert schedule.loc[4] == pytest.approx(0)


# --- metricas financieras -------------------------------------------------


def test_npv_of_zero_rate_is_simple_sum():
    assert compute_npv([-100, 50, 60], discount_rate=0) == pytest.approx(10)


def test_npv_decreases_with_discount_rate():
    flows = [-100, 60, 60]
    assert compute_npv(flows, 0.1) < compute_npv(flows, 0.0)


def test_irr_of_simple_investment():
    # -100 hoy, +110 el año que viene -> TIR = 10%
    irr = compute_irr([-100, 110])
    assert irr == pytest.approx(0.10, abs=1e-4)


def test_irr_raises_when_no_sign_change():
    with pytest.raises(ValueError):
        compute_irr([100, 50, 60])


def test_simple_payback_interpolates_within_year():
    # -100 año0, +40/año -> payback entre año 2 y 3: 2 + 20/40 = 2.5
    payback = compute_simple_payback_years([-100, 40, 40, 40, 40])
    assert payback == pytest.approx(2.5)


def test_simple_payback_none_when_never_recovered():
    payback = compute_simple_payback_years([-100, 10, 10])
    assert payback is None


def test_discounted_payback_is_later_than_simple_payback():
    flows = [-100, 40, 40, 40, 40]
    simple = compute_simple_payback_years(flows)
    discounted = compute_discounted_payback_years(flows, discount_rate=0.1)
    assert discounted > simple


def test_lcoe_positive_and_scales_with_capex():
    opex = [10, 10, 10]
    production = [1000, 950, 900]
    low_capex = compute_lcoe(capex=5000, opex_by_year=opex, production_by_year_kwh=production, discount_rate=0.08)
    high_capex = compute_lcoe(capex=10000, opex_by_year=opex, production_by_year_kwh=production, discount_rate=0.08)
    assert low_capex > 0
    assert high_capex > low_capex


def test_lcoe_rejects_mismatched_lengths():
    with pytest.raises(ValueError):
        compute_lcoe(capex=1000, opex_by_year=[10, 10], production_by_year_kwh=[100], discount_rate=0.08)


# --- flujo de caja integral -------------------------------------------


@pytest.fixture
def flat_production_series() -> pd.Series:
    return pd.Series([3000.0] * 10, index=range(1, 11))


def test_evaluate_project_economics_cash_scenario(flat_production_series):
    capex = CapexBreakdown(modules=8000, inverters=2000, installation_labor=1000)
    tariff = ElectricityTariff(energy_price_per_kwh=100, compensation_scheme=CompensationScheme.SELF_CONSUMPTION_ONLY)
    opex = OpexParameters(annual_om_cost=50)

    result = evaluate_project_economics(
        capex=capex,
        production_by_year_kwh=flat_production_series,
        annual_consumption_kwh=3500,
        tariff=tariff,
        opex=opex,
        discount_rate=0.08,
    )
    assert result.cash_flows.loc[0] == pytest.approx(-capex.total)
    assert result.simple_payback_years is not None
    assert result.lcoe_per_kwh > 0


def test_evaluate_project_economics_financed_reduces_upfront_outflow(flat_production_series):
    capex = CapexBreakdown(modules=8000, inverters=2000, installation_labor=1000)
    tariff = ElectricityTariff(energy_price_per_kwh=100, compensation_scheme=CompensationScheme.SELF_CONSUMPTION_ONLY)
    opex = OpexParameters(annual_om_cost=50)

    cash_result = evaluate_project_economics(
        capex, flat_production_series, 3500, tariff, opex, discount_rate=0.08, down_payment_fraction=1.0,
    )
    financed_result = evaluate_project_economics(
        capex, flat_production_series, 3500, tariff, opex, discount_rate=0.08,
        down_payment_fraction=0.2, loan_interest_rate=0.1, loan_term_years=7,
    )
    assert financed_result.cash_flows.loc[0] == pytest.approx(-capex.total * 0.2)
    assert financed_result.cash_flows.loc[0] > cash_result.cash_flows.loc[0]
    # con deuda, los flujos de los primeros años son menores por el servicio de deuda
    assert financed_result.cash_flows.loc[1] < cash_result.cash_flows.loc[1]


def test_evaluate_project_economics_rejects_invalid_down_payment(flat_production_series):
    capex = CapexBreakdown(modules=1000)
    tariff = ElectricityTariff(energy_price_per_kwh=100)
    opex = OpexParameters(annual_om_cost=10)
    with pytest.raises(ValueError):
        evaluate_project_economics(
            capex, flat_production_series, 1000, tariff, opex, discount_rate=0.08,
            down_payment_fraction=1.5,
        )
