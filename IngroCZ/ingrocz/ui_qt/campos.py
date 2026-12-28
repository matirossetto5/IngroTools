"""Campos de formulario: número con coma decimal que nombra el campo en el error, lista con textos legibles."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QComboBox, QLabel, QLineEdit, QWidget

from ..entrada import entero, numero


def texto_numero(v) -> str:
    """Número -> texto sin ceros de más (6.0 -> «6», 2.5 -> «2.5»); lo que no es número se muestra tal cual."""
    if isinstance(v, bool):
        return str(v)
    if isinstance(v, int):
        return str(v)
    if isinstance(v, float):
        return str(int(v)) if v.is_integer() else repr(v)
    return "" if v is None else str(v)


class Num(QLineEdit):
    """Campo numérico: acepta la COMA decimal (`6,5`) y, si el texto no es un número, nombra el campo en el error
    (por eso no es un spinbox: mientras se tipea puede quedar vacío o a medias sin romper nada)."""

    def __init__(self, valor=0.0, etiqueta: str = "", entero: bool = False, ancho: int = 110) -> None:
        super().__init__()
        self.etiqueta = etiqueta
        self.entero = entero
        self.setMaximumWidth(ancho)
        self.setAlignment(Qt.AlignmentFlag.AlignRight)
        self.poner(valor)

    def poner(self, v) -> None:
        self.setText(texto_numero(v))

    def valor(self) -> float | int:
        return (entero if self.entero else numero)(self.text(), self.etiqueta)


class ComboClave(QComboBox):
    """Lista cuyos textos en pantalla no son los valores que se guardan: `opciones` es
    {valor guardado: texto} (ver `etiquetas.py`)."""

    def __init__(self, opciones: dict[str, str], clave: str | None = None) -> None:
        super().__init__()
        self.poner_opciones(opciones)
        if clave is not None:
            self.poner_clave(clave)

    def poner_opciones(self, opciones: dict[str, str]) -> None:
        """Cambia la lista sin disparar señales, conservando la elegida si sigue estando."""
        if [self.itemData(i) for i in range(self.count())] == list(opciones):
            return
        actual = self.clave()
        self.blockSignals(True)
        self.clear()
        for clave, texto in opciones.items():
            self.addItem(texto, clave)
        self.setCurrentIndex(max(0, self.findData(actual)))
        self.blockSignals(False)

    def clave(self) -> str:
        return self.currentData()

    def poner_clave(self, clave: str) -> None:
        """Elige esa opción sin disparar señales; una desconocida no cambia nada."""
        i = self.findData(clave)
        if i >= 0:
            self.blockSignals(True)
            self.setCurrentIndex(i)
            self.blockSignals(False)


def poner_combo(c: QComboBox, texto: str) -> None:
    """Fija el texto del combo sin disparar sus señales."""
    c.blockSignals(True)
    c.setCurrentText(texto)
    c.blockSignals(False)


def poner_texto(e: QLineEdit, texto: str) -> None:
    e.blockSignals(True)
    e.setText(texto)
    e.blockSignals(False)


class TextoAyuda(QLabel):
    """Renglones de ayuda en gris. Pide el alto que necesita para su ancho: dentro de un formulario Qt no lo
    recalcula solo y el texto quedaba cortado."""

    def __init__(self, texto: str, ancho: int = 380) -> None:
        super().__init__(texto)
        self.setWordWrap(True)
        self.setMaximumWidth(ancho)
        self.setStyleSheet("color: #64738a;")

    def resizeEvent(self, evento) -> None:  # noqa: N802 -- nombre de Qt
        super().resizeEvent(evento)
        self.setMinimumHeight(self.heightForWidth(self.width()))


def ayuda(texto: str, ancho: int = 380) -> QLabel:
    return TextoAyuda(texto, ancho)


def aviso_en_barra(texto: str) -> QLabel:
    """Texto de ayuda de una sola línea, para ponerlo al lado de un botón o una lista."""
    lab = QLabel(texto)
    lab.setStyleSheet("color: #64738a;")
    return lab


def al_cambiar(widget: QWidget, accion: Callable[[], None]) -> None:
    """Conecta la señal de cambio que corresponda a cada tipo de campo."""
    for nombre in ("textChanged", "currentTextChanged", "toggled"):
        senal = getattr(widget, nombre, None)
        if senal is not None:
            senal.connect(lambda *_: accion())
            return
