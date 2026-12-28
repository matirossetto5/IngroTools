from __future__ import annotations

import re

from PySide6.QtGui import QAction
from PySide6.QtWidgets import QComboBox, QLabel, QMainWindow, QMessageBox, QTabWidget, QVBoxLayout, QWidget

from ingro_brand import app_icon
from ingro_brand.archivo_datos import GestorDatos
from ingro_brand.ventana import IdentificacionBar, barra_marca, instalar_exportar_en_menu
from reportes import memoria_comun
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
        self.identificacion = IdentificacionBar()
        layout.addWidget(self._build_brand_bar())
        layout.addWidget(self.identificacion)
        layout.addWidget(self.tabs, 1)
        self.setCentralWidget(central)
        self._build_menu()

    def closeEvent(self, event) -> None:
        event.setAccepted(self.gestor_datos.confirmar_cierre(self))

    def _build_menu(self) -> None:
        """Archivo > Guardar/Abrir datos: los datos de entrada de las 8 pestañas en un solo archivo
        (los resultados no se guardan: se recalculan con «Calcular»)."""
        menu = self.menuBar().addMenu("Archivo")
        self.gestor_datos = GestorDatos(
            "Ingrowind",
            lambda: {self.tabs.tabText(i): self.tabs.widget(i) for i in range(self.tabs.count())},
            self.identificacion)
        self.gestor_datos.instalar(self, menu)
        pdf = QAction("Exportar memoria (PDF)…", self)
        pdf.triggered.connect(self._exportar_pdf)
        menu.addAction(pdf)
        instalar_exportar_en_menu(self, menu, self.memoria_actual, "memoria_ingrowind", ("docx", "txt"))
        menu.addSeparator()
        menu.addAction("Salir", self.close)

    def _exportar_pdf(self) -> None:
        """PDF de la pestaña abierta, por el motor común (pide los datos de obra, como el botón de la pestaña)."""
        pagina = self.tabs.currentWidget()
        if hasattr(pagina, "exportar_pdf"):
            pagina.exportar_pdf()
        else:
            QMessageBox.information(self, "Exportar", "Esta pestaña todavía no tiene memoria en PDF.")

    def memoria_actual(self):
        """Memoria de la pestaña abierta en el formato común (PDF, Word y texto). None si todavía no hay cálculo."""
        pagina = self.tabs.currentWidget()
        if hasattr(pagina, "memoria_comun"):         # con las vistas 3D en su paso
            return pagina.memoria_comun(self.identificacion.proyecto())
        reporte = getattr(pagina, "reporte", None)
        texto = reporte.toPlainText() if reporte is not None else ""
        if not re.search(r"^\d+\.\s", texto, re.MULTILINE):
            return None
        titulo = self.tabs.tabText(self.tabs.currentIndex()).replace("&&", "&")
        datos = pagina.datos_formulario() if hasattr(pagina, "datos_formulario") else []
        resultados = [(t.leyenda.text(), t.valor.text()) for t in getattr(pagina, "tarjetas", {}).values()]
        return memoria_comun.memoria_de_texto(titulo, texto, datos, resultados, self.identificacion.proyecto())

    def _build_brand_bar(self) -> QWidget:
        bar = barra_marca("Ingrowind", "Acción del viento sobre construcciones — CIRSOC 102-25")
        row = bar.layout()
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
