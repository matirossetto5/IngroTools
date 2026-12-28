from __future__ import annotations

from PySide6.QtWidgets import (
    QMainWindow,
    QMessageBox,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from ingro_brand import app_icon
from ingro_brand.archivo_datos import GestorDatos
from ingro_brand.ventana import IdentificacionBar, barra_marca, exportar_memoria, instalar_exportar_en_menu
from ingrohydra.reporte import comun as reporte_comun
from ingrohydra.reporte import mathmarkup as mk
from ingrohydra.reporte import memoria as memoria_mod

from .pages.bajantes_page import BajantesPage
from .pages.canales_page import CanalesPage
from .pages.conductales_page import ConductalesPage
from .pages.presion_page import PresionPage


def segmentos_a_texto(segmentos) -> str:
    """Segmentos (etiqueta, texto) de una memoria -> texto plano."""
    return "\n".join(
        mk.to_plain(t) if tag in memoria_mod.MATH_TAGS else t for tag, t in segmentos)


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Ingrohydra")
        self.setWindowIcon(app_icon())
        self.resize(1200, 820)

        self.identificacion = IdentificacionBar()
        self.tabs = QTabWidget()
        self.tabs.addTab(CanalesPage(identificacion=self.identificacion.datos), "Canales")
        self.tabs.addTab(BajantesPage(identificacion=self.identificacion.datos), "Bajantes")
        self.tabs.addTab(ConductalesPage(identificacion=self.identificacion.datos), "Conductales")
        self.tabs.addTab(PresionPage(identificacion=self.identificacion.datos), "Presión")

        central = QWidget()
        layout = QVBoxLayout(central)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(barra_marca("Ingrohydra"))
        layout.addWidget(self.identificacion)
        layout.addWidget(self.tabs)
        self.setCentralWidget(central)
        self._build_menu()

    def closeEvent(self, event) -> None:
        event.setAccepted(self.gestor_datos.confirmar_cierre(self))

    # ------------------------------------------------- memoria completa (4 pestañas)
    def _build_menu(self) -> None:
        menu = self.menuBar().addMenu("Archivo")
        # Guardar/abrir los datos de entrada de las 4 pestañas.
        self.gestor_datos = GestorDatos(
            "Ingrohydra",
            lambda: {self.tabs.tabText(i): self.tabs.widget(i) for i in range(self.tabs.count())},
            self.identificacion)
        self.gestor_datos.instalar(self, menu)
        instalar_exportar_en_menu(self, menu, self.memoria_completa, "memoria_ingrohydra")
        menu.addSeparator()
        menu.addAction("Salir", self.close)

    def _memorias_calculadas(self) -> list[tuple[str, list]]:
        """(nombre, segmentos) de cada pestaña que ya tiene un cálculo."""
        canales, bajantes, conductales, presion = (self.tabs.widget(i) for i in range(4))
        candidatas = (
            ("Canal", canales._ultimo_segmentos),
            ("Bajantes", bajantes._ultimos_segmentos),
            ("Conductales", conductales._ultimos_segmentos),
            ("Presión", presion._ultimos_segmentos),
        )
        return [(nombre, segmentos) for nombre, segmentos in candidatas if segmentos]

    def memoria_completa(self):
        """Todas las pestañas con cálculo en un solo documento (None si no hay ninguna)."""
        memorias = self._memorias_calculadas()
        if not memorias:
            return None
        paginas = dict(zip(("Canal", "Bajantes", "Conductales", "Presión"),
                           (self.tabs.widget(i) for i in range(4))))
        figuras = {nombre: paginas[nombre].figuras_memoria() for nombre, _ in memorias}
        return reporte_comun.memoria_completa(memorias, self.identificacion.datos(), figuras=figuras)

    def _exportar(self, formato: str) -> None:
        memoria = self.memoria_completa()
        if memoria is None:
            QMessageBox.information(self, "Sin datos", "Primero ejecutá un cálculo.")
            return
        exportar_memoria(self, memoria, formato, "memoria_ingrohydra")

    def _exportar_pdf(self) -> None:
        self._exportar("pdf")

    def _exportar_txt(self) -> None:
        self._exportar("txt")

    def _exportar_word(self) -> None:
        self._exportar("docx")
