"""Pestaña de diseño: recorre el pipeline completo del motor para el
proyecto seleccionado — catálogo, dimensionamiento, simulación, análisis
económico, cumplimiento normativo y generación de reporte.

Por ahora cubre el caso residencial on-grid de punta a punta (Etapas 1-3,
6-10); C&I, utility-scale y off-grid usan el mismo motor y se agregan como
páginas adicionales siguiendo este mismo patrón."""

from __future__ import annotations

import datetime as dt
import webbrowser
from pathlib import Path

from PySide6.QtCore import QThread, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from engine.climate.weather import WeatherSeries, load_pvgis_tmy
from engine.consumption import build_load_series, compute_energy_balance
from engine.diagrams import (
    SingleLineDiagramData,
    build_inverter_datasheet,
    build_pv_module_datasheet,
    generate_panel_layout_svg,
    generate_single_line_diagram_svg,
)
from engine.financial import (
    CapexBreakdown,
    CompensationScheme,
    ElectricityTariff,
    OpexParameters,
    evaluate_project_economics,
)
from engine.regulations import DesignContext, get_regulation_package
from engine.reports import (
    BOMItem,
    CompanyProfile,
    TechnicalReportData,
    generate_technical_report_html,
)
from engine.simulation import (
    LossParameters,
    project_multi_year_production,
    run_hourly_simulation,
    summarize_annual_production,
)
from ui.branding import logo_data_uri
from ui.state import AppState
from ui.widgets.consumption_editor import ConsumptionEditor
from ui.widgets.monthly_chart import MonthlyBarChart
from ui.widgets.spinboxes import NoScrollDoubleSpinBox
from ui.widgets.stepper import Stepper

_COMPENSATION_LABELS = {
    CompensationScheme.SELF_CONSUMPTION_ONLY: "Solo autoconsumo",
    CompensationScheme.NET_BILLING: "Net billing (precio de inyección)",
    CompensationScheme.NET_METERING: "Net metering (1:1)",
}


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
        except Exception as exc:  # noqa: BLE001 - PVGIS puede fallar de formas muy variadas (red, timeout, HTTP)
            self.failed.emit(_synthetic_clearsky_weather(self._site), str(exc))
            return
        self.succeeded.emit(weather)


