"""Campos de formulario: número con coma decimal que nombra el campo en el error, y helpers de layout."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QComboBox, QFormLayout, QLabel, QLineEdit, QWidget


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
        crudo = self.text().strip().replace(",", ".")
        campo = f" «{self.etiqueta}»" if self.etiqueta else ""
        try:
            x = float(crudo)
        except ValueError:
            tipo = "un número entero válido" if self.entero else "un número válido (ej.: 6,5 o 6.5)"
            raise ValueError(f"El campo{campo} no es {tipo}: {self.text()!r}.") from None
        return int(x) if self.entero else x

    def opcional(self) -> float | None:
        """Valor o None si está vacío (campos como B2, que vacío significa «igual a B»)."""
        return None if not self.text().strip() else float(self.valor())


def combo(valores: list[str], actual: str | None = None, editable: bool = False) -> QComboBox:
    c = QComboBox()
    c.addItems(valores)
    c.setEditable(editable)
    if actual is not None:
        c.setCurrentText(actual)
    return c


def poner_combo(c: QComboBox, texto: str) -> None:
    """Fija el texto del combo sin disparar sus señales."""
    c.blockSignals(True)
    c.setCurrentText(texto)
    c.blockSignals(False)


def poner_texto(e: QLineEdit, texto: str) -> None:
    e.blockSignals(True)
    e.setText(texto)
    e.blockSignals(False)


def ayuda(texto: str, ancho: int = 380) -> QLabel:
    lab = QLabel(texto)
    lab.setWordWrap(True)
    lab.setMaximumWidth(ancho)
    lab.setStyleSheet("color: #64738a;")
    return lab


def fila(form: QFormLayout, etiqueta: str, widget: QWidget) -> QWidget:
    form.addRow(etiqueta, widget)
    return widget


def al_cambiar(widget, accion: Callable[[], None]) -> None:
    """Conecta la señal de cambio que corresponda a cada tipo de campo."""
    for nombre in ("textChanged", "currentTextChanged", "toggled"):
        senal = getattr(widget, nombre, None)
        if senal is not None:
            senal.connect(lambda *_: accion())
            return
