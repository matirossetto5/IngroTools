"""Spinboxes numéricos que ignoran la rueda del mouse: evita que el usuario
cambie un valor sin querer al scrollear la página con el cursor encima de
un campo numérico."""

from __future__ import annotations

from PySide6.QtWidgets import QDoubleSpinBox, QSpinBox


class NoScrollDoubleSpinBox(QDoubleSpinBox):
    def wheelEvent(self, event) -> None:
        event.ignore()

    # Con la configuración regional argentina el separador decimal es la coma;
    # el punto (p. ej. el del teclado numérico) se toma también como decimal.
    def _normalize(self, text: str) -> str:
        decimal = self.locale().decimalPoint()
        return text.replace(".", decimal) if decimal == "," else text

    def validate(self, text: str, pos: int):
        return super().validate(self._normalize(text), pos)

    def valueFromText(self, text: str) -> float:
        return super().valueFromText(self._normalize(text))


class NoScrollSpinBox(QSpinBox):
    def wheelEvent(self, event) -> None:
        event.ignore()
