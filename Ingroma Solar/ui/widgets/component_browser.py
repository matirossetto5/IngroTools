"""Explorador de un catálogo: tabla ordenable con buscador, filtros por
marca/tecnología/etc. y por rango de cada característica numérica (potencia,
tensiones, corrientes…), más una ficha con todos los datos del ítem
elegido. Sirve igual para la base CEC completa (miles de equipos) que para
los catálogos propios."""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence

import pandas as pd
from PySide6.QtCore import QAbstractTableModel, QModelIndex, Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPushButton,
    QSplitter,
    QTableView,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from engine.catalog.browse import ColumnSpec, filter_table
from engine.formatting import num
from ui.widgets.data_table import ResultsTable

_ALL = "Todos"
_DEBOUNCE_MS = 120


class DataFrameModel(QAbstractTableModel):
    """Modelo de sólo lectura sobre un `DataFrame`, que se ordena por columna."""

    def __init__(self, columns: Sequence[ColumnSpec], parent=None):
        super().__init__(parent)
        self._columns = list(columns)
        self._frame = pd.DataFrame(columns=[c.key for c in self._columns])

    def set_frame(self, frame: pd.DataFrame) -> None:
        self.beginResetModel()
        self._frame = frame.reset_index(drop=True)
        self.endResetModel()

    def frame(self) -> pd.DataFrame:
        return self._frame

    def rowCount(self, parent=QModelIndex()) -> int:  # noqa: B008
        return 0 if parent.isValid() else len(self._frame)

    def columnCount(self, parent=QModelIndex()) -> int:  # noqa: B008
        return 0 if parent.isValid() else len(self._columns)

    def headerData(self, section, orientation, role=Qt.DisplayRole):
        if role == Qt.DisplayRole and orientation == Qt.Horizontal:
            return self._columns[section].header
        return None

    def data(self, index, role=Qt.DisplayRole):
        if not index.isValid():
            return None
        spec = self._columns[index.column()]
        value = self._frame.iat[index.row(), index.column()]
        if role == Qt.DisplayRole:
            return _format(value, spec)
        if role == Qt.TextAlignmentRole and spec.kind == "number":
            return int(Qt.AlignRight | Qt.AlignVCenter)
        return None

    def sort(self, column: int, order=Qt.AscendingOrder) -> None:
        if not (0 <= column < len(self._columns)) or self._frame.empty:
            return
        key = self._columns[column].key
        self.layoutAboutToBeChanged.emit()
        ordered = self._frame.sort_values(
            key, ascending=order == Qt.AscendingOrder, kind="stable", na_position="last",
            key=(lambda s: s.str.lower()) if self._columns[column].kind != "number" else None,
        )
        self._frame = ordered.reset_index(drop=True)
        self.layoutChanged.emit()


def _format(value, spec: ColumnSpec) -> str:
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return "—"
    if spec.kind == "number":
        try:
            return f"{float(value):,.{spec.decimals}f}"
        except (TypeError, ValueError):
            return str(value)
    return str(value)


def _parse(text: str) -> float | None:
    text = text.strip().replace(",", ".")
    if not text:
        return None
    try:
        return float(text)
    except ValueError:
        return None


