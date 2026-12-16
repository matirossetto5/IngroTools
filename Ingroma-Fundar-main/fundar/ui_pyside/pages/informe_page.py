"""Pestaña "Informe" (PySide6): memoria de cálculo completa (cada verificación con su
desarrollo, combinaciones críticas, recomendaciones) y exportación a PDF y Word.
Migración de `fundar/ui/app.py::_render_informe` y los botones de exportar.

Armar el informe cuesta (renderiza decenas de fórmulas), así que solo se re-renderiza
cuando la pestaña está visible: si el resultado cambia estando en otra pestaña, queda
marcado y se arma al volver."""

from __future__ import annotations

from PySide6.QtCore import QUrl
from PySide6.QtGui import QImage, QTextDocument
from PySide6.QtWidgets import (
    QFileDialog,
    QHBoxLayout,
    QMessageBox,
    QPushButton,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from ...reporte.memoria import memoria_pdf, memoria_txt
from ...reporte.memoria_docx import memoria_docx
from ..dialogos import exportar_docx_con_autoinstall
from ..estado import EstadoFundacion
from ..informe_html import construir_html

PLACEHOLDER = (
    "<p style='color:#6b7280; margin:24px'>Cargá los datos y las hipótesis: el informe se "
    "calcula solo.<br>Acá vas a ver el informe completo con cada verificación, su "
    "desarrollo, las combinaciones críticas y las recomendaciones.</p>")


class InformePage(QWidget):
    def __init__(self, estado: EstadoFundacion, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._estado = estado
        self._sucio = True

        self.browser = QTextBrowser()
        self.browser.setOpenLinks(False)

        self.boton_pdf = QPushButton("Exportar PDF…")
        self.boton_word = QPushButton("Exportar Word…")
        self.boton_txt = QPushButton("Exportar texto…")
        self.boton_pdf.clicked.connect(self._exportar_pdf)
        self.boton_word.clicked.connect(self._exportar_word)
        self.boton_txt.clicked.connect(self._exportar_txt)
        fila = QHBoxLayout()
        fila.addStretch()
        fila.addWidget(self.boton_pdf)
        fila.addWidget(self.boton_word)
        fila.addWidget(self.boton_txt)

        layout = QVBoxLayout(self)
        layout.addWidget(self.browser, 1)
        layout.addLayout(fila)

        estado.resultado_cambiado.connect(self._on_resultado)
        self._on_resultado()

    # --------------------------------------------------------------- render
    def _on_resultado(self) -> None:
        hay = self._estado.resultado is not None
        self.boton_pdf.setEnabled(hay)
        self.boton_word.setEnabled(hay)
        self.boton_txt.setEnabled(hay)
        self._sucio = True
        if self.isVisible():
            self.refrescar()

    def showEvent(self, evento) -> None:
        super().showEvent(evento)
        if self._sucio:
            self.refrescar()

    def refrescar(self) -> None:
        """(Re)arma el informe a partir del resultado actual."""
        self._sucio = False
        rz = self._estado.resultado
        if rz is None:
            mensaje = self._estado.mensaje
            self.browser.setHtml(
                f"<p style='color:#6b7280; margin:24px'><i>{mensaje}</i></p>" if mensaje
                else PLACEHOLDER)
            return
        informe = construir_html(rz)
        documento = self.browser.document()
        documento.clear()
        for nombre, png in informe.recursos.items():
            imagen = QImage()
            imagen.loadFromData(png)
            documento.addResource(QTextDocument.ImageResource, QUrl(nombre), imagen)
        self.browser.setHtml(informe.html)

    # -------------------------------------------------------------- exportar
    def _nombre_base(self) -> str:
        return (self._estado.nombre_fundacion or "zapata").replace(" ", "_")

    def _meta(self) -> dict:
        return {**self._estado.meta_proyecto, "fundacion": self._estado.nombre_fundacion}

    def _exportar_pdf(self) -> None:
        rz = self._estado.resultado
        if rz is None:
            return
        ruta, _ = QFileDialog.getSaveFileName(
            self, "Exportar memoria", f"memoria_{self._nombre_base()}.pdf", "PDF (*.pdf)")
        if not ruta:
            return
        try:
            memoria_pdf(rz, ruta, self._meta())
        except Exception as exc:  # noqa: BLE001 -- se informa al usuario
            QMessageBox.critical(self, "PDF", f"No se pudo generar el PDF:\n{exc}")
            return
        QMessageBox.information(self, "PDF", f"Memoria guardada en:\n{ruta}")

    def _exportar_txt(self) -> None:
        rz = self._estado.resultado
        if rz is None:
            return
        ruta, _ = QFileDialog.getSaveFileName(
            self, "Exportar memoria", f"memoria_{self._nombre_base()}.txt", "Texto (*.txt)")
        if not ruta:
            return
        try:
            memoria_txt(rz, ruta, self._meta())
        except Exception as exc:  # noqa: BLE001 -- se informa al usuario
            QMessageBox.critical(self, "Texto", f"No se pudo guardar la memoria:\n{exc}")
            return
        QMessageBox.information(self, "Texto", f"Memoria guardada en:\n{ruta}")

    def _exportar_word(self) -> None:
        rz = self._estado.resultado
        if rz is None:
            return
        ruta, _ = QFileDialog.getSaveFileName(
            self, "Exportar memoria", f"memoria_{self._nombre_base()}.docx", "Word (*.docx)")
        if not ruta:
            return
        exportar_docx_con_autoinstall(
            self, lambda: memoria_docx(rz, ruta, self._meta()),
            exito=lambda: QMessageBox.information(self, "Word", f"Memoria guardada en:\n{ruta}"))
