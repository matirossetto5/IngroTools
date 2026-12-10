"""Pestaña «Edificio — C&R» (PySide6): componentes y revestimientos de edificios de baja altura
(CIRSOC 102-25, Cap. 5, Parte 1). Usa `gui.ejecutar_edificio_cr` (núcleo sin UI).

Se recalcula sola al editar. Muestra la presión de diseño de cada zona para el área tributaria
indicada, la sensibilidad al área y el reporte de texto."""

from __future__ import annotations

import argparse
import html
import logging

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QMessageBox,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from gui.ejecutar_edificio_cr import (
    FORMAS_CUBIERTA,
    ErrorEntrada,
    FilaCR,
    H_MAXIMA_PARTE_1_M,
    calcular_resultados_cr,
    generar_reporte_cr,
)

from gui.ejecutar_edificio_cr_2005 import (
    calcular_resultados_cr_2005,
    generar_reporte_comparacion_cr,
    generar_reporte_cr_2005,
)
from reportes.escenas_tipologias import CASOS_CR, casos_cr, escena_cr
from reportes.mapa_zonas_cr import dibujar_mapa_zonas_cr
from viento102.edificio_cr.area_efectiva import TIPO_TRAMO, TIPO_TRIBUTARIA, area_efectiva_viento

from reportes import unidades as un
from ..widgets.formulario import DEFECTOS_VIENTO, FormularioBase, a_float
from ..widgets.mpl_canvas import MplCanvas
from ..widgets.pagina import PaginaTipologia
from ..widgets.reporte import ReporteTexto, conectar_citas_en_tabla, rotular_encabezados
from ..widgets.seccion import nota

logger = logging.getLogger(__name__)

RETARDO_MS = 200
NORMAS = {"CIRSOC 102-25": "2025", "CIRSOC 102-2005": "2005"}
ETIQUETA_FORMA = {
    "dos_aguas": "A dos aguas (o plana)", "cuatro_aguas": "A cuatro aguas", "escalonada": "Escalonada (Fig. 5.3-3)",
    "dos_aguas_multiple": "A dos aguas múltiple (Fig. 5.3-4)", "vertiente_unica": "De vertiente única (Fig. 5.3-5)",
    "diente_sierra": "En diente de sierra (Fig. 5.3-6)", "cupula": "Cúpula (Fig. 5.3-7)",
    "abovedada": "Abovedada (Fig. 5.3-8)",
}
ETIQUETA_TIPO_COMP = {
    TIPO_TRAMO: "Tramo entre apoyos (correa, montante, panel)",
    TIPO_TRIBUTARIA: "Área tributaria directa (vidrio, sujetador)",
}
ETIQUETA_SIERRA = {"A": "Módulo A (a barlovento)", "BCD": "Módulos B, C, D"}
DEFECTOS = {
    "cumbrera": "40", "normal_cumbrera": "20", "altura": "8", "theta": "15", "forma": "A dos aguas (o plana)",
    "area": "2", "voladizo": "", "zona_1_prima": "",
    "modulo_sierra": ETIQUETA_SIERRA["A"], "modulo_menor_dim": "", "r_flecha": "0.3", "z_domo": "",
    "elevado": "", "hb": "1.5", "ancho_pared": "10",
    "z_punto": "", "altura_abertura": "", "parapeto": "", "norma": "CIRSOC 102-25", "v_2005": "", "escalon_h1": "", "proc_alternativo": "",
    "luz_comp": "", "ancho_comp": "", "tipo_comp": "Tramo entre apoyos (correa, montante, panel)",
    **{k: v for k, v in DEFECTOS_VIENTO.items() if k != "altura_abertura"},   # C&R no usa la abertura
}
COLUMNAS = ["Elemento", "Zona", "A [m²]", "GCp (+)", "GCp (−)", "p (+) [N/m²]", "p (−) [N/m²]", "Fuente"]
TEXTO_INICIAL = "Completá los datos: las presiones se calculan solas."


