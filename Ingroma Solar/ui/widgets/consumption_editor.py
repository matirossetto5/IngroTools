"""Editor de consumo anual con tres formas de cargarlo: un total directo,
la suma de 12 facturas mensuales, o la carga de electrodomésticos (a partir
de un catálogo genérico editable y persistente). Cualquiera de los tres
modos termina escribiendo el mismo total en `total_spin`, que es lo que
usa el resto del pipeline de diseño."""

from __future__ import annotations

from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QFormLayout,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from engine.catalog.appliance import Appliance
from engine.catalog.catalog import InMemoryCatalog
from ui.widgets.spinboxes import NoScrollDoubleSpinBox

_MONTH_LABELS = [
    "Enero", "Febrero", "Marzo", "Abril", "Mayo", "Junio",
    "Julio", "Agosto", "Septiembre", "Octubre", "Noviembre", "Diciembre",
]


class ConsumptionEditor(QWidget):
    def __init__(self, appliances: InMemoryCatalog[Appliance], on_appliance_added=None, parent=None):
        super().__init__(parent)
        self._appliances = appliances
        self._on_appliance_added = on_appliance_added

        self.total_spin = NoScrollDoubleSpinBox()
        self.total_spin.setRange(100, 1_000_000)
        self.total_spin.setValue(4500)
        self.total_spin.setSuffix(" kWh/año")

        self.mode_tabs = QTabWidget()
        self.mode_tabs.addTab(self._build_total_tab(), "Total anual")
        self.mode_tabs.addTab(self._build_monthly_tab(), "Facturas mensuales")
        self.mode_tabs.addTab(self._build_appliance_tab(), "Electrodomésticos")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.mode_tabs)

    # --- modo 1: total directo ------------------------------------------

    def _build_total_tab(self) -> QWidget:
        container = QWidget()
        form = QFormLayout(container)
        form.addRow("Consumo anual", self.total_spin)
        return container

    # --- modo 2: facturas mensuales --------------------------------------

    def _build_monthly_tab(self) -> QWidget:
        container = QWidget()
        grid = QGridLayout()
        self._month_spins: list[NoScrollDoubleSpinBox] = []
        for i, label in enumerate(_MONTH_LABELS):
            spin = NoScrollDoubleSpinBox()
            spin.setRange(0, 100_000)
            spin.setSuffix(" kWh")
            spin.valueChanged.connect(self._update_monthly_total)
            self._month_spins.append(spin)
            grid.addWidget(QLabel(label), i // 2, (i % 2) * 2)
            grid.addWidget(spin, i // 2, (i % 2) * 2 + 1)

        self.monthly_total_label = QLabel("Total anual: 0 kWh")
        self.monthly_total_label.setObjectName("stepIntro")
        use_button = QPushButton("Usar este total como consumo anual")
        use_button.setObjectName("primaryButton")
        use_button.clicked.connect(self._apply_monthly_total)

        layout = QVBoxLayout(container)
        layout.addLayout(grid)
        layout.addWidget(self.monthly_total_label)
        layout.addWidget(use_button)
        layout.addStretch()
        return container

    def _update_monthly_total(self) -> None:
        total = sum(spin.value() for spin in self._month_spins)
        self.monthly_total_label.setText(f"Total anual: {total:,.0f} kWh")

    def _apply_monthly_total(self) -> None:
        total = sum(spin.value() for spin in self._month_spins)
        if total <= 0:
            QMessageBox.information(self, "Sin datos", "Cargá al menos una factura mensual primero.")
            return
        self.total_spin.setValue(max(total, self.total_spin.minimum()))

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
        if name in self._appliances.list_names():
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

        if name not in self._appliances.list_names():
            self._appliances.add(
                Appliance(name=name, typical_power_w=power_w, default_hours_per_day=hours)
            )
            self.appliance_combo.addItem(name)
            if self._on_appliance_added:
                self._on_appliance_added()

        annual_kwh = power_w * hours * quantity * 365 / 1000.0
        row = self.appliance_table.rowCount()
        self.appliance_table.insertRow(row)
        self.appliance_table.setItem(row, 0, QTableWidgetItem(name))
        self.appliance_table.setItem(row, 1, QTableWidgetItem(f"{quantity:g}"))
        self.appliance_table.setItem(row, 2, QTableWidgetItem(f"{hours:g} h/día"))
        self.appliance_table.setItem(row, 3, QTableWidgetItem(f"{annual_kwh:,.0f}"))
        self._update_appliance_total()

    def _remove_appliance_row(self) -> None:
        row = self.appliance_table.currentRow()
        if row < 0:
            return
        self.appliance_table.removeRow(row)
        self._update_appliance_total()

    def _update_appliance_total(self) -> None:
        total = 0.0
        for row in range(self.appliance_table.rowCount()):
            total += float(self.appliance_table.item(row, 3).text().replace(",", ""))
        self.appliance_total_label.setText(f"Total anual: {total:,.0f} kWh")

    def _apply_appliance_total(self) -> None:
        total = 0.0
        for row in range(self.appliance_table.rowCount()):
            total += float(self.appliance_table.item(row, 3).text().replace(",", ""))
        if total <= 0:
            QMessageBox.information(self, "Sin datos", "Agregá al menos un artefacto a la lista primero.")
            return
        self.total_spin.setValue(max(total, self.total_spin.minimum()))
