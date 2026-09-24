from __future__ import annotations

from PySide6.QtWidgets import QHBoxLayout, QLabel, QMainWindow, QTabWidget, QVBoxLayout, QWidget

from ingro_brand import app_icon, wordmark_pixmap

from .pages.cargas_page import CargasPage
from .pages.placeholder_page import PlaceholderPage


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Ingroma Fundar")
        self.setWindowIcon(app_icon())
        self.resize(1280, 860)

        self.tabs = QTabWidget()
        self.tabs.addTab(CargasPage(), "Cargas")
        self.tabs.addTab(
            PlaceholderPage("Geometría y datos"), "Geometría y datos")
        self.tabs.addTab(PlaceholderPage("Vista 3D"), "Vista 3D")
        self.tabs.addTab(PlaceholderPage("Cómputos"), "Cómputos")
        self.tabs.addTab(PlaceholderPage("Informe"), "Informe")

        central = QWidget()
        layout = QVBoxLayout(central)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self._build_brand_bar())
        layout.addWidget(self.tabs)
        self.setCentralWidget(central)

    def _build_brand_bar(self) -> QWidget:
        bar = QWidget()
        bar.setObjectName("brandBar")
        logo = QLabel()
        pixmap = wordmark_pixmap(26)
        if not pixmap.isNull():
            logo.setPixmap(pixmap)
        producto = QLabel("Ingroma Fundar")
        producto.setStyleSheet("color: #64738a; font-weight: 600; padding-left: 10px;")
        subtitulo = QLabel("Cálculo y dimensionamiento de fundaciones — CIRSOC 201-2025")
        subtitulo.setStyleSheet("color: #9aa5b1; padding-left: 12px;")
        row = QHBoxLayout(bar)
        row.setContentsMargins(16, 10, 16, 10)
        row.addWidget(logo)
        row.addWidget(producto)
        row.addWidget(subtitulo)
        row.addStretch()
        return bar
