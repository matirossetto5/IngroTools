"""Panel que muestra datos solares y atmosféricos del sitio (irradiación,
temperatura, viento) apenas se elige una ubicación, descargando el TMY de
PVGIS en un hilo aparte para no bloquear la UI."""

from __future__ import annotations

from PySide6.QtCore import QThread, QTimer, Signal
from PySide6.QtWidgets import QLabel, QVBoxLayout, QWidget

from engine.climate.optimal_angle import find_optimal_tilt_azimuth
from engine.climate.weather import load_pvgis_tmy, summarize_climate
from engine.formatting import num
from engine.models.site import Site
from ui.state import climate_key

_DEBOUNCE_MS = 900

_RUNNING: set[QThread] = set()
"""Descargas en curso: se mantienen vivas hasta terminar aunque el diálogo que
las pidió ya se haya cerrado (destruir un QThread corriendo cierra la app)."""


class _WeatherFetchThread(QThread):
    succeeded = Signal(object, object)
    failed = Signal(str)

    def __init__(self, site: Site, parent=None):
        super().__init__(parent)
        self._site = site

    def run(self) -> None:
        try:
            weather = load_pvgis_tmy(self._site)
            optimal = find_optimal_tilt_azimuth(weather)
        except Exception as exc:  # noqa: BLE001 - la descarga puede fallar de muchas formas (red, timeout, HTTP)
            self.failed.emit(str(exc))
            return
        self.succeeded.emit(weather, optimal)


class SiteWeatherPanel(QWidget):
    """Muestra irradiación anual, temperatura y viento típicos del sitio.
    Llamar a `request(site)` cada vez que cambie la ubicación; las
    solicitudes se debounce y las respuestas fuera de orden se descartan."""

    def __init__(self, parent=None, state=None):
        super().__init__(parent)
        self._state = state
        """`AppState` opcional: si se pasa, se reusa y se guarda el clima descargado."""
        self._closed = False
        self._generation = 0
        self._pending_site: Site | None = None
        self._threads: list[_WeatherFetchThread] = []

        self.status_label = QLabel("Elegí una ubicación en el mapa para ver los datos solares y atmosféricos.")
        self.status_label.setObjectName("weatherStatus")
        self.status_label.setWordWrap(True)

        self.stats_label = QLabel("")
        self.stats_label.setObjectName("weatherStats")
        self.stats_label.setWordWrap(True)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(2)
        layout.addWidget(self.status_label)
        layout.addWidget(self.stats_label)

        self._debounce_timer = QTimer(self)
        self._debounce_timer.setSingleShot(True)
        self._debounce_timer.timeout.connect(self._fire_request)

    def request(self, site: Site) -> None:
        if self._closed:
            return
        self._generation += 1
        self._pending_site = site
        cached = self._state.climate_cache.get(climate_key(site)) if self._state is not None else None
        if cached is not None:
            self._debounce_timer.stop()
            weather, optimal = cached
            self._show(weather, optimal or find_optimal_tilt_azimuth(weather))
            return
        self.status_label.setText(
            f"Descargando datos climáticos (PVGIS) para {site.latitude:.4f}, {site.longitude:.4f}…"
        )
        self.stats_label.setText("")
        self._debounce_timer.start(_DEBOUNCE_MS)

    def shutdown(self) -> None:
        """Llamar al cerrar el diálogo: se ignoran las respuestas pendientes."""
        self._closed = True
        self._generation += 1
        self._debounce_timer.stop()

    def _fire_request(self) -> None:
        if self._pending_site is None or self._closed:
            return
        generation = self._generation
        thread = _WeatherFetchThread(self._pending_site)
        thread.succeeded.connect(lambda weather, optimal, g=generation: self._on_succeeded(weather, optimal, g))
        thread.failed.connect(lambda message, g=generation: self._on_failed(message, g))
        thread.finished.connect(lambda t=thread: self._cleanup(t))
        self._threads.append(thread)
        _RUNNING.add(thread)
        thread.start()

    def _cleanup(self, thread: _WeatherFetchThread) -> None:
        _RUNNING.discard(thread)
        if thread in self._threads:
            self._threads.remove(thread)

    def _on_succeeded(self, weather, optimal, generation: int) -> None:
        if self._state is not None:
            self._state.remember_weather(weather, optimal)  # vale aunque la respuesta llegue tarde
        if generation != self._generation or self._closed:
            return
        self._show(weather, optimal)

    def _show(self, weather, optimal) -> None:
        summary = summarize_climate(weather)
        peak_sun_hours = summary.annual_ghi_kwh_m2 / 365.0
        self.status_label.setText(f"Datos climáticos del sitio ({weather.source_label}):")
        self.stats_label.setText(
            f"Irradiación global horizontal: {num(summary.annual_ghi_kwh_m2)} kWh/m²/año   ·   "
            f"Directa normal: {num(summary.annual_dni_kwh_m2)} kWh/m²/año\n"
            f"Horas sol pico (HSP): {num(peak_sun_hours, 1)} h/día promedio\n"
            f"Inclinación/azimut óptimos: {num(optimal.tilt_deg)}° / {num(optimal.azimuth_deg)}°   "
            f"(irradiación sobre el plano: {num(optimal.annual_poa_kwh_m2)} kWh/m²/año)\n"
            f"Temperatura media: {num(summary.avg_temp_c, 1)} °C   "
            f"(mín {num(summary.min_temp_c, 1)} °C / máx {num(summary.max_temp_c, 1)} °C)\n"
            f"Viento medio: {num(summary.avg_wind_speed_ms, 1)} m/s"
        )

    def _on_failed(self, message: str, generation: int) -> None:
        if generation != self._generation or self._closed:
            return
        self.status_label.setText(f"No se pudieron descargar los datos climáticos ({message}).")
        self.stats_label.setText("")
