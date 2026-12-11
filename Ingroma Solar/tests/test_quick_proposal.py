import datetime as dt

from engine.quick import build_quick_quote
from engine.reports import CompanyProfile
from engine.reports.quick_proposal import QuickProposalData, generate_quick_proposal_html


def _html(weather, **kw):
    quote = build_quick_quote(weather, 6000, 100, **kw)
    data = QuickProposalData(
        company=CompanyProfile(name="Solar Sur", phone="341 555-0000"), quote=quote, offer=quote.recommended,
        client_name="Ana <Pérez>", site_name="Rosario, Santa Fe", issue_date=dt.date(2026, 12, 11),
    )
    return quote, generate_quick_proposal_html(data)


def test_propuesta_incluye_opcion_elegida_comparacion_y_condiciones(representative_year_weather):
    quote, html = _html(representative_year_weather)
    rec = quote.recommended
    assert html.startswith("<!DOCTYPE html>")
    assert "Solar Sur" in html and "341 555-0000" in html
    assert "Ana &lt;Pérez&gt;" in html and "Ana <Pérez>" not in html  # se escapa el texto del usuario
    assert f"{rec.n_panels} paneles solares" in html
    assert "Comparación de opciones" in html and "✔ elegida" in html
    for offer in quote.offers:
        assert offer.name in html
    assert "20261211-0001" in html and "26/12/2026" in html  # válida 15 días
    assert "visita técnica" in html and "<svg" in html


def test_la_propuesta_muestra_las_advertencias_del_calculo(representative_year_weather):
    _, html = _html(representative_year_weather, roof_area_m2=15)
    assert "techo limita" in html
