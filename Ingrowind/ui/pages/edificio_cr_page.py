"""Pestaña «Edificio — C&R» (PySide6): componentes y revestimientos de edificios de baja altura
(CIRSOC 102-25, Cap. 5, Parte 1). Usa `gui.ejecutar_edificio_cr` (núcleo sin UI).

Se recalcula sola al editar. Muestra la presión de diseño de cada zona para el área tributaria
indicada, la sensibilidad al área y el reporte de texto."""

from __future__ import annotations

import argparse
import html
import logging

from PySide6.QtCore import Qt, QTimer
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

from gui.ejecutar_edificio_cr import (
    AREAS_TABLA_M2,
    FORMAS_CUBIERTA,
    ErrorEntrada,
    FilaCR,
    H_MAXIMA_PARTE_1_M,
    calcular_resultados_cr,
    generar_reporte_cr,
)

from ..widgets.reporte import ReporteTexto, conectar_citas_en_tabla
from ..widgets.formulario import DEFECTOS_VIENTO, FormularioBase, a_float

logger = logging.getLogger(__name__)

RETARDO_MS = 200
ETIQUETA_FORMA = {
    "dos_aguas": "A dos aguas (o plana)", "cuatro_aguas": "A cuatro aguas", "escalonada": "Escalonada (Fig. 5.3-3)",
    "dos_aguas_multiple": "A dos aguas múltiple (Fig. 5.3-4)", "vertiente_unica": "De vertiente única (Fig. 5.3-5)",
    "diente_sierra": "En diente de sierra (Fig. 5.3-6)", "cupula": "Cúpula (Fig. 5.3-7)",
    "abovedada": "Abovedada (Fig. 5.3-8)",
}
ETIQUETA_SIERRA = {"A": "Módulo A (a barlovento)", "BCD": "Módulos B, C, D"}
DEFECTOS = {
    "cumbrera": "40", "normal_cumbrera": "20", "altura": "8", "theta": "15", "forma": "A dos aguas (o plana)",
    "area": "2", "voladizo": "", "zona_1_prima": "",
    "modulo_sierra": ETIQUETA_SIERRA["A"], "modulo_menor_dim": "", "r_flecha": "0.3", "z_domo": "",
    "elevado": "", "hb": "1.5", "ancho_pared": "10",
    "z_punto": "", "altura_abertura": "", "parapeto": "",
    **{k: v for k, v in DEFECTOS_VIENTO.items() if k != "altura_abertura"},   # C&R no usa la abertura
}
COLUMNAS = ["Elemento", "Zona", "A [m²]", "GCp (+)", "GCp (−)", "p (+) [N/m²]", "p (−) [N/m²]", "Fuente"]
TEXTO_INICIAL = "Completá los datos: las presiones se calculan solas."


def _llenar_tabla(tabla: QTableWidget, filas: list[FilaCR]) -> None:
    tabla.setRowCount(len(filas))
    for r, f in enumerate(filas):
        valores = [f.elemento, f.zona, f"{f.area_m2:g}", f"{f.gcp_positivo:+.2f}", f"{f.gcp_negativo:+.2f}",
                   f"{f.p_positiva_dis:+.0f}", f"{f.p_negativa_dis:+.0f}", f.articulo_ref]
        for c, v in enumerate(valores):
            item = QTableWidgetItem(v)
            if 2 <= c <= 6:
                item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            if f.elemento in ("Cubierta", "Inferior"):
                item.setBackground(QColor(244, 247, 251))
            if f.p_positiva_dis != f.p_positiva and c == 5:
                item.setToolTip(f"Elevada al mínimo de 800 N/m² (Art. 5.2.2); calculada: {f.p_positiva:+.0f}")
                item.setForeground(QColor("#a15c00"))
            if f.p_negativa_dis != f.p_negativa and c == 6:
                item.setToolTip(f"Elevada al mínimo de 800 N/m² (Art. 5.2.2); calculada: {f.p_negativa:+.0f}")
                item.setForeground(QColor("#a15c00"))
            tabla.setItem(r, c, item)
    tabla.resizeColumnsToContents()


def _tabla() -> QTableWidget:
    t = QTableWidget(0, len(COLUMNAS))
    t.setHorizontalHeaderLabels(COLUMNAS)
    t.setEditTriggers(QTableWidget.NoEditTriggers)
    t.verticalHeader().setVisible(False)
    t.setAlternatingRowColors(False)
    conectar_citas_en_tabla(t)
    return t


