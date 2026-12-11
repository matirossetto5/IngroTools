"""Pestaña de diseño: recorre el pipeline completo del motor para el
proyecto seleccionado — catálogo, consumo, dimensionamiento, simulación,
análisis económico, cumplimiento normativo y generación
de reporte (HTML y PDF).

Cubre los cinco tipos de instalación del motor (residencial, C&I,
utility-scale, aislado e híbrido): el tipo del proyecto decide qué
parámetros se piden en cada paso."""

from __future__ import annotations

import datetime as dt
import webbrowser
from contextlib import contextmanager
from dataclasses import fields, replace
from pathlib import Path
from typing import Any

import pandas as pd
from PySide6.QtCore import Qt, QThread, QTimer, QUrl, Signal
from PySide6.QtGui import QColor, QFont
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSlider,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from engine.catalog.browse import inverter_table, panel_table
from engine.catalog.cabling import ProtectionType
from engine.catalog.recommend import (
    GRID_ANY,
    GRID_LABELS,
    RecommendationCriteria,
    inverter_criteria_text,
    panel_criteria_text,
    recommend_inverters,
    recommend_panels,
)
from engine.catalog.structure import MountingType
from engine.climate.solar_position import compute_solar_position
from engine.climate.weather import WeatherSeries, infer_step_hours, load_pvgis_tmy
from engine.consumption import (
    build_load_series,
    compute_energy_balance,
    estimate_tariff_from_bills,
)
from engine.diagrams import (
    MONTH_LABELS,
    SingleLineDiagramData,
    build_battery_datasheet,
    build_inverter_datasheet,
    build_pv_module_datasheet,
    cashflow_chart_svg,
    generate_single_line_diagram_svg,
    heatmap_svg,
    line_chart_svg,
    stacked_bar_svg,
)
from engine.diagrams.array_geometry import DrawingMount, build_system_layout
from engine.diagrams.array_plan import array_plan_svg
from engine.diagrams.installation_3d import installation_3d_svg
from engine.diagrams.single_line_diagram import InverterLane
from engine.diagrams.sun_path import sun_path_svg
from engine.electrical import recommend_reference_protections
from engine.electrical.system_design import WiringInputs, design_electrical_system
from engine.financial import (
    CapexBreakdown,
    CompensationScheme,
    CurrencyModel,
    ElectricityTariff,
    OpexParameters,
    TariffStructure,
    evaluate_project_economics,
    make_monthly_value_fn,
)
from engine.formatting import num
from engine.models.enums import InstallationType
from engine.regulations import DesignContext, get_regulation_package
from engine.reports import (
    BOMItem,
    CompanyProfile,
    TechnicalReportData,
    export_budget_xlsx,
    generate_technical_report_html,
)
from engine.reports.proposal import ProposalData, ProposalTerms, generate_proposal_html
from engine.reports.scenarios import scenario_comparison_table
from engine.reports.summaries import (
    CABLE_HEADERS,
    INSTALLATION_LABELS,
    PROTECTION_HEADERS,
    cable_rows,
    daily_profile_kw,
    loss_rows,
    monthly_hourly_matrix,
    protection_rows,
    system_summary_rows,
)
from engine.simulation import (
    LossParameters,
    ThermalMounting,
    battery_life_years,
    battery_replacement_years,
    project_multi_year_production,
    simulate_battery_dispatch,
    simulate_system,
    summarize_annual_production,
)
from engine.sizing.compatibility import advise_panel_inverter_mismatch
from engine.sizing.string_config import PanelInverterMismatchError, design_cell_temperatures
from ui.branding import logo_data_uri
from ui.dialogs.company_dialog import CompanyDialog
from ui.dialogs.mismatch_dialog import PanelInverterMismatchDialog
from ui.state import AppState, climate_key
from ui.widgets.component_picker import ComponentPicker
from ui.widgets.consumption_editor import ConsumptionEditor
from ui.widgets.data_table import ResultsTable
from ui.widgets.monthly_chart import MonthlyBarChart
from ui.widgets.obstacle_editor import ObstacleEditor
from ui.widgets.spinboxes import NoScrollDoubleSpinBox
from ui.widgets.status_banner import FRESH, PENDING, STALE, KpiRow, StatusBanner
from ui.widgets.stepper import Stepper
from ui.widgets.svg_chart import SvgChart

