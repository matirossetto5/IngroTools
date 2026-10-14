"""Widgets de estado y resumen para los pasos de cálculo: un aviso que dice
si el resultado está sin calcular, vigente o desactualizado, y una fila de
tarjetas con los indicadores principales."""

from __future__ import annotations

from collections.abc import Sequence

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QVBoxLayout, QWidget

PENDING, FRESH, STALE = "pending", "fresh", "stale"

# (fondo, borde, texto) con transparencia: se ve bien en tema claro y oscuro.
_BANNER_COLORS = {
    PENDING: ("rgba(120,130,150,0.14)", "rgba(120,130,150,0.55)"),
    FRESH: ("rgba(34,160,90,0.16)", "rgba(34,160,90,0.70)"),
    STALE: ("rgba(230,150,20,0.20)", "rgba(230,150,20,0.85)"),
}
_ICONS = {PENDING: "○", FRESH: "✓", STALE: "⚠"}
_TONE_COLORS = {"good": "#1f9d57", "warn": "#d98a0b", "bad": "#d64545"}


class StatusBanner(QLabel):
    """Franja de una línea: «Sin calcular», «Calculado a las 14:32» o
    «Desactualizado: …». Se oculta sola en el estado por defecto si se pide."""

    def __init__(self, pending_text: str, parent=None):
        super().__init__(parent)
        self._pending_text = pending_text
        self.state = PENDING
        self.setWordWrap(True)
        self.set_state(PENDING)

    def set_state(self, state: str, text: str | None = None) -> None:
        self.state = state
        if text is None:
            text = self._pending_text if state == PENDING else ""
        background, border = _BANNER_COLORS[state]
        self.setText(f"{_ICONS[state]}  {text}")
        self.setStyleSheet(
            f"padding: 6px 10px; border-radius: 6px; font-weight: 600;"
            f"background: {background}; border: 1px solid {border};"
        )


class KpiRow(QWidget):
    """Fila de tarjetas «valor grande + etiqueta» con los indicadores clave."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._layout = QHBoxLayout(self)
        self._layout.setContentsMargins(0, 4, 0, 4)
        self._layout.setSpacing(10)
        self.setVisible(False)

    def set_cards(self, cards: Sequence[tuple[str, str, str | None]]) -> None:
        """`cards`: (etiqueta, valor, tono) con tono None/'good'/'warn'/'bad'."""
        while self._layout.count():
            item = self._layout.takeAt(0)
            if item.widget() is not None:
                item.widget().deleteLater()
        for label, value, tone in cards:
            self._layout.addWidget(self._card(label, value, tone), stretch=1)
        self.setVisible(bool(cards))

    @staticmethod
    def _card(label: str, value: str, tone: str | None) -> QFrame:
        frame = QFrame()
        frame.setStyleSheet(
            "QFrame { background: rgba(120,130,150,0.12); border: 1px solid rgba(120,130,150,0.35);"
            "border-radius: 8px; } QLabel { border: none; background: transparent; }"
        )
        box = QVBoxLayout(frame)
        box.setContentsMargins(12, 8, 12, 8)
        box.setSpacing(0)
        value_label = QLabel(value)
        color = _TONE_COLORS.get(tone or "", "")
        value_label.setStyleSheet(
            "font-size: 20px; font-weight: 700;" + (f"color: {color};" if color else "")
        )
        value_label.setAlignment(Qt.AlignLeft)
        caption = QLabel(label)
        caption.setStyleSheet("font-size: 11px; opacity: 0.7;")
        caption.setWordWrap(True)
        box.addWidget(value_label)
        box.addWidget(caption)
        return frame
