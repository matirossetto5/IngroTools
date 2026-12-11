"""Comparación de escenarios guardados de un proyecto (versiones de diseño):
una tabla con un escenario por columna y, en cada fila, el mejor valor
marcado (más producción, más VAN, menos años de recupero...)."""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from engine.formatting import num


@dataclass(frozen=True)
class _Metric:
    key: str
    label: str
    fmt: Callable[[Any], str]
    better: str | None = None
    """«max», «min» o None (dato descriptivo, sin «mejor»)."""
    none_text: str | None = None
    """Texto cuando el dato se calculó pero no existe (p. ej. «no se recupera»)."""
    in_analysis_currency: bool = False
    """El valor está en la moneda del análisis del escenario (`economic_currency`: pesos o
    dólares); el CAPEX y el precio al cliente van siempre en pesos."""


def _text(value: Any) -> str:
    return str(value).replace("_", " ")


def _pct(value: Any) -> str:
    return f"{num(value * 100, 1)} %"


def _money(value: Any) -> str:
    return f"$ {num(value)}"


def _years(value: Any) -> str:
    return f"{num(value, 1)} años"


METRICS: tuple[_Metric, ...] = (
    _Metric("panel_name", "Panel", _text),
    _Metric("inverter_name", "Inversor", _text),
    _Metric("battery_name", "Batería", _text),
    _Metric("array_kwp", "Potencia instalada", lambda v: f"{num(v, 2)} kWp"),
    _Metric("n_panels", "Paneles", lambda v: num(v)),
    _Metric("n_inverters", "Inversores", lambda v: num(v)),
    _Metric("orientation", "Orientación (inclinación / azimut)", _text),
    _Metric("thermal_mounting", "Montaje", _text),
    _Metric("annual_production_kwh", "Producción año 1", lambda v: f"{num(v)} kWh", "max"),
    _Metric("specific_yield_kwh_per_kwp", "Producción específica", lambda v: f"{num(v)} kWh/kWp", "max"),
    _Metric("performance_ratio", "Performance Ratio", _pct, "max"),
    _Metric("self_sufficiency_ratio", "Consumo cubierto en el momento", _pct, "max"),
    _Metric("compensation_scheme", "Esquema de excedentes", _text),
    _Metric("capex_total", "Inversión (costo)", _money, "min"),
    _Metric("client_price", "Precio al cliente", _money, "min"),
    _Metric("npv", "VAN", _money, "max", in_analysis_currency=True),
    _Metric("irr", "TIR", _pct, "max", none_text="no se encontró"),
    _Metric("simple_payback_years", "Recupero simple", _years, "min", none_text="no se recupera"),
    _Metric("lcoe_per_kwh", "Costo de la energía (LCOE)", lambda v: f"$ {num(v, 2)}/kWh", "min",
            in_analysis_currency=True),
)


@dataclass
class ScenarioTable:
    headers: list[str]
    rows: list[list[str]]
    best: list[set[int]]
    """Por fila, las columnas (índices en `rows[i]`) con el mejor valor."""


def scenario_comparison_table(scenarios: Sequence[tuple[str, Mapping[str, Any]]]) -> ScenarioTable:
    """`scenarios`: (nombre, snapshot) de cada escenario. Solo aparecen las
    filas que tiene al menos un escenario; «—» donde a uno le falta el dato
    (p. ej. no se calculó la economía). El mejor valor solo se marca si hay al
    menos dos escenarios con ese dato y no todos empatan."""
    headers = ["Concepto"] + [name for name, _ in scenarios]
    rows: list[list[str]] = []
    best: list[set[int]] = []
    for metric in METRICS:
        values = [snapshot.get(metric.key) for _, snapshot in scenarios]
        present = [metric.key in snapshot for _, snapshot in scenarios]
        computed_none = [
            p and v is None and metric.none_text is not None for p, v in zip(present, values, strict=True)
        ]
        if all((v is None or v == "") and not c for v, c in zip(values, computed_none, strict=True)):
            continue

        currencies = [snapshot.get("economic_currency", "ARS") for _, snapshot in scenarios]

        def show(metric, value, currency):
            text = metric.fmt(value)
            if metric.in_analysis_currency and currency == "USD" and text.startswith("$ "):
                return "US" + text  # «$ 1.200» -> «US$ 1.200»
            return text

        def cell(value, none_computed, currency, metric=metric):
            if none_computed:
                return metric.none_text
            return "—" if value is None or value == "" else show(metric, value, currency)

        rows.append([metric.label] + [cell(v, c, cur) for v, c, cur in zip(values, computed_none, currencies, strict=True)])
        marks: set[int] = set()
        numeric = [(i, float(v)) for i, v in enumerate(values) if isinstance(v, int | float)]
        # Se compara lo que se ve: 35,8 % y 35,8 % empatan aunque difieran en decimales ocultos.
        shown = {i: show(metric, v, currencies[i]) for i, v in numeric}
        # En monedas distintas (pesos y dólares) los importes no se pueden comparar: no se marca «mejor».
        comparable = not metric.in_analysis_currency or len({currencies[i] for i, _ in numeric}) <= 1
        if metric.better and comparable and len(numeric) >= 2 and len(set(shown.values())) > 1:
            target = max(v for _, v in numeric) if metric.better == "max" else min(v for _, v in numeric)
            marks = {i + 1 for i, v in numeric if v == target or shown[i] == show(metric, target, currencies[i])}
        best.append(marks)
    return ScenarioTable(headers, rows, best)
