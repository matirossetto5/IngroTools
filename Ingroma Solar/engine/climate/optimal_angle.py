"""Búsqueda de inclinación y azimut óptimos para un sitio, a partir de una
serie de clima ya cargada: máxima irradiación anual sobre el plano del panel
(sistemas conectados a red) o máxima irradiación del mes más desfavorable
(sistemas aislados, que se dimensionan por ese mes).

La irradiancia sobre el plano (POA) se calcula con el modelo isotrópico de
pvlib (`irradiance.get_total_irradiance(model="isotropic")`), pero vectorizado
sobre toda la grilla de inclinaciones a la vez: el resultado es el mismo y la
búsqueda pasa de ~1 s a unas decenas de milisegundos."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from engine.climate.weather import WeatherSeries, infer_step_hours

PVLIB_DEFAULT_ALBEDO = 0.25
"""Albedo por defecto de `pvlib.irradiance.get_total_irradiance` (el que usó
siempre esta búsqueda)."""

OBJECTIVE_ANNUAL = "annual"
OBJECTIVE_WORST_MONTH = "worst_month"


@dataclass
class OptimalAngleResult:
    tilt_deg: float
    azimuth_deg: float
    annual_poa_kwh_m2: float
    worst_month_poa_kwh_m2_day: float | None = None
    """Irradiación media diaria sobre el plano en el peor mes [kWh/m2/día]
    (sólo con `objective="worst_month"`)."""


def _equator_facing_azimuth(latitude: float) -> float:
    """180° (norte->sur, mirando al sur) en el hemisferio norte,
    0° (mirando al norte) en el hemisferio sur."""
    return 180.0 if latitude >= 0 else 0.0


class _PoaGrid:
    """Datos de la serie ya convertidos a arreglos, para evaluar muchas
    orientaciones sin volver a pasar por pandas."""

    def __init__(self, weather: WeatherSeries, albedo: float = PVLIB_DEFAULT_ALBEDO):
        data = weather.data
        solar_pos = weather.solar_position()
        zenith = np.radians(solar_pos["apparent_zenith"].to_numpy(dtype=float))
        dni = data["dni"].to_numpy(dtype=float)
        dhi = data["dhi"].to_numpy(dtype=float)
        ghi = data["ghi"].to_numpy(dtype=float)
        sun_az = np.radians(solar_pos["azimuth"].to_numpy(dtype=float))
        months = data.index.month.to_numpy()
        # Sólo cuentan los instantes con irradiancia y datos completos: el resto
        # suma 0 (o NaN, que pandas ignora al sumar), así que se descartan antes.
        useful = np.isfinite(zenith) & np.isfinite(sun_az) & np.isfinite(dni) & np.isfinite(dhi) & np.isfinite(ghi)
        useful &= (dni > 0) | (dhi > 0) | (ghi > 0)
        self.cos_zen, self.sin_zen = np.cos(zenith[useful]), np.sin(zenith[useful])
        self.sun_az = sun_az[useful]
        self.dni, self.dhi = dni[useful], dhi[useful]
        self.ghi_albedo = ghi[useful] * albedo
        self.step_h = infer_step_hours(data.index)
        # Matriz instante x mes y días con datos de cada mes (para medias diarias).
        self.month_matrix = (months[useful][:, None] == np.arange(1, 13)[None, :]).astype(float)
        days = pd.Series(data.index.normalize()).groupby(months).nunique().reindex(range(1, 13), fill_value=0)
        self.days_per_month = days.to_numpy(dtype=float)

    def poa_wh_m2(self, tilts_deg: np.ndarray, azimuth_deg: float) -> np.ndarray:
        """POA global [W/m2 por instante] para varias inclinaciones y un azimut:
        matriz (inclinaciones x instantes). Idéntico a pvlib isotrópico: la
        componente directa se recorta en 0 cuando el sol queda detrás del plano."""
        tilt = np.radians(np.asarray(tilts_deg, dtype=float))[:, None]
        cos_t, sin_t = np.cos(tilt), np.sin(tilt)
        projection = cos_t * self.cos_zen + sin_t * self.sin_zen * np.cos(self.sun_az - np.radians(azimuth_deg))
        beam = np.maximum(self.dni * np.clip(projection, -1.0, 1.0), 0.0)
        sky = self.dhi * (1.0 + cos_t) * 0.5
        ground = self.ghi_albedo * (1.0 - cos_t) * 0.5
        return beam + sky + ground

    def score(self, tilts: np.ndarray, azimuths: np.ndarray, objective: str) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        """Para cada (inclinación, azimut): irradiación anual [kWh/m2], peor
        media diaria mensual [kWh/m2/día] y el valor del objetivo."""
        annual = np.empty((len(tilts), len(azimuths)))
        worst = np.full((len(tilts), len(azimuths)), np.nan)
        for j, azimuth in enumerate(azimuths):
            kwh = self.poa_wh_m2(tilts, float(azimuth)) * (self.step_h / 1000.0)
            annual[:, j] = kwh.sum(axis=1)
            if objective == OBJECTIVE_WORST_MONTH:
                monthly = kwh @ self.month_matrix
                with np.errstate(divide="ignore", invalid="ignore"):
                    daily = monthly / self.days_per_month
                daily[:, self.days_per_month == 0] = np.inf  # meses sin datos no son el peor
                worst[:, j] = daily.min(axis=1)
        target = worst if objective == OBJECTIVE_WORST_MONTH else annual
        return annual, worst, target


def find_optimal_tilt_azimuth(
    weather: WeatherSeries,
    tilt_range: tuple[float, float, float] = (0.0, 90.0, 5.0),
    azimuth_span_deg: float = 60.0,
    azimuth_step_deg: float = 10.0,
    refine: bool = True,
    objective: str = OBJECTIVE_ANNUAL,
) -> OptimalAngleResult:
    """Busca, por grilla, la combinación tilt/azimut que maximiza la
    irradiación sobre el plano del panel (POA global, modelo isotrópico).

    `objective="annual"` maximiza el total anual (sistemas conectados a red);
    `objective="worst_month"` maximiza la irradiación media diaria del mes
    más desfavorable (sistemas aislados: da inclinaciones mayores, de
    invierno, y un arreglo más chico para cubrir ese mes).

    `azimuth_span_deg` limita la búsqueda a +/- ese rango alrededor de la
    orientación que mira al ecuador (sur en el hemisferio norte, norte en
    el sur), que es la óptima en el caso general para sistemas fijos.
    Con `refine=True` se hace una segunda pasada más fina alrededor del
    mejor punto encontrado. El resultado queda memorizado en la serie.
    """
    if objective not in (OBJECTIVE_ANNUAL, OBJECTIVE_WORST_MONTH):
        raise ValueError(f"Objetivo desconocido: {objective}")
    key = ("optimal_angle", tuple(tilt_range), azimuth_span_deg, azimuth_step_deg, refine, objective)
    return weather.cached(
        key, lambda: _search(weather, tilt_range, azimuth_span_deg, azimuth_step_deg, refine, objective)
    )


def _search(weather, tilt_range, azimuth_span_deg, azimuth_step_deg, refine, objective) -> OptimalAngleResult:
    grid = _PoaGrid(weather)
    center_azimuth = _equator_facing_azimuth(weather.site.latitude)

    tilt_min, tilt_max, tilt_step = tilt_range
    tilts = np.arange(tilt_min, tilt_max + tilt_step / 2, tilt_step)
    azimuths = np.arange(
        center_azimuth - azimuth_span_deg,
        center_azimuth + azimuth_span_deg + azimuth_step_deg / 2,
        azimuth_step_deg,
    )
    azimuths = np.mod(azimuths, 360.0)

    best = _grid_search(grid, tilts, azimuths, objective)

    if refine:
        fine_tilts = np.arange(
            max(0.0, best.tilt_deg - 5), min(90.0, best.tilt_deg + 5) + 0.5, 1.0
        )
        fine_azimuths = np.arange(best.azimuth_deg - 10, best.azimuth_deg + 10 + 1, 2.0)
        fine_azimuths = np.mod(fine_azimuths, 360.0)
        best = _grid_search(grid, fine_tilts, fine_azimuths, objective)

    return best


def _grid_search(grid: _PoaGrid, tilts: np.ndarray, azimuths: np.ndarray, objective: str) -> OptimalAngleResult:
    annual, worst, target = grid.score(tilts, azimuths, objective)
    # argmax devuelve el primer máximo recorriendo inclinación y después
    # azimut: el mismo desempate que el recorrido anidado original.
    i, j = np.unravel_index(int(np.argmax(target)), target.shape)
    return OptimalAngleResult(
        tilt_deg=float(tilts[i]),
        azimuth_deg=float(azimuths[j]),
        annual_poa_kwh_m2=float(annual[i, j]),
        worst_month_poa_kwh_m2_day=float(worst[i, j]) if objective == OBJECTIVE_WORST_MONTH else None,
    )
