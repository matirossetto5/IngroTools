from __future__ import annotations

from PySide6.QtWidgets import QHBoxLayout, QLabel, QMainWindow, QTabWidget, QVBoxLayout, QWidget

from ingro_brand import app_icon, wordmark_pixmap

from .pages.bajantes_page import BajantesPage
from .pages.canales_page import CanalesPage
from .pages.conductales_page import ConductalesPage


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Ingrohydra")
        self.setWindowIcon(app_icon())
        self.resize(1200, 820)

        self.tabs = QTabWidget()
        self.tabs.addTab(CanalesPage(), "Canales")
        self.tabs.addTab(BajantesPage(), "Bajantes")
        self.tabs.addTab(ConductalesPage(), "Conductales")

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
        producto = QLabel("Ingrohydra")
        producto.setStyleSheet("color: #64738a; font-weight: 600; padding-left: 10px;")
        row = QHBoxLayout(bar)
        row.setContentsMargins(16, 10, 16, 10)
        row.addWidget(logo)
        row.addWidget(producto)
        row.addStretch()
        return bar