class ComponentBrowser(QWidget):
    """`provider()` devuelve el `DataFrame` completo (con una columna por
    `ColumnSpec.key`); el explorador lo filtra y ordena sin modificarlo.
    `detail(name, row)` devuelve pares (campo, valor) para la ficha del ítem;
    `row` es la fila de la tabla (marca, tecnología, etc. ya legibles)."""

    selection_changed = Signal(str)
    """Nombre del ítem elegido ('' si no hay selección)."""

    def __init__(
        self,
        columns: Sequence[ColumnSpec],
        provider: Callable[[], pd.DataFrame],
        detail: Callable[[str, Mapping], Mapping[str, str]] | None = None,
        search_placeholder: str = "Buscar por modelo o marca…",
        parent=None,
    ):
        super().__init__(parent)
        self._columns = list(columns)
        self._provider = provider
        self._detail = detail
        self._source = pd.DataFrame(columns=[c.key for c in self._columns])
        self._loaded = False

        self.search_edit = QLineEdit()
        self.search_edit.setPlaceholderText(search_placeholder)
        self.search_edit.setClearButtonEnabled(True)
        self.search_edit.textChanged.connect(self._schedule)

        self._choice_combos: dict[str, QComboBox] = {}
        top = QHBoxLayout()
        top.addWidget(self.search_edit, stretch=2)
        for spec in self._columns:
            if spec.kind != "choice":
                continue
            combo = QComboBox()
            combo.setMinimumWidth(110)
            combo.setToolTip(spec.label)
            combo.currentIndexChanged.connect(self._schedule)
            self._choice_combos[spec.key] = combo
            top.addWidget(QLabel(spec.label + ":"))
            top.addWidget(combo, stretch=1)
        self.clear_button = QPushButton("Limpiar filtros")
        self.clear_button.clicked.connect(self.clear_filters)
        top.addWidget(self.clear_button)

        self._range_edits: dict[str, tuple[QLineEdit, QLineEdit]] = {}
        number_columns = [c for c in self._columns if c.kind == "number"]
        self.ranges_toggle = QToolButton()
        self.ranges_toggle.setText("Filtros por características ▾")
        self.ranges_toggle.setCheckable(True)
        self.ranges_toggle.setChecked(bool(number_columns))
        self.ranges_toggle.setVisible(bool(number_columns))
        self.ranges_toggle.setToolButtonStyle(Qt.ToolButtonTextOnly)
        self.ranges_toggle.toggled.connect(self._toggle_ranges)
        self.ranges_panel = QFrame()
        self.ranges_panel.setFrameShape(QFrame.StyledPanel)
        grid = QGridLayout(self.ranges_panel)
        grid.setContentsMargins(8, 6, 8, 6)
        per_row = 3
        for i, spec in enumerate(number_columns):
            row, slot = divmod(i, per_row)
            low, high = QLineEdit(), QLineEdit()
            for edit, hint in ((low, "mín"), (high, "máx")):
                edit.setPlaceholderText(hint)
                edit.setMaximumWidth(70)
                edit.textChanged.connect(self._schedule)
            label = QLabel(spec.header)
            cell = QHBoxLayout()
            cell.addWidget(label, stretch=1)
            cell.addWidget(low)
            cell.addWidget(QLabel("–"))
            cell.addWidget(high)
            grid.addLayout(cell, row, slot)
            self._range_edits[spec.key] = (low, high)
        for slot in range(per_row):
            grid.setColumnStretch(slot, 1)
        self.ranges_panel.setVisible(bool(number_columns))

        self.count_label = QLabel("")
        self.count_label.setObjectName("pageSubheader")

        self.model = DataFrameModel(self._columns)
        self.table = QTableView()
        self.table.setModel(self.model)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        self.table.setSortingEnabled(True)
        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(24)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Interactive)
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.setMinimumHeight(220)
        self._apply_widths()

        self.detail_title = QLabel("Ficha del ítem")
        self.detail_title.setStyleSheet("font-weight: bold;")
        self.detail_table = ResultsTable()
        detail_box = QWidget()
        detail_layout = QVBoxLayout(detail_box)
        detail_layout.setContentsMargins(8, 0, 0, 0)
        detail_layout.addWidget(self.detail_title)
        detail_layout.addWidget(self.detail_table)
        detail_layout.addStretch()
        self._detail_box = detail_box

        self.splitter = QSplitter(Qt.Horizontal)
        self.splitter.addWidget(self.table)
        self.splitter.addWidget(detail_box)
        self.splitter.setStretchFactor(0, 3)
        self.splitter.setStretchFactor(1, 2)
        self.splitter.setSizes([640, 420])
        detail_box.setMinimumWidth(320)
        detail_box.setVisible(detail is not None)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addLayout(top)
        layout.addWidget(self.ranges_toggle, alignment=Qt.AlignLeft)
        layout.addWidget(self.ranges_panel)
        layout.addWidget(self.count_label)
        layout.addWidget(self.splitter, stretch=1)

        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(_DEBOUNCE_MS)
        self._timer.timeout.connect(self.apply_filters)

        self.table.selectionModel().selectionChanged.connect(self._on_selection)
        # La tabla se lee recién al mostrarse (o al pedirla): armar las 20.000 filas
        # de la base CEC al crear la ventana demoraba el arranque de la app.

    # --- API ------------------------------------------------------------

    def ensure_loaded(self) -> None:
        if not self._loaded:
            self.refresh(force=True)

    def refresh(self, force: bool = False) -> None:
        """Vuelve a leer el catálogo (p. ej. tras agregar o borrar ítems),
        conservando los filtros activos. Si todavía no se mostró, la lectura
        queda para cuando se muestre."""
        if not (force or self._loaded or self.isVisible()):
            return
        self._loaded = True
        self._source = self._provider()
        for key, combo in self._choice_combos.items():
            current = combo.currentText()
            combo.blockSignals(True)
            combo.clear()
            combo.addItem(_ALL, None)
            values = sorted({str(v) for v in self._source[key].dropna()}, key=str.lower) if key in self._source else []
            for value in values:
                combo.addItem(value, value)
            idx = combo.findText(current)
            combo.setCurrentIndex(max(idx, 0))
            combo.blockSignals(False)
        self.apply_filters()

    def clear_filters(self) -> None:
        for widget in (self.search_edit, *[e for pair in self._range_edits.values() for e in pair]):
            widget.blockSignals(True)
            widget.clear()
            widget.blockSignals(False)
        for combo in self._choice_combos.values():
            combo.blockSignals(True)
            combo.setCurrentIndex(0)
            combo.blockSignals(False)
        self.apply_filters()

    def set_range(self, key: str, low: float | None = None, high: float | None = None) -> None:
        """Fija un filtro de rango por código (útil para precargar y para tests)."""
        low_edit, high_edit = self._range_edits[key]
        low_edit.setText("" if low is None else f"{low:g}")
        high_edit.setText("" if high is None else f"{high:g}")

    def set_choice(self, key: str, value: str | None) -> None:
        self.ensure_loaded()
        combo = self._choice_combos[key]
        idx = combo.findText(value) if value else 0
        combo.setCurrentIndex(max(idx, 0))

    def filtered(self) -> pd.DataFrame:
        self.ensure_loaded()
        return self.model.frame()

    def selected_name(self) -> str:
        rows = self.table.selectionModel().selectedRows()
        if not rows:
            return ""
        return str(self.model.frame().iloc[rows[0].row()]["name"])

    def total_count(self) -> int:
        self.ensure_loaded()
        return len(self._source)

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self.ensure_loaded()

    # --- internos -------------------------------------------------------

    def _apply_widths(self) -> None:
        for i, spec in enumerate(self._columns):
            if i == 0:
                self.table.setColumnWidth(i, 280)
            elif spec.kind == "number":
                self.table.setColumnWidth(i, max(80, 7 * len(spec.header) + 28))
            else:
                self.table.setColumnWidth(i, 190 if spec.key == "manufacturer" else 115)

    def _toggle_ranges(self, shown: bool) -> None:
        self.ranges_panel.setVisible(shown)
        self.ranges_toggle.setText("Filtros por características ▾" if shown else "Filtros por características ▸")

    def _schedule(self, *_args) -> None:
        self._timer.start()

    def apply_filters(self) -> None:
        self._timer.stop()
        self.ensure_loaded()
        choices = {key: combo.currentData() for key, combo in self._choice_combos.items()}
        ranges = {}
        for key, (low, high) in self._range_edits.items():
            lo, hi = _parse(low.text()), _parse(high.text())
            if lo is not None or hi is not None:
                ranges[key] = (lo, hi)
        result = filter_table(self._source, self.search_edit.text(), choices, ranges)
        previous = self.selected_name()
        self.model.set_frame(result)
        header = self.table.horizontalHeader()
        if header.sortIndicatorSection() >= 0 and header.isSortIndicatorShown():
            self.model.sort(header.sortIndicatorSection(), header.sortIndicatorOrder())
        total = len(self._source)
        self.count_label.setText(
            f"Mostrando {num(len(result))} de {num(total)}" if len(result) != total else f"{num(total)} ítems"
        )
        if previous:
            hits = self.model.frame().index[self.model.frame()["name"] == previous]
            if len(hits):
                self.table.selectRow(int(hits[0]))
                return
        self._show_detail("")

    def _on_selection(self, *_args) -> None:
        name = self.selected_name()
        self._show_detail(name)
        self.selection_changed.emit(name)

    def _show_detail(self, name: str) -> None:
        if self._detail is None:
            return
        if not name:
            self.detail_title.setText("Ficha del ítem: elegí una fila de la tabla")
            self.detail_table.setRowCount(0)
            self.detail_table.setVisible(False)
            return
        try:
            frame = self.model.frame()
            row = frame[frame["name"] == name].iloc[0].to_dict()
            pairs = list(self._detail(name, row).items())
        except Exception as exc:  # noqa: BLE001 - un ítem con datos raros no debe romper el explorador
            self.detail_title.setText(f"No se pudo armar la ficha de {name}: {exc}")
            self.detail_table.setVisible(False)
            return
        self.detail_title.setText(name)
        self.detail_title.setWordWrap(True)
        self.detail_table.set_pairs(pairs, headers=("Característica", "Valor"))
        self.detail_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeToContents)
        self.detail_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        self.detail_table.setWordWrap(True)
        self.detail_table.resizeRowsToContents()
        self.detail_table.setFixedHeight(
            self.detail_table.horizontalHeader().height()
            + sum(self.detail_table.rowHeight(r) for r in range(self.detail_table.rowCount())) + 4
        )
