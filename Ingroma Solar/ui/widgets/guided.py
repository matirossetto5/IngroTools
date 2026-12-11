"""Piezas para guiar al usuario paso a paso: una barra de pasos con su estado
y un campo con explicación desplegable («?»). Sin lógica de negocio."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QHBoxLayout, QLabel, QToolButton, QVBoxLayout, QWidget

DONE, CURRENT, TODO, STALE = "done", "current", "todo", "stale"

_STYLES = {
    DONE: "color: #2c7a4b; font-weight: 600;",
    CURRENT: "color: #2f4a6b; font-weight: 700; border-bottom: 3px solid #d98a1c;",
    TODO: "color: #8a96a3;",
    STALE: "color: #b45309; font-weight: 600;",
}
_MARKS = {DONE: "✓", STALE: "⚠"}


class _StepLabel(QLabel):
    clicked = Signal()

    def mousePressEvent(self, event) -> None:
        self.clicked.emit()
        super().mousePressEvent(event)


class StepBar(QWidget):
    """Pasos numerados con su estado (hecho, actual, pendiente, desactualizado) y una
    línea de ayuda con lo que falta. Al tocar un paso se emite `step_clicked(índice)`."""

    step_clicked = Signal(int)

    def __init__(self, titles: list[str], parent=None):
        super().__init__(parent)
        self._titles = titles
        self._labels: list[_StepLabel] = []
        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(18)
        for index, title in enumerate(titles):
            label = _StepLabel()
            label.setCursor(Qt.PointingHandCursor)
            label.clicked.connect(lambda i=index: self.step_clicked.emit(i))
            self._labels.append(label)
            row.addWidget(label)
        row.addStretch()
        self.hint_label = QLabel("")
        self.hint_label.setWordWrap(True)
        self.hint_label.setObjectName("fieldHint")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 4, 0, 4)
        layout.addLayout(row)
        layout.addWidget(self.hint_label)
        self.set_states([TODO] * len(titles))

    def set_states(self, states: list[str]) -> None:
        self._states = list(states)
        for index, (label, state) in enumerate(zip(self._labels, states, strict=True)):
            mark = _MARKS.get(state, str(index + 1))
            label.setText(f"{mark}  {self._titles[index]}" if state in _MARKS else f"{index + 1}  {self._titles[index]}")
            label.setStyleSheet(f"padding: 4px 2px; {_STYLES[state]}")

    def states(self) -> list[str]:
        return list(self._states)

    def set_hint(self, text: str) -> None:
        self.hint_label.setText(text)


def help_field(widget: QWidget, explanation: str) -> QWidget:
    """El campo con un botón «?» al lado que despliega, justo debajo, una explicación en lenguaje común."""
    container = QWidget()
    outer = QVBoxLayout(container)
    outer.setContentsMargins(0, 0, 0, 0)
    outer.setSpacing(2)
    row = QHBoxLayout()
    row.setContentsMargins(0, 0, 0, 0)
    button = QToolButton()
    button.setText("?")
    button.setCheckable(True)
    button.setToolTip("¿Qué es esto?")
    text = QLabel(explanation)
    text.setObjectName("fieldHint")
    text.setWordWrap(True)
    text.setVisible(False)
    button.toggled.connect(text.setVisible)
    row.addWidget(widget, 1)
    row.addWidget(button)
    outer.addLayout(row)
    outer.addWidget(text)
    container.help_button = button  # type: ignore[attr-defined]
    container.help_label = text  # type: ignore[attr-defined]
    return container
