"""Editor de consumo anual con tres formas de cargarlo: un total directo,
las facturas eléctricas (mensuales, bimestrales o de cualquier período, a
mano o importadas de un CSV) o la carga de electrodomésticos (a partir de un
catálogo genérico editable y persistente). Cualquiera de los tres modos
termina escribiendo el mismo total en `total_spin`, que es lo que usa el
resto del pipeline de diseño. Con facturas, además, se conserva el consumo
de cada mes (`monthly_kwh`) para estimar el autoconsumo y la estacionalidad."""

from __future__ import annotations

import calendar
import datetime as dt
from pathlib import Path

from PySide6.QtCore import QDate, QSize, Signal
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QDateEdit,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMessageBox,
    QPushButton,
    QStyle,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from engine.catalog.appliance import Appliance
from engine.catalog.catalog import InMemoryCatalog
from engine.consumption import (
    DEFAULT_LOAD_SHAPE,
    LOAD_SHAPES,
    TEMPLATE_CSV,
    TEMPLATE_CURVE_CSV,
    BillsAnalysis,
    ElectricBill,
    MeasuredLoadAnalysis,
    analyze_bills,
    analyze_load_curve,
    monthly_from_annual,
    parse_bills_csv,
    parse_load_curve_csv,
)
from engine.consumption.analysis import (
    HOURLY_HEADERS,
    MONTHLY_HEADERS,
    appliance_shares,
    consumption_overview,
    hourly_rows,
    mean_day_kw,
    monthly_rows,
    typical_day_kw,
)
from engine.consumption.bill_extract import DetectedBill, detect_bill_in_file
from engine.diagrams.charts import (
    MONTH_LABELS,
    bar_chart_svg,
    heatmap_svg,
    line_chart_svg,
    stacked_bar_svg,
)
from engine.formatting import num
from ui.widgets.data_table import ResultsTable
from ui.widgets.monthly_chart import MonthlyBarChart
from ui.widgets.spinboxes import NoScrollDoubleSpinBox
from ui.widgets.svg_chart import SvgChart

_PERIOD_MONTHS = {"Mensual": 1, "Bimestral": 2, "Trimestral": 3}
_MONTHS = [
    "enero", "febrero", "marzo", "abril", "mayo", "junio",
    "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre",
]
_BILL_HEADERS = ["Desde", "Hasta", "Días", "kWh", "Importe", "$/kWh", "Inyectada kWh"]


def _add_months(day: dt.date, months: int) -> dt.date:
    month_index = day.month - 1 + months
    year, month = day.year + month_index // 12, month_index % 12 + 1
    return dt.date(year, month, min(day.day, calendar.monthrange(year, month)[1]))


def _to_qdate(day: dt.date) -> QDate:
    return QDate(day.year, day.month, day.day)


def _to_date(qdate: QDate) -> dt.date:
    return dt.date(qdate.year(), qdate.month(), qdate.day())



class _CurrentTabSizedTabs(QTabWidget):
    """QTabWidget que mide solo la pestaña visible.

    El QTabWidget estándar toma el alto de su pestaña más grande (Facturas,
    Electrodomésticos): en «Total anual» quedaba un recuadro vacío enorme.
    """

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.currentChanged.connect(lambda _index: self.updateGeometry())

    def _current_hint(self, base: QSize, page_hint: QSize) -> QSize:
        page = self.currentWidget()
        if page is None:
            return base
        bar = self.tabBar().sizeHint()
        frame = 2 * self.style().pixelMetric(QStyle.PM_DefaultFrameWidth, None, self) + 4
        return QSize(base.width(), bar.height() + page_hint.height() + frame)

    def sizeHint(self) -> QSize:
        page = self.currentWidget()
        return self._current_hint(super().sizeHint(), page.sizeHint() if page else QSize())

    def minimumSizeHint(self) -> QSize:
        page = self.currentWidget()
        return self._current_hint(super().minimumSizeHint(), page.minimumSizeHint() if page else QSize())

