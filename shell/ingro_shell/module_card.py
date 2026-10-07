"""Tarjeta de un módulo en el tablero de inicio del shell (mismo lenguaje
visual que las tarjetas de proyecto de Ingroma Solar: #moduleCard en vez de
#projectCard, definidas en ingro_brand/style.qss)."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
)

from ingro_shell.modules import ModuleInfo


class ModuleCard(QFrame):
    open_requested = Signal(object)  # ModuleInfo
    log_requested = Signal(object)  # ModuleInfo

    def __init__(self, module: ModuleInfo, parent=None):
        super().__init__(parent)
        self.module = module
        self.setObjectName("moduleCard")
        self.setProperty("disponible", str(module.ready).lower())
        self.setFixedSize(240, 160)
        self.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)

        title = QLabel(module.name)
        title.setObjectName("moduleCardTitle")
        title.setWordWrap(True)

        description = QLabel(module.description)
        description.setObjectName("moduleCardDescription")
        description.setWordWrap(True)

        status_badge = QLabel("Disponible" if module.ready else "Vista clásica")
        status_badge.setObjectName("moduleCardStatusBadge")
        status_badge.setProperty("ready", str(module.ready).lower())
        status_badge.setFixedWidth(110)

        self._running_label = QLabel("● En ejecución")
        self._running_label.setObjectName("moduleCardRunning")
        self._running_label.setVisible(False)

        self._log_button = QPushButton("Ver registro")
        self._log_button.setObjectName("moduleCardLogButton")
        self._log_button.setFlat(True)
        self._log_button.setCursor(Qt.PointingHandCursor)
        self._log_button.setVisible(False)
        self._log_button.clicked.connect(lambda: self.log_requested.emit(self.module))

        open_button = QPushButton("Abrir")
        open_button.setObjectName("primaryButton")
        open_button.setCursor(Qt.PointingHandCursor)
        open_button.clicked.connect(lambda: self.open_requested.emit(self.module))

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 14, 16, 14)
        layout.setSpacing(8)
        layout.addWidget(title)
        layout.addWidget(description)
        layout.addStretch()
        status_row = QHBoxLayout()
        status_row.setSpacing(8)
        status_row.addWidget(status_badge)
        status_row.addWidget(self._running_label)
        status_row.addStretch()
        status_row.addWidget(self._log_button)
        layout.addLayout(status_row)
        layout.addWidget(open_button)

    def set_running(self, running: bool) -> None:
        self._running_label.setVisible(running)

    def set_log_available(self, available: bool) -> None:
        self._log_button.setVisible(available)
