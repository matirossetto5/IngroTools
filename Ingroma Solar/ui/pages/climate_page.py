"""Pestaña de clima: datos solares y atmosféricos del sitio del proyecto
abierto (irradiación, temperatura, viento) con gráficos y tablas mensuales.
Descarga el año meteorológico típico de PVGIS (o el de NASA POWER, o lee un
TMY propio en CSV) en un hilo aparte y compara las dos fuentes satelitales."""

from __future__ import annotations

import csv
from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import QThread, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QHBoxLayout,
    QInputDialog,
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
    WeatherFileError,
    WeatherSeries,
    compare_climate_sources,
    find_optimal_tilt_azimuth,
    hourly_matrix,
    load_custom_tmy,
    load_nasa_power_tmy,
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


_SOURCES = (("pvgis", "PVGIS (TMY)"), ("nasa", "NASA POWER (año típico)"))
_SOURCE_BY_WEATHER = {"pvgis_tmy": 0, "nasa_power": 1}
_COMMON_TIMEZONES = (
    "America/Argentina/Buenos_Aires",
    "America/Montevideo",
    "America/Santiago",
    "America/Asuncion",
    "America/Sao_Paulo",
    "America/Lima",
    "America/Bogota",
    "UTC",
)


def _default_loader(site: Site):
    weather = load_pvgis_tmy(site)
    return weather, find_optimal_tilt_azimuth(weather)


