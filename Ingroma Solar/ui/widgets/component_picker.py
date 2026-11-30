"""Selector de panel o inversor para el asistente de Diseño: la lista aparece
completa apenas se abre el paso y se va acotando mientras se escribe o se
tocan los filtros de marca y potencia, sin botón de "Buscar". Debajo muestra
las características del equipo elegido."""

from __future__ import annotations

from collections.abc import Callable

import pandas as pd
from PySide6.QtCore import QTimer, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from engine.catalog.browse import filter_table
from engine.formatting import num

_ALL_BRANDS = "Todas las marcas"
MAX_ITEMS = 300
"""Tope de ítems en la lista desplegable (la base CEC tiene más de 20.000 paneles)."""
_DEBOUNCE_MS = 100


class ComponentPicker(QWidget):
    """`provider()` devuelve la tabla completa (ver `engine.catalog.browse`);
    `power_key` es la columna de potencia usada en el filtro por rango y
    `describe(row)` arma el resumen del equipo elegido."""

    changed = Signal(str)
    """Nombre del equipo elegido ('' si no hay)."""

    def __init__(
        self,
        provider: Callable[[], pd.DataFrame],
        power_key: str,
        power_unit: str,
        describe: Callable[[dict], str],
        noun: str = "equipo",
        parent=None,
    ):
        super().__init__(parent)
        self._provider = provider
        self._power_key = power_key
        self._describe = describe
        self._table = pd.DataFrame()
        self._loaded = False
        self._matches = pd.DataFrame()

        self.search_edit = QLineEdit()
        self.search_edit.setPlaceholderText(f"Escribí para filtrar la lista de {noun}s (modelo o marca)…")
        self.search_edit.setClearButtonEnabled(True)
        self.brand_combo = QComboBox()
        self.brand_combo.setMinimumWidth(150)
        self.min_edit = QLineEdit()
        self.max_edit = QLineEdit()
        for edit, hint in ((self.min_edit, f"mín {power_unit}"), (self.max_edit, f"máx {power_unit}")):
            edit.setPlaceholderText(hint)
            edit.setMaximumWidth(90)
        self.clear_button = QPushButton("Limpiar")
        self.clear_button.clicked.connect(self.clear_filters)

        self.combo = QComboBox()
        self.combo.setMinimumWidth(320)
        self.count_label = QLabel("")
        self.count_label.setObjectName("pageSubheader")
        self.count_label.setVisible(False)
        self.summary_label = QLabel("")
        self.summary_label.setWordWrap(True)
        self.summary_label.setVisible(False)

        filters = QHBoxLayout()
        filters.addWidget(self.search_edit, stretch=3)
        filters.addWidget(self.brand_combo, stretch=2)
        filters.addWidget(self.min_edit)
        filters.addWidget(QLabel("–"))
        filters.addWidget(self.max_edit)
        filters.addWidget(self.clear_button)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)
        layout.addLayout(filters)
        layout.addWidget(self.combo)
        layout.addWidget(self.count_label)
        layout.addWidget(self.summary_label)

        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(_DEBOUNCE_MS)
        self._timer.timeout.connect(self.apply_filters)
        self.search_edit.textChanged.connect(self._schedule)
        self.min_edit.textChanged.connect(self._schedule)
        self.max_edit.textChanged.connect(self._schedule)
        self.brand_combo.currentIndexChanged.connect(self._schedule)
        self.combo.currentTextChanged.connect(self._on_selected)

    # --- API ------------------------------------------------------------

    def current_name(self) -> str:
        return self.combo.currentText()

    def refresh(self) -> None:
        """Vuelve a leer el catálogo (hay equipos propios nuevos) y recalcula la lista."""
        self._load()
        self.apply_filters()

    def ensure_loaded(self) -> None:
        if not self._loaded:
            self.refresh()

    def set_selected(self, name: str) -> bool:
        """Elige `name`, quitando los filtros si hace falta para que esté en la lista."""
        self.ensure_loaded()
        if self.combo.findText(name) < 0:
            self.clear_filters()
            self.search_edit.setText(name)
            self.apply_filters()
        idx = self.combo.findText(name)
        if idx >= 0:
            self.combo.setCurrentIndex(idx)
        return idx >= 0

    def clear_filters(self) -> None:
        for edit in (self.search_edit, self.min_edit, self.max_edit):
            edit.blockSignals(True)
            edit.clear()
            edit.blockSignals(False)
        self.brand_combo.blockSignals(True)
        self.brand_combo.setCurrentIndex(0)
        self.brand_combo.blockSignals(False)
        if self._loaded:
            self.apply_filters()

    def match_count(self) -> int:
        return len(self._matches)

    # --- internos -------------------------------------------------------

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self.ensure_loaded()

    def _load(self) -> None:
        self._table = self._provider()
        self._loaded = True
        current = self.brand_combo.currentText()
        self.brand_combo.blockSignals(True)
        self.brand_combo.clear()
        self.brand_combo.addItem(_ALL_BRANDS, None)
        for brand in sorted({str(b) for b in self._table["manufacturer"].dropna()}, key=str.lower):
            self.brand_combo.addItem(brand, brand)
        self.brand_combo.setCurrentIndex(max(self.brand_combo.findText(current), 0))
        self.brand_combo.blockSignals(False)

    def _schedule(self, *_args) -> None:
        self._timer.start()

    @staticmethod
    def _number(text: str) -> float | None:
        try:
            return float(text.strip().replace(",", ".")) if text.strip() else None
        except ValueError:
            return None

    def apply_filters(self) -> None:
        self._timer.stop()
        if not self._loaded:
            self._load()
        low, high = self._number(self.min_edit.text()), self._number(self.max_edit.text())
        ranges = {self._power_key: (low, high)} if low is not None or high is not None else {}
        self._matches = filter_table(
            self._table, self.search_edit.text(), {"manufacturer": self.brand_combo.currentData()}, ranges
        )
        shown = self._matches.head(MAX_ITEMS)
        previous = self.combo.currentText()
        self.combo.blockSignals(True)
        self.combo.clear()
        self.combo.addItems([str(n) for n in shown["name"]])
        idx = self.combo.findText(previous)
        self.combo.setCurrentIndex(idx if idx >= 0 else (0 if len(shown) else -1))
        self.combo.blockSignals(False)
        total, count = len(self._table), len(self._matches)
        self.count_label.setVisible(True)
        if count == 0:
            self.count_label.setText("Ninguna coincidencia: probá con menos filtros.")
        elif count > MAX_ITEMS:
            self.count_label.setText(
                f"{num(count)} coinciden de {num(total)}; se listan los primeros {MAX_ITEMS}. Escribí más o filtrá por marca/potencia."
            )
        else:
            self.count_label.setText(f"{num(count)} coinciden de {num(total)}.")
        self._on_selected(self.combo.currentText())

    def _on_selected(self, name: str) -> None:
        summary = self._summary_for(name)
        self.summary_label.setText(summary)
        self.summary_label.setVisible(bool(summary))
        self.changed.emit(name)

    def _summary_for(self, name: str) -> str:
        if not name or "name" not in self._table:
            return ""
        rows = self._table[self._table["name"] == name]
        return self._describe(rows.iloc[0].to_dict()) if len(rows) else ""
