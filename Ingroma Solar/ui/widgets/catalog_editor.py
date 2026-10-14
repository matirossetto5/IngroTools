"""Editor genérico (tabla + formulario de alta) para un catálogo en
memoria (`InMemoryCatalog`) de un tipo de componente: baterías,
estructuras, electrodomésticos, etc. Cada instancia se parametriza con la
lista de campos que expone el formulario."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from typing import Any

import pandas as pd
from pydantic import ValidationError
from PySide6.QtWidgets import (
    QComboBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from engine.catalog.browse import ColumnSpec, table_from_models
from ui.widgets.component_browser import ComponentBrowser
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


# Campos de texto que conviene filtrar por valor (lista desplegable) en vez de sólo buscar.
_CATEGORICAL_TEXT_FIELDS = {"manufacturer", "category", "material"}


def _columns_for(fields: list[FieldSpec]) -> list[ColumnSpec]:
    columns = []
    for spec in fields:
        if spec.kind == "number":
            columns.append(ColumnSpec(spec.name, spec.label, "number", spec.decimals, spec.suffix.strip()))
        elif spec.kind == "choice" or spec.name in _CATEGORICAL_TEXT_FIELDS:
            columns.append(ColumnSpec(spec.name, spec.label, "choice"))
        else:
            columns.append(ColumnSpec(spec.name, spec.label))
    return columns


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
        detail: Callable[[Any], Mapping[str, str]] | None = None,
    ):
        super().__init__(parent)
        self._catalog = catalog
        self._model_cls = model_cls
        self._fields = fields
        self._on_change = on_change
        self._builder = builder
        self._detail = detail
        self._columns = _columns_for(fields)
        self._labels = {
            spec.name: {value: label for value, label in spec.choices} for spec in fields if spec.kind == "choice"
        }

        self.browser = ComponentBrowser(
            self._columns, self._table, detail=self._item_detail, search_placeholder="Buscar por nombre o marca…"
        )
        self.table = self.browser.table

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
        layout.addWidget(self.browser, stretch=1)
        layout.addLayout(table_toolbar)
        form_box = QGroupBox("Agregar un ítem nuevo")
        form_layout = QVBoxLayout(form_box)
        form_layout.addLayout(form)
        form_layout.addWidget(add_button)
        layout.addWidget(form_box)

    def _table(self) -> pd.DataFrame:
        return table_from_models(self._catalog.all(), self._columns, self._labels)

    def _item_detail(self, name: str, _row: Mapping) -> Mapping[str, str]:
        item = self._catalog.get(name)
        if self._detail is not None:
            return self._detail(item)
        pairs = {}
        for spec, col in zip(self._fields, self._columns, strict=True):
            value = getattr(item, spec.name, "")
            value = self._labels.get(spec.name, {}).get(value, value)
            pairs[spec.label] = f"{value:,.{col.decimals}f} {col.unit}".strip() if col.kind == "number" else str(value)
        return pairs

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
        name = self.browser.selected_name()
        if not name:
            QMessageBox.information(self, "Nada seleccionado", "Elegí un ítem de la tabla primero.")
            return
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
        self.browser.refresh()
