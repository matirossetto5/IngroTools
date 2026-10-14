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

from engine.climate.solar_position import compute_solar_position
from engine.models.site import Site

REQUIRED_COLUMNS = ("ghi", "dni", "dhi", "temp_air", "wind_speed")


SOURCE_LABELS = {
    "pvgis_tmy": "PVGIS, año meteorológico típico (TMY)",
    "nasa_power": "NASA POWER",
    "clearsky_fallback": "Estimación de cielo despejado (sin conexión a PVGIS)",
}
"""Etiquetas legibles de `WeatherSeries.source` para la UI y la memoria técnica."""

FALLBACK_SOURCES = frozenset({"clearsky_fallback"})
"""Fuentes que son una estimación de respaldo y no datos medidos/satelitales:
sobrestiman la producción (no hay nubes) y no deben usarse para un diseño final."""


@dataclass
class WeatherSeries:
    """Serie temporal de clima para un sitio, con la fuente de la que proviene.

    La posición solar y los resultados derivados que no cambian mientras la
    serie no cambie (ángulo óptimo, irradiancia sobre un plano) se calculan una
    sola vez y se guardan en `_cache`: dimensionar, simular y mostrar el clima
    vuelven a pedirlos muchas veces para la misma serie."""

    data: pd.DataFrame
    source: str
    site: Site
    metadata: dict = field(default_factory=dict)
    _cache: dict = field(default_factory=dict, init=False, repr=False, compare=False)

    def __post_init__(self) -> None:
        missing = [c for c in REQUIRED_COLUMNS if c not in self.data.columns]
        if missing:
            raise ValueError(f"Faltan columnas obligatorias en la serie de clima: {missing}")
        if not isinstance(self.data.index, pd.DatetimeIndex):
            raise TypeError("El índice de la serie de clima debe ser un DatetimeIndex")

    @property
    def source_label(self) -> str:
        if self.source.startswith("custom:"):
            return f"Archivo TMY propio ({self.source.removeprefix('custom:')})"
        return SOURCE_LABELS.get(self.source, self.source)

    @property
    def is_fallback(self) -> bool:
        return self.source in FALLBACK_SOURCES

    def cached(self, key: tuple, compute):
        """Devuelve `compute()` memorizado bajo `key` mientras no cambien el
        índice de la serie ni la ubicación del sitio (si alguien reemplaza
        `data` o `site`, el valor se recalcula)."""
        stamp = (id(self.data), len(self.data.index), self.site.latitude, self.site.longitude, self.site.altitude_m)
        if self._cache.get("_stamp") != stamp:
            self._cache.clear()
            self._cache["_stamp"] = stamp
        if key not in self._cache:
            self._cache[key] = compute()
        return self._cache[key]

    def solar_position(self) -> pd.DataFrame:
        """Posición solar de cada instante de la serie (ver `compute_solar_position`).
        El resultado es compartido: no modificarlo."""
        return self.cached(("solar_position",), lambda: compute_solar_position(self.site, self.data.index))


def load_pvgis_tmy(site: Site) -> WeatherSeries:
    """Descarga un Año Meteorológico Típico (TMY) desde PVGIS para el sitio dado.

    Cubre Argentina y la mayor parte del mundo (PVGIS usa bases satelitales
    globales, no solo europeas, desde la versión SARAH2/ERA5).
    """
    result = iotools.get_pvgis_tmy(
        latitude=site.latitude,
        longitude=site.longitude,
        outputformat="json",
        usehorizon=True,
        map_variables=True,
    )
    # pvlib >= 0.13 devuelve (data, meta); las versiones anteriores, (data, meses, inputs, meta).
    data, meta = result[0], result[-1]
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
    """Agrega una serie de clima (típicamente un TMY horario) a totales/
    promedios anuales legibles. La irradiación se integra con el paso real de
    la serie (W/m2 x horas -> Wh/m2), así una serie de 3 h o de 15 min da el
    mismo total que una horaria."""
    data = weather.data
    step_h = infer_step_hours(data.index)
    return ClimateSummary(
        annual_ghi_kwh_m2=float(data["ghi"].sum() * step_h / 1000.0),
        annual_dni_kwh_m2=float(data["dni"].sum() * step_h / 1000.0),
        annual_dhi_kwh_m2=float(data["dhi"].sum() * step_h / 1000.0),
        avg_temp_c=float(data["temp_air"].mean()),
        min_temp_c=float(data["temp_air"].min()),
        max_temp_c=float(data["temp_air"].max()),
        avg_wind_speed_ms=float(data["wind_speed"].mean()),
        source=weather.source,
    )


def infer_step_hours(index: pd.DatetimeIndex) -> float:
    """Paso de tiempo típico de la serie [h] (mediana de las diferencias, para
    que un salto de año en un TMY o un dato faltante no lo distorsionen)."""
    if len(index) < 2:
        return 1.0
    step = pd.Series(index[: min(len(index), 1000)]).diff().dropna().median()
    hours = step.total_seconds() / 3600.0
    return hours if hours > 0 else 1.0
