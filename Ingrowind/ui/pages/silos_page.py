"""Pestaña «Silos y tanques» (PySide6): recipientes cilíndricos verticales aislados, agrupados o con
espaciamiento intermedio (CIRSOC 102-25, Art. 4.5.2 para el SPRFV y Art. 5.10 para C&R). Usa
`gui.ejecutar_silos` (núcleo sin UI). Se recalcula sola al editar."""

from __future__ import annotations

import argparse
import logging

from PySide6.QtCore import QTimer, Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QFileDialog,
    QFormLayout,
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

from gui.ejecutar_silos import (
    CASOS_AGRUPADO,
    ErrorEntrada,
    FilaSilo,
    calcular_resultados_silo,
    generar_reporte_silo,
)

from ..widgets.formulario import DEFECTOS_VIENTO, FormularioBase

logger = logging.getLogger(__name__)

RETARDO_MS = 200
ETIQUETA_CASO = list(CASOS_AGRUPADO.values())
DEFECTOS = {
    "diametro": "10", "altura": "15", "theta": "5", "s_d": "", "caso_agrupado": ETIQUETA_CASO[0],
    "abierto_arriba": "", "gcpi": "", "area": "20", "separacion_fondo": "", "g": "",
    **{k: v for k, v in DEFECTOS_VIENTO.items() if k != "altura_abertura"},
}
COLUMNAS = ["Elemento", "Coef.", "Valor", "Fuente"]
SECCIONES = (("SPRFV", "SPRFV"), ("C&R paredes", "C&&R paredes"),
             ("C&R cubierta", "C&&R cubierta"), ("C&R fondo", "C&&R fondo"))


def _tabla() -> QTableWidget:
    t = QTableWidget(0, len(COLUMNAS))
    t.setHorizontalHeaderLabels(COLUMNAS)
    t.setEditTriggers(QTableWidget.NoEditTriggers)
    t.verticalHeader().setVisible(False)
    return t


def _llenar(t: QTableWidget, filas: list[FilaSilo]) -> None:
    t.setRowCount(len(filas))
    for r, f in enumerate(filas):
        coef = f"{f.coef:+.2f}" if f.coef is not None else "—"
        ref = f.ref + (f"   ({f.detalle})" if f.detalle.startswith("fórmula") else "")
        for c, v in enumerate([f.elemento, coef, f"{f.valor:+.0f} {f.unidad}", ref]):
            item = QTableWidgetItem(v)
            if c in (1, 2):
                item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            t.setItem(r, c, item)
    t.resizeColumnsToContents()


