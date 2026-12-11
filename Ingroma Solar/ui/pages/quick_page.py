"""Asistente rápido: de la factura a una propuesta en menos de dos minutos,
pensado para vendedores y clientes finales. Pide cuatro datos (ciudad,
factura, techo y, si se quiere, ajustar supuestos) y muestra tres propuestas
en lenguaje común. Usa el motor `engine.quick`; el diseño detallado queda en
la pestaña Diseño (modo experto)."""

from __future__ import annotations

from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from engine.climate.weather import WeatherSeries, load_pvgis_tmy
from engine.consumption.bill_extract import detect_bill_in_pdf
from engine.formatting import num
from engine.models.site import Site
from engine.quick import (
    ARGENTINE_CITIES,
    QuickAssumptions,
    QuickOffer,
    QuickQuote,
    annual_kwh_from_bill,
    build_quick_quote,
    find_city,
)
from ui.pages.design_page import _synthetic_clearsky_weather
from ui.pages.design_steps.common import _wrap_scroll
from ui.state import AppState
from ui.widgets.spinboxes import NoScrollDoubleSpinBox

_BILL_PERIODS = {"Mensual": 30, "Bimestral": 61, "Trimestral": 91}
_RUNNING: set[QThread] = set()
"""Descargas en curso: se mantienen vivas hasta terminar aunque se cierre la ventana."""


class _WeatherThread(QThread):
    """Baja el clima de PVGIS sin congelar la pantalla; si falla, entrega una estimación de cielo despejado."""

    ready = Signal(object, str)

    def __init__(self, site: Site, parent=None):
        super().__init__(parent)
        self._site = site

    def run(self) -> None:
        try:
            self.ready.emit(load_pvgis_tmy(self._site), "")
        except Exception as exc:  # noqa: BLE001 - red, timeout o HTTP: se informa y se sigue con la estimación
            self.ready.emit(_synthetic_clearsky_weather(self._site), str(exc))


def _step_box(number: int, title: str, hint: str) -> tuple[QGroupBox, QFormLayout]:
    box = QGroupBox(f"{number}. {title}")
    form = QFormLayout(box)
    hint_label = QLabel(hint)
    hint_label.setObjectName("fieldHint")
    hint_label.setWordWrap(True)
    form.addRow(hint_label)
    return box, form