class DesignPage(QWidget):
    def __init__(self, state: AppState, parent=None):
        super().__init__(parent)
        self._state = state
        self._loading_consumption = False
        self._losses = LossParameters()

        header = QLabel("Diseño del proyecto")
        header.setObjectName("pageHeader")
        self.project_label = QLabel("Ningún proyecto seleccionado. Abrilo desde la pestaña Proyectos.")
        self.project_label.setObjectName("pageSubheader")
        self.project_label.setWordWrap(True)

        self.stepper = Stepper()
        self.stepper.add_step("Predimensionado", self._build_preliminary_step())
        self.stepper.add_step("Catálogo", self._build_catalog_step())
        self.stepper.add_step("Consumo", self._build_consumption_step())
        self.stepper.add_step("Dimensionamiento", self._build_sizing_step())
        self.stepper.add_step("Simulación", self._build_simulation_step())
        self.stepper.add_step("Economía", self._build_economics_step())
        self.stepper.add_step("Normativa", self._build_compliance_step())
        self.stepper.add_step("Reporte", self._build_report_step())
        self.stepper.go_to(0)

        self.results_text = QPlainTextEdit()
        self.results_text.setReadOnly(True)
        self.results_text.setMaximumHeight(150)

        outer = QVBoxLayout(self)
        outer.addWidget(header)
        outer.addWidget(self.project_label)
        outer.addWidget(self.stepper, stretch=1)
        outer.addWidget(QLabel("Registro de resultados:"))
        outer.addWidget(self.results_text)

        self._weather: WeatherSeries | None = None
        self._weather_thread: _WeatherFetchWorker | None = None

    # --- pasos del asistente -------------------------------------------

    def _build_preliminary_step(self) -> QWidget:
        container = QWidget()
        layout = QVBoxLayout(container)
        layout.addWidget(
            _step_intro(
                "Antes de armar el diseño completo, obtené una idea rápida de anteproyecto: potencia, "
                "cantidad de paneles, superficie y costo aproximado, a partir del consumo y el sitio del "
                "proyecto. Usa un panel genérico y valores de referencia, así que sirve para una primera "
                "estimación; el paso Dimensionamiento calcula el diseño detallado con el panel e inversor reales."
            )
        )

        form = QFormLayout()
        self.prelim_consumption_spin = NoScrollDoubleSpinBox()
        self.prelim_consumption_spin.setRange(1, 100_000_000)
        self.prelim_consumption_spin.setDecimals(0)
        self.prelim_consumption_spin.setSuffix(" kWh/año")
        self.prelim_consumption_spin.setValue(6000)
        form.addRow("Consumo anual estimado", self.prelim_consumption_spin)

        self.prelim_coverage_spin = NoScrollDoubleSpinBox()
        self.prelim_coverage_spin.setRange(0.05, 1.0)
        self.prelim_coverage_spin.setSingleStep(0.05)
        self.prelim_coverage_spin.setValue(0.8)
        form.addRow("Cobertura objetivo (0-1)", self.prelim_coverage_spin)
        layout.addLayout(form)

        self.prelim_button = QPushButton("Calcular predimensionado")
        self.prelim_button.setObjectName("primaryButton")
        self.prelim_button.clicked.connect(self._run_preliminary_sizing)
        layout.addWidget(self.prelim_button)

        self.prelim_result_label = QLabel("")
        self.prelim_result_label.setWordWrap(True)
        layout.addWidget(self.prelim_result_label)
        layout.addStretch()
        return _wrap_scroll(container)

    def _build_catalog_step(self) -> QWidget:
        container = QWidget()
        layout = QVBoxLayout(container)
        layout.addWidget(_step_intro("Elegí el panel solar y el inversor del catálogo para este proyecto."))
        layout.addWidget(self._build_catalog_group())
        layout.addStretch()
        return _wrap_scroll(container)

    def _build_consumption_step(self) -> QWidget:
        container = QWidget()
        layout = QVBoxLayout(container)
        layout.addWidget(_step_intro("Indicá el consumo anual del sitio y qué porcentaje querés cubrir con energía solar."))
        layout.addWidget(self._build_consumption_group())
        layout.addStretch()
        return _wrap_scroll(container)

    def _build_sizing_step(self) -> QWidget:
        container = QWidget()
        layout = QVBoxLayout(container)
        layout.addWidget(
            _step_intro("Con el catálogo y el consumo definidos, calculá cuántos paneles necesita el sistema.")
        )
        self.size_button = QPushButton("Calcular dimensionamiento")
        self.size_button.setObjectName("primaryButton")
        self.size_button.clicked.connect(self._run_sizing)
        layout.addWidget(self.size_button)
        layout.addStretch()
        return _wrap_scroll(container)

    def _build_simulation_step(self) -> QWidget:
        container = QWidget()
        layout = QVBoxLayout(container)
        layout.addWidget(_step_intro("Simulá la producción energética horaria a lo largo de un año típico."))
        self.simulate_button = QPushButton("Simular producción")
        self.simulate_button.setObjectName("primaryButton")
        self.simulate_button.clicked.connect(self._run_simulation)
        layout.addWidget(self.simulate_button)
        self.balance_chart = MonthlyBarChart()
        self.balance_label = QLabel("")
        self.balance_label.setWordWrap(True)
        layout.addWidget(self.balance_chart)
        layout.addWidget(self.balance_label)
        layout.addStretch()
        return _wrap_scroll(container)

    def _build_economics_step(self) -> QWidget:
        container = QWidget()
        layout = QVBoxLayout(container)
        layout.addWidget(_step_intro("Cargá los costos del proyecto y la tarifa eléctrica para evaluar su rentabilidad."))
        layout.addWidget(self._build_economic_group())
        self.economics_button = QPushButton("Calcular economía")
        self.economics_button.setObjectName("primaryButton")
        self.economics_button.clicked.connect(self._run_economics)
        layout.addWidget(self.economics_button)
        layout.addStretch()
        return _wrap_scroll(container)

    def _build_compliance_step(self) -> QWidget:
        container = QWidget()
        layout = QVBoxLayout(container)
        layout.addWidget(_step_intro("Revisá si el diseño cumple con la normativa vigente para el país del sitio."))
        layout.addWidget(self._build_structural_group())
        self.compliance_button = QPushButton("Chequear normativa")
        self.compliance_button.setObjectName("primaryButton")
        self.compliance_button.clicked.connect(self._run_compliance)
        layout.addWidget(self.compliance_button)
        self.compliance_list = QListWidget()
        layout.addWidget(QLabel("Cumplimiento normativo:"))
        layout.addWidget(self.compliance_list)
        return _wrap_scroll(container)

    def _build_structural_group(self) -> QGroupBox:
        """Datos estructurales del sitio (Etapa 5, CIRSOC/AEA): la velocidad
        de viento de diseño y la carga de nieve de diseño NO se calculan
        solas — salen del mapa normativo de viento/nieve del reglamento
        local para la ubicación del proyecto, y las carga el ingeniero
        responsable (igual que en IngroCZ/Ingrowind). Sin estos dos datos
        más una estructura de catálogo elegida, `_check_structural_loads`
        no tiene con qué verificar y no reporta nada (comportamiento previo
        de este proyecto, pero antes no había ni siquiera dónde cargarlos)."""
        group = QGroupBox("Estructura de montaje y cargas de diseño del sitio")
        form = QFormLayout(group)

        self.structure_combo = QComboBox()
        form.addRow("Estructura elegida", self.structure_combo)

        self.design_wind_speed_spin = NoScrollDoubleSpinBox()
        self.design_wind_speed_spin.setRange(0, 300)
        self.design_wind_speed_spin.setSingleStep(1)
        self.design_wind_speed_spin.setSuffix(" km/h")
        self.design_wind_speed_spin.setSpecialValueText("(sin definir)")
        form.addRow("Velocidad de viento de diseño", self.design_wind_speed_spin)

        self.design_snow_load_spin = NoScrollDoubleSpinBox()
        self.design_snow_load_spin.setRange(0, 500)
        self.design_snow_load_spin.setSingleStep(5)
        self.design_snow_load_spin.setSuffix(" kg/m²")
        self.design_snow_load_spin.setSpecialValueText("(sin definir)")
        form.addRow("Carga de nieve de diseño", self.design_snow_load_spin)

        return group

    def _build_report_step(self) -> QWidget:
        container = QWidget()
        layout = QVBoxLayout(container)
        layout.addWidget(_step_intro("Generá la memoria técnica en HTML y guardá esta versión del diseño."))
        buttons_row = QHBoxLayout()
        self.report_button = QPushButton("Generar reporte HTML")
        self.report_button.setObjectName("primaryButton")
        self.report_button.clicked.connect(self._generate_report)
        self.save_version_button = QPushButton("Guardar versión")
        self.save_version_button.clicked.connect(self._save_version)
        buttons_row.addWidget(self.report_button)
        buttons_row.addWidget(self.save_version_button)
        layout.addLayout(buttons_row)
        layout.addStretch()
        return _wrap_scroll(container)

    # --- construcción de widgets -------------------------------------

    def _build_catalog_group(self) -> QGroupBox:
        group = QGroupBox("Catálogo")
        form = QFormLayout(group)

        self.panel_search_edit = QLineEdit()
        panel_search_button = QPushButton("Buscar")
        panel_search_button.clicked.connect(self._search_panels)
        self.panel_combo = QComboBox()
        panel_row_widget = QWidget()
        panel_row = QHBoxLayout(panel_row_widget)
        panel_row.setContentsMargins(0, 0, 0, 0)
        panel_row.addWidget(self.panel_search_edit)
        panel_row.addWidget(panel_search_button)
        form.addRow("Buscar panel", panel_row_widget)
        form.addRow("Panel elegido", self.panel_combo)

        self.inverter_search_edit = QLineEdit()
        inverter_search_button = QPushButton("Buscar")
        inverter_search_button.clicked.connect(self._search_inverters)
        self.inverter_combo = QComboBox()
        inverter_row_widget = QWidget()
        inverter_row = QHBoxLayout(inverter_row_widget)
        inverter_row.setContentsMargins(0, 0, 0, 0)
        inverter_row.addWidget(self.inverter_search_edit)
        inverter_row.addWidget(inverter_search_button)
        form.addRow("Buscar inversor", inverter_row_widget)
        form.addRow("Inversor elegido", self.inverter_combo)

        return group

    def _build_consumption_group(self) -> QGroupBox:
        group = QGroupBox("Consumo y cobertura (residencial)")
        layout = QVBoxLayout(group)

        self.consumption_editor = ConsumptionEditor(
            self._state.catalog.appliances, on_appliance_added=self._state.save_catalog
        )
        self.consumption_spin = self.consumption_editor.total_spin
        self.consumption_editor.bills_changed.connect(self._persist_consumption)
        self.consumption_editor.consumption_applied.connect(self._on_consumption_applied)
        self.consumption_editor.load_shape_combo.currentIndexChanged.connect(self._persist_consumption)
        layout.addWidget(self.consumption_editor)

        self.coverage_spin = NoScrollDoubleSpinBox()
        self.coverage_spin.setRange(0.05, 1.0)
        self.coverage_spin.setSingleStep(0.05)
        self.coverage_spin.setValue(0.8)
        coverage_form = QFormLayout()
        coverage_form.addRow("Cobertura objetivo (0-1)", self.coverage_spin)
        layout.addLayout(coverage_form)

        return group

    def _build_economic_group(self) -> QGroupBox:
        group = QGroupBox("Parámetros económicos")
        form = QFormLayout(group)

        self.cost_per_panel_spin = _money_spin(180)
        self.cost_inverter_spin = _money_spin(900)
        self.cost_structure_per_panel_spin = _money_spin(35)
        self.cost_bos_spin = _money_spin(400)
        self.cost_labor_spin = _money_spin(1200)
        form.addRow("Costo por panel", self.cost_per_panel_spin)
        form.addRow("Costo del inversor", self.cost_inverter_spin)
        form.addRow("Estructura, por panel", self.cost_structure_per_panel_spin)
        form.addRow("BOS eléctrico", self.cost_bos_spin)
        form.addRow("Mano de obra e ingeniería", self.cost_labor_spin)

        self.opex_spin = _money_spin(80)
        form.addRow("O&M anual", self.opex_spin)

        self.tariff_spin = _money_spin(120)
        self.use_bill_price_button = QPushButton("Tomar de las facturas")
        self.use_bill_price_button.setToolTip(
            "Precio medio = importe total / kWh de las facturas cargadas. Incluye cargos fijos e impuestos, "
            "así que sobrestima el ahorro por kWh evitado: ajustalo si querés usar sólo el cargo variable."
        )
        self.use_bill_price_button.clicked.connect(self._use_bill_price)
        tariff_row_widget = QWidget()
        tariff_row = QHBoxLayout(tariff_row_widget)
        tariff_row.setContentsMargins(0, 0, 0, 0)
        tariff_row.addWidget(self.tariff_spin)
        tariff_row.addWidget(self.use_bill_price_button)
        form.addRow("Precio de la energía ($/kWh)", tariff_row_widget)

        self.export_price_spin = _money_spin(60)
        form.addRow("Precio de inyección ($/kWh, sólo net billing)", self.export_price_spin)

        self.escalation_spin = _percent_spin(3.0)
        form.addRow("Escalación anual de tarifa", self.escalation_spin)

        self.lifetime_spin = NoScrollDoubleSpinBox()
        self.lifetime_spin.setDecimals(0)
        self.lifetime_spin.setRange(5, 40)
        self.lifetime_spin.setValue(25)
        self.lifetime_spin.setSuffix(" años")
        form.addRow("Vida útil analizada", self.lifetime_spin)

        self.compensation_combo = QComboBox()
        for scheme, label in _COMPENSATION_LABELS.items():
            self.compensation_combo.addItem(label, scheme)
        form.addRow("Esquema de excedentes", self.compensation_combo)

        self.discount_rate_spin = _percent_spin(10.0, minimum=1.0)
        form.addRow("Tasa de descuento", self.discount_rate_spin)

        return group

    # --- carga de proyecto ------------------------------------------

    def load_project(self) -> None:
        project = self._state.current_project
        if project is None:
            self.project_label.setText("Ningún proyecto seleccionado. Abrilo desde la pestaña Proyectos.")
        else:
            self.project_label.setText(
                f"Proyecto: {project.name}  |  Sitio: {project.site.name} "
                f"({project.site.latitude:.4f}, {project.site.longitude:.4f})  |  "
                f"Tipo: {project.installation_type.value}"
            )
        self._weather = None
        self.results_text.clear()
        self.compliance_list.clear()
        self.balance_chart.set_series([])
        self.balance_label.setText("")
        self._refresh_structure_combo()
        self._load_consumption(project)
        self.stepper.go_to(0)

    def _load_consumption(self, project) -> None:
        """Carga en el editor el consumo guardado del proyecto (o lo deja en
        blanco si es nuevo), para no arrastrar datos del proyecto anterior."""
        self._loading_consumption = True
        try:
            self.consumption_editor.reset()
            if project is not None:
                self.consumption_editor.set_bills(project.consumption_bills)
                self.consumption_editor.set_load_shape(project.load_shape)
                if project.annual_consumption_kwh:
                    analysis = self.consumption_editor.analysis()
                    monthly = analysis.monthly_kwh if analysis and project.consumption_bills else None
                    source = "Facturas eléctricas" if monthly else "Total anual guardado en el proyecto"
                    self.consumption_editor.set_annual_consumption(project.annual_consumption_kwh, monthly, source)
                    self.prelim_consumption_spin.setValue(project.annual_consumption_kwh)
        finally:
            self._loading_consumption = False

    def _persist_consumption(self) -> None:
        """Guarda en el proyecto las facturas, el perfil y el consumo adoptado,
        conservando su cliente y estado en la base."""
        project = self._state.current_project
        if project is None or self._loading_consumption:
            return
        project.consumption_bills = self.consumption_editor.bills()
        project.load_shape = self.consumption_editor.load_shape()
        project.annual_consumption_kwh = self.consumption_spin.value()
        try:
            try:
                record = self._state.repository.get_project(project.id)
                client_id, status = record.client_id, record.status
            except KeyError:
                client_id, status = self._state.current_client_id, None
            if status is None:
                self._state.repository.save_project(project, client_id)
            else:
                self._state.repository.save_project(project, client_id, status)
        except Exception as exc:  # noqa: BLE001 - guardar no debe tirar abajo la UI
            self._append_result(f"No se pudo guardar el consumo en el proyecto: {exc}")

    def _on_consumption_applied(self) -> None:
        self.prelim_consumption_spin.setValue(self.consumption_spin.value())
        self._persist_consumption()
        self._append_result(
            f"Consumo adoptado: {self.consumption_spin.value():,.0f} kWh/año ({self.consumption_editor.source_description()})"
        )

    def _use_bill_price(self) -> None:
        price = self.consumption_editor.average_price()
        if price is None:
            QMessageBox.information(
                self, "Sin importes", "Ninguna factura cargada informa el importe: cargalo en la pestaña Consumo."
            )
            return
        self.tariff_spin.setValue(price)
    def refresh_catalog(self) -> None:
        """Actualiza los combos que dependen del catálogo propio."""
        self._refresh_structure_combo()
        self.consumption_editor.refresh_appliances()

    def _refresh_structure_combo(self) -> None:
        """Repuebla el combo de estructuras con lo que haya en el catálogo
        en este momento (puede haber cambiado desde la pestaña Catálogo),
        preservando la selección previa si sigue existiendo."""
        seleccion_previa = self.structure_combo.currentText()
        self.structure_combo.clear()
        self.structure_combo.addItem("")  # sin estructura elegida
        self.structure_combo.addItems(self._state.catalog.structures.list_names())
        idx = self.structure_combo.findText(seleccion_previa)
        if idx >= 0:
            self.structure_combo.setCurrentIndex(idx)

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
            f"Tipo: {project.installation_type.value}"
        )
        if self._weather is not None and (
            self._weather.site.latitude != project.site.latitude
            or self._weather.site.longitude != project.site.longitude
        ):
            self._weather = None

    # --- catálogo ------------------------------------------------------

    def _search_panels(self) -> None:
        query = self.panel_search_edit.text().strip()
        if not query:
            return
        matches = self._state.catalog.panels.search(query, limit=30)
        self.panel_combo.clear()
        self.panel_combo.addItems(matches)
        if not matches:
            QMessageBox.information(self, "Sin resultados", "No se encontraron paneles con ese texto.")

    def _search_inverters(self) -> None:
        query = self.inverter_search_edit.text().strip()
        if not query:
            return
        matches = self._state.catalog.inverters.search(query, limit=30)
        self.inverter_combo.clear()
        self.inverter_combo.addItems(matches)
        if not matches:
            QMessageBox.information(self, "Sin resultados", "No se encontraron inversores con ese texto.")

    # --- pipeline de cálculo --------------------------------------------

    def _require_project(self):
        project = self._state.current_project
        if project is None:
            QMessageBox.warning(self, "Falta el proyecto", "Abrí un proyecto desde la pestaña Proyectos primero.")
        return project

    def _get_weather(self, project) -> WeatherSeries | None:
        """Devuelve el clima ya cacheado, si lo hay. No descarga: la descarga
        se dispara en segundo plano desde `_run_sizing` (ver `_WeatherFetchWorker`)
        para no congelar la UI; los pasos posteriores del wizard sólo se
        habilitan una vez que el dimensionamiento ya cacheó el clima."""
        return self._weather

    def _run_preliminary_sizing(self) -> None:
        project = self._require_project()
        if project is None:
            return
        consumption = self.prelim_consumption_spin.value()
        coverage = self.prelim_coverage_spin.value()

        if self._weather is not None:
            self._perform_preliminary_sizing(consumption, coverage, self._weather)
            return

        self.prelim_button.setEnabled(False)
        self.prelim_button.setText("Descargando clima…")

        request_project_id = project.id
        thread = _WeatherFetchWorker(project.site, self)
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
        thread.start()

    def _on_prelim_weather_ready(
        self, request_project_id, consumption: float, coverage: float, weather: WeatherSeries, error: str | None
    ) -> None:
        self.prelim_button.setEnabled(True)
        self.prelim_button.setText("Calcular predimensionado")
        current_project = self._state.current_project
        if current_project is None or current_project.id != request_project_id:
            return
        self._weather = weather
        self._perform_preliminary_sizing(consumption, coverage, weather, weather_error=error)

    def _perform_preliminary_sizing(
        self, consumption: float, coverage: float, weather: WeatherSeries, weather_error: str | None = None
    ) -> None:
        from engine.sizing import quick_preliminary_sizing

        try:
            result = quick_preliminary_sizing(weather, consumption, target_coverage=coverage)
        except ValueError as exc:
            QMessageBox.critical(self, "No se pudo predimensionar", str(exc))
            return

        note = (
            f"(No se pudo descargar clima de PVGIS: {weather_error}; usando estimación de cielo despejado.)\n"
            if weather_error
            else ""
        )
        self.prelim_result_label.setText(
            f"{note}"
            f"Potencia estimada: {result.array_kwp_estimate:.2f} kWp "
            f"(~{result.n_panels_estimate} paneles genéricos de 550 Wp)\n"
            f"Inclinación/azimut óptimos del sitio: {result.tilt_deg:.0f}° / {result.azimuth_deg:.0f}°\n"
            f"Producción específica: {result.specific_yield_kwh_per_kwp:,.0f} kWh/kWp/año\n"
            f"Producción anual estimada: {result.estimated_annual_production_kwh:,.0f} kWh   ·   "
            f"Cobertura estimada: {result.estimated_coverage_ratio * 100:.0f} %\n"
            f"Superficie aproximada: {result.estimated_area_m2:,.0f} m²\n"
            f"Costo aproximado (orden de magnitud): $ {result.estimated_cost:,.0f}"
        )

    def _run_sizing(self) -> None:
        project = self._require_project()
        if project is None:
            return
        panel_name = self.panel_combo.currentText()
        inverter_name = self.inverter_combo.currentText()
        if not panel_name or not inverter_name:
            QMessageBox.warning(self, "Falta elegir componentes", "Buscá y elegí un panel y un inversor primero.")
            return

        if self._weather is not None:
            self._perform_sizing(panel_name, inverter_name, self._weather)
            return

        self.size_button.setEnabled(False)
        self.size_button.setText("Descargando clima…")
        self._append_result("Descargando clima de PVGIS…")

        request_project_id = project.id
        thread = _WeatherFetchWorker(project.site, self)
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
        thread.start()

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
        if error:
            self._append_result(
                f"No se pudo descargar clima de PVGIS ({error}); usando estimación de cielo despejado."
            )
        else:
            self._append_result("Clima: TMY descargado de PVGIS.")
        self._perform_sizing(panel_name, inverter_name, weather)

    def _perform_sizing(self, panel_name: str, inverter_name: str, weather: WeatherSeries) -> None:
        from engine.sizing import size_residential_on_grid

        panel = self._state.catalog.panels.get(panel_name)
        inverter = self._state.catalog.inverters.get(inverter_name)

        try:
            result = size_residential_on_grid(
                annual_consumption_kwh=self.consumption_spin.value(),
                weather=weather, panel=panel, inverter=inverter,
                target_coverage=self.coverage_spin.value(),
            )
        except ValueError as exc:
            QMessageBox.critical(self, "No se pudo dimensionar", str(exc))
            return
        except Exception as exc:  # noqa: BLE001 - no dejar que un error inesperado tire abajo la UI
            QMessageBox.critical(self, "Error inesperado al dimensionar", str(exc))
            return

        self._state.design.panel_name = panel_name
        self._state.design.inverter_name = inverter_name
        self._state.design.sizing_result = result

        self._append_result(
            "\n--- Dimensionamiento ---\n"
            f"Paneles: {result.n_panels}  ({result.string_configuration.strings_per_mppt} strings x "
            f"{result.string_configuration.panels_per_string} paneles)\n"
            f"Potencia instalada: {result.array_kwp:.2f} kWp\n"
            f"Inclinación/azimut óptimos: {result.tilt_deg:.0f}° / {result.azimuth_deg:.0f}°\n"
            f"Producción específica estimada: {result.specific_yield_kwh_per_kwp:.0f} kWh/kWp/año\n"
            f"Cobertura estimada: {result.estimated_coverage_ratio * 100:.0f} %"
        )
        dc_ac_ratio = result.array_kwp * 1000 / inverter.pac_max_w if inverter.pac_max_w else 0.0
        if dc_ac_ratio > 1.4:
            self._append_result(
                f"ATENCIÓN: relación DC/AC de {dc_ac_ratio:.2f} (arreglo {result.array_kwp:.2f} kWp sobre un inversor de "
                f"{inverter.pac_max_w / 1000:.2f} kW). Habrá recorte de potencia en las horas pico y la cobertura "
                "real será menor a la estimada; elegí un inversor mayor o sumá inversores."
            )
        elif 0 < dc_ac_ratio < 0.8:
            self._append_result(
                f"Aviso: relación DC/AC de {dc_ac_ratio:.2f}, el inversor trabaja subutilizado."
            )

    def _run_simulation(self) -> None:
        design = self._state.design
        project = self._require_project()
        if project is None or design.sizing_result is None:
            QMessageBox.warning(self, "Falta el dimensionamiento", "Calculá el dimensionamiento primero.")
            return

        weather = self._get_weather(project)
        if weather is None:
            QMessageBox.warning(
                self,
                "Falta el clima del sitio",
                "Se cambió la ubicación del proyecto desde el dimensionamiento. Volvé a calcular el "
                "dimensionamiento para descargar el clima del nuevo sitio.",
            )
            return
        panel = self._state.catalog.panels.get(design.panel_name)
        inverter = self._state.catalog.inverters.get(design.inverter_name)

        try:
            simulation = run_hourly_simulation(
                weather=weather, tilt_deg=design.sizing_result.tilt_deg,
                azimuth_deg=design.sizing_result.azimuth_deg, panel=panel, inverter=inverter,
                string_configuration=design.sizing_result.string_configuration, losses=self._losses,
            )
            summary = summarize_annual_production(simulation)
        except Exception as exc:  # noqa: BLE001 - no dejar que un error inesperado tire abajo la UI
            QMessageBox.critical(self, "No se pudo simular la producción", str(exc))
            return
        design.simulation_summary = summary

        self._append_result(
            "\n--- Simulación energética (Etapa 6) ---\n"
            f"Producción año 1: {summary.total_ac_energy_kwh:,.0f} kWh\n"
            f"Producción específica: {summary.specific_yield_kwh_per_kwp:,.0f} kWh/kWp\n"
            f"Performance Ratio: {summary.performance_ratio * 100:.1f} %\n"
            f"Factor de capacidad: {summary.capacity_factor * 100:.1f} %"
        )
        self._update_energy_balance(project, simulation)

    def _update_energy_balance(self, project, simulation) -> None:
        """Cruza la producción horaria con el consumo (mensual de las
        facturas, o parejo si sólo hay un total) para estimar autoconsumo,
        excedente y energía comprada, mes a mes."""
        design = self._state.design
        timeseries = simulation.timeseries
        index = timeseries.index
        freq_hours = (index[1] - index[0]).total_seconds() / 3600.0 if len(index) > 1 else 1.0
        production_kwh = timeseries["ac_power_w"] * freq_hours / 1000.0
        try:
            load_kwh = build_load_series(
                self.consumption_editor.monthly_kwh(), index, project.site.timezone, self.consumption_editor.load_shape()
            )
            balance = compute_energy_balance(production_kwh, load_kwh, project.site.timezone)
        except Exception as exc:  # noqa: BLE001 - no dejar que un error inesperado tire abajo la UI
            self._append_result(f"No se pudo calcular el balance de consumo y producción: {exc}")
            design.energy_balance = None
            return
        design.energy_balance = balance
        design.consumption_source = self.consumption_editor.source_description()

        self.balance_chart.set_series(
            [
                ("Consumo [kWh]", balance.monthly["consumption"].round(1).tolist()),
                ("Producción solar [kWh]", balance.monthly["production"].round(1).tolist()),
            ]
        )
        text = (
            f"Autoconsumo: {balance.self_consumption_ratio * 100:.0f} % de lo producido  ·  "
            f"Autosuficiencia: {balance.self_sufficiency_ratio * 100:.0f} % del consumo\n"
            f"Excedente exportado: {balance.exported_kwh:,.0f} kWh/año  ·  "
            f"Energía comprada a la red: {balance.imported_kwh:,.0f} kWh/año"
        )
        self.balance_label.setText(text)
        self._append_result("\n--- Balance consumo / producción ---\n" + text)

    def _run_economics(self) -> None:
        design = self._state.design
        if design.sizing_result is None or design.simulation_summary is None:
            QMessageBox.warning(self, "Falta información", "Calculá dimensionamiento y simulación primero.")
            return

        capex = CapexBreakdown(
            modules=self.cost_per_panel_spin.value() * design.sizing_result.n_panels,
            inverters=self.cost_inverter_spin.value(),
            structure=self.cost_structure_per_panel_spin.value() * design.sizing_result.n_panels,
            electrical_bos=self.cost_bos_spin.value(),
            installation_labor=self.cost_labor_spin.value(),
        )
        opex = OpexParameters(annual_om_cost=self.opex_spin.value())
        tariff = ElectricityTariff(
            energy_price_per_kwh=self.tariff_spin.value(),
            export_price_per_kwh=self.export_price_spin.value(),
            annual_escalation=self.escalation_spin.value() / 100,
            compensation_scheme=self.compensation_combo.currentData(),
        )
        production = project_multi_year_production(
            design.simulation_summary.total_ac_energy_kwh,
            annual_degradation=self._losses.annual_degradation,
            years=int(self.lifetime_spin.value()),
        )
        balance = design.energy_balance

        try:
            result = evaluate_project_economics(
                capex=capex, production_by_year_kwh=production,
                annual_consumption_kwh=self.consumption_spin.value(), tariff=tariff, opex=opex,
                discount_rate=self.discount_rate_spin.value() / 100,
                self_consumption_ratio=balance.self_consumption_ratio if balance is not None else None,
            )
        except Exception as exc:  # noqa: BLE001 - no dejar que un error inesperado tire abajo la UI
            QMessageBox.critical(self, "No se pudo calcular la economía del proyecto", str(exc))
            return
        design.economic_result = result
        design.capex = capex

        irr_text = f"{result.irr * 100:.1f} %" if result.irr is not None else "no se encontró"
        payback_text = (
            f"{result.simple_payback_years:.1f} años" if result.simple_payback_years is not None else "no se recupera"
        )
        self._append_result(
            "\n--- Análisis económico (Etapa 7) ---\n"
            f"CAPEX total: $ {capex.total:,.0f}\n"
            f"VAN: $ {result.npv:,.0f}\n"
            f"TIR: {irr_text}\n"
            f"Payback simple: {payback_text}\n"
            f"LCOE: $ {result.lcoe_per_kwh:,.2f} / kWh"
        )
        if balance is None:
            self._append_result(
                "Aviso: sin balance horario, el autoconsumo se estimó como min(producción, consumo anual)."
            )

    def _run_compliance(self) -> None:
        project = self._require_project()
        design = self._state.design
        if project is None or design.sizing_result is None:
            QMessageBox.warning(self, "Falta el dimensionamiento", "Calculá el dimensionamiento primero.")
            return

        structure_name = self.structure_combo.currentText().strip()
        structure = self._state.catalog.structures.get(structure_name) if structure_name else None
        # (0, "sin definir") en los spin de carga de diseño equivale a "sin dato" —
        # ver `_build_structural_group`: no calculamos estos valores solos, los
        # carga el ingeniero desde el mapa normativo de viento/nieve del sitio.
        design_wind_speed_kmh = self.design_wind_speed_spin.value() or None
        design_snow_load_kg_m2 = self.design_snow_load_spin.value() or None
        context = DesignContext(
            project=project, array_kwp=design.sizing_result.array_kwp,
            string_configuration=design.sizing_result.string_configuration,
            structure=structure,
            design_wind_speed_kmh=design_wind_speed_kmh,
            design_snow_load_kg_m2=design_snow_load_kg_m2,
        )
        try:
            issues = get_regulation_package(project.site.country).check_compliance(context)
        except Exception as exc:  # noqa: BLE001 - no dejar que un error inesperado tire abajo la UI
            QMessageBox.critical(self, "No se pudo chequear la normativa", str(exc))
            return
        design.compliance_issues = issues

        self.compliance_list.clear()
        if not issues:
            self.compliance_list.addItem("Sin observaciones con los datos de diseño disponibles.")
        for issue in issues:
            self.compliance_list.addItem(f"[{issue.severity.upper()}] {issue.code}: {issue.message}")

    def _build_report_html(self):
        """Arma el HTML del reporte a partir del estado actual del diseño.
        Devuelve `None` si todavía no hay dimensionamiento calculado.
        Separado de `_generate_report` para poder probarlo sin disparar el
        diálogo de guardado ni abrir el navegador."""
        project = self._state.current_project
        design = self._state.design
        if project is None or design.sizing_result is None:
            return None

        panel = self._state.catalog.panels.get(design.panel_name)
        inverter = self._state.catalog.inverters.get(design.inverter_name)
        sizing = design.sizing_result

        diagram_svg = generate_single_line_diagram_svg(
            SingleLineDiagramData(
                array_kwp=sizing.array_kwp, n_strings=sizing.string_configuration.strings_per_mppt,
                panels_per_string=sizing.string_configuration.panels_per_string, panel_name=panel.name,
                panel_voc_v=panel.v_oc_ref, panel_isc_a=panel.i_sc_ref, inverter_name=inverter.name,
            )
        )
        layout_svg = generate_panel_layout_svg(
            sizing.string_configuration.strings_per_mppt, sizing.string_configuration.panels_per_string,
            panel.length_m or 1.9, panel.width_m or 1.0,
        )

        bom_items = []
        if design.capex is not None:
            bom_items = [
                BOMItem("Paneles", panel.name, sizing.n_panels, "u", self.cost_per_panel_spin.value()),
                BOMItem("Inversor", inverter.name, 1, "u", self.cost_inverter_spin.value()),
                BOMItem("Estructura", "Estructura de montaje", sizing.n_panels, "u", self.cost_structure_per_panel_spin.value()),
                BOMItem("Eléctrico", "Cableado, protecciones y tablero", 1, "gl", self.cost_bos_spin.value()),
                BOMItem("Instalación", "Mano de obra", 1, "gl", self.cost_labor_spin.value()),
            ]

        report_data = TechnicalReportData(
            company=CompanyProfile(name="Ingroma Solar", logo_data_uri=logo_data_uri()), project=project,
            array_kwp=sizing.array_kwp, n_panels=sizing.n_panels,
            panel_datasheet=build_pv_module_datasheet(panel), inverter_datasheet=build_inverter_datasheet(inverter),
            single_line_diagram_svg=diagram_svg, panel_layout_svg=layout_svg,
            production_summary=design.simulation_summary, economic_result=design.economic_result,
            energy_balance=design.energy_balance, consumption_source=design.consumption_source,
            compliance_issues=design.compliance_issues, bom_items=bom_items,
        )
        return generate_technical_report_html(report_data)

    def _generate_report(self) -> None:
        project = self._require_project()
        if project is None:
            return
        try:
            html = self._build_report_html()
        except Exception as exc:  # noqa: BLE001 - no dejar que un error inesperado tire abajo la UI
            QMessageBox.critical(self, "No se pudo generar el reporte", str(exc))
            return
        if html is None:
            QMessageBox.warning(self, "Falta el dimensionamiento", "Calculá el dimensionamiento primero.")
            return

        default_name = f"memoria_tecnica_{project.name.replace(' ', '_')}.html"
        path_str, _ = QFileDialog.getSaveFileName(self, "Guardar reporte", default_name, "HTML (*.html)")
        if not path_str:
            return
        path = Path(path_str)
        try:
            path.write_text(html, encoding="utf-8")
        except OSError as exc:
            QMessageBox.critical(self, "No se pudo guardar el archivo", str(exc))
            return
        self._append_result(f"\nReporte guardado en: {path}")
        webbrowser.open(path.as_uri())

    def _save_version(self) -> None:
        project = self._require_project()
        if project is None:
            return
        snapshot = self._state.design.to_snapshot()
        if not snapshot:
            QMessageBox.information(self, "Nada para guardar", "Calculá al menos el dimensionamiento primero.")
            return
        label = f"Versión del {dt.datetime.now():%Y-%m-%d %H:%M}"  # noqa: DTZ005
        try:
            version = self._state.repository.save_version(project.id, snapshot, label=label)
        except Exception as exc:  # noqa: BLE001 - no dejar que un error inesperado tire abajo la UI
            QMessageBox.critical(self, "No se pudo guardar la versión", str(exc))
            return
        self._append_result(f"\nVersión {version.version_number} guardada ({label}).")

    def _append_result(self, text: str) -> None:
        self.results_text.appendPlainText(text)


