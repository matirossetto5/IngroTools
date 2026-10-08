"""Pestaña «Otras estructuras» (PySide6): equipos sobre techo, parapetos, voladizos y aleros adosados
(CIRSOC 102-25, Arts. 4.5.1, 4.8, 2.4.4/2.4.5 y 5.6 a 5.9). Usa `gui.ejecutar_otras_estructuras`
(núcleo sin UI). Cada elemento muestra solo sus datos; se recalcula sola al editar."""

from __future__ import annotations

import argparse
import logging

from PySide6.QtCore import QTimer, Qt
from PySide6.QtGui import QColor, QFont
from PySide6.QtWidgets import (
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from gui.ejecutar_otras_estructuras import (
    MODOS,
    ErrorEntrada,
    FilaOE,
    calcular_resultados_oe,
    generar_reporte_oe,
)

from ..widgets.formulario import DEFECTOS_VIENTO, FormularioBase

logger = logging.getLogger(__name__)

RETARDO_MS = 200
FORMAS = {"dos_aguas": "A dos aguas (o plana)", "cuatro_aguas": "A cuatro aguas"}
DEFECTOS = {
    "modo": MODOS["equipo"], "altura": "10", "theta": "3", "forma": FORMAS["dos_aguas"], "normal_cumbrera": "20",
    "area": "2", "zona_pared": "4", "zona_cubierta": "2",
    "b": "20", "l": "40", "af": "6", "ar": "8", "area_pared_equipo": "6",
    "altura_parapeto": "1.0", "hc_he": "0.7", "g": "",
    **DEFECTOS_VIENTO,
}
COLUMNAS = ["Concepto", "Coef.", "Valor", "Fuente"]
SECCIONES = ("SPRFV", "C&R", "Control")


def _fmt_valor(f: FilaOE) -> str:
    return f"{f.valor:.2f} kN" if f.unidad == "kN" else f"{f.valor:+.0f} {f.unidad}"


class OtrasEstructurasPage(FormularioBase):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._ultimo = None
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(RETARDO_MS)
        self._timer.timeout.connect(self.actualizar)

        layout = QHBoxLayout(self)
        layout.addWidget(self._build_formulario())
        layout.addWidget(self._build_resultados(), 1)
        self.restablecer(avisar=False)
        self._campos["modo"].currentIndexChanged.connect(self._mostrar_grupos)
        self.conectar_cambios(lambda *_: self._timer.start())
        self._mostrar_grupos()
        self.actualizar()

    # ---------------------------------------------------------------- formulario
    def _grupo(self, titulo: str) -> tuple[QGroupBox, QFormLayout]:
        g = QGroupBox(titulo)
        f = QFormLayout(g)
        f.setRowWrapPolicy(QFormLayout.WrapLongRows)
        return g, f

    def _build_formulario(self) -> QWidget:
        top = QFormLayout()
        top.setRowWrapPolicy(QFormLayout.WrapLongRows)
        top.addRow("Elemento", self._combo("modo", list(MODOS.values())))

        self.g_edificio, f = self._grupo("Edificio de apoyo")
        f.addRow("h: altura media de cubierta [m]", self._texto("altura"))
        f.addRow("θ de la cubierta [°]", self._texto("theta"))

        self.g_cubierta, f = self._grupo("Cubierta y zonas (GCp del Cap. 5, h ≤ 20 m)")
        f.addRow("Forma de cubierta", self._combo("forma", list(FORMAS.values())))
        f.addRow("Dimensión del edificio paralela al viento [m]", self._texto("normal_cumbrera"))
        f.addRow("Área efectiva de viento [m²]", self._texto("area"))
        f.addRow("Zona de pared donde está el elemento", self._combo("zona_pared", ["4", "5"]))
        f.addRow("Zona de cubierta donde está el elemento", self._combo("zona_cubierta", ["1", "2", "3"]))

        self.g_equipo, f = self._grupo("Equipo sobre techo (Art. 4.5.1)")
        f.addRow("B: dimensión horizontal del edificio normal al viento [m]", self._texto("b"))
        f.addRow("L: dimensión horizontal del edificio paralela al viento [m]", self._texto("l"))
        f.addRow("Af: área proyectada vertical del equipo [m²]", self._texto("af"))
        f.addRow("Ar: área proyectada horizontal del equipo [m²]", self._texto("ar"))
        f.addRow("Área de cada pared del equipo (Art. 5.8) [m²]", self._texto("area_pared_equipo"))

        self.g_parapeto, f = self._grupo("Parapeto")
        f.addRow("Altura del parapeto [m]", self._texto("altura_parapeto"))

        self.g_alero, f = self._grupo("Alero adosado (Art. 5.9)")
        f.addRow("hc/he: altura en el borde exterior / en el borde adosado", self._texto("hc_he"))

        viento = QFormLayout()
        viento.setRowWrapPolicy(QFormLayout.WrapLongRows)
        self.agregar_bloque_viento(viento, con_abertura=False)
        viento.addRow("Forzar factor de ráfaga G (vacío = 0,85, rígido)", self._texto("g"))

        restablecer = QPushButton("Restablecer valores")
        restablecer.clicked.connect(self.restablecer)
        exportar = QPushButton("Exportar reporte (texto)…")
        exportar.clicked.connect(self.exportar_texto)
        cuerpo = QWidget()
        lay = QVBoxLayout(cuerpo)
        titulo = QLabel("Datos de entrada")
        titulo.setStyleSheet("font-weight: bold; font-size: 14px;")
        lay.addWidget(titulo)
        lay.addLayout(top)
        for g in (self.g_edificio, self.g_cubierta, self.g_equipo, self.g_parapeto, self.g_alero):
            lay.addWidget(g)
        lay.addLayout(viento)
        lay.addWidget(restablecer)
        lay.addWidget(exportar)
        lay.addStretch(1)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(cuerpo)
        scroll.setMinimumWidth(450)
        scroll.setMaximumWidth(540)
        return scroll

    def _modo(self) -> str:
        return next(k for k, v in MODOS.items() if v == self.valor("modo"))

    def _mostrar_grupos(self) -> None:
        m = self._modo()
        self.g_cubierta.setVisible(m in ("parapeto", "voladizo", "alero"))
        for clave in ("forma", "normal_cumbrera", "zona_pared", "zona_cubierta"):
            self._campos[clave].setEnabled(m in ("parapeto", "voladizo"))
        self.g_equipo.setVisible(m == "equipo")
        self.g_parapeto.setVisible(m == "parapeto")
        self.g_alero.setVisible(m == "alero")
        self._campos["theta"].setEnabled(m != "equipo" and m != "alero")

    def _build_resultados(self) -> QWidget:
        self.tabs = QTabWidget()
        self.resumen = QLabel("")
        self.resumen.setWordWrap(True)
        self.resumen.setStyleSheet("padding: 4px; font-size: 13px;")
        self.tabla = QTableWidget(0, len(COLUMNAS))
        self.tabla.setHorizontalHeaderLabels(COLUMNAS)
        self.tabla.setEditTriggers(QTableWidget.NoEditTriggers)
        self.tabla.verticalHeader().setVisible(False)
        self.tabla.setWordWrap(True)
        self.nota = QLabel("")
        self.nota.setWordWrap(True)
        self.nota.setStyleSheet("color: #b45309;")
        pagina = QWidget()
        lay = QVBoxLayout(pagina)
        lay.addWidget(self.resumen)
        lay.addWidget(self.tabla, 1)
        lay.addWidget(self.nota)
        self.tabs.addTab(pagina, "Resultados")
        self.reporte = QPlainTextEdit()
        self.reporte.setReadOnly(True)
        self.reporte.setLineWrapMode(QPlainTextEdit.NoWrap)
        fuente = QFont("Consolas")
        fuente.setStyleHint(QFont.Monospace)
        fuente.setPointSize(10)
        self.reporte.setFont(fuente)
        self.tabs.addTab(self.reporte, "Reporte / memoria de cálculo")
        return self.tabs

    # ---------------------------------------------------------------- lectura
    def armar_args(self) -> argparse.Namespace:
        forma = next(k for k, v in FORMAS.items() if v == self.valor("forma"))
        return argparse.Namespace(
            modo=self._modo(), forma=forma,
            altura=self._leer_float("altura", "h"), theta=self._leer_float("theta", "θ"),
            normal_cumbrera=self._leer_float("normal_cumbrera", "Dimensión paralela al viento"),
            area=self._leer_float("area", "Área efectiva"),
            zona_pared=self.valor("zona_pared"), zona_cubierta=self.valor("zona_cubierta"),
            b=self._leer_float("b", "B"), l=self._leer_float("l", "L"), af=self._leer_float("af", "Af"),
            ar=self._leer_float("ar", "Ar"), area_pared_equipo=self._leer_float("area_pared_equipo", "Área de pared"),
            altura_parapeto=self._leer_float("altura_parapeto", "Altura del parapeto"),
            hc_he=self._leer_float("hc_he", "hc/he"),
            g=self._leer_float_opcional("g", "Factor de ráfaga G"),
            v=self._leer_float("v", "Velocidad básica del viento"), exposicion=self.valor("exposicion"),
            clasificacion=self.valor("clasificacion"), kzt=self._leer_float("kzt", "Factor topográfico Kzt"),
            altitud=self._leer_float("altitud", "Altitud"))

    def restablecer(self, avisar: bool = True) -> None:
        for clave, valor in DEFECTOS.items():
            if clave in self._campos:
                self.poner(clave, valor)
        if avisar:
            self.actualizar()

    # ---------------------------------------------------------------- cálculo
    def actualizar(self) -> None:
        """Recalcula con el formulario actual; datos inválidos se muestran como aviso, no como excepción."""
        self._timer.stop()
        try:
            args = self.armar_args()
            self._ultimo = calcular_resultados_oe(args)
            reporte = generar_reporte_oe(args)
        except ErrorEntrada as exc:
            self._ultimo = None
            self._sin_resultado(self.mensaje_error(exc))
            return
        except Exception:  # noqa: BLE001 -- se dispara en cada tecla: nunca debe romper la interfaz
            logger.exception("Error inesperado en Otras estructuras")
            self._ultimo = None
            self._sin_resultado("Error inesperado: revisá los datos.")
            return
        r = self._ultimo
        self.resumen.setStyleSheet("padding: 4px; font-size: 13px;")
        texto = f"<b>qh = {r.qh:.0f} N/m²</b> · G = {r.g:g}"
        if r.q_extra:
            texto += f" · {r.q_extra[0]} = {r.q_extra[1]:.0f} N/m²"
        self.resumen.setText(texto)
        self._llenar(r.filas)
        self.nota.setText("\n".join(r.avisos))
        self.reporte.setPlainText(reporte)

    def _llenar(self, filas: list[FilaOE]) -> None:
        self.tabla.setRowCount(len(filas))
        for i, f in enumerate(filas):
            coef = f"{f.coef:+.2f}" if f.coef is not None else "—"
            for c, v in enumerate([f"[{f.seccion}] {f.concepto}", coef, _fmt_valor(f), f.ref]):
                item = QTableWidgetItem(v)
                if c in (1, 2):
                    item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
                if f.seccion == "C&R":
                    item.setBackground(QColor(244, 247, 251))
                self.tabla.setItem(i, c, item)
        self.tabla.resizeColumnsToContents()
        self.tabla.resizeRowsToContents()

    def _sin_resultado(self, mensaje: str) -> None:
        self.resumen.setStyleSheet("padding: 4px; font-size: 13px; color: #b45309;")
        self.resumen.setText(mensaje.replace("\n", " "))
        self.tabla.setRowCount(0)
        self.nota.setText("")
        self.reporte.setPlainText(mensaje)

    def exportar_texto(self) -> None:
        if self._ultimo is None:
            QMessageBox.information(self, "Exportar", "Completá datos válidos antes de exportar.")
            return
        ruta, _ = QFileDialog.getSaveFileName(self, "Exportar reporte de otras estructuras",
                                              "reporte_otras_estructuras.txt", "Texto (*.txt)")
        if not ruta:
            return
        try:
            with open(ruta, "w", encoding="utf-8") as f:
                f.write(self.reporte.toPlainText())
        except OSError as exc:
            QMessageBox.critical(self, "No se pudo guardar", str(exc))
            return
        QMessageBox.information(self, "Reporte exportado", f"Se guardó el reporte en:\n{ruta}")
