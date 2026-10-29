from __future__ import annotations

from PySide6.QtGui import QAction
from PySide6.QtWidgets import (
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from ingro_brand import app_icon, wordmark_pixmap
from ingro_brand.archivo_datos import GestorDatos
from ingrohydra.reporte import mathmarkup as mk
from ingrohydra.reporte import memoria as memoria_mod
from ingrohydra.reporte import word as word_mod

from .pages.bajantes_page import BajantesPage
from .pages.canales_page import CanalesPage
from .pages.conductales_page import ConductalesPage
from .pages.presion_page import PresionPage
from .widgets.identificacion import IdentificacionBar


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
        layout.addWidget(self._build_brand_bar())
        layout.addWidget(self.identificacion)
        layout.addWidget(self.tabs)
        self.setCentralWidget(central)
        self._build_menu()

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

    # ------------------------------------------------- memoria completa (3 pestañas)
    def _build_menu(self) -> None:
        menu = self.menuBar().addMenu("Archivo")
        # Guardar/abrir los datos de entrada de las 4 pestañas (antes solo se exportaba la memoria).
        self.gestor_datos = GestorDatos(
            "Ingrohydra",
            lambda: {self.tabs.tabText(i): self.tabs.widget(i) for i in range(self.tabs.count())},
            self.identificacion)
        self.gestor_datos.instalar(self, menu)
        accion_txt = QAction("Exportar memoria completa (.txt)…", self)
        accion_txt.triggered.connect(self._exportar_txt)
        accion_word = QAction("Exportar memoria completa (Word .docx)…", self)
        accion_word.triggered.connect(self._exportar_word)
        menu.addAction(accion_txt)
        menu.addAction(accion_word)

    def _memorias_calculadas(self) -> list[tuple[str, list]]:
        """(nombre, segmentos) de cada pestaña que ya tiene un cálculo."""
        canales, bajantes, conductales = (self.tabs.widget(i) for i in range(3))
        candidatas = (
            ("Canal", canales._ultimo_segmentos),
            ("Bajantes", bajantes._ultimos_segmentos),
            ("Conductales", conductales._ultimos_segmentos),
        )
        return [(nombre, segmentos) for nombre, segmentos in candidatas if segmentos]

    def _exportar_txt(self) -> None:
        memorias = self._memorias_calculadas()
        if not memorias:
            QMessageBox.information(self, "Sin datos", "Primero ejecutá un cálculo.")
            return
        ruta, _ = QFileDialog.getSaveFileName(
            self, "Exportar memoria completa", "memoria_ingrohydra.txt", "Texto (*.txt)")
        if not ruta:
            return
        texto = "\n\n\n".join(segmentos_a_texto(seg) for _, seg in memorias)
        with open(ruta, "w", encoding="utf-8") as fh:
            fh.write(texto)
        QMessageBox.information(self, "Memoria exportada", f"Guardada en:\n{ruta}")

    def _exportar_word(self) -> None:
        if not word_mod.DISPONIBLE:
            QMessageBox.warning(
                self, "Falta python-docx",
                "La exportación a Word requiere el paquete 'python-docx'.\n"
                "Instalar con:  pip install python-docx")
            return
        memorias = self._memorias_calculadas()
        if not memorias:
            QMessageBox.information(self, "Sin datos", "Primero ejecutá un cálculo.")
            return
        ruta, _ = QFileDialog.getSaveFileName(
            self, "Exportar memoria completa", "memoria_ingrohydra.docx", "Word (*.docx)")
        if not ruta:
            return
        try:
            word_mod.exportar(memorias, ruta)
        except Exception as exc:  # noqa: BLE001 -- se muestra tal cual al usuario
            QMessageBox.critical(self, "No se pudo exportar", str(exc))
            return
        QMessageBox.information(self, "Memoria exportada", f"Guardada en:\n{ruta}")