class ConsumptionEditor(QWidget):
    bills_changed = Signal()
    """Se emite al agregar, quitar o importar facturas."""
    consumption_applied = Signal()
    """Se emite cuando el usuario adopta un consumo (facturas o artefactos)."""

    def __init__(self, appliances: InMemoryCatalog[Appliance], on_appliance_added=None, parent=None):
        super().__init__(parent)
        self._appliances = appliances
        self._on_appliance_added = on_appliance_added
        self._bills: list[ElectricBill] = []
        self._analysis: BillsAnalysis | None = None
        self._applied_monthly: list[float] | None = None
        self._applied_profile: list[list[float]] | None = None
        self._curve_analysis: MeasuredLoadAnalysis | None = None
        self._applied_source = "Total anual ingresado a mano"
        self._setting_total = False
        self._appliance_annual_kwh: list[float] = []

        self.total_spin = NoScrollDoubleSpinBox()
        # Hasta 10 TWh/año: grandes consumidores C&I superan holgadamente 1 GWh/año.
        self.total_spin.setRange(100, 10_000_000_000)
        self.total_spin.setDecimals(0)
        self.total_spin.setGroupSeparatorShown(True)
        self.total_spin.setValue(4500)
        self.total_spin.setSuffix(" kWh/año")
        self.total_spin.valueChanged.connect(self._on_total_edited)

        self.mode_tabs = _CurrentTabSizedTabs()
        self.mode_tabs.addTab(self._build_total_tab(), "Total anual")
        self.mode_tabs.addTab(self._build_bills_tab(), "Facturas")
        self.mode_tabs.addTab(self._build_appliance_tab(), "Electrodomésticos")
        self.mode_tabs.addTab(self._build_curve_tab(), "Curva de medidor")

        self.load_shape_combo = QComboBox()
        for key, (label, _) in LOAD_SHAPES.items():
            self.load_shape_combo.addItem(label, key)
        shape_form = QFormLayout()
        shape_form.addRow("Perfil horario del consumo", self.load_shape_combo)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.mode_tabs)
        layout.addLayout(shape_form)
        layout.addWidget(self._build_analysis_section())

        self.total_spin.valueChanged.connect(self._refresh_analysis)
        self.load_shape_combo.currentIndexChanged.connect(self._refresh_analysis)
        self._refresh_analysis()

    # --- análisis gráfico y tabular del consumo vigente -------------------


    def _build_analysis_section(self) -> QWidget:
        box = QGroupBox("Análisis del consumo")
        layout = QVBoxLayout(box)
        self.overview_label = QLabel("")
        self.overview_label.setWordWrap(True)
        self.monthly_chart = SvgChart()
        self.monthly_table = ResultsTable()
        self.price_chart = SvgChart()
        self.day_chart = SvgChart()
        self.heatmap_chart = SvgChart()
        self.hourly_table = ResultsTable()
        self.appliance_chart = SvgChart()
        self.appliance_share_table = ResultsTable()
        self._analysis_titles: dict[str, QLabel] = {}
        layout.addWidget(self.overview_label)
        for key, title, widgets in (
            ("monthly", "Consumo por mes", [self.monthly_chart, self.monthly_table]),
            ("price", "Precio medio pagado por factura", [self.price_chart]),
            ("day", "Día típico (potencia media por hora)", [self.day_chart, self.heatmap_chart]),
            ("hourly", "Tabla horaria del día típico", [self.hourly_table]),
            ("appliances", "Consumo por artefacto", [self.appliance_chart, self.appliance_share_table]),
        ):
            label = QLabel(title)
            label.setStyleSheet("font-weight: bold; margin-top: 8px;")
            self._analysis_titles[key] = label
            layout.addWidget(label)
            for widget in widgets:
                layout.addWidget(widget)
        return box

    def _current_profile(self) -> list[list[float]]:
        return typical_day_kw(self.monthly_kwh(), self.load_shape(), self.load_profile())

    def _refresh_analysis(self, *_args) -> None:
        monthly = self.monthly_kwh()
        day = self._current_profile()
        ov = consumption_overview(monthly, day)
        self.overview_label.setText(
            f"Consumo anual: {num(ov.annual_kwh)} kWh  ·  {num(ov.avg_daily_kwh, 1)} kWh/día  ·  "
            f"potencia media {num(ov.avg_power_kw, 2)} kW  ·  pico horario típico {num(ov.peak_hour_power_kw, 2)} kW\n"
            f"Mes de mayor consumo: {_MONTHS[ov.peak_month]} ({num(monthly[ov.peak_month])} kWh, {num(ov.seasonality_ratio, 2)}× el promedio)  ·  "
            f"menor: {_MONTHS[ov.low_month]} ({num(monthly[ov.low_month])} kWh)  ·  origen: {self._applied_source}"
        )
        self.monthly_chart.set_svg(bar_chart_svg(
            MONTH_LABELS, [("Consumo mensual", monthly)], title="Consumo mensual", unit="kWh", height=240))
        self.monthly_table.set_rows(MONTHLY_HEADERS, monthly_rows(monthly))

        priced = [b for b in self._bills if b.price_per_kwh is not None]
        has_price = len(priced) >= 2
        self._analysis_titles["price"].setVisible(has_price)
        self.price_chart.set_svg(
            line_chart_svg([f"{b.period_end:%m/%y}" for b in priced], [("$/kWh", [b.price_per_kwh for b in priced])],
                           title="Precio medio por factura", unit="$/kWh", height=220) if has_price else None
        )

        self.day_chart.set_svg(line_chart_svg(
            [f"{h} h" for h in range(24)],
            [("Promedio anual", mean_day_kw(day)), (_MONTHS[ov.peak_month].capitalize() + " (mes pico)", day[ov.peak_month]),
             (_MONTHS[ov.low_month].capitalize() + " (mes bajo)", day[ov.low_month])],
            title="Día típico", unit="kW", label_every=3, height=260))
        self.heatmap_chart.set_svg(heatmap_svg(day, MONTH_LABELS, [f"{h} h" for h in range(24)],
                                               title="Potencia por mes y hora", unit="kW", height=300))
        self.hourly_table.set_rows(HOURLY_HEADERS, hourly_rows(day))

        shares = appliance_shares(self._appliance_rows())
        has_appliances = bool(shares)
        self._analysis_titles["appliances"].setVisible(has_appliances)
        self.appliance_chart.set_svg(stacked_bar_svg(shares, title="Consumo por artefacto", unit="kWh/año") if has_appliances else None)
        total = sum(v for _, v in shares) or 1.0
        self.appliance_share_table.set_rows(
            ["Artefacto", "kWh/año", "% del total"], [[n, f"{num(v)}", f"{num(v / total * 100, 1)} %"] for n, v in shares]
        )
        self._analysis_titles["monthly"].setVisible(True)

    def _appliance_rows(self) -> list[tuple[str, float]]:
        return [
            (self.appliance_table.item(r, 0).text(), kwh)
            for r, kwh in enumerate(self._appliance_annual_kwh)
            if self.appliance_table.item(r, 0) is not None
        ]

    # --- API para la página de diseño ---------------------------------------

    def bills(self) -> list[ElectricBill]:
        return list(self._bills)

    def set_bills(self, bills: list[ElectricBill]) -> None:
        self._bills = sorted(bills, key=lambda b: b.period_start)
        self._refresh_bills_table()

    def analysis(self) -> BillsAnalysis | None:
        return self._analysis

    def average_price(self) -> float | None:
        """Precio medio $/kWh de las facturas cargadas (incluye cargos fijos
        e impuestos), o `None` si ninguna informa el importe."""
        return self._analysis.avg_price_per_kwh if self._analysis else None

    def load_shape(self) -> str:
        return self.load_shape_combo.currentData() or DEFAULT_LOAD_SHAPE

    def set_load_shape(self, key: str) -> None:
        idx = self.load_shape_combo.findData(key)
        if idx >= 0:
            self.load_shape_combo.setCurrentIndex(idx)

    def load_profile(self) -> list[list[float]] | None:
        """Perfil 12x24 de la curva de carga medida adoptada (o `None`)."""
        return [list(row) for row in self._applied_profile] if self._applied_profile else None

    def set_measured_profile(self, profile: list[list[float]] | None) -> None:
        self._applied_profile = [list(r) for r in profile] if profile else None
        self.load_shape_combo.setEnabled(self._applied_profile is None)

    def source_description(self) -> str:
        return self._applied_source

    def monthly_kwh(self) -> list[float]:
        """Consumo de cada mes (enero..diciembre) acorde al total anual
        vigente: con facturas adoptadas conserva su estacionalidad
        (reescalada al total actual); si no, se reparte parejo por días."""
        total = self.total_spin.value()
        if self._applied_monthly and sum(self._applied_monthly) > 0:
            factor = total / sum(self._applied_monthly)
            return [m * factor for m in self._applied_monthly]
        return monthly_from_annual(total)

    def set_annual_consumption(
        self, total_kwh: float, monthly: list[float] | None = None, source: str = "",
        profile: list[list[float]] | None = None,
    ) -> None:
        """Fija el total (y opcionalmente el consumo mensual) sin que cuente
        como una edición manual que descarte el perfil mensual."""
        self._set_total(max(total_kwh, self.total_spin.minimum()), monthly, source or self._applied_source, profile)

    def refresh_appliances(self) -> None:
        """Repuebla el combo con el catálogo de artefactos actual."""
        current = self.appliance_combo.currentText()
        self.appliance_combo.clear()
        self.appliance_combo.addItems(self._appliances.list_names())
        self.appliance_combo.setEditText(current)

    def reset(self) -> None:
        """Deja el editor como al abrirlo, para no arrastrar datos del proyecto anterior."""
        self._bills = []
        self._refresh_bills_table()
        self._appliance_annual_kwh.clear()
        self.appliance_table.setRowCount(0)
        self._update_appliance_total()
        self._curve_analysis = None
        self._refresh_curve_summary()
        self._set_total(4500, None, "Total anual ingresado a mano")
        self.load_shape_combo.setCurrentIndex(0)

    def _set_total(
        self, total: float, monthly: list[float] | None, source: str, profile: list[list[float]] | None = None
    ) -> None:
        self._setting_total = True
        try:
            self.total_spin.setValue(total)
        finally:
            self._setting_total = False
        self._applied_monthly = list(monthly) if monthly else None
        self._applied_source = source
        self.set_measured_profile(profile)
        self._refresh_analysis()

    def _on_total_edited(self) -> None:
        # Si el usuario toca el total a mano, el perfil mensual de las
        # facturas deja de ser el origen del número (se conserva su forma,
        # reescalada, pero se informa como ingreso manual).
        if not self._setting_total and self._applied_monthly is not None:
            self._applied_source = "Total anual ajustado a mano (estacionalidad de las facturas)"

    # --- modo 1: total directo ------------------------------------------

    def _build_total_tab(self) -> QWidget:
        container = QWidget()
        form = QFormLayout(container)
        form.addRow("Consumo anual", self.total_spin)
        return container

    # --- modo 2: facturas -----------------------------------------------

    def _build_bills_tab(self) -> QWidget:
        container = QWidget()

        self.bill_period_combo = QComboBox()
        self.bill_period_combo.addItems(list(_PERIOD_MONTHS))
        self.bill_period_combo.addItem("Personalizado")
        self.bill_period_combo.currentTextChanged.connect(self._sync_bill_end)

        today = dt.date.today()  # noqa: DTZ011 - fecha local para precargar el formulario
        self.bill_start_edit = QDateEdit(_to_qdate(dt.date(today.year - 1, 1, 1)))
        self.bill_end_edit = QDateEdit()
        for edit in (self.bill_start_edit, self.bill_end_edit):
            edit.setCalendarPopup(True)
            edit.setDisplayFormat("dd/MM/yyyy")
        self.bill_start_edit.dateChanged.connect(self._sync_bill_end)
        self._sync_bill_end()

        self.bill_kwh_spin = NoScrollDoubleSpinBox()
        self.bill_kwh_spin.setRange(0, 1_000_000)
        self.bill_kwh_spin.setDecimals(1)
        self.bill_kwh_spin.setSuffix(" kWh")
        self.bill_amount_spin = NoScrollDoubleSpinBox()
        self.bill_amount_spin.setRange(0, 1_000_000_000)
        self.bill_amount_spin.setDecimals(2)
        self.bill_amount_spin.setPrefix("$ ")
        self.bill_amount_spin.setSpecialValueText("(sin importe)")
        self.bill_injected_spin = NoScrollDoubleSpinBox()
        self.bill_injected_spin.setRange(0, 1_000_000)
        self.bill_injected_spin.setDecimals(1)
        self.bill_injected_spin.setSuffix(" kWh")

        form = QFormLayout()
        form.addRow("Período de facturación", self.bill_period_combo)
        form.addRow("Desde", self.bill_start_edit)
        form.addRow("Hasta (inclusive)", self.bill_end_edit)
        form.addRow("Consumo facturado", self.bill_kwh_spin)
        form.addRow("Importe total", self.bill_amount_spin)
        form.addRow("Energía inyectada (si ya tiene generación)", self.bill_injected_spin)

        add_button = QPushButton("Agregar factura")
        add_button.clicked.connect(self._add_bill)
        detect_button = QPushButton("Detectar desde factura (PDF o foto)…")
        detect_button.setToolTip("Lee el PDF o la foto de la factura y precarga el formulario para que lo revises")
        detect_button.clicked.connect(self._detect_from_pdf)
        import_button = QPushButton("Importar CSV…")
        import_button.clicked.connect(self._import_csv)
        template_button = QPushButton("Guardar plantilla CSV…")
        template_button.clicked.connect(self._save_csv_template)
        buttons = QHBoxLayout()
        buttons.addWidget(add_button)
        buttons.addWidget(detect_button)
        buttons.addWidget(import_button)
        buttons.addWidget(template_button)
        buttons.addStretch()

        self.bill_table = QTableWidget(0, len(_BILL_HEADERS))
        self.bill_table.setHorizontalHeaderLabels(_BILL_HEADERS)
        self.bill_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.bill_table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.bill_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.bill_table.setMinimumHeight(140)

        remove_button = QPushButton("Quitar seleccionada")
        remove_button.setObjectName("dangerButton")
        remove_button.clicked.connect(self._remove_bill)
        clear_button = QPushButton("Quitar todas")
        clear_button.setObjectName("dangerButton")
        clear_button.clicked.connect(self._clear_bills)
        table_toolbar = QHBoxLayout()
        table_toolbar.addStretch()
        table_toolbar.addWidget(remove_button)
        table_toolbar.addWidget(clear_button)

        self.bills_chart = MonthlyBarChart()
        self.monthly_total_label = QLabel("Cargá al menos una factura.")
        self.monthly_total_label.setObjectName("stepIntro")
        self.monthly_total_label.setWordWrap(True)
        self.bills_warning_label = QLabel("")
        self.bills_warning_label.setWordWrap(True)
        self.bills_warning_label.setStyleSheet("color: #b45309;")
        self.use_bills_button = QPushButton("Usar este consumo como consumo anual")
        self.use_bills_button.setObjectName("primaryButton")
        self.use_bills_button.clicked.connect(self._apply_bills)

        layout = QVBoxLayout(container)
        layout.addLayout(form)
        layout.addLayout(buttons)
        layout.addWidget(self.bill_table)
        layout.addLayout(table_toolbar)
        layout.addWidget(self.bills_chart)
        layout.addWidget(self.monthly_total_label)
        layout.addWidget(self.bills_warning_label)
        layout.addWidget(self.use_bills_button)
        layout.addStretch()
        return container

    def _sync_bill_end(self, *_args) -> None:
        months = _PERIOD_MONTHS.get(self.bill_period_combo.currentText())
        if months is None:
            return
        end = _add_months(_to_date(self.bill_start_edit.date()), months) - dt.timedelta(days=1)
        self.bill_end_edit.setDate(_to_qdate(end))

    def _add_bill(self) -> None:
        try:
            bill = ElectricBill(
                period_start=_to_date(self.bill_start_edit.date()),
                period_end=_to_date(self.bill_end_edit.date()),
                kwh=self.bill_kwh_spin.value(),
                amount=self.bill_amount_spin.value() or None,
                injected_kwh=self.bill_injected_spin.value(),
            )
        except ValueError as exc:
            QMessageBox.warning(self, "Factura inválida", _first_error(exc))
            return
        if bill.kwh <= 0:
            QMessageBox.information(self, "Falta el consumo", "Ingresá los kWh facturados.")
            return
        self._bills.append(bill)
        self._bills.sort(key=lambda b: b.period_start)
        self._refresh_bills_table()
        # La próxima factura arranca al día siguiente de la que se acaba de cargar.
        self.bill_start_edit.setDate(_to_qdate(bill.period_end + dt.timedelta(days=1)))
        self.bill_kwh_spin.setValue(0)
        self.bill_amount_spin.setValue(0)
        self.bill_injected_spin.setValue(0)

    def _remove_bill(self) -> None:
        row = self.bill_table.currentRow()
        if row < 0:
            return
        del self._bills[row]
        self._refresh_bills_table()

    def _clear_bills(self) -> None:
        if not self._bills:
            return
        answer = QMessageBox.question(self, "Quitar facturas", "¿Quitar todas las facturas cargadas?")
        if answer != QMessageBox.StandardButton.Yes:
            return
        self._bills.clear()
        self._refresh_bills_table()

    def _import_csv(self) -> None:
        path_str, _ = QFileDialog.getOpenFileName(self, "Importar facturas", "", "CSV (*.csv *.txt)")
        if path_str:
            self.import_csv_text(_read_text(Path(path_str)))

    def import_csv_text(self, text: str) -> int:
        """Agrega las facturas válidas de un CSV; informa las filas con error.
        Devuelve la cantidad de facturas incorporadas."""
        bills, errors = parse_bills_csv(text)
        if bills:
            self._bills = sorted(self._bills + bills, key=lambda b: b.period_start)
            self._refresh_bills_table()
        if errors:
            shown = "\n".join(errors[:10]) + (f"\n… y {len(errors) - 10} más" if len(errors) > 10 else "")
            QMessageBox.warning(
                self, "Importación con observaciones", f"Se importaron {len(bills)} facturas.\n\n{shown}"
            )
        return len(bills)

    def _detect_from_pdf(self) -> None:
        path_str, _ = QFileDialog.getOpenFileName(self, "Factura eléctrica", "", "Factura (*.pdf *.png *.jpg *.jpeg)")
        if not path_str:
            return
        try:
            detected = detect_bill_in_file(path_str)
        except Exception as exc:  # noqa: BLE001 - PDF dañado/protegido o falta la librería: se informa al usuario
            QMessageBox.warning(self, "No se pudo leer la factura", str(exc))
            return
        self.fill_form_from_detected(detected)

    def fill_form_from_detected(self, detected: DetectedBill) -> None:
        """Precarga el formulario con lo detectado y avisa qué revisar. No
        agrega la factura: el usuario la confirma con «Agregar factura»."""
        if detected.period_start and detected.period_end:
            self.bill_period_combo.setCurrentText("Personalizado")
            self.bill_start_edit.setDate(_to_qdate(detected.period_start))
            self.bill_end_edit.setDate(_to_qdate(detected.period_end))
        if detected.kwh is not None:
            self.bill_kwh_spin.setValue(detected.kwh)
        self.bill_amount_spin.setValue(detected.amount or 0)
        self.bill_injected_spin.setValue(detected.injected_kwh)
        found = [
            f"{label}: {value}"
            for label, value in (("Distribuidora", detected.distributor), ("Tarifa", detected.tariff))
            if value
        ]
        notes = list(detected.warnings)
        doubtful = [k for k, v in detected.confidence.items() if v == "baja"]
        if doubtful:
            notes.append("Datos poco seguros: " + ", ".join(doubtful))
        if not detected.has_core_data:
            notes.append("Completá a mano lo que falta.")
        message = "Revisá el formulario y tocá «Agregar factura» para confirmarla."
        if found:
            message = "\n".join(found) + "\n\n" + message
        if notes:
            message += "\n\n" + "\n".join(f"• {n}" for n in notes)
        (QMessageBox.warning if detected.needs_review else QMessageBox.information)(
            self, "Factura leída", message
        )

    def _save_csv_template(self) -> None:
        path_str, _ = QFileDialog.getSaveFileName(self, "Guardar plantilla", "plantilla_facturas.csv", "CSV (*.csv)")
        if not path_str:
            return
        try:
            Path(path_str).write_text(TEMPLATE_CSV, encoding="utf-8-sig")
        except OSError as exc:
            QMessageBox.critical(self, "No se pudo guardar la plantilla", str(exc))

    def _refresh_bills_table(self) -> None:
        self.bill_table.setRowCount(0)
        for bill in self._bills:
            row = self.bill_table.rowCount()
            self.bill_table.insertRow(row)
            price = bill.price_per_kwh
            values = [
                f"{bill.period_start:%d/%m/%Y}",
                f"{bill.period_end:%d/%m/%Y}",
                str(bill.days),
                f"{num(bill.kwh, 1)}",
                f"$ {num(bill.amount, 2)}" if bill.amount is not None else "—",
                f"{num(price, 2)}" if price is not None else "—",
                f"{num(bill.injected_kwh, 1)}" if bill.injected_kwh else "—",
            ]
            for col, text in enumerate(values):
                self.bill_table.setItem(row, col, QTableWidgetItem(text))

        if not self._bills:
            self._analysis = None
            self.bills_chart.set_series([])
            self.monthly_total_label.setText("Cargá al menos una factura.")
            self.bills_warning_label.setText("")
            self.use_bills_button.setEnabled(False)
        else:
            self._analysis = analysis = analyze_bills(self._bills)
            self.bills_chart.set_series([("Consumo mensual [kWh]", analysis.monthly_kwh)])
            price = f"  ·  Precio medio: $ {num(analysis.avg_price_per_kwh, 2)}/kWh" if analysis.avg_price_per_kwh else ""
            peak = max(range(12), key=lambda i: analysis.monthly_kwh[i])
            self.monthly_total_label.setText(
                f"Consumo anual estimado: {num(analysis.annual_kwh)} kWh  ·  "
                f"{num(analysis.avg_daily_kwh, 1)} kWh/día  ·  {analysis.n_bills} facturas "
                f"({analysis.covered_days} días){price}\n"
                f"Mes de mayor consumo: {_MONTHS[peak]} "
                f"({num(analysis.monthly_kwh[peak])} kWh, {num(analysis.seasonality_ratio, 2)}× el promedio)"
            )
            self.bills_warning_label.setText("\n".join(analysis.warnings))
            self.use_bills_button.setEnabled(True)
        self._refresh_analysis()
        self.bills_changed.emit()

    def _apply_bills(self) -> None:
        if self._analysis is None:
            QMessageBox.information(self, "Sin datos", "Cargá al menos una factura primero.")
            return
        analysis = self._analysis
        kind = "un año completo de facturas" if analysis.complete_year else f"{analysis.n_bills} facturas (anualizado)"
        self._set_total(
            max(analysis.annual_kwh, self.total_spin.minimum()), analysis.monthly_kwh, f"Facturas eléctricas: {kind}"
        )
        self.consumption_applied.emit()

    # --- modo 4: curva de carga de un medidor -----------------------------

    def _build_curve_tab(self) -> QWidget:
        container = QWidget()
        intro = QLabel(
            "Importá la curva de carga de un medidor inteligente o registrador (CSV con fecha y hora y "
            "potencia en kW, o energía en kWh por intervalo; cualquier resolución de 1 hora o menos). "
            "Con la curva medida, el autoconsumo se calcula con el perfil real en vez de uno típico."
        )
        intro.setWordWrap(True)
        intro.setObjectName("stepIntro")
        import_button = QPushButton("Importar curva (CSV)…")
        import_button.clicked.connect(self._import_curve)
        template_button = QPushButton("Guardar plantilla CSV…")
        template_button.clicked.connect(self._save_curve_template)
        buttons = QHBoxLayout()
        buttons.addWidget(import_button)
        buttons.addWidget(template_button)
        buttons.addStretch()
        self.curve_summary_label = QLabel("Todavía no se importó ninguna curva.")
        self.curve_summary_label.setWordWrap(True)
        self.curve_warning_label = QLabel("")
        self.curve_warning_label.setWordWrap(True)
        self.curve_warning_label.setStyleSheet("color: #b45309;")
        self.curve_chart = SvgChart()
        self.use_curve_button = QPushButton("Usar esta curva como perfil de consumo")
        self.use_curve_button.setObjectName("primaryButton")
        self.use_curve_button.setEnabled(False)
        self.use_curve_button.clicked.connect(self._apply_curve)
        layout = QVBoxLayout(container)
        layout.addWidget(intro)
        layout.addLayout(buttons)
        layout.addWidget(self.curve_summary_label)
        layout.addWidget(self.curve_chart)
        layout.addWidget(self.curve_warning_label)
        layout.addWidget(self.use_curve_button)
        layout.addStretch()
        return container

    def _import_curve(self) -> None:
        path_str, _ = QFileDialog.getOpenFileName(self, "Importar curva de carga", "", "CSV (*.csv *.txt)")
        if path_str:
            self.import_curve_text(_read_text(Path(path_str)))

    def import_curve_text(self, text: str) -> bool:
        energy, errors = parse_load_curve_csv(text)
        if energy.empty:
            QMessageBox.warning(self, "No se pudo leer la curva", "\n".join(errors[:10]) or "Sin datos")
            return False
        try:
            self._curve_analysis = analyze_load_curve(energy)
        except ValueError as exc:
            QMessageBox.warning(self, "Curva inválida", str(exc))
            return False
        if errors:
            QMessageBox.warning(
                self, "Importación con observaciones",
                f"Se leyeron {len(energy)} registros.\n\n" + "\n".join(errors[:10])
                + (f"\n… y {len(errors) - 10} más" if len(errors) > 10 else ""),
            )
        self._refresh_curve_summary()
        return True

    def _refresh_curve_summary(self) -> None:
        analysis = self._curve_analysis
        if analysis is None:
            self.curve_summary_label.setText("Todavía no se importó ninguna curva.")
            self.curve_warning_label.setText("")
            self.curve_chart.set_svg(None)
            self.use_curve_button.setEnabled(False)
            return
        self.curve_summary_label.setText(
            f"Consumo anual estimado: {num(analysis.annual_kwh)} kWh  ·  {num(analysis.annual_kwh / 365, 1)} kWh/día  ·  "
            f"potencia máxima {num(analysis.peak_kw, 2)} kW  ·  {analysis.covered_days} días con datos "
            f"({len(analysis.measured_months)} meses)"
        )
        mean_day = [sum(analysis.profile_12x24[m][h] for m in range(12)) / 12 for h in range(24)]
        self.curve_chart.set_svg(
            line_chart_svg([f"{h} h" for h in range(24)], [("Día típico promedio [kWh por hora]", mean_day)],
                           unit="kWh", label_every=3, height=240)
        )
        self.curve_warning_label.setText("\n".join(analysis.warnings))
        self.use_curve_button.setEnabled(True)

    def _apply_curve(self) -> None:
        if self._curve_analysis is None:
            return
        analysis = self._curve_analysis
        self._set_total(
            max(analysis.annual_kwh, self.total_spin.minimum()), analysis.monthly_kwh,
            f"Curva de carga medida ({analysis.covered_days} días)", analysis.profile_12x24,
        )
        self.consumption_applied.emit()

    def _save_curve_template(self) -> None:
        path_str, _ = QFileDialog.getSaveFileName(self, "Guardar plantilla", "plantilla_curva_carga.csv", "CSV (*.csv)")
        if not path_str:
            return
        try:
            Path(path_str).write_text(TEMPLATE_CURVE_CSV, encoding="utf-8-sig")
        except OSError as exc:
            QMessageBox.critical(self, "No se pudo guardar la plantilla", str(exc))

    # --- modo 3: carga de electrodomésticos -------------------------------

    def _build_appliance_tab(self) -> QWidget:
        container = QWidget()

        self.appliance_combo = QComboBox()
        self.appliance_combo.setEditable(True)
        self.appliance_combo.addItems(self._appliances.list_names())
        self.appliance_combo.currentTextChanged.connect(self._on_appliance_selected)

        self.appliance_power_spin = NoScrollDoubleSpinBox()
        self.appliance_power_spin.setRange(1, 20_000)
        self.appliance_power_spin.setValue(100)
        self.appliance_power_spin.setSuffix(" W")

        self.appliance_hours_spin = NoScrollDoubleSpinBox()
        self.appliance_hours_spin.setRange(0, 24)
        self.appliance_hours_spin.setValue(1)
        self.appliance_hours_spin.setSuffix(" h/día")

        self.appliance_qty_spin = NoScrollDoubleSpinBox()
        self.appliance_qty_spin.setDecimals(0)
        self.appliance_qty_spin.setRange(1, 100)
        self.appliance_qty_spin.setValue(1)
        self.appliance_qty_spin.setSuffix(" u.")

        add_form = QFormLayout()
        add_form.addRow("Artefacto", self.appliance_combo)
        add_form.addRow("Potencia", self.appliance_power_spin)
        add_form.addRow("Uso diario", self.appliance_hours_spin)
        add_form.addRow("Cantidad", self.appliance_qty_spin)

        add_button = QPushButton("Agregar a la lista")
        add_button.clicked.connect(self._add_appliance_row)

        self.appliance_table = QTableWidget(0, 4)
        self.appliance_table.setHorizontalHeaderLabels(["Artefacto", "Cantidad", "Uso diario", "kWh/año"])
        self.appliance_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.appliance_table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.appliance_table.setEditTriggers(QAbstractItemView.NoEditTriggers)

        remove_button = QPushButton("Quitar seleccionado")
        remove_button.setObjectName("dangerButton")
        remove_button.clicked.connect(self._remove_appliance_row)

        self.appliance_total_label = QLabel("Total anual: 0 kWh")
        self.appliance_total_label.setObjectName("stepIntro")
        use_button = QPushButton("Usar este total como consumo anual")
        use_button.setObjectName("primaryButton")
        use_button.clicked.connect(self._apply_appliance_total)

        table_toolbar = QHBoxLayout()
        table_toolbar.addStretch()
        table_toolbar.addWidget(remove_button)

        layout = QVBoxLayout(container)
        layout.addLayout(add_form)
        layout.addWidget(add_button)
        layout.addWidget(self.appliance_table)
        layout.addLayout(table_toolbar)
        layout.addWidget(self.appliance_total_label)
        layout.addWidget(use_button)

        self._on_appliance_selected(self.appliance_combo.currentText())
        return container

    def _on_appliance_selected(self, name: str) -> None:
        if name in self._appliances:
            appliance = self._appliances.get(name)
            self.appliance_power_spin.setValue(appliance.typical_power_w)
            self.appliance_hours_spin.setValue(appliance.default_hours_per_day)

    def _add_appliance_row(self) -> None:
        name = self.appliance_combo.currentText().strip()
        if not name:
            QMessageBox.information(self, "Falta el nombre", "Elegí o escribí el nombre del artefacto.")
            return

        power_w = self.appliance_power_spin.value()
        hours = self.appliance_hours_spin.value()
        quantity = self.appliance_qty_spin.value()

        if name not in self._appliances:
            self._appliances.add(
                Appliance(name=name, typical_power_w=power_w, default_hours_per_day=hours)
            )
            self.appliance_combo.addItem(name)
            if self._on_appliance_added:
                self._on_appliance_added()

        annual_kwh = power_w * hours * quantity * 365 / 1000.0
        self._appliance_annual_kwh.append(annual_kwh)
        row = self.appliance_table.rowCount()
        self.appliance_table.insertRow(row)
        self.appliance_table.setItem(row, 0, QTableWidgetItem(name))
        self.appliance_table.setItem(row, 1, QTableWidgetItem(f"{quantity:g}"))
        self.appliance_table.setItem(row, 2, QTableWidgetItem(f"{hours:g} h/día"))
        self.appliance_table.setItem(row, 3, QTableWidgetItem(f"{num(annual_kwh)}"))
        self._update_appliance_total()

    def _remove_appliance_row(self) -> None:
        row = self.appliance_table.currentRow()
        if row < 0:
            return
        self.appliance_table.removeRow(row)
        del self._appliance_annual_kwh[row]
        self._update_appliance_total()

    def _update_appliance_total(self) -> None:
        total = sum(self._appliance_annual_kwh)
        self.appliance_total_label.setText(f"Total anual: {num(total)} kWh")
        self._refresh_analysis()

    def _apply_appliance_total(self) -> None:
        total = sum(self._appliance_annual_kwh)
        if total <= 0:
            QMessageBox.information(self, "Sin datos", "Agregá al menos un artefacto a la lista primero.")
            return
        self._set_total(max(total, self.total_spin.minimum()), None, "Suma de electrodomésticos")
        self.consumption_applied.emit()


def _first_error(exc: Exception) -> str:
    errors = getattr(exc, "errors", None)
    if callable(errors):
        return "; ".join(str(e.get("ctx", {}).get("error") or e["msg"]).removeprefix("Value error, ") for e in errors())
    return str(exc)


def _read_text(path: Path) -> str:
    raw = path.read_bytes()
    for encoding in ("utf-8-sig", "cp1252"):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    return raw.decode("latin-1")