def _money_spin(default: float) -> NoScrollDoubleSpinBox:
    spin = NoScrollDoubleSpinBox()
    spin.setRange(0, 10_000_000)
    spin.setDecimals(2)
    spin.setValue(default)
    return spin


def _percent_spin(default: float, minimum: float = 0.0, maximum: float = 50.0) -> NoScrollDoubleSpinBox:
    spin = NoScrollDoubleSpinBox()
    spin.setRange(minimum, maximum)
    spin.setDecimals(1)
    spin.setSingleStep(0.5)
    spin.setSuffix(" %")
    spin.setValue(default)
    return spin


def _step_intro(text: str) -> QLabel:
    label = QLabel(text)
    label.setObjectName("stepIntro")
    label.setWordWrap(True)
    return label


def _wrap_scroll(widget: QWidget) -> QScrollArea:
    scroll = QScrollArea()
    scroll.setWidgetResizable(True)
    scroll.setWidget(widget)
    return scroll


def _synthetic_clearsky_weather(site) -> WeatherSeries:
    """Estimación rápida offline cuando no hay conexión a PVGIS: un año
    completo en cielo despejado a resolución de 3 horas (mismo enfoque
    usado en los tests del motor de clima)."""
    import pandas as pd
    from pvlib.location import Location

    location = Location(site.latitude, site.longitude, altitude=site.altitude_m)
    times = pd.date_range("2024-01-01", "2025-01-01", freq="3h", tz="UTC", inclusive="left")
    data = location.get_clearsky(times)
    data["temp_air"] = 20.0
    data["wind_speed"] = 2.0
    return WeatherSeries(data=data, source="clearsky_fallback", site=site)
