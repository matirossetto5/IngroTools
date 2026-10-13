"""Importación de facturas desde un CSV (por ejemplo exportado de Excel o
copiado de la web de la distribuidora).

Columnas reconocidas por nombre (en cualquier orden, con o sin tildes):
`desde`, `hasta`, `kwh`, `importe` e `inyectada`. En vez de `desde`/`hasta`
se puede usar una sola columna `periodo` con un mes (`2025-03` o `03/2025`).
Sin encabezado se asume el orden desde, hasta, kWh, importe, inyectada."""

from __future__ import annotations

import calendar
import csv
import io
import re
import unicodedata
from datetime import date

from pydantic import ValidationError

from engine.consumption.bills import ElectricBill

TEMPLATE_CSV = (
    "desde;hasta;kwh;importe;kwh_inyectados\n"
    "01/01/2025;28/02/2025;620;98500;0\n"
    "01/03/2025;30/04/2025;540;86200;0\n"
)

_COLUMN_ALIASES = {
    "start": ("desde", "inicio", "start", "fecha desde", "periodo desde"),
    "end": ("hasta", "fin", "end", "fecha hasta", "periodo hasta"),
    "period": ("periodo", "mes", "month", "period"),
    "kwh": ("kwh", "consumo", "consumo kwh", "energia", "energia kwh", "consumo (kwh)"),
    "amount": ("importe", "monto", "total", "amount", "importe total", "total a pagar"),
    "injected": ("inyectada", "inyectados", "kwh inyectados", "kwh_inyectados", "inyeccion", "injected"),
}


def _normalize(text: str) -> str:
    text = unicodedata.normalize("NFKD", text.strip().lower())
    return "".join(c for c in text if not unicodedata.combining(c)).replace("_", " ")


def parse_number(text: str) -> float:
    """Acepta `1234.56`, `1.234,56`, `1,234.56` y símbolos de moneda."""
    cleaned = re.sub(r"[^\d,.\-]", "", text)
    if not cleaned or cleaned in {"-", ",", "."}:
        raise ValueError(f"'{text}' no es un número")
    if "," in cleaned and "." in cleaned:
        decimal = "," if cleaned.rfind(",") > cleaned.rfind(".") else "."
        thousands = "." if decimal == "," else ","
        cleaned = cleaned.replace(thousands, "").replace(decimal, ".")
    elif "," in cleaned:
        head, _, tail = cleaned.rpartition(",")
        # "1,234" con 3 dígitos tras la coma y un solo separador es miles; el resto, decimal.
        cleaned = head.replace(",", "") + tail if cleaned.count(",") > 1 or len(tail) == 3 else head + "." + tail
    elif cleaned.count(".") > 1:
        cleaned = cleaned.replace(".", "")
    elif "." in cleaned:
        head, _, tail = cleaned.partition(".")
        # "98.500" (3 dígitos tras el punto, parte entera no nula) es miles en formato es-AR.
        if len(tail) == 3 and head.lstrip("-") not in {"", "0"}:
            cleaned = head + tail
    return float(cleaned)


def parse_date(text: str) -> date:
    text = text.strip()
    match = re.fullmatch(r"(\d{4})-(\d{1,2})-(\d{1,2})", text)
    if match:
        return date(int(match[1]), int(match[2]), int(match[3]))
    match = re.fullmatch(r"(\d{1,2})[/\-.](\d{1,2})[/\-.](\d{2,4})", text)
    if match:
        year = int(match[3])
        year += 2000 if year < 100 else 0
        return date(year, int(match[2]), int(match[1]))
    raise ValueError(f"'{text}' no es una fecha válida (usá dd/mm/aaaa o aaaa-mm-dd)")


def parse_month(text: str) -> tuple[date, date]:
    text = text.strip()
    match = re.fullmatch(r"(\d{4})[-/](\d{1,2})", text) or None
    if match:
        year, month = int(match[1]), int(match[2])
    else:
        match = re.fullmatch(r"(\d{1,2})[-/](\d{4})", text)
        if not match:
            raise ValueError(f"'{text}' no es un mes válido (usá aaaa-mm o mm/aaaa)")
        month, year = int(match[1]), int(match[2])
    if not 1 <= month <= 12:
        raise ValueError(f"Mes inválido: {month}")
    return date(year, month, 1), date(year, month, calendar.monthrange(year, month)[1])


def _map_header(cells: list[str]) -> dict[str, int] | None:
    mapping: dict[str, int] = {}
    for idx, cell in enumerate(cells):
        name = _normalize(cell)
        for key, aliases in _COLUMN_ALIASES.items():
            if name in aliases and key not in mapping:
                mapping[key] = idx
    has_dates = ("start" in mapping and "end" in mapping) or "period" in mapping
    return mapping if has_dates and "kwh" in mapping else None


def parse_bills_csv(text: str) -> tuple[list[ElectricBill], list[str]]:
    """Devuelve `(facturas, errores)`. Las filas inválidas se omiten y se
    informan con su número de línea, para no perder todo el archivo por una fila."""
    text = text.lstrip("﻿")
    lines = [ln for ln in text.splitlines() if ln.strip()]
    if not lines:
        return [], ["El archivo está vacío"]

    sample = "\n".join(lines[:5])
    delimiter = max(";\t,", key=sample.count) if any(d in sample for d in ";\t,") else ";"
    rows = list(csv.reader(io.StringIO("\n".join(lines)), delimiter=delimiter))

    mapping = _map_header(rows[0])
    first_data = 1 if mapping else 0
    if mapping is None:
        mapping = {"start": 0, "end": 1, "kwh": 2, "amount": 3, "injected": 4}

    bills: list[ElectricBill] = []
    errors: list[str] = []
    for line_no, row in enumerate(rows[first_data:], start=first_data + 1):

        def cell(key: str, row=row) -> str | None:
            idx = mapping.get(key)
            return row[idx].strip() if idx is not None and idx < len(row) and row[idx].strip() else None

        try:
            if "period" in mapping and cell("period"):
                start, end = parse_month(cell("period"))  # type: ignore[arg-type]
            else:
                start_text, end_text = cell("start"), cell("end")
                if start_text is None or end_text is None:
                    raise ValueError("faltan las fechas desde/hasta")
                start, end = parse_date(start_text), parse_date(end_text)
            kwh_text = cell("kwh")
            if kwh_text is None:
                raise ValueError("falta el consumo en kWh")
            amount_text, injected_text = cell("amount"), cell("injected")
            bills.append(
                ElectricBill(
                    period_start=start,
                    period_end=end,
                    kwh=parse_number(kwh_text),
                    amount=parse_number(amount_text) if amount_text else None,
                    injected_kwh=parse_number(injected_text) if injected_text else 0.0,
                )
            )
        except (ValueError, ValidationError) as exc:
            detail = exc.errors()[0]["msg"] if isinstance(exc, ValidationError) else str(exc)
            errors.append(f"Línea {line_no}: {detail}")
    return bills, errors
