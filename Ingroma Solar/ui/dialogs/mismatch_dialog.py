"""Diálogo que se muestra cuando el panel y el inversor elegidos no son
compatibles: explica por qué, qué buscar y ofrece equipos del catálogo que sí
funcionan para reemplazar uno de los dos con un click."""

from __future__ import annotations

import html

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QGroupBox,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QVBoxLayout,
)

from engine.sizing.compatibility import MismatchAdvice, Suggestion


class PanelInverterMismatchDialog(QDialog):
    """Al cerrarse, `chosen_panel` / `chosen_inverter` tienen el equipo que
    eligió el usuario para reemplazar (o `None` si solo cerró)."""

    def __init__(self, message: str, advice: MismatchAdvice, parent=None):
        super().__init__(parent)
        self.setWindowTitle("No se pudo dimensionar")
        self.setMinimumWidth(720)
        self.chosen_panel: str | None = None
        self.chosen_inverter: str | None = None

        layout = QVBoxLayout(self)
        layout.addWidget(_wrapped(f"<b>{html.escape(message)}</b>"))
        layout.addWidget(_wrapped(advice.diagnosis))

        if advice.tips:
            tips = QGroupBox("Qué buscar")
            tips_layout = QVBoxLayout(tips)
            for tip in advice.tips:
                tips_layout.addWidget(_wrapped(f"• {tip}"))
            layout.addWidget(tips)

        self.inverter_list = self._add_suggestions(
            layout, "Inversores compatibles con el panel elegido", advice.inverters,
            "Usar este inversor y recalcular", self._use_inverter,
        )
        self.panel_list = self._add_suggestions(
            layout, "Paneles compatibles con el inversor elegido", advice.panels,
            "Usar este panel y recalcular", self._use_panel,
        )

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _add_suggestions(self, layout, title, suggestions: list[Suggestion], button_text, on_use) -> QListWidget | None:
        if not suggestions:
            return None
        group = QGroupBox(title)
        group_layout = QVBoxLayout(group)
        listing = QListWidget()
        for suggestion in suggestions:
            item = QListWidgetItem(f"{suggestion.name}\n    {suggestion.detail}")
            item.setData(Qt.ItemDataRole.UserRole, suggestion.name)
            listing.addItem(item)
        listing.setCurrentRow(0)
        listing.setMaximumHeight(170)
        listing.itemDoubleClicked.connect(lambda _item: on_use())
        group_layout.addWidget(listing)
        button = QPushButton(button_text)
        button.clicked.connect(on_use)
        group_layout.addWidget(button)
        layout.addWidget(group)
        return listing

    @staticmethod
    def _selected(listing: QListWidget | None) -> str | None:
        item = listing.currentItem() if listing is not None else None
        return item.data(Qt.ItemDataRole.UserRole) if item is not None else None

    def _use_inverter(self) -> None:
        self.chosen_inverter = self._selected(self.inverter_list)
        if self.chosen_inverter:
            self.accept()

    def _use_panel(self) -> None:
        self.chosen_panel = self._selected(self.panel_list)
        if self.chosen_panel:
            self.accept()


def _wrapped(text: str) -> QLabel:
    label = QLabel(text)
    label.setWordWrap(True)
    return label
