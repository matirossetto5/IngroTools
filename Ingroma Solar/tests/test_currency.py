import pandas as pd
import pytest

from engine.financial import (
    CapexBreakdown,
    CompensationScheme,
    CurrencyModel,
    ElectricityTariff,
    OpexParameters,
    evaluate_project_economics,
)

FX0 = 1000.0
PRODUCTION = pd.Series([3000.0] * 12, index=range(1, 13))


def _evaluate(escalation, devaluation, currency="USD", drift=None, fx_capex=FX0):
    """Equipos en USD (CAPEX y O&M pasados a pesos al tipo de cambio inicial), tarifa en pesos."""
    capex = CapexBreakdown(modules=6000 * fx_capex, inverters=1500 * fx_capex, installation_labor=1500 * fx_capex)
    tariff = ElectricityTariff(
        energy_price_per_kwh=300.0, annual_escalation=escalation,
        compensation_scheme=CompensationScheme.SELF_CONSUMPTION_ONLY,
    )
    opex = OpexParameters(
        annual_om_cost=80 * FX0, inverter_replacement_year=8, inverter_replacement_cost=1500 * FX0,
        local_currency_drift=devaluation if drift is None else drift,
    )
    return evaluate_project_economics(
        capex, PRODUCTION, 4000.0, tariff, opex, discount_rate=0.08, self_consumption_ratio=0.9,
        currency=CurrencyModel(currency, FX0, devaluation),
    )


def test_usd_result_is_unchanged_when_devaluation_equals_tariff_escalation():
    results = [_evaluate(rate, rate) for rate in (0.0, 0.1, 0.3)]
    for other in results[1:]:
        assert other.npv == pytest.approx(results[0].npv, rel=1e-9)
        assert other.lcoe_per_kwh == pytest.approx(results[0].lcoe_per_kwh, rel=1e-9)
        assert other.irr == pytest.approx(results[0].irr, rel=1e-9)
        assert other.currency == "USD"


def test_higher_devaluation_than_tariff_escalation_hurts_usd_result():
    assert _evaluate(0.1, 0.3).npv < _evaluate(0.1, 0.1).npv < _evaluate(0.1, 0.0).npv


def test_usd_flows_are_the_peso_flows_divided_by_that_years_exchange_rate():
    usd = _evaluate(0.1, 0.2, "USD")
    ars = _evaluate(0.1, 0.2, "ARS")
    model = CurrencyModel("USD", FX0, 0.2)
    assert usd.cash_flows.loc[0] == pytest.approx(ars.cash_flows.loc[0] / FX0)
    for year in (1, 5, 12):
        assert usd.cash_flows.loc[year] == pytest.approx(ars.cash_flows.loc[year] / model.exchange_rate(year))
    assert ars.currency == "ARS"


def test_pesos_analysis_without_currency_model_matches_the_previous_behaviour():
    capex = CapexBreakdown(modules=8_000_000)
    tariff = ElectricityTariff(energy_price_per_kwh=300.0, compensation_scheme=CompensationScheme.SELF_CONSUMPTION_ONLY)
    plain = evaluate_project_economics(capex, PRODUCTION, 4000.0, tariff, OpexParameters(annual_om_cost=1000), 0.08,
                                       self_consumption_ratio=0.9)
    ars = evaluate_project_economics(capex, PRODUCTION, 4000.0, tariff, OpexParameters(annual_om_cost=1000), 0.08,
                                     self_consumption_ratio=0.9, currency=CurrencyModel("ARS", 1450.0, 0.3))
    pd.testing.assert_series_equal(plain.cash_flows, ars.cash_flows)
    assert plain.npv == ars.npv and plain.currency == "ARS"


def test_dollarised_costs_grow_in_pesos_with_devaluation():
    opex = OpexParameters(annual_om_cost=100.0, local_currency_drift=0.5)
    assert opex.annual_cost(0.0, 1) == pytest.approx(100.0)
    assert opex.annual_cost(0.0, 3) == pytest.approx(100.0 * 1.5**2)


def test_currency_model_validates_inputs():
    with pytest.raises(ValueError):
        CurrencyModel("EUR")
    with pytest.raises(ValueError):
        CurrencyModel("USD", 0.0)
    with pytest.raises(ValueError):
        CurrencyModel("USD", 1000.0, -1.0)
    assert CurrencyModel("USD", 1000.0, 0.5).exchange_rate(0) == 1000.0
    assert CurrencyModel("USD", 1000.0, 0.5).exchange_rate(3) == pytest.approx(2250.0)
