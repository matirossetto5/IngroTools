"""Tabla editable de obstáculos cercanos (edificios, árboles, tanques) para
calcular sus sombras sobre el arreglo."""

from __future__ import annotations

from typing import Any

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QAbstractItemView,
    QHBoxLayout,
    QHeaderView,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from engine.climate.horizon import Obstacle

COLUMNS = (
    ("name", "Nombre", ""),
    ("azimuth_deg", "Azimut (°)", 0.0),
    ("height_m", "Altura sobre los paneles (m)", 5.0),
    ("distance_m", "Distancia (m)", 10.0),
    ("width_m", "Ancho (m)", 5.0),
    ("affected_pct", "Arreglo afectado (%)", 100.0),
)
_INVALID = QColor("#fde2e1")


def _number(text: str) -> float | None:
    try:
        return float(text.strip().replace(",", "."))
    except ValueError:
        return None


def _show(value: float) -> str:
    text = f"{value:g}"
    return text.replace(".", ",")


class ObstacleEditor(QWidget):
    changed = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.table = QTableWidget(0, len(COLUMNS))
        self.table.setHorizontalHeaderLabels([label for _, label, _ in COLUMNS])
        self.table.verticalHeader().setVisible(False)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeToContents)
        header.setSectionResizeMode(0, QHeaderView.Stretch)
        self.table.setMinimumHeight(120)
        self.table.itemChanged.connect(self._on_item_changed)
        self.add_button = QPushButton("Agregar obstáculo")
        self.add_button.clicked.connect(lambda: self.add_row())
        self.remove_button = QPushButton("Quitar seleccionado")
        self.remove_button.clicked.connect(self.remove_selected)
        buttons = QHBoxLayout()
        buttons.addWidget(self.add_button)
        buttons.addWidget(self.remove_button)
        buttons.addStretch()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.table)
        layout.addLayout(buttons)
        self._loading = False

    # --- edición -----------------------------------------------------------

    def add_row(self, values: dict[str, Any] | None = None) -> None:
        values = values or {}
        self._loading = True
        try:
            row = self.table.rowCount()
            self.table.insertRow(row)
            for col, (key, _, default) in enumerate(COLUMNS):
                value = values.get(key, default if key != "name" else f"Obstáculo {row + 1}")
                text = value if isinstance(value, str) else _show(float(value))
                self.table.setItem(row, col, QTableWidgetItem(text))
        finally:
            self._loading = False
        self._validate()
        self.changed.emit()

    def remove_selected(self) -> None:
        rows = sorted({index.row() for index in self.table.selectedIndexes()}, reverse=True)
        if not rows and self.table.rowCount():
            rows = [self.table.rowCount() - 1]
        for row in rows:
            self.table.removeRow(row)
        self.changed.emit()

    def set_rows(self, rows: list[dict[str, Any]]) -> None:
        """Carga obstáculos guardados sin emitir un cambio por cada fila."""
        self._loading = True
        try:
            self.table.setRowCount(0)
        finally:
            self._loading = False
        blocked = self.signalsBlocked()
        self.blockSignals(True)
        try:
            for values in rows or []:
                self.add_row(values)
        finally:
            self.blockSignals(blocked)

    def _on_item_changed(self, _item) -> None:
        if self._loading:
            return
        self._validate()
        self.changed.emit()

    # --- lectura -----------------------------------------------------------

    def rows(self) -> list[dict[str, Any]]:
        """Las filas tal como se guardan en el proyecto (también las incompletas)."""
        out = []
        for row in range(self.table.rowCount()):
            values: dict[str, Any] = {}
            for col, (key, _, _) in enumerate(COLUMNS):
                item = self.table.item(row, col)
                text = item.text() if item is not None else ""
                values[key] = text.strip() if key == "name" else _number(text)
            out.append(values)
        return out

    def obstacles(self) -> list[Obstacle]:
        """Obstáculos válidos (las filas incompletas o con valores fuera de rango se ignoran)."""
        return [o for o in (self._to_obstacle(values) for values in self.rows()) if o is not None]

    @staticmethod
    def _to_obstacle(values: dict[str, Any]) -> Obstacle | None:
        try:
            return Obstacle(
                name=values.get("name") or "",
                azimuth_deg=(values["azimuth_deg"] or 0.0) % 360,
                height_m=values["height_m"], distance_m=values["distance_m"],
                width_m=values.get("width_m") or None,
                affected_fraction=(values.get("affected_pct") or 0) / 100,
            )
        except (TypeError, ValueError, KeyError):
            return None

    def _validate(self) -> None:
        self._loading = True
        try:
            for row, values in enumerate(self.rows()):
                ok = self._to_obstacle(values) is not None
                for col in range(len(COLUMNS)):
                    item = self.table.item(row, col)
                    if item is not None:
                        item.setBackground(Qt.transparent if ok else _INVALID)
                        item.setToolTip("" if ok else "Revisá los valores: altura, distancia y ancho mayores que "
                                                       "cero; arreglo afectado entre 1 y 100 %.")
        finally:
            self._loading = False
