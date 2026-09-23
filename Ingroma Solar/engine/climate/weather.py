"""Fuentes de datos climáticos: PVGIS, NASA POWER y archivos TMY propios.

Todas las funciones devuelven un `WeatherSeries` con un DataFrame en formato
común (columnas `ghi`, `dni`, `dhi`, `temp_air`, `wind_speed`, índice horario
en UTC) para que el resto del motor no dependa de la fuente elegida.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd
from pvlib import iotools

from engine.models.site import Site

REQUIRED_COLUMNS = ("ghi", "dni", "dhi", "temp_air", "wind_speed")


@dataclass
class WeatherSeries:
    """Serie temporal de clima para un sitio, con la fuente de la que proviene."""

    data: pd.DataFrame
    source: str
    site: Site
    metadata: dict = field(default_factory=dict)

    def __post_init__(self) -> None:
        missing = [c for c in REQUIRED_COLUMNS if c not in self.data.columns]
        if missing:
            raise ValueError(f"Faltan columnas obligatorias en la serie de clima: {missing}")
        if not isinstance(self.data.index, pd.DatetimeIndex):
            raise TypeError("El índice de la serie de clima debe ser un DatetimeIndex")


def load_pvgis_tmy(site: Site) -> WeatherSeries:
    """Descarga un Año Meteorológico Típico (TMY) desde PVGIS para el sitio dado.

    Cubre Argentina y la mayor parte del mundo (PVGIS usa bases satelitales
    globales, no solo europeas, desde la versión SARAH2/ERA5).
    """
    data, meta = iotools.get_pvgis_tmy(
        latitude=site.latitude,
        longitude=site.longitude,
        outputformat="json",
        usehorizon=True,
        map_variables=True,
    )
    return WeatherSeries(data=data, source="pvgis_tmy", site=site, metadata=meta)


def load_nasa_power(
    site: Site,
    start: dt.date,
    end: dt.date,
) -> WeatherSeries:
    """Descarga series horarias de NASA POWER para el sitio y rango de fechas dados.

    Útil como alternativa a PVGIS o para validar contra otra fuente satelital.
    """
    data, meta = iotools.get_nasa_power(
        latitude=site.latitude,
        longitude=site.longitude,
        start=start,
        end=end,
        parameters=["dni", "dhi", "ghi", "temp_air", "wind_speed"],
    )
    return WeatherSeries(data=data, source="nasa_power", site=site, metadata=meta)


def load_custom_tmy(path: str | Path, site: Site) -> WeatherSeries:
    """Carga un archivo TMY propio (CSV) con columnas: time, ghi, dni, dhi,
    temp_air, wind_speed. `time` debe ser parseable como fecha/hora."""
    df = pd.read_csv(path, parse_dates=["time"], index_col="time")
    return WeatherSeries(data=df, source=f"custom:{Path(path).name}", site=site)


@dataclass
class ClimateSummary:
    """Resumen anual de una serie de clima, para mostrar al usuario datos
    solares y atmosféricos del sitio de un vistazo (Etapa de UI)."""

    annual_ghi_kwh_m2: float
    annual_dni_kwh_m2: float
    annual_dhi_kwh_m2: float
    avg_temp_c: float
    min_temp_c: float
    max_temp_c: float
    avg_wind_speed_ms: float
    source: str


def summarize_climate(weather: WeatherSeries) -> ClimateSummary:
    """Agrega una serie horaria de clima (típicamente un TMY) a totales/
    promedios anuales legibles. Asume resolución horaria (como la que
    devuelve `load_pvgis_tmy`), así que suma directa = Wh/m2 -> kWh/m2."""
    data = weather.data
    return ClimateSummary(
        annual_ghi_kwh_m2=float(data["ghi"].sum() / 1000.0),
        annual_dni_kwh_m2=float(data["dni"].sum() / 1000.0),
        annual_dhi_kwh_m2=float(data["dhi"].sum() / 1000.0),
        avg_temp_c=float(data["temp_air"].mean()),
        min_temp_c=float(data["temp_air"].min()),
        max_temp_c=float(data["temp_air"].max()),
        avg_wind_speed_ms=float(data["wind_speed"].mean()),
        source=weather.source,
    )
