"""Bloques de la interfaz «limpia»: sección plegable numerada del formulario, tarjeta de resultado y selector
segmentado. Usan los estilos de la marca (``#prelimCard*``, acento #3d5a80)."""

from __future__ import annotations

import html

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QButtonGroup,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

_ACENTO = "#3d5a80"


class Seccion(QFrame):
    """Tarjeta con encabezado «n  Título ··· resumen ▾» que pliega su contenido (un ``QFormLayout`` en ``form``)."""

    def __init__(self, numero: int, titulo: str, abierta: bool = True, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("seccionFormulario")
        self.setStyleSheet(
            "#seccionFormulario { background: #ffffff; border: 1px solid #dde2e8; border-radius: 10px; }"
            "#seccionFormulario QLabel { background: transparent; }"
            "#seccionFormulario > QWidget { background: transparent; }")
        self.boton = QToolButton()
        self.boton.setCheckable(True)
        self.boton.setChecked(abierta)
        self.boton.setCursor(Qt.PointingHandCursor)
        self.boton.setToolButtonStyle(Qt.ToolButtonTextOnly)
        self.boton.setStyleSheet("QToolButton { border: none; background: transparent; text-align: left;"
                                 " font-weight: 600; font-size: 14px; color: #1c2531; padding: 0; }")
        self.boton.setText(titulo.replace("&", "&&"))
        self.insignia = insignia = QLabel(str(numero))
        insignia.setFixedSize(22, 22)
        insignia.setAlignment(Qt.AlignCenter)
        insignia.setStyleSheet(f"background: {_ACENTO}; color: white; border-radius: 11px; font-weight: 700;"
                               " font-size: 12px;")
        self.resumen = QLabel("")
        self.resumen.setStyleSheet("color: #64738a; font-size: 12px;")
        self.flecha = QLabel()
        self.flecha.setStyleSheet("color: #64738a;")
        cabecera = QHBoxLayout()
        cabecera.setContentsMargins(0, 0, 0, 0)
        cabecera.addWidget(insignia)
        cabecera.addSpacing(6)
        cabecera.addWidget(self.boton)
        cabecera.addStretch(1)
        cabecera.addWidget(self.resumen)
        cabecera.addWidget(self.flecha)

        self.cuerpo = QWidget()
        self.form = QFormLayout(self.cuerpo)
        self.form.setContentsMargins(0, 6, 0, 0)
        self.form.setLabelAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        self.form.setFieldGrowthPolicy(QFormLayout.AllNonFixedFieldsGrow)
        self.form.setRowWrapPolicy(QFormLayout.WrapLongRows)  # etiquetas largas: arriba del campo, sin ensanchar el panel
        self.form.setHorizontalSpacing(12)
        self.form.setVerticalSpacing(8)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(14, 12, 14, 12)
        lay.setSpacing(4)
        lay.addLayout(cabecera)
        lay.addWidget(self.cuerpo)
        self.boton.toggled.connect(self._plegar)
        self._plegar(abierta)

    def mousePressEvent(self, event) -> None:  # noqa: N802 -- clic en la cabecera también pliega
        if event.position().y() < 40:
            self.boton.toggle()
        super().mousePressEvent(event)

    def _plegar(self, abierta: bool) -> None:
        self.cuerpo.setVisible(abierta)
        self.flecha.setText("▾" if abierta else "▸")
        self.resumen.setVisible(not abierta)

    def abierta(self) -> bool:
        return self.boton.isChecked()

    def numerar(self, numero: int) -> None:
        self.insignia.setText(str(numero))


def _seguro(etiqueta: QLabel, texto: str) -> None:
    """Texto plano mostrado como rico y escapado: un «&» (C&R) nunca se lee como atajo de teclado."""
    etiqueta.setTextFormat(Qt.RichText)
    etiqueta.setText(html.escape(texto))


def nota(texto: str) -> QLabel:
    etiqueta = QLabel()
    _seguro(etiqueta, texto)
    etiqueta.setWordWrap(True)
    etiqueta.setStyleSheet("color: #6b7280; font-size: 12px;")
    return etiqueta


class TarjetaResultado(QFrame):
    """Valor destacado con su leyenda (p. ej. «qh  0,95 kN/m²»)."""

    def __init__(self, leyenda: str, ayuda: str = "", acento: bool = False, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("prelimCard")
        self.valor = QLabel("—")
        self.valor.setObjectName("prelimCardValue")
        self.valor.setProperty("accent", acento)
        self.valor.setStyleSheet("font-size: 17px;")
        self.leyenda = QLabel()
        _seguro(self.leyenda, leyenda)
        self.leyenda.setObjectName("prelimCardCaption")
        self.detalle = QLabel("")
        self.detalle.setTextFormat(Qt.RichText)
        self.detalle.setObjectName("prelimCardDetail")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(12, 8, 12, 8)
        lay.setSpacing(0)
        lay.addWidget(self.leyenda)
        lay.addWidget(self.valor)
        lay.addWidget(self.detalle)
        if ayuda:
            self.setToolTip(ayuda)

    def poner(self, valor: str, detalle: str = "") -> None:
        _seguro(self.valor, valor)
        _seguro(self.detalle, detalle)


class Segmentado(QWidget):
    """Botones exclusivos con aspecto de control segmentado. ``cambio`` emite el texto elegido."""

    cambio = Signal(str)

    def __init__(self, opciones: list[str], parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._grupo = QButtonGroup(self)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        for i, texto in enumerate(opciones):
            b = QPushButton(texto)
            b.setCheckable(True)
            b.setCursor(Qt.PointingHandCursor)
            radio = ("border-top-left-radius: 7px; border-bottom-left-radius: 7px;" if i == 0 else "") + (
                "border-top-right-radius: 7px; border-bottom-right-radius: 7px;" if i == len(opciones) - 1 else "")
            b.setStyleSheet(
                "QPushButton { background: #ffffff; border: 1px solid #c9d1db; border-radius: 0; padding: 5px 14px;"
                f" color: #334155; {radio} }}"
                f" QPushButton:checked {{ background: {_ACENTO}; border-color: {_ACENTO}; color: white; }}")
            self._grupo.addButton(b, i)
            lay.addWidget(b)
        self._opciones = opciones
        self._grupo.button(0).setChecked(True)
        self._grupo.idClicked.connect(lambda i: self.cambio.emit(self._opciones[i]))

    def actual(self) -> str:
        return self._opciones[self._grupo.checkedId()]

    def elegir(self, texto: str) -> None:
        self._grupo.button(self._opciones.index(texto)).setChecked(True)
        self.cambio.emit(texto)
