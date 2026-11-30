"""Navegación por pasos (wizard): indicador horizontal de progreso más un
`QStackedWidget` con el contenido de cada paso, y botones Atrás/Siguiente.
Cada paso del indicador también es clickeable para saltar directo a él."""

from __future__ import annotations

from PySide6.QtCore import QEvent, QObject, Qt, Signal
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)


class _StepClickFilter(QObject):
    """Lleva al paso `index` cuando se hace clic sobre su número o su nombre."""

    def __init__(self, stepper: Stepper, index: int):
        super().__init__(stepper)
        self._stepper = stepper
        self._index = index

    def eventFilter(self, watched, event) -> bool:
        if event.type() == QEvent.MouseButtonRelease and event.button() == Qt.LeftButton:
            if self._index != self._stepper.current_index():
                self._stepper.go_to(self._index)
            return True
        return False


class Stepper(QWidget):
    step_changed = Signal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._dots: list[QLabel] = []
        self._labels: list[QLabel] = []
        self._titles: list[str] = []

        self._indicator_row = QHBoxLayout()
        self._indicator_row.setSpacing(0)
        self._indicator_row.addStretch()

        self.stack = QStackedWidget()

        self.back_button = QPushButton("Atrás")
        self.back_button.clicked.connect(self.go_back)
        self.next_button = QPushButton("Siguiente")
        self.next_button.setObjectName("primaryButton")
        self.next_button.clicked.connect(self.go_next)

        nav_row = QHBoxLayout()
        nav_row.addWidget(self.back_button)
        nav_row.addStretch()
        nav_row.addWidget(self.next_button)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addLayout(self._indicator_row)
        layout.addWidget(self.stack, stretch=1)
        layout.addLayout(nav_row)

    def add_step(self, title: str, widget: QWidget) -> int:
        index = self.stack.count()
        self.stack.addWidget(widget)

        if index > 0:
            connector = QLabel("———")
            connector.setObjectName("stepConnector")
            self._indicator_row.insertWidget(self._indicator_row.count() - 1, connector)

        step_widget = QWidget()
        step_widget.setObjectName("stepItem")
        step_widget.setCursor(Qt.PointingHandCursor)
        step_widget.setToolTip(f"Ir al paso {index + 1}: {title}")
        step_widget.installEventFilter(_StepClickFilter(self, index))
        step_layout = QVBoxLayout(step_widget)
        step_layout.setContentsMargins(6, 0, 6, 0)
        step_layout.setSpacing(2)

        dot = QLabel(str(index + 1))
        dot.setObjectName("stepDot")
        dot.setFixedSize(28, 28)
        dot.setAlignment(Qt.AlignCenter)

        self._titles.append(title)
        label = QLabel(title)
        label.setObjectName("stepLabel")
        label.setAlignment(Qt.AlignCenter)

        step_layout.addWidget(dot, alignment=Qt.AlignCenter)
        step_layout.addWidget(label)
        # Los clics sobre el número o el nombre los recibe el contenedor.
        dot.setAttribute(Qt.WA_TransparentForMouseEvents)
        label.setAttribute(Qt.WA_TransparentForMouseEvents)
        self._indicator_row.insertWidget(self._indicator_row.count() - 1, step_widget)

        self._dots.append(dot)
        self._labels.append(label)
        self._update_indicator()
        self._update_nav_buttons()
        return index

    def set_step_badge(self, index: int, badge: str = "") -> None:
        """Agrega una marca junto al nombre del paso (p. ej. «✓» o «⚠»)."""
        if 0 <= index < len(self._labels):
            self._labels[index].setText(f"{self._titles[index]} {badge}".strip())

    def go_to(self, index: int) -> None:
        if 0 <= index < self.stack.count():
            self.stack.setCurrentIndex(index)
            self._update_indicator()
            self._update_nav_buttons()
            self.step_changed.emit(index)

    def go_next(self) -> None:
        self.go_to(self.stack.currentIndex() + 1)

    def go_back(self) -> None:
        self.go_to(self.stack.currentIndex() - 1)

    def current_index(self) -> int:
        return self.stack.currentIndex()

    def _update_indicator(self) -> None:
        current = self.stack.currentIndex()
        for i, dot in enumerate(self._dots):
            state = "done" if i < current else "current" if i == current else "pending"
            dot.setProperty("state", state)
            dot.style().unpolish(dot)
            dot.style().polish(dot)
            self._labels[i].setProperty("current", i == current)
            self._labels[i].style().unpolish(self._labels[i])
            self._labels[i].style().polish(self._labels[i])

    def _update_nav_buttons(self) -> None:
        current = self.stack.currentIndex()
        last = self.stack.count() - 1
        self.back_button.setEnabled(current > 0)
        self.next_button.setEnabled(current < last)
        self.next_button.setText("Paso final" if current >= last else "Siguiente")
