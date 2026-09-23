"""Editor genérico (tabla + formulario de alta) para un catálogo en
memoria (`InMemoryCatalog`) de un tipo de componente: baterías,
estructuras, electrodomésticos, etc. Cada instancia se parametriza con la
lista de campos que expone el formulario."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from pydantic import ValidationError
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QFormLayout,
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

from ui.widgets.spinboxes import NoScrollDoubleSpinBox


@dataclass
class FieldSpec:
    name: str
    label: str
    kind: str = "text"  # "text" | "number" | "choice"
    choices: list[tuple[Any, str]] = field(default_factory=list)  # kind="choice": [(value, label), ...]
    decimals: int = 2
    minimum: float = 0.0
    maximum: float = 1_000_000.0
    suffix: str = ""
    default: Any = ""


class CatalogEditorWidget(QWidget):
    def __init__(
        self,
        catalog,
        model_cls: type,
        fields: list[FieldSpec],
        on_change: Callable[[], None] | None = None,
        parent=None,
        builder: Callable[[dict], Any] | None = None,
        intro: str = "",
    ):
        super().__init__(parent)
        self._catalog = catalog
        self._model_cls = model_cls
        self._fields = fields
        self._on_change = on_change
        self._builder = builder

        self.table = QTableWidget(0, len(fields))
        self.table.setHorizontalHeaderLabels([spec.label for spec in fields])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)

        delete_button = QPushButton("Eliminar seleccionado")
        delete_button.setObjectName("dangerButton")
        delete_button.clicked.connect(self._delete_selected)
        table_toolbar = QHBoxLayout()
        table_toolbar.addStretch()
        table_toolbar.addWidget(delete_button)

        self._inputs: dict[str, QWidget] = {}
        form = QFormLayout()
        for spec in fields:
            widget = self._build_input(spec)
            self._inputs[spec.name] = widget
            form.addRow(spec.label, widget)

        add_button = QPushButton("Agregar al catálogo")
        add_button.setObjectName("primaryButton")
        add_button.clicked.connect(self._add_item)

        layout = QVBoxLayout(self)
        if intro:
            intro_label = QLabel(intro)
            intro_label.setWordWrap(True)
            layout.addWidget(intro_label)
        layout.addWidget(self.table)
        layout.addLayout(table_toolbar)
        layout.addLayout(form)
        layout.addWidget(add_button)

        self.refresh()

    def _build_input(self, spec: FieldSpec) -> QWidget:
        if spec.kind == "number":
            widget = NoScrollDoubleSpinBox()
            widget.setDecimals(spec.decimals)
            widget.setRange(spec.minimum, spec.maximum)
            if spec.suffix:
                widget.setSuffix(spec.suffix)
            widget.setValue(float(spec.default or 0))
            return widget
        if spec.kind == "choice":
            widget = QComboBox()
            for value, label in spec.choices:
                widget.addItem(label, value)
            return widget
        widget = QLineEdit()
        widget.setText(str(spec.default or ""))
        return widget

    def _value_of(self, spec: FieldSpec):
        widget = self._inputs[spec.name]
        if isinstance(widget, QComboBox):
            return widget.currentData()
        if isinstance(widget, NoScrollDoubleSpinBox):
            return widget.value()
        return widget.text().strip()

    def _add_item(self) -> None:
        data = {spec.name: self._value_of(spec) for spec in self._fields}
        try:
            item = self._builder(data) if self._builder else self._model_cls(**data)
        except ValidationError as exc:
            QMessageBox.critical(self, "Datos inválidos", str(exc))
            return
        except ValueError as exc:
            QMessageBox.critical(self, "No se pudo calcular el modelo eléctrico", str(exc))
            return
        self._catalog.add(item)
        self._notify_change()
        self.refresh()
        for spec in self._fields:
            if spec.kind == "text":
                self._inputs[spec.name].clear()
                self._inputs[spec.name].setText(str(spec.default or ""))

    def _delete_selected(self) -> None:
        row = self.table.currentRow()
        if row < 0:
            QMessageBox.information(self, "Nada seleccionado", "Elegí un ítem de la tabla primero.")
            return
        name = self.table.item(row, 0).text()
        self._catalog.remove(name)
        self._notify_change()
        self.refresh()

    def _notify_change(self) -> None:
        if self._on_change is None:
            return
        try:
            self._on_change()
        except OSError as exc:
            QMessageBox.critical(self, "No se pudo guardar el catálogo en disco", str(exc))

    def refresh(self) -> None:
        items = self._catalog.all()
        self.table.setRowCount(len(items))
        for row, item in enumerate(items):
            for col, spec in enumerate(self._fields):
                value = getattr(item, spec.name, "")
                self.table.setItem(row, col, QTableWidgetItem(str(value)))
