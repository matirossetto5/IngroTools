import csv
import shutil
import subprocess

import pytest

openpyxl = pytest.importorskip("openpyxl")

from engine.financial import CapexBreakdown
from engine.reports import BOMItem, export_budget_xlsx, total_bom_cost

ITEMS = [
    BOMItem("Paneles", "Panel 550 W", 10, "u", 180.0),
    BOMItem("Inversor", "Inversor 5 kW", 1, "u", 900.0),
    BOMItem("Instalación", "Mano de obra", 1, "gl", 1200.5),
]
CAPEX = CapexBreakdown(modules=1800, inverters=900, installation_labor=1200.5, electrical_bos=400)


def test_workbook_has_inputs_as_values_and_totals_as_formulas(tmp_path):
    path = export_budget_xlsx(tmp_path / "p.xlsx", ITEMS, CAPEX, "US$", "Casa Rosario", margin=0.25)
    wb = openpyxl.load_workbook(path)
    assert wb.sheetnames == ["Materiales", "Presupuesto"]
    ws = wb["Materiales"]
    assert [c.value for c in ws[4]][:5] == ["Paneles", "Panel 550 W", 10, "u", 180.0]
    assert ws["F4"].value == "=C4*E4" and ws["F7"].value == "=SUM(F4:F6)"
    assert ws["E4"].number_format.startswith('"US$"')
    budget = wb["Presupuesto"]
    assert budget["B8"].value == "=SUM(B4:B7)" and budget["C4"].value == "=IF($B$8=0,0,B4/$B$8)"
    assert budget["B10"].value == 0.25 and budget["B12"].value == "=B8+B11"


def test_without_capex_only_materials_sheet(tmp_path):
    wb = openpyxl.load_workbook(export_budget_xlsx(tmp_path / "m.xlsx", ITEMS))
    assert wb.sheetnames == ["Materiales"]
    empty = openpyxl.load_workbook(export_budget_xlsx(tmp_path / "e.xlsx", []))
    assert empty["Materiales"]["F4"].value == 0


@pytest.mark.skipif(shutil.which("soffice") is None, reason="LibreOffice no está instalado")
def test_totals_calculate_correctly_when_the_file_is_opened(tmp_path):
    """Abre el archivo con un motor de planillas real (LibreOffice) y compara los totales."""
    path = export_budget_xlsx(tmp_path / "p.xlsx", ITEMS, CAPEX, "$", margin=0.25)
    for sheet, name in ((0, "mat"), (1, "pres")):
        subprocess.run(
            ["soffice", "--headless", "--convert-to", f'csv:Text - txt - csv (StarCalc):44,34,76,1,,0,false,true,false,false,false,{sheet + 1}',
             "--outdir", str(tmp_path / name), str(path)],
            check=True, capture_output=True, timeout=120,
        )
    mat_csv = next((tmp_path / "mat").glob("*.csv"))
    rows = list(csv.reader(mat_csv.open(encoding="utf-8")))
    total_row = next(r for r in rows if r and r[0] == "Total")
    assert float(total_row[5].replace(",", "").replace("$", "").strip()) == pytest.approx(total_bom_cost(ITEMS))
    pres_csv = next((tmp_path / "pres").glob("*.csv"))
    text = pres_csv.read_text(encoding="utf-8")
    assert "4,300.50" in text or "4300.5" in text  # CAPEX total
    assert "5,375.63" in text or "5375.6" in text  # precio con 25 % de margen
