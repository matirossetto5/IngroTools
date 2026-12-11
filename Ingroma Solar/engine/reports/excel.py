"""Exporta la planilla de materiales y el presupuesto a Excel (.xlsx).

Los totales, los porcentajes y el precio con margen son FÓRMULAS de la planilla (no
valores fijos): quien la abre puede cambiar una cantidad o un costo unitario y todo se
recalcula. Hace falta `openpyxl` (viene con la instalación de la interfaz)."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import fields
from pathlib import Path

from engine.financial.costs import CapexBreakdown
from engine.reports.bom import BOMItem

CAPEX_LABELS = {
    "modules": "Módulos",
    "inverters": "Inversores",
    "batteries": "Baterías",
    "structure": "Estructura",
    "electrical_bos": "BOS eléctrico",
    "installation_labor": "Mano de obra",
    "engineering": "Ingeniería",
    "other": "Otros",
}


def _money_format(symbol: str) -> str:
    return f'"{symbol}" #,##0.00'


def export_budget_xlsx(
    path: str | Path,
    bom_items: Sequence[BOMItem],
    capex: CapexBreakdown | None = None,
    currency_symbol: str = "$",
    project_name: str = "",
    margin: float | None = None,
) -> Path:
    """Escribe el libro con la hoja «Materiales» y, si hay `capex`, la hoja «Presupuesto».

    `margin` (fracción, 0,25 = 25 %) agrega a «Presupuesto» el margen y el precio al
    cliente como fórmulas. Devuelve la ruta escrita."""
    try:
        from openpyxl import Workbook
        from openpyxl.styles import Alignment, Font, PatternFill
        from openpyxl.utils import get_column_letter
    except ImportError as exc:  # pragma: no cover - depende de la instalación
        raise RuntimeError("Falta la biblioteca openpyxl para exportar a Excel (pip install openpyxl).") from exc

    money = _money_format(currency_symbol)
    bold = Font(bold=True)
    header_fill = PatternFill("solid", fgColor="DDE7F3")
    title = f"Planilla de materiales — {project_name}" if project_name else "Planilla de materiales"

    wb = Workbook()
    ws = wb.active
    ws.title = "Materiales"
    ws["A1"] = title
    ws["A1"].font = Font(bold=True, size=14)
    headers = ["Rubro", "Descripción", "Cantidad", "Unidad", f"Costo unitario ({currency_symbol})", f"Total ({currency_symbol})"]
    for col, text in enumerate(headers, start=1):
        cell = ws.cell(row=3, column=col, value=text)
        cell.font, cell.fill = bold, header_fill
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    first = 4
    for offset, item in enumerate(bom_items):
        row = first + offset
        ws.cell(row=row, column=1, value=item.category)
        ws.cell(row=row, column=2, value=item.description)
        ws.cell(row=row, column=3, value=item.quantity)
        ws.cell(row=row, column=4, value=item.unit)
        ws.cell(row=row, column=5, value=item.unit_cost).number_format = money
        ws.cell(row=row, column=6, value=f"=C{row}*E{row}").number_format = money
    last = first + len(bom_items) - 1
    total_row = last + 1
    ws.cell(row=total_row, column=1, value="Total").font = bold
    total = ws.cell(row=total_row, column=6, value=f"=SUM(F{first}:F{last})" if bom_items else 0)
    total.font, total.number_format = bold, money
    for col, width in enumerate((16, 44, 10, 9, 20, 20), start=1):
        ws.column_dimensions[get_column_letter(col)].width = width
    ws.freeze_panes = "A4"

    if capex is not None:
        wc = wb.create_sheet("Presupuesto")
        wc["A1"] = "Presupuesto (CAPEX)" + (f" — {project_name}" if project_name else "")
        wc["A1"].font = Font(bold=True, size=14)
        for col, text in enumerate(("Rubro", f"Monto ({currency_symbol})", "% del total"), start=1):
            cell = wc.cell(row=3, column=col, value=text)
            cell.font, cell.fill = bold, header_fill
            cell.alignment = Alignment(horizontal="center")
        lines = [(CAPEX_LABELS.get(f.name, f.name), getattr(capex, f.name)) for f in fields(capex)
                 if getattr(capex, f.name) > 0]
        start = 4
        end = start + len(lines) - 1
        sum_row = end + 1
        for offset, (label, value) in enumerate(lines):
            row = start + offset
            wc.cell(row=row, column=1, value=label)
            wc.cell(row=row, column=2, value=value).number_format = money
            wc.cell(row=row, column=3, value=f"=IF($B${sum_row}=0,0,B{row}/$B${sum_row})").number_format = "0.0%"
        wc.cell(row=sum_row, column=1, value="Total").font = bold
        cell = wc.cell(row=sum_row, column=2, value=f"=SUM(B{start}:B{end})" if lines else 0)
        cell.font, cell.number_format = bold, money
        if margin is not None:
            wc.cell(row=sum_row + 2, column=1, value="Margen comercial")
            wc.cell(row=sum_row + 2, column=2, value=margin).number_format = "0.0%"
            wc.cell(row=sum_row + 3, column=1, value="Margen en moneda")
            wc.cell(row=sum_row + 3, column=2, value=f"=B{sum_row}*B{sum_row + 2}").number_format = money
            wc.cell(row=sum_row + 4, column=1, value="Precio al cliente").font = bold
            price = wc.cell(row=sum_row + 4, column=2, value=f"=B{sum_row}+B{sum_row + 3}")
            price.font, price.number_format = bold, money
        for col, width in enumerate((26, 20, 12), start=1):
            wc.column_dimensions[get_column_letter(col)].width = width

    out = Path(path)
    wb.save(out)
    return out
