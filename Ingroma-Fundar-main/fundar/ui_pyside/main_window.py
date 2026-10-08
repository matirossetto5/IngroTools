from __future__ import annotations

from PySide6.QtWidgets import QHBoxLayout, QLabel, QMainWindow, QVBoxLayout, QWidget

from ingro_brand import app_icon, wordmark_pixmap

from .panel_zapata import PanelZapata


class MainWindow(QMainWindow):
    """Ventana de una zapata aislada suelta (sin proyecto); la app completa con
    proyectos es `proyectos.AplicacionFundar`."""

    def __init__(self):
        super().__init__()
        self.setWindowTitle("Ingroma Fundar")
        self.setWindowIcon(app_icon())
        self.resize(1280, 860)

        self.panel = PanelZapata()
        self.estado = self.panel.estado
        self.tabs = self.panel.tabs

        central = QWidget()
        layout = QVBoxLayout(central)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(barra_de_marca())
        layout.addWidget(self.panel)
        self.setCentralWidget(central)


def barra_de_marca() -> QWidget:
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
