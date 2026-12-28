"""Curva de carga medida (medidor inteligente / registrador): lectura de un
CSV de potencia o energía a cualquier resolución y resumen en un perfil
típico de 12 meses x 24 horas más el consumo mensual."""

from __future__ import annotations

import csv
import io
import re
import unicodedata
from dataclasses import dataclass, field
from datetime import datetime

import pandas as pd

from engine.formatting import parse_number
from engine.months import DAYS_IN_MONTH

_DATETIME_FORMATS = (
    "%d/%m/%Y %H:%M:%S", "%d/%m/%Y %H:%M", "%d-%m-%Y %H:%M", "%Y-%m-%d %H:%M:%S",
    "%Y-%m-%d %H:%M", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%dT%H:%M", "%d/%m/%y %H:%M",
)
TEMPLATE_CURVE_CSV = "fecha_hora;kw\n01/01/2025 00:00;0,42\n01/01/2025 00:15;0,40\n01/01/2025 00:30;0,39\n"
MIN_DAYS_FOR_PROFILE = 7


def _norm(text: str) -> str:
    text = unicodedata.normalize("NFKD", text.strip().lower())
    return "".join(c for c in text if not unicodedata.combining(c))


def _parse_datetime(text: str) -> datetime:
    text = text.strip()
    for fmt in _DATETIME_FORMATS:
        try:
            return datetime.strptime(text, fmt)  # noqa: DTZ007 - hora local del medidor
        except ValueError:
            continue
    raise ValueError(f"'{text}' no es una fecha y hora válida (usá dd/mm/aaaa hh:mm)")


@dataclass
class MeasuredLoadAnalysis:
    profile_12x24: list[list[float]]
    """kWh por hora de un día típico de cada mes (fila 0 = enero)."""
    monthly_kwh: list[float]
    annual_kwh: float
    covered_days: int
    measured_months: list[int]
    missing_months: list[int]
    peak_kw: float
    warnings: list[str] = field(default_factory=list)


def parse_load_curve_csv(text: str) -> tuple[pd.Series, list[str]]:
    """Devuelve `(energía [kWh] por intervalo indexada por fecha-hora local, errores)`.

    Columnas: una de fecha-hora (o `fecha` + `hora`) y una de valor. Si el
    encabezado del valor dice kWh es energía por intervalo; si dice kW (o
    potencia) se convierte a energía con la resolución detectada."""
    text = text.lstrip("\ufeff")
    lines = [ln for ln in text.splitlines() if ln.strip()]
    if len(lines) < 2:
        return pd.Series(dtype=float), ["El archivo no tiene datos"]
    sample = "\n".join(lines[:5])
    delimiter = max(";\t,", key=sample.count) if any(d in sample for d in ";\t,") else ";"
    rows = list(csv.reader(io.StringIO("\n".join(lines)), delimiter=delimiter))
    header = [_norm(c) for c in rows[0]]

    def find(*names: str) -> int | None:
        for i, h in enumerate(header):
            if any(n in h for n in names):
                return i
        return None

    dt_col = find("fecha_hora", "fecha hora", "timestamp", "datetime")
    date_col = find("fecha", "date") if dt_col is None else None
    time_col = find("hora", "time") if dt_col is None else None
    kwh_col = find("kwh", "energia")
    kw_col = find("kw", "potencia", "demanda") if kwh_col is None else None
    if kw_col is None and kwh_col is None:
        return pd.Series(dtype=float), ["No se encontró una columna de kW o kWh en el encabezado"]
    if dt_col is None and date_col is None:
        return pd.Series(dtype=float), ["No se encontró la columna de fecha y hora"]
    value_col, is_power = (kw_col, True) if kwh_col is None else (kwh_col, False)

    stamps, values, errors = [], [], []
    for line_no, row in enumerate(rows[1:], start=2):
        try:
            if dt_col is not None:
                stamp = _parse_datetime(row[dt_col])
            elif time_col is not None:
                stamp = _parse_datetime(f"{row[date_col].strip()} {_normalize_time(row[time_col])}")
            else:
                stamp = _parse_datetime(row[date_col])
            values.append(parse_number(row[value_col], lone_separator_is_decimal=True))
            stamps.append(stamp)
        except (ValueError, IndexError) as exc:
            if len(errors) < 50:
                errors.append(f"Línea {line_no}: {exc}")
    if not stamps:
        return pd.Series(dtype=float), errors or ["No se pudo leer ninguna fila"]

    series = pd.Series(values, index=pd.DatetimeIndex(stamps)).sort_index()
    series = series[~series.index.duplicated(keep="first")]
    if is_power:
        step_hours = _median_step_hours(series.index)
        series = series * step_hours
    return series.rename("kwh"), errors


def _normalize_time(text: str) -> str:
    text = text.strip()
    return text if re.search(r"\d:\d", text) else f"{int(float(text)):02d}:00"


def _median_step_hours(index: pd.DatetimeIndex) -> float:
    if len(index) < 2:
        return 1.0
    return float(pd.Series(index).diff().dropna().median().total_seconds() / 3600.0) or 1.0


def analyze_load_curve(energy_kwh: pd.Series) -> MeasuredLoadAnalysis:
    """Resume la curva medida en perfil 12x24 y consumo mensual anualizado.

    Los meses sin datos usan el perfil horario global (reescalado al consumo
    diario medio) y se informan; un mes necesita al menos 3 días de datos."""
    if energy_kwh.empty:
        raise ValueError("La curva de carga está vacía")
    hourly = energy_kwh.resample("1h").sum(min_count=1).dropna()
    if hourly.empty:
        raise ValueError("La curva de carga está vacía")
    step = _median_step_hours(energy_kwh.index)
    if step > 1.0:
        raise ValueError("La resolución de la curva debe ser de 1 hora o menor")

    days = hourly.index.normalize()
    covered_days = int(days.nunique())
    warnings: list[str] = []
    if covered_days < MIN_DAYS_FOR_PROFILE:
        warnings.append("La curva cubre menos de una semana: el perfil típico es poco representativo.")

    month_idx, hour_idx = hourly.index.month, hourly.index.hour
    global_hour = hourly.groupby(hour_idx).mean().reindex(range(24), fill_value=0.0)
    daily_total = hourly.groupby(days).sum()
    daily_mean_global = float(daily_total.mean())

    profile: list[list[float]] = []
    monthly: list[float] = []
    measured, missing = [], []
    for month in range(1, 13):
        mask = month_idx == month
        n_days = int(days[mask].nunique())
        if n_days >= 3:
            by_hour = hourly[mask].groupby(hour_idx[mask]).mean().reindex(range(24), fill_value=0.0)
            measured.append(month)
        else:
            by_hour = global_hour * (daily_mean_global / global_hour.sum()) if global_hour.sum() > 0 else global_hour
            missing.append(month)
        profile.append([float(v) for v in by_hour])
        monthly.append(float(by_hour.sum()) * DAYS_IN_MONTH[month - 1])

    if missing and measured:
        names = ", ".join(str(m) for m in missing)
        warnings.append(
            f"Sin datos suficientes en los meses {names}: se completaron con el perfil promedio del resto del año."
        )
    power_kw = energy_kwh / step
    return MeasuredLoadAnalysis(
        profile_12x24=profile, monthly_kwh=monthly, annual_kwh=sum(monthly), covered_days=covered_days,
        measured_months=measured, missing_months=missing, peak_kw=float(power_kw.max()), warnings=warnings,
    )
