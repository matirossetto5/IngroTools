"""Panel que muestra datos solares y atmosféricos del sitio (irradiación,
temperatura, viento) apenas se elige una ubicación, descargando el TMY de
PVGIS en un hilo aparte para no bloquear la UI."""

from __future__ import annotations

from PySide6.QtCore import QThread, QTimer, Signal
from PySide6.QtWidgets import QLabel, QVBoxLayout, QWidget

from engine.climate.optimal_angle import find_optimal_tilt_azimuth
from engine.climate.weather import load_pvgis_tmy, summarize_climate
from engine.models.site import Site

_DEBOUNCE_MS = 900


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

    def __init__(self, parent=None):
        super().__init__(parent)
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
        self._generation += 1
        self._pending_site = site
        self.status_label.setText(
            f"Descargando datos climáticos (PVGIS) para {site.latitude:.4f}, {site.longitude:.4f}…"
        )
        self.stats_label.setText("")
        self._debounce_timer.start(_DEBOUNCE_MS)

    def _fire_request(self) -> None:
        if self._pending_site is None:
            return
        generation = self._generation
        thread = _WeatherFetchThread(self._pending_site)
        thread.succeeded.connect(lambda weather, optimal, g=generation: self._on_succeeded(weather, optimal, g))
        thread.failed.connect(lambda message, g=generation: self._on_failed(message, g))
        thread.finished.connect(lambda t=thread: self._cleanup(t))
        self._threads.append(thread)
        thread.start()

    def _cleanup(self, thread: _WeatherFetchThread) -> None:
        if thread in self._threads:
            self._threads.remove(thread)

    def _on_succeeded(self, weather, optimal, generation: int) -> None:
        if generation != self._generation:
            return
        summary = summarize_climate(weather)
        peak_sun_hours = summary.annual_ghi_kwh_m2 / 365.0
        self.status_label.setText(f"Datos climáticos del sitio ({_source_label(summary.source)}):")
        self.stats_label.setText(
            f"Irradiación global horizontal: {summary.annual_ghi_kwh_m2:,.0f} kWh/m²/año   ·   "
            f"Directa normal: {summary.annual_dni_kwh_m2:,.0f} kWh/m²/año\n"
            f"Horas sol pico (HSP): {peak_sun_hours:.1f} h/día promedio\n"
            f"Inclinación/azimut óptimos: {optimal.tilt_deg:.0f}° / {optimal.azimuth_deg:.0f}°   "
            f"(irradiación sobre el plano: {optimal.annual_poa_kwh_m2:,.0f} kWh/m²/año)\n"
            f"Temperatura media: {summary.avg_temp_c:.1f} °C   "
            f"(mín {summary.min_temp_c:.1f} °C / máx {summary.max_temp_c:.1f} °C)\n"
            f"Viento medio: {summary.avg_wind_speed_ms:.1f} m/s"
        )

    def _on_failed(self, message: str, generation: int) -> None:
        if generation != self._generation:
            return
        self.status_label.setText(f"No se pudieron descargar los datos climáticos ({message}).")
        self.stats_label.setText("")


def _source_label(source: str) -> str:
    return "PVGIS, año meteorológico típico" if source == "pvgis_tmy" else source
