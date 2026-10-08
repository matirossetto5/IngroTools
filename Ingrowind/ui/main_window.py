"""Ventana principal de Ingrowind (PySide6): barra de marca + una pestaña por tipología.

Cada tipología con núcleo de cálculo en ``viento102/`` tiene su pestaña: SPRFV y C&R de Edificio, Cartel,
Cubierta aislada, Paneles solares, Silos y tanques y Otras estructuras (accesorios sobre edificios; ver
ESTADO_PROYECTO.md)."""

from __future__ import annotations

from PySide6.QtWidgets import QHBoxLayout, QLabel, QMainWindow, QTabWidget, QVBoxLayout, QWidget

from ingro_brand import app_icon, wordmark_pixmap

from .pages.cartel_page import CartelPage
from .pages.cr_edificio_page import CREdificioPage
from .pages.cubierta_aislada_page import CubiertaAisladaPage
from .pages.edificio_page import EdificioPage
from .pages.otras_estructuras_page import OtrasEstructurasPage
from .pages.paneles_solares_page import PanelesSolaresPage
from .pages.silos_tanques_page import SilosTanquesPage


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("Ingrowind — CIRSOC 102-25")
        self.setWindowIcon(app_icon())
        self.resize(1280, 820)
        self.tabs = QTabWidget()
        self.edificio = EdificioPage()
        self.tabs.addTab(self.edificio, "SPRFV de Edificio")
        self.cr_edificio = CREdificioPage()
        self.tabs.addTab(self.cr_edificio, "C&R de Edificio")
        self.cartel = CartelPage()
        self.tabs.addTab(self.cartel, "Cartel")
        self.cubierta_aislada = CubiertaAisladaPage()
        self.tabs.addTab(self.cubierta_aislada, "Cubierta aislada")
        self.paneles = PanelesSolaresPage()
        self.tabs.addTab(self.paneles, "Paneles solares")
        self.silos = SilosTanquesPage()
        self.tabs.addTab(self.silos, "Silos y tanques")
        self.otras = OtrasEstructurasPage()
        self.tabs.addTab(self.otras, "Otras estructuras")

        central = QWidget()
        layout = QVBoxLayout(central)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self._barra_de_marca())
        layout.addWidget(self.tabs, 1)
        self.setCentralWidget(central)

    @staticmethod
    def _barra_de_marca() -> QWidget:
        bar = QWidget()
        bar.setObjectName("brandBar")
        logo = QLabel()
        pixmap = wordmark_pixmap(26)
        if not pixmap.isNull():
            logo.setPixmap(pixmap)
        producto = QLabel("Ingrowind")
        producto.setStyleSheet("color: #64738a; font-weight: 600; padding-left: 10px;")
        subtitulo = QLabel("Acción del viento sobre construcciones — CIRSOC 102-25")
        subtitulo.setStyleSheet("color: #9aa5b1; padding-left: 12px;")
        fila = QHBoxLayout(bar)
        fila.setContentsMargins(16, 10, 16, 10)
        fila.addWidget(logo)
        fila.addWidget(producto)
        fila.addWidget(subtitulo)
        fila.addStretch()
        return bar
