"""Resúmenes mensuales y horarios de una serie de clima, para mostrar al
usuario los datos del sitio en tablas y gráficos (irradiación, temperatura,
viento) en vez de sólo totales anuales."""

from __future__ import annotations

import contextlib
from dataclasses import dataclass

import pandas as pd

from engine.climate.weather import WeatherSeries

MONTH_NAMES = [
    "Enero", "Febrero", "Marzo", "Abril", "Mayo", "Junio",
    "Julio", "Agosto", "Septiembre", "Octubre", "Noviembre", "Diciembre",
]
DAYS_IN_MONTH = [31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]


@dataclass
class MonthlyClimate:
    """Valores de enero (índice 0) a diciembre (índice 11)."""

    ghi_kwh_m2: list[float]
    dni_kwh_m2: list[float]
    dhi_kwh_m2: list[float]
    ghi_kwh_m2_day: list[float]
    """Irradiación global horizontal media diaria = horas sol pico (HSP) del mes."""
    temp_avg_c: list[float]
    temp_min_c: list[float]
    temp_max_c: list[float]
    wind_avg_ms: list[float]

    def rows(self) -> list[list[str]]:
        """Filas para una tabla: mes y cada variable ya formateada."""
        return [
            [
                MONTH_NAMES[m],
                f"{self.ghi_kwh_m2[m]:,.1f}",
                f"{self.dni_kwh_m2[m]:,.1f}",
                f"{self.dhi_kwh_m2[m]:,.1f}",
                f"{self.ghi_kwh_m2_day[m]:.2f}",
                f"{self.temp_avg_c[m]:.1f}",
                f"{self.temp_min_c[m]:.1f}",
                f"{self.temp_max_c[m]:.1f}",
                f"{self.wind_avg_ms[m]:.1f}",
            ]
            for m in range(12)
        ]


MONTHLY_HEADERS = [
    "Mes", "GHI [kWh/m²]", "DNI [kWh/m²]", "DHI [kWh/m²]", "HSP [kWh/m²/día]",
    "T media [°C]", "T mín [°C]", "T máx [°C]", "Viento [m/s]",
]


def _local(weather: WeatherSeries) -> pd.DataFrame:
    """Datos con el índice en hora local del sitio, para que el 'mes' y la
    'hora del día' coincidan con los que ve el usuario (el TMY viene en UTC)."""
    data = weather.data
    index = data.index
    index = index.tz_localize("UTC") if index.tz is None else index
    with contextlib.suppress(Exception):  # zona horaria desconocida: se queda en UTC
        index = index.tz_convert(weather.site.timezone)
    return data.set_axis(index)


def _step_hours(index: pd.DatetimeIndex) -> float:
    if len(index) < 2:
        return 1.0
    return float(pd.Series(index).diff().dropna().median().total_seconds() / 3600.0)


def monthly_climate(weather: WeatherSeries) -> MonthlyClimate:
    """Agrega la serie a valores mensuales. La irradiación se integra con el
    paso de tiempo real de la serie (horario en PVGIS) y se escala a los días
    reales del mes, así un TMY con meses de distinta cantidad de datos no
    distorsiona los totales."""
    data = _local(weather)
    step = _step_hours(data.index)
    month = data.index.month
    out: dict[str, list[float]] = {k: [0.0] * 12 for k in (
        "ghi", "dni", "dhi", "ghi_day", "t_avg", "t_min", "t_max", "wind")}
    for m in range(1, 13):
        part = data[month == m]
        if part.empty:
            continue
        days_with_data = max(len(part) * step / 24.0, 1e-9)
        scale = DAYS_IN_MONTH[m - 1] / days_with_data
        for key, col in (("ghi", "ghi"), ("dni", "dni"), ("dhi", "dhi")):
            out[key][m - 1] = float(part[col].sum() * step / 1000.0 * scale)
        out["ghi_day"][m - 1] = out["ghi"][m - 1] / DAYS_IN_MONTH[m - 1]
        out["t_avg"][m - 1] = float(part["temp_air"].mean())
        out["t_min"][m - 1] = float(part["temp_air"].min())
        out["t_max"][m - 1] = float(part["temp_air"].max())
        out["wind"][m - 1] = float(part["wind_speed"].mean())
    return MonthlyClimate(
        ghi_kwh_m2=out["ghi"], dni_kwh_m2=out["dni"], dhi_kwh_m2=out["dhi"], ghi_kwh_m2_day=out["ghi_day"],
        temp_avg_c=out["t_avg"], temp_min_c=out["t_min"], temp_max_c=out["t_max"], wind_avg_ms=out["wind"],
    )


def hourly_matrix(weather: WeatherSeries, column: str) -> list[list[float]]:
    """Promedio de `column` por mes (12 filas) y hora local del día (24 columnas)."""
    data = _local(weather)
    grouped = data[column].groupby([data.index.month, data.index.hour]).mean()
    return [[float(grouped.get((m, h), 0.0)) for h in range(24)] for m in range(1, 13)]