def _llenar_tabla(tabla: QTableWidget, filas: list[FilaCR], norma: str = "2025") -> None:
    pmin, art = (500, "Art. 1.4") if norma == "2005" else (800, "Art. 5.2.2")
    rotular_encabezados(tabla)
    tabla.setRowCount(len(filas))
    for r, f in enumerate(filas):
        valores = [f.elemento, f.zona, f"{f.area_m2:g}", f"{f.gcp_positivo:+.2f}", f"{f.gcp_negativo:+.2f}",
                   un.fmt(f.p_positiva_dis, 3), un.fmt(f.p_negativa_dis, 3), f.articulo_ref]
        for c, v in enumerate(valores):
            item = QTableWidgetItem(v)
            if 2 <= c <= 6:
                item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            if f.elemento in ("Cubierta", "Inferior"):
                item.setBackground(QColor(244, 247, 251))
            if f.p_positiva_dis != f.p_positiva and c == 5:
                item.setToolTip(f"Elevada al mínimo de {un.fmt(pmin, 3, signo=False)} {un.actual()} ({art}); calculada: {un.fmt(f.p_positiva, 3)}")
                item.setForeground(QColor("#a15c00"))
            if f.p_negativa_dis != f.p_negativa and c == 6:
                item.setToolTip(f"Elevada al mínimo de {un.fmt(pmin, 3, signo=False)} {un.actual()} ({art}); calculada: {un.fmt(f.p_negativa, 3)}")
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


