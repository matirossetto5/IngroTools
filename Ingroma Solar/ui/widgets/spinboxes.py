"""Spinboxes numéricos que ignoran la rueda del mouse: evita que el usuario
cambie un valor sin querer al scrollear la página con el cursor encima de
un campo numérico."""

from __future__ import annotations

from PySide6.QtWidgets import QDoubleSpinBox, QSpinBox


class NoScrollDoubleSpinBox(QDoubleSpinBox):
    def wheelEvent(self, event) -> None:
        event.ignore()


class NoScrollSpinBox(QSpinBox):
    def wheelEvent(self, event) -> None:
        event.ignore()