class EdificioCrPage(FormularioBase):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._ultimo_resultado = None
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

    def _grupo(self, titulo: str):
        g = QGroupBox(titulo)
        f = QFormLayout(g)
        f.setRowWrapPolicy(QFormLayout.WrapLongRows)
        return g, f

    def _mostrar_grupos(self) -> None:
        """Muestra solo los datos que la forma y la altura elegidas necesitan."""
        forma = next((k for k, v in ETIQUETA_FORMA.items() if v == self.valor("forma")), "dos_aguas")
        altura = a_float(self.valor("altura"))
        self._campos["modulo_sierra"].setEnabled(forma == "diente_sierra")
        self._campos["modulo_menor_dim"].setEnabled(forma in ("diente_sierra", "dos_aguas_multiple"))
        self._campos["r_flecha"].setEnabled(forma == "abovedada")
        self._campos["z_domo"].setEnabled(forma == "cupula")
        self.g_forma.setVisible(forma in ("diente_sierra", "dos_aguas_multiple", "abovedada", "cupula"))
        self._campos["voladizo"].setEnabled(forma in ("dos_aguas", "cuatro_aguas", "escalonada"))
        self._campos["zona_1_prima"].setEnabled(forma in ("dos_aguas", "cuatro_aguas", "escalonada"))
        self.g_parte2.setVisible(altura is not None and altura > H_MAXIMA_PARTE_1_M)
        self.g_elevado.setVisible(altura is None or altura <= H_MAXIMA_PARTE_1_M)
        for clave in ("hb", "ancho_pared"):
            self._campos[clave].setEnabled(self.marcado("elevado"))

    def _build_formulario(self) -> QWidget:
        form = QFormLayout()
        form.addRow("Dimensión paralela a la cumbrera [m]", self._texto("cumbrera"))
        form.addRow("Dimensión normal a la cumbrera [m]", self._texto("normal_cumbrera"))
        form.addRow("Altura media de cubierta h [m] (> 20: Parte 2, Art. 5.4)", self._texto("altura"))
        form.addRow("Ángulo de cubierta θ [grados]", self._texto("theta"))
        form.addRow("Forma de cubierta", self._combo("forma", [ETIQUETA_FORMA[f] for f in FORMAS_CUBIERTA]))
        form.addRow(self._check("voladizo", "Con voladizo (solo θ ≤ 7°, Nota 7 de la Fig. 5.3-2A)"))
        form.addRow(self._check("zona_1_prima", "Incluir zona 1' (franja central, edificios grandes, θ ≤ 7°)"))
        form.addRow("Área tributaria efectiva del elemento [m²]", self._texto("area"))

        self.g_forma, f = self._grupo("Datos de la forma de cubierta")
        f.addRow("Módulo de la sierra (zona 3)", self._combo("modulo_sierra", list(ETIQUETA_SIERRA.values())))
        f.addRow("Menor dimensión horizontal de un módulo [m] (vacío = la del edificio)", self._texto("modulo_menor_dim"))
        f.addRow("r = flecha / luz (0 < r ≤ 0,5)", self._texto("r_flecha"))
        f.addRow("hD+f: altura total del domo [m] (para q, Nota 1)", self._texto("z_domo"))
        self.g_elevado, f = self._grupo("Edificio elevado (Fig. 5.3-1A)")
        f.addRow(self._check("elevado", "Agregar la superficie horizontal inferior"))
        f.addRow("hB: altura de la superficie inferior sobre el suelo [m] (≥ 0,60)", self._texto("hb"))
        f.addRow("Ancho de la pared adyacente [m] (para aB)", self._texto("ancho_pared"))
        self.g_parte2, f = self._grupo("Edificio alto, h > 20 m (Art. 5.4)")
        f.addRow("z: altura del punto en la pared a barlovento [m] (vacío = h)", self._texto("z_punto"))
        f.addRow("Altura de la abertura más alta [m] (parcialmente cerrado o abierto)", self._texto("altura_abertura"))
        f.addRow("Altura del parapeto [m] (≥ 1 m con θ ≤ 10°: la zona 3 pasa a zona 2)", self._texto("parapeto"))
        self.agregar_bloque_viento(form, con_abertura=False)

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
        for g in (self.g_forma, self.g_elevado, self.g_parte2):
            lay.addWidget(g)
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
        self.resumen = QLabel(TEXTO_INICIAL)
        self.resumen.setWordWrap(True)
        self.resumen.setStyleSheet("padding: 4px;")
        self.tabla = _tabla()
        pres = QWidget()
        lp = QVBoxLayout(pres)
        lp.addWidget(self.resumen)
        lp.addWidget(self.tabla, 1)
        nota = QLabel("Naranja = elevada al mínimo de 0,80 kN/m² (Art. 5.2.2). Cada componente se diseña para "
                      "la presión positiva y la negativa. Ubicá el elemento en su zona según las figuras.")
        nota.setWordWrap(True)
        nota.setStyleSheet("color: #6b7280;")
        lp.addWidget(nota)
        self.tabs.addTab(pres, "Presiones de diseño")

        self.tabla_areas = _tabla()
        self.tabs.addTab(self.tabla_areas, "Sensibilidad al área")

        self.reporte = ReporteTexto()
        self.tabs.addTab(self.reporte, "Reporte / memoria de cálculo")
        return self.tabs

    # ---------------------------------------------------------------- lectura
    def armar_args(self) -> argparse.Namespace:
        forma = next(k for k, v in ETIQUETA_FORMA.items() if v == self.valor("forma"))
        modulo = next(k for k, v in ETIQUETA_SIERRA.items() if v == self.valor("modulo_sierra"))
        elevado = self.marcado("elevado") and a_float(self.valor("altura")) is not None \
            and a_float(self.valor("altura")) <= H_MAXIMA_PARTE_1_M
        return argparse.Namespace(
            cumbrera=self._leer_float("cumbrera", "Dimensión paralela a la cumbrera"),
            normal_cumbrera=self._leer_float("normal_cumbrera", "Dimensión normal a la cumbrera"),
            altura=self._leer_float("altura", "Altura media de cubierta"),
            theta=self._leer_float("theta", "Ángulo de cubierta"),
            forma=forma,
            area=self._leer_float("area", "Área tributaria efectiva"),
            voladizo=self.marcado("voladizo"),
            zona_1_prima=self.marcado("zona_1_prima"),
            modulo_sierra=modulo,
            modulo_menor_dim=self._leer_float_opcional("modulo_menor_dim", "Menor dimensión del módulo"),
            r_flecha=self._leer_float("r_flecha", "r") if forma == "abovedada" else 0.0,
            z_domo=self._leer_float_opcional("z_domo", "Altura del domo hD+f") if forma == "cupula" else None,
            hb=self._leer_float("hb", "hB") if elevado else None,
            ancho_pared=self._leer_float("ancho_pared", "Ancho de la pared") if elevado else None,
            z_punto=self._leer_float_opcional("z_punto", "Altura del punto z"),
            altura_abertura=self._leer_float_opcional("altura_abertura", "Altura de la abertura"),
            parapeto=self._leer_float_opcional("parapeto", "Altura del parapeto"),
            v=self._leer_float("v", "Velocidad básica del viento"),
            exposicion=self.valor("exposicion"),
            clasificacion=self.valor("clasificacion"),
            kzt=self._leer_float("kzt", "Factor topográfico Kzt"),
            altitud=self._leer_float("altitud", "Altitud"),
        )

    def restablecer(self, avisar: bool = True) -> None:
        for clave, valor in DEFECTOS.items():
            self.poner(clave, valor)
        if avisar:
            self.actualizar()

    # ---------------------------------------------------------------- cálculo
    def actualizar(self) -> None:
        """Recalcula con el formulario actual. Datos inválidos o fuera de alcance se muestran como
        aviso (nunca como excepción: se dispara en cada tecla)."""
        self._timer.stop()
        self._mostrar_grupos()
        try:
            args = self.armar_args()
            self._ultimo_resultado = calcular_resultados_cr(args)
            reporte = generar_reporte_cr(args)
        except ErrorEntrada as exc:
            self._ultimo_resultado = None
            self._sin_resultado(self.mensaje_error(exc))
            return
        except Exception:  # noqa: BLE001
            logger.exception("Error inesperado en C&R")
            self._ultimo_resultado = None
            self._sin_resultado("Error inesperado: revisá los datos.")
            return
        r = self._ultimo_resultado
        self.resumen.setStyleSheet("padding: 4px;")
        extra = "".join(f" · {html.escape(k)} = {v:.0f} N/m²" for k, v in r.q_extra.items())
        self.resumen.setText(
            f"<b>Parte {r.parte}</b> · <b>qh = {r.qh:.0f} N/m²</b>{extra} · GCpi = ±{r.gcpi.positivo:g} · distancia de "
            f"borde <b>a = {r.a:.2f} m</b> · {html.escape(r.figura_cubierta)}"
            + (f" · aB = {r.a_b:.2f} m" if r.a_b is not None else "")
            + "".join(f"<br><span style='color:#b45309'>{html.escape(x)}</span>" for x in r.avisos))
        _llenar_tabla(self.tabla, r.filas + r.inferior)
        _llenar_tabla(self.tabla_areas, r.tabla_areas)
        self.reporte.setPlainText(reporte)

    def _sin_resultado(self, mensaje: str) -> None:
        self.resumen.setStyleSheet("padding: 4px; color: #b45309;")
        self.resumen.setText(mensaje.replace("\n", " "))
        self.tabla.setRowCount(0)
        self.tabla_areas.setRowCount(0)
        self.reporte.setPlainText(mensaje)

    def exportar_texto(self) -> None:
        if self._ultimo_resultado is None:
            QMessageBox.information(self, "Exportar", "Completá datos válidos antes de exportar.")
            return
        ruta, _ = QFileDialog.getSaveFileName(
            self, "Exportar reporte de C&R", "reporte_cr_edificio.txt", "Texto (*.txt)")
        if not ruta:
            return
        try:
            with open(ruta, "w", encoding="utf-8") as f:
                f.write(self.reporte.toPlainText())
        except OSError as exc:
            QMessageBox.critical(self, "No se pudo guardar", str(exc))
            return
        QMessageBox.information(self, "Reporte exportado", f"Se guardó el reporte en:\n{ruta}")
