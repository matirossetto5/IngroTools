"""Fuentes de datos climáticos: PVGIS, NASA POWER y archivos TMY propios.

Todas las funciones devuelven un `WeatherSeries` con un DataFrame en formato
común (columnas `ghi`, `dni`, `dhi`, `temp_air`, `wind_speed`, índice horario
en UTC) para que el resto del motor no dependa de la fuente elegida.
"""

from __future__ import annotations

import datetime as dt
import os
import pickle
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import pandas as pd
from pvlib import iotools

from engine.climate.solar_position import compute_solar_position
from engine.models.site import Site

REQUIRED_COLUMNS = ("ghi", "dni", "dhi", "temp_air", "wind_speed")


SOURCE_LABELS = {
    "pvgis_tmy": "PVGIS, año meteorológico típico (TMY)",
    "nasa_power": "NASA POWER (año típico de varios años)",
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


CACHE_DECIMALS = 2
"""Decimales de la ubicación en la clave del caché: 0,01° ≈ 1,1 km, la resolución de PVGIS."""

CACHE_ENV_VAR = "INGROMA_SOLAR_CACHE_DIR"


def default_cache_dir() -> Path:
    """Carpeta del caché de clima (`~/.ingroma_solar/cache`; se puede cambiar con
    la variable de entorno `INGROMA_SOLAR_CACHE_DIR`)."""
    override = os.environ.get(CACHE_ENV_VAR)
    return Path(override) if override else Path.home() / ".ingroma_solar" / "cache"


def _cache_path(prefix: str, site: Site, cache_dir: Path) -> Path:
    lat = round(site.latitude, CACHE_DECIMALS)
    lon = round(site.longitude, CACHE_DECIMALS)
    return cache_dir / f"{prefix}_{lat:+.{CACHE_DECIMALS}f}_{lon:+.{CACHE_DECIMALS}f}.pkl"


def _pvgis_cache_path(site: Site, cache_dir: Path) -> Path:
    return _cache_path("pvgis_tmy", site, cache_dir)


def _read_cache(path: Path) -> tuple[pd.DataFrame, dict] | None:
    """Lee una serie del caché; si el archivo está dañado o incompleto devuelve None
    (y se vuelve a descargar) en vez de romper el diseño."""
    try:
        with path.open("rb") as fh:
            data, meta = pickle.load(fh)
        if not isinstance(data, pd.DataFrame) or any(c not in data.columns for c in REQUIRED_COLUMNS):
            return None
        return data, dict(meta)
    except Exception:  # noqa: BLE001 - cualquier problema de lectura equivale a "no hay caché"
        return None


def _write_cache(path: Path, data: pd.DataFrame, meta: dict) -> None:
    """Guarda la serie de forma atómica. Un fallo al escribir (disco lleno, sin
    permisos) no debe impedir usar la serie recién descargada."""
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp_name = tempfile.mkstemp(dir=path.parent, suffix=".tmp")
        try:
            with os.fdopen(fd, "wb") as fh:
                pickle.dump((data, meta), fh)
            os.replace(tmp_name, path)
        except BaseException:
            Path(tmp_name).unlink(missing_ok=True)
            raise
    except Exception:  # noqa: BLE001
        return


def load_pvgis_tmy(site: Site, cache_dir: str | Path | None = None, use_cache: bool = True) -> WeatherSeries:
    """Obtiene un Año Meteorológico Típico (TMY) de PVGIS para el sitio dado.

    Cubre Argentina y la mayor parte del mundo (PVGIS usa bases satelitales
    globales, no solo europeas, desde la versión SARAH2/ERA5).

    El TMY es un dato estático por ubicación, así que se guarda en disco por
    ubicación redondeada a ~1 km: un proyecto ya simulado se abre sin internet y
    da el mismo resultado. `metadata["cache"]` indica si salió del caché.
    """
    path = _pvgis_cache_path(site, Path(cache_dir) if cache_dir else default_cache_dir())
    if use_cache:
        cached = _read_cache(path)
        if cached is not None:
            data, meta = cached
            return WeatherSeries(data=data, source="pvgis_tmy", site=site, metadata={**meta, "cache": "hit"})
    result = iotools.get_pvgis_tmy(
        latitude=site.latitude,
        longitude=site.longitude,
        outputformat="json",
        usehorizon=True,
        map_variables=True,
    )
    # pvlib >= 0.13 devuelve (data, meta); las versiones anteriores, (data, meses, inputs, meta).
    data, meta = result[0], result[-1]
    if use_cache:
        _write_cache(path, data, meta)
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


NASA_TYPICAL_YEARS = 3
NASA_REFERENCE_YEAR = 2023
"""Año (no bisiesto) con el que se indexa el año típico construido de NASA POWER."""


def _typical_year_from_nasa(frames: list[pd.DataFrame]) -> pd.DataFrame:
    """Promedia varios años horarios de NASA POWER en un único año típico de 8760 h.

    Cada hora del año (mes, día, hora UTC) es el promedio de esa hora en los años
    disponibles, ignorando datos faltantes; el 29 de febrero se descarta."""
    pieces = []
    for frame in frames:
        part = frame[list(REQUIRED_COLUMNS)].copy()
        part.index = part.index.tz_convert("UTC") if part.index.tz is not None else part.index.tz_localize("UTC")
        part = part[~((part.index.month == 2) & (part.index.day == 29))]
        pieces.append(part)
    stacked = pd.concat(pieces)
    slot = [stacked.index.month, stacked.index.day, stacked.index.hour]
    typical = stacked.groupby(slot).mean()
    typical.index = pd.to_datetime(
        [f"{NASA_REFERENCE_YEAR}-{m:02d}-{d:02d} {h:02d}:00" for m, d, h in typical.index], utc=True
    )
    typical = typical.sort_index()
    if len(typical) != 8760:
        raise WeatherFileError(f"NASA POWER devolvió datos incompletos ({len(typical)} de 8760 horas del año).")
    typical = typical.interpolate(limit_direction="both", limit=6)
    if typical.isna().any().any():
        raise WeatherFileError("NASA POWER devolvió demasiadas horas sin dato para armar un año típico.")
    for column in ("ghi", "dni", "dhi", "wind_speed"):
        typical[column] = typical[column].clip(lower=0.0)
    return typical


def load_nasa_power_tmy(
    site: Site,
    years: int = NASA_TYPICAL_YEARS,
    last_year: int | None = None,
    cache_dir: str | Path | None = None,
    use_cache: bool = True,
) -> WeatherSeries:
    """Año típico (8760 h, UTC) armado con los últimos `years` años completos de
    NASA POWER, como alternativa seleccionable a PVGIS.

    Un solo año de datos reales arrastra la variabilidad de ese año (±5 % en la
    irradiación anual), por eso se promedian varios. Se guarda en el mismo caché
    en disco que PVGIS (ubicación redondeada a ~1 km)."""
    if years < 1:
        raise ValueError("`years` debe ser al menos 1")
    final = last_year if last_year is not None else dt.datetime.now(dt.UTC).year - 1
    first = final - years + 1
    path = _cache_path(f"nasa_power_{first}-{final}", site, Path(cache_dir) if cache_dir else default_cache_dir())
    if use_cache:
        cached = _read_cache(path)
        if cached is not None:
            data, meta = cached
            return WeatherSeries(data=data, source="nasa_power", site=site, metadata={**meta, "cache": "hit"})
    frames, meta = [], {}
    for year in range(first, final + 1):
        frame, meta = iotools.get_nasa_power(
            latitude=site.latitude,
            longitude=site.longitude,
            start=dt.date(year, 1, 1),
            end=dt.date(year, 12, 31),
            parameters=["dni", "dhi", "ghi", "temp_air", "wind_speed"],
        )
        frames.append(frame)
    data = _typical_year_from_nasa(frames)
    meta = {**dict(meta), "years": f"{first}-{final}"}
    if use_cache:
        _write_cache(path, data, meta)
    return WeatherSeries(data=data, source="nasa_power", site=site, metadata=meta)


DEFAULT_TIMEZONE = "America/Argentina/Buenos_Aires"

_FULL_YEAR_HOURS = (8600.0, 8800.0)
"""Horas que debe cubrir un año completo (8760, o 8784 si es bisiesto, con margen)."""


class WeatherFileError(ValueError):
    """El archivo de clima propio no se puede usar; el mensaje dice qué corregir."""


def load_custom_tmy(
    path: str | Path,
    site: Site,
    timezone: str | None = None,
    require_full_year: bool = True,
) -> WeatherSeries:
    """Carga un archivo TMY propio (CSV) con columnas: time, ghi, dni, dhi,
    temp_air, wind_speed (W/m2, °C y m/s).

    `time` se interpreta en hora LOCAL de `timezone` (por defecto la del sitio,
    `America/Argentina/Buenos_Aires`) y se convierte a UTC, que es lo que usa el
    motor: así el mediodía solar del archivo coincide con el del cálculo y el
    sol no se corre las horas de diferencia. Si los tiempos ya traen un
    desfase explícito (``2024-01-01 12:00-03:00``) se respeta ese.

    Valida columnas, datos faltantes o no numéricos, fechas repetidas,
    irradiancias imposibles y que la serie cubra un año completo (se puede
    desactivar con `require_full_year=False` para series cortas de prueba).
    Lanza `WeatherFileError` con un mensaje accionable si algo no está bien.
    """
    zone = timezone or site.timezone or DEFAULT_TIMEZONE
    try:
        ZoneInfo(zone)
    except (ZoneInfoNotFoundError, ValueError) as exc:
        raise WeatherFileError(f"Zona horaria desconocida: «{zone}» (ejemplo: {DEFAULT_TIMEZONE}).") from exc

    try:
        df = pd.read_csv(path)
    except (OSError, pd.errors.ParserError, pd.errors.EmptyDataError, UnicodeDecodeError) as exc:
        raise WeatherFileError(f"No se pudo leer el CSV: {exc}") from exc
    df.columns = [str(c).strip().lower() for c in df.columns]

    missing = [c for c in ("time", *REQUIRED_COLUMNS) if c not in df.columns]
    if missing:
        raise WeatherFileError(
            f"Faltan columnas en el CSV: {', '.join(missing)}. "
            f"Se necesitan: time, {', '.join(REQUIRED_COLUMNS)}."
        )

    times = pd.to_datetime(df["time"], errors="coerce")
    if times.isna().any():
        bad = int(times.isna().sum())
        raise WeatherFileError(f"La columna «time» tiene {bad} fecha(s) que no se pueden interpretar.")
    if times.dt.tz is None:
        try:
            times = times.dt.tz_localize(zone, ambiguous="infer", nonexistent="shift_forward")
        except Exception as exc:
            raise WeatherFileError(
                f"No se pudo asignar la zona horaria {zone} a las fechas "
                f"(¿horas repetidas por cambio de horario?): {exc}"
            ) from exc
    index = pd.DatetimeIndex(times).tz_convert("UTC")

    values = df[list(REQUIRED_COLUMNS)].apply(pd.to_numeric, errors="coerce")
    bad_columns = [c for c in REQUIRED_COLUMNS if values[c].isna().any()]
    if bad_columns:
        raise WeatherFileError(
            "Hay valores vacíos o no numéricos en: " + ", ".join(bad_columns) + ". Completá o quitá esas filas."
        )
    values.index = index
    values = values.sort_index()
    if values.index.has_duplicates:
        raise WeatherFileError("Hay fechas repetidas en la columna «time».")
    for column in ("ghi", "dni", "dhi"):
        if (values[column] < -1.0).any() or (values[column] > 1500.0).any():
            raise WeatherFileError(f"«{column}» tiene valores fuera de 0–1500 W/m2: revisá las unidades.")
        values[column] = values[column].clip(lower=0.0)
    if (values["wind_speed"] < 0).any():
        raise WeatherFileError("«wind_speed» tiene valores negativos.")
    if not values["temp_air"].between(-90.0, 65.0).all():
        raise WeatherFileError("«temp_air» tiene valores fuera de -90…65 °C: revisá las unidades.")

    if require_full_year:
        covered_h = len(values) * infer_step_hours(values.index)
        if not _FULL_YEAR_HOURS[0] <= covered_h <= _FULL_YEAR_HOURS[1]:
            raise WeatherFileError(
                f"El archivo cubre {covered_h:.0f} h y un año completo son unas 8760 h: "
                "cargá el año entero (u horario/trihorario completo)."
            )

    return WeatherSeries(
        data=values,
        source=f"custom:{Path(path).name}",
        site=site,
        metadata={"timezone": zone},
    )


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


@dataclass(frozen=True)
class SourceComparison:
    """Diferencia anual entre dos fuentes de clima para el mismo sitio.
    Los porcentajes son `otra` respecto de `referencia` (positivo = la otra da más)."""

    reference_source: str
    other_source: str
    reference: ClimateSummary
    other: ClimateSummary
    ghi_diff_pct: float
    dni_diff_pct: float
    dhi_diff_pct: float
    temp_diff_c: float


def _pct_diff(reference: float, other: float) -> float:
    return (other - reference) / reference * 100.0 if reference else 0.0


def compare_climate_sources(reference: WeatherSeries, other: WeatherSeries) -> SourceComparison:
    """Compara los totales anuales de dos series (por ejemplo PVGIS contra NASA POWER)."""
    ref, oth = summarize_climate(reference), summarize_climate(other)
    return SourceComparison(
        reference_source=reference.source,
        other_source=other.source,
        reference=ref,
        other=oth,
        ghi_diff_pct=_pct_diff(ref.annual_ghi_kwh_m2, oth.annual_ghi_kwh_m2),
        dni_diff_pct=_pct_diff(ref.annual_dni_kwh_m2, oth.annual_dni_kwh_m2),
        dhi_diff_pct=_pct_diff(ref.annual_dhi_kwh_m2, oth.annual_dhi_kwh_m2),
        temp_diff_c=oth.avg_temp_c - ref.avg_temp_c,
    )
