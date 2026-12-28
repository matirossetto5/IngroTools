"""La memoria técnica sale por el motor común (PDF/Word/txt) con los mismos datos que el HTML."""

import numpy as np
import pandas as pd
import pytest

pytest.importorskip("matplotlib")

from engine.financial import (  # noqa: E402
    CapexBreakdown,
    CompensationScheme,
    ElectricityTariff,
    OpexParameters,
    evaluate_project_economics,
)
from engine.models import InstallationType, Project  # noqa: E402
from engine.regulations.base import ComplianceIssue  # noqa: E402
from engine.reports import BOMItem, CompanyProfile, TechnicalReportData  # noqa: E402
from engine.reports.technical_common import memoria_tecnica  # noqa: E402
from engine.simulation.performance import AnnualProductionSummary  # noqa: E402


@pytest.fixture
def datos(site_rosario) -> TechnicalReportData:
    proyecto = Project(name="Planta Rosario 1", client_name="Cliente de prueba",
                       installation_type=InstallationType.RESIDENTIAL, site=site_rosario)
    result = evaluate_project_economics(
        capex=CapexBreakdown(modules=8000, inverters=2000, installation_labor=1000),
        production_by_year_kwh=pd.Series([3000.0] * 5, index=range(1, 6)), annual_consumption_kwh=3500,
        tariff=ElectricityTariff(energy_price_per_kwh=100,
                                 compensation_scheme=CompensationScheme.SELF_CONSUMPTION_ONLY),
        opex=OpexParameters(annual_om_cost=50), discount_rate=0.08)
    return TechnicalReportData(
        company=CompanyProfile(name="Ingroma Solar", professional="Ing. Prueba — Mat. 1"), project=proyecto,
        array_kwp=5.0, n_panels=16,
        production_summary=AnnualProductionSummary(total_ac_energy_kwh=7500, total_dc_energy_kwh=7800,
                                                   specific_yield_kwh_per_kwp=1500, performance_ratio=0.83,
                                                   capacity_factor=0.17),
        multi_year_production_kwh=pd.Series([7500, 7462, 7425], index=[1, 2, 3]),
        economic_result=result,
        compliance_issues=[ComplianceIssue(code="X-1", severity="warning", message="Revisar la puesta a tierra")],
        bom_items=[BOMItem(category="Paneles", description="Panel 310 W", quantity=16, unit="u", unit_cost=150)],
        single_line_diagram_svg="<svg xmlns='http://www.w3.org/2000/svg' width='10' height='10'/>")


def _imagen(_svg):
    return np.full((40, 80, 4), 255, dtype=np.uint8)


def test_secciones_numeradas_y_tablas(datos):
    m = memoria_tecnica(datos, _imagen)
    secciones = [b.texto for b in m.bloques if b.tipo == "seccion"]
    assert secciones[0] == "1. Datos del proyecto"
    assert any("Producción energética" in s for s in secciones)
    assert any("Análisis económico" in s for s in secciones)
    assert secciones[-2:] == ["9. Cumplimiento normativo", "10. Cómputo y presupuesto"] or "Cómputo" in secciones[-1]
    assert any(b.tipo == "tabla" for b in m.bloques)
    assert m.proyecto.obra == "Planta Rosario 1" and m.proyecto.comitente == "Cliente de prueba"
    assert m.proyecto.calculista == "Ing. Prueba — Mat. 1"


def test_sin_rasterizador_no_hay_figuras_pero_si_tablas(datos):
    m = memoria_tecnica(datos)
    assert not any(b.tipo == "figura" for b in m.bloques)
    assert any(b.tipo == "tabla" for b in m.bloques)


def test_con_rasterizador_hay_figuras_y_si_falla_se_omiten(datos):
    assert any(b.tipo == "figura" for b in memoria_tecnica(datos, _imagen).bloques)

    def falla(_svg):
        raise RuntimeError("sin QtSvg")

    assert not any(b.tipo == "figura" for b in memoria_tecnica(datos, falla).bloques)


def test_pdf_docx_y_txt(datos, tmp_path):
    pytest.importorskip("fitz")
    from ingro_brand.memoria import a_texto, exportar_docx, exportar_pdf

    m = memoria_tecnica(datos, _imagen)
    pdf = tmp_path / "m.pdf"
    exportar_pdf(m, pdf)
    import fitz

    with fitz.open(pdf) as doc:
        assert doc.page_count >= 3
        texto = "\n".join(p.get_text() for p in doc)
    assert "Ingroma Solar" in texto and "Planta Rosario 1" in texto and "Página 1 de" in texto
    assert "MEMORIA" in a_texto(m).upper()
    pytest.importorskip("docx")
    exportar_docx(m, tmp_path / "m.docx")
    assert (tmp_path / "m.docx").stat().st_size > 1000


def test_un_aislado_no_habla_de_la_distribuidora(datos):
    from engine.reports.proposal import default_terms
    con_red = " ".join(memoria_tecnica(datos).alcance[1][1])
    datos.project.installation_type = InstallationType.OFF_GRID
    aislado = " ".join(memoria_tecnica(datos).alcance[1][1])
    assert "distribuidora" in con_red and "distribuidora" not in aislado and "matriculado" in aislado
    incluye, no_incluye = default_terms(InstallationType.OFF_GRID)
    assert "baterías" in incluye[0] and not any("distribuidora" in x for x in no_incluye)
    incluye, no_incluye = default_terms(InstallationType.RESIDENTIAL)
    assert "baterías" not in incluye[0] and any("distribuidora" in x for x in no_incluye)
