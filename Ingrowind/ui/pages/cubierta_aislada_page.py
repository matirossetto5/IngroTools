"""Pestaña «Cubierta aislada» (PySide6): edificios abiertos / marquesinas de vertiente única o a dos
aguas (CIRSOC 102-25, Art. 2.4.3 para el SPRFV y Art. 5.5 para C&R). Usa
`gui.ejecutar_cubierta_aislada` (núcleo sin UI). Se recalcula sola al editar."""

from __future__ import annotations

import argparse
import html
import logging

from PySide6.QtCore import QTimer, Qt
from PySide6.QtWidgets import (
    QFileDialog,
    QLabel,
    QMessageBox,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from gui.ejecutar_cubierta_aislada import (
    FORMAS,
    ErrorEntrada,
    calcular_resultados_ca,
    generar_reporte_ca,
)

from gui.ejecutar_cubierta_aislada_2005 import (
    calcular_resultados_ca_2005,
    generar_reporte_ca_2005,
    generar_reporte_comparacion_ca,
)
from reportes.escenas_tipologias import casos_cubierta_aislada, escena_cubierta_aislada, vacia

from reportes import unidades as un
from ..widgets.formulario import DEFECTOS_VIENTO, FormularioBase
from ..widgets.pagina import PaginaTipologia
from ..widgets.reporte import ReporteTexto, rotular_encabezados
from ..widgets.seccion import nota

logger = logging.getLogger(__name__)

RETARDO_MS = 200
NORMAS = {"CIRSOC 102-25": "2025", "CIRSOC 102-2005": "2005"}
ETIQUETA_FORMA = list(FORMAS.values())
DEFECTOS = {
    "forma": FORMAS["vertiente_unica"], "theta": "10", "largo": "10", "ancho": "8", "altura": "4",
    "bloqueo": "", "area": "3", "g": "", "norma": "CIRSOC 102-25", "v_2005": "", "zeta": "0",
    "alero_alto": "", "cenefa": "",
    **{k: v for k, v in DEFECTOS_VIENTO.items() if k not in ("altura_abertura", "clasificacion")},
}


def _tabla(columnas: list[str]) -> QTableWidget:
    t = QTableWidget(0, len(columnas))
    t.setHorizontalHeaderLabels(columnas)
    t.setEditTriggers(QTableWidget.NoEditTriggers)
    t.verticalHeader().setVisible(False)
    return t


def _llenar(t: QTableWidget, filas: list[list[str]]) -> None:
    rotular_encabezados(t)
    t.setRowCount(len(filas))
    for r, fila in enumerate(filas):
        for c, v in enumerate(fila):
            item = QTableWidgetItem(v)
            if c >= 1 and v[:1] in "+-−0123456789":
                item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            t.setItem(r, c, item)
    t.resizeColumnsToContents()


class CubiertaAisladaPage(PaginaTipologia, FormularioBase):
    TITULO = "Cubierta aislada — SPRFV y C&R (Art. 2.4.3 / 5.5)"
    SUBTITULO = ("Edificios abiertos y marquesinas de vertiente única, a dos aguas o en artesa: CN por mitad de "
                 "cubierta (Figs. 2.4-4 a 2.4-7) y C&R (Figs. 5.5-1 a 5.5-3). Se recalcula al editar.")
    ARCHIVO = "memoria_cubierta_aislada"
    TARJETAS = {
        "pmax": ("p neta máx. SPRFV", "Mayor |p| de las mitades W/L, viento normal (Ec. 2.4-3)"),
        "qh": ("qh", "Presión dinámica a la altura media h"),
        "a": ("Distancia de borde a", "Ancho de las zonas de borde C&R (Art. 5.5)"),
        "cr": ("C&R p (−) máx.", "Mayor succión de componentes, banda de tu área"),
    }

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._ultimo = None
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(RETARDO_MS)
        self._timer.timeout.connect(self.actualizar)

        self._build_formulario()
        self.armar_pagina(self._build_resultados(), self.reporte)
        i = self.tabs.indexOf(self.reporte)       # la memoria de cálculo va siempre al final
        if 0 <= i < self.tabs.count() - 1:
            self.tabs.tabBar().moveTab(i, self.tabs.count() - 1)
        self.restablecer(avisar=False)
        self.conectar_cambios(lambda *_: self._timer.start())
        self.actualizar()

    def _build_formulario(self) -> None:
        geo = self.seccion("Geometría")
        geo.form.addRow("Forma de cubierta", self._combo("forma", ETIQUETA_FORMA))
        geo.form.addRow("Ángulo θ [°] (0 a 45)", self._texto("theta"))
        geo.form.addRow("L, en dirección del viento [m]", self._texto("largo"))
        geo.form.addRow("B, normal al viento [m]", self._texto("ancho"))
        geo.form.addRow("h, altura media [m]", self._texto("altura"))
        geo.form.addRow(self._check("bloqueo", "Con bloqueo del flujo bajo la cubierta"))
        geo.form.addRow(nota("Rango de aplicación 0,25 ≤ h/L ≤ 1 (Figs. 2.4-4 a 2.4-7)."))
        geo.form.addRow("ζ, relación de bloqueo 0 a 1 (solo 2005)", self._texto("zeta"))
        geo.form.addRow(self._check("alero_alto", "ζ > 0: bloqueo hacia el alero más alto (2005, Tabla I.1)"))
        geo.form.addRow("Altura de cenefa / tímpano [m] (solo 2005)", self._texto("cenefa"))
        geo.form.addRow(nota("En la 2005, θ de «Dos aguas con diedro negativo» se toma negativo (Tabla I.2: |θ| de 5° a 20°); "
                             "W = L del formulario (sentido de la pendiente) y L = B."))
        sitio = self.seccion("Viento y terreno")
        self.agregar_campos_sitio(sitio.form)
        self._campos["exposicion"].addItem("A")  # solo existe en la edición 2005 (Art. 5.6.1)
        sitio.form.insertRow(0, "Norma de cálculo", self._combo("norma", list(NORMAS)))
        sitio.form.insertRow(1, nota("«CIRSOC 102-2005» calcula con el Anexo I (Tablas I.1 y I.2, Cpn global y por zona); la "
                                     "pestaña «Comparación 2005 / 2025» muestra las envolventes de las dos. La categoría de "
                                     "riesgo fija I (2005)."))
        sitio.form.insertRow(2, "V según la edición 2005 [m/s] (vacío = igual a V)", self._texto("v_2005"))
        cr = self.seccion("Componentes y revestimientos")
        cr.form.addRow("Área efectiva del elemento [m²]", self._texto("area"))
        cr.form.addRow(nota("Selecciona una de las tres bandas de área de las Figs. 5.5-1/2/3 (no se interpola)."))
        rafaga = self.seccion("Factor de ráfaga", abierta=False)
        rafaga.form.addRow("Forzar G (vacío = 0,85)", self._texto("g"))
        rafaga.form.addRow(nota("Estructura rígida: G = 0,85 (Art. 2.9.1)."))

    # ------------------------------------------------------------ 3D y tarjetas
    def casos_3d(self, r) -> list[str]:
        if getattr(r, "norma", "2025") == "2005":
            return ["Sin modelo 3D (2005)"]
        return casos_cubierta_aislada(r)

    def escena_3d(self, r, caso: str):
        if getattr(r, "norma", "2025") == "2005":
            return vacia("El modelo 3D de cubierta aislada todavía está disponible solo para CIRSOC 102-25.")
        return escena_cubierta_aislada(r, caso)

    def tarjetas_de(self, r) -> dict[str, tuple[str, str]]:
        if getattr(r, "norma", "2025") == "2005":
            loc_min = min(r.locales, key=lambda f: f.p_min)
            return {
                "pmax": (f"{un.fmt(r.global_.p_min, 3)} {un.actual()}", f"global · Cpn mín {r.global_.cpn_min:+.2f} · {r.fuente}"),
                "qh": (f"{un.fmt(r.qh, 3, signo=False)} {un.actual()}", f"G = {r.g:g} · I = {r.importancia:g}"),
                "a": ("W/10, L/10", "Fig. I.1"),
                "cr": (f"{un.fmt(loc_min.p_min, 3)} {un.actual()}", f"{loc_min.zona} · Cpn {loc_min.cpn_min:+.2f}"),
            }
        fila = max(r.normal, key=lambda f: max(abs(f.pw), abs(f.pl)), default=None)
        pmax = ("—", "")
        if fila is not None:
            p = fila.pw if abs(fila.pw) >= abs(fila.pl) else fila.pl
            pmax = (f"{un.fmt(p, 3)} {un.actual()}", f"{fila.direccion} · {fila.caso}")
        cr = ("—", "")
        if r.cr:
            f = min(r.cr, key=lambda f: f.p_negativa)
            cr = (f"{un.fmt(f.p_negativa, 3)} {un.actual()}", f"{f.zona} · {f.area_m2_ref} m²")
        return {
            "pmax": pmax,
            "qh": (f"{un.fmt(r.qh, 3, signo=False)} {un.actual()}", f"G = {r.g:g} · h/L = {r.h_l:.2f}"),
            "a": (f"{r.a:.2f} m", "Art. 5.5"),
            "cr": cr,
        }

    def _build_resultados(self) -> QWidget:
        self.tabs = QTabWidget()
        self.resumen = QLabel("")
        self.resumen.setWordWrap(True)
        self.resumen.setStyleSheet("padding: 4px; font-size: 13px;")
        self.tabla_normal = _tabla(["Dirección", "Caso", "CNW", "CNL", "pW [N/m²]", "pL [N/m²]"])
        self.tabla_paralelo = _tabla(["Franja", "x [m]", "Caso", "CN", "p [N/m²]"])
        self.tabla_cr = _tabla(["Banda de área", "Zona", "CN (+)", "CN (−)", "p (+) [N/m²]", "p (−) [N/m²]"])

        def pagina(titulo: str, ayuda: str, tabla: QTableWidget) -> QWidget:
            w = QWidget()
            lay = QVBoxLayout(w)
            lbl = QLabel(ayuda)
            lbl.setWordWrap(True)
            lbl.setStyleSheet("color: #6b7280;")
            lay.addWidget(lbl)
            lay.addWidget(tabla, 1)
            return w

        principal = QWidget()
        lp = QVBoxLayout(principal)
        lp.addWidget(self.resumen)
        lp.addWidget(self.tabla_normal, 1)
        aclaracion = QLabel("SPRFV con viento normal (Ec. 2.4-3, Figs. 2.4-4/5/6). W = mitad a barlovento, L = mitad a "
                      "sotavento. Se verifican los casos de carga A y B (Nota 5).")
        aclaracion.setWordWrap(True)
        aclaracion.setStyleSheet("color: #6b7280;")
        lp.addWidget(aclaracion)
        self.tabs.addTab(principal, "SPRFV — viento normal")
        self.tabs.addTab(pagina("", "SPRFV con viento paralelo a la cumbrera/generatriz (Fig. 2.4-7): un CN por franja "
                                    "de distancia x desde el borde de barlovento; mismo valor para las tres formas.",
                                self.tabla_paralelo), "SPRFV — viento paralelo")
        self.tabs.addTab(pagina("", "C&&R (Ec. 5.5-1, Figs. 5.5-1/2/3): CN positivo y negativo por zona. El área efectiva "
                                    "selecciona una de tres bandas (no se interpola). La banda del área indicada va primero.",
                                self.tabla_cr), "C&&R")
        self.tabla_2005 = _tabla(["Zona", "Cpn máx", "Cpn mín", "p máx [N/m²]", "p mín [N/m²]", "Ubicación"])
        self.tab_2005 = pagina("", "CIRSOC 102-2005, Anexo I: p = qh·G·Cpn. «Global» para los elementos que soportan la "
                                   "cubierta; zonas A-D (Fig. I.1) para revestimiento y fijaciones (donde se superponen, el "
                                   "mayor).", self.tabla_2005)
        self.tabs.addTab(self.tab_2005, "Anexo I (2005)")
        self.reporte = ReporteTexto()
        self.tabs.addTab(self.reporte, "Reporte / memoria de cálculo")
        self.comparacion = ReporteTexto()
        self.comparacion.poner_citas_activas(False)
        self.tabs.addTab(self.comparacion, "Comparación 2005 / 2025")
        return self.tabs

    def armar_args(self) -> argparse.Namespace:
        forma = next(k for k, v in FORMAS.items() if v == self.valor("forma"))
        return argparse.Namespace(
            forma=forma,
            theta=self._leer_float("theta", "Ángulo de cubierta"),
            largo=self._leer_float("largo", "L"),
            ancho=self._leer_float("ancho", "B"),
            altura=self._leer_float("altura", "h"),
            bloqueo=self.marcado("bloqueo"),
            area=self._leer_float("area", "Área efectiva"),
            g=self._leer_float_opcional("g", "Factor de ráfaga G"),
            v=self._leer_float("v", "Velocidad básica del viento"),
            exposicion=self.valor("exposicion"),
            kzt=self._leer_float("kzt", "Factor topográfico Kzt"),
            altitud=self._leer_float("altitud", "Altitud"),
            categoria_riesgo=self.valor("categoria_riesgo"),
            v_2005=self._leer_float_opcional("v_2005", "V según la edición 2005"),
            zeta=self._leer_float_opcional("zeta", "ζ") or 0.0,
            alero_alto=self.marcado("alero_alto"),
            cenefa=self._leer_float_opcional("cenefa", "Altura de cenefa"),
        )

    def norma(self) -> str:
        return NORMAS.get(self.valor("norma"), "2025")

    @staticmethod
    def _args_2005(a: argparse.Namespace) -> argparse.Namespace:
        """Datos del formulario con los nombres y la convención de la 2005 (W en el sentido de la pendiente, θ < 0 = diedro negativo)."""
        b = argparse.Namespace(**vars(a))
        b.ancho_w, b.largo_l = a.largo, a.ancho
        if a.forma == "dos_aguas_diedro_negativo":
            b.forma, b.theta = "dos_aguas", -abs(a.theta)
        return b

    def _calcular(self, args: argparse.Namespace):
        """(resultado, reporte, comparación) de la edición elegida; la exposición A solo existe en la 2005."""
        if self.norma() == "2005":
            a5 = self._args_2005(args)
            return calcular_resultados_ca_2005(a5), generar_reporte_ca_2005(a5), generar_reporte_comparacion_ca(a5)
        if args.exposicion == "A":
            raise ErrorEntrada("La exposición A no existe en CIRSOC 102-25 (Art. 1.7.3: solo B, C y D).",
                               "Elegí B, C o D, o calculá con la norma CIRSOC 102-2005.")
        try:
            comp = generar_reporte_comparacion_ca(self._args_2005(args))
        except ErrorEntrada as exc:
            comp = f"No se puede comparar: {self.mensaje_error(exc).replace(chr(10) * 2, ' ')}"
        return calcular_resultados_ca(args), generar_reporte_ca(args), comp

    def exportar_pdf(self) -> None:
        if self.norma() == "2005":
            QMessageBox.information(self, "Exportar PDF", "La memoria en PDF todavía está disponible solo para CIRSOC 102-25. "
                                    "Con la edición 2005 usá la pestaña de memoria (texto).")
            return
        super().exportar_pdf()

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
            self._ultimo, reporte, comparacion = self._calcular(args)
        except ErrorEntrada as exc:
            self._ultimo = None
            self._sin_resultado(self.mensaje_error(exc))
            return
        except Exception:  # noqa: BLE001 -- se dispara en cada tecla: nunca debe romper la interfaz
            logger.exception("Error inesperado en Cubierta aislada")
            self._ultimo = None
            self._sin_resultado("Error inesperado: revisá los datos.")
            return
        r = self._ultimo
        es05 = getattr(r, "norma", "2025") == "2005"
        for w in (self.tabla_normal.parentWidget(), self.tabla_paralelo.parentWidget(), self.tabla_cr.parentWidget()):
            self.tabs.setTabVisible(self.tabs.indexOf(w), not es05)
        self.tabs.setTabVisible(self.tabs.indexOf(self.tab_2005), es05)
        self.reporte.poner_citas_activas(not es05)
        self.comparacion.setPlainText(comparacion)
        if es05:
            self.resumen.setStyleSheet("padding: 4px; font-size: 13px;")
            self.resumen.setText(f"<b>qh = {un.fmt(r.qh, 3, signo=False)} {un.actual()}</b> · G = {r.g:g} · I = {r.importancia:g} · "
                                 f"{html.escape(r.fuente)} · Cpn global {r.global_.cpn_max:+.2f} / {r.global_.cpn_min:+.2f}"
                                 + "".join(f"<br><span style='color:#b45309'>{html.escape(x)}</span>" for x in r.avisos))
            _llenar(self.tabla_2005, [[f.zona, f"{f.cpn_max:+.2f}", f"{f.cpn_min:+.2f}", un.fmt(f.p_max, 3), un.fmt(f.p_min, 3),
                                       f.detalle] for f in [r.global_] + r.locales])
            if not self.tabs.isTabVisible(self.tabs.currentIndex()):
                self.tabs.setCurrentWidget(self.tab_2005)
            self.reporte.setPlainText(reporte)
            self.al_actualizar(r)
            return
        if not self.tabs.isTabVisible(self.tabs.currentIndex()):
            self.tabs.setCurrentWidget(self.tabla_normal.parentWidget())
        self.resumen.setStyleSheet("padding: 4px; font-size: 13px;")
        self.resumen.setText(f"<b>qh = {un.fmt(r.qh, 3, signo=False)} {un.actual()}</b> · G = {r.g:g} · h/L = {r.h_l:.2f} · "
                             f"distancia de borde <b>a = {r.a:.2f} m</b>")
        _llenar(self.tabla_normal, [[f.direccion, f.caso, f"{f.cnw:+.2f}", f"{f.cnl:+.2f}", f"{un.fmt(f.pw, 3)}",
                                     f"{un.fmt(f.pl, 3)}"] for f in r.normal])
        _llenar(self.tabla_paralelo, [
            [f.banda, (f"{f.x_desde_m:g} – {f.x_hasta_m:g}" if f.x_hasta_m is not None else f"> {f.x_desde_m:g}"),
             f.caso, f"{f.cn:+.2f}", f"{un.fmt(f.p, 3)}"] for f in r.paralelo])
        filas = [[f"{f.banda_area}  ({f.area_m2_ref} m²) ◄ tu área", f.zona, f"{f.cn_positivo:+.2f}",
                  f"{f.cn_negativo:+.2f}", f"{un.fmt(f.p_positiva, 3)}", f"{un.fmt(f.p_negativa, 3)}"] for f in r.cr]
        filas += [[f.banda_area, f.zona, f"{f.cn_positivo:+.2f}", f"{f.cn_negativo:+.2f}", f"{un.fmt(f.p_positiva, 3)}",
                   f"{un.fmt(f.p_negativa, 3)}"] for f in r.cr_bandas]
        _llenar(self.tabla_cr, filas)
        self.reporte.setPlainText(reporte)
        self.al_actualizar(r)

    def _sin_resultado(self, mensaje: str) -> None:
        self.resumen.setStyleSheet("padding: 4px; font-size: 13px; color: #b45309;")
        self.resumen.setText(mensaje.replace("\n", " "))
        for t in (self.tabla_normal, self.tabla_paralelo, self.tabla_cr, self.tabla_2005):
            t.setRowCount(0)
        self.comparacion.setPlainText("No se puede comparar todavía: " + mensaje.replace("\n", " "))
        self.reporte.setPlainText(mensaje)
        self.al_actualizar(None)

    def exportar_texto(self) -> None:
        if self._ultimo is None:
            QMessageBox.information(self, "Exportar", "Completá datos válidos antes de exportar.")
            return
        ruta, _ = QFileDialog.getSaveFileName(self, "Exportar reporte de cubierta aislada",
                                              "reporte_cubierta_aislada.txt", "Texto (*.txt)")
        if not ruta:
            return
        try:
            with open(ruta, "w", encoding="utf-8") as f:
                f.write(self.reporte.toPlainText())
        except OSError as exc:
            QMessageBox.critical(self, "No se pudo guardar", str(exc))
            return
        QMessageBox.information(self, "Reporte exportado", f"Se guardó el reporte en:\n{ruta}")