# Pasos de cálculo encadenados: cada uno usa el resultado del anterior.
_CALC_ORDER = ("sizing", "simulation", "economics")
_SUN_MOMENTS = (
    ("winter_noon", "Invierno, mediodía"), ("winter_9", "Invierno, 9 h"), ("winter_15", "Invierno, 15 h"),
    ("summer_noon", "Verano, mediodía"), ("summer_9", "Verano, 9 h"), ("summer_15", "Verano, 15 h"),
)
# Campos de Diseño que NO van en `Project.design_inputs`: el consumo ya se
# guarda aparte (facturas, perfil, consumo adoptado) y los selectores de
# panel/inversor se guardan por nombre de equipo.
_NOT_PERSISTED_INPUTS = frozenset({"consumption_spin", "panel_combo", "inverter_combo", "results_text"})
_INPUTS_SAVE_DELAY_MS = 600
# Tipo de cambio inicial ($ por US$); el usuario lo actualiza al del día.
DEFAULT_EXCHANGE_RATE = 1450.0
# Valor del campo de temperatura mínima que significa «tomarla del clima».
_AUTO_MIN_TEMP = -41.0
_CALC_STEP_INDEX = {"sizing": 3, "simulation": 4, "economics": 5}
_CALC_NAMES = {"sizing": "el dimensionamiento", "simulation": "la simulación", "economics": "la economía"}
_CALC_BUTTONS = {"sizing": "Calcular dimensionamiento", "simulation": "Simular producción", "economics": "Calcular economía"}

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
    pdf_finished = Signal(str, bool)

    def __init__(self, state: AppState, parent=None):
        super().__init__(parent)
        self._state = state
        self._loading_consumption = False
        self._losses = LossParameters()
        self._pdf_page = None
        self._wiring_from_cables = False
        self._thermal_used: ThermalMounting | None = None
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

        inputs_box = QGroupBox("Datos de partida")
        inputs_grid = QGridLayout(inputs_box)
        inputs_grid.setHorizontalSpacing(24)
        inputs_grid.setVerticalSpacing(4)

        self.prelim_consumption_spin = NoScrollDoubleSpinBox()
        self.prelim_consumption_spin.setRange(1, 10_000_000_000)
        self.prelim_consumption_spin.setDecimals(0)
        self.prelim_consumption_spin.setSuffix(" kWh/año")
        self.prelim_consumption_spin.setValue(6000)
        self.prelim_consumption_spin.setMinimumWidth(170)

        self.prelim_coverage_spin = NoScrollDoubleSpinBox()
        self.prelim_coverage_spin.setRange(0.05, 1.0)
        self.prelim_coverage_spin.setSingleStep(0.05)
        self.prelim_coverage_spin.setValue(0.8)
        self.prelim_coverage_spin.setMinimumWidth(110)

        self.prelim_button = QPushButton("Calcular predimensionado")
        self.prelim_button.setObjectName("primaryButton")
        self.prelim_button.setMinimumWidth(200)
        self.prelim_button.clicked.connect(self._run_preliminary_sizing)

        fields = (
            ("Consumo anual estimado", self.prelim_consumption_spin, "Lo que consume el cliente en un año."),
            (
                "Cobertura objetivo",
                self.prelim_coverage_spin,
                "Fracción del consumo a cubrir (0,70 = 70 %). Es la misma del Dimensionamiento.",
            ),
        )
        for column, (title, spin, hint) in enumerate(fields):
            title_label = QLabel(title)
            title_label.setStyleSheet("font-weight: 600;")
            hint_label = QLabel(hint)
            hint_label.setObjectName("fieldHint")
            hint_label.setWordWrap(True)
            inputs_grid.addWidget(title_label, 0, column)
            inputs_grid.addWidget(spin, 1, column, alignment=Qt.AlignLeft)
            inputs_grid.addWidget(hint_label, 2, column)
        inputs_grid.addWidget(self.prelim_button, 1, len(fields), alignment=Qt.AlignRight | Qt.AlignVCenter)
        inputs_grid.setColumnStretch(len(fields), 1)
        layout.addWidget(inputs_box)

        # Aviso de clima (sin PVGIS) y resultado, en tarjetas.
        self.prelim_warning_label = QLabel("")
        self.prelim_warning_label.setObjectName("prelimWarning")
        self.prelim_warning_label.setWordWrap(True)
        self.prelim_warning_label.setVisible(False)
        layout.addWidget(self.prelim_warning_label)

        self.prelim_empty_label = QLabel(
            "Cargá el consumo y la cobertura y tocá «Calcular predimensionado» para ver la estimación."
        )
        self.prelim_empty_label.setObjectName("prelimEmpty")
        self.prelim_empty_label.setAlignment(Qt.AlignCenter)
        layout.addWidget(self.prelim_empty_label)

        self.prelim_results = QWidget()
        cards_grid = QGridLayout(self.prelim_results)
        cards_grid.setContentsMargins(0, 6, 0, 0)
        cards_grid.setSpacing(10)
        self.prelim_cards: dict[str, tuple[QLabel, QLabel]] = {}
        card_specs = (
            ("power", "Potencia estimada", True),
            ("production", "Producción anual estimada", False),
            ("coverage", "Cobertura estimada", False),
            ("area", "Superficie aproximada", False),
            ("cost", "Costo aproximado", False),
            ("orientation", "Orientación óptima del sitio", False),
        )
        for position, (key, caption, accent) in enumerate(card_specs):
            card, value_label, detail_label = _prelim_card(caption, accent)
            cards_grid.addWidget(card, position // 3, position % 3)
            self.prelim_cards[key] = (value_label, detail_label)
        for column in range(3):
            cards_grid.setColumnStretch(column, 1)
        self.prelim_results.setVisible(False)
        layout.addWidget(self.prelim_results)

        self.prelim_result_label = QLabel(
            "Es una estimación con un panel genérico de 550 Wp y un costo de referencia. El paso "
            "Dimensionamiento usa el panel y el inversor reales y arma strings completos, así que la "
            "potencia y la cobertura pueden variar un poco."
        )
        self.prelim_result_label.setObjectName("prelimNote")
        self.prelim_result_label.setWordWrap(True)
        self.prelim_result_label.setVisible(False)
        layout.addWidget(self.prelim_result_label)
        layout.addStretch()
        return _wrap_scroll(container)

    def _build_catalog_step(self) -> QWidget:
        container = QWidget()
        layout = QVBoxLayout(container)
        layout.addWidget(_step_intro("Elegí el panel solar y el inversor del catálogo para este proyecto."))
        layout.addWidget(self._build_selection_guide())
        layout.addWidget(self._build_recommendation_group())
        layout.addWidget(self._build_catalog_group())
        layout.addWidget(self._build_battery_group())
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
            _step_intro(
                "Con el catálogo y el consumo definidos, calculá cuántos paneles e inversores necesita el sistema. "
                "Los parámetros que se piden dependen del tipo de instalación del proyecto."
            )
        )
        layout.addWidget(self._build_sizing_params_group())
        self.size_button = QPushButton("Calcular dimensionamiento")
        self.size_button.setObjectName("primaryButton")
        self.size_button.clicked.connect(self._run_sizing)
        layout.addWidget(self.size_button)
        layout.addWidget(self._banners["sizing"])
        layout.addWidget(self.sizing_kpis)
        self.sizing_table = ResultsTable()
        self.sizing_warning_label = QLabel("")
        self.sizing_warning_label.setWordWrap(True)
        self.sizing_warning_label.setStyleSheet("color: #b45309;")
        self.unifilar_title = _section_title("Esquema unifilar")
        self.unifilar_chart = SvgChart()
        self.layout_title = _section_title("La instalación")
        self.view3d_chart = SvgChart()
        self.layout_chart = SvgChart()
        self.drawing_controls = self._build_drawing_controls()
        for widget in (self.sizing_table, self.sizing_warning_label, self.layout_title, self.drawing_controls,
                       self.view3d_chart, self.layout_chart, self.unifilar_title, self.unifilar_chart):
            layout.addWidget(widget)
        self.unifilar_title.setVisible(False)
        self.layout_title.setVisible(False)
        self.drawing_controls.setVisible(False)
        layout.addStretch()
        return _wrap_scroll(container)

    def _build_drawing_controls(self) -> QWidget:
        """Cómo se dibuja la instalación: cambia el dibujo al instante, no el cálculo."""
        box = QWidget()
        outer = QVBoxLayout(box)
        outer.setContentsMargins(0, 0, 0, 0)
        row = QHBoxLayout()
        view_row = QHBoxLayout()
        outer.addLayout(row)
        outer.addLayout(view_row)
        self.drawing_mount_combo = QComboBox()
        self.drawing_mount_combo.addItem("Sobre el techo (paralelo a la cubierta)", DrawingMount.FLUSH.value)
        self.drawing_mount_combo.addItem("Filas inclinadas (techo plano o suelo)", DrawingMount.RACKS.value)
        self.panel_orientation_combo = QComboBox()
        self.panel_orientation_combo.addItem("Paneles en vertical", "portrait")
        self.panel_orientation_combo.addItem("Paneles en horizontal", "landscape")
        self.panels_per_row_spin = _int_spin(0, 0, 200)
        self.panels_per_row_spin.setSpecialValueText("automático")
        self.panels_per_row_spin.setPrefix("")
        self.panels_per_row_spin.setSuffix(" por fila")
        self.panels_per_row_spin.setToolTip("Cuántos paneles entran a lo ancho del techo o de la fila.")
        for label, widget in (("Montaje", self.drawing_mount_combo), ("Disposición", self.panel_orientation_combo),
                              ("Paneles por fila", self.panels_per_row_spin)):
            row.addWidget(QLabel(label))
            row.addWidget(widget)
        row.addStretch()
        self.view_yaw_slider = QSlider(Qt.Horizontal)
        self.view_yaw_slider.setRange(-70, 70)
        self.view_yaw_slider.setValue(28)
        self.view_yaw_slider.setMaximumWidth(260)
        self.view_yaw_slider.setToolTip("Gira la vista 3D alrededor de la instalación.")
        self.sun_moment_combo = QComboBox()
        for key, label in _SUN_MOMENTS:
            self.sun_moment_combo.addItem(label, key)
        self.sun_moment_combo.setToolTip("Dónde está el sol y qué sombras hacen las filas en ese momento.")
        view_row.addWidget(QLabel("Girar la vista 3D"))
        view_row.addWidget(self.view_yaw_slider)
        view_row.addWidget(QLabel("Sol"))
        view_row.addWidget(self.sun_moment_combo)
        view_row.addStretch()
        self.view_yaw_slider.valueChanged.connect(self._redraw_installation)
        self.sun_moment_combo.currentIndexChanged.connect(self._redraw_installation)
        self.drawing_mount_combo.currentIndexChanged.connect(self._redraw_installation)
        self.panel_orientation_combo.currentIndexChanged.connect(self._redraw_installation)
        self.panels_per_row_spin.valueChanged.connect(self._redraw_installation)
        return box

    def _redraw_installation(self, *_args) -> None:
        design = self._state.design
        if self._restoring_inputs or design.sizing_result is None or not design.panel_name:
            return
        panel = self._state.catalog.panels.get(design.panel_name)
        inverter = self._state.catalog.inverters.get(design.inverter_name)
        if panel is not None and inverter is not None:
            self._show_diagrams(design.sizing_result, panel, inverter)

    def _set_default_drawing_mount(self, installation_type: InstallationType) -> None:
        on_roof = installation_type in (InstallationType.RESIDENTIAL, InstallationType.HYBRID)
        mount = DrawingMount.FLUSH if on_roof else DrawingMount.RACKS
        self._restoring_inputs = True
        try:
            self.drawing_mount_combo.setCurrentIndex(self.drawing_mount_combo.findData(mount.value))
        finally:
            self._restoring_inputs = False

    def _build_sizing_params_group(self) -> QGroupBox:
        group = QGroupBox("Parámetros de dimensionamiento")
        self.sizing_params_group = group
        form = QFormLayout(group)
        self._mode_rows: dict[str, list[QWidget]] = {}

        def add(key: str, label: str, widget: QWidget, modes: tuple[str, ...]) -> None:
            label_widget = QLabel(label)
            form.addRow(label_widget, widget)
            for mode in modes:
                self._mode_rows.setdefault(mode, []).extend([label_widget, widget])
            self._mode_rows.setdefault("_all_rows", []).extend([label_widget, widget])

        everyone = tuple(t.value for t in InstallationType)
        self.max_dcac_spin = NoScrollDoubleSpinBox()
        self.max_dcac_spin.setRange(1.0, 2.0)
        self.max_dcac_spin.setSingleStep(0.05)
        self.max_dcac_spin.setValue(1.3)
        self.max_dcac_spin.setToolTip("Relación máxima potencia DC / potencia AC por inversor; si el arreglo la supera se suman inversores.")
        add("dcac", "Relación DC/AC máxima por inversor", self.max_dcac_spin, everyone)

        self.design_min_temp_spin = NoScrollDoubleSpinBox()
        self.design_min_temp_spin.setRange(_AUTO_MIN_TEMP, 15)
        self.design_min_temp_spin.setDecimals(0)
        self.design_min_temp_spin.setSuffix(" °C")
        self.design_min_temp_spin.setSpecialValueText("(del clima del sitio)")
        self.design_min_temp_spin.setValue(_AUTO_MIN_TEMP)
        self.design_min_temp_spin.setToolTip(
            "Temperatura mínima con la que se verifica la Voc de los strings contra la tensión máxima del "
            "inversor. Por defecto: la mínima del año típico del sitio menos 5 °C (nunca más templada que "
            "-10 °C). Si conocés la mínima récord de la zona, cargala acá."
        )
        add("tmin", "Temperatura mínima de diseño", self.design_min_temp_spin, everyone)

        self.optimal_orientation_check = QCheckBox("Usar la orientación óptima del sitio")
        self.optimal_orientation_check.setChecked(True)
        self.optimal_orientation_check.setToolTip(
            "Destildalo para fijar la inclinación y el azimut reales (p. ej. los del techo). En sistemas aislados "
            "la óptima es la que maximiza el mes de menor sol; con seguidores no aplica."
        )
        add("orient", "Orientación", self.optimal_orientation_check, everyone)
        self.tilt_spin = NoScrollDoubleSpinBox()
        self.tilt_spin.setRange(0, 90)
        self.tilt_spin.setDecimals(0)
        self.tilt_spin.setValue(30)
        self.tilt_spin.setSuffix(" °")
        add("tilt", "Inclinación de los paneles", self.tilt_spin, everyone)
        self.azimuth_spin = NoScrollDoubleSpinBox()
        self.azimuth_spin.setRange(0, 359)
        self.azimuth_spin.setDecimals(0)
        self.azimuth_spin.setValue(0)
        self.azimuth_spin.setSuffix(" °")
        self.azimuth_spin.setToolTip("0° = norte, 90° = este, 180° = sur, 270° = oeste.")
        add("azimuth", "Azimut (0° = norte, 90° = este)", self.azimuth_spin, everyone)
        self.optimal_orientation_check.toggled.connect(self._sync_orientation_inputs)

        self.target_kwp_spin = NoScrollDoubleSpinBox()
        self.target_kwp_spin.setRange(0, 1_000_000)
        self.target_kwp_spin.setDecimals(1)
        self.target_kwp_spin.setSuffix(" kWp")
        self.target_kwp_spin.setSpecialValueText("(según cobertura del consumo)")
        add("kwp", "Potencia objetivo", self.target_kwp_spin,
            (InstallationType.COMMERCIAL_INDUSTRIAL.value, InstallationType.UTILITY_SCALE.value))

        self.autonomy_hours_spin = NoScrollDoubleSpinBox()
        self.autonomy_hours_spin.setRange(1, 96)
        self.autonomy_hours_spin.setValue(12)
        self.autonomy_hours_spin.setSuffix(" h")
        add("hours", "Autonomía de la batería", self.autonomy_hours_spin, (InstallationType.HYBRID.value,))

        self.autonomy_days_spin = NoScrollDoubleSpinBox()
        self.autonomy_days_spin.setRange(0.5, 10)
        self.autonomy_days_spin.setSingleStep(0.5)
        self.autonomy_days_spin.setValue(1.0)
        self.autonomy_days_spin.setSuffix(" días")
        add("days", "Autonomía del banco de baterías", self.autonomy_days_spin, (InstallationType.OFF_GRID.value,))

        utility = (InstallationType.UTILITY_SCALE.value,)
        self.mounting_combo = QComboBox()
        for mounting, label in ((MountingType.TRACKER_1AXIS, "Seguidor de 1 eje"), (MountingType.TRACKER_2AXIS, "Seguidor de 2 ejes"),
                                (MountingType.GROUND_FIXED, "Estructura fija")):
            self.mounting_combo.addItem(label, mounting)
        add("mount", "Tipo de montaje", self.mounting_combo, utility)
        self.panels_per_table_spin = _int_spin(28, 1, 200)
        add("ppt", "Paneles por mesa", self.panels_per_table_spin, utility)
        self.table_length_spin = _metric_spin(32.0, " m")
        add("tl", "Largo de la mesa", self.table_length_spin, utility)
        self.table_width_spin = _metric_spin(2.3, " m")
        add("tw", "Ancho (cuerda) de la mesa", self.table_width_spin, utility)
        self.tables_per_row_spin = _int_spin(20, 1, 500)
        add("tpr", "Mesas por fila", self.tables_per_row_spin, utility)
        self.gcr_spin = NoScrollDoubleSpinBox()
        self.gcr_spin.setRange(0.1, 0.9)
        self.gcr_spin.setSingleStep(0.05)
        self.gcr_spin.setValue(0.35)
        add("gcr", "Ground Coverage Ratio (GCR)", self.gcr_spin, utility)
        self.mounting_combo.currentIndexChanged.connect(self._sync_orientation_inputs)
        self._sync_orientation_inputs()
        return group

    def _sync_orientation_inputs(self, *_args) -> None:
        project = self._state.current_project
        tracker = (
            project is not None and project.installation_type == InstallationType.UTILITY_SCALE
            and MountingType(self.mounting_combo.currentData()).is_tracker
        )
        # Con seguidor la orientación la da el propio seguidor.
        self.optimal_orientation_check.setEnabled(not tracker)
        manual = not tracker and not self.optimal_orientation_check.isChecked()
        self.tilt_spin.setEnabled(manual)
        self.azimuth_spin.setEnabled(manual)

    def _update_mode_visibility(self) -> None:
        project = self._state.current_project
        mode = project.installation_type.value if project is not None else InstallationType.RESIDENTIAL.value
        for widget in self._mode_rows.get("_all_rows", []):
            widget.setVisible(False)
        for widget in self._mode_rows.get(mode, []):
            widget.setVisible(True)
        uses_battery = mode in (InstallationType.OFF_GRID.value, InstallationType.HYBRID.value)
        self.battery_group.setVisible(uses_battery)
        self.cost_battery_widgets_visible(uses_battery)
        self.consumption_group.setTitle(
            "Consumo y cobertura" if mode != InstallationType.UTILITY_SCALE.value
            else "Consumo local (opcional: la planta inyecta toda su producción)"
        )
        self.coverage_spin.setEnabled(mode in (
            InstallationType.RESIDENTIAL.value, InstallationType.HYBRID.value, InstallationType.COMMERCIAL_INDUSTRIAL.value))
        self._sync_orientation_inputs()

    def _build_simulation_step(self) -> QWidget:
        container = QWidget()
        layout = QVBoxLayout(container)
        layout.addWidget(_step_intro("Simulá la producción energética horaria a lo largo de un año típico."))
        thermal_group = QGroupBox("Montaje de los paneles")
        thermal_form = QFormLayout(thermal_group)
        self.thermal_mounting_combo = QComboBox()
        for mounting in ThermalMounting:
            self.thermal_mounting_combo.addItem(mounting.label, mounting.value)
        self.thermal_mounting_combo.setToolTip(
            "Cuánto se ventila el panel: define su temperatura de trabajo. Sobre techo, pegado a la cubierta, "
            "trabaja más caliente y produce menos que en una estructura abierta (modelo térmico de PVsyst)."
        )
        thermal_form.addRow("Ventilación", self.thermal_mounting_combo)
        self.thermal_group = thermal_group
        layout.addWidget(thermal_group)
        layout.addWidget(self._build_shading_group())
        layout.addWidget(self._build_losses_group())
        self.simulate_button = QPushButton("Simular producción")
        self.simulate_button.setObjectName("primaryButton")
        self.simulate_button.clicked.connect(self._run_simulation)
        layout.addWidget(self.simulate_button)
        layout.addWidget(self._banners["simulation"])
        layout.addWidget(self.simulation_kpis)
        self.simulation_table = ResultsTable()
        self.balance_chart = MonthlyBarChart()
        self.balance_label = QLabel("")
        self.balance_label.setWordWrap(True)
        self.destination_chart = SvgChart()
        self.coverage_chart = SvgChart()
        self.daily_chart = SvgChart()
        self.heatmap_chart = SvgChart()
        self.balance_table = ResultsTable()
        self.loss_table = ResultsTable()
        self._sim_titles = {
            "summary": _section_title("Resultados de la simulación"),
            "balance": _section_title("Consumo y producción por mes"),
            "destination": _section_title("Destino de la energía solar y origen del consumo"),
            "daily": _section_title("Día típico (promedio anual por hora)"),
            "heatmap": _section_title("Producción por mes y hora del día"),
            "table": _section_title("Balance mensual [kWh]"),
            "losses": _section_title("Pérdidas del sistema"),
        }
        for key, widgets in (
            ("summary", [self.simulation_table]),
            ("balance", [self.balance_chart, self.balance_label]),
            ("destination", [self.destination_chart, self.coverage_chart]),
            ("daily", [self.daily_chart]),
            ("heatmap", [self.heatmap_chart]),
            ("table", [self.balance_table]),
            ("losses", [self.loss_table]),
        ):
            layout.addWidget(self._sim_titles[key])
            self._sim_titles[key].setVisible(False)
            for widget in widgets:
                layout.addWidget(widget)
        self.balance_chart.setVisible(False)
        layout.addStretch()
        return _wrap_scroll(container)

    def _build_shading_group(self) -> QGroupBox:
        group = QGroupBox("Sombras de obstáculos cercanos")
        self.shading_group = group
        outer = QVBoxLayout(group)
        outer.addWidget(_step_intro(
            "Cargá lo que puede tapar el sol: edificios vecinos, árboles, tanques, chimeneas. Azimut medido desde "
            "el norte (0° norte, 90° este, 180° sur, 270° oeste); altura por encima de los paneles; distancia "
            "horizontal hasta el arreglo; «arreglo afectado» es qué parte de los paneles queda a la sombra (100 % "
            "es lo más seguro). Las montañas y el relieve ya vienen en el clima de PVGIS."
        ))
        self.obstacle_editor = ObstacleEditor()
        outer.addWidget(self.obstacle_editor)
        self.sun_path_chart = SvgChart()
        outer.addWidget(self.sun_path_chart)
        self.shading_label = QLabel("")
        self.shading_label.setWordWrap(True)
        outer.addWidget(self.shading_label)
        self.obstacle_editor.changed.connect(self._on_obstacles_changed)
        self._shading_loss: float | None = None
        return group

    def _on_obstacles_changed(self) -> None:
        self._refresh_sun_path()
        if not self._restoring_inputs:
            self._mark_inputs_changed("simulation")
            self._schedule_inputs_save()

    def _refresh_sun_path(self) -> None:
        project = self._state.current_project
        if project is None:
            self.sun_path_chart.set_svg(None)
            return
        self.sun_path_chart.set_svg(sun_path_svg(project.site, self.obstacle_editor.obstacles()))

    def _build_losses_group(self) -> QGroupBox:
        group = QGroupBox("Pérdidas del sistema")
        group.setCheckable(True)
        group.setChecked(False)
        group.setToolTip("Valores típicos de la industria; tildá para editarlos.")
        form = QFormLayout(group)
        defaults = LossParameters()
        self.loss_spins: dict[str, NoScrollDoubleSpinBox] = {}
        for name, label in (
            ("soiling", "Suciedad (soiling)"), ("mismatch", "Dispersión entre módulos (mismatch)"),
            ("dc_wiring", "Cableado DC"), ("ac_wiring", "Cableado AC"), ("availability", "Indisponibilidad"),
            ("light_induced_degradation", "Degradación inicial (LID)"),
            ("annual_degradation", "Degradación anual (desde el año 2)"),
        ):
            spin = _percent_spin(getattr(defaults, name) * 100, maximum=20.0)
            spin.setDecimals(2)
            spin.setSingleStep(0.1)
            self.loss_spins[name] = spin
            form.addRow(label, spin)
        reset = QPushButton("Restablecer valores típicos")
        reset.clicked.connect(self._reset_losses)
        form.addRow(reset)
        self.losses_group = group
        return group

    def _reset_losses(self) -> None:
        defaults = LossParameters()
        for name, spin in self.loss_spins.items():
            spin.setValue(getattr(defaults, name) * 100)

    def _current_losses(self) -> LossParameters:
        return LossParameters(**{name: spin.value() / 100 for name, spin in self.loss_spins.items()})

    def _simulation_losses(self) -> LossParameters:
        """Pérdidas para simular. Con los valores típicos (grupo sin tildar) y los
        cables ya calculados, el cableado DC y AC sale de la caída de tensión real
        de esos cables; tildando el grupo manda lo que cargó el usuario."""
        losses = self._current_losses()
        electrical = self._state.design.electrical
        self._wiring_from_cables = not self.losses_group.isChecked() and electrical is not None
        if self._wiring_from_cables:
            dc, ac = electrical.wiring_loss_fractions()
            losses = replace(losses, dc_wiring=min(dc, 0.99), ac_wiring=min(ac, 0.99))
        return losses

    def _build_economics_step(self) -> QWidget:
        container = QWidget()
        layout = QVBoxLayout(container)
        layout.addWidget(_step_intro("Cargá los costos del proyecto y la tarifa eléctrica para evaluar su rentabilidad. La tarifa va en pesos; los costos pueden ir en dólares (se convierten con el tipo de cambio) o en pesos. Los resultados se muestran en pesos."))
        layout.addWidget(self._build_economic_group())
        self.economics_button = QPushButton("Calcular economía")
        self.economics_button.setObjectName("primaryButton")
        self.economics_button.clicked.connect(self._run_economics)
        layout.addWidget(self.economics_button)
        layout.addWidget(self._banners["economics"])
        layout.addWidget(self.economics_kpis)
        self.economics_table = ResultsTable()
        self.capex_chart = SvgChart()
        self.capex_table = ResultsTable()
        self.cashflow_chart = SvgChart()
        self.schemes_table = ResultsTable()
        self._eco_titles = {
            "indicators": _section_title("Indicadores de rentabilidad"),
            "capex": _section_title("Inversión (CAPEX)"),
            "cash": _section_title("Flujo de caja y recupero de la inversión"),
            "schemes": _section_title("Comparación de esquemas de excedentes"),
        }
        for key, widgets in (
            ("indicators", [self.economics_table]), ("capex", [self.capex_chart, self.capex_table]),
            ("cash", [self.cashflow_chart]), ("schemes", [self.schemes_table]),
        ):
            layout.addWidget(self._eco_titles[key])
            self._eco_titles[key].setVisible(False)
            for widget in widgets:
                layout.addWidget(widget)
        layout.addStretch()
        return _wrap_scroll(container)

    def _build_compliance_step(self) -> QWidget:
        container = QWidget()
        layout = QVBoxLayout(container)
        layout.addWidget(_step_intro("Revisá si el diseño cumple con la normativa vigente para el país del sitio."))
        layout.addWidget(self._build_electrical_group())
        self.compliance_button = QPushButton("Chequear normativa")
        self.compliance_button.setObjectName("primaryButton")
        self.compliance_button.clicked.connect(self._run_compliance)
        layout.addWidget(self.compliance_button)
        self.compliance_list = QListWidget()
        layout.addWidget(QLabel("Cumplimiento normativo:"))
        layout.addWidget(self.compliance_list)
        return _wrap_scroll(container)

    def _build_electrical_group(self) -> QGroupBox:
        group = QGroupBox("Cables y protecciones")
        self.electrical_group = group
        outer = QVBoxLayout(group)
        outer.addWidget(_step_intro(
            "Se calculan solos al dimensionar y se actualizan al cambiar estos datos: sección del cable DC de cada "
            "string y del cable AC de cada inversor (por ampacidad y por caída de tensión), conductor de protección "
            "y protecciones. Los equipos DC se eligen para la Voc del string a la temperatura mínima de diseño."
        ))
        form = QFormLayout()
        defaults = WiringInputs()
        self.dc_length_spin = _metric_spin(defaults.dc_length_m, " m")
        self.dc_length_spin.setToolTip("Distancia de un string al inversor, en un sentido (no ida y vuelta).")
        form.addRow("Largo del cable DC (string → inversor)", self.dc_length_spin)
        self.ac_length_spin = _metric_spin(defaults.ac_length_m, " m")
        self.ac_length_spin.setToolTip("Distancia del inversor al tablero o punto de conexión, en un sentido.")
        form.addRow("Largo del cable AC (inversor → tablero)", self.ac_length_spin)
        self.dc_drop_spin = _percent_spin(defaults.dc_max_drop_pct, minimum=0.5, maximum=5.0)
        form.addRow("Caída de tensión admitida DC", self.dc_drop_spin)
        self.ac_drop_spin = _percent_spin(defaults.ac_max_drop_pct, minimum=0.5, maximum=5.0)
        form.addRow("Caída de tensión admitida AC", self.ac_drop_spin)
        self.derating_spin = NoScrollDoubleSpinBox()
        self.derating_spin.setRange(0.3, 1.0)
        self.derating_spin.setSingleStep(0.05)
        self.derating_spin.setDecimals(2)
        self.derating_spin.setValue(defaults.derating)
        self.derating_spin.setToolTip(
            "Corrige la corriente admisible de los cables por temperatura ambiente y agrupamiento. Sobre techo, "
            "a pleno sol, 0,7 a 0,8; en interior ventilado, 0,9 a 1."
        )
        form.addRow("Factor de corrección (temperatura y agrupamiento)", self.derating_spin)
        outer.addLayout(form)
        self.electrical_status = QLabel("Dimensioná el sistema para calcular cables y protecciones.")
        self.electrical_status.setObjectName("mutedLabel")
        self.electrical_status.setWordWrap(True)
        outer.addWidget(self.electrical_status)
        self.cables_title = _section_title("Cables")
        self.cables_table = ResultsTable()
        self.protections_title = _section_title("Protecciones")
        self.protections_table = ResultsTable()
        for widget in (self.cables_title, self.cables_table, self.protections_title, self.protections_table):
            widget.setVisible(False)
            outer.addWidget(widget)
        for spin in (self.dc_length_spin, self.ac_length_spin, self.dc_drop_spin, self.ac_drop_spin, self.derating_spin):
            spin.valueChanged.connect(self._run_electrical)
        return group

    def _electrical_input_rows(self) -> dict[str, str]:
        w = self._wiring_inputs()
        return {
            "Largo del cable DC (string → inversor, un sentido)": f"{num(w.dc_length_m)} m",
            "Largo del cable AC (inversor → tablero, un sentido)": f"{num(w.ac_length_m)} m",
            "Caída de tensión admitida DC / AC": f"{num(w.dc_max_drop_pct, 1)} % / {num(w.ac_max_drop_pct, 1)} %",
            "Factor de corrección de la ampacidad": num(w.derating, 2),
            "Temperatura mínima de diseño (Voc)": f"{num(self._state.design.sizing_result.min_cell_temp_c)} °C",
        }

    def _wiring_inputs(self) -> WiringInputs:
        return WiringInputs(
            dc_length_m=self.dc_length_spin.value(), ac_length_m=self.ac_length_spin.value(),
            dc_max_drop_pct=self.dc_drop_spin.value(), ac_max_drop_pct=self.ac_drop_spin.value(),
            derating=self.derating_spin.value(),
        )

    def _clear_electrical(self, message: str = "Dimensioná el sistema para calcular cables y protecciones.") -> None:
        self._state.design.electrical = None
        self.electrical_status.setText(message)
        for widget in (self.cables_title, self.cables_table, self.protections_title, self.protections_table):
            widget.setVisible(False)

    def _run_electrical(self, *_args) -> None:
        """Calcula cables y protecciones del dimensionamiento vigente (sin avisos
        modales: corre solo al dimensionar y con cada cambio de los datos)."""
        if self._restoring_inputs:
            return
        design = self._state.design
        sizing = design.sizing_result
        if sizing is None or not design.panel_name or not design.inverter_name:
            self._clear_electrical()
            return
        panel = self._state.catalog.panels.get(design.panel_name)
        inverter = self._state.catalog.inverters.get(design.inverter_name)
        try:
            electrical = design_electrical_system(
                panel, inverter, [(g.string_configuration, g.count) for g in sizing.inverter_groups],
                self._wiring_inputs(), min_cell_temp_c=sizing.min_cell_temp_c,
            )
        except ValueError as exc:
            self._clear_electrical(f"No se pudieron dimensionar los cables: {exc}")
            return
        design.electrical = electrical
        self.cables_table.set_rows(CABLE_HEADERS, cable_rows(electrical), align_right_from=None, stretch_last_only=True)
        self.protections_table.set_rows(
            PROTECTION_HEADERS, protection_rows(electrical), align_right_from=None, stretch_last_only=True
        )
        for widget in (self.cables_title, self.cables_table, self.protections_title, self.protections_table):
            widget.setVisible(True)
        dc, ac = electrical.groups[0].dc_cable, electrical.groups[0].ac_cable
        status = (
            f"Cable DC {num(dc.section_mm2, 1).removesuffix(',0')} mm² ({num(dc.voltage_drop_pct, 2)} % de caída) · "
            f"cable AC {num(ac.section_mm2, 1).removesuffix(',0')} mm² ({num(ac.voltage_drop_pct, 2)} %) · "
            f"PE {num(electrical.pe_section_mm2, 1).removesuffix(',0')} mm²"
        )
        if electrical.warnings:
            status += "\nATENCIÓN: " + " · ".join(electrical.warnings)
        self.electrical_status.setText(status)
        if panel is not None and inverter is not None and not self.unifilar_chart.isHidden():
            self._show_diagrams(sizing, panel, inverter)

    def _build_report_step(self) -> QWidget:
        container = QWidget()
        layout = QVBoxLayout(container)
        layout.addWidget(
            _step_intro("Generá la memoria técnica (con gráficos y tablas) en HTML o PDF, la propuesta para el cliente "
                        "y guardá escenarios para comparar alternativas.")
        )
        buttons_row = QHBoxLayout()
        self.report_button = QPushButton("Generar reporte HTML")
        self.report_button.setObjectName("primaryButton")
        self.report_button.clicked.connect(self._generate_report)
        self.pdf_button = QPushButton("Exportar PDF")
        self.pdf_button.clicked.connect(self._export_pdf)
        self.word_button = QPushButton("Exportar Word")
        self.word_button.clicked.connect(self._export_word)
        buttons_row.addWidget(self.report_button)
        buttons_row.addWidget(self.pdf_button)
        self.excel_button = QPushButton("Planilla a Excel")
        self.excel_button.setToolTip(
            "Exporta la planilla de materiales y el presupuesto a un .xlsx con los totales como fórmulas."
        )
        self.excel_button.clicked.connect(self._export_excel)
        buttons_row.addWidget(self.word_button)
        buttons_row.addWidget(self.excel_button)
        layout.addLayout(buttons_row)
        layout.addWidget(self._build_scenarios_group())
        layout.addWidget(self._build_alternatives_group())
        layout.addWidget(self._build_proposal_group())
        layout.addStretch()
        return _wrap_scroll(container)

    def _build_scenarios_group(self) -> QGroupBox:
        group = QGroupBox("Escenarios para comparar")
        outer = QVBoxLayout(group)
        outer.addWidget(_step_intro(
            "Guardá el diseño actual con un nombre (p. ej. «Panel 550 W», «Con batería», «Techo al este») y probá "
            "otras alternativas: la tabla los compara lado a lado y marca en verde el mejor valor de cada fila. "
            "«Cargar y recalcular» vuelve a poner los datos de un escenario y recalcula dimensionamiento, "
            "simulación y economía."
        ))
        row = QHBoxLayout()
        self.scenario_name_input = QLineEdit()
        self.scenario_name_input.setPlaceholderText("Nombre del escenario (p. ej. «Panel 550 W»)")
        self.save_version_button = QPushButton("Guardar escenario")
        self.save_version_button.setObjectName("primaryButton")
        self.save_version_button.clicked.connect(self._save_version)
        self.recalculate_all_button = QPushButton("Recalcular todo")
        self.recalculate_all_button.setToolTip("Dimensionamiento, simulación y economía con los datos actuales.")
        self.recalculate_all_button.clicked.connect(self._recalculate_all)
        row.addWidget(self.scenario_name_input, stretch=1)
        row.addWidget(self.save_version_button)
        row.addWidget(self.recalculate_all_button)
        outer.addLayout(row)
        self.scenarios_empty_label = QLabel("Todavía no hay escenarios guardados para este proyecto.")
        self.scenarios_empty_label.setObjectName("mutedLabel")
        outer.addWidget(self.scenarios_empty_label)
        self.scenarios_table = ResultsTable()
        outer.addWidget(self.scenarios_table)
        pick_row = QHBoxLayout()
        self.scenario_selector = QComboBox()
        self.scenario_selector.setMinimumWidth(260)
        self.load_scenario_button = QPushButton("Cargar y recalcular")
        self.load_scenario_button.clicked.connect(self._load_selected_scenario)
        self.delete_scenario_button = QPushButton("Borrar")
        self.delete_scenario_button.clicked.connect(self._delete_selected_scenario)
        pick_row.addWidget(QLabel("Escenario:"))
        pick_row.addWidget(self.scenario_selector)
        pick_row.addWidget(self.load_scenario_button)
        pick_row.addWidget(self.delete_scenario_button)
        pick_row.addStretch()
        self.scenario_pick_row = QWidget()
        self.scenario_pick_row.setLayout(pick_row)
        outer.addWidget(self.scenario_pick_row)
        self._chain_after_sizing = False
        return group

    # --- comparador de alternativas (panel + inversor) ---------------------

    _MAX_ALTERNATIVES = 4

    def _build_alternatives_group(self) -> QGroupBox:
        group = QGroupBox("Comparador de alternativas (panel e inversor)")
        outer = QVBoxLayout(group)
        outer.addWidget(_step_intro(
            "Elegí un panel e inversor en el paso Catálogo y tocá «Agregar la selección actual»; repetí con otros "
            "(2 a 4). «Comparar» dimensiona, simula y calcula la economía de cada una con los mismos datos del "
            "proyecto (consumo, orientación, pérdidas, tarifa) y muestra kWh/kWp, inversión, TIR y LCOE lado a "
            "lado. Los costos por panel e inversor se pueden editar en la tabla: cada alternativa trae los que "
            "estaban cargados al agregarla. Al terminar, el diseño vuelve a su estado."
        ))
        self._alternatives: list[dict[str, Any]] = []
        self._alternative_snapshots: list[dict[str, Any] | None] = []
        self._in_batch = False
        row = QHBoxLayout()
        self.add_alternative_button = QPushButton("Agregar la selección actual")
        self.add_alternative_button.clicked.connect(self._add_alternative)
        self.remove_alternative_button = QPushButton("Quitar la última")
        self.remove_alternative_button.clicked.connect(self._remove_alternative)
        self.compare_alternatives_button = QPushButton("Comparar alternativas")
        self.compare_alternatives_button.setObjectName("primaryButton")
        self.compare_alternatives_button.clicked.connect(self.compare_alternatives)
        for widget in (self.add_alternative_button, self.remove_alternative_button):
            row.addWidget(widget)
        row.addStretch()
        row.addWidget(self.compare_alternatives_button)
        outer.addLayout(row)
        self.alternatives_table = QTableWidget(0, 5)
        self.alternatives_table.setHorizontalHeaderLabels(
            ["Alternativa", "Panel", "Inversor", "Costo por panel", "Costo por inversor"]
        )
        self.alternatives_table.setMaximumHeight(170)
        self.alternatives_table.horizontalHeader().setStretchLastSection(True)
        outer.addWidget(self.alternatives_table)
        self.alternatives_result_table = ResultsTable()
        self.alternatives_result_table.setVisible(False)
        outer.addWidget(self.alternatives_result_table)
        pick = QHBoxLayout()
        self.alternative_selector = QComboBox()
        self.use_alternative_button = QPushButton("Usar en el diseño")
        self.use_alternative_button.setToolTip("Pone ese panel, inversor y costos en el diseño y lo recalcula.")
        self.use_alternative_button.clicked.connect(self._use_selected_alternative)
        pick.addWidget(QLabel("Alternativa:"))
        pick.addWidget(self.alternative_selector)
        pick.addWidget(self.use_alternative_button)
        pick.addStretch()
        self.alternative_pick_row = QWidget()
        self.alternative_pick_row.setLayout(pick)
        self.alternative_pick_row.setVisible(False)
        outer.addWidget(self.alternative_pick_row)
        return group

    @staticmethod
    def _alternative_label(index: int) -> str:
        return f"Alternativa {chr(ord('A') + index)}"

    def _add_alternative(self) -> None:
        if len(self._alternatives) >= self._MAX_ALTERNATIVES:
            QMessageBox.information(self, "Máximo de alternativas", f"Se comparan hasta {self._MAX_ALTERNATIVES} a la vez.")
            return
        panel, inverter = self.panel_combo.currentText(), self.inverter_combo.currentText()
        if not panel or not inverter:
            QMessageBox.warning(self, "Falta elegir componentes", "Elegí un panel y un inversor en el paso Catálogo primero.")
            return
        self._alternatives.append({
            "panel": panel, "inverter": inverter,
            "panel_cost": self.cost_per_panel_spin.value(), "inverter_cost": self.cost_inverter_spin.value(),
        })
        self._refresh_alternatives_table()

    def _remove_alternative(self) -> None:
        if self._alternatives:
            self._read_alternative_costs()
            self._alternatives.pop()
            self._refresh_alternatives_table()

    def _refresh_alternatives_table(self) -> None:
        table = self.alternatives_table
        table.setRowCount(len(self._alternatives))
        for r, alt in enumerate(self._alternatives):
            for c, text in enumerate((self._alternative_label(r), alt["panel"], alt["inverter"],
                                      f"{alt['panel_cost']:g}", f"{alt['inverter_cost']:g}")):
                item = QTableWidgetItem(text)
                if c < 3:
                    item.setFlags(item.flags() & ~Qt.ItemIsEditable)
                table.setItem(r, c, item)
        table.resizeColumnsToContents()
        table.horizontalHeader().setStretchLastSection(True)

    def _read_alternative_costs(self) -> bool:
        """Pasa a `self._alternatives` los costos editados en la tabla. False (avisando) si alguno no es un número."""
        for r, alt in enumerate(self._alternatives):
            for column, key in ((3, "panel_cost"), (4, "inverter_cost")):
                item = self.alternatives_table.item(r, column)
                try:
                    value = float(item.text().replace(",", ".")) if item is not None else alt[key]
                except ValueError:
                    value = -1.0
                if value < 0:
                    QMessageBox.warning(
                        self, "Costo inválido",
                        f"{self._alternative_label(r)}: el costo «{item.text() if item else ''}» no es un número válido.",
                    )
                    return False
                alt[key] = value
        return True

    @contextmanager
    def _batch_calculation(self):
        """Corre dimensionamiento, simulación y economía sin diálogos modales: los avisos y
        errores se juntan en la lista que devuelve, para mostrarlos en la tabla."""
        messages: list[str] = []

        def make_stub(result):
            def stub(*args, **_kwargs):
                messages.append(" ".join(str(a) for a in args[1:3] if isinstance(a, str)))
                return result
            return staticmethod(stub)

        patched = {
            "warning": QMessageBox.StandardButton.Ok, "critical": QMessageBox.StandardButton.Ok,
            "information": QMessageBox.StandardButton.Ok, "question": QMessageBox.StandardButton.No,
        }
        originals = {name: QMessageBox.__dict__.get(name, getattr(QMessageBox, name)) for name in patched}
        for name, result in patched.items():
            setattr(QMessageBox, name, make_stub(result))
        self._in_batch = True
        try:
            yield messages
        finally:
            self._in_batch = False
            for name, original in originals.items():
                setattr(QMessageBox, name, original)

    def _calculate_current_selection(self, weather) -> dict[str, Any] | None:
        """Dimensiona, simula y calcula la economía de la selección actual. Devuelve sus cifras
        (como las de un escenario guardado) o `None` si algún paso no se pudo calcular."""
        design = self._state.design
        design.sizing_result = design.simulation_summary = design.economic_result = design.capex = None
        self._perform_sizing(self.panel_combo.currentText(), self.inverter_combo.currentText(), weather)
        if design.sizing_result is None:
            return None
        self._run_simulation()
        if design.simulation_summary is None:
            return None
        self._run_economics()
        if design.economic_result is None or design.capex is None:
            return None
        snapshot = design.to_snapshot()
        snapshot.update(self._scenario_metrics())
        return snapshot

    def compare_alternatives(self) -> None:
        project = self._require_project()
        design = self._state.design
        if project is None:
            return
        if len(self._alternatives) < 2:
            QMessageBox.information(self, "Faltan alternativas", "Agregá al menos dos alternativas para compararlas.")
            return
        if design.sizing_result is None:
            QMessageBox.warning(
                self, "Falta el diseño", "Dimensioná, simulá y calculá la economía con tu opción actual primero: la "
                "comparación usa esos mismos datos del proyecto.",
            )
            return
        if not self._read_alternative_costs():
            return
        weather = self._get_weather(project)
        if weather is None:
            QMessageBox.warning(self, "Falta el clima", "Calculá el dimensionamiento primero para descargar el clima.")
            return

        original = {
            "panel": self.panel_combo.currentText(), "inverter": self.inverter_combo.currentText(),
            "panel_cost": self.cost_per_panel_spin.value(), "inverter_cost": self.cost_inverter_spin.value(),
            "had_simulation": design.simulation_summary is not None, "had_economics": design.economic_result is not None,
        }
        snapshots: list[dict[str, Any] | None] = []
        errors: list[str] = []
        self.compare_alternatives_button.setEnabled(False)
        try:
            with self._batch_calculation() as messages:
                for alt in self._alternatives:
                    del messages[:]
                    self._select_alternative_inputs(alt["panel"], alt["inverter"], alt["panel_cost"], alt["inverter_cost"])
                    snapshot = self._calculate_current_selection(weather)
                    snapshots.append(snapshot)
                    errors.append("" if snapshot is not None else (messages[-1] if messages else "no se pudo calcular"))
                # El diseño vuelve a lo que el usuario tenía (y a sus resultados).
                self._select_alternative_inputs(
                    original["panel"], original["inverter"], original["panel_cost"], original["inverter_cost"]
                )
                design.sizing_result = None
                self._perform_sizing(original["panel"], original["inverter"], weather)
                if design.sizing_result is not None and original["had_simulation"]:
                    self._run_simulation()
                    if original["had_economics"] and design.simulation_summary is not None:
                        self._run_economics()
        finally:
            self.compare_alternatives_button.setEnabled(True)
        self._alternative_snapshots = snapshots
        self._show_alternatives_result(snapshots, errors)
        self._append_result(f"\nComparación de {len(snapshots)} alternativas lista (paso Informe).")

    def _select_alternative_inputs(self, panel: str, inverter: str, panel_cost: float, inverter_cost: float) -> None:
        self.panel_picker.set_selected(panel)
        self.inverter_picker.set_selected(inverter)
        self.cost_per_panel_spin.setValue(panel_cost)
        self.cost_inverter_spin.setValue(inverter_cost)

    def _show_alternatives_result(self, snapshots: list[dict[str, Any] | None], errors: list[str]) -> None:
        shown = [(self._alternative_label(i), snap) for i, snap in enumerate(snapshots) if snap is not None]
        self.alternative_selector.clear()
        for i, snap in enumerate(snapshots):
            if snap is not None:
                self.alternative_selector.addItem(self._alternative_label(i), i)
        failed = [f"{self._alternative_label(i)}: {errors[i]}" for i, snap in enumerate(snapshots) if snap is None]
        if len(shown) >= 1:
            table = scenario_comparison_table(shown)
            self.alternatives_result_table.set_rows(table.headers, table.rows, align_right_from=None)
            bold = QFont(self.alternatives_result_table.font())
            bold.setBold(True)
            for r, marks in enumerate(table.best):
                for c in marks:
                    item = self.alternatives_result_table.item(r, c)
                    item.setFont(bold)
                    item.setForeground(QColor("#1f7a45"))
                    item.setBackground(QColor("#e3f3e8"))
            if failed:
                row = self.alternatives_result_table.rowCount()
                self.alternatives_result_table.insertRow(row)
                self.alternatives_result_table.setItem(row, 0, QTableWidgetItem("No se pudieron calcular"))
                self.alternatives_result_table.setItem(row, 1, QTableWidgetItem(" | ".join(failed)))
        else:
            self.alternatives_result_table.set_rows(
                ["Alternativa", "Motivo"], [[self._alternative_label(i), errors[i]] for i in range(len(snapshots))],
                align_right_from=None,
            )
        self.alternatives_result_table.setVisible(True)
        self.alternative_pick_row.setVisible(len(shown) >= 1)

    def _use_selected_alternative(self) -> None:
        index = self.alternative_selector.currentData()
        if index is None or index >= len(self._alternatives):
            return
        alt = self._alternatives[int(index)]
        self._select_alternative_inputs(alt["panel"], alt["inverter"], alt["panel_cost"], alt["inverter_cost"])
        self._append_result(f"\nSe pasó la {self._alternative_label(int(index))} al diseño: recalculando…")
        self._recalculate_all()

    def _build_proposal_group(self) -> QGroupBox:
        group = QGroupBox("Propuesta comercial para el cliente")
        self.proposal_group = group
        outer = QVBoxLayout(group)
        outer.addWidget(_step_intro(
            "Un documento para el cliente: precio final, ahorro, equipos y garantías, impacto ambiental y "
            "condiciones. Muestra el precio de venta (costo × (1 + margen)), no los costos, y el recupero se "
            "calcula con ese precio. Necesita la economía calculada."
        ))
        form = QFormLayout()
        terms = ProposalTerms()
        self.margin_spin = _percent_spin(terms.margin * 100, maximum=300.0)
        self.margin_spin.setToolTip("Margen sobre el costo total de la instalación (CAPEX del paso Economía).")
        form.addRow("Margen sobre el costo", self.margin_spin)
        self.proposal_price_label = QLabel("Calculá la economía para ver el precio.")
        form.addRow("Precio al cliente", self.proposal_price_label)
        self.validity_days_spin = _int_spin(terms.validity_days, 1, 180)
        self.validity_days_spin.setSuffix(" días")
        form.addRow("Validez de la oferta", self.validity_days_spin)
        self.payment_terms_edit = QLineEdit(terms.payment_terms)
        form.addRow("Forma de pago", self.payment_terms_edit)
        self.installation_time_edit = QLineEdit(terms.installation_time)
        form.addRow("Plazo de instalación", self.installation_time_edit)
        self.includes_text = QPlainTextEdit("\n".join(terms.includes))
        self.includes_text.setMaximumHeight(90)
        form.addRow("Incluye (uno por línea)", self.includes_text)
        self.excludes_text = QPlainTextEdit("\n".join(terms.excludes))
        self.excludes_text.setMaximumHeight(70)
        form.addRow("No incluye (uno por línea)", self.excludes_text)
        for attr, label, value, maximum in (
            ("warranty_panel_product_spin", "Garantía de producto de los paneles", terms.warranty_panel_product_years, 40),
            ("warranty_panel_performance_spin", "Garantía de rendimiento de los paneles", terms.warranty_panel_performance_years, 40),
            ("warranty_inverter_spin", "Garantía del inversor", terms.warranty_inverter_years, 30),
            ("warranty_battery_spin", "Garantía de las baterías", terms.warranty_battery_years, 30),
            ("warranty_installation_spin", "Garantía de la instalación", terms.warranty_installation_years, 20),
        ):
            spin = _int_spin(value, 0, maximum)
            _years_suffix(spin)
            setattr(self, attr, spin)
            form.addRow(label, spin)
        outer.addLayout(form)
        self.margin_spin.valueChanged.connect(self._refresh_proposal_price)

        row = QHBoxLayout()
        self.company_button = QPushButton("Datos de la empresa…")
        self.company_button.clicked.connect(self._edit_company)
        self.proposal_button = QPushButton("Generar propuesta HTML")
        self.proposal_button.setObjectName("primaryButton")
        self.proposal_button.clicked.connect(self._generate_proposal)
        self.proposal_pdf_button = QPushButton("Propuesta en PDF")
        self.proposal_pdf_button.clicked.connect(self._export_proposal_pdf)
        row.addWidget(self.company_button)
        row.addStretch()
        row.addWidget(self.proposal_button)
        row.addWidget(self.proposal_pdf_button)
        outer.addLayout(row)
        return group

    # --- construcción de widgets -------------------------------------

    def _build_selection_guide(self) -> QGroupBox:
        group = QGroupBox("Cómo elegir panel e inversor")
        group.setCheckable(True)
        group.setChecked(True)
        layout = QVBoxLayout(group)
        text = QLabel(
            "<b>1. Panel</b> — Empezá por la potencia (W) y el tamaño: más potencia por panel significa menos "
            "paneles, menos estructura y menos cableado, pero paneles más grandes y pesados de manejar en un techo. "
            "Una eficiencia mayor rinde más en el mismo espacio. Si el sitio es muy caluroso, mirá también el "
            "coeficiente de temperatura (cuanto menos negativo, mejor).<br><br>"
            "<b>2. Inversor</b> — Elegí su potencia AC cerca de la potencia del arreglo: lo ideal es que la potencia "
            "de los paneles (DC) sea entre 1,0 y 1,3 veces la del inversor (AC). Menos de 0,8 deja al inversor "
            "subutilizado; más de 1,4 recorta producción en las horas pico. Verificá que la tensión de la red "
            "coincida (monofásico 220 V o trifásico 380 V). Si el sistema lleva batería (híbrido o aislado), "
            "necesitás un inversor que la soporte.<br><br>"
            "<b>3. Que se lleven bien</b> — Los paneles se conectan en serie (strings): la tensión del string "
            "tiene que caer dentro del rango MPPT del inversor, tanto en frío (sube la tensión) como en calor "
            "(baja), sin pasar su Vdc máx. Y la corriente de los paneles no debe superar la entrada del inversor. "
            "No hace falta calcularlo a mano: al dimensionar, el programa lo verifica y, si no son compatibles, "
            "te explica por qué y te propone equipos que sí funcionan.<br><br>"
            "<b>4. Tip práctico</b> — Para una primera vuelta, usá el predimensionado para saber qué potencia "
            "necesitás y tocá «Aplicar recomendaciones» acá abajo: las listas se acotan a los equipos que "
            "cumplen estos criterios, del más conveniente al menos. Probá un par de combinaciones y comparás "
            "resultados recalculando el dimensionamiento. La pestaña Catálogo del programa permite comparar "
            "equipos lado a lado."
        )
        text.setWordWrap(True)
        text.setTextFormat(Qt.RichText)
        layout.addWidget(text)
        group.toggled.connect(text.setVisible)
        return group

    def _build_recommendation_group(self) -> QGroupBox:
        group = QGroupBox("Recomendación según la guía")
        layout = QVBoxLayout(group)

        row = QHBoxLayout()
        row.addWidget(QLabel("Potencia objetivo del arreglo"))
        self.rec_target_kwp_spin = NoScrollDoubleSpinBox()
        self.rec_target_kwp_spin.setRange(0, 1_000_000)
        self.rec_target_kwp_spin.setDecimals(2)
        self.rec_target_kwp_spin.setSingleStep(0.5)
        self.rec_target_kwp_spin.setSuffix(" kWp")
        self.rec_target_kwp_spin.setSpecialValueText("Sin definir")
        self.rec_target_kwp_spin.setMinimumWidth(130)
        row.addWidget(self.rec_target_kwp_spin)
        self.rec_use_prelim_button = QPushButton("Usar el predimensionado")
        self.rec_use_prelim_button.setEnabled(False)
        self.rec_use_prelim_button.setToolTip("Calculá el predimensionado (paso 1) para usar su potencia.")
        self.rec_use_prelim_button.clicked.connect(self._use_prelim_target)
        row.addWidget(self.rec_use_prelim_button)
        row.addSpacing(24)
        row.addWidget(QLabel("Red eléctrica"))
        self.rec_grid_combo = QComboBox()
        for key, label in GRID_LABELS.items():
            self.rec_grid_combo.addItem(label, key)
        row.addWidget(self.rec_grid_combo)
        row.addStretch()
        self.rec_apply_button = QPushButton("Aplicar recomendaciones")
        self.rec_apply_button.setObjectName("primaryButton")
        self.rec_apply_button.clicked.connect(self._apply_recommendations)
        row.addWidget(self.rec_apply_button)
        layout.addLayout(row)

        criteria_row = QHBoxLayout()
        self.rec_panel_criteria_label = QLabel("")
        self.rec_inverter_criteria_label = QLabel("")
        for label in (self.rec_panel_criteria_label, self.rec_inverter_criteria_label):
            label.setObjectName("recommendCriteria")
            label.setWordWrap(True)
            label.setTextFormat(Qt.RichText)
            label.setAlignment(Qt.AlignTop | Qt.AlignLeft)
            criteria_row.addWidget(label, stretch=1)
        layout.addLayout(criteria_row)

        self._prelim_kwp: float | None = None
        self._rec_cascading = False
        self.rec_target_kwp_spin.valueChanged.connect(self._on_recommendation_criteria_changed)
        self.rec_grid_combo.currentIndexChanged.connect(self._on_recommendation_criteria_changed)
        return group

    def _build_battery_group(self) -> QGroupBox:
        group = QGroupBox("Batería")
        form = QFormLayout(group)
        self.battery_combo = QComboBox()
        self.battery_combo.addItems(self._state.catalog.batteries.list_names())
        form.addRow("Batería elegida", self.battery_combo)
        form.addRow(QLabel("Cargá baterías propias en la pestaña Catálogo del programa."))
        self.battery_group = group
        return group

    def _build_catalog_group(self) -> QGroupBox:
        group = QGroupBox("Catálogo")
        form = QFormLayout(group)
        catalog = self._state.catalog

        self.panel_picker = ComponentPicker(
            lambda: panel_table(catalog.panels), "stc_power_w", "W", _describe_panel, noun="panel"
        )
        self.panel_combo = self.panel_picker.combo
        form.setLabelAlignment(Qt.AlignRight | Qt.AlignTop)
        form.setVerticalSpacing(14)
        form.addRow("Panel", self.panel_picker)

        self.inverter_picker = ComponentPicker(
            lambda: inverter_table(catalog.inverters), "pac_w", "W", _describe_inverter, noun="inversor"
        )
        self.inverter_combo = self.inverter_picker.combo
        form.addRow("Inversor", self.inverter_picker)
        self.panel_picker.set_recommender(
            lambda table: recommend_panels(table, self._recommendation_criteria(), self.inverter_picker.selected_row())
        )
        self.inverter_picker.set_recommender(
            lambda table: recommend_inverters(table, self._recommendation_criteria(), self.panel_picker.selected_row())
        )
        self.panel_picker.changed.connect(lambda *_: self._on_picker_changed(self.inverter_picker))
        self.inverter_picker.changed.connect(lambda *_: self._on_picker_changed(self.panel_picker))
        form.addRow(QLabel(
            "La lista se acota sola mientras escribís o filtrás. Para ver todas las características "
            "y comparar equipos, usá la pestaña Catálogo del programa."
        ))
        return group

    # --- recomendación de panel e inversor -----------------------------

    def _recommendation_criteria(self) -> RecommendationCriteria:
        project = self._state.current_project
        installation = project.installation_type if project is not None else InstallationType.RESIDENTIAL
        max_air = None
        min_cell, max_cell = design_cell_temperatures(None)
        weather = self._weather
        if weather is not None:
            min_cell, max_cell = design_cell_temperatures(weather)
            temps = weather.data["temp_air"].dropna() if "temp_air" in weather.data else None
            if temps is not None and not temps.empty and not weather.is_fallback:
                max_air = float(temps.max())
        target = self.rec_target_kwp_spin.value()
        return RecommendationCriteria(
            target_kwp=target if target > 0 else None,
            installation_type=installation,
            grid=self.rec_grid_combo.currentData() or GRID_ANY,
            max_air_temp_c=max_air,
            min_cell_temp_c=min_cell,
            max_cell_temp_c=max_cell,
        )

    def _refresh_recommendation_texts(self) -> None:
        criteria = self._recommendation_criteria()
        panel_lines = panel_criteria_text(criteria, self.inverter_picker.selected_row())
        inverter_lines = inverter_criteria_text(criteria, self.panel_picker.selected_row())
        if criteria.needs_battery and not self._catalog_has_hybrid_inverter():
            inverter_lines.append(
                "<span style='color:#b45309'>No hay inversores híbridos en el catálogo: cargá uno propio "
                "en la pestaña Catálogo del programa.</span>"
            )
        if criteria.max_air_temp_c is None:
            panel_lines.append("Temperatura del sitio todavía sin datos de clima: no se exige coef. de temperatura")

        def bullets(title: str, lines: list[str]) -> str:
            return f"<b>{title}</b><br>" + "<br>".join(f"• {line}" for line in lines)

        self.rec_panel_criteria_label.setText(bullets("Panel recomendado", panel_lines))
        self.rec_inverter_criteria_label.setText(bullets("Inversor recomendado", inverter_lines))
        self.rec_use_prelim_button.setEnabled(self._prelim_kwp is not None)

    def _catalog_has_hybrid_inverter(self) -> bool:
        table = inverter_table(self._state.catalog.inverters)
        return bool((table["inverter_type"] == "Híbrido").any())

    def _on_recommendation_criteria_changed(self, *_args) -> None:
        self._refresh_recommendation_texts()
        if self._rec_cascading:
            return
        self._rec_cascading = True
        try:
            self.panel_picker.invalidate_recommendations()
            self.inverter_picker.invalidate_recommendations()
        finally:
            self._rec_cascading = False
        self._refresh_recommendation_texts()

    def _on_picker_changed(self, other: ComponentPicker) -> None:
        """Panel e inversor se recomiendan uno en función del otro (strings
        compatibles): al cambiar uno se recalculan los recomendados del otro."""
        if self._rec_cascading:
            return
        self._rec_cascading = True
        try:
            other.invalidate_recommendations()
        finally:
            self._rec_cascading = False
        self._refresh_recommendation_texts()

    def _use_prelim_target(self) -> None:
        if self._prelim_kwp is not None:
            self.rec_target_kwp_spin.setValue(self._prelim_kwp)

    def _apply_recommendations(self) -> None:
        if self.rec_target_kwp_spin.value() <= 0 and self._prelim_kwp is not None:
            self.rec_target_kwp_spin.setValue(self._prelim_kwp)
        for picker in (self.inverter_picker, self.panel_picker):
            picker.ensure_loaded()
            picker.recommend_check.setChecked(True)
            picker.apply_filters()
        # El inversor quedó elegido según el panel anterior: con el panel
        # recomendado ya elegido, se vuelve a acotar el inversor.
        self.inverter_picker.invalidate_recommendations()
        self._refresh_recommendation_texts()

    def _build_consumption_group(self) -> QGroupBox:
        group = QGroupBox("Consumo y cobertura")
        self.consumption_group = group
        layout = QVBoxLayout(group)

        self.consumption_editor = ConsumptionEditor(
            self._state.catalog.appliances, on_appliance_added=self._state.save_catalog
        )
        self.consumption_spin = self.consumption_editor.total_spin
        self.consumption_editor.bills_changed.connect(self._persist_consumption)
        self.consumption_editor.consumption_applied.connect(self._on_consumption_applied)
        self.consumption_editor.load_shape_combo.currentIndexChanged.connect(self._persist_consumption)
        # Un total tipeado a mano también se guarda en el proyecto (antes se perdía al reabrirlo).
        self.consumption_spin.editingFinished.connect(self._persist_consumption)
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
        self.economic_group = group
        columns = QGridLayout(group)
        cost_box, cost_form = _sub_form("Costos de la instalación")
        tariff_box, tariff_form = _sub_form("Tarifa eléctrica (en pesos)")
        analysis_box, analysis_form = _sub_form("Análisis y financiamiento")
        columns.addWidget(cost_box, 0, 0)
        columns.addWidget(analysis_box, 1, 0)
        columns.addWidget(tariff_box, 0, 1, 2, 1)
        columns.setColumnStretch(0, 1)
        columns.setColumnStretch(1, 1)
        columns.setRowStretch(2, 1)

        # Los equipos se cotizan en dólares y la tarifa eléctrica en pesos: se
        # elige la moneda de los costos y, si es US$, el tipo de cambio para
        # pasar todo a pesos antes de compararlo con el ahorro en la factura.
        self.cost_currency_combo = QComboBox()
        self.cost_currency_combo.addItem("US$ (dólares)", "USD")
        self.cost_currency_combo.addItem("$ (pesos)", "ARS")
        self.cost_currency_combo.setToolTip(
            "Moneda en la que cargás los costos de equipos, mano de obra y O&M. La tarifa eléctrica "
            "siempre va en pesos; si los costos están en dólares se convierten con el tipo de cambio."
        )
        cost_form.addRow("Moneda de los costos", self.cost_currency_combo)
        self.exchange_rate_spin = NoScrollDoubleSpinBox()
        self.exchange_rate_spin.setRange(1, 1_000_000)
        self.exchange_rate_spin.setDecimals(2)
        self.exchange_rate_spin.setValue(DEFAULT_EXCHANGE_RATE)
        self.exchange_rate_spin.setSuffix(" $ por US$")
        self.exchange_rate_spin.setToolTip("Tipo de cambio para pasar los costos en dólares a pesos (actualizalo al del día).")
        self.exchange_rate_label = QLabel("Tipo de cambio")
        cost_form.addRow(self.exchange_rate_label, self.exchange_rate_spin)

        self.cost_per_panel_spin = _money_spin(180)
        self.cost_inverter_spin = _money_spin(900)
        self.cost_structure_per_panel_spin = _money_spin(35)
        self.cost_bos_spin = _money_spin(400)
        self.cost_labor_spin = _money_spin(1200)
        self.cost_battery_spin = _money_spin(1500)
        self.cost_battery_label = QLabel("Costo por batería")
        cost_form.addRow("Costo por panel", self.cost_per_panel_spin)
        cost_form.addRow("Costo por inversor", self.cost_inverter_spin)
        cost_form.addRow("Estructura, por panel", self.cost_structure_per_panel_spin)
        cost_form.addRow(self.cost_battery_label, self.cost_battery_spin)
        cost_form.addRow("BOS eléctrico", self.cost_bos_spin)
        cost_form.addRow("Mano de obra e ingeniería", self.cost_labor_spin)

        self.opex_spin = _money_spin(80)
        cost_form.addRow("O&M anual", self.opex_spin)
        self._cost_spins = (
            self.cost_per_panel_spin, self.cost_inverter_spin, self.cost_structure_per_panel_spin,
            self.cost_bos_spin, self.cost_labor_spin, self.cost_battery_spin, self.opex_spin,
        )
        self.cost_currency_combo.currentIndexChanged.connect(self._sync_cost_currency)
        self.inverter_replacement_spin = _int_spin(0, 0, 40)
        self.inverter_replacement_spin.setSpecialValueText("(sin reemplazo)")
        self.inverter_replacement_spin.setPrefix("año ")
        self.inverter_replacement_spin.setToolTip(
            "Los inversores suelen durar 10 a 15 años, menos que los paneles: indicá en qué año se reemplazan "
            "(al costo por inversor de arriba, escalado como el O&M)."
        )
        cost_form.addRow("Reemplazo de inversores", self.inverter_replacement_spin)
        self.battery_life_spin = _int_spin(0, 0, 30)
        self.battery_life_spin.setSpecialValueText("(automático, según ciclos)")
        _years_suffix(self.battery_life_spin)
        self.battery_life_spin.setToolTip(
            "Años que dura el banco de baterías antes de reemplazarlo (al costo por batería de arriba, escalado "
            "como el O&M). En automático sale de los ciclos que hace en la simulación horaria y de los ciclos de "
            "la ficha (o típicos de la química), con un tope por envejecimiento."
        )
        self.battery_life_label = QLabel("Vida de las baterías")
        cost_form.addRow(self.battery_life_label, self.battery_life_spin)

        self.tariff_spin = _money_spin(120)
        self.use_bill_price_button = QPushButton("Estimar de las facturas")
        self.use_bill_price_button.setToolTip(
            "Separa por mínimos cuadrados el cargo fijo del precio del kWh a partir de las facturas con importe "
            "(con 3 o más facturas de consumos distintos). Los importes ya incluyen impuestos."
        )
        self.use_bill_price_button.clicked.connect(self._use_bill_price)
        tariff_row_widget = QWidget()
        tariff_row = QHBoxLayout(tariff_row_widget)
        tariff_row.setContentsMargins(0, 0, 0, 0)
        tariff_row.addWidget(self.tariff_spin)
        tariff_row.addWidget(self.use_bill_price_button)
        tariff_form.addRow("Precio del kWh (tramo 1) [$/kWh]", tariff_row_widget)

        self.fixed_charge_spin = _money_spin(0)
        tariff_form.addRow("Cargo fijo mensual [$]", self.fixed_charge_spin)
        self.tier1_limit_spin = NoScrollDoubleSpinBox()
        self.tier1_limit_spin.setRange(0, 100_000)
        self.tier1_limit_spin.setDecimals(0)
        self.tier1_limit_spin.setSuffix(" kWh/mes")
        self.tier1_limit_spin.setSpecialValueText("(sin tramos)")
        tariff_form.addRow("Tramo 1 hasta", self.tier1_limit_spin)
        self.tier2_price_spin = _money_spin(0)
        tariff_form.addRow("Precio del kWh del tramo 2 [$/kWh]", self.tier2_price_spin)
        self.tax_spin = _percent_spin(0.0, maximum=100.0)
        self.tax_spin.setToolTip("Impuestos sobre energía y cargo fijo. Dejalo en 0 si los precios ya los incluyen.")
        tariff_form.addRow("Impuestos sobre la factura", self.tax_spin)

        self.export_price_spin = _money_spin(60)
        tariff_form.addRow("Precio de inyección [$/kWh] (net billing / venta)", self.export_price_spin)

        self.escalation_spin = _percent_spin(3.0)
        tariff_form.addRow("Escalación anual de tarifa", self.escalation_spin)
        self.consumption_growth_spin = _percent_spin(0.0, maximum=20.0)
        tariff_form.addRow("Crecimiento anual del consumo", self.consumption_growth_spin)

        self.compensation_combo = QComboBox()
        for scheme, label in _COMPENSATION_LABELS.items():
            self.compensation_combo.addItem(label, scheme)
        tariff_form.addRow("Esquema de excedentes", self.compensation_combo)

        self.lifetime_spin = NoScrollDoubleSpinBox()
        self.lifetime_spin.setDecimals(0)
        self.lifetime_spin.setRange(5, 40)
        self.lifetime_spin.setValue(25)
        _years_suffix(self.lifetime_spin)
        analysis_form.addRow("Vida útil analizada", self.lifetime_spin)

        self.analysis_currency_combo = QComboBox()
        self.analysis_currency_combo.addItem("$ (pesos)", "ARS")
        self.analysis_currency_combo.addItem("US$ (dólares)", "USD")
        self.analysis_currency_combo.setToolTip(
            "Moneda en que se expresan VAN, flujo de caja y LCOE. En dólares, cada año se convierte con el "
            "tipo de cambio de ese año (el inicial más la devaluación estimada)."
        )
        analysis_form.addRow("Moneda del análisis", self.analysis_currency_combo)
        self.analysis_currency_combo.currentIndexChanged.connect(self._sync_cost_currency)
        self.devaluation_spin = _percent_spin(0.0, minimum=0.0, maximum=300.0)
        self.devaluation_spin.setToolTip(
            "Devaluación anual estimada del peso. Hace subir en pesos los costos dolarizados y baja en dólares "
            "el ahorro (la tarifa está en pesos). Si es igual a la escalación de la tarifa, el ahorro en "
            "dólares queda constante. 0 = tipo de cambio fijo."
        )
        self.devaluation_label = QLabel("Devaluación anual estimada")
        analysis_form.addRow(self.devaluation_label, self.devaluation_spin)
        self._sync_cost_currency()

        self.discount_rate_spin = _percent_spin(10.0, minimum=1.0)
        self.discount_rate_spin.setToolTip(
            "Tasa de descuento en la moneda del análisis: una tasa en dólares suele ser bastante menor que "
            "una en pesos nominales."
        )
        analysis_form.addRow("Tasa de descuento", self.discount_rate_spin)

        self.down_payment_spin = _percent_spin(100.0, maximum=100.0)
        self.down_payment_spin.setToolTip("Porcentaje de la inversión que se paga al contado; el resto se financia.")
        analysis_form.addRow("Pago inicial (resto financiado)", self.down_payment_spin)
        self.loan_rate_spin = _percent_spin(30.0, maximum=200.0)
        analysis_form.addRow("Tasa anual del crédito", self.loan_rate_spin)
        self.loan_term_spin = _int_spin(5, 1, 30)
        _years_suffix(self.loan_term_spin)
        analysis_form.addRow("Plazo del crédito", self.loan_term_spin)

        return group

    def cost_battery_widgets_visible(self, visible: bool) -> None:
        self.cost_battery_label.setVisible(visible)
        self.cost_battery_spin.setVisible(visible)
        self.battery_life_label.setVisible(visible)
        self.battery_life_spin.setVisible(visible)

    def _battery_replacement_plan(self, sizing, fx: float) -> tuple[tuple[int, ...], float, float | None, bool]:
        """(años de reemplazo, costo de cada uno, vida usada en años, automática).
        Sin baterías: sin reemplazos y vida `None`."""
        design = self._state.design
        if not sizing.n_batteries or not design.battery_name:
            return (), 0.0, None, False
        battery = self._state.catalog.batteries.get(design.battery_name)
        manual = int(self.battery_life_spin.value())
        if manual:
            life, auto = float(manual), False
        else:
            discharged = design.energy_balance.battery_discharged_kwh if design.energy_balance is not None else 0.0
            life, auto = battery_life_years(battery, sizing.n_batteries, discharged), True
        years = battery_replacement_years(life, int(self.lifetime_spin.value()))
        return years, self.cost_battery_spin.value() * fx * sizing.n_batteries, life, auto

    def _battery_assumption_row(self, sizing, view: float = 1.0, cur: str = "$") -> dict[str, str]:
        years, cost, life, auto = self._battery_replacement_plan(sizing, self._cost_to_local())
        if life is None:
            return {}
        origin = "según ciclos simulados y vida de la química" if auto else "indicada"
        text = f"vida {num(life, 1)} años ({origin}); "
        text += (f"reemplazo en {'el año' if len(years) == 1 else 'los años'} " + ", ".join(map(str, years))
                 + f" ({cur} {num(cost * view)} cada uno)") if years else "sin reemplazo dentro de la vida analizada"
        return {"Reemplazo de baterías": text}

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
        if project is not None and "drawing_mount_combo" not in (project.design_inputs or {}):
            self._set_default_drawing_mount(project.installation_type)
        self.stepper.go_to(0)

    # --- estado de los cálculos (sin calcular / vigente / desactualizado) ---

    def _set_calc_state(self, key: str, state: str, text: str | None = None) -> None:
        self._banners[key].set_state(state, text)
        self.stepper.set_step_badge(_CALC_STEP_INDEX[key], {FRESH: "✓", STALE: "⚠"}.get(state, ""))

    def _mark_calculated(self, key: str) -> None:
        """Marca el paso como vigente. Todo lo posterior depende de él: se
        vacía y queda pendiente de recalcular (antes seguía mostrando cifras
        del diseño anterior, sin avisar)."""
        stamp = dt.datetime.now().strftime("%H:%M")
        self._set_calc_state(
            key, FRESH, f"Calculado a las {stamp} con los datos actuales. Si cambiás algo de este paso o de los anteriores, vas a ver acá un aviso."
        )
        downstream = _CALC_ORDER[_CALC_ORDER.index(key) + 1:]
        for later in downstream:
            had_results = self._banners[later].state != PENDING
            self._clear_calc_results(later)
            if had_results:
                self._set_calc_state(
                    later, STALE,
                    f"Hay que recalcular: se volvió a calcular {_CALC_NAMES[key]} y estos resultados ya no corresponden. "
                    f"Presioná «{_CALC_BUTTONS[later]}».",
                )
            else:
                self._set_calc_state(later, PENDING)

    def _clear_calc_results(self, key: str) -> None:
        if key == "simulation":
            self.simulation_kpis.set_cards([])
            self.balance_chart.set_series([])
            self.balance_chart.setVisible(False)
            self.balance_label.setText("")
            for table in (self.simulation_table, self.balance_table, self.loss_table):
                table.setRowCount(0)
                table.setVisible(False)
            for chart in (self.destination_chart, self.coverage_chart, self.daily_chart, self.heatmap_chart):
                chart.set_svg(None)
            for title in self._sim_titles.values():
                title.setVisible(False)
        elif key == "economics":
            self.economics_kpis.set_cards([])
            for table in (self.economics_table, self.capex_table, self.schemes_table):
                table.setRowCount(0)
                table.setVisible(False)
            for chart in (self.capex_chart, self.cashflow_chart):
                chart.set_svg(None)
            for title in self._eco_titles.values():
                title.setVisible(False)

    def _mark_inputs_changed(self, key: str) -> None:
        """Un dato de entrada de `key` cambió después de calcular: los
        resultados que se ven son de los valores anteriores."""
        if self._banners[key].state != FRESH:
            return
        self._set_calc_state(
            key, STALE,
            f"Cambiaste datos de este paso: los resultados de abajo son de los valores anteriores. "
            f"Presioná «{_CALC_BUTTONS[key]}» para actualizarlos.",
        )
        for later in _CALC_ORDER[_CALC_ORDER.index(key) + 1:]:
            if self._banners[later].state == FRESH:
                self._set_calc_state(
                    later, STALE,
                    f"Desactualizado: depende de {_CALC_NAMES[key]}, que tiene cambios sin recalcular.",
                )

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

    def _cost_to_local(self) -> float:
        """Factor para pasar los costos cargados a la moneda de la tarifa (pesos)."""
        if self.cost_currency_combo.currentData() == "USD":
            return self.exchange_rate_spin.value()
        return 1.0

    def _analysis_in_usd(self) -> bool:
        return self.analysis_currency_combo.currentData() == "USD"

    def _currency_symbol(self) -> str:
        """Símbolo de la moneda en que se muestran los resultados económicos."""
        return "US$" if self._analysis_in_usd() else "$"

    def _currency_model(self) -> CurrencyModel:
        return CurrencyModel(
            analysis_currency=self.analysis_currency_combo.currentData(),
            initial_exchange_rate=self.exchange_rate_spin.value(),
            annual_devaluation=self.devaluation_spin.value() / 100,
        )

    def _sync_cost_currency(self, *_args) -> None:
        usd = self.cost_currency_combo.currentData() == "USD"
        needs_fx = usd or self._analysis_in_usd()
        self.exchange_rate_spin.setVisible(needs_fx)
        self.exchange_rate_label.setVisible(needs_fx)
        self.devaluation_spin.setVisible(needs_fx)
        self.devaluation_label.setVisible(needs_fx)
        for spin in self._cost_spins:
            spin.setPrefix("US$ " if usd else "$ ")

    def _watch_calc_inputs(self) -> None:
        """Conecta los campos de entrada de cada cálculo para avisar cuando
        cambian después de haberlo calculado."""
        from PySide6.QtWidgets import QAbstractSpinBox

        def watch(widget: QWidget, key: str) -> None:
            if isinstance(widget, QComboBox):
                widget.currentIndexChanged.connect(lambda *_: self._mark_inputs_changed(key))
            elif isinstance(widget, QCheckBox):
                widget.toggled.connect(lambda *_: self._mark_inputs_changed(key))
            elif isinstance(widget, QAbstractSpinBox):
                widget.valueChanged.connect(lambda *_: self._mark_inputs_changed(key))

        for widget in (self.consumption_spin, self.coverage_spin):
            watch(widget, "sizing")
        for widget in self.sizing_params_group.findChildren(QWidget):
            watch(widget, "sizing")
        for combo in (self.panel_combo, self.inverter_combo, self.battery_combo):
            combo.currentTextChanged.connect(lambda *_: self._catalog_selection_changed())
        for widget in self.losses_group.findChildren(QWidget):
            watch(widget, "simulation")
        self.losses_group.toggled.connect(lambda *_: self._mark_inputs_changed("simulation"))
        watch(self.thermal_mounting_combo, "simulation")
        for widget in self.economic_group.findChildren(QWidget):
            watch(widget, "economics")

    def _catalog_selection_changed(self) -> None:
        """Sólo cuenta si la selección difiere de la que se dimensionó (el
        filtro del buscador también cambia el combo mientras se escribe)."""
        design = self._state.design
        if design.sizing_result is None:
            return
        battery = self.battery_combo.currentText().strip() or None
        sizing_battery = design.battery_name
        if (
            self.panel_combo.currentText() != design.panel_name
            or self.inverter_combo.currentText() != design.inverter_name
            or (design.sizing_result.n_batteries and battery != sizing_battery)
        ):
            self._mark_inputs_changed("sizing")

    def _clear_results(self) -> None:
        """Vacía tablas y gráficos del proyecto anterior."""
        self.balance_chart.set_series([])
        self.balance_chart.setVisible(False)
        self.balance_label.setText("")
        for table in (self.sizing_table, self.simulation_table, self.balance_table, self.loss_table,
                      self.economics_table, self.capex_table, self.schemes_table):
            table.setRowCount(0)
            table.setVisible(False)
        for chart in (self.unifilar_chart, self.layout_chart, self.destination_chart, self.coverage_chart,
                      self.daily_chart, self.heatmap_chart, self.capex_chart, self.cashflow_chart):
            chart.set_svg(None)
        for title in (self.unifilar_title, self.layout_title, *self._sim_titles.values(), *self._eco_titles.values()):
            title.setVisible(False)
        self.sizing_warning_label.setText("")
        for kpis in (self.sizing_kpis, self.simulation_kpis, self.economics_kpis):
            kpis.set_cards([])
        for key in _CALC_ORDER:
            self._set_calc_state(key, PENDING)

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
                    profile = project.load_profile_12x24
                    if profile:
                        source = "Curva de carga medida"
                    elif monthly:
                        source = "Facturas eléctricas"
                    else:
                        source = "Total anual guardado en el proyecto"
                    self.consumption_editor.set_annual_consumption(
                        project.annual_consumption_kwh, monthly, source, profile
                    )
                    self.prelim_consumption_spin.setValue(project.annual_consumption_kwh)
        finally:
            self._loading_consumption = False

    # --- datos de entrada guardados con el proyecto -------------------------

    def _persisted_input_widgets(self) -> dict[str, QWidget]:
        """Campos de los pasos de Diseño que se guardan con el proyecto, por
        nombre de atributo (estable entre versiones de la app)."""
        from PySide6.QtWidgets import QAbstractSpinBox

        widgets: dict[str, QWidget] = {}
        for name, widget in vars(self).items():
            if name in _NOT_PERSISTED_INPUTS or not name.endswith(("_spin", "_combo", "_check", "_edit", "_text")):
                continue
            if isinstance(widget, (QAbstractSpinBox, QComboBox, QCheckBox, QLineEdit, QPlainTextEdit)):
                widgets[name] = widget
        for name, spin in self.loss_spins.items():
            widgets[f"loss_{name}"] = spin
        widgets["losses_group"] = self.losses_group
        return widgets

    def _collect_design_inputs(self) -> dict[str, Any]:
        values: dict[str, Any] = {}
        for name, widget in self._persisted_input_widgets().items():
            if isinstance(widget, QComboBox):
                values[name] = widget.currentText()
            elif isinstance(widget, (QCheckBox, QGroupBox)):
                values[name] = widget.isChecked()
            elif isinstance(widget, QLineEdit):
                values[name] = widget.text()
            elif isinstance(widget, QPlainTextEdit):
                values[name] = widget.toPlainText()
            else:
                values[name] = widget.value()
        values["panel_name"] = self.panel_combo.currentText()
        values["obstacles"] = self.obstacle_editor.rows()
        values["inverter_name"] = self.inverter_combo.currentText()
        return values

    def _restore_design_inputs(self, project) -> None:
        """Pone en los campos lo guardado en el proyecto; lo que no esté
        guardado vuelve al valor inicial (no queda el del proyecto anterior)."""
        self._inputs_timer.stop()
        self._inputs_project = project
        if project is None:
            return
        values = {**self._input_defaults, **(project.design_inputs or {})}
        widgets = self._persisted_input_widgets()
        self._restoring_inputs = True
        try:
            for name, value in values.items():
                widget = widgets.get(name)
                if widget is None or value is None:
                    continue
                try:
                    if isinstance(widget, QComboBox):
                        index = widget.findText(str(value))
                        if index >= 0:
                            widget.setCurrentIndex(index)
                    elif isinstance(widget, (QCheckBox, QGroupBox)):
                        widget.setChecked(bool(value))
                    elif isinstance(widget, QLineEdit):
                        widget.setText(str(value))
                    elif isinstance(widget, QPlainTextEdit):
                        widget.setPlainText(str(value))
                    else:
                        widget.setValue(value)
                except (TypeError, ValueError):
                    continue  # dato guardado por otra versión con otro tipo: se ignora
            for key, picker in (("panel_name", self.panel_picker), ("inverter_name", self.inverter_picker)):
                name = (project.design_inputs or {}).get(key)
                if name:
                    picker.set_selected(name)
            obstacles = values.get("obstacles")
            self.obstacle_editor.set_rows(obstacles if isinstance(obstacles, list) else [])
            self._refresh_sun_path()
        finally:
            self._restoring_inputs = False

    def _watch_persisted_inputs(self) -> None:
        for widget in [*self._persisted_input_widgets().values(), self.panel_combo, self.inverter_combo]:
            if isinstance(widget, QComboBox):
                widget.currentIndexChanged.connect(self._schedule_inputs_save)
            elif isinstance(widget, (QCheckBox, QGroupBox)):
                widget.toggled.connect(self._schedule_inputs_save)
            elif isinstance(widget, (QLineEdit, QPlainTextEdit)):
                widget.textChanged.connect(self._schedule_inputs_save)
            else:
                widget.valueChanged.connect(self._schedule_inputs_save)

    def _schedule_inputs_save(self, *_args) -> None:
        if not self._restoring_inputs and self._inputs_project is not None:
            self._inputs_timer.start()

    def flush_design_inputs(self) -> None:
        """Guarda ya lo pendiente (al cambiar de proyecto o cerrar la app)."""
        pending = self._inputs_timer.isActive()
        self._inputs_timer.stop()
        target = self._inputs_project
        if target is None or not pending:
            return
        current = self._state.current_project
        if current is not None and current.id == target.id:
            target = current  # pudo reemplazarse al editar nombre/sitio
        try:
            record = self._state.repository.get_project(target.id)
        except KeyError:
            return  # proyecto borrado: no hay que «resucitarlo»
        target.design_inputs = self._collect_design_inputs()
        try:
            self._state.repository.save_project(target, record.client_id, record.status)
        except Exception as exc:  # noqa: BLE001 - guardar no debe tirar abajo la UI
            self._append_result(f"No se pudieron guardar los datos del diseño: {exc}")

    def _persist_consumption(self) -> None:
        """Guarda en el proyecto las facturas, el perfil y el consumo adoptado,
        conservando su cliente y estado en la base."""
        project = self._state.current_project
        if project is None or self._loading_consumption:
            return
        project.consumption_bills = self.consumption_editor.bills()
        project.load_shape = self.consumption_editor.load_shape()
        project.load_profile_12x24 = self.consumption_editor.load_profile()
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
            f"Consumo adoptado: {num(self.consumption_spin.value())} kWh/año ({self.consumption_editor.source_description()})"
        )

    def _use_bill_price(self) -> None:
        estimate = estimate_tariff_from_bills(self.consumption_editor.bills())
        if estimate is None:
            QMessageBox.information(
                self, "Sin importes", "Ninguna factura cargada informa el importe: cargalo en el paso Consumo."
            )
            return
        self.tariff_spin.setValue(estimate.price_per_kwh)
        self.fixed_charge_spin.setValue(estimate.fixed_charge_per_month)
        self.tax_spin.setValue(0.0)  # los importes de las facturas ya incluyen impuestos
        self.tier1_limit_spin.setValue(0)
        r2 = f", R² = {num(estimate.r_squared, 2)}" if estimate.r_squared is not None else ""
        self._append_result(
            f"Tarifa estimada de {estimate.n_bills} facturas: $ {num(estimate.price_per_kwh, 2)}/kWh + cargo fijo "
            f"$ {num(estimate.fixed_charge_per_month)}/mes{r2}. {estimate.note}."
        )

    def refresh_catalog(self) -> None:
        """Actualiza los combos que dependen del catálogo propio."""
        self.consumption_editor.refresh_appliances()
        for picker in (self.panel_picker, self.inverter_picker):
            if picker.isVisible() or picker.match_count():
                picker.refresh()
        previous = self.battery_combo.currentText()
        self.battery_combo.clear()
        self.battery_combo.addItems(self._state.catalog.batteries.list_names())
        idx = self.battery_combo.findText(previous)
        if idx >= 0:
            self.battery_combo.setCurrentIndex(idx)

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
        self._state.remember_weather(weather)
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

        if weather_error:
            warning = (
                f"No se pudo descargar el clima de PVGIS ({weather_error}): se usa una estimación de "
                "cielo despejado, que sobrestima la producción."
            )
        elif weather.is_fallback:
            warning = "Sin datos de PVGIS: se usa una estimación de cielo despejado, que sobrestima la producción."
        else:
            warning = ""
        self.prelim_warning_label.setText(f"⚠  {warning}" if warning else "")
        self.prelim_warning_label.setVisible(bool(warning))

        values = {
            "power": (
                f"{num(result.array_kwp_estimate, 2)} kWp",
                f"≈ {result.n_panels_estimate} paneles genéricos de 550 Wp",
            ),
            "production": (
                f"{num(result.estimated_annual_production_kwh)} kWh/año",
                f"{num(result.specific_yield_kwh_per_kwp)} kWh/kWp/año de producción específica",
            ),
            "coverage": (
                f"{num(result.estimated_coverage_ratio * 100)} %",
                f"Objetivo {num(coverage * 100)} % de {num(consumption)} kWh/año",
            ),
            "area": (f"{num(result.estimated_area_m2)} m²", "Superficie libre de techo o terreno"),
            "cost": (f"US$ {num(result.estimated_cost)}", "Orden de magnitud, sin impuestos"),
            "orientation": (
                f"{num(result.tilt_deg)}° / {num(result.azimuth_deg)}°",
                "Inclinación / azimut",
            ),
        }
        self._prelim_kwp = round(result.array_kwp_estimate, 2)
        if self.rec_target_kwp_spin.value() <= 0:
            self.rec_target_kwp_spin.setValue(self._prelim_kwp)
        self._refresh_recommendation_texts()
        for key, (value, detail) in values.items():
            value_label, detail_label = self.prelim_cards[key]
            value_label.setText(value)
            detail_label.setText(detail)
        self.prelim_empty_label.setVisible(False)
        self.prelim_results.setVisible(True)
        self.prelim_result_label.setVisible(True)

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

    def _offer_compatible_alternatives(self, error: PanelInverterMismatchError) -> None:
        """Panel e inversor incompatibles: en vez de solo avisar, explica por
        qué y ofrece equipos del catálogo que sí funcionan; si el usuario
        elige uno, lo selecciona y vuelve a dimensionar."""
        if self._in_batch:  # comparando alternativas: sin diálogo; el motivo va a la tabla
            QMessageBox.warning(self, "No se pudo dimensionar", str(error))
            return
        advice = advise_panel_inverter_mismatch(error, self._state.catalog)
        self._append_result("\n--- No se pudo dimensionar ---\n" + str(error) + "\n\n" + advice.as_text())
        dialog = PanelInverterMismatchDialog(str(error), advice, self)
        dialog.exec()
        if dialog.chosen_inverter:
            self.inverter_picker.set_selected(dialog.chosen_inverter)
        elif dialog.chosen_panel:
            self.panel_picker.set_selected(dialog.chosen_panel)
        else:
            return
        self._run_sizing()

    def _perform_sizing(self, panel_name: str, inverter_name: str, weather: WeatherSeries) -> None:
        from engine.sizing import UtilityLayoutParams, size_system

        project = self._state.current_project
        panel = self._state.catalog.panels.get(panel_name)
        inverter = self._state.catalog.inverters.get(inverter_name)
        battery = self._selected_battery()
        installation_type = project.installation_type
        if installation_type in (InstallationType.OFF_GRID, InstallationType.HYBRID) and battery is None:
            QMessageBox.warning(self, "Falta la batería", "Este tipo de instalación necesita una batería: elegila en el paso Catálogo.")
            return

        try:
            result = size_system(
                installation_type, weather, panel, inverter,
                annual_consumption_kwh=self.consumption_spin.value(),
                target_coverage=self.coverage_spin.value(),
                target_kwp=self.target_kwp_spin.value() or None,
                battery=battery,
                autonomy_hours=self.autonomy_hours_spin.value(),
                autonomy_days=self.autonomy_days_spin.value(),
                utility=UtilityLayoutParams(
                    panels_per_table=int(self.panels_per_table_spin.value()),
                    table_length_m=self.table_length_spin.value(), table_width_m=self.table_width_spin.value(),
                    tables_per_row=int(self.tables_per_row_spin.value()),
                    mounting_type=MountingType(self.mounting_combo.currentData()), gcr=self.gcr_spin.value(),
                ),
                max_dc_ac_ratio=self.max_dcac_spin.value(),
                min_cell_temp_c=(
                    None if self.design_min_temp_spin.value() <= _AUTO_MIN_TEMP else self.design_min_temp_spin.value()
                ),
                **self._orientation_override(),
            )
        except PanelInverterMismatchError as exc:
            self._offer_compatible_alternatives(exc)
            return
        except ValueError as exc:
            QMessageBox.critical(self, "No se pudo dimensionar", str(exc))
            return
        except Exception as exc:  # noqa: BLE001 - no dejar que un error inesperado tire abajo la UI
            QMessageBox.critical(self, "Error inesperado al dimensionar", str(exc))
            return

        design = self._state.design
        design.panel_name = panel_name
        design.inverter_name = inverter_name
        design.battery_name = battery.name if battery is not None and result.n_batteries else None
        design.sizing_result = result
        design.weather = weather
        # Un dimensionamiento nuevo invalida lo calculado después con el anterior.
        design.simulation_summary = design.economic_result = design.capex = design.energy_balance = None
        design.compliance_issues = []

        rows = system_summary_rows(result, panel, inverter, battery)
        rows["Datos climáticos"] = weather.source_label
        self.sizing_table.set_pairs(list(rows.items()))
        self.sizing_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeToContents)
        self._show_diagrams(result, panel, inverter)

        self._append_result("\n--- Dimensionamiento ---\n" + "\n".join(f"{k}: {v}" for k, v in rows.items()))
        warnings = []
        if weather.is_fallback:
            warnings.append(_FALLBACK_WARNING)
        if inverter.nominal_efficiency_pct < 85:
            warnings.append(
                f"El inversor tiene una eficiencia nominal de {num(inverter.nominal_efficiency_pct)} % (potencia AC / "
                "potencia DC de referencia): si es un inversor propio cargado con una versión anterior, "
                "seguramente se ingresó la potencia FV máxima de entrada. Volvé a cargarlo en Catálogo con la "
                "eficiencia de la ficha, o la producción quedará subestimada."
            )
        dc_ac = result.array_kwp * 1000 / (result.n_inverters * inverter.pac_max_w) if inverter.pac_max_w else 0.0
        if dc_ac > 1.4:
            warnings.append(
                f"Relación DC/AC de {num(dc_ac, 2)}: habrá recorte de potencia en las horas pico. "
                "Elegí un inversor mayor o bajá el máximo DC/AC para sumar inversores."
            )
        elif 0 < dc_ac < 0.8:
            warnings.append(f"Relación DC/AC de {num(dc_ac, 2)}: el inversor trabaja subutilizado.")
        self.sizing_warning_label.setText("\n".join(warnings))
        for warning in warnings:
            self._append_result("ATENCIÓN: " + warning)

        dcac_tone = "good" if 0.8 <= dc_ac <= 1.4 else "warn"
        cards = [
            ("Potencia del arreglo", f"{num(result.array_kwp, 2)} kWp", None),
            ("Paneles", f"{num(result.n_panels)} × {num(panel.stc_power_w)} W", None),
            ("Inversores", f"{result.n_inverters} × {num(inverter.pac_max_w / 1000, 1)} kW", None),
        ]
        if result.n_batteries:
            cards.append(("Baterías", f"{result.n_batteries} × {num(battery.nominal_capacity_kwh, 1)} kWh", None))
        cards.append(("Relación DC/AC", f"{num(dc_ac, 2)}", dcac_tone))
        self.sizing_kpis.set_cards(cards)
        self._mark_calculated("sizing")
        self._run_electrical()
        if self._chain_after_sizing:
            self._chain_after_sizing = False
            self._run_simulation()
            if self._state.design.simulation_summary is not None:
                self._run_economics()

    def _orientation_override(self) -> dict[str, float]:
        if self.optimal_orientation_check.isChecked():
            return {}
        return {"tilt_deg": self.tilt_spin.value(), "azimuth_deg": self.azimuth_spin.value()}

    def _selected_battery(self):
        name = self.battery_combo.currentText().strip()
        if not name or name not in self._state.catalog.batteries:
            return None
        return self._state.catalog.batteries.get(name)

    def _diagram_svgs(self, sizing, panel, inverter) -> tuple[str, str, str, str]:
        """Unifilar, plano en planta y vista 3D de todo el sistema (todos los inversores)."""
        unifilar = generate_single_line_diagram_svg(self._single_line_data(sizing, panel, inverter))
        project = self._state.current_project
        layout = build_system_layout(
            [(g.string_configuration.strings_per_inverter, g.string_configuration.panels_per_string, g.count)
             for g in sizing.inverter_groups],
            panel.length_m or 1.9, panel.width_m or 1.0,
            sizing.tilt_deg, sizing.azimuth_deg, project.site.latitude if project is not None else -33.0,
            orientation=self.panel_orientation_combo.currentData() or "portrait",
            panels_per_row=int(self.panels_per_row_spin.value()) or None,
            mount=DrawingMount(self.drawing_mount_combo.currentData() or DrawingMount.FLUSH.value),
        )
        plan = array_plan_svg(layout)
        sun_az, sun_el, sun_label = self._sun_for_drawing()
        view3d = installation_3d_svg(
            layout, sun_azimuth_deg=sun_az, sun_elevation_deg=sun_el, sun_label=sun_label,
            yaw_deg=self.view_yaw_slider.value(),
        )
        note = f"{sizing.n_inverters} inversores, {num(sizing.n_panels)} paneles" if sizing.n_inverters > 1 else ""
        return unifilar, plan, view3d, note

    def _sun_for_drawing(self) -> tuple[float | None, float | None, str]:
        """Posición del sol en el sitio para el momento elegido (hora solar)."""
        project = self._state.current_project
        key = self.sun_moment_combo.currentData() or "winter_noon"
        if project is None:
            return None, None, "sol del 21 de junio al mediodía"
        site = project.site
        south = site.latitude < 0
        season, moment = key.split("_")
        winter = season == "winter"
        month_day = ("06-21" if winter else "12-21") if south else ("12-21" if winter else "06-21")
        times = pd.date_range(f"2025-{month_day} 00:00", periods=288, freq="5min", tz=site.timezone)
        pos = compute_solar_position(site, times)
        noon = int(pos["apparent_elevation"].to_numpy().argmax())
        offset = {"noon": 0, "9": -36, "15": 36}[moment]  # ±3 h de hora solar
        row = pos.iloc[max(0, min(len(pos) - 1, noon + offset))]
        day = "21 de junio" if month_day == "06-21" else "21 de diciembre"
        when = {"noon": "al mediodía", "9": "a las 9 h solar", "15": "a las 15 h solar"}[moment]
        return float(row["azimuth"]), float(max(row["apparent_elevation"], 1.0)), f"sol del {day} {when}"

    def _single_line_data(self, sizing, panel, inverter) -> SingleLineDiagramData:
        cfg = sizing.inverter_groups[0].string_configuration
        electrical = self._state.design.electrical
        phases = 3 if inverter.vac_nominal_v >= 300 else 1
        data = SingleLineDiagramData(
            array_kwp=sizing.array_kwp, n_strings=cfg.strings_per_inverter, panels_per_string=cfg.panels_per_string,
            mppt_inputs=cfg.mppt_inputs,
            panel_name=panel.name, panel_voc_v=panel.v_oc_ref, panel_isc_a=panel.i_sc_ref,
            inverter_name=inverter.name, n_inverters=sizing.n_inverters,
            panel_power_w=panel.stc_power_w, inverter_power_kw=inverter.pac_max_w / 1000,
            grid_text=f"Red {'trifásica' if phases == 3 else 'monofásica'} {num(inverter.vac_nominal_v)} V",
        )
        data.n_strings = sizing.n_strings_total
        data.lanes = [
            InverterLane(n_strings=g.string_configuration.strings_per_inverter,
                         panels_per_string=g.string_configuration.panels_per_string, count=g.count,
                         mppt_inputs=g.string_configuration.mppt_inputs)
            for g in sizing.inverter_groups
        ]
        if electrical is None:
            return data
        group = electrical.groups[0]

        def device(kind, prefix=""):
            return next((p.device for p in group.protections
                         if p.device.protection_type == kind and p.device.name.startswith(prefix)), None)

        fuse = device(ProtectionType.FUSE)
        breaker = device(ProtectionType.CIRCUIT_BREAKER, "Interruptor termo")
        rcd = device(ProtectionType.CIRCUIT_BREAKER, "Interruptor diferencial")
        switch = device(ProtectionType.DISCONNECT_SWITCH)
        spd_dc = device(ProtectionType.SURGE_PROTECTOR, "DPS DC")
        spd_ac = device(ProtectionType.SURGE_PROTECTOR, "DPS AC")
        dc, ac = group.dc_cable, group.ac_cable
        data.dc_fuse_rating_a = fuse.rated_current_a if fuse is not None else None
        data.ac_breaker_rating_a = breaker.rated_current_a if breaker is not None else None
        data.has_surge_protection = spd_dc is not None
        data.string_voc_cold_v = group.string_voc_cold_v
        data.dc_switch_text = f"{num(switch.rated_current_a)} A · {num(switch.rated_voltage_v)} V" if switch else None
        data.rcd_text = rcd.name.removeprefix("Interruptor diferencial ") if rcd is not None else None
        data.spd_dc_text = spd_dc.name.split(", ", 1)[-1] if spd_dc is not None else None
        data.spd_ac_text = spd_ac.name.split(", ", 1)[-1] if spd_ac is not None else None
        section = lambda value: num(value, 1).removesuffix(",0")
        data.dc_cable_text = f"Cable solar {section(dc.section_mm2)} mm² · {num(dc.length_m)} m"
        data.ac_cable_text = f"{4 if ac.phases == 3 else 2} × {section(ac.section_mm2)} mm² · {num(ac.length_m)} m"
        data.pe_text = f"{section(electrical.pe_section_mm2)} mm²"
        data.lanes = []
        for sizing_group, elec in zip(sizing.inverter_groups, electrical.groups, strict=False):
            gcfg = sizing_group.string_configuration
            lane_fuse = next((p.device for p in elec.protections if p.device.protection_type == ProtectionType.FUSE), None)
            lane_switch = next((p.device for p in elec.protections
                                if p.device.protection_type == ProtectionType.DISCONNECT_SWITCH), None)
            lane_breaker = next((p.device for p in elec.protections
                                 if p.device.name.startswith("Interruptor termo")), None)
            lane_rcd = next((p.device for p in elec.protections if p.device.name.startswith("Interruptor diferencial")), None)
            data.lanes.append(InverterLane(
                n_strings=gcfg.strings_per_inverter, panels_per_string=gcfg.panels_per_string, count=sizing_group.count,
                mppt_inputs=gcfg.mppt_inputs,
                dc_fuse_rating_a=lane_fuse.rated_current_a if lane_fuse is not None else None,
                dc_switch_text=(f"{num(lane_switch.rated_current_a)} A · {num(lane_switch.rated_voltage_v)} V"
                                if lane_switch is not None else None),
                ac_breaker_rating_a=lane_breaker.rated_current_a if lane_breaker is not None else None,
                rcd_text=lane_rcd.name.removeprefix("Interruptor diferencial ") if lane_rcd is not None else None,
                dc_cable_text=f"Cable solar {section(elec.dc_cable.section_mm2)} mm² · {num(elec.dc_cable.length_m)} m",
                ac_cable_text=(f"{4 if elec.ac_cable.phases == 3 else 2} × {section(elec.ac_cable.section_mm2)} mm² · "
                               f"{num(elec.ac_cable.length_m)} m"),
            ))
        return data

    def _show_diagrams(self, sizing, panel, inverter) -> None:
        unifilar, plan, view3d, note = self._diagram_svgs(sizing, panel, inverter)
        self.unifilar_chart.set_svg(unifilar)
        self.layout_chart.set_svg(plan)
        self.view3d_chart.set_svg(view3d)
        self.unifilar_title.setVisible(True)
        self.layout_title.setVisible(True)
        self.drawing_controls.setVisible(True)
        self.layout_title.setText("La instalación" + (f" — {note}" if note else ""))

    def _run_simulation(self) -> None:
        design = self._state.design
        project = self._require_project()
        if project is None or design.sizing_result is None:
            QMessageBox.warning(self, "Falta el dimensionamiento", "Calculá el dimensionamiento primero.")
            return

        weather = design.weather
        if weather is None or not _same_location(weather.site, project.site):
            QMessageBox.warning(
                self,
                "Falta el clima del sitio",
                "Se cambió la ubicación del proyecto desde el dimensionamiento. Volvé a calcular el "
                "dimensionamiento para descargar el clima del nuevo sitio.",
            )
            return
        panel = self._state.catalog.panels.get(design.panel_name)
        inverter = self._state.catalog.inverters.get(design.inverter_name)

        self._losses = self._simulation_losses()
        try:
            self._thermal_used = ThermalMounting(self.thermal_mounting_combo.currentData())
            obstacles = self.obstacle_editor.obstacles()
            simulation = simulate_system(
                weather, design.sizing_result, panel, inverter, self._losses, thermal_mounting=self._thermal_used,
                obstacles=obstacles,
            )
            summary = summarize_annual_production(simulation)
            self._shading_loss = None
            if obstacles:
                unshaded = simulate_system(
                    weather, design.sizing_result, panel, inverter, self._losses,
                    thermal_mounting=self._thermal_used,
                ).timeseries["ac_power_w"].sum()
                shaded = simulation.timeseries["ac_power_w"].sum()
                self._shading_loss = 1 - shaded / unshaded if unshaded > 0 else 0.0
        except Exception as exc:  # noqa: BLE001 - no dejar que un error inesperado tire abajo la UI
            QMessageBox.critical(self, "No se pudo simular la producción", str(exc))
            return
        design.simulation_summary = summary
        if self._shading_loss is not None:
            self.shading_label.setText(
                f"Las sombras de los obstáculos cargados restan {num(self._shading_loss * 100, 1)} % de la "
                "producción anual (ya descontado en los resultados)."
            )
        else:
            self.shading_label.setText("")
        design.economic_result = design.capex = None

        pr = summary.performance_ratio
        self.simulation_kpis.set_cards([
            ("Producción año 1", f"{num(summary.total_ac_energy_kwh)} kWh", None),
            ("Producción específica", f"{num(summary.specific_yield_kwh_per_kwp)} kWh/kWp", None),
            ("Performance Ratio", f"{num(pr * 100, 1)} %", "good" if pr >= 0.75 else "warn" if pr >= 0.65 else "bad"),
            ("Factor de capacidad", f"{num(summary.capacity_factor * 100, 1)} %", None),
        ])
        self._mark_calculated("simulation")
        self.simulation_table.set_pairs([
            ("Producción año 1", f"{num(summary.total_ac_energy_kwh)} kWh"),
            ("Producción específica", f"{num(summary.specific_yield_kwh_per_kwp)} kWh/kWp"),
            ("Performance Ratio", f"{num(summary.performance_ratio * 100, 1)} %"),
            ("Factor de capacidad", f"{num(summary.capacity_factor * 100, 1)} %"),
        ])
        self.loss_table.set_rows(
            ["Concepto", "Valor", "Efecto"], loss_rows(self._losses, summary, self._thermal_used, self._shading_loss,
                      wiring_from_cables=self._wiring_from_cables),
            align_right_from=None
        )
        for key in ("summary", "losses"):
            self._sim_titles[key].setVisible(True)

        self._append_result(
            "\n--- Simulación energética (Etapa 6) ---\n"
            f"Producción año 1: {num(summary.total_ac_energy_kwh)} kWh\n"
            f"Producción específica: {num(summary.specific_yield_kwh_per_kwp)} kWh/kWp\n"
            f"Performance Ratio: {num(summary.performance_ratio * 100, 1)} %\n"
            f"Factor de capacidad: {num(summary.capacity_factor * 100, 1)} %"
        )
        self._update_energy_balance(project, simulation)

    def _update_energy_balance(self, project, simulation) -> None:
        """Cruza la producción horaria con el consumo (curva medida, mensual de
        las facturas o parejo si sólo hay un total) para estimar autoconsumo,
        excedente y energía comprada; con batería, la despacha hora a hora."""
        design = self._state.design
        sizing = design.sizing_result
        timeseries = simulation.timeseries
        index = timeseries.index
        timezone = project.site.timezone
        freq_hours = infer_step_hours(index)
        production_kwh = timeseries["ac_power_w"] * freq_hours / 1000.0
        monthly_production = production_kwh.groupby(index.tz_convert(timezone).month if index.tz is not None else index.month).sum()
        monthly_production = monthly_production.reindex(range(1, 13), fill_value=0.0)

        design.energy_balance = None
        design.consumption_source = self.consumption_editor.source_description()
        design.heatmap = monthly_hourly_matrix(production_kwh, timezone)
        self.heatmap_chart.set_svg(heatmap_svg(
            design.heatmap, MONTH_LABELS, [f"{h} h" for h in range(24)], unit="kW", height=300,
        ))
        self._sim_titles["heatmap"].setVisible(True)

        if sizing.installation_type == InstallationType.UTILITY_SCALE:
            # La planta inyecta todo: no hay consumo contra el cual balancear.
            self.balance_chart.set_series([("Producción solar [kWh]", monthly_production.round(1).tolist())])
            self.balance_chart.setVisible(True)
            self._sim_titles["balance"].setVisible(True)
            self.balance_label.setText("Planta de inyección: toda la producción se exporta a la red.")
            self.destination_chart.set_svg(None)
            self.coverage_chart.set_svg(None)
            self.daily_chart.set_svg(line_chart_svg(
                [f"{h} h" for h in range(24)],
                list(daily_profile_kw({"Producción": production_kwh}, timezone).items()), unit="kW", label_every=3))
            self._sim_titles["daily"].setVisible(True)
            self.balance_table.set_rows(["Mes", "Producción [kWh]"], [[MONTH_LABELS[m - 1], f"{num(v)}"] for m, v in monthly_production.items()])
            self._sim_titles["table"].setVisible(True)
            return

        try:
            load_kwh = build_load_series(
                self.consumption_editor.monthly_kwh(), index, timezone, self.consumption_editor.load_shape(),
                profile_12x24=self.consumption_editor.load_profile(),
            )
            if sizing.n_batteries and design.battery_name:
                battery = self._state.catalog.batteries.get(design.battery_name)
                balance = simulate_battery_dispatch(production_kwh, load_kwh, battery, sizing.n_batteries, timezone)
            else:
                balance = compute_energy_balance(production_kwh, load_kwh, timezone)
        except Exception as exc:  # noqa: BLE001 - no dejar que un error inesperado tire abajo la UI
            self._append_result(f"No se pudo calcular el balance de consumo y producción: {exc}")
            return
        design.energy_balance = balance

        self.balance_chart.set_series(
            [
                ("Consumo [kWh]", balance.monthly["consumption"].round(1).tolist()),
                ("Producción solar [kWh]", balance.monthly["production"].round(1).tolist()),
            ]
        )
        self.balance_chart.setVisible(True)
        off_grid = sizing.installation_type == InstallationType.OFF_GRID
        text = (
            f"Autoconsumo: {num(balance.self_consumption_ratio * 100)} % de lo producido  ·  "
            f"Autosuficiencia: {num(balance.self_sufficiency_ratio * 100)} % del consumo\n"
            + (f"Producción no aprovechada: {num(balance.exported_kwh)} kWh/año  ·  Consumo sin abastecer: {num(balance.imported_kwh)} kWh/año"
               if off_grid else
               f"Excedente exportado: {num(balance.exported_kwh)} kWh/año  ·  Energía comprada a la red: {num(balance.imported_kwh)} kWh/año")
        )
        self.balance_label.setText(text)
        export_name = "Producción no aprovechada" if off_grid else "Excedente exportado"
        import_name = "Consumo sin abastecer" if off_grid else "Comprado a la red"
        self.destination_chart.set_svg(stacked_bar_svg(
            [("Autoconsumo", balance.self_consumed_kwh), (export_name, balance.exported_kwh)], unit="kWh"))
        self.coverage_chart.set_svg(stacked_bar_svg(
            [("Cubierto por solar", balance.self_consumed_kwh), (import_name, balance.imported_kwh)], unit="kWh"))
        profile = daily_profile_kw({"Consumo": load_kwh, "Producción solar": production_kwh}, timezone)
        design.daily_profile = profile
        self.daily_chart.set_svg(line_chart_svg([f"{h} h" for h in range(24)], list(profile.items()), unit="kW", label_every=3))
        rows = [
            [MONTH_LABELS[m - 1], f"{num(r.consumption)}", f"{num(r.production)}", f"{num(r.self_consumed)}",
             f"{num(r.exported)}", f"{num(r.imported)}"]
            for m, r in balance.monthly.iterrows()
        ]
        rows.append(["Año", f"{num(balance.consumption_kwh)}", f"{num(balance.production_kwh)}",
                     f"{num(balance.self_consumed_kwh)}", f"{num(balance.exported_kwh)}", f"{num(balance.imported_kwh)}"])
        self.balance_table.set_rows(["Mes", "Consumo", "Producción", "Autoconsumo", export_name, import_name], rows)
        for key in ("balance", "destination", "daily", "table"):
            self._sim_titles[key].setVisible(True)
        self._append_result("\n--- Balance consumo / producción ---\n" + text)

    def _run_economics(self) -> None:
        design = self._state.design
        sizing = design.sizing_result
        if sizing is None or design.simulation_summary is None:
            QMessageBox.warning(self, "Falta información", "Calculá dimensionamiento y simulación primero.")
            return

        fx = self._cost_to_local()
        capex = CapexBreakdown(
            modules=self.cost_per_panel_spin.value() * fx * sizing.n_panels,
            inverters=self.cost_inverter_spin.value() * fx * sizing.n_inverters,
            batteries=self.cost_battery_spin.value() * fx * sizing.n_batteries,
            structure=self.cost_structure_per_panel_spin.value() * fx * sizing.n_panels,
            electrical_bos=self.cost_bos_spin.value() * fx,
            installation_labor=self.cost_labor_spin.value() * fx,
        )
        replacement_year = int(self.inverter_replacement_spin.value())
        if replacement_year > int(self.lifetime_spin.value()):
            replacement_year = 0
        battery_years, battery_cost, _, _ = self._battery_replacement_plan(sizing, fx)
        opex = OpexParameters(
            annual_om_cost=self.opex_spin.value() * fx,
            inverter_replacement_year=replacement_year or None,
            inverter_replacement_cost=self.cost_inverter_spin.value() * fx * sizing.n_inverters if replacement_year else 0.0,
            battery_replacement_years=battery_years,
            battery_replacement_cost=battery_cost if battery_years else 0.0,
            # equipos en dólares: sus reemplazos y el O&M suben en pesos con la devaluación
            local_currency_drift=self.devaluation_spin.value() / 100 if self.cost_currency_combo.currentData() == "USD" else 0.0,
        )
        currency = self._currency_model()
        utility = sizing.installation_type == InstallationType.UTILITY_SCALE
        scheme = CompensationScheme.NET_BILLING if utility else self.compensation_combo.currentData()
        escalation = self.escalation_spin.value() / 100
        growth = self.consumption_growth_spin.value() / 100
        tariff = ElectricityTariff(
            energy_price_per_kwh=self.tariff_spin.value(),
            export_price_per_kwh=self.export_price_spin.value(),
            annual_escalation=escalation,
            compensation_scheme=scheme,
        )
        production = project_multi_year_production(
            design.simulation_summary.total_ac_energy_kwh,
            annual_degradation=self._losses.annual_degradation,
            years=int(self.lifetime_spin.value()),
        )
        balance = design.energy_balance
        down = self.down_payment_spin.value() / 100
        financing = {
            "down_payment_fraction": down,
            "loan_interest_rate": self.loan_rate_spin.value() / 100,
            "loan_term_years": int(self.loan_term_spin.value()) if down < 1 else 0,
        }
        try:
            structure = self._tariff_structure()
        except ValueError as exc:
            QMessageBox.critical(self, "Tarifa inválida", str(exc))
            return

        def evaluate(selected_scheme, capex_override=None, cash_purchase=False, in_analysis_currency=True):
            tariff.compensation_scheme = selected_scheme
            terms = dict(financing)
            if cash_purchase:
                terms.update(down_payment_fraction=1.0, loan_interest_rate=0.0, loan_term_years=0)
            value_fn = None
            if balance is not None:
                value_fn = make_monthly_value_fn(
                    balance.monthly, structure, selected_scheme, self.export_price_spin.value(), escalation, growth,
                )
            return evaluate_project_economics(
                capex=capex_override or capex, production_by_year_kwh=production,
                annual_consumption_kwh=balance.consumption_kwh if balance is not None else 0.0,
                tariff=tariff, opex=opex, discount_rate=self.discount_rate_spin.value() / 100,
                self_consumption_ratio=0.0 if balance is None else None,
                consumption_growth_rate=growth, annual_value_fn=value_fn,
                currency=currency if in_analysis_currency else None, **terms,
            )

        try:
            result = evaluate(scheme)
            comparison = (
                [(label, evaluate(sch)) for sch, label in _COMPENSATION_LABELS.items()] if balance is not None and not utility else []
            )
        except Exception as exc:  # noqa: BLE001 - no dejar que un error inesperado tire abajo la UI
            QMessageBox.critical(self, "No se pudo calcular la economía del proyecto", str(exc))
            return
        tariff.compensation_scheme = scheme
        # Para la propuesta: la misma economía con el precio de venta, al contado.
        # La propuesta al cliente va siempre en pesos nominales.
        self._evaluate_for_client = lambda price_capex: evaluate(
            scheme, price_capex, cash_purchase=True, in_analysis_currency=False
        )
        self._production_by_year = production
        design.economic_result = result
        design.capex = capex
        design.tariff_structure = structure
        design.economic_scheme = scheme
        design.economic_currency = currency.analysis_currency
        design.economic_exchange_rate = currency.initial_exchange_rate
        cur = self._currency_symbol()
        # el desglose del CAPEX se muestra en la moneda del análisis (el guardado queda en pesos)
        view = 1.0 / currency.initial_exchange_rate if currency.in_usd else 1.0
        capex_total_view = capex.total * view

        irr_text = f"{num(result.irr * 100, 1)} %" if result.irr is not None else "no se encontró"
        payback_text = (
            f"{num(result.simple_payback_years, 1)} años" if result.simple_payback_years is not None else "no se recupera"
        )
        disc_text = (
            f"{num(result.discounted_payback_years, 1)} años" if result.discounted_payback_years is not None else "no se recupera"
        )
        self.economics_kpis.set_cards([
            ("Inversión (CAPEX)", f"{cur} {num(capex_total_view)}", None),
            ("VAN", f"{cur} {num(result.npv)}", "good" if result.npv > 0 else "bad"),
            ("TIR", irr_text, None),
            ("Recupero simple", payback_text, "good" if result.simple_payback_years is not None else "bad"),
            ("LCOE", f"{cur} {num(result.lcoe_per_kwh, 2)}/kWh", None),
        ])
        self._mark_calculated("economics")
        self._refresh_proposal_price()
        self.economics_table.set_pairs([
            ("CAPEX total", f"{cur} {num(capex_total_view)}"), ("VAN", f"{cur} {num(result.npv)}"), ("TIR", irr_text),
            ("Payback simple", payback_text), ("Payback descontado", disc_text),
            ("LCOE", f"{cur} {num(result.lcoe_per_kwh, 2)} / kWh"),
        ], headers=("Indicador", "Valor"))
        parts = [(label, value) for label, value in (
            ("Módulos", capex.modules), ("Inversores", capex.inverters), ("Baterías", capex.batteries),
            ("Estructura", capex.structure), ("BOS eléctrico", capex.electrical_bos),
            ("Mano de obra", capex.installation_labor)) if value > 0]
        self.capex_chart.set_svg(stacked_bar_svg([(n, v * view) for n, v in parts], unit=cur) if parts else None)
        total = capex.total or 1.0
        self.capex_table.set_rows(["Rubro", "Monto", "%"], [[n, f"{cur} {num(v * view)}", f"{num(v / total * 100)} %"] for n, v in parts]
                                  + [["Total", f"{cur} {num(capex_total_view)}", "100 %"]])
        years = [int(y) for y in result.cash_flows.index]
        flows = [float(v) for v in result.cash_flows.to_list()]
        cumulative = []
        acc = 0.0
        for v in flows:
            acc += v
            cumulative.append(acc)
        self.cashflow_chart.set_svg(cashflow_chart_svg(years, flows, cumulative, currency=cur))
        if comparison:
            self.schemes_table.set_rows(
                ["Esquema", "VAN", "TIR", "Payback simple", "LCOE"],
                [[label, f"{cur} {num(r.npv)}", f"{num(r.irr * 100, 1)} %" if r.irr is not None else "—",
                  f"{num(r.simple_payback_years, 1)} años" if r.simple_payback_years is not None else "—",
                  f"{cur} {num(r.lcoe_per_kwh, 2)}"] for label, r in comparison],
            )
        else:
            self.schemes_table.setVisible(False)
        self._eco_titles["schemes"].setVisible(bool(comparison))
        for key in ("indicators", "capex", "cash"):
            self._eco_titles[key].setVisible(True)

        self._append_result(
            "\n--- Análisis económico (Etapa 7) ---\n"
            f"CAPEX total: {cur} {num(capex_total_view)}\n"
            f"VAN: {cur} {num(result.npv)}\n"
            f"TIR: {irr_text}\n"
            f"Payback simple: {payback_text}\n"
            f"LCOE: {cur} {num(result.lcoe_per_kwh, 2)} / kWh"
        )
        if balance is None and not utility:
            self._append_result("Aviso: sin balance horario, no se pudo valorizar con la tarifa mensual.")

    def _tariff_structure(self) -> TariffStructure:
        tier1 = self.tier1_limit_spin.value() or None
        return TariffStructure(
            variable_price_per_kwh=self.tariff_spin.value(),
            fixed_charge_per_month=self.fixed_charge_spin.value(),
            tier1_limit_kwh_per_month=tier1,
            tier2_price_per_kwh=self.tier2_price_spin.value() if tier1 else None,
            tax_rate=self.tax_spin.value() / 100,
        )

    def _run_compliance(self) -> None:
        project = self._require_project()
        design = self._state.design
        if project is None or design.sizing_result is None:
            QMessageBox.warning(self, "Falta el dimensionamiento", "Calculá el dimensionamiento primero.")
            return

        context = DesignContext(
            project=project, array_kwp=design.sizing_result.array_kwp,
            panel=self._state.catalog.panels.get(design.panel_name),
            inverter=self._state.catalog.inverters.get(design.inverter_name),
            string_configuration=design.sizing_result.string_configuration,
            string_configurations=[g.string_configuration for g in design.sizing_result.inverter_groups],
            # Con cables y protecciones calculados se verifican; sin ellos, un solo aviso.
            protections_specified=design.electrical is not None,
            dc_cable=design.electrical.dc_cable if design.electrical is not None else None,
            ac_cable=design.electrical.ac_cable if design.electrical is not None else None,
            grounding_cable=design.electrical.grounding_cable if design.electrical is not None else None,
            electrical=design.electrical,
            protections=design.electrical.protection_devices if design.electrical is not None else [],
            min_cell_temp_c=design.sizing_result.min_cell_temp_c,
            max_cell_temp_c=design.sizing_result.max_cell_temp_c,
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
            item = QListWidgetItem(f"[{issue.severity.upper()}] {issue.code}: {issue.message}")
            item.setForeground(QColor("#b91c1c" if issue.severity == "error" else "#b45309"))
            self.compliance_list.addItem(item)
        if design.electrical is None:
            for linea in self._reference_protection_lines(context):
                self.compliance_list.addItem(QListWidgetItem(linea))

    @staticmethod
    def _reference_protection_lines(context: DesignContext) -> list[str]:
        """Valores de referencia de las protecciones (fusible de string, Isc de DC y
        interruptor AC) por configuración de string; preliminares, buenas prácticas
        IEC 60364-7-712 / NEC 690. Vacío si faltan panel o inversor."""
        panel, inverter = context.panel, context.inverter
        if panel is None or inverter is None:
            return []
        lineas, vistos = [], set()
        for cfg in context.all_string_configurations():
            if cfg.max_strings_per_mppt in vistos:
                continue
            vistos.add(cfg.max_strings_per_mppt)
            ref = recommend_reference_protections(
                panel.i_sc_ref, cfg.max_strings_per_mppt, inverter.pac_max_w, inverter.vac_nominal_v,
                module_max_series_fuse_a=panel.max_series_fuse_a)
            fusible = (f"fusible de string {ref.string_fuse_a:g} A" if ref.string_fuse_a is not None
                       else "sin fusible de string (≤ 2 strings en paralelo)")
            if ref.string_fuse_exceeds_module:
                fusible += f" (¡supera el fusible serie máximo del panel, {ref.module_max_series_fuse_a:g} A!)"
            lineas.append(
                f"[REFERENCIA] {cfg.max_strings_per_mppt} string(s) en paralelo por MPPT: {fusible}; Isc DC máx. "
                f"{num(ref.max_dc_short_circuit_a, 1)} A; interruptor AC {ref.ac_breaker_a:g} A "
                f"({num(ref.ac_nominal_current_a, 1)} A nominales, {'trifásico' if ref.ac_phases == 3 else 'monofásico'})."
            )
        return lineas

    def _build_report_data(self):
        """Arma los datos del reporte a partir del estado actual del diseño.
        Devuelve `None` si todavía no hay dimensionamiento calculado."""
        project = self._state.current_project
        design = self._state.design
        if project is None or design.sizing_result is None:
            return None

        panel = self._state.catalog.panels.get(design.panel_name)
        inverter = self._state.catalog.inverters.get(design.inverter_name)
        battery = self._state.catalog.batteries.get(design.battery_name) if design.battery_name else None
        sizing = design.sizing_result

        diagram_svg, layout_svg, view3d_svg, _ = self._diagram_svgs(sizing, panel, inverter)

        # Los importes del informe van en la moneda con la que se calculó la economía.
        report_usd = design.economic_currency == "USD"
        cur = "US$" if report_usd else "$"
        view = 1.0 / design.economic_exchange_rate if report_usd else 1.0
        bom_items = []
        if design.capex is not None:
            fx = self._cost_to_local() * view  # el cómputo va en pesos, igual que el CAPEX
            bom_items = [
                BOMItem("Paneles", panel.name, sizing.n_panels, "u", self.cost_per_panel_spin.value() * fx),
                BOMItem("Inversor", inverter.name, sizing.n_inverters, "u", self.cost_inverter_spin.value() * fx),
                BOMItem("Estructura", "Estructura de montaje", sizing.n_panels, "u",
                        self.cost_structure_per_panel_spin.value() * fx),
                BOMItem("Eléctrico", "Cableado, protecciones y tablero", 1, "gl", self.cost_bos_spin.value() * fx),
                BOMItem("Instalación", "Mano de obra", 1, "gl", self.cost_labor_spin.value() * fx),
            ]
            if battery is not None:
                bom_items.insert(2, BOMItem("Baterías", battery.name, sizing.n_batteries, "u",
                                            self.cost_battery_spin.value() * fx))
        report_capex = design.capex
        if report_usd and design.capex is not None:
            report_capex = CapexBreakdown(**{f.name: getattr(design.capex, f.name) * view for f in fields(design.capex)})

        multi_year = None
        losses_rows = None
        if design.simulation_summary is not None:
            multi_year = project_multi_year_production(
                design.simulation_summary.total_ac_energy_kwh, self._losses.annual_degradation,
                int(self.lifetime_spin.value()),
            )
            losses_rows = loss_rows(self._losses, design.simulation_summary, self._thermal_used, self._shading_loss,
                                    wiring_from_cables=self._wiring_from_cables)
        tariff_rows = assumptions = None
        if design.economic_result is not None and design.tariff_structure is not None:
            t = design.tariff_structure
            tariff_rows = {
                "Precio del kWh": f"$ {num(t.variable_price_per_kwh, 2)}",
                "Cargo fijo mensual": f"$ {num(t.fixed_charge_per_month, 2)}",
                "Tramos": (f"hasta {num(t.tier1_limit_kwh_per_month)} kWh/mes a precio base; el resto a $ {num(t.tier2_price_per_kwh, 2)}"
                           if t.tier1_limit_kwh_per_month else "Sin tramos"),
                "Impuestos": f"{num(t.tax_rate * 100, 1)} %",
                "Esquema de excedentes": _COMPENSATION_LABELS[design.economic_scheme],
                "Precio de inyección": f"$ {num(self.export_price_spin.value(), 2)}",
            }
            assumptions = {
                "Vida útil analizada": f"{int(self.lifetime_spin.value())} años",
                "Tasa de descuento": f"{num(self.discount_rate_spin.value(), 1)} %",
                "Escalación anual de la tarifa": f"{num(self.escalation_spin.value(), 1)} %",
                "Crecimiento anual del consumo": f"{num(self.consumption_growth_spin.value(), 1)} %",
                "Degradación anual de los paneles": f"{num(self._losses.annual_degradation * 100, 2)} %",
                "Reemplazo de inversores": (
                    f"año {int(self.inverter_replacement_spin.value())} "
                    f"({cur} {num(self.cost_inverter_spin.value() * self._cost_to_local() * sizing.n_inverters * view)})"
                    if 0 < self.inverter_replacement_spin.value() <= self.lifetime_spin.value() else "Sin reemplazo"
                ),
                **self._battery_assumption_row(sizing, view, cur),
                **(
                    {
                        "Moneda del análisis": "dólares (US$), con el tipo de cambio de cada año",
                        "Tipo de cambio inicial": f"$ {num(design.economic_exchange_rate, 2)} por US$",
                        "Devaluación anual estimada": f"{num(self.devaluation_spin.value(), 1)} %",
                    } if report_usd else {}
                ),
                "Pago inicial": f"{num(self.down_payment_spin.value())} %"
                + (f" (crédito {num(self.loan_rate_spin.value(), 1)} % a {int(self.loan_term_spin.value())} años)"
                   if self.down_payment_spin.value() < 100 else ""),
            }
        return TechnicalReportData(
            company=self._company_for_reports(), project=project,
            array_kwp=sizing.array_kwp, n_panels=sizing.n_panels,
            panel_datasheet=build_pv_module_datasheet(panel), inverter_datasheet=build_inverter_datasheet(inverter),
            battery_datasheet=build_battery_datasheet(battery) if battery is not None else None,
            single_line_diagram_svg=diagram_svg, panel_layout_svg=layout_svg, installation_3d_svg=view3d_svg,
            production_summary=design.simulation_summary, economic_result=design.economic_result,
            energy_balance=design.energy_balance, consumption_source=design.consumption_source,
            compliance_issues=design.compliance_issues, bom_items=bom_items,
            system_rows=system_summary_rows(sizing, panel, inverter, battery),
            daily_profile_kw=design.daily_profile, production_heatmap_kwh=design.heatmap,
            capex=report_capex, tariff_rows=tariff_rows, economic_assumptions=assumptions, currency_symbol=cur,
            cable_rows=cable_rows(design.electrical) if design.electrical is not None else None,
            protection_rows=protection_rows(design.electrical) if design.electrical is not None else None,
            electrical_inputs=self._electrical_input_rows() if design.electrical is not None else None,
            electrical_warnings=design.electrical.warnings if design.electrical is not None else [],
            loss_rows=losses_rows, multi_year_production_kwh=multi_year,
            sun_path_svg=(
                sun_path_svg(project.site, self.obstacle_editor.obstacles())
                if self.obstacle_editor.obstacles() else None
            ),
            weather_source=design.weather.source_label if design.weather is not None else "",
            weather_warning=_FALLBACK_WARNING if design.weather is not None and design.weather.is_fallback else "",
        )

    # --- propuesta comercial ---------------------------------------------

    def _proposal_terms(self) -> ProposalTerms:
        def lines(widget: QPlainTextEdit) -> list[str]:
            return [line.strip() for line in widget.toPlainText().splitlines() if line.strip()]

        return ProposalTerms(
            margin=self.margin_spin.value() / 100,
            validity_days=int(self.validity_days_spin.value()),
            payment_terms=self.payment_terms_edit.text().strip(),
            installation_time=self.installation_time_edit.text().strip(),
            includes=lines(self.includes_text),
            excludes=lines(self.excludes_text),
            warranty_panel_product_years=int(self.warranty_panel_product_spin.value()),
            warranty_panel_performance_years=int(self.warranty_panel_performance_spin.value()),
            warranty_inverter_years=int(self.warranty_inverter_spin.value()),
            warranty_battery_years=int(self.warranty_battery_spin.value()),
            warranty_installation_years=int(self.warranty_installation_spin.value()),
        )

    def _client_price_local(self) -> float | None:
        capex = self._state.design.capex
        if capex is None:
            return None
        return capex.total * (1 + self.margin_spin.value() / 100)

    def _refresh_proposal_price(self, *_args) -> None:
        price = self._client_price_local()
        if price is None:
            self.proposal_price_label.setText("Calculá la economía para ver el precio.")
            return
        fx = self.exchange_rate_spin.value()
        self.proposal_price_label.setText(f"US$ {num(price / fx)}  (≈ $ {num(price)})")

    def _edit_company(self) -> None:
        dialog = CompanyDialog(self._state.load_company(), self)
        if dialog.exec() and dialog.company is not None:
            try:
                self._state.save_company(dialog.company)
            except OSError as exc:
                QMessageBox.critical(self, "No se pudieron guardar los datos", str(exc))
                return
            self._append_result("Datos de la empresa guardados.")

    def _company_for_reports(self) -> CompanyProfile:
        company = self._state.load_company()
        if not company.logo_data_uri:
            company.logo_data_uri = logo_data_uri()
        return company

    def _build_proposal_html(self) -> str | None:
        """HTML de la propuesta, o `None` si falta la economía (se avisa)."""
        project = self._state.current_project
        design = self._state.design
        if project is None or design.sizing_result is None or design.simulation_summary is None:
            QMessageBox.warning(self, "Falta información", "Dimensioná y simulá el sistema primero.")
            return None
        if design.capex is None or self._evaluate_for_client is None or self._banners["economics"].state != FRESH:
            QMessageBox.warning(
                self, "Falta la economía",
                "Calculá (o recalculá) la economía en el paso Economía: el precio y el ahorro salen de ahí.",
            )
            return None
        terms = self._proposal_terms()
        factor = 1 + terms.margin
        capex = design.capex
        price_capex = CapexBreakdown(
            modules=capex.modules * factor, inverters=capex.inverters * factor, batteries=capex.batteries * factor,
            structure=capex.structure * factor, electrical_bos=capex.electrical_bos * factor,
            installation_labor=capex.installation_labor * factor,
        )
        economics = self._evaluate_for_client(price_capex)
        balance = design.energy_balance
        battery = self._state.catalog.batteries.get(design.battery_name) if design.battery_name else None
        data_panel = self._state.catalog.panels.get(design.panel_name)
        data_inverter = self._state.catalog.inverters.get(design.inverter_name)
        data = ProposalData(
            company=self._company_for_reports(), project=project,
            client_name=project.client_name or "", sizing=design.sizing_result,
            panel=self._state.catalog.panels.get(design.panel_name),
            inverter=self._state.catalog.inverters.get(design.inverter_name), battery=battery,
            annual_production_kwh=design.simulation_summary.total_ac_energy_kwh,
            lifetime_production_kwh=float(self._production_by_year.sum()),
            price_local=price_capex.total, exchange_rate=self.exchange_rate_spin.value(),
            economics=economics, terms=terms,
            annual_consumption_kwh=balance.consumption_kwh if balance is not None else None,
            climate_is_estimate=bool(design.weather is not None and design.weather.is_fallback),
            installation_svg=self._diagram_svgs(design.sizing_result, data_panel, data_inverter)[2],
        )
        return generate_proposal_html(data)

    def _proposal_file_stem(self) -> str:
        project = self._state.current_project
        return f"propuesta_{project.name.replace(' ', '_')}" if project else "propuesta"

    def _generate_proposal(self) -> None:
        try:
            html = self._build_proposal_html()
        except Exception as exc:  # noqa: BLE001 - no dejar que un error inesperado tire abajo la UI
            QMessageBox.critical(self, "No se pudo generar la propuesta", str(exc))
            return
        if html is None:
            return
        path_str, _ = QFileDialog.getSaveFileName(
            self, "Guardar propuesta", f"{self._proposal_file_stem()}.html", "HTML (*.html)"
        )
        if not path_str:
            return
        path = Path(path_str)
        try:
            path.write_text(html, encoding="utf-8")
        except OSError as exc:
            QMessageBox.critical(self, "No se pudo guardar el archivo", str(exc))
            return
        self._append_result(f"\nPropuesta guardada en: {path}")
        webbrowser.open(path.as_uri())

    def _export_proposal_pdf(self) -> None:
        try:
            html = self._build_proposal_html()
        except Exception as exc:  # noqa: BLE001 - no dejar que un error inesperado tire abajo la UI
            QMessageBox.critical(self, "No se pudo generar la propuesta", str(exc))
            return
        if html is None:
            return
        path_str, _ = QFileDialog.getSaveFileName(
            self, "Propuesta en PDF", f"{self._proposal_file_stem()}.pdf", "PDF (*.pdf)"
        )
        if path_str:
            self.export_pdf_to(html, Path(path_str))

    def _build_report_html(self):
        """HTML del reporte, o `None` si todavía no hay dimensionamiento.
        Separado de `_generate_report` para poder probarlo sin disparar el
        diálogo de guardado ni abrir el navegador."""
        data = self._build_report_data()
        return generate_technical_report_html(data) if data is not None else None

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

    def _build_memoria(self):
        """Memoria técnica del motor común (la misma de PDF y Word), o `None` sin dimensionamiento."""
        from engine.reports.technical_common import memoria_tecnica
        from ui.svg_raster import svg_a_array

        data = self._build_report_data()
        return memoria_tecnica(data, svg_a_array) if data is not None else None

    def _export_memoria(self, formato: str) -> None:
        project = self._require_project()
        if project is None:
            return
        try:
            memoria = self._build_memoria()
        except Exception as exc:  # noqa: BLE001 - no dejar que un error inesperado tire abajo la UI
            QMessageBox.critical(self, "No se pudo generar el reporte", str(exc))
            return
        if memoria is None:
            QMessageBox.warning(self, "Falta el dimensionamiento", "Calculá el dimensionamiento primero.")
            return
        from ingro_brand.ventana import exportar_memoria

        ruta = exportar_memoria(self, memoria, formato, f"memoria_tecnica_{project.name.replace(' ', '_')}")
        if ruta:
            self._append_result(f"\nMemoria guardada en: {ruta}")

    def _export_pdf(self) -> None:
        self._export_memoria("pdf")

    def _export_word(self) -> None:
        self._export_memoria("docx")

    def export_budget_to(self, path: str | Path) -> Path | None:
        """Escribe la planilla de materiales y el presupuesto en `path` (.xlsx), en la moneda
        con la que se calculó la economía. Devuelve la ruta, o `None` (avisando) si todavía
        falta calcular la economía."""
        data = self._build_report_data()
        if data is None or not data.bom_items or data.capex is None:
            QMessageBox.warning(self, "Falta la economía", "Calculá la economía primero: los costos salen de ahí.")
            return None
        project = self._state.current_project
        return export_budget_xlsx(
            path, data.bom_items, data.capex, data.currency_symbol,
            project_name=project.name if project else "", margin=self.margin_spin.value() / 100,
        )

    def _export_excel(self) -> None:
        project = self._require_project()
        if project is None:
            return
        suggested = f"presupuesto_{project.name.replace(' ', '_')}.xlsx"
        path_str, _ = QFileDialog.getSaveFileName(self, "Planilla de materiales y presupuesto", suggested, "Excel (*.xlsx)")
        if not path_str:
            return
        try:
            written = self.export_budget_to(path_str)
        except (OSError, RuntimeError) as exc:
            QMessageBox.critical(self, "No se pudo exportar", str(exc))
            return
        if written is not None:
            self._append_result(f"\nPlanilla guardada en: {written}")

    def export_pdf_to(self, html: str, path: Path) -> bool:
        """Imprime `html` a `path` con el motor web de Qt (conserva gráficos
        y tablas). El resultado llega de forma asíncrona: se informa en el
        registro y `pdf_finished` se emite con `(ruta, ok)`. Devuelve False si
        el motor web no está disponible."""
        try:
            from PySide6.QtWebEngineCore import QWebEnginePage
        except ImportError:
            QMessageBox.information(
                self, "PDF no disponible",
                "Esta instalación no incluye el motor web de Qt. Generá el reporte HTML y usá Imprimir → Guardar como PDF del navegador.",
            )
            return False
        page = QWebEnginePage(self)
        self._pdf_page = page

        def on_load(ok: bool) -> None:
            if not ok:
                self._on_pdf_done(str(path), False)
                return
            page.printToPdf(str(path))

        page.loadFinished.connect(on_load)
        page.pdfPrintingFinished.connect(self._on_pdf_done)
        page.setHtml(html, QUrl("about:blank"))
        self._append_result(f"\nGenerando PDF en {path}…")
        return True

    def _on_pdf_done(self, file_path: str, success: bool) -> None:
        self._pdf_page = None
        self._append_result(f"PDF guardado en: {file_path}" if success else f"No se pudo generar el PDF en {file_path}")
        if success:
            webbrowser.open(Path(file_path).as_uri())
        self.pdf_finished.emit(file_path, success)

    def _save_version(self) -> None:
        """Guarda el diseño actual como escenario (versión con nombre): datos
        de entrada y resultados, para compararlo con otros y volver a cargarlo."""
        project = self._require_project()
        if project is None:
            return
        design = self._state.design
        snapshot = design.to_snapshot()
        if not snapshot or design.sizing_result is None:
            QMessageBox.information(self, "Nada para guardar", "Calculá al menos el dimensionamiento primero.")
            return
        if any(self._banners[key].state == STALE for key in _CALC_ORDER):
            QMessageBox.warning(
                self, "Resultados desactualizados",
                "Hay pasos con cambios sin recalcular: el escenario guardaría cifras que no corresponden a sus "
                "datos. Presioná «Recalcular todo» y volvé a guardar.",
            )
            return
        snapshot.update(self._scenario_metrics())
        snapshot["inputs"] = self._collect_design_inputs()
        existing = len(self._state.repository.list_versions(project.id))
        label = self.scenario_name_input.text().strip() or f"Escenario {existing + 1}"
        try:
            version = self._state.repository.save_version(project.id, snapshot, label=label)
        except Exception as exc:  # noqa: BLE001 - no dejar que un error inesperado tire abajo la UI
            QMessageBox.critical(self, "No se pudo guardar el escenario", str(exc))
            return
        self.scenario_name_input.clear()
        self._refresh_scenarios(select=version.version_number)
        self._append_result(f"\nEscenario «{label}» guardado (versión {version.version_number}).")

    def _scenario_metrics(self) -> dict[str, Any]:
        design = self._state.design
        sizing = design.sizing_result
        metrics: dict[str, Any] = {"orientation": sizing.orientation_label}
        if design.simulation_summary is not None:
            metrics["annual_production_kwh"] = round(design.simulation_summary.total_ac_energy_kwh, 1)
            if self._thermal_used is not None:
                metrics["thermal_mounting"] = self._thermal_used.label.split(",")[0].split(" (")[0]
        if design.economic_result is not None and design.capex is not None:
            metrics["capex_total"] = round(design.capex.total, 2)
            metrics["simple_payback_years"] = design.economic_result.simple_payback_years
            metrics["compensation_scheme"] = _COMPENSATION_LABELS.get(design.economic_scheme, "")
            price = self._client_price_local()
            if price is not None:
                metrics["client_price"] = round(price, 2)
        return metrics

    def _refresh_scenarios(self, select: int | None = None) -> None:
        project = self._state.current_project
        versions = self._state.repository.list_versions(project.id) if project is not None else []
        self.scenario_selector.clear()
        for version in versions:
            self.scenario_selector.addItem(version.label or f"Versión {version.version_number}", version.version_number)
        if select is not None:
            self.scenario_selector.setCurrentIndex(max(0, self.scenario_selector.findData(select)))
        has_any = bool(versions)
        self.scenarios_empty_label.setVisible(not has_any)
        self.scenario_pick_row.setVisible(has_any)
        if not has_any:
            self.scenarios_table.setRowCount(0)
            self.scenarios_table.setVisible(False)
            return
        table = scenario_comparison_table(
            [(v.label or f"Versión {v.version_number}", v.design_snapshot) for v in versions]
        )
        self.scenarios_table.set_rows(table.headers, table.rows, align_right_from=None)
        bold = QFont(self.scenarios_table.font())
        bold.setBold(True)
        for r, marks in enumerate(table.best):
            for c in marks:
                item = self.scenarios_table.item(r, c)
                item.setFont(bold)
                item.setForeground(QColor("#1f7a45"))
                item.setBackground(QColor("#e3f3e8"))

    def _selected_scenario(self):
        project = self._require_project()
        number = self.scenario_selector.currentData()
        if project is None or number is None:
            return None, None
        try:
            return project, self._state.repository.get_version(project.id, int(number))
        except KeyError:
            self._refresh_scenarios()
            return None, None

    def _load_selected_scenario(self) -> None:
        project, version = self._selected_scenario()
        if version is None:
            return
        inputs = version.design_snapshot.get("inputs")
        if not inputs:
            QMessageBox.information(
                self, "Escenario sin datos de entrada",
                "Este escenario se guardó con una versión anterior de la app, que no guardaba los datos de "
                "entrada: se puede comparar, pero no volver a cargar.",
            )
            return
        project.design_inputs = dict(inputs)
        self._restore_design_inputs(project)
        self._inputs_timer.start()  # que quede guardado como datos actuales del proyecto
        self._append_result(f"\nEscenario «{version.label}» cargado: recalculando…")
        self._recalculate_all()

    def _delete_selected_scenario(self) -> None:
        project, version = self._selected_scenario()
        if version is None:
            return
        answer = QMessageBox.question(self, "Borrar escenario", f"¿Borrar el escenario «{version.label}»?")
        if answer != QMessageBox.StandardButton.Yes:
            return
        self._state.repository.delete_version(project.id, version.version_number)
        self._refresh_scenarios()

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


_FALLBACK_WARNING = (
    "Clima estimado sin conexión a PVGIS (cielo despejado, sin nubes): la producción y la economía quedan "
    "sobrestimadas. Reintentá la descarga (pestaña Clima → «Actualizar datos») antes de entregar el diseño."
)


def _same_location(a, b) -> bool:
    return climate_key(a) == climate_key(b)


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


def _int_spin(default: int, minimum: int, maximum: int) -> NoScrollDoubleSpinBox:
    spin = NoScrollDoubleSpinBox()
    spin.setDecimals(0)
    spin.setRange(minimum, maximum)
    spin.setValue(default)
    return spin


def _metric_spin(default: float, suffix: str) -> NoScrollDoubleSpinBox:
    spin = NoScrollDoubleSpinBox()
    spin.setRange(0, 10_000)
    spin.setDecimals(2)
    spin.setSuffix(suffix)
    spin.setValue(default)
    return spin


def _section_title(text: str) -> QLabel:
    label = QLabel(text)
    label.setStyleSheet("font-weight: bold; font-size: 14px; margin-top: 10px;")
    return label


def _step_intro(text: str) -> QLabel:
    label = QLabel(text)
    label.setObjectName("stepIntro")
    label.setWordWrap(True)
    return label


def _describe_panel(row: dict) -> str:
    area = row.get("area_m2")
    efficiency = row.get("efficiency_pct")
    parts = [
        f"{num(row['stc_power_w'])} W", str(row.get("technology", "")),
        f"Voc {num(row['v_oc'], 1)} V · Isc {num(row['i_sc'], 2)} A · Vmp {num(row['v_mp'], 1)} V · Imp {num(row['i_mp'], 2)} A",
    ]
    if pd.notna(efficiency):
        parts.append(f"eficiencia {num(efficiency, 1)} %")
    if pd.notna(area):
        parts.append(f"{num(area, 2)} m²")
    return "  ·  ".join(p for p in parts if p) + f"   ({row.get('manufacturer', '')}, {row.get('origin', '')})"


def _mppt_text(row: dict) -> str:
    n = row.get("n_mppt")
    try:
        n = int(n)
    except (TypeError, ValueError):
        return ""
    return f" en {n} MPPT ({num(row['mppt_current_a'], 1)} A c/u)" if n > 1 else ""


def _describe_inverter(row: dict) -> str:
    return (
        f"{num(row['pac_w'] / 1000, 2)} kW AC · {row.get('inverter_type', '')} · MPPT {num(row['mppt_low_v'])}–"
        f"{num(row['mppt_high_v'])} V · Vdc máx {num(row['vdc_max_v'])} V · Idc máx {num(row['idc_max_a'], 1)} A"
        f"{_mppt_text(row)} · "
        f"AC {num(row['vac_v'])} V   ({row.get('manufacturer', '')}, {row.get('origin', '')})"
    )


def _years_suffix(spin) -> None:
    """Sufijo «año»/«años» según el valor (antes decía «1 años»)."""
    def update(value) -> None:
        spin.setSuffix(" año" if round(value) == 1 else " años")

    spin.valueChanged.connect(update)
    update(spin.value())


def _sub_form(title: str) -> tuple[QGroupBox, QFormLayout]:
    box = QGroupBox(title)
    box.setObjectName("subGroup")
    return box, QFormLayout(box)


def _prelim_card(caption: str, accent: bool = False) -> tuple[QFrame, QLabel, QLabel]:
    """Tarjeta del predimensionado: título chico, valor grande y un detalle."""
    card = QFrame()
    card.setObjectName("prelimCard")
    box = QVBoxLayout(card)
    box.setContentsMargins(14, 10, 14, 10)
    box.setSpacing(2)
    caption_label = QLabel(caption)
    caption_label.setObjectName("prelimCardCaption")
    value_label = QLabel("—")
    value_label.setObjectName("prelimCardValue")
    value_label.setProperty("accent", accent)
    detail_label = QLabel("")
    detail_label.setObjectName("prelimCardDetail")
    detail_label.setWordWrap(True)
    box.addWidget(caption_label)
    box.addWidget(value_label)
    box.addWidget(detail_label)
    return card, value_label, detail_label


def _wrap_scroll(widget: QWidget) -> QScrollArea:
    scroll = QScrollArea()
    scroll.setWidgetResizable(True)
    scroll.setWidget(widget)
    return scroll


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
