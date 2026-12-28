"""Pestaña de diseño: recorre el pipeline completo del motor para el
proyecto seleccionado — catálogo, consumo, dimensionamiento, simulación,
análisis económico, cumplimiento normativo y generación
de reporte (HTML y PDF).

Cubre los cinco tipos de instalación del motor (residencial, C&I,
utility-scale, aislado e híbrido): el tipo del proyecto decide qué
parámetros se piden en cada paso."""


from __future__ import annotations

import pandas as pd
from PySide6.QtCore import Qt, QThread, QTimer, Signal
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from engine.climate.weather import WeatherSeries, load_pvgis_tmy
from engine.models.enums import InstallationType
from engine.reports.summaries import (
    INSTALLATION_LABELS,
)
from engine.simulation import (
    LossParameters,
    ThermalMounting,
)
from ui.pages.design_steps.calc_state import CalcStateMixin
from ui.pages.design_steps.catalog import CatalogMixin
from ui.pages.design_steps.common import (
    _CALC_BUTTONS,
    _CALC_ORDER,
    _INPUTS_SAVE_DELAY_MS,
    _same_location,
)
from ui.pages.design_steps.compliance import ComplianceMixin
from ui.pages.design_steps.consumption import ConsumptionMixin
from ui.pages.design_steps.economics import EconomicsMixin
from ui.pages.design_steps.preliminary import PreliminaryMixin
from ui.pages.design_steps.report import ReportMixin
from ui.pages.design_steps.scenarios import ScenariosMixin
from ui.pages.design_steps.simulation import SimulationMixin
from ui.pages.design_steps.sizing import SizingMixin
from ui.state import AppState
from ui.widgets import background
from ui.widgets.status_banner import PENDING, KpiRow, StatusBanner
from ui.widgets.stepper import Stepper


class _WeatherFetchWorker(QThread):
    """Descarga el TMY de PVGIS en un hilo aparte para no congelar la UI.
    Si falla, entrega igualmente una estimación de cielo despejado."""

    succeeded = Signal(object)
    failed = Signal(object, str)

    def __init__(self, site, parent=None):
        super().__init__(parent)
        self._site = site

    def run(self) -> None:
        try:
            weather = load_pvgis_tmy(self._site)
        except Exception as exc:
            self.failed.emit(_synthetic_clearsky_weather(self._site), str(exc))
            return
        self.succeeded.emit(weather)