def _default_nasa_loader(site: Site):
    weather = load_nasa_power_tmy(site)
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
    def __init__(
        self,
        state: AppState,
        loader: Callable | None = None,
        nasa_loader: Callable | None = None,
        parent=None,
    ):
        super().__init__(parent)
        self._state = state
        self._loader = loader or _default_loader
        self._nasa_loader = nasa_loader or _default_nasa_loader
        self._adopt_next = False
        self._comparison_generation = 0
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

        self.source_combo = QComboBox()
        for key, label in _SOURCES:
            self.source_combo.addItem(label, key)
        self.source_combo.setToolTip(
            "Fuente de los datos climáticos del proyecto. La elegida es la que usa el diseño y la simulación."
        )
        self.source_combo.activated.connect(self._on_source_chosen)
        self.reload_button = QPushButton("Actualizar datos")
        self.reload_button.setToolTip("Vuelve a descargar los datos climáticos de la fuente elegida para esta ubicación.")
        self.reload_button.clicked.connect(lambda: self.load(force=True))
        self.custom_button = QPushButton("Usar TMY propio (CSV)…")
        self.custom_button.setToolTip(
            "Carga un año meteorológico típico propio: columnas time, ghi, dni, dhi, temp_air, wind_speed "
            "(la hora se interpreta en la zona horaria que elijas)."
        )
        self.custom_button.clicked.connect(self._choose_custom_file)
        self.compare_button = QPushButton("Comparar PVGIS y NASA")
        self.compare_button.setToolTip("Baja las dos fuentes y muestra la diferencia anual de irradiación y temperatura.")
        self.compare_button.clicked.connect(self.compare_sources)
        self.export_button = QPushButton("Exportar tabla mensual (CSV)")
        self.export_button.clicked.connect(self._export_csv)
        self.export_button.setEnabled(False)
        buttons = QHBoxLayout()
        buttons.addWidget(self.status_label, stretch=1)
        buttons.addWidget(QLabel("Fuente:"))
        buttons.addWidget(self.source_combo)
        buttons.addWidget(self.custom_button)
        buttons.addWidget(self.compare_button)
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
        self.comparison_table = ResultsTable()
        self.comparison_chart = SvgChart()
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
        self.comparison_label = QLabel("Comparación de fuentes (PVGIS y NASA POWER)")
        self.comparison_label.setStyleSheet("font-weight: bold; font-size: 14px; margin-top: 10px;")
        self.comparison_note = QLabel("")
        self.comparison_note.setWordWrap(True)
        for widget in (self.comparison_label, self.comparison_note, self.comparison_table, self.comparison_chart):
            widget.setVisible(False)
            layout.addWidget(widget)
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

    @property
    def source_key(self) -> str:
        """Fuente elegida en el selector: "pvgis" o "nasa"."""
        return self.source_combo.currentData() or "pvgis"

    def load(self, force: bool = False) -> None:
        """Muestra el clima del proyecto abierto: usa el ya descargado, o lo baja de la fuente elegida."""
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
        source_name = dict(_SOURCES)[self.source_key]
        self.status_label.setText(
            f"Descargando datos climáticos de {source_name} para {site.latitude:.4f}, {site.longitude:.4f}…"
        )
        self.reload_button.setEnabled(False)
        self.source_combo.setEnabled(False)
        loader = self._nasa_loader if self.source_key == "nasa" else self._loader
        thread = _ClimateFetchThread(site, loader, self)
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
        self._show_source_in_combo(weather.source)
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
        self._comparison_generation += 1
        for widget in (self.comparison_label, self.comparison_note, self.comparison_table, self.comparison_chart):
            widget.setVisible(False)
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
        if generation != self._generation:
            self._state.remember_weather(weather, optimal)
            return
        # una fuente elegida a mano pasa a ser el clima del proyecto en todas las pestañas
        if self._adopt_next:
            self._adopt_next = False
            self._state.adopt_weather(weather, optimal)
        else:
            self._state.remember_weather(weather, optimal)
        self.source_combo.setEnabled(True)
        self.show_weather(weather, optimal)

    def _on_failed(self, generation: int, message: str) -> None:
        if generation != self._generation:
            return
        self._adopt_next = False
        self.reload_button.setEnabled(True)
        self.source_combo.setEnabled(True)
        shown = self._state.climate_cache.get(self._shown_key) if self._shown_key else None
        if shown is not None:
            self._show_source_in_combo(shown[0].source)
        self.status_label.setText(
            f"No se pudieron descargar los datos climáticos ({message}). "
            "Revisá la conexión y tocá “Actualizar datos”."
        )

    def _show_source_in_combo(self, source: str) -> None:
        """Refleja en el selector la fuente de la serie mostrada, sin disparar una descarga.
        Un TMY propio no es una opción del selector: queda en blanco."""
        index = _SOURCE_BY_WEATHER.get(source, -1)
        self.source_combo.blockSignals(True)
        self.source_combo.setCurrentIndex(index)
        self.source_combo.blockSignals(False)

    def _on_source_chosen(self, _index: int) -> None:
        """El usuario cambió la fuente: se baja y pasa a ser la del proyecto."""
        if self._state.current_project is None:
            return
        self._adopt_next = True
        self.load(force=True)

    # --- TMY propio -----------------------------------------------------

    def load_custom_file(self, path: str | Path, timezone: str | None = None) -> str | None:
        """Carga un CSV propio como clima del proyecto. Devuelve `None` si salió bien o el
        mensaje de qué corregir en el archivo."""
        project = self._state.current_project
        if project is None:
            return "Abrí un proyecto primero."
        try:
            weather = load_custom_tmy(path, project.site, timezone=timezone)
            optimal = find_optimal_tilt_azimuth(weather)
        except WeatherFileError as exc:
            return str(exc)
        self._generation += 1  # descarta una descarga en curso: manda el archivo
        self._state.adopt_weather(weather, optimal)
        self.show_weather(weather, optimal)
        self.status_label.setText(
            f"Datos: {weather.source_label}, hora local {weather.metadata.get('timezone', '')}."
        )
        return None

    def _choose_custom_file(self) -> None:
        project = self._state.current_project
        if project is None:
            return
        path_str, _ = QFileDialog.getOpenFileName(self, "TMY propio", "", "CSV (*.csv);;Todos los archivos (*)")
        if not path_str:
            return
        zones = list(_COMMON_TIMEZONES)
        default = project.site.timezone or zones[0]
        if default not in zones:
            zones.insert(0, default)
        zone, accepted = QInputDialog.getItem(
            self,
            "Zona horaria del archivo",
            "Zona horaria en la que está escrita la columna «time»\n(si el archivo está en UTC, elegí UTC):",
            zones,
            zones.index(default),
            True,
        )
        if not accepted:
            return
        error = self.load_custom_file(path_str, zone.strip())
        if error:
            QMessageBox.warning(self, "No se pudo usar el archivo", error)

    # --- comparación de fuentes -----------------------------------------

    def compare_sources(self) -> None:
        """Baja PVGIS y NASA POWER (del caché en disco si ya están) y muestra la diferencia anual."""
        project = self._state.current_project
        if project is None:
            return
        self._comparison_generation += 1
        generation = self._comparison_generation
        self.status_label.setText("Descargando PVGIS y NASA POWER para compararlos…")
        self.compare_button.setEnabled(False)

        def both(site: Site):
            return self._loader(site)[0], self._nasa_loader(site)[0]

        thread = _ClimateFetchThread(project.site, both, self)
        thread.succeeded.connect(lambda pvgis, nasa: self._on_compared(generation, pvgis, nasa))
        thread.failed.connect(lambda message: self._on_compare_failed(generation, message))
        thread.finished.connect(lambda t=thread: self._threads.remove(t) if t in self._threads else None)
        self._threads.append(thread)
        thread.start()

    def _on_compare_failed(self, generation: int, message: str) -> None:
        self.compare_button.setEnabled(True)
        if generation == self._comparison_generation:
            self.status_label.setText(f"No se pudieron comparar las fuentes ({message}).")

    def _on_compared(self, generation: int, pvgis: WeatherSeries, nasa: WeatherSeries) -> None:
        self.compare_button.setEnabled(True)
        if generation != self._comparison_generation:
            return
        self.show_comparison(pvgis, nasa)

    def show_comparison(self, pvgis: WeatherSeries, nasa: WeatherSeries) -> None:
        comparison = compare_climate_sources(pvgis, nasa)

        def row(label: str, ref: float, oth: float, diff: float | None, unit: str, decimals: int = 0):
            shown_diff = f"{diff:+.1f} %" if diff is not None else f"{oth - ref:+.1f} °C"
            return [label, f"{num(ref, decimals)} {unit}", f"{num(oth, decimals)} {unit}", shown_diff]

        ref, oth = comparison.reference, comparison.other
        self.comparison_table.set_rows(
            ["Dato", "PVGIS", "NASA POWER", "Diferencia (NASA vs PVGIS)"],
            [
                row("Irradiación global horizontal (GHI)", ref.annual_ghi_kwh_m2, oth.annual_ghi_kwh_m2,
                    comparison.ghi_diff_pct, "kWh/m²/año"),
                row("Irradiación directa normal (DNI)", ref.annual_dni_kwh_m2, oth.annual_dni_kwh_m2,
                    comparison.dni_diff_pct, "kWh/m²/año"),
                row("Irradiación difusa horizontal (DHI)", ref.annual_dhi_kwh_m2, oth.annual_dhi_kwh_m2,
                    comparison.dhi_diff_pct, "kWh/m²/año"),
                row("Temperatura media", ref.avg_temp_c, oth.avg_temp_c, None, "°C", 1),
            ],
        )
        self.comparison_chart.set_svg(bar_chart_svg(
            MONTH_LABELS,
            [("PVGIS", monthly_climate(pvgis).ghi_kwh_m2), ("NASA POWER", monthly_climate(nasa).ghi_kwh_m2)],
            title="Irradiación global mensual por fuente", unit="kWh/m²", height=260,
        ))
        gap = abs(comparison.ghi_diff_pct)
        self.comparison_note.setText(
            f"La irradiación global anual de NASA POWER difiere {comparison.ghi_diff_pct:+.1f} % de PVGIS. "
            + ("Es una diferencia normal entre bases satelitales." if gap <= 5 else
               "Es una diferencia grande: conviene contrastar con una medición local antes de dimensionar.")
        )
        for widget in (self.comparison_label, self.comparison_note, self.comparison_table, self.comparison_chart):
            widget.setVisible(True)
        self.status_label.setText("Comparación de fuentes lista (abajo del todo).")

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
