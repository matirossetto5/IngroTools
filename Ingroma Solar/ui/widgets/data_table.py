"""Tablas de sólo lectura para mostrar resultados (clave/valor y de datos)."""

from __future__ import annotations

from collections.abc import Sequence

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QAbstractItemView,
    QHeaderView,
    QSizePolicy,
    QTableWidget,
    QTableWidgetItem,
)


class ResultsTable(QTableWidget):
    """Tabla de sólo lectura que se ajusta a su contenido (sin barra de
    desplazamiento propia), para apilar varias en una página con scroll."""

    def __init__(self, parent=None):
        super().__init__(0, 0, parent)
        self.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.setSelectionMode(QAbstractItemView.NoSelection)
        self.setAlternatingRowColors(True)
        self.verticalHeader().setVisible(False)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setVisible(False)
        self._fit_pending = False
        self._fitted_widths: tuple[int, ...] = ()
        self.horizontalHeader().sectionResized.connect(self._schedule_fit)

    def set_rows(
        self, headers: Sequence[str], rows: Sequence[Sequence[object]], align_right_from: int | None = 1,
        stretch_first: bool = True, stretch_last_only: bool = False,
    ) -> None:
        """Rellena la tabla. Las columnas desde `align_right_from` se alinean a la derecha (números)."""
        self.clear()
        self.setColumnCount(len(headers))
        self.setRowCount(len(rows))
        self.setHorizontalHeaderLabels(list(headers))
        for r, row in enumerate(rows):
            for c, value in enumerate(row):
                item = QTableWidgetItem(str(value))
                if align_right_from is not None and c >= align_right_from:
                    item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
                self.setItem(r, c, item)
        header = self.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.Stretch)
        if stretch_first and len(headers) > 1:
            header.setSectionResizeMode(0, QHeaderView.ResizeToContents)
        if stretch_last_only and len(headers) > 1:
            # Columnas al ancho de su contenido y la última (texto libre) ocupa el resto:
            # con todas iguales, las observaciones largas se partían en muchos renglones.
            header.setSectionResizeMode(QHeaderView.ResizeToContents)
            header.setSectionResizeMode(len(headers) - 1, QHeaderView.Stretch)
            self.setWordWrap(True)
        self._fit_height()
        self.setVisible(bool(rows))

    def _fit_height(self) -> None:
        self.ensurePolished()  # el borde y el relleno de la hoja de estilos ya cuentan en los márgenes
        self.resizeRowsToContents()
        margins = self.contentsMargins()
        height = (self.horizontalHeader().height() + sum(self.rowHeight(r) for r in range(self.rowCount()))
                  + margins.top() + margins.bottom())
        self.setFixedHeight(height)

    def _schedule_fit(self, *_args) -> None:
        # Con texto que se parte en renglones, la altura de cada fila depende del
        # ancho final de las columnas, que se conoce recién al mostrarse la tabla:
        # se recalcula cuando cambia ese ancho (una vez por ciclo de eventos). El
        # temporizador va atado a la tabla, así no corre si la tabla ya se destruyó.
        if self._fit_pending or not self.rowCount() or not self.wordWrap():
            return
        self._fit_pending = True
        QTimer.singleShot(0, self, self._run_fit)

    def _run_fit(self) -> None:
        self._fit_pending = False
        widths = tuple(self.columnWidth(c) for c in range(self.columnCount()))
        if widths != self._fitted_widths:
            self._fitted_widths = widths
            self._fit_height()

    def set_pairs(self, pairs: Sequence[tuple[str, str]], headers: Sequence[str] = ("Concepto", "Valor")) -> None:
        """Tabla concepto/valor: el valor va pegado al concepto, alineado a la
        izquierda (en una ventana ancha, a la derecha quedaba lejos y costaba
        seguir el renglón)."""
        self.set_rows(headers, pairs, align_right_from=None)
        self.horizontalHeader().setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter)

    def to_rows(self) -> list[list[str]]:
        return [[self.item(r, c).text() for c in range(self.columnCount())] for r in range(self.rowCount())]