class SilosPage(FormularioBase):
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
        self.conectar_cambios(lambda *_: self._timer.start())
        self.actualizar()

    def _build_formulario(self) -> QWidget:
        form = QFormLayout()
        form.setRowWrapPolicy(QFormLayout.WrapLongRows)
        form.addRow("Diámetro D [m] (≤ 40)", self._texto("diametro"))
        form.addRow("Altura de la pared H [m] (≤ 40; 0,25 ≤ H/D ≤ 4)", self._texto("altura"))
        form.addRow("Ángulo del techo θ [grados] (0 a 30)", self._texto("theta"))
        form.addRow("Espaciamiento centro a centro s/D (vacío = aislado; ≥ 2 aislado, ≤ 1,25 agrupado)",
                    self._texto("s_d"))
        form.addRow("Caso de silos agrupados (Fig. 5.10-4)", self._combo("caso_agrupado", ETIQUETA_CASO))
        form.addRow(self._check("abierto_arriba", "Abierto en la parte superior (GCpi por Ec. 5.10-5)"))
        form.addRow("GCpi [si es cerrado; vacío = 0, solo presión externa]", self._texto("gcpi"))
        form.addRow("Área efectiva de viento para C&&R [m²]", self._texto("area"))
        form.addRow("Separación del fondo al suelo C [m] (vacío = apoyado en el suelo)", self._texto("separacion_fondo"))
        self.agregar_bloque_viento(form, con_abertura=False)
        form.addRow("Forzar factor de ráfaga G (vacío = 0,85, rígido)", self._texto("g"))

        restablecer = QPushButton("Restablecer valores")
        restablecer.clicked.connect(self.restablecer)
        exportar = QPushButton("Exportar reporte (texto)…")
        exportar.clicked.connect(self.exportar_texto)
        cuerpo = QWidget()
        lay = QVBoxLayout(cuerpo)
        titulo = QLabel("Datos de entrada")
        titulo.setStyleSheet("font-weight: bold; font-size: 14px;")
        lay.addWidget(titulo)
        lay.addLayout(form)
        lay.addWidget(restablecer)
        lay.addWidget(exportar)
        lay.addStretch(1)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(cuerpo)
        scroll.setMinimumWidth(430)
        scroll.setMaximumWidth(520)
        return scroll

    def _build_resultados(self) -> QWidget:
        self.tabs = QTabWidget()
        self.resumen = QLabel("")
        self.resumen.setWordWrap(True)
        self.resumen.setStyleSheet("padding: 4px; font-size: 13px;")
        self.tablas: dict[str, QTableWidget] = {}
        for i, (clave, titulo) in enumerate(SECCIONES):
            tabla = self.tablas[clave] = _tabla()
            pagina = QWidget()
            lay = QVBoxLayout(pagina)
            if i == 0:
                lay.addWidget(self.resumen)
            lay.addWidget(tabla, 1)
            if clave == "C&R paredes":
                nota = QLabel("Paredes aisladas: se usa la tabla de la Fig. 5.10-1; la fórmula del Art. 5.10.2 NO la "
                              "reproduce exactamente (hasta 0,2) y se muestra al lado. Revisar antes de usar en un proyecto.")
                nota.setWordWrap(True)
                nota.setStyleSheet("color: #b45309;")
                lay.addWidget(nota)
            self.tabs.addTab(pagina, titulo)
        self.reporte = QPlainTextEdit()
        self.reporte.setReadOnly(True)
        self.reporte.setLineWrapMode(QPlainTextEdit.NoWrap)
        fuente = QFont("Consolas")
        fuente.setStyleHint(QFont.Monospace)
        fuente.setPointSize(10)
        self.reporte.setFont(fuente)
        self.tabs.addTab(self.reporte, "Reporte")
        return self.tabs

    def armar_args(self) -> argparse.Namespace:
        caso = next(k for k, v in CASOS_AGRUPADO.items() if v == self.valor("caso_agrupado"))
        gcpi = self._leer_float_opcional("gcpi", "GCpi")
        return argparse.Namespace(
            diametro=self._leer_float("diametro", "Diámetro D"),
            altura=self._leer_float("altura", "Altura H"),
            theta=self._leer_float("theta", "Ángulo del techo"),
            s_d=self._leer_float_opcional("s_d", "Espaciamiento s/D"),
            caso_agrupado=caso,
            abierto_arriba=self.marcado("abierto_arriba"),
            gcpi=0.0 if gcpi is None else gcpi,
            area=self._leer_float("area", "Área efectiva"),
            separacion_fondo=self._leer_float_opcional("separacion_fondo", "Separación C"),
            g=self._leer_float_opcional("g", "Factor de ráfaga G"),
            v=self._leer_float("v", "Velocidad básica del viento"),
            exposicion=self.valor("exposicion"),
            kzt=self._leer_float("kzt", "Factor topográfico Kzt"),
            altitud=self._leer_float("altitud", "Altitud"),
        )

    def restablecer(self, avisar: bool = True) -> None:
        for clave, valor in DEFECTOS.items():
            self.poner(clave, valor)
        if avisar:
            self.actualizar()

    def actualizar(self) -> None:
        """Recalcula con el formulario actual; datos inválidos se muestran como aviso, no como excepción."""
        self._timer.stop()
        try:
            args = self.armar_args()
            self._ultimo = calcular_resultados_silo(args)
            reporte = generar_reporte_silo(args)
        except ErrorEntrada as exc:
            self._ultimo = None
            self._sin_resultado(self.mensaje_error(exc))
            return
        except Exception:  # noqa: BLE001 -- se dispara en cada tecla: nunca debe romper la interfaz
            logger.exception("Error inesperado en Silos")
            self._ultimo = None
            self._sin_resultado("Error inesperado: revisá los datos.")
            return
        r = self._ultimo
        fuerza = next(f for f in r.filas if f.seccion == "Fuerza total")
        self.resumen.setStyleSheet("padding: 4px; font-size: 13px;")
        texto = (f"<b>{r.configuracion.capitalize()}</b> · H/D = {r.h_d:.2f} · qh = {r.qh:.0f} N/m² · "
                 f"GCpi = {r.gcpi:+.2f} · empuje total Fe = <b>{fuerza.valor / 1000:.1f} kN</b> (Ec. 5.10-7)")
        if r.b_zona1 is not None:
            texto += f" · ancho zona 1 del techo b = {r.b_zona1:.2f} m"
        for aviso in r.avisos:
            texto += f"<br><span style='color:#b45309'>{aviso}</span>"
        self.resumen.setText(texto)
        for clave, _titulo in SECCIONES:
            _llenar(self.tablas[clave], [f for f in r.filas if f.seccion == clave])
        self.reporte.setPlainText(reporte)

    def _sin_resultado(self, mensaje: str) -> None:
        self.resumen.setStyleSheet("padding: 4px; font-size: 13px; color: #b45309;")
        self.resumen.setText(mensaje.replace("\n", " "))
        for t in self.tablas.values():
            t.setRowCount(0)
        self.reporte.setPlainText(mensaje)

    def exportar_texto(self) -> None:
        if self._ultimo is None:
            QMessageBox.information(self, "Exportar", "Completá datos válidos antes de exportar.")
            return
        ruta, _ = QFileDialog.getSaveFileName(self, "Exportar reporte de silos", "reporte_silos.txt", "Texto (*.txt)")
        if not ruta:
            return
        try:
            with open(ruta, "w", encoding="utf-8") as f:
                f.write(self.reporte.toPlainText())
        except OSError as exc:
            QMessageBox.critical(self, "No se pudo guardar", str(exc))
            return
        QMessageBox.information(self, "Reporte exportado", f"Se guardó el reporte en:\n{ruta}")
