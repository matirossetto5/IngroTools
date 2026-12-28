"""Campo numérico con flechas que entiende los números como se escriben acá: la coma es decimal, el punto sirve de decimal
(el del teclado numérico) o de separador de miles, y da lo mismo cómo esté configurado Windows.

El de Qt no: con Windows en español, «2.5» se cargaba como 25; en inglés, «2,5» también."""

from __future__ import annotations

import re

from PySide6.QtGui import QValidator
from PySide6.QtWidgets import QDoubleSpinBox

_A_MEDIO_ESCRIBIR = re.compile(r"[1-9]\d{0,2}(\.\d{3})+\.\d{0,2}")  # «1.250.0» camino a «1.250.000»
_CON_MILES = {sep: re.compile(rf"\d{{1,3}}(\{sep}\d{{3}})+") for sep in ".,"}


def leer_decimal(texto: str, decimales: int = 3, maximo: float = float("inf")) -> float | None:
    """Número escrito a mano, o None si no se entiende.

    Un punto solo seguido de tres cifras es ambiguo («1.250»): son miles si el campo tiene menos de tres decimales y el
    resultado entra en el campo; si no, es un punto decimal. Una coma sola siempre es decimal."""
    t = re.sub(r"\s", "", texto)
    signo = -1.0 if t.startswith("-") else 1.0
    t = t.lstrip("+-") if t[:1] in "+-" else t
    if not re.fullmatch(r"[\d.,]*\d[\d.,]*", t):
        return None
    if "," in t and "." in t:  # el último separador es el decimal
        miles, decimal = (".", ",") if t.rfind(",") > t.rfind(".") else (",", ".")
        entero, _, fraccion = t.rpartition(decimal)
        if decimal in entero or not _CON_MILES[miles].fullmatch(entero):
            return None
        return signo * float(f"{entero.replace(miles, '')}.{fraccion or 0}")
    sep = "," if "," in t else "."
    if t.count(sep) > 1:
        t = t.rstrip(sep)
        return signo * float(t.replace(sep, "")) if _CON_MILES[sep].fullmatch(t) else None
    if sep == "." and decimales < 3 and re.fullmatch(r"[1-9]\d{0,2}\.\d{3}", t):
        con_miles = float(t.replace(".", ""))
        if con_miles <= maximo:
            return signo * con_miles
    return signo * float(t.replace(",", "."))


class CampoDecimal(QDoubleSpinBox):
    """`QDoubleSpinBox` que lee con `leer_decimal`. Lo que muestra sigue la configuración regional del programa."""

    def _leer(self, texto: str) -> float | None:
        cuerpo = self._cuerpo(texto)
        if cuerpo == self.textFromValue(self.value()):  # lo que ya estaba: en inglés, «4,500» son cuatro mil quinientos
            return self.value()
        return leer_decimal(cuerpo, self.decimals(), self.maximum())

    def _cuerpo(self, texto: str) -> str:
        return texto.removeprefix(self.prefix()).removesuffix(self.suffix()).strip()

    def _es_texto_especial(self, texto: str) -> bool:
        return bool(self.specialValueText()) and texto == self.specialValueText()

    def validate(self, texto: str, pos: int):  # noqa: D102 -- API de Qt
        if self._es_texto_especial(texto):
            return super().validate(texto, pos)
        cuerpo = self._cuerpo(texto)
        if not re.fullmatch(r"[+-]?[\d.,\s]*", cuerpo) or (cuerpo.startswith("-") and self.minimum() >= 0):
            return QValidator.State.Invalid, texto, pos
        valor = self._leer(texto)
        if valor is None:
            a_medias = not re.search(r"\d", cuerpo) or _A_MEDIO_ESCRIBIR.fullmatch(cuerpo.lstrip("+-"))
            return (QValidator.State.Intermediate if a_medias else QValidator.State.Invalid), texto, pos
        if valor > self.maximum() or (valor < 0 and valor < self.minimum()):
            return QValidator.State.Invalid, texto, pos
        # por debajo del mínimo todavía puede estar a medio escribir
        return (QValidator.State.Intermediate if valor < self.minimum() else QValidator.State.Acceptable), texto, pos

    def fixup(self, texto: str) -> str:
        """Lo que quedó a medio escribir se descarta (Qt le sacaba los puntos: «0.1» pasaba a 01)."""
        return texto

    def valueFromText(self, texto: str) -> float:  # noqa: N802 -- API de Qt
        valor = None if self._es_texto_especial(texto) else self._leer(texto)
        return super().valueFromText(texto) if valor is None else round(valor, self.decimals())