class QuickPage(QWidget):
    quote_ready = Signal(object)

    def __init__(self, state: AppState, parent=None):
        super().__init__(parent)
        self._state = state
        self._quote: QuickQuote | None = None

        header = QLabel("Asistente rápido")
        header.setObjectName("pageHeader")
        sub = QLabel("Contanos tres datos y te armamos la propuesta. Después podés afinarla en la pestaña Diseño.")
        sub.setObjectName("pageSubheader")
        sub.setWordWrap(True)

        # 1. Dónde
        where_box, where = _step_box(1, "¿Dónde está la instalación?", "Elegí la ciudad más cercana: de ahí sale el sol que recibe.")
        self.city_combo = QComboBox()
        self.city_combo.setEditable(True)
        self.city_combo.addItems([c.label for c in ARGENTINE_CITIES])
        self.city_combo.setCurrentText("Buenos Aires, CABA")
        self.city_combo.setMinimumWidth(260)
        where.addRow("Ciudad", self.city_combo)

        # 2. Consumo
        bill_box, bill = _step_box(
            2, "¿Cuánto consume?", "Copiá los datos de una factura reciente, o dejá que la leamos del PDF."
        )
        self.bill_kwh_spin = NoScrollDoubleSpinBox()
        self.bill_kwh_spin.setRange(0, 1_000_000)
        self.bill_kwh_spin.setDecimals(0)
        self.bill_kwh_spin.setSuffix(" kWh")
        self.bill_period_combo = QComboBox()
        self.bill_period_combo.addItems(list(_BILL_PERIODS))
        self.bill_amount_spin = NoScrollDoubleSpinBox()
        self.bill_amount_spin.setRange(0, 1_000_000_000)
        self.bill_amount_spin.setDecimals(0)
        self.bill_amount_spin.setPrefix("$ ")
        self.bill_amount_spin.setSpecialValueText("(opcional)")
        self.price_spin = NoScrollDoubleSpinBox()
        self.price_spin.setRange(0, 100_000)
        self.price_spin.setDecimals(2)
        self.price_spin.setPrefix("$ ")
        self.price_spin.setSuffix(" por kWh")
        self.price_spin.setToolTip(
            "Se calcula como importe ÷ kWh de la factura e incluye cargos fijos e impuestos, "
            "así que puede dar algo más alto que el precio real de la energía. Podés corregirlo."
        )
        self.read_pdf_button = QPushButton("Leer factura PDF…")
        self.read_pdf_button.clicked.connect(self._read_pdf)
        self.annual_label = QLabel("")
        self.annual_label.setObjectName("fieldHint")
        bill.addRow("Consumo de la factura", self.bill_kwh_spin)
        bill.addRow("La factura cubre", self.bill_period_combo)
        bill.addRow("Importe total", self.bill_amount_spin)
        bill.addRow("Precio del kWh", self.price_spin)
        bill.addRow(self.read_pdf_button)
        bill.addRow(self.annual_label)

        # 3. Techo
        roof_box, roof = _step_box(
            3, "¿Cuánto techo hay disponible?", "Si no lo sabés, dejalo en «No sé»: calculamos sin límite de superficie."
        )
        self.roof_spin = NoScrollDoubleSpinBox()
        self.roof_spin.setRange(0, 100_000)
        self.roof_spin.setDecimals(0)
        self.roof_spin.setSuffix(" m²")
        self.roof_spin.setSpecialValueText("No sé")
        roof.addRow("Superficie libre", self.roof_spin)

        # Supuestos avanzados (plegados)
        defaults = QuickAssumptions()
        self.advanced_group = QGroupBox("Supuestos (avanzado)")
        self.advanced_group.setCheckable(True)
        self.advanced_group.setChecked(False)
        adv = QFormLayout(self.advanced_group)
        self.cost_spin = NoScrollDoubleSpinBox()
        self.cost_spin.setRange(0.1, 10)
        self.cost_spin.setDecimals(2)
        self.cost_spin.setValue(defaults.cost_per_wp_usd)
        self.cost_spin.setSuffix(" US$/Wp")
        self.usd_spin = NoScrollDoubleSpinBox()
        self.usd_spin.setRange(1, 1_000_000)
        self.usd_spin.setDecimals(0)
        self.usd_spin.setValue(defaults.usd_rate)
        self.usd_spin.setSuffix(" $ por US$")
        self.selfuse_spin = NoScrollDoubleSpinBox()
        self.selfuse_spin.setRange(10, 100)
        self.selfuse_spin.setDecimals(0)
        self.selfuse_spin.setValue(defaults.self_consumption_ratio * 100)
        self.selfuse_spin.setSuffix(" %")
        self.selfuse_spin.setToolTip("Parte de tu consumo que ocurre mientras hay sol. Lo que sobra se inyecta a la red.")
        self.export_spin = NoScrollDoubleSpinBox()
        self.export_spin.setRange(0, 100)
        self.export_spin.setDecimals(0)
        self.export_spin.setValue(defaults.export_price_fraction * 100)
        self.export_spin.setSuffix(" %")
        self.export_spin.setToolTip("Lo que paga la distribuidora por la energía que inyectás, como % del precio de compra.")
        adv.addRow("Costo llave en mano", self.cost_spin)
        adv.addRow("Dólar", self.usd_spin)
        adv.addRow("Consumo en horas de sol", self.selfuse_spin)
        adv.addRow("Pago por energía inyectada", self.export_spin)
        self.advanced_group.toggled.connect(self._toggle_advanced)
        self._toggle_advanced(False)

        self.calc_button = QPushButton("Ver mi propuesta")
        self.calc_button.setObjectName("primaryButton")
        self.calc_button.setMinimumHeight(40)
        self.calc_button.clicked.connect(self.calculate)

        self.status_label = QLabel("")
        self.status_label.setWordWrap(True)
        self.status_label.setStyleSheet("color: #b45309;")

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
        self.notes_label = QLabel("")
        self.notes_label.setObjectName("fieldHint")
        self.notes_label.setWordWrap(True)
        results_layout.addWidget(self.summary_label)
        results_layout.addLayout(self.cards_row)
        results_layout.addWidget(self.notes_label)

        content = QWidget()
        layout = QVBoxLayout(content)
        layout.addWidget(header)
        layout.addWidget(sub)
        grid = QGridLayout()
        grid.setSpacing(10)
        grid.addWidget(where_box, 0, 0)
        grid.addWidget(roof_box, 1, 0)
        grid.addWidget(bill_box, 0, 1, 2, 1)
        grid.setColumnStretch(0, 1)
        grid.setColumnStretch(1, 1)
        layout.addLayout(grid)
        layout.addWidget(self.advanced_group)
        layout.addWidget(self.calc_button)
        layout.addWidget(self.status_label)
        layout.addWidget(self.results)
        layout.addStretch()
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(_wrap_scroll(content))

        for spin in (self.bill_kwh_spin, self.bill_amount_spin):
            spin.valueChanged.connect(self._on_bill_changed)
        self.bill_period_combo.currentIndexChanged.connect(self._on_bill_changed)
        self.price_spin.valueChanged.connect(self._on_bill_changed)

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
        if kwh > 0:
            annual = annual_kwh_from_bill(kwh, self._bill_days())
            self.annual_label.setText(f"Consumo anual estimado: {num(annual)} kWh ({num(annual / 12)} kWh por mes)")
        else:
            self.annual_label.setText("")

    def _read_pdf(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Factura eléctrica", "", "Factura en PDF (*.pdf)")
        if path:
            self.load_detected_pdf(path)

    def load_detected_pdf(self, path: str) -> None:
        """Completa el formulario con lo que el detector encuentra en el PDF; el usuario revisa antes de calcular."""
        try:
            detected = detect_bill_in_pdf(path)
        except Exception as exc:  # noqa: BLE001 - PDF dañado o librería ausente: se informa
            QMessageBox.warning(self, "No se pudo leer la factura", str(exc))
            return
        if detected.kwh is not None:
            self.bill_kwh_spin.setValue(detected.kwh)
        if detected.period_start and detected.period_end:
            days = (detected.period_end - detected.period_start).days + 1
            nearest = min(_BILL_PERIODS, key=lambda k: abs(_BILL_PERIODS[k] - days))
            self.bill_period_combo.setCurrentText(nearest)
        if detected.amount:
            self.bill_amount_spin.setValue(detected.amount)
        found = [v for v in (detected.distributor, detected.tariff) if v]
        notes = list(detected.warnings)
        if not detected.has_core_data:
            notes.append("Completá a mano lo que falta.")
        elif detected.needs_review:
            notes.append("Revisá que los valores coincidan con la factura.")
        self.status_label.setText(" · ".join(found + notes) if notes or found else "Factura leída.")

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
        if site is None:
            self.status_label.setText("Elegí una ciudad de la lista.")
            return
        if self.bill_kwh_spin.value() <= 0:
            self.status_label.setText("Ingresá los kWh de la factura (o leé el PDF).")
            return
        if self.price_spin.value() <= 0:
            self.status_label.setText("Ingresá el importe de la factura o el precio del kWh.")
            return
        self.status_label.setText("")
        weather = self._state.cached_weather(site)
        if weather is not None:
            self._finish(weather, "")
            return
        self.calc_button.setEnabled(False)
        self.calc_button.setText("Buscando datos del sol de tu zona…")
        thread = _WeatherThread(site)
        thread.ready.connect(self._finish)
        thread.finished.connect(lambda t=thread: _RUNNING.discard(t))
        _RUNNING.add(thread)
        thread.start()

    def _finish(self, weather: WeatherSeries, error: str) -> None:
        self.calc_button.setEnabled(True)
        self.calc_button.setText("Ver mi propuesta")
        self._state.remember_weather(weather)
        try:
            quote = build_quick_quote(
                weather,
                annual_kwh_from_bill(self.bill_kwh_spin.value(), self._bill_days()),
                self.price_spin.value(),
                roof_area_m2=self.roof_spin.value() or None,
                assumptions=self._assumptions(),
            )
        except ValueError as exc:
            self.status_label.setText(str(exc))
            return
        if error:
            quote.warnings.insert(0, f"No se pudo descargar el clima de PVGIS ({error}).")
        self._show(quote)

    # --- resultado ---------------------------------------------------------------

    def quote(self) -> QuickQuote | None:
        return self._quote

    def _show(self, quote: QuickQuote) -> None:
        self._quote = quote
        rec = quote.recommended
        self.summary_label.setText(
            f"Con {rec.n_panels} paneles ({num(rec.array_kwp, 1)} kWp) generás cerca del {num(rec.coverage * 100)} % "
            f"de lo que consumís y ahorrás alrededor de $ {num(rec.monthly_saving_ars)} por mes."
        )
        while self.cards_row.count():
            item = self.cards_row.takeAt(0)
            if item.widget() is not None:
                item.widget().deleteLater()
        for offer in quote.offers:
            self.cards_row.addWidget(self._offer_card(offer), 1)
        a = quote.assumptions
        notes = [
            (
                f"Estimación con paneles de {num(a.panel_wp)} Wp, US$ {num(a.cost_per_wp_usd, 2)} por Wp, dólar a "
                f"$ {num(a.usd_rate)} y {num(a.self_consumption_ratio * 100)} % de tu consumo en horas de sol, en valores de hoy. "
                "El diseño final se afina en la pestaña Diseño."
            )
        ]
        notes += [f"⚠ {w}" for w in quote.warnings]
        self.notes_label.setText("\n".join(notes))
        self.results.setVisible(True)
        self.quote_ready.emit(quote)

    @staticmethod
    def _offer_card(offer: QuickOffer) -> QFrame:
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
        for widget in (title, value, detail):
            box.addWidget(widget)
        box.setAlignment(Qt.AlignTop)
        return card
