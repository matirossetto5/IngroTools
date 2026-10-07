from __future__ import annotations

from PySide6.QtWidgets import QHBoxLayout, QLabel, QMainWindow, QTabWidget, QVBoxLayout, QWidget

from ingro_brand import app_icon, wordmark_pixmap

from .estado import ERROR, FALLA, OK, EstadoFundacion
from .pages.cargas_page import CargasPage
from .pages.computos_page import ComputosPage
from .pages.datos_page import DatosPage
from .pages.vista3d_page import Vista3DPage
from .pages.placeholder_page import PlaceholderPage


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Ingroma Fundar")
        self.setWindowIcon(app_icon())
        self.resize(1280, 860)

        # Estado compartido: todas las pestañas leen/escriben los mismos datos y
        # ven el mismo resultado (ver estado.py).
        self.estado = EstadoFundacion()
        self.tabs = QTabWidget()
        self.tabs.addTab(CargasPage(self.estado), "Cargas")
        self.tabs.addTab(DatosPage(self.estado), "Geometría y datos")
        self.tabs.addTab(Vista3DPage(self.estado), "Vista 3D")
        self.tabs.addTab(ComputosPage(self.estado), "Cómputos")
        self.tabs.addTab(PlaceholderPage("Informe"), "Informe")

        central = QWidget()
        layout = QVBoxLayout(central)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self._build_brand_bar())
        layout.addWidget(self.tabs)
        layout.addWidget(self._build_barra_estado())
        self.setCentralWidget(central)
        self.estado.resultado_cambiado.connect(self._actualizar_barra_estado)
        self.estado.recalcular()

    def _build_barra_estado(self) -> QWidget:
        barra = QWidget()
        barra.setObjectName("statusBar")
        self._lbl_estado = QLabel("")
        self._lbl_estado.setStyleSheet("font-size: 14px; font-weight: bold;")
        self._lbl_detalle = QLabel("")
        self._lbl_detalle.setStyleSheet("color: #6b7280;")
        fila = QHBoxLayout(barra)
        fila.setContentsMargins(16, 6, 16, 6)
        fila.addWidget(self._lbl_estado)
        fila.addWidget(self._lbl_detalle, 1)
        return barra

    def _actualizar_barra_estado(self) -> None:
        e = self.estado
        color = {OK: "#15803d", FALLA: "#b91c1c", ERROR: "#b91c1c"}.get(e.nivel_estado, "#6b7280")
        self._lbl_estado.setText(e.texto_estado)
        self._lbl_estado.setStyleSheet(f"font-size: 14px; font-weight: bold; color: {color};")
        self._lbl_detalle.setText(e.mensaje)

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
