import pytest

from engine.quick import (
    ARGENTINE_CITIES,
    QuickAssumptions,
    annual_kwh_from_bill,
    build_quick_quote,
    find_city,
)


def test_ciudades_son_validas_y_se_buscan_sin_importar_mayusculas():
    assert len({c.label for c in ARGENTINE_CITIES}) == len(ARGENTINE_CITIES)
    assert find_city("rosario").province == "Santa Fe"
    assert find_city("Rosario, Santa Fe").to_site().timezone == "America/Argentina/Buenos_Aires"
    assert find_city("Atlantis") is None


def test_consumo_anual_desde_una_factura():
    assert annual_kwh_from_bill(620, 61) == pytest.approx(620 / 61 * 365)
    with pytest.raises(ValueError):
        annual_kwh_from_bill(0, 30)


def test_tres_ofertas_ordenadas_y_una_recomendada(representative_year_weather):
    q = build_quick_quote(representative_year_weather, 6000, price_per_kwh=100)
    assert [o.name for o in q.offers] == ["Ahorro básico", "Recomendada", "Máxima producción"]
    kwp = [o.array_kwp for o in q.offers]
    assert kwp == sorted(kwp) and len(set(kwp)) == 3
    assert [o.recommended for o in q.offers] == [False, True, False]
    rec = q.recommended
    assert 0.75 <= rec.coverage <= 0.9
    assert rec.capex_ars == pytest.approx(rec.array_kwp * 1000 * 0.9 * 1450)
    assert rec.annual_saving_ars > 0 and rec.payback_years and 0 < rec.payback_years < 25
    assert rec.saving_over_life_ars > 0


def test_el_techo_limita_la_cantidad_de_paneles(representative_year_weather):
    q = build_quick_quote(representative_year_weather, 12000, 100, roof_area_m2=30)
    max_panels = int(30 * 0.7 // 2.6)
    assert all(o.n_panels <= max_panels for o in q.offers)
    assert any(o.limited_by_roof for o in q.offers) and any("techo" in w for w in q.warnings)
    assert len({o.n_panels for o in q.offers}) == len(q.offers)  # sin ofertas repetidas


def test_techo_demasiado_chico_y_datos_invalidos(representative_year_weather):
    with pytest.raises(ValueError, match="techo"):
        build_quick_quote(representative_year_weather, 6000, 100, roof_area_m2=2)
    with pytest.raises(ValueError):
        build_quick_quote(representative_year_weather, 0, 100)
    with pytest.raises(ValueError):
        build_quick_quote(representative_year_weather, 6000, 0)


def test_los_supuestos_cambian_el_resultado(representative_year_weather):
    base = build_quick_quote(representative_year_weather, 6000, 100).recommended
    caro = build_quick_quote(
        representative_year_weather, 6000, 100, assumptions=QuickAssumptions(cost_per_wp_usd=1.8)
    ).recommended
    assert caro.capex_ars == pytest.approx(base.capex_ars * 2) and caro.payback_years > base.payback_years


def test_mas_paneles_no_mejoran_el_repago_porque_sobra_energia(representative_year_weather):
    q = build_quick_quote(representative_year_weather, 6000, 100)
    paybacks = [o.payback_years for o in q.offers]
    assert paybacks == sorted(paybacks) and paybacks[0] < paybacks[-1]
    ahorro = [o.annual_saving_ars for o in q.offers]
    assert ahorro == sorted(ahorro)  # igual ahorran más en total


def test_consumo_desde_varias_facturas_avisa_si_no_cubren_el_año():
    import datetime as dt

    from engine.consumption.bills import ElectricBill
    from engine.quick import consumption_from_bills

    bimestres = [(1, 2), (3, 4), (5, 6), (7, 8), (9, 10), (11, 12)]
    bills = [
        ElectricBill(period_start=dt.date(2025, a, 1), period_end=dt.date(2025, b, 28 if b == 2 else 30),
                     kwh=600, amount=90000)
        for a, b in bimestres[:3]
    ]
    parcial = consumption_from_bills(bills)
    assert len(parcial.analysis.measured_months) == 6 and any("de los 12 meses" in w for w in parcial.warnings)
    assert parcial.price_per_kwh == pytest.approx(150)
    with pytest.raises(ValueError):
        consumption_from_bills([])
