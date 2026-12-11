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


def test_la_generacion_mensual_suma_el_total_y_el_verano_genera_mas(representative_year_weather):
    from engine.quick import monthly_production_shares

    shares = monthly_production_shares(representative_year_weather, 30, 0)
    assert sum(shares) == pytest.approx(1) and shares[0] > shares[5]  # enero (verano austral) > junio
    offer = build_quick_quote(representative_year_weather, 6000, 100).recommended
    assert sum(offer.monthly_production_kwh) == pytest.approx(offer.annual_production_kwh)


def test_la_estacionalidad_del_consumo_cambia_el_ahorro(representative_year_weather):
    verano = [1.0 if m in (11, 0, 1, 2) else 0.4 for m in range(12)]  # consume más cuando más genera
    invierno = [1.0 if m in (4, 5, 6, 7) else 0.4 for m in range(12)]  # consume más cuando menos genera
    parejo = build_quick_quote(representative_year_weather, 6000, 100).recommended
    a_favor = build_quick_quote(representative_year_weather, 6000, 100, monthly_consumption_kwh=verano)
    en_contra = build_quick_quote(representative_year_weather, 6000, 100, monthly_consumption_kwh=invierno)
    assert a_favor.seasonal and not build_quick_quote(representative_year_weather, 6000, 100).seasonal
    assert sum(a_favor.monthly_consumption_kwh) == pytest.approx(6000)  # el total anual manda
    # Consumir cuando hay sol nunca perjudica; consumir cuando hay poco sol baja el ahorro.
    assert a_favor.recommended.annual_saving_ars >= parejo.annual_saving_ars - 1
    assert parejo.annual_saving_ars > en_contra.recommended.annual_saving_ars
    assert a_favor.recommended.payback_years < en_contra.recommended.payback_years


def test_consumo_mensual_invalido(representative_year_weather):
    with pytest.raises(ValueError, match="12 valores"):
        build_quick_quote(representative_year_weather, 6000, 100, monthly_consumption_kwh=[1] * 11)
    with pytest.raises(ValueError, match="cero"):
        build_quick_quote(representative_year_weather, 6000, 100, monthly_consumption_kwh=[0] * 12)


def test_solo_con_suficientes_meses_de_facturas_se_usa_la_estacionalidad():
    import datetime as dt

    from engine.consumption.bills import ElectricBill
    from engine.quick import consumption_from_bills

    def mensual(mes, kwh):
        ultimo = (dt.date(2025, mes % 12 + 1, 1) - dt.timedelta(days=1)) if mes < 12 else dt.date(2025, 12, 31)
        return ElectricBill(period_start=dt.date(2025, mes, 1), period_end=ultimo, kwh=kwh, amount=kwh * 100)

    pocas = consumption_from_bills([mensual(m, 300) for m in range(1, 7)])
    assert pocas.monthly_kwh is None and any("se aprovecha cómo varía" in w for w in pocas.warnings)
    completo = consumption_from_bills([mensual(m, 300 + m * 10) for m in range(1, 13)])
    assert completo.monthly_kwh is not None and completo.monthly_kwh[11] > completo.monthly_kwh[0]
    assert not completo.warnings


@pytest.mark.parametrize(
    ("anual", "precio", "esperado"),
    [
        (5400, 100, []),  # 450 kWh/mes a $100: normal
        (300, 100, ["muy bajo"]),  # 25 kWh/mes
        (36000, 100, ["muy alto"]),  # 3.000 kWh/mes
        (5400, 1, ["precio del kWh"]),  # ~US$ 0,0007: casi seguro un error de tipeo
        (5400, 10000, ["precio del kWh"]),  # ~US$ 6,9
    ],
)
def test_avisos_de_datos_poco_creibles(anual, precio, esperado):
    from engine.quick.quote import plausibility_warnings

    avisos = plausibility_warnings(anual, precio, usd_rate=1450)
    assert len(avisos) == len(esperado)
    assert all(texto in aviso for texto, aviso in zip(esperado, avisos, strict=True))


def test_el_presupuesto_incluye_los_avisos_de_plausibilidad(representative_year_weather):
    quote = build_quick_quote(representative_year_weather, annual_consumption_kwh=300, price_per_kwh=100)
    assert any("muy bajo" in w for w in quote.internal_warnings) and not any("muy bajo" in w for w in quote.warnings)
