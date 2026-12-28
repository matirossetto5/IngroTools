from __future__ import annotations

from PySide6.QtWidgets import QMainWindow, QVBoxLayout, QWidget

from ingro_brand import app_icon
from ingro_brand.ventana import barra_marca

from .zapata_widget import ZapataWidget


class MainWindow(QMainWindow):
    """Una sola zapata, sin proyecto (la ventana de proyectos está en `ventana_proyecto`)."""

    def __init__(self):
        super().__init__()
        self.setWindowTitle("Ingroma Fundar")
        self.setWindowIcon(app_icon())
        self.resize(1280, 860)

        self.zapata = ZapataWidget()
        self.estado = self.zapata.estado
        self.tabs = self.zapata.tabs

        central = QWidget()
        layout = QVBoxLayout(central)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(barra_marca("Ingroma Fundar", "Cálculo y dimensionamiento de fundaciones — CIRSOC 201-2025"))
        layout.addWidget(self.zapata)
        self.setCentralWidget(central)