class DesignPage(
    CalcStateMixin,
    PreliminaryMixin,
    CatalogMixin,
    ConsumptionMixin,
    SizingMixin,
    SimulationMixin,
    EconomicsMixin,
    ComplianceMixin,
    ReportMixin,
    ScenariosMixin,
    QWidget,
):
    """Pestaña de diseño: orquesta los pasos (cada uno vive en `ui/pages/design_steps/`)."""

    pdf_finished = Signal(str, bool)

    def __init__(self, state: AppState, parent=None):
        super().__init__(parent)
        self._state = state
        self._loading_consumption = False
        self._losses = LossParameters()
        self._pdf_page = None
        self._wiring_from_cables = False
        self._thermal_used: ThermalMounting | None = None
        self._sky_used: str | None = None
        self._evaluate_for_client = None
        self._production_by_year = None

        header = QLabel("Diseño del proyecto")
        header.setObjectName("pageHeader")
        self.project_label = QLabel("Ningún proyecto seleccionado. Abrilo desde la pestaña Proyectos.")
        self.project_label.setObjectName("pageSubheader")
        self.project_label.setWordWrap(True)

        self._banners = {
            key: StatusBanner(f"Sin calcular. Presioná «{_CALC_BUTTONS[key]}» para ver los resultados.")
            for key in _CALC_ORDER
        }
        self.sizing_kpis, self.simulation_kpis, self.economics_kpis = KpiRow(), KpiRow(), KpiRow()

        self.stepper = Stepper()
        self.stepper.add_step("Predimensionado", self._build_preliminary_step())
        self.stepper.add_step("Catálogo", self._build_catalog_step())
        self.stepper.add_step("Consumo", self._build_consumption_step())
        self.stepper.add_step("Dimensionamiento", self._build_sizing_step())
        self.stepper.add_step("Simulación", self._build_simulation_step())
        self.stepper.add_step("Economía", self._build_economics_step())
        self.stepper.add_step("Normativa", self._build_compliance_step())
        self.stepper.add_step("Reporte", self._build_report_step())
        self._update_mode_visibility()
        self._watch_calc_inputs()
        self.stepper.go_to(0)

        self.results_text = QPlainTextEdit()
        self.results_text.setReadOnly(True)
        self.results_text.setMaximumHeight(150)

        outer = QVBoxLayout(self)
        outer.addWidget(header)
        outer.addWidget(self.project_label)
        outer.addWidget(self.stepper, stretch=1)
        # El registro repite lo que muestran tarjetas y tablas: queda plegado y
        # se abre a pedido (sirve para copiar el detalle o ver avisos viejos).
        self.results_toggle = QPushButton("Mostrar registro de cálculos")
        self.results_toggle.setObjectName("linkButton")
        self.results_toggle.setCheckable(True)
        self.results_toggle.toggled.connect(self._toggle_results_log)
        self.results_text.setVisible(False)
        log_row = QHBoxLayout()
        self.last_result_label = QLabel("")
        self.last_result_label.setObjectName("mutedLabel")
        self.last_result_label.setMinimumWidth(10)
        log_row.addWidget(self.results_toggle)
        log_row.addWidget(self.last_result_label, stretch=1)
        outer.addLayout(log_row)
        outer.addWidget(self.results_text)

        self._weather: WeatherSeries | None = None
        self._weather_serial = 0
        self._weather_thread: _WeatherFetchWorker | None = None

        # Datos de entrada que se guardan con el proyecto (ver `design_inputs`).
        self._restoring_inputs = False
        self._inputs_project = None
        self._input_defaults = self._collect_design_inputs()
        self._inputs_timer = QTimer(self)
        self._inputs_timer.setSingleShot(True)
        self._inputs_timer.setInterval(_INPUTS_SAVE_DELAY_MS)
        self._inputs_timer.timeout.connect(self.flush_design_inputs)
        self._watch_persisted_inputs()
        # Predimensionado y Dimensionamiento comparten la cobertura objetivo:
        # antes cada uno tenía la suya y daban resultados distintos sin aviso.
        self.prelim_coverage_spin.valueChanged.connect(
            lambda *_: self._sync_coverage(self.prelim_coverage_spin, self.coverage_spin)
        )
        self.coverage_spin.valueChanged.connect(
            lambda *_: self._sync_coverage(self.coverage_spin, self.prelim_coverage_spin)
        )
        # El paso Dimensionamiento muestra la misma cobertura junto al criterio.
        self.coverage_spin.valueChanged.connect(
            lambda *_: self._sync_coverage(self.coverage_spin, self.sizing_coverage_spin)
        )
        self.sizing_coverage_spin.valueChanged.connect(
            lambda *_: self._sync_coverage(self.sizing_coverage_spin, self.coverage_spin)
        )
        self._sync_coverage(self.coverage_spin, self.sizing_coverage_spin)

    def load_project(self) -> None:
        # Lo pendiente de guardar es del proyecto que se estaba viendo.
        self.flush_design_inputs()
        project = self._state.current_project
        if project is None:
            self.project_label.setText("Ningún proyecto seleccionado. Abrilo desde la pestaña Proyectos.")
        else:
            self.project_label.setText(
                f"Proyecto: {project.name}  |  Sitio: {project.site.name} "
                f"({project.site.latitude:.4f}, {project.site.longitude:.4f})  |  "
                f"Tipo: {INSTALLATION_LABELS.get(project.installation_type, project.installation_type.value)}"
            )
        self._weather = None
        self.results_text.clear()
        self.last_result_label.setText("")
        self._clear_electrical()
        self.compliance_list.clear()
        self._clear_results()
        self._load_consumption(project)
        self._update_mode_visibility()
        self._prelim_kwp = None
        self._restore_design_inputs(project)
        self._on_recommendation_criteria_changed()
        self._refresh_scenarios()
        if project is not None and "thermal_mounting_combo" not in (project.design_inputs or {}):
            self._set_default_thermal_mounting(project.installation_type)
        saved = project.design_inputs or {} if project is not None else {}
        if project is not None and "sizing_criterion_combo" not in saved and saved.get("target_kwp_spin"):
            # Proyectos guardados antes de poder elegir el criterio: en C&I una
            # potencia objetivo cargada mandaba sobre la cobertura.
            self._restoring_inputs = True
            try:
                self.sizing_criterion_combo.setCurrentIndex(self.sizing_criterion_combo.findData("kwp"))
            finally:
                self._restoring_inputs = False
        self._sync_criterion_inputs()
        if project is not None and "drawing_mount_combo" not in (project.design_inputs or {}):
            self._set_default_drawing_mount(project.installation_type)
        self.stepper.go_to(0)

    def _sync_coverage(self, source, target) -> None:
        if abs(source.value() - target.value()) > 1e-9:
            target.setValue(source.value())

    def _toggle_results_log(self, shown: bool) -> None:
        self.results_text.setVisible(shown)
        self.results_toggle.setText("Ocultar registro de cálculos" if shown else "Mostrar registro de cálculos")

    def _set_default_thermal_mounting(self, installation_type: InstallationType) -> None:
        """Residencial, híbrido y C&I suelen ir sobre techo; parques y aislados, en estructura abierta."""
        on_roof = installation_type in (
            InstallationType.RESIDENTIAL, InstallationType.HYBRID, InstallationType.COMMERCIAL_INDUSTRIAL,
        )
        mounting = ThermalMounting.ROOF_VENTILATED if on_roof else ThermalMounting.OPEN_RACK
        self._restoring_inputs = True
        try:
            self.thermal_mounting_combo.setCurrentIndex(self.thermal_mounting_combo.findData(mounting.value))
        finally:
            self._restoring_inputs = False

    def _clear_results(self) -> None:
        """Vacía tablas y gráficos del proyecto anterior."""
        self.balance_chart.set_series([])
        self.balance_chart.setVisible(False)
        self.balance_label.setText("")
        for table in (self.sizing_table, self.calc_steps_table, self.methods_table, self.simulation_table, self.balance_table, self.loss_table,
                      self.economics_table, self.capex_table, self.schemes_table):
            table.setRowCount(0)
            table.setVisible(False)
        for chart in (self.unifilar_chart, self.layout_chart, self.destination_chart, self.coverage_chart,
                      self.daily_chart, self.heatmap_chart, self.capex_chart, self.cashflow_chart,
                      self.production_chart):
            chart.set_svg(None)
        for title in (self.unifilar_title, self.layout_title, self.calc_steps_title, *self._sim_titles.values(), *self._eco_titles.values()):
            title.setVisible(False)
        self.sizing_warning_label.setText("")
        for kpis in (self.sizing_kpis, self.simulation_kpis, self.economics_kpis):
            kpis.set_cards([])
        for key in _CALC_ORDER:
            self._set_calc_state(key, PENDING)

    def refresh_project_header(self) -> None:
        """Actualiza el encabezado con los datos del proyecto tras editarlo
        desde la pestaña Proyectos, sin reiniciar el diseño en curso. Si la
        ubicación del sitio cambió, se descarta el clima cacheado (se
        vuelve a descargar en el próximo paso que lo necesite)."""
        project = self._state.current_project
        if project is None:
            return
        self.project_label.setText(
            f"Proyecto: {project.name}  |  Sitio: {project.site.name} "
            f"({project.site.latitude:.4f}, {project.site.longitude:.4f})  |  "
            f"Tipo: {INSTALLATION_LABELS.get(project.installation_type, project.installation_type.value)}"
        )
        if self._weather is not None and not _same_location(self._weather.site, project.site):
            self._weather = None
        self._update_mode_visibility()

    # --- catálogo ------------------------------------------------------

    # --- pipeline de cálculo --------------------------------------------

    def _require_project(self):
        project = self._state.current_project
        if project is None:
            QMessageBox.warning(self, "Falta el proyecto", "Abrí un proyecto desde la pestaña Proyectos primero.")
        return project

    def _get_weather(self, project) -> WeatherSeries | None:
        """Clima del sitio sin descargar: el de esta página o el que ya bajó
        otra pantalla (diálogo del proyecto, pestaña Clima) para la misma
        ubicación. Un clima real reemplaza a una estimación de respaldo. La
        descarga se dispara en segundo plano desde `_run_sizing` (ver
        `_WeatherFetchWorker`) para no congelar la UI."""
        weather = self._weather
        if weather is not None and not _same_location(weather.site, project.site):
            weather = None
        if self._weather_serial != self._state.weather_choice_serial:
            # el usuario eligió otra fuente de clima (pestaña Clima): se adopta esa
            self._weather_serial = self._state.weather_choice_serial
            if self._state.cached_weather(project.site) is not None:
                weather = None
        if weather is None or weather.is_fallback:
            shared = self._state.cached_weather(project.site)
            if shared is not None:
                weather = shared
        self._weather = weather
        return weather

    def _run_preliminary_sizing(self) -> None:
        project = self._require_project()
        if project is None:
            return
        consumption = self.prelim_consumption_spin.value()
        coverage = self.prelim_coverage_spin.value()

        weather = self._get_weather(project)
        if weather is not None:
            self._perform_preliminary_sizing(consumption, coverage, weather)
            return

        self.prelim_button.setEnabled(False)
        self.prelim_button.setText("Descargando clima…")

        request_project_id = project.id
        thread = _WeatherFetchWorker(project.site)
        thread.succeeded.connect(
            lambda weather: self._on_prelim_weather_ready(request_project_id, consumption, coverage, weather, None)
        )
        thread.failed.connect(
            lambda weather, error: self._on_prelim_weather_ready(
                request_project_id, consumption, coverage, weather, error
            )
        )
        thread.finished.connect(lambda t=thread: self._cleanup_weather_thread(t))
        self._weather_thread = thread
        background.start(thread)

    def _run_sizing(self) -> None:
        project = self._require_project()
        if project is None:
            return
        panel_name = self.panel_combo.currentText()
        inverter_name = self.inverter_combo.currentText()
        if not panel_name or not inverter_name:
            QMessageBox.warning(self, "Falta elegir componentes", "Buscá y elegí un panel y un inversor primero.")
            return

        weather = self._get_weather(project)
        if weather is not None:
            self._perform_sizing(panel_name, inverter_name, weather)
            return

        self.size_button.setEnabled(False)
        self.size_button.setText("Descargando clima…")
        self._append_result("Descargando clima de PVGIS…")

        request_project_id = project.id
        thread = _WeatherFetchWorker(project.site)
        thread.succeeded.connect(
            lambda weather: self._on_weather_ready(request_project_id, panel_name, inverter_name, weather, None)
        )
        thread.failed.connect(
            lambda weather, error: self._on_weather_ready(
                request_project_id, panel_name, inverter_name, weather, error
            )
        )
        thread.finished.connect(lambda t=thread: self._cleanup_weather_thread(t))
        self._weather_thread = thread
        background.start(thread)

    def _cleanup_weather_thread(self, thread: _WeatherFetchWorker) -> None:
        if self._weather_thread is thread:
            self._weather_thread = None

    def _on_weather_ready(
        self, request_project_id, panel_name: str, inverter_name: str, weather: WeatherSeries, error: str | None
    ) -> None:
        self.size_button.setEnabled(True)
        self.size_button.setText("Calcular dimensionamiento")
        current_project = self._state.current_project
        if current_project is None or current_project.id != request_project_id:
            # El usuario cambió de proyecto mientras se descargaba el clima:
            # se descarta la respuesta para no mezclar datos de dos sitios.
            return
        self._weather = weather
        self._state.remember_weather(weather)
        if error:
            self._append_result(
                f"No se pudo descargar clima de PVGIS ({error}); usando estimación de cielo despejado. "
                "Podés reintentar la descarga desde la pestaña Clima → «Actualizar datos»."
            )
        else:
            self._append_result("Clima: TMY descargado de PVGIS.")
        self._perform_sizing(panel_name, inverter_name, weather)
        self._chain_after_sizing = False  # si el dimensionamiento falló, no queda pendiente

    def _recalculate_all(self) -> None:
        """Dimensionamiento, simulación y economía seguidos. Si hay que bajar el
        clima, la simulación y la economía corren al terminar la descarga."""
        self._chain_after_sizing = True
        self._run_sizing()
        if self._weather_thread is None:
            self._chain_after_sizing = False  # ya corrió (o el dimensionamiento falló)

    def _append_result(self, text: str) -> None:
        self.results_text.appendPlainText(text)
        last = next((line.strip() for line in reversed(text.splitlines()) if line.strip()), "")
        if last and not last.startswith("---"):
            metrics = self.last_result_label.fontMetrics()
            width = max(200, self.last_result_label.width())
            self.last_result_label.setText(metrics.elidedText(last, Qt.ElideRight, width))
            self.last_result_label.setToolTip(last)


def _synthetic_clearsky_weather(site) -> WeatherSeries:
    """Estimación rápida offline cuando no hay conexión a PVGIS: un año
    completo en cielo despejado, horario (con el motor vectorizado ya no hace
    falta bajar la resolución para que sea rápido). Sin nubes, sobrestima la
    producción: la UI y la memoria lo advierten."""
    from pvlib.location import Location

    location = Location(site.latitude, site.longitude, altitude=site.altitude_m)
    times = pd.date_range("2023-01-01", "2024-01-01", freq="1h", tz="UTC", inclusive="left")
    data = location.get_clearsky(times)
    data["temp_air"] = 20.0
    data["wind_speed"] = 2.0
    return WeatherSeries(data=data, source="clearsky_fallback", site=site)