class EdificioCrPage(PaginaTipologia, FormularioBase):
    TITULO = "Edificio — Componentes y revestimientos (Cap. 5)"
    SUBTITULO = ("Presiones de diseño por zona para el área tributaria de cada elemento (Partes 1 y 2 del "
                 "Cap. 5). Se recalcula al editar.")
    ARCHIVO = "memoria_cr_edificio"
    TARJETAS = {
        "neg": ("p (−) máx.", "Mayor succión de diseño entre todas las zonas"),
        "pos": ("p (+) máx.", "Mayor presión de diseño entre todas las zonas"),
        "qh": ("qh", "Presión dinámica a la altura media h"),
        "a": ("Distancia de borde a", "Ancho de las zonas de borde y esquina"),
    }

    def resultado_actual(self):
        return self._ultimo_resultado

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._ultimo_resultado = None
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(RETARDO_MS)
        self._timer.timeout.connect(self.actualizar)

        self._build_formulario()
        self.armar_pagina(self._build_resultados(), self.reporte)
        # La memoria de cálculo va siempre al final (convención de todas las pestañas).
        i = self.tabs.indexOf(self.reporte)
        if 0 <= i < self.tabs.count() - 1:
            self.tabs.tabBar().moveTab(i, self.tabs.count() - 1)

        self.restablecer(avisar=False)
        self.conectar_cambios(lambda *_: self._timer.start())
        for clave in ("luz_comp", "ancho_comp"):   # el asistente responde al instante, sin esperar al recálculo
            self._campos[clave].textChanged.connect(self._rotular_area_calculada)
        self._campos["tipo_comp"].currentIndexChanged.connect(self._rotular_area_calculada)
        self.actualizar()

    def _mostrar_grupos(self) -> None:
        """Muestra solo los datos que la forma y la altura elegidas necesitan."""
        forma = next((k for k, v in ETIQUETA_FORMA.items() if v == self.valor("forma")), "dos_aguas")
        altura = a_float(self.valor("altura"))
        self._campos["modulo_sierra"].setEnabled(forma == "diente_sierra")
        self._campos["modulo_menor_dim"].setEnabled(forma in ("diente_sierra", "dos_aguas_multiple"))
        self._campos["r_flecha"].setEnabled(forma == "abovedada")
        self._campos["z_domo"].setEnabled(forma == "cupula")
        self._campos["escalon_h1"].setEnabled(forma == "escalonada")
        self.g_forma.setVisible(forma in ("diente_sierra", "dos_aguas_multiple", "abovedada", "cupula", "escalonada"))
        self._campos["voladizo"].setEnabled(forma in ("dos_aguas", "cuatro_aguas", "escalonada"))
        self._campos["zona_1_prima"].setEnabled(forma in ("dos_aguas", "cuatro_aguas", "escalonada"))
        self.g_parte2.setVisible(altura is not None and altura > H_MAXIMA_PARTE_1_M)
        self.g_elevado.setVisible(altura is None or altura <= H_MAXIMA_PARTE_1_M)
        for clave in ("hb", "ancho_pared"):
            self._campos[clave].setEnabled(self.marcado("elevado"))

    def _build_formulario(self) -> None:
        geo = self.seccion("Geometría")
        geo.form.addRow("Dimensión paralela a la cumbrera [m]", self._texto("cumbrera"))
        geo.form.addRow("Dimensión normal a la cumbrera [m]", self._texto("normal_cumbrera"))
        geo.form.addRow("Altura media h [m]", self._texto("altura"))
        geo.form.addRow("Ángulo de cubierta θ [°]", self._texto("theta"))
        geo.form.addRow("Forma de cubierta", self._combo("forma", [ETIQUETA_FORMA[f] for f in FORMAS_CUBIERTA]))
        geo.form.addRow(self._check("voladizo", "Con voladizo (θ ≤ 7°, Nota 7 Fig. 5.3-2A)"))
        geo.form.addRow(self._check("zona_1_prima", "Incluir zona 1' (edificios grandes, θ ≤ 7°)"))
        geo.form.addRow(nota("h > 20 m pasa a la Parte 2 (Art. 5.4)."))
        elemento = self.seccion("Elemento")
        elemento.form.addRow("Área tributaria efectiva [m²]", self._texto("area"))
        elemento.form.addRow(nota("Define el GCp de cada zona por las curvas de área de las Figs. 5.3-x."))
        elemento.form.addRow(nota("¿No sabés el área efectiva? Calculala con la luz y el ancho tributario del "
                                  "componente (Cap. 1: ancho efectivo ≥ luz/3 en tramos):"))
        elemento.form.addRow("Tipo de componente", self._combo("tipo_comp", list(ETIQUETA_TIPO_COMP.values())))
        elemento.form.addRow("Luz entre apoyos [m]", self._texto("luz_comp"))
        elemento.form.addRow("Ancho tributario [m]", self._texto("ancho_comp"))
        self.res_area_comp = QLabel("")
        self.res_area_comp.setWordWrap(True)
        self.btn_usar_area = QPushButton("Usar como área efectiva")
        self.btn_usar_area.clicked.connect(self.usar_area_calculada)
        elemento.form.addRow(self.res_area_comp)
        elemento.form.addRow(self.btn_usar_area)

        self.g_forma = f = self.seccion("Datos de la forma de cubierta")
        f.form.addRow("Módulo de la sierra (zona 3)", self._combo("modulo_sierra", list(ETIQUETA_SIERRA.values())))
        f.form.addRow("Menor dimensión de un módulo [m]", self._texto("modulo_menor_dim"))
        f.form.addRow("r = flecha / luz (0 < r ≤ 0,5)", self._texto("r_flecha"))
        f.form.addRow("h1, altura del escalón [m] (solo 2005, Fig. 5C)", self._texto("escalon_h1"))
        f.form.addRow("hD+f, altura total del domo [m]", self._texto("z_domo"))
        f.form.addRow(nota("Módulo vacío = la menor dimensión del edificio. hD+f se usa para q (Nota 1, Fig. 5.3-7)."))
        self.g_elevado = f = self.seccion("Edificio elevado (Fig. 5.3-1A)", abierta=False)
        f.form.addRow(self._check("elevado", "Agregar la superficie horizontal inferior"))
        f.form.addRow("hB, superficie inferior [m] (≥ 0,60)", self._texto("hb"))
        f.form.addRow("Ancho de la pared adyacente [m]", self._texto("ancho_pared"))
        self.g_parte2 = f = self.seccion("Edificio alto, h > 20 m (Art. 5.4)")
        f.form.addRow("z del punto a barlovento [m] (vacío = h)", self._texto("z_punto"))
        f.form.addRow("Altura de la abertura más alta [m]", self._texto("altura_abertura"))
        f.form.addRow(self._check("proc_alternativo", "Solo 2005, 20 < h < 30 m y h/B ≤ 1: Figs. 5 a 7 con la Ec. 18 (Art. 5.12.4.3)"))
        f.form.addRow("Altura del parapeto [m]", self._texto("parapeto"))
        f.form.addRow(nota("Parapeto ≥ 1 m con θ ≤ 10°: la zona 3 pasa a zona 2. La abertura solo para "
                           "parcialmente cerrado o abierto."))
        sitio = self.seccion("Viento y terreno")
        self.agregar_campos_sitio(sitio.form)
        self._campos["exposicion"].addItem("A")  # solo existe en la edición 2005 (Art. 5.6.1)
        sitio.form.insertRow(0, "Norma de cálculo", self._combo("norma", list(NORMAS)))
        sitio.form.insertRow(1, nota("«CIRSOC 102-2005» calcula C&R con Figs. 5A, 5B y 8 (Art. 5.12.4); la pestaña "
                                     "«Comparación 2005 / 2025» muestra las dos juntas. Disponible: cubiertas a dos y "
                                     "cuatro aguas. La categoría de riesgo fija I (2005)."))
        sitio.form.insertRow(2, "V según la edición 2005 [m/s] (vacío = igual a V)", self._texto("v_2005"))
        cerr = self.seccion("Cerramiento")
        self.agregar_campos_cerramiento(cerr.form, con_abertura=False)

    # ------------------------------------------------------------ 3D y tarjetas
    def casos_3d(self, r) -> list[str]:
        return casos_cr(r)

    def escena_3d(self, r, caso: str):
        return escena_cr(r, caso)

    def tarjetas_de(self, r) -> dict[str, tuple[str, str]]:
        filas = r.filas + r.inferior
        neg = min(filas, key=lambda f: f.p_negativa_dis, default=None)
        pos = max(filas, key=lambda f: f.p_positiva_dis, default=None)
        return {
            "neg": (f"{un.fmt(neg.p_negativa_dis, 3)} {un.actual()}", f"{neg.elemento} · {neg.zona}") if neg else ("—", ""),
            "pos": (f"{un.fmt(pos.p_positiva_dis, 3)} {un.actual()}", f"{pos.elemento} · {pos.zona}") if pos else ("—", ""),
            "qh": (f"{un.fmt(r.qh, 3, signo=False)} {un.actual()}",
                   f"Parte {r.parte} · GCpi = ±{r.gcpi.positivo:g}" + (f" · I = {r.importancia:.2f}" if r.norma == "2005" else "")),
            "a": (f"{r.a:.2f} m", r.figura_cubierta),
        }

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
        self.aclaracion = aclaracion = QLabel()
        aclaracion.setWordWrap(True)
        aclaracion.setStyleSheet("color: #6b7280;")
        lp.addWidget(aclaracion)
        self.tabs.addTab(pres, "Presiones de diseño")

        self.tabla_areas = _tabla()
        self.tabs.addTab(self.tabla_areas, "Sensibilidad al área")

        mapa = QWidget()
        lm = QVBoxLayout(mapa)
        fila = QHBoxLayout()
        fila.addWidget(QLabel("Caso"))
        self.caso_mapa = QComboBox()
        self.caso_mapa.addItems(CASOS_CR)
        self.caso_mapa.currentIndexChanged.connect(self._dibujar_mapa)
        fila.addWidget(self.caso_mapa)
        fila.addStretch(1)
        lm.addLayout(fila)
        self.mapa = MplCanvas((9, 7))
        lm.addWidget(self.mapa, 1)
        self.tabs.addTab(mapa, "Mapa de zonas")

        self.reporte = ReporteTexto()
        self.tabs.addTab(self.reporte, "Reporte / memoria de cálculo")
        self.comparacion = ReporteTexto()
        self.comparacion.poner_citas_activas(False)
        self.tabs.addTab(self.comparacion, "Comparación 2005 / 2025")
        return self.tabs

    # ------------------------------------------------------- área efectiva y mapa
    def _area_calculada(self):
        """AreaEfectiva del asistente, None si faltan datos, o el texto del error si son inválidos."""
        luz, ancho = a_float(self.valor("luz_comp")), a_float(self.valor("ancho_comp"))
        if luz is None or ancho is None:
            return None
        tipo = next(k for k, v in ETIQUETA_TIPO_COMP.items() if v == self.valor("tipo_comp"))
        try:
            return area_efectiva_viento(luz, ancho, tipo)
        except ValueError as exc:
            return str(exc)

    def _rotular_area_calculada(self) -> None:
        res = self._area_calculada()
        self.btn_usar_area.setEnabled(res is not None and not isinstance(res, str))
        if res is None:
            self.res_area_comp.setText("")
        elif isinstance(res, str):
            self.res_area_comp.setText(res)
        else:
            extra = (f" (ancho ampliado a {res.ancho_efectivo_m:.2f} m = luz/3; tributaria real "
                     f"{res.area_tributaria_m2:g} m²)" if res.ajustada else "")
            self.res_area_comp.setText(f"Área efectiva = {res.area_m2:.3g} m²{extra}")

    def usar_area_calculada(self) -> None:
        res = self._area_calculada()
        if res is None or isinstance(res, str):
            return
        self.poner("area", f"{res.area_m2:.4g}")

    def _dibujar_mapa(self, *_args) -> None:
        dibujar_mapa_zonas_cr(self.mapa.figura, self._ultimo_resultado, self.caso_mapa.currentText())
        self.mapa.redibujar()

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
            categoria_riesgo=self.valor("categoria_riesgo"),
            proc_alternativo=self.marcado("proc_alternativo") and self.norma() == "2005",
            escalon_h1=self._leer_float_opcional("escalon_h1", "Altura del escalón h1"),
            v_2005=self._leer_float_opcional("v_2005", "V según la edición 2005"),
        )

    def norma(self) -> str:
        """Edición con la que se calcula: ``"2025"`` o ``"2005"``."""
        return NORMAS.get(self.valor("norma"), "2025")

    def exportar_pdf(self) -> None:
        if self.norma() == "2005":
            QMessageBox.information(self, "Exportar PDF", "La memoria en PDF todavía está disponible solo para CIRSOC 102-25. "
                                    "Con la edición 2005 usá la pestaña de memoria (texto).")
            return
        super().exportar_pdf()

    def _calcular(self, args: argparse.Namespace):
        """(resultado, reporte) de la edición elegida; la exposición A solo existe en la 2005."""
        if self.norma() == "2005":
            return calcular_resultados_cr_2005(args), generar_reporte_cr_2005(args)
        if args.exposicion == "A":
            raise ErrorEntrada("La exposición A no existe en CIRSOC 102-25 (Art. 1.7.3: solo B, C y D).",
                               "Elegí B, C o D, o calculá con la norma CIRSOC 102-2005.")
        return calcular_resultados_cr(args), generar_reporte_cr(args)

    def restablecer(self, avisar: bool = True) -> None:
        for clave, valor in DEFECTOS.items():
            self.poner(clave, valor)
        if avisar:
            self.actualizar()

    # ---------------------------------------------------------------- cálculo
    def _rotular_aclaracion(self) -> None:
        self.aclaracion.setText(
            f"Naranja = elevada al mínimo de {un.fmt(500 if self.norma() == '2005' else 800, 2, signo=False)} {un.actual()} "
            f"({'Art. 1.4' if self.norma() == '2005' else 'Art. 5.2.2'}). Cada componente "
            "se diseña para la presión positiva y la negativa. Ubicá el elemento en su zona según las figuras.")

    def actualizar(self) -> None:
        self._rotular_aclaracion()
        self._rotular_area_calculada()
        """Recalcula con el formulario actual. Datos inválidos o fuera de alcance se muestran como
        aviso (nunca como excepción: se dispara en cada tecla)."""
        self._timer.stop()
        self._mostrar_grupos()
        try:
            args = self.armar_args()
            self._ultimo_resultado, reporte = self._calcular(args)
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
        self.reporte.poner_citas_activas(r.norma == "2025")
        self._actualizar_comparacion(args)
        self.resumen.setStyleSheet("padding: 4px;")
        extra = "".join(f" · {html.escape(k)} = {un.fmt(v, 3, signo=False)} {un.actual()}" for k, v in r.q_extra.items())
        self.resumen.setText(
            f"<b>Parte {r.parte}</b> · <b>qh = {un.fmt(r.qh, 3, signo=False)} {un.actual()}</b>{extra} · GCpi = ±{r.gcpi.positivo:g} · distancia de "
            f"borde <b>a = {r.a:.2f} m</b> · {html.escape(r.figura_cubierta)}"
            + (f" · aB = {r.a_b:.2f} m" if r.a_b is not None else "")
            + "".join(f"<br><span style='color:#b45309'>{html.escape(x)}</span>" for x in r.avisos))
        _llenar_tabla(self.tabla, r.filas + r.inferior, r.norma)
        _llenar_tabla(self.tabla_areas, r.tabla_areas, r.norma)
        self.reporte.setPlainText(reporte)
        self.al_actualizar(r)
        self._dibujar_mapa()

    def _actualizar_comparacion(self, args: argparse.Namespace) -> None:
        try:
            self.comparacion.setPlainText(generar_reporte_comparacion_cr(args))
        except ErrorEntrada as exc:
            self.comparacion.setPlainText(f"No se puede comparar: {self.mensaje_error(exc).replace(chr(10) * 2, ' ')}")

    def _sin_resultado(self, mensaje: str) -> None:
        self.comparacion.setPlainText("No se puede comparar todavía: " + mensaje.replace("\n", " "))
        self.resumen.setStyleSheet("padding: 4px; color: #b45309;")
        self.resumen.setText(mensaje.replace("\n", " "))
        self.tabla.setRowCount(0)
        self.tabla_areas.setRowCount(0)
        self.reporte.setPlainText(mensaje)
        self.al_actualizar(None)
        self._dibujar_mapa()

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
