from __future__ import annotations

from PySide6.QtWidgets import QComboBox, QHBoxLayout, QLabel, QMainWindow, QTabWidget, QVBoxLayout, QWidget

from ingro_brand import app_icon, wordmark_pixmap
from ingro_brand.archivo_datos import GestorDatos
from reportes import unidades as un

from .pages.cartel_page import CartelPage
from .pages.cubierta_aislada_page import CubiertaAisladaPage
from .pages.cubiertas_curvas_page import CubiertasCurvasPage
from .pages.edificio_cr_page import EdificioCrPage
from .pages.edificio_sprfv_page import EdificioSprfvPage
from .pages.otras_estructuras_page import OtrasEstructurasPage
from .pages.paneles_solares_page import PanelesSolaresPage
from .pages.silos_page import SilosPage


class MainWindow(QMainWindow):
    """Una pestaña por tipología: SPRFV y C&R de edificio, cartel, cubierta aislada, silos y tanques, paneles solares y
    otras estructuras (equipos sobre techo, parapetos, voladizos y aleros). Una tipología nueva se suma acá."""

    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("Ingrowind")
        self.setWindowIcon(app_icon())
        self.resize(1360, 860)

        self.tabs = QTabWidget()
        self.edificio = EdificioSprfvPage()
        self.tabs.addTab(self.edificio, "Edificio — SPRFV")
        self.edificio_cr = EdificioCrPage()
        # «&&» = un «&» literal (un solo «&» se leería como atajo de teclado y mostraría «CR»)
        self.tabs.addTab(self.edificio_cr, "Edificio — C&&R")
        self.cartel = CartelPage()
        self.tabs.addTab(self.cartel, "Cartel")
        self.cubierta_aislada = CubiertaAisladaPage()
        self.tabs.addTab(self.cubierta_aislada, "Cubierta aislada")
        self.curvas = CubiertasCurvasPage()
        self.tabs.addTab(self.curvas, "Cubiertas curvas")
        self.silos = SilosPage()
        self.tabs.addTab(self.silos, "Silos y tanques")
        self.paneles = PanelesSolaresPage()
        self.tabs.addTab(self.paneles, "Paneles solares")
        self.otras = OtrasEstructurasPage()
        self.tabs.addTab(self.otras, "Otras estructuras")

        central = QWidget()
        layout = QVBoxLayout(central)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self._build_brand_bar())
        layout.addWidget(self.tabs, 1)
        self.setCentralWidget(central)
        self._build_menu()

    def _build_menu(self) -> None:
        """Archivo > Guardar/Abrir datos: los datos de entrada de las 8 pestañas en un solo archivo
        (los resultados no se guardan: se recalculan con «Calcular»)."""
        menu = self.menuBar().addMenu("Archivo")
        self.gestor_datos = GestorDatos(
            "Ingrowind",
            lambda: {self.tabs.tabText(i): self.tabs.widget(i) for i in range(self.tabs.count())})
        self.gestor_datos.instalar(self, menu)

    def _build_brand_bar(self) -> QWidget:
        bar = QWidget()
        bar.setObjectName("brandBar")
        logo = QLabel()
        pixmap = wordmark_pixmap(26)
        if not pixmap.isNull():
            logo.setPixmap(pixmap)
        producto = QLabel("Ingrowind")
        producto.setStyleSheet("color: #64738a; font-weight: 600; padding-left: 10px;")
        sub = QLabel("Acción del viento sobre construcciones — CIRSOC 102-25")
        sub.setStyleSheet("color: #9aa5b1; padding-left: 12px;")
        row = QHBoxLayout(bar)
        row.setContentsMargins(16, 10, 16, 10)
        row.addWidget(logo)
        row.addWidget(producto)
        row.addWidget(sub)
        row.addStretch()
        unidad = QLabel("Presiones en")
        unidad.setStyleSheet("color: #64738a;")
        self.combo_unidad = QComboBox()
        self.combo_unidad.addItems(list(un.UNIDADES))
        self.combo_unidad.setCurrentText(un.actual())
        self.combo_unidad.setToolTip("Unidad con la que se rotulan los gráficos y las tarjetas. tn y kg son fuerza "
                                     "(1 kgf = 9,80665 N). La memoria de cálculo sigue en kN/m².")
        self.combo_unidad.currentTextChanged.connect(self._on_unidad)
        row.addWidget(unidad)
        row.addWidget(self.combo_unidad)
        return bar

    def _on_unidad(self, nombre: str) -> None:
        """Cambia la unidad de presión y redibuja todas las pestañas (gráficos y tarjetas)."""
        un.poner(nombre)
        for i in range(self.tabs.count()):
            pagina = self.tabs.widget(i)
            redibujar = getattr(pagina, "actualizar_vistas", None) or getattr(pagina, "actualizar", None)
            if redibujar is not None:
                redibujar()
