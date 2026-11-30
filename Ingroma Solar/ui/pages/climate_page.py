"""Pestaña de clima: datos solares y atmosféricos del sitio del proyecto
abierto (irradiación, temperatura, viento) con gráficos y tablas mensuales.
Descarga el año meteorológico típico de PVGIS en un hilo aparte."""

from __future__ import annotations

import csv
from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import QThread, Signal
from PySide6.QtWidgets import (
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from engine.climate import (
    MONTH_NAMES,
    MONTHLY_HEADERS,
    WeatherSeries,
    find_optimal_tilt_azimuth,
    hourly_matrix,
    load_pvgis_tmy,
    monthly_climate,
    summarize_climate,
)
from engine.diagrams.charts import MONTH_LABELS, bar_chart_svg, heatmap_svg, line_chart_svg
from engine.formatting import num
from engine.models.site import Site
from ui.state import AppState, climate_key
from ui.widgets.data_table import ResultsTable
from ui.widgets.svg_chart import SvgChart

_TYPICAL_DAY_MONTHS = (0, 3, 6, 9)  # enero, abril, julio, octubre: un mes por estación
_HOUR_LABELS = [f"{h} h" for h in range(24)]


def _default_loader(site: Site):
    weather = load_pvgis_tmy(site)
    return weather, find_optimal_tilt_azimuth(weather)


class _ClimateFetchThread(QThread):
    succeeded = Signal(object, object)
    failed = Signal(str)

    def __init__(self, site: Site, loader: Callable, parent=None):
        super().__init__(parent)
        self._site = site
        self._loader = loader

    def run(self) -> None:
        try:
            weather, optimal = self._loader(self._site)
        except Exception as exc:  # noqa: BLE001 - la descarga puede fallar de muchas formas (red, timeout, HTTP)
            self.failed.emit(str(exc))
            return
        self.succeeded.emit(weather, optimal)


class ClimatePage(QWidget):
    def __init__(self, state: AppState, loader: Callable | None = None, parent=None):
        super().__init__(parent)
        self._state = state
        self._loader = loader or _default_loader
        self._generation = 0
        self._threads: list[_ClimateFetchThread] = []
        self._shown_key: tuple[float, float] | None = None
        self._monthly = None

        header = QLabel("Clima del sitio")
        header.setObjectName("pageHeader")
        self.project_label = QLabel("")
        self.project_label.setObjectName("pageSubheader")
        self.project_label.setWordWrap(True)
        self.status_label = QLabel("")
        self.status_label.setWordWrap(True)

        self.reload_button = QPushButton("Actualizar datos")
        self.reload_button.setToolTip("Vuelve a descargar los datos climáticos de PVGIS para esta ubicación.")
        self.reload_button.clicked.connect(lambda: self.load(force=True))
        self.export_button = QPushButton("Exportar tabla mensual (CSV)")
        self.export_button.clicked.connect(self._export_csv)
        self.export_button.setEnabled(False)
        buttons = QHBoxLayout()
        buttons.addWidget(self.status_label, stretch=1)
        buttons.addWidget(self.reload_button)
        buttons.addWidget(self.export_button)

        self.summary_table = ResultsTable()
        self.irradiation_chart = SvgChart()
        self.temperature_chart = SvgChart()
        self.wind_chart = SvgChart()
        self.typical_day_chart = SvgChart()
        self.ghi_heatmap = SvgChart()
        self.temp_heatmap = SvgChart()
        self.monthly_table = ResultsTable()
        self._sections: list[tuple[QLabel, list[QWidget]]] = []

        content = QWidget()
        layout = QVBoxLayout(content)
        for title, widgets in (
            ("Resumen anual", [self.summary_table]),
            ("Irradiación mensual", [self.irradiation_chart]),
            ("Temperatura del aire por mes", [self.temperature_chart]),
            ("Viento medio por mes", [self.wind_chart]),
            ("Día típico de irradiancia global por estación", [self.typical_day_chart]),
            ("Irradiancia global por mes y hora del día [W/m²]", [self.ghi_heatmap]),
            ("Temperatura por mes y hora del día [°C]", [self.temp_heatmap]),
            ("Tabla mensual", [self.monthly_table]),
        ):
            label = QLabel(title)
            label.setStyleSheet("font-weight: bold; font-size: 14px; margin-top: 10px;")
            label.setVisible(False)
            layout.addWidget(label)
            for widget in widgets:
                layout.addWidget(widget)
            self._sections.append((label, widgets))
        layout.addStretch()
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(content)

        outer = QVBoxLayout(self)
        outer.addWidget(header)
        outer.addWidget(self.project_label)
        outer.addLayout(buttons)
        outer.addWidget(scroll, stretch=1)
        self.set_project(state.current_project)

    # --- API ------------------------------------------------------------

    def set_project(self, project) -> None:
        """Llamar al abrir otro proyecto o al editar su ubicación."""
        if project is None:
            self.project_label.setText("Abrí un proyecto desde la pestaña Proyectos para ver el clima de su ubicación.")
            self.status_label.setText("")
            self._clear()
            return
        site = project.site
        self.project_label.setText(
            f"Sitio: {site.name}  |  Latitud {site.latitude:.4f}, longitud {site.longitude:.4f}  |  "
            f"Altitud {num(site.altitude_m)} m"
        )
        if self._shown_key != climate_key(site):
            self._clear()
            self.status_label.setText("Los datos se descargan al abrir esta pestaña.")
        self.reload_button.setEnabled(True)

    def load(self, force: bool = False) -> None:
        """Muestra el clima del proyecto abierto: usa el ya descargado, o lo baja de PVGIS."""
        project = self._state.current_project
        if project is None:
            return
        site = project.site
        key = climate_key(site)
        if not force and key in self._state.climate_cache:
            weather, optimal = self._state.climate_cache[key]
            self.show_weather(weather, optimal)
            return
        self._generation += 1
        generation = self._generation
        self.status_label.setText(f"Descargando datos climáticos de PVGIS para {site.latitude:.4f}, {site.longitude:.4f}…")
        self.reload_button.setEnabled(False)
        thread = _ClimateFetchThread(site, self._loader, self)
        thread.succeeded.connect(lambda weather, optimal: self._on_fetched(generation, key, weather, optimal))
        thread.failed.connect(lambda message: self._on_failed(generation, message))
        thread.finished.connect(lambda t=thread: self._threads.remove(t) if t in self._threads else None)
        self._threads.append(thread)
        thread.start()

    def show_weather(self, weather: WeatherSeries, optimal) -> None:
        """Dibuja todos los gráficos y tablas para una serie de clima ya cargada."""
        if optimal is None:  # lo bajó otra pantalla sin calcular el ángulo óptimo (~50 ms)
            optimal = find_optimal_tilt_azimuth(weather)
            self._state.remember_weather(weather, optimal)
        summary = summarize_climate(weather)
        monthly = self._monthly = monthly_climate(weather)
        self._shown_key = climate_key(weather.site)
        self.status_label.setText(f"Datos: {weather.source_label}.")
        self.reload_button.setEnabled(True)
        self.export_button.setEnabled(True)

        ghi_day = summary.annual_ghi_kwh_m2 / 365.0
        hsp = monthly.ghi_kwh_m2_day
        best, worst = MONTH_NAMES[hsp.index(max(hsp))], MONTH_NAMES[hsp.index(min(hsp))]
        pairs = [
            ("Irradiación global horizontal (GHI)", f"{num(summary.annual_ghi_kwh_m2)} kWh/m²/año"),
            ("Irradiación directa normal (DNI)", f"{num(summary.annual_dni_kwh_m2)} kWh/m²/año"),
            ("Irradiación difusa horizontal (DHI)", f"{num(summary.annual_dhi_kwh_m2)} kWh/m²/año"),
            ("Horas sol pico (HSP) promedio", f"{num(ghi_day, 2)} h/día"),
            ("Mes de mayor / menor HSP", f"{best} ({num(max(hsp), 1)}) / {worst} ({num(min(hsp), 1)}) kWh/m²/día"),
            ("Temperatura media anual", f"{num(summary.avg_temp_c, 1)} °C"),
            ("Temperatura mínima / máxima registrada", f"{num(summary.min_temp_c, 1)} °C / {num(summary.max_temp_c, 1)} °C"),
            ("Viento medio", f"{num(summary.avg_wind_speed_ms, 1)} m/s"),
        ]
        if optimal is not None:
            pairs += [
                ("Inclinación óptima", f"{num(optimal.tilt_deg)}°"),
                ("Azimut óptimo", f"{num(optimal.azimuth_deg)}° (0° = norte, 180° = sur)"),
                ("Irradiación anual sobre el plano óptimo", f"{num(optimal.annual_poa_kwh_m2)} kWh/m²/año"),
            ]
        self.summary_table.set_pairs(pairs, headers=("Dato", "Valor"))

        self.irradiation_chart.set_svg(bar_chart_svg(
            MONTH_LABELS, [("GHI", monthly.ghi_kwh_m2), ("DNI", monthly.dni_kwh_m2), ("DHI", monthly.dhi_kwh_m2)],
            title="Irradiación mensual", unit="kWh/m²", height=280,
        ))
        self.temperature_chart.set_svg(line_chart_svg(
            MONTH_LABELS, [("Máxima", monthly.temp_max_c), ("Media", monthly.temp_avg_c), ("Mínima", monthly.temp_min_c)],
            title="Temperatura del aire", unit="°C", height=260,
        ))
        self.wind_chart.set_svg(bar_chart_svg(
            MONTH_LABELS, [("Viento medio", monthly.wind_avg_ms)], title="Viento medio mensual", unit="m/s", height=220,
        ))
        ghi = hourly_matrix(weather, "ghi")
        self.typical_day_chart.set_svg(line_chart_svg(
            _HOUR_LABELS, [(MONTH_NAMES[m], ghi[m]) for m in _TYPICAL_DAY_MONTHS],
            title="Día típico de GHI", unit="W/m²", label_every=3, height=260,
        ))
        self.ghi_heatmap.set_svg(heatmap_svg(
            ghi, MONTH_LABELS, _HOUR_LABELS, title="GHI por mes y hora", unit="W/m²", height=300,
        ))
        self.temp_heatmap.set_svg(heatmap_svg(
            hourly_matrix(weather, "temp_air"), MONTH_LABELS, _HOUR_LABELS, title="Temperatura por mes y hora",
            unit="°C", height=300,
        ))
        self.monthly_table.set_rows(MONTHLY_HEADERS, monthly.rows())
        for label, _ in self._sections:
            label.setVisible(True)

    def monthly_rows(self) -> list[list[str]]:
        return self._monthly.rows() if self._monthly is not None else []

    # --- eventos de la ventana ------------------------------------------

    def showEvent(self, event) -> None:
        super().showEvent(event)
        project = self._state.current_project
        if project is not None and self._shown_key != climate_key(project.site) and not self._threads:
            self.load()

    def closeEvent(self, event) -> None:
        for thread in list(self._threads):
            thread.wait(2000)
        super().closeEvent(event)

    # --- internos -------------------------------------------------------

    def _clear(self) -> None:
        self._shown_key = None
        self._monthly = None
        self.export_button.setEnabled(False)
        for label, widgets in self._sections:
            label.setVisible(False)
            for widget in widgets:
                if isinstance(widget, SvgChart):
                    widget.set_svg(None)
                else:
                    widget.setRowCount(0)
                    widget.setVisible(False)

    def _on_fetched(self, generation: int, key: tuple[float, float], weather, optimal) -> None:
        self._state.remember_weather(weather, optimal)
        if generation != self._generation:
            return
        self.show_weather(weather, optimal)

    def _on_failed(self, generation: int, message: str) -> None:
        if generation != self._generation:
            return
        self.reload_button.setEnabled(True)
        self.status_label.setText(
            f"No se pudieron descargar los datos climáticos ({message}). Revisá la conexión y tocá “Actualizar datos”."
        )

    def _export_csv(self) -> None:
        if self._monthly is None:
            return
        path_str, _ = QFileDialog.getSaveFileName(self, "Exportar tabla mensual", "clima_mensual.csv", "CSV (*.csv)")
        if not path_str:
            return
        try:
            with Path(path_str).open("w", newline="", encoding="utf-8-sig") as handle:
                writer = csv.writer(handle, delimiter=";")
                writer.writerow(MONTHLY_HEADERS)
                writer.writerows(self._monthly.rows())
        except OSError as exc:
            QMessageBox.critical(self, "No se pudo exportar", str(exc))
