"""Pestaña "Cómputos" (PySide6): cómputo de materiales y trabajos de la fundación (base y
troncos), agrupado por rubro; el cálculo es `fundar.calculo.computos.computar_materiales`.
`TablaComputos` es la tabla sola, que también usa la base combinada."""

from __future__ import annotations

from PySide6.QtGui import QBrush, QColor, QFont
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLabel, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget

from ...calculo.computos import computar_materiales
from ..estado import EstadoFundacion

ACENTO, ACENTO_TENUE, MUTED = "#4b5a28", "#eef2c9", "#6b7280"
VACIO = "Se completa al calcular."


class TablaComputos(QWidget):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        layout = QVBoxLayout(self)

        intro = QLabel("Cómputo de materiales y trabajos de la fundación (base y tronco), "
                       "agrupado por rubro: movimiento de suelos, hormigón, encofrado y acero. "
                       + VACIO)
        intro.setWordWrap(True)
        intro.setStyleSheet(f"color: {MUTED};")
        layout.addWidget(intro)

        self.arbol = QTreeWidget()
        self.arbol.setColumnCount(4)
        self.arbol.setHeaderLabels(["Ítem", "Detalle", "Cantidad", "Unidad"])
        self.arbol.setColumnWidth(0, 280)
        self.arbol.setColumnWidth(1, 300)
        self.arbol.setAlternatingRowColors(True)
        layout.addWidget(self.arbol, 1)

        nota = QLabel("Hipótesis: excavación con sobreancho de 10 cm/lado y capa de hormigón "
                      "de limpieza de 5 cm bajo la base. Longitudes de barra aproximadas, sin "
                      "empalmes ni desperdicio (cómputo de referencia, no despiece).")
        nota.setWordWrap(True)
        nota.setStyleSheet(f"color: {MUTED};")
        layout.addWidget(nota)
        self.mostrar(None)

    def mostrar(self, resultado, mensaje: str = "") -> None:
        self.arbol.clear()
        if resultado is None:
            vacio = QTreeWidgetItem([mensaje or VACIO])
            vacio.setForeground(0, QBrush(QColor(MUTED)))
            self.arbol.addTopLevelItem(vacio)
            return
        negrita = QFont()
        negrita.setBold(True)
        grupos: dict[str, QTreeWidgetItem] = {}
        for item in computar_materiales(resultado):
            rubro = item.rubro or "Otros"
            padre = grupos.get(rubro)
            if padre is None:
                padre = QTreeWidgetItem([rubro])
                padre.setFont(0, negrita)
                padre.setForeground(0, QBrush(QColor(ACENTO)))
                self.arbol.addTopLevelItem(padre)
                grupos[rubro] = padre
            fila = QTreeWidgetItem([item.nombre, item.detalle, f"{item.cantidad:g}", item.unidad])
            fila.setTextAlignment(2, Qt.AlignRight | Qt.AlignVCenter)
            if item.destacado:
                for col in range(4):
                    fila.setFont(col, negrita)
                    fila.setBackground(col, QBrush(QColor(ACENTO_TENUE)))
            padre.addChild(fila)
        self.arbol.expandAll()


class ComputosPage(TablaComputos):
    """La tabla, actualizada con cada resultado del estado compartido."""

    def __init__(self, estado: EstadoFundacion, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._estado = estado
        estado.resultado_cambiado.connect(self.poblar)
        self.poblar()

    def poblar(self) -> None:
        self.mostrar(self._estado.resultado, self._estado.mensaje)
