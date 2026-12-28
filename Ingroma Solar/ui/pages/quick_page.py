"""Asistente rápido: de la factura a una propuesta en menos de dos minutos,
pensado para vendedores y clientes finales. Pide cuatro datos (ciudad,
factura, techo y, si se quiere, ajustar supuestos) y muestra tres propuestas
en lenguaje común. Usa el motor `engine.quick`; el diseño detallado queda en
la pestaña Diseño (modo experto)."""

from __future__ import annotations

import re
import time
from pathlib import Path
from urllib.parse import quote_plus

from ingro_brand.flow_layout import FlowLayout
from ingro_brand.numeros import CampoDecimal
from PySide6.QtCore import Qt, QThread, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QGuiApplication
from PySide6.QtWidgets import (
    QAbstractItemView,
    QBoxLayout,
    QButtonGroup,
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
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from engine.climate.weather import WeatherSeries, load_pvgis_tmy
from engine.consumption.bill_extract import (
    IMAGE_SUFFIXES,
    DetectedBill,
    detect_bill_in_file,
)
from engine.consumption.bills import FIELD_LABELS, ElectricBill
from engine.consumption.csv_import import parse_date
from engine.diagrams.charts import line_chart_svg
from engine.errors import describe_error
from engine.formatting import num, parse_number
from engine.models import InstallationType, Project
from engine.models.site import Site
from engine.months import MONTH_LABELS
from engine.quick import (
    ARGENTINE_CITIES,
    QuickAssumptions,
    QuickOffer,
    QuickQuote,
    annual_kwh_from_bill,
    build_quick_quote,
    consumption_from_bills,
    find_city,
)
from engine.reports.company import CompanyProfile
from engine.reports.quick_proposal import (
    QuickProposalData,
    generate_quick_proposal_html,
)
from ui.branding import logo_data_uri
from ui.dialogs.company_dialog import CompanyDialog
from ui.pages.design_page import _synthetic_clearsky_weather
from ui.pages.design_steps.common import _wrap_scroll
from ui.state import AppState, climate_key
from ui.widgets import background
from ui.widgets.guided import CURRENT, DONE, STALE, TODO, StepBar, help_field
from ui.widgets.svg_chart import SvgChart

_GLOSSARY = (
    "• kWp (kilovatio pico): la potencia de los paneles. Más kWp, más energía generada.\n"
    "• Genera X % de tu consumo: la energía que producen los paneles en un año comparada con lo que consumís. "
    "Parte se usa en el momento y el resto se inyecta a la red.\n"
    "• Ahorrás por mes: lo que dejás de pagar en la factura de luz, más lo que te reconozcan por inyectar.\n"
    "• Inversión: lo que cuesta la instalación llave en mano (estimada).\n"
    "• Se paga en: los años que tardás en recuperar la inversión con el ahorro. Después, el ahorro es ganancia.\n"
    "• Ocupa: los m² de techo que necesitan los paneles."
)
USD_UPDATED_KEY = "usd_updated"
"""Clave (en el archivo de supuestos propios) de cuándo se tocó por última vez el dólar."""

QUICK_INPUTS_KEY = "quick_wizard"
"""Clave de `Project.design_inputs` donde el asistente guarda lo cargado, para retomarlo."""

_BILL_PERIODS = {"Mensual": 30, "Bimestral": 61, "Trimestral": 91}


class _WeatherThread(QThread):
    """Baja el clima de PVGIS sin congelar la pantalla; si falla, entrega una estimación de cielo despejado."""

    ready = Signal(object, object, str)  # (sitio pedido, clima, error)

    def __init__(self, site: Site, parent=None):
        super().__init__(parent)
        self._site = site

    def run(self) -> None:
        try:
            self.ready.emit(self._site, load_pvgis_tmy(self._site), "")
        except Exception as exc:  # noqa: BLE001 - red, timeout o HTTP: se informa y se sigue con la estimación
            self.ready.emit(self._site, _synthetic_clearsky_weather(self._site), str(exc))


def _step_box(number: int, title: str, hint: str) -> tuple[QGroupBox, QFormLayout]:
    box = QGroupBox(f"{number}. {title}")
    form = QFormLayout(box)
    hint_label = QLabel(hint)
    hint_label.setObjectName("fieldHint")
    hint_label.setWordWrap(True)
    form.addRow(hint_label)
    return box, form


def _is_bill_file(path: str) -> bool:
    return path.lower().endswith((".pdf", *IMAGE_SUFFIXES))


class QuickPage(QWidget):
    quote_ready = Signal(object)
    project_created = Signal(object, object)  # (Project, client_id | None): ya está en la base
    open_requested = Signal(object, object)  # el usuario quiere seguir en Diseño
    pdf_finished = Signal(str, bool)

    def __init__(self, state: AppState, parent=None):
        super().__init__(parent)
        self._state = state
        self._quote: QuickQuote | None = None
        self._chosen = 0
        self._pdf_bills: list[tuple[str, ElectricBill, str]] = []
        """Facturas leídas de PDF: (archivo, factura, estado)."""
        self.setAcceptDrops(True)
        self._saved_project: Project | None = None
        self._saved_snapshot: tuple | None = None
        self._resume: tuple[Project, object, int] | None = None
        """Proyecto retomado desde el tablero: se vuelve a enlazar al recalcular (proyecto, cliente, opción elegida)."""
        self._saved_client_id = None
        self._pdf_page = None
        self._choice_group: QButtonGroup | None = None

        header = QLabel("Asistente rápido")
        header.setObjectName("pageHeader")
        sub = QLabel("Contanos tres datos y te armamos la propuesta. Después podés afinarla en la pestaña Diseño.")
        sub.setObjectName("pageSubheader")
        sub.setWordWrap(True)

        self.recent_combo = QComboBox()
        self.recent_combo.setMinimumWidth(240)
        self.recent_button = QPushButton("Retomar")
        self.recent_button.setToolTip("Vuelve a cargar esa propuesta para ajustarla")
        self.recent_button.clicked.connect(self._resume_recent)
        self.recent_box = QWidget()
        recent_row = FlowLayout(self.recent_box, h_spacing=8, v_spacing=6)
        recent_label = QLabel("Propuestas anteriores:")
        recent_label.setObjectName("fieldHint")
        recent_row.addWidget(recent_label)
        recent_row.addWidget(self.recent_combo)
        recent_row.addWidget(self.recent_button)
        self.recent_box.setVisible(False)

        self.step_bar = StepBar(["Dónde", "Consumo", "Techo", "Propuesta"])
        self.step_bar.step_clicked.connect(self._go_to_step)
        self.next_button = QPushButton("Siguiente")
        self.next_button.setObjectName("primaryButton")
        self.next_button.setToolTip("Te lleva al próximo paso que falta y, cuando está todo, calcula la propuesta")
        self.next_button.clicked.connect(self.go_next)

        # 1. Dónde
        where_box, where = _step_box(1, "¿Dónde está la instalación?", "Elegí la ciudad más cercana: de ahí sale el sol que recibe.")
        self.city_combo = QComboBox()
        self.city_combo.setEditable(True)
        self.city_combo.addItems([c.label for c in ARGENTINE_CITIES])
        self.city_combo.setCurrentText("Buenos Aires, CABA")
        self.city_combo.setMinimumWidth(260)
        where.addRow("Ciudad", help_field(
            self.city_combo,
            "De la ciudad sale cuánto sol recibe el lugar a lo largo del año. Si la tuya no está, elegí la más cercana: "
            "las diferencias entre ciudades vecinas son chicas.",
        ))

        # 2. Consumo
        bill_box, bill = _step_box(
            2, "¿Cuánto consume?",
            "Agregá tus facturas en PDF (cuantas más, mejor: con un año completo la estimación es más precisa) "
            "o copiá los datos de una.",
        )
        self._bill_form = bill
        self.bill_kwh_spin = CampoDecimal()
        self.bill_kwh_spin.setRange(0, 1_000_000)
        self.bill_kwh_spin.setDecimals(0)
        self.bill_kwh_spin.setSuffix(" kWh")
        self.bill_period_combo = QComboBox()
        self.bill_period_combo.addItems(list(_BILL_PERIODS))
        self.bill_amount_spin = CampoDecimal()
        self.bill_amount_spin.setRange(0, 1_000_000_000)
        self.bill_amount_spin.setDecimals(0)
        self.bill_amount_spin.setPrefix("$ ")
        self.bill_amount_spin.setSpecialValueText("(opcional)")
        self.price_spin = CampoDecimal()
        self.price_spin.setRange(0, 100_000)
        self.price_spin.setDecimals(2)
        self.price_spin.setPrefix("$ ")
        self.price_spin.setSuffix(" por kWh")
        self.price_spin.setToolTip(
            "Se calcula como importe ÷ kWh de la factura e incluye cargos fijos e impuestos, "
            "así que puede dar algo más alto que el precio real de la energía. Podés corregirlo."
        )
        self.read_pdf_button = QPushButton("Agregar facturas PDF…")
        self.read_pdf_button.setToolTip(
            "Elegí una o varias facturas (o arrastralas a esta ventana): con un año completo la estimación es mucho más precisa"
        )
        self.read_pdf_button.clicked.connect(self._read_pdf)
        self.bills_table = QTableWidget(0, 5)
        self.bills_table.setHorizontalHeaderLabels(["Archivo", "Período", "kWh", "Importe", "Estado"])
        self.bills_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.bills_table.setSelectionBehavior(QAbstractItemView.SelectRows)
        # Período, kWh e importe se corrigen ahí mismo (doble clic); archivo y estado no se editan.
        self.bills_table.setEditTriggers(QAbstractItemView.DoubleClicked | QAbstractItemView.EditKeyPressed)
        self.bills_table.itemChanged.connect(self._on_bill_cell_edited)
        self._bill_notes: dict[str, str] = {}
        self.bills_table.setMaximumHeight(170)
        self.bills_table.setVisible(False)
        self.remove_bill_button = QPushButton("Quitar seleccionada")
        self.remove_bill_button.setObjectName("dangerButton")
        self.remove_bill_button.clicked.connect(self._remove_selected_bill)
        self.remove_bill_button.setVisible(False)
        self.annual_label = QLabel("")
        self.annual_label.setObjectName("fieldHint")
        self._manual_rows = [
            help_field(self.bill_kwh_spin, "Son los kWh (kilovatios hora) que figuran como consumo en la factura: "
                       "la energía que usaste en ese período."),
            help_field(self.bill_period_combo, "Cada cuánto te llega la factura. Es para pasar el consumo de la factura "
                       "a un año completo."),
            help_field(self.bill_amount_spin, "El total a pagar de esa factura, con impuestos. Sirve para calcular cuánto "
                       "cuesta el kWh que te vas a ahorrar."),
        ]
        bill.addRow("Consumo de la factura", self._manual_rows[0])
        bill.addRow("La factura cubre", self._manual_rows[1])
        bill.addRow("Importe total", self._manual_rows[2])
        bill.addRow("Precio del kWh", help_field(
            self.price_spin,
            "Lo que te cuesta hoy cada kWh. Si cargaste el importe, sale de importe ÷ kWh e incluye cargos fijos e "
            "impuestos, así que puede ser algo más alto que el precio real de la energía: corregilo si lo conocés.",
        ))
        bill.addRow(self.read_pdf_button)
        bill.addRow(self.bills_table)
        bill.addRow(self.remove_bill_button)
        bill.addRow(self.annual_label)

        # 3. Techo
        roof_box, roof = _step_box(
            3, "¿Cuánto techo hay disponible?", "Si no lo sabés, dejalo en «No sé»: calculamos sin límite de superficie."
        )
        self.roof_spin = CampoDecimal()
        self.roof_spin.setRange(0, 100_000)
        self.roof_spin.setDecimals(0)
        self.roof_spin.setSuffix(" m²")
        self.roof_spin.setSpecialValueText("No sé")
        roof.addRow("Superficie libre", help_field(
            self.roof_spin,
            "Los m² de techo (o terreno) donde se pueden poner los paneles, sin sombras ni obstáculos. Cada panel ocupa "
            "unos 2,6 m²; usamos el 70 % de lo que indiques para dejar lugar a separaciones y bordes.",
        ))

        # Supuestos avanzados (plegados)
        defaults = QuickAssumptions()
        self.advanced_group = QGroupBox("Supuestos (avanzado)")
        self.advanced_group.setCheckable(True)
        self.advanced_group.setChecked(False)
        adv = QFormLayout(self.advanced_group)
        self.cost_spin = CampoDecimal()
        self.cost_spin.setRange(0.1, 10)
        self.cost_spin.setDecimals(2)
        self.cost_spin.setValue(defaults.cost_per_wp_usd)
        self.cost_spin.setSuffix(" US$/Wp")
        self.usd_spin = CampoDecimal()
        self.usd_spin.setRange(1, 1_000_000)
        self.usd_spin.setDecimals(0)
        self.usd_spin.setValue(defaults.usd_rate)
        self.usd_spin.setSuffix(" $ por US$")
        self.selfuse_spin = CampoDecimal()
        self.selfuse_spin.setRange(10, 100)
        self.selfuse_spin.setDecimals(0)
        self.selfuse_spin.setValue(defaults.self_consumption_ratio * 100)
        self.selfuse_spin.setSuffix(" %")
        self.selfuse_spin.setToolTip("Parte de tu consumo que ocurre mientras hay sol. Lo que sobra se inyecta a la red.")
        self.export_spin = CampoDecimal()
        self.export_spin.setRange(0, 100)
        self.export_spin.setDecimals(0)
        self.export_spin.setValue(defaults.export_price_fraction * 100)
        self.export_spin.setSuffix(" %")
        self.export_spin.setToolTip("Lo que paga la distribuidora por la energía que inyectás, como % del precio de compra.")
        adv.addRow("Costo llave en mano", help_field(
            self.cost_spin, "Lo que cuesta instalar cada Wp (vatio pico) de paneles, con todo incluido: equipos, "
            "mano de obra y trámites. Ponelo según tus precios; es lo que más mueve el repago."))
        adv.addRow("Dólar", help_field(
            self.usd_spin, "Cuántos pesos vale un dólar. Los equipos se cotizan en dólares y la inversión en pesos "
            "sale de acá: actualizalo al del día."))
        adv.addRow("Consumo en horas de sol", help_field(
            self.selfuse_spin, "Qué parte de lo que consumís ocurre de día, cuando los paneles generan. Eso lo usás "
            "directo y ahorra todo su precio; lo que generen de más se inyecta a la red y se paga menos."))
        adv.addRow("Pago por energía inyectada", help_field(
            self.export_spin, "Lo que reconoce la distribuidora por la energía que inyectás, como porcentaje de lo que "
            "pagás por comprarla. Depende de la distribuidora y la provincia."))
        self.usd_notice = QWidget()
        notice_row = QHBoxLayout(self.usd_notice)
        notice_row.setContentsMargins(0, 0, 0, 0)
        self.usd_notice_label = QLabel("")
        self.usd_notice_label.setWordWrap(True)
        self.usd_notice_label.setStyleSheet("color: #b45309;")
        review_button = QPushButton("Revisar dólar")
        review_button.clicked.connect(self._review_usd)
        keep_button = QPushButton("Sigue igual")
        keep_button.clicked.connect(self._confirm_usd)
        notice_row.addWidget(self.usd_notice_label, 1)
        notice_row.addWidget(review_button)
        notice_row.addWidget(keep_button)
        self.usd_notice.setVisible(False)
        self.reset_defaults_button = QPushButton("Volver a los valores de fábrica")
        self.reset_defaults_button.setToolTip("Descarta tus valores guardados y usa los que trae la aplicación")
        self.reset_defaults_button.clicked.connect(self.reset_assumptions)
        adv.addRow(self.reset_defaults_button)
        self._load_saved_assumptions()
        self.advanced_group.toggled.connect(self._toggle_advanced)
        self._toggle_advanced(False)

        self.calc_button = QPushButton("Ver mi propuesta")
        self.calc_button.setObjectName("primaryButton")
        self.calc_button.setMinimumHeight(40)
        self.calc_button.clicked.connect(self.calculate)

        self.status_label = QLabel("")
        self.status_label.setWordWrap(True)
        self.status_label.setStyleSheet("color: #b45309;")
        self.glossary_button = QPushButton("¿Qué significan estos números?")
        self.glossary_button.setCheckable(True)
        self.glossary_label = QLabel(_GLOSSARY)
        self.glossary_label.setObjectName("fieldHint")
        self.glossary_label.setWordWrap(True)
        self.glossary_label.setVisible(False)
        self.glossary_button.toggled.connect(self.glossary_label.setVisible)

        # Resultado
        self.results = QWidget()
        self.results.setVisible(False)
        results_layout = QVBoxLayout(self.results)
        results_layout.setContentsMargins(0, 8, 0, 0)
        self.summary_label = QLabel("")
        self.summary_label.setObjectName("stepIntro")
        self.summary_label.setWordWrap(True)
        self.cards_row = QHBoxLayout()
        self.cards_row.setSpacing(10)
        self.monthly_chart = SvgChart(min_height=200)
        self.notes_label = QLabel("")
        self.notes_label.setObjectName("fieldHint")
        self.notes_label.setWordWrap(True)
        self.client_edit = QLineEdit()
        self.client_edit.setPlaceholderText("Nombre del cliente (opcional)")
        self.save_button = QPushButton("Guardar como proyecto")
        self.save_button.setToolTip("Crea el proyecto con esta opción para afinarlo en la pestaña Diseño")
        self.save_button.clicked.connect(self.save_as_project)
        self.pdf_button = QPushButton("Propuesta en PDF…")
        self.pdf_button.setObjectName("primaryButton")
        self.pdf_button.clicked.connect(self._export_pdf)
        self.phone_edit = QLineEdit()
        self.phone_edit.setPlaceholderText("WhatsApp del cliente (opcional)")
        self.phone_edit.setToolTip("Con código de área y sin el 15, por ejemplo 341 5551234. Si lo dejás vacío elegís el chat en WhatsApp.")
        self.phone_edit.setMinimumWidth(190)
        self.whatsapp_button = QPushButton("Enviar por WhatsApp")
        self.whatsapp_button.setToolTip("Abre WhatsApp con el resumen ya escrito; lo revisás y lo mandás vos")
        self.whatsapp_button.clicked.connect(self.send_whatsapp)
        self.copy_button = QPushButton("Copiar resumen")
        self.copy_button.setToolTip("Copia un resumen corto para pegarlo en WhatsApp o en un mail")
        self.copy_button.clicked.connect(self.copy_summary)
        self.company_button = QPushButton("Datos de mi empresa…")
        self.company_button.clicked.connect(self._edit_company)
        self.open_design_button = QPushButton("Abrir en Diseño")
        self.open_design_button.setVisible(False)
        self.open_design_button.clicked.connect(self._open_in_design)
        actions = FlowLayout(h_spacing=8, v_spacing=8)  # en ventana angosta los botones pasan a otra línea
        self.client_edit.setMinimumWidth(220)
        actions.addWidget(self.client_edit)
        actions.addWidget(self.company_button)
        actions.addWidget(self.save_button)
        actions.addWidget(self.pdf_button)
        actions.addWidget(self.copy_button)
        actions.addWidget(self.phone_edit)
        actions.addWidget(self.whatsapp_button)
        actions.addWidget(self.open_design_button)
        results_layout.addWidget(self.summary_label)
        results_layout.addLayout(self.cards_row)
        results_layout.addLayout(actions)
        results_layout.addWidget(self.monthly_chart)
        results_layout.addWidget(self.notes_label)
        results_layout.addWidget(self.glossary_button, alignment=Qt.AlignLeft)
        results_layout.addWidget(self.glossary_label)

        content = QWidget()
        layout = QVBoxLayout(content)
        layout.addWidget(header)
        layout.addWidget(sub)
        layout.addWidget(self.recent_box)
        layout.addWidget(self.step_bar)
        layout.addWidget(self.next_button, alignment=Qt.AlignLeft)
        self._grid = QGridLayout()
        self._grid.setSpacing(10)
        self._boxes = (where_box, bill_box, roof_box)
        self._narrow: bool | None = None
        self._relayout(narrow=False)
        layout.addLayout(self._grid)
        layout.addWidget(self.usd_notice)
        layout.addWidget(self.advanced_group)
        layout.addWidget(self.calc_button)
        layout.addWidget(self.status_label)
        layout.addWidget(self.results)
        layout.addStretch()
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        self._scroll = _wrap_scroll(content)
        outer.addWidget(self._scroll)
        self._step_targets = [where_box, bill_box, roof_box, self.results]
        self._stale = False

        for spin in (self.bill_kwh_spin, self.bill_amount_spin):
            spin.valueChanged.connect(self._on_bill_changed)
        self.bill_period_combo.currentIndexChanged.connect(self._on_bill_changed)
        self.price_spin.valueChanged.connect(self._on_bill_changed)
        for signal in (
            self.city_combo.currentTextChanged, self.bill_kwh_spin.valueChanged, self.price_spin.valueChanged,
            self.roof_spin.valueChanged, self.cost_spin.valueChanged, self.usd_spin.valueChanged,
            self.selfuse_spin.valueChanged, self.export_spin.valueChanged, self.bill_period_combo.currentIndexChanged,
            self.bill_amount_spin.valueChanged,
        ):
            signal.connect(self._inputs_changed)
        self._refresh_steps()

    _ASSUMPTION_SPINS = ("cost_spin", "usd_spin", "selfuse_spin", "export_spin")

    def _load_saved_assumptions(self) -> None:
        """Pone en el formulario los supuestos propios guardados (si hay) y empieza a guardar los cambios."""
        saved = self._state.load_quick_defaults()
        self._usd_updated: float | None = saved.get(USD_UPDATED_KEY)
        for name in self._ASSUMPTION_SPINS:
            if name in saved:
                getattr(self, name).setValue(saved[name])
        factory = QuickAssumptions()
        self._factory_values = {
            "cost_spin": factory.cost_per_wp_usd, "usd_spin": factory.usd_rate,
            "selfuse_spin": factory.self_consumption_ratio * 100, "export_spin": factory.export_price_fraction * 100,
        }
        for name in self._ASSUMPTION_SPINS:
            getattr(self, name).valueChanged.connect(self._save_assumptions)
        self._refresh_usd_notice()

    USD_STALE_DAYS = 30
    """Pasado este tiempo sin tocar el dólar guardado, se sugiere revisarlo."""

    def _save_assumptions(self, *_args) -> None:
        if self.sender() is self.usd_spin:
            self._usd_updated = time.time()
        values = {n: getattr(self, n).value() for n in self._ASSUMPTION_SPINS}
        if values == self._factory_values:
            to_save = None
        else:
            to_save = {**values, **({USD_UPDATED_KEY: self._usd_updated} if self._usd_updated else {})}
        try:
            self._state.save_quick_defaults(to_save)
        except OSError:
            pass  # sin permiso de escritura: los valores rigen en esta sesión pero no se recuerdan
        self._refresh_usd_notice()

    def usd_is_stale(self) -> bool:
        """El dólar es un valor propio (guardado) y hace más de `USD_STALE_DAYS` días que no se toca."""
        if not self._usd_updated or self.usd_spin.value() == self._factory_values["usd_spin"]:
            return False
        return (time.time() - self._usd_updated) > self.USD_STALE_DAYS * 86400

    def _refresh_usd_notice(self) -> None:
        stale = self.usd_is_stale()
        self.usd_notice.setVisible(stale)
        if stale:
            days = int((time.time() - self._usd_updated) // 86400)
            self.usd_notice_label.setText(
                f"Hace {days} días que no actualizás el dólar ($ {num(self.usd_spin.value())}). ¿Sigue vigente?"
            )

    def _review_usd(self) -> None:
        self.advanced_group.setChecked(True)
        self._go_to_step(1)
        self.usd_spin.setFocus()
        self.usd_spin.selectAll()

    def _confirm_usd(self) -> None:
        self._usd_updated = time.time()
        self._save_assumptions()
        self._say("Listo: el dólar queda como vigente.", ok=True)

    def reset_assumptions(self) -> None:
        for name, value in self._factory_values.items():
            spin = getattr(self, name)
            spin.blockSignals(True)
            spin.setValue(value)
            spin.blockSignals(False)
        self._usd_updated = None
        try:
            self._state.save_quick_defaults(None)
        except OSError:
            pass
        self._refresh_usd_notice()
        self._inputs_changed()
        self._say("Supuestos restablecidos a los valores de fábrica.", ok=True)

    def _say(self, text: str, ok: bool = False) -> None:
        """Mensaje de estado: verde si algo salió bien, naranja si es un aviso o un problema."""
        self.status_label.setStyleSheet(f"color: {'#2c7a4b' if ok else '#b45309'};")
        self.status_label.setText(text)

    # --- ventana angosta ------------------------------------------------------

    NARROW_WIDTH = 900
    """Por debajo de este ancho las secciones se apilan en una sola columna (sin barra horizontal)."""

    def _relayout(self, narrow: bool) -> None:
        if narrow == self._narrow:
            return
        self._narrow = narrow
        where_box, bill_box, roof_box = self._boxes
        for box in self._boxes:
            self._grid.removeWidget(box)
        if narrow:
            for row, box in enumerate((where_box, bill_box, roof_box)):
                self._grid.addWidget(box, row, 0)
            self._grid.setColumnStretch(1, 0)
        else:
            self._grid.addWidget(where_box, 0, 0)
            self._grid.addWidget(roof_box, 1, 0)
            self._grid.addWidget(bill_box, 0, 1, 2, 1)
            self._grid.setColumnStretch(1, 1)
        self._grid.setColumnStretch(0, 1)
        self.cards_row.setDirection(QBoxLayout.TopToBottom if narrow else QBoxLayout.LeftToRight)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._relayout(event.size().width() < self.NARROW_WIDTH)

    # --- formulario ---------------------------------------------------------

    def _toggle_advanced(self, on: bool) -> None:
        for i in range(self.advanced_group.layout().count()):
            widget = self.advanced_group.layout().itemAt(i).widget()
            if widget is not None:
                widget.setVisible(on)

    def _bill_days(self) -> int:
        return _BILL_PERIODS[self.bill_period_combo.currentText()]

    def _on_bill_changed(self, *_args) -> None:
        sender = self.sender()
        kwh, amount = self.bill_kwh_spin.value(), self.bill_amount_spin.value()
        if sender in (self.bill_kwh_spin, self.bill_amount_spin) and kwh > 0 and amount > 0:
            self.price_spin.blockSignals(True)
            self.price_spin.setValue(amount / kwh)
            self.price_spin.blockSignals(False)
        self._refresh_annual_label()
        self._inputs_changed()  # el precio puede haber cambiado con las señales bloqueadas

    def _refresh_annual_label(self) -> None:
        if self._pdf_bills:
            consumption = consumption_from_bills([b for _, b, _ in self._pdf_bills])
            months = len(consumption.analysis.measured_months)
            self.annual_label.setText(
                f"Con {len(self._pdf_bills)} factura{'s' if len(self._pdf_bills) != 1 else ''} ({months} de 12 meses): "
                f"consumo anual estimado {num(consumption.annual_kwh)} kWh ({num(consumption.annual_kwh / 12)} por mes)"
            )
        elif self.bill_kwh_spin.value() > 0:
            annual = annual_kwh_from_bill(self.bill_kwh_spin.value(), self._bill_days())
            self.annual_label.setText(f"Consumo anual estimado: {num(annual)} kWh ({num(annual / 12)} kWh por mes)")
        else:
            self.annual_label.setText("")

    # --- facturas en PDF (una o varias) ----------------------------------------------

    def _read_pdf(self) -> None:
        paths, _ = QFileDialog.getOpenFileNames(self, "Facturas eléctricas", "", "Facturas (*.pdf *.png *.jpg *.jpeg)")
        if paths:
            self.add_pdfs(paths)

    def dragEnterEvent(self, event) -> None:
        if any(_is_bill_file(u.toLocalFile()) for u in event.mimeData().urls()):
            event.acceptProposedAction()

    def dropEvent(self, event) -> None:
        paths = [u.toLocalFile() for u in event.mimeData().urls() if _is_bill_file(u.toLocalFile())]
        if paths:
            event.acceptProposedAction()
            self.add_pdfs(paths)

    def add_pdfs(self, paths: list[str]) -> int:
        """Lee cada PDF y suma a la lista las facturas con período y consumo detectados.
        Las dudosas entran marcadas para revisar; las ilegibles o repetidas se informan y no entran.
        Devuelve cuántas se agregaron."""
        added, problems = 0, []
        for path in paths:
            name = Path(path).name
            try:
                detected = detect_bill_in_file(path)
                bill = detected.to_bill()
            except Exception as exc:  # noqa: BLE001 - PDF dañado, escaneado o sin datos: se informa por archivo
                problems.append(f"{name}: {exc}")
                continue
            if any(b.period_start == bill.period_start and b.period_end == bill.period_end for _, b, _ in self._pdf_bills):
                problems.append(f"{name}: ya hay una factura de ese período")
                continue
            self._pdf_bills.append((name, bill, self._status_of(detected)))
            self._bill_notes[name] = self._notes_of(detected)
            added += 1
        self._pdf_bills.sort(key=lambda row: row[1].period_start)
        self._refresh_bills_table()
        self._say(
            " · ".join(p for p in (f"{added} factura(s) agregada(s)" if added else "", *problems) if p)
            or "No se agregó ninguna factura.",
            ok=bool(added) and not problems,
        )
        return added

    @staticmethod
    def _status_of(detected: DetectedBill) -> str:
        if detected.needs_review:
            doubtful = [k for k, v in detected.confidence.items() if v == "baja"]
            return "⚠ Revisar" + (f" ({', '.join(doubtful)})" if doubtful else "")
        return "✓ Leída"

    @staticmethod
    def _notes_of(detected: DetectedBill) -> str:
        """Qué se leyó y con cuánta seguridad, para mostrar al pasar el mouse sobre la fila."""
        lines = ["Doble clic en período, kWh o importe para corregirlos."]
        if detected.confidence:
            lines.append("Seguridad de lectura: " + ", ".join(f"{k}: {v}" for k, v in detected.confidence.items()))
        lines += detected.warnings
        return "\n".join(lines)

    def _on_bill_cell_edited(self, item: QTableWidgetItem) -> None:
        """Aplica la corrección del usuario a la factura de esa fila; si el texto no sirve, la deja como estaba."""
        row, column = item.row(), item.column()
        if not 0 <= row < len(self._pdf_bills) or column not in (1, 2, 3):
            return
        name, bill, _status = self._pdf_bills[row]
        text = item.text().strip()
        try:
            if column == 1:
                dates = re.findall(r"\d{1,2}[/.-]\d{1,2}[/.-]\d{2,4}", text)
                if len(dates) != 2:
                    raise ValueError("Escribí el período como 01/03/2024 – 31/03/2024")
                update = {"period_start": parse_date(dates[0]), "period_end": parse_date(dates[1])}
            elif column == 2:
                update = {"kwh": parse_number(text)}
            else:
                update = {"amount": parse_number(text.replace("$", "")) or None}
            corrected = ElectricBill.model_validate({**bill.model_dump(), **update})
        except (ValueError, TypeError) as exc:
            self._say(f"No se pudo aplicar el cambio: {describe_error(exc, FIELD_LABELS)}")
            self._refresh_bills_table()
            return
        self._pdf_bills[row] = (name, corrected, "✓ Corregida")
        self._pdf_bills.sort(key=lambda r: r[1].period_start)
        self._say("Dato corregido.", ok=True)
        self._refresh_bills_table()

    def _remove_selected_bill(self) -> None:
        row = self.bills_table.currentRow()
        if 0 <= row < len(self._pdf_bills):
            del self._pdf_bills[row]
            self._refresh_bills_table()

    def _refresh_bills_table(self) -> None:
        self.bills_table.blockSignals(True)
        self.bills_table.setRowCount(len(self._pdf_bills))
        for row, (name, bill, status) in enumerate(self._pdf_bills):
            cells = (
                name, f"{bill.period_start:%d/%m/%Y} – {bill.period_end:%d/%m/%Y}", num(bill.kwh),
                f"$ {num(bill.amount)}" if bill.amount else "—", status,
            )
            for column, text in enumerate(cells):
                cell = QTableWidgetItem(text)
                if column not in (1, 2, 3):
                    cell.setFlags(cell.flags() & ~Qt.ItemIsEditable)
                cell.setToolTip(self._bill_notes.get(name, ""))
                self.bills_table.setItem(row, column, cell)
        self.bills_table.blockSignals(False)
        has_bills = bool(self._pdf_bills)
        self.bills_table.setVisible(has_bills)
        self.remove_bill_button.setVisible(has_bills)
        for row in self._manual_rows:
            self._bill_form.setRowVisible(row, not has_bills)  # con PDFs cargados, el formulario manual sobra
        if has_bills:
            consumption = consumption_from_bills([b for _, b, _ in self._pdf_bills])
            if consumption.price_per_kwh:
                self.price_spin.setValue(consumption.price_per_kwh)
        self._refresh_annual_label()
        self._inputs_changed()

    # --- pasos y guía ---------------------------------------------------------------

    def _missing_message(self) -> str | None:
        """Qué falta para poder calcular, en palabras simples (`None` si ya se puede)."""
        if self._site() is None:
            return "Elegí una ciudad de la lista."
        if not self._pdf_bills and self.bill_kwh_spin.value() <= 0:
            return "Cargá los kWh de tu factura o agregá facturas en PDF."
        if self.price_spin.value() <= 0:
            return "Falta el precio del kWh: ingresá el importe de la factura o el precio directamente."
        return None

    def step_states(self) -> list[str]:
        where_ok = self._site() is not None
        bill_ok = bool(self._pdf_bills or self.bill_kwh_spin.value() > 0) and self.price_spin.value() > 0
        states = [DONE if where_ok else TODO, DONE if bill_ok else TODO, DONE if where_ok and bill_ok else TODO]
        if self._quote is not None:
            states.append(STALE if self._stale else DONE)
        else:
            states.append(TODO)
        for index, state in enumerate(states):
            if state == TODO:
                states[index] = CURRENT
                break
        return states

    def _refresh_steps(self) -> None:
        self.step_bar.set_states(self.step_states())
        missing = self._missing_message()
        if missing:
            hint = f"Falta: {missing}"
        elif self._quote is not None and self._stale:
            hint = "Cambiaste datos: tocá «Ver mi propuesta» para actualizar los números."
        elif self._quote is not None:
            hint = "Propuesta lista: elegí una opción y generá el PDF para tu cliente o guardala como proyecto."
        else:
            hint = "Todo listo: tocá «Ver mi propuesta». El techo es opcional."
        self.step_bar.set_hint(hint)
        self.next_button.setText(self._next_label())
        self.next_button.setVisible(not (self._quote is not None and not self._stale))

    def _next_label(self) -> str:
        if self._site() is None:
            return "Siguiente: elegir la ciudad ›"
        if not self._pdf_bills and self.bill_kwh_spin.value() <= 0:
            return "Siguiente: cargar la factura ›"
        if self.price_spin.value() <= 0:
            return "Siguiente: completar el precio del kWh ›"
        return "Ver mi propuesta ›" if self._quote is None else "Actualizar propuesta ›"

    def go_next(self) -> None:
        """Lleva al próximo paso pendiente (y le da el foco); si ya está todo, calcula."""
        if self._site() is None:
            self._go_to_step(0)
            self.city_combo.setFocus()
        elif not self._pdf_bills and self.bill_kwh_spin.value() <= 0:
            self._go_to_step(1)
            self.bill_kwh_spin.setFocus()
        elif self.price_spin.value() <= 0:
            self._go_to_step(1)
            self.bill_amount_spin.setFocus()
        else:
            self.calculate()

    def _inputs_changed(self, *_args) -> None:
        if self._quote is not None:
            self._stale = True
        self._refresh_steps()

    def _go_to_step(self, index: int) -> None:
        target = self._step_targets[index]
        if target.isVisibleTo(self):
            self._scroll.ensureWidgetVisible(target)

    # --- cálculo --------------------------------------------------------------

    def _assumptions(self) -> QuickAssumptions:
        return QuickAssumptions(
            cost_per_wp_usd=self.cost_spin.value(), usd_rate=self.usd_spin.value(),
            self_consumption_ratio=self.selfuse_spin.value() / 100, export_price_fraction=self.export_spin.value() / 100,
        )

    def _site(self) -> Site | None:
        city = find_city(self.city_combo.currentText())
        return city.to_site() if city else None

    def calculate(self) -> None:
        site = self._site()
        missing = self._missing_message()
        if missing or site is None:
            self._say(missing or "")
            return
        self._say("")
        weather = self._state.cached_weather(site)
        if weather is not None:
            self._finish(weather, "")
            return
        self.calc_button.setEnabled(False)
        self.calc_button.setText("Buscando datos del sol de tu zona…")
        thread = _WeatherThread(site)
        thread.ready.connect(self._on_weather_ready)
        background.start(thread)

    def _on_weather_ready(self, requested: Site, weather: WeatherSeries, error: str) -> None:
        self.calc_button.setEnabled(True)
        self.calc_button.setText("Ver mi propuesta")
        current = self._site()
        if current is not None and climate_key(current) != climate_key(requested):
            # Se cambió la ciudad mientras se bajaba el clima de la anterior: se guarda y se pide el de la nueva.
            self._state.remember_weather(weather)
            self.calculate()
            return
        self._finish(weather, error)

    def _finish(self, weather: WeatherSeries, error: str) -> None:
        self._state.remember_weather(weather)
        bill_warnings: list[str] = []
        internal: list[str] = []  # avisos para el vendedor: no van al PDF del cliente
        monthly_kwh: list[float] | None = None
        if self._pdf_bills:
            consumption = consumption_from_bills([b for _, b, _ in self._pdf_bills])
            annual_kwh, bill_warnings, monthly_kwh = consumption.annual_kwh, consumption.warnings, consumption.monthly_kwh
            internal += [f"{n}: revisá los datos leídos." for n, _, st in self._pdf_bills if st.startswith("⚠")]
        else:
            annual_kwh = annual_kwh_from_bill(self.bill_kwh_spin.value(), self._bill_days())
        try:
            quote = build_quick_quote(
                weather,
                annual_kwh,
                self.price_spin.value(),
                roof_area_m2=self.roof_spin.value() or None,
                assumptions=self._assumptions(),
                monthly_consumption_kwh=monthly_kwh,
            )
        except ValueError as exc:
            self._say(str(exc))
            return
        quote.warnings[:0] = bill_warnings
        quote.internal_warnings[:0] = internal
        if error:
            quote.warnings.insert(0, f"No se pudo descargar el clima de PVGIS ({error}).")
        self._show(quote)

    # --- resultado ---------------------------------------------------------------

    def quote(self) -> QuickQuote | None:
        return self._quote

    def _up_to_date(self) -> bool:
        """Antes de mandar, imprimir o guardar: si se tocó algún dato después de calcular, recalcula con la misma opción
        elegida (si no, la ciudad o el cliente nuevos saldrían con los números viejos). False si todavía no se puede."""
        if not self._stale:
            return True
        chosen = self._chosen
        self.calculate()
        if self._stale:  # falta un dato, o hay que bajar el clima de la ciudad nueva
            if self._missing_message() is None:
                self._say("Actualizando la propuesta con los datos nuevos: probá de nuevo en un momento.")
            return False
        if self._quote is not None and chosen < len(self._quote.offers):
            self._choice_group.buttons()[chosen].setChecked(True)
            self._choose(chosen)
        return True

    def _snapshot(self) -> tuple:
        """Lo que se guarda con el proyecto (para saber si la propuesta en pantalla ya está guardada)."""
        return self._wizard_inputs(), self.client_edit.text().strip(), [bill for _, bill, _ in self._pdf_bills]

    def has_unsaved_proposal(self) -> bool:
        return self._quote is not None and self._snapshot() != self._saved_snapshot

    def _show(self, quote: QuickQuote) -> None:
        self._quote = quote
        self._stale = False
        # Recalcular no desvincula el proyecto ya guardado: el próximo «Guardar» lo actualiza en vez de duplicarlo.
        self.open_design_button.setVisible(self._saved_project is not None)
        resume, self._resume = self._resume, None
        rec = quote.recommended
        self._chosen = quote.offers.index(rec)
        if resume is not None:
            self._saved_project, self._saved_client_id, chosen = resume
            self.open_design_button.setVisible(True)
            if 0 <= chosen < len(quote.offers):
                self._chosen = chosen
            self._saved_snapshot = self._snapshot()
        self.summary_label.setText(
            f"Con {rec.n_panels} paneles ({num(rec.array_kwp, 1)} kWp) generás cerca del {num(rec.coverage * 100)} % "
            f"de lo que consumís y ahorrás alrededor de $ {num(rec.monthly_saving_ars)} por mes."
        )
        while self.cards_row.count():
            item = self.cards_row.takeAt(0)
            if item.widget() is not None:
                item.widget().deleteLater()
        self._choice_group = QButtonGroup(self)
        for index, offer in enumerate(quote.offers):
            card, choose = self._offer_card(offer)
            choose.setChecked(index == self._chosen)
            choose.clicked.connect(lambda _checked=False, i=index: self._choose(i))
            self._choice_group.addButton(choose)
            self.cards_row.addWidget(card, 1)
        a = quote.assumptions
        notes = [
            (
                f"Estimación con paneles de {num(a.panel_wp)} Wp, US$ {num(a.cost_per_wp_usd, 2)} por Wp, dólar a "
                f"$ {num(a.usd_rate)} y {num(a.self_consumption_ratio * 100)} % de tu consumo en horas de sol, en valores de hoy. "
                "El diseño final se afina en la pestaña Diseño."
            )
        ]
        if quote.seasonal:
            notes.append("Se usó cómo varía tu consumo de mes a mes, según tus facturas.")
        notes += [f"⚠ {w}" for w in quote.warnings]
        notes += [f"⚠ (solo para vos, no va al PDF) {w}" for w in quote.internal_warnings]
        self.notes_label.setText("\n".join(notes))
        self.results.setVisible(True)
        self._refresh_monthly_chart()
        self._refresh_steps()
        self.quote_ready.emit(quote)

    def _choose(self, index: int) -> None:
        self._chosen = index
        self._refresh_monthly_chart()

    def _refresh_monthly_chart(self) -> None:
        offer, quote = self.chosen_offer(), self._quote
        if offer is None or quote is None or not offer.monthly_production_kwh:
            self.monthly_chart.set_svg(None)
            return
        self.monthly_chart.set_svg(
            line_chart_svg(
                MONTH_LABELS,
                [("Tu consumo", quote.monthly_consumption_kwh), (f"Generación: {offer.name}", offer.monthly_production_kwh)],
                title="Tu consumo y lo que generan los paneles, mes a mes", unit="kWh",
            )
        )

    def summary_text(self) -> str | None:
        """Resumen corto de la opción elegida, listo para mandar por WhatsApp o mail."""
        if not self._up_to_date():
            return None
        offer, quote, site = self.chosen_offer(), self._quote, self._site()
        if offer is None or quote is None:
            return None
        client = self.client_edit.text().strip()
        lines = [f"Propuesta solar{f' para {client}' if client else ''}" + (f" — {site.name}" if site else "")]
        lines += [
            f"• Instalación: {offer.n_panels} paneles ({num(offer.array_kwp, 1)} kWp), unos {num(offer.area_m2)} m² de techo",
            f"• Cubre cerca del {num(offer.coverage * 100)} % de lo que consumís",
            f"• Ahorro estimado: $ {num(offer.monthly_saving_ars)} por mes",
            f"• Inversión estimada: US$ {num(offer.capex_usd)} ($ {num(offer.capex_ars)})",
        ]
        if offer.payback_years:
            lines.append(f"• Se paga en unos {num(offer.payback_years, 1)} años")
        lines.append("Estimación orientativa; el diseño final puede variar.")
        return "\n".join(lines)

    @staticmethod
    def normalize_phone(raw: str) -> str:
        """Número en el formato de WhatsApp para Argentina (54 9 + área + número), o "" si no sirve."""
        digits = re.sub(r"\D", "", raw)
        digits = digits.removeprefix("00")
        digits = digits.removeprefix("54")
        digits = digits.removeprefix("9") if digits.startswith("9") and len(digits) == 11 else digits
        digits = digits.lstrip("0")
        if len(digits) != 10:  # área (2-4 dígitos) + número, 10 en total
            return ""
        return "549" + digits

    def whatsapp_url(self) -> QUrl | None:
        text = self.summary_text()
        if text is None:
            return None
        phone = self.normalize_phone(self.phone_edit.text())
        return QUrl(f"https://wa.me/{phone}?text={quote_plus(text)}")

    def send_whatsapp(self) -> None:
        if self.phone_edit.text().strip() and not self.normalize_phone(self.phone_edit.text()):
            self._say("El teléfono no parece válido: escribilo con código de área y sin el 15 (10 dígitos).")
            return
        url = self.whatsapp_url()
        if url is None:
            self._say_not_ready()
            return
        if QDesktopServices.openUrl(url):
            self._say("Se abrió WhatsApp con el resumen: revisalo y mandalo.", ok=True)
        else:
            self._say("No se pudo abrir WhatsApp. Usá «Copiar resumen» y pegalo en el chat.")

    def _say_not_ready(self) -> None:
        if self._quote is None:  # si no, `_up_to_date` ya explicó qué falta
            self._say("Primero calculá la propuesta.")

    def copy_summary(self) -> None:
        text = self.summary_text()
        if text is None:
            self._say_not_ready()
            return
        QGuiApplication.clipboard().setText(text)
        self._say("Resumen copiado: pegalo en WhatsApp o en un mail.", ok=True)

    def chosen_offer(self) -> QuickOffer | None:
        return self._quote.offers[self._chosen] if self._quote else None

    @staticmethod
    def _offer_card(offer: QuickOffer) -> tuple[QFrame, QPushButton]:
        card = QFrame()
        card.setObjectName("prelimCard")
        box = QVBoxLayout(card)
        box.setContentsMargins(14, 10, 14, 10)
        title = QLabel(("★ " if offer.recommended else "") + offer.name)
        title.setObjectName("prelimCardCaption")
        value = QLabel(offer.headline)
        value.setObjectName("prelimCardValue")
        value.setProperty("accent", offer.recommended)
        value.setWordWrap(True)
        payback = f"{num(offer.payback_years, 1)} años" if offer.payback_years is not None else "más de 25 años"
        detail = QLabel(
            f"Genera {num(offer.coverage * 100)} % de tu consumo\n"
            f"Ahorrás ≈ $ {num(offer.monthly_saving_ars)} por mes\n"
            f"Inversión ≈ US$ {num(offer.capex_usd)} ($ {num(offer.capex_ars)})\n"
            f"Se paga en {payback}\n"
            f"Ocupa ≈ {num(offer.area_m2)} m² de techo"
            + ("\n⚠ Limitada por el techo" if offer.limited_by_roof else "")
        )
        detail.setObjectName("prelimCardDetail")
        detail.setWordWrap(True)
        choose = QPushButton("Elegir esta opción")
        choose.setCheckable(True)
        choose.setAutoExclusive(True)
        for widget in (title, value, detail, choose):
            box.addWidget(widget)
        box.setAlignment(Qt.AlignTop)
        return card, choose

    # --- guardar como proyecto ----------------------------------------------------

    def save_as_project(self) -> tuple[Project, object] | None:
        """Crea (o actualiza, si ya se guardó esta cotización) el proyecto con la
        opción elegida, y lo deja listo para abrir en la pestaña Diseño."""
        if not self._up_to_date():
            return None
        offer, quote, site = self.chosen_offer(), self._quote, self._site()
        if offer is None or quote is None or site is None:
            return None
        client_name = self.client_edit.text().strip()
        client_id = self._state.repository.client_named(client_name).id if client_name else None
        previous = self._saved_project
        project = Project(
            name=f"{client_name or site.name} — {num(offer.array_kwp, 1)} kWp",
            client_name=client_name or None,
            installation_type=InstallationType.RESIDENTIAL,
            site=site,
            annual_consumption_kwh=round(quote.annual_consumption_kwh),
            consumption_bills=[bill for _, bill, _ in self._pdf_bills],  # con las correcciones del usuario
            notes=(
                f"Creado con el asistente rápido: opción «{offer.name}», {offer.n_panels} paneles de "
                f"{num(quote.assumptions.panel_wp)} Wp, inversión estimada US$ {num(offer.capex_usd)}."
            ),
            design_inputs={
                "prelim_consumption_spin": round(quote.annual_consumption_kwh),
                "prelim_coverage_spin": offer.target_coverage,
                "coverage_spin": offer.target_coverage,
                "rec_target_kwp_spin": round(offer.array_kwp, 2),
                QUICK_INPUTS_KEY: self._wizard_inputs(),
            },
            **({"id": previous.id} if previous is not None else {}),
        )
        try:
            self._state.repository.save_project(project, client_id)
        except Exception as exc:  # noqa: BLE001 - base bloqueada o sin permisos: se informa y no se pierde la cotización
            QMessageBox.critical(self, "No se pudo guardar el proyecto", str(exc))
            return None
        self._saved_project, self._saved_client_id = project, client_id
        self._saved_snapshot = self._snapshot()
        self.open_design_button.setVisible(True)
        self._say(f"Proyecto «{project.name}» guardado. Lo ves en la pestaña Proyectos.", ok=True)
        self.refresh_recent()
        self.project_created.emit(project, client_id)
        return project, client_id

    def _wizard_inputs(self) -> dict:
        """Lo que se cargó en el asistente, para poder retomarlo después desde el tablero."""
        return {
            "city": self.city_combo.currentText(),
            "kwh": self.bill_kwh_spin.value(),
            "period": self.bill_period_combo.currentText(),
            "amount": self.bill_amount_spin.value(),
            "price": self.price_spin.value(),
            "roof_m2": self.roof_spin.value(),
            "cost_per_wp_usd": self.cost_spin.value(),
            "usd_rate": self.usd_spin.value(),
            "self_consumption_pct": self.selfuse_spin.value(),
            "export_pct": self.export_spin.value(),
            "chosen": self._chosen,
        }

    RECENT_LIMIT = 8

    def refresh_recent(self) -> None:
        """Lista las últimas propuestas hechas con el asistente (las más nuevas primero)."""
        try:
            records = self._state.repository.list_projects()
        except Exception:  # noqa: BLE001 - base no disponible: simplemente no se ofrece la lista
            records = []
        resumable = [r for r in records if self.can_resume(r.project)]
        resumable.sort(key=lambda r: r.updated_at, reverse=True)
        self.recent_combo.clear()
        for record in resumable[: self.RECENT_LIMIT]:
            when = record.updated_at.strftime("%d/%m/%Y")
            self.recent_combo.addItem(f"{record.project.name} ({when})", (record.project.id, record.client_id))
        self.recent_box.setVisible(self.recent_combo.count() > 0)

    def _resume_recent(self) -> None:
        data = self.recent_combo.currentData()
        if not data:
            return
        project_id, client_id = data
        try:
            record = self._state.repository.get_project(project_id)
        except KeyError:
            self._say("Esa propuesta ya no existe.")
            self.refresh_recent()
            return
        self.load_project(record.project, client_id)

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self.refresh_recent()

    @staticmethod
    def can_resume(project: Project) -> bool:
        return QUICK_INPUTS_KEY in project.design_inputs

    def load_project(self, project: Project, client_id) -> bool:
        """Vuelve a cargar en el asistente un proyecto creado con él (ciudad, facturas, techo y supuestos)
        y recalcula la propuesta. Devuelve `False` si el proyecto no viene del asistente."""
        data = project.design_inputs.get(QUICK_INPUTS_KEY)
        if not isinstance(data, dict):
            return False
        widgets = (
            self.city_combo, self.bill_kwh_spin, self.bill_period_combo, self.bill_amount_spin, self.price_spin,
            self.roof_spin, self.cost_spin, self.usd_spin, self.selfuse_spin, self.export_spin,
        )
        for widget in widgets:
            widget.blockSignals(True)
        try:
            self.city_combo.setCurrentText(str(data.get("city", self.city_combo.currentText())))
            self.bill_kwh_spin.setValue(float(data.get("kwh", 0)))
            self.bill_period_combo.setCurrentText(str(data.get("period", "Mensual")))
            self.bill_amount_spin.setValue(float(data.get("amount", 0)))
            self.price_spin.setValue(float(data.get("price", 0)))
            self.roof_spin.setValue(float(data.get("roof_m2", 0)))
            self.cost_spin.setValue(float(data.get("cost_per_wp_usd", self.cost_spin.value())))
            self.usd_spin.setValue(float(data.get("usd_rate", self.usd_spin.value())))
            self.selfuse_spin.setValue(float(data.get("self_consumption_pct", self.selfuse_spin.value())))
            self.export_spin.setValue(float(data.get("export_pct", self.export_spin.value())))
        finally:
            for widget in widgets:
                widget.blockSignals(False)
        self.client_edit.setText(project.client_name or "")
        self._pdf_bills = [
            (f"Factura {b.period_start:%m/%Y}", b, "✓ Del proyecto") for b in project.consumption_bills
        ]
        self._bill_notes = {}
        self._refresh_bills_table()
        self._quote = None
        self._resume = (project, client_id, int(data.get("chosen", -1)))
        self._refresh_steps()
        self.calculate()
        return True

    def _open_in_design(self) -> None:
        if self._saved_project is not None:
            self.open_requested.emit(self._saved_project, self._saved_client_id)

    # --- propuesta en PDF ------------------------------------------------------------

    def _company(self) -> CompanyProfile:
        company = self._state.load_company()
        if not company.logo_data_uri:
            company.logo_data_uri = logo_data_uri()
        return company

    def _edit_company(self) -> None:
        dialog = CompanyDialog(self._state.load_company(), self)
        if dialog.exec() and dialog.company is not None:
            try:
                self._state.save_company(dialog.company)
            except OSError as exc:
                QMessageBox.critical(self, "No se pudieron guardar los datos", str(exc))

    def build_proposal_html(self) -> str | None:
        if not self._up_to_date():
            return None
        offer, quote, site = self.chosen_offer(), self._quote, self._site()
        if offer is None or quote is None or site is None:
            return None
        return generate_quick_proposal_html(
            QuickProposalData(
                company=self._company(), quote=quote, offer=offer, client_name=self.client_edit.text().strip(),
                site_name=site.name,
            )
        )

    def _export_pdf(self) -> None:
        html = self.build_proposal_html()
        if html is None:
            return
        stem = (self.client_edit.text().strip() or "cliente").replace(" ", "_")
        path, _ = QFileDialog.getSaveFileName(self, "Propuesta en PDF", f"propuesta_{stem}.pdf", "PDF (*.pdf)")
        if path:
            self.export_pdf_to(html, Path(path))

    def export_pdf_to(self, html: str, path: Path) -> bool:
        """Imprime `html` a PDF con el motor web de Qt. El resultado llega de forma
        asíncrona por `pdf_finished(ruta, ok)`; False si el motor no está disponible."""
        try:
            from PySide6.QtWebEngineCore import QWebEnginePage
        except ImportError:
            QMessageBox.information(
                self, "PDF no disponible",
                "Esta instalación no incluye el motor web de Qt, y sin él no se puede generar el PDF.",
            )
            return False
        page = QWebEnginePage(self)
        self._pdf_page = page
        page.loadFinished.connect(lambda ok: page.printToPdf(str(path)) if ok else self._pdf_done(str(path), False))
        page.pdfPrintingFinished.connect(self._pdf_done)
        page.setHtml(html, QUrl("about:blank"))
        self._say("Generando el PDF…")
        return True

    def _pdf_done(self, file_path: str, ok: bool) -> None:
        self._pdf_page = None
        self._say(f"PDF guardado en {file_path}" if ok else f"No se pudo generar el PDF en {file_path}", ok=ok)
        if ok:
            QDesktopServices.openUrl(QUrl.fromLocalFile(file_path))
        self.pdf_finished.emit(file_path, ok)
