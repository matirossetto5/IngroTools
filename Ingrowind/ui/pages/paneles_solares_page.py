"""Pestaña «Paneles solares» (PySide6): sobre techo de bajo perfil (Art. 4.5.3 / 5.11), paralelos al techo
(Art. 4.5.4) y sobre el terreno con inclinación fija (Art. 4.5.5). Usa `gui.ejecutar_paneles_solares`
(núcleo sin UI). Cada instalación muestra solo sus datos; se recalcula sola al editar."""

from __future__ import annotations

import argparse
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

from gui.ejecutar_paneles_solares import (
    MODOS,
    ErrorEntrada,
    calcular_resultados_paneles,
    generar_reporte_paneles,
)

from reportes.escenas_tipologias import casos_paneles, escena_paneles

from reportes import unidades as un
from ..widgets.formulario import DEFECTOS_VIENTO, FormularioBase
from ..widgets.pagina import PaginaTipologia
from ..widgets.reporte import rotular_encabezados, MemoriaGuiada
from ..widgets.seccion import nota

logger = logging.getLogger(__name__)

RETARDO_MS = 200
FORMAS = {"dos_aguas": "A dos aguas (o plana)", "cuatro_aguas": "A cuatro aguas"}
ETIQUETA_MODO = list(MODOS.values())
DEFECTOS = {
    "modo": MODOS["techo_inclinado"], "area": "2",
    # sobre techo
    "altura": "10", "omega": "10", "theta_techo": "3", "h2": "0.8", "d0": "6", "d1": "", "d2": "",
    "cuerda": "2.0", "h1": "", "parapeto": "0.5", "wl": "40", "ws": "20", "cerca_del_borde": "1",
    "forma": FORMAS["dos_aguas"], "voladizo": "", "zona_1_prima": "",
    # sobre el terreno
    "lc": "2.5", "wg": "30", "omega_t": "25", "h_conjunto": "1.5", "s_filas": "6", "sp": "0.02", "s_l": "0.3",
    "s_t": "6", "numero_filas": "5", "frecuencia": "",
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


class PanelesSolaresPage(PaginaTipologia, FormularioBase):
    TITULO = "Paneles solares — Arts. 4.5.3 a 4.5.5"
    SUBTITULO = ("Paneles de bajo perfil sobre techo, paralelos al techo o sobre el terreno con inclinación fija. "
                 "Cada instalación muestra solo sus datos; se recalcula al editar.")
    ARCHIVO = "memoria_paneles_solares"
    TARJETAS = {
        "neg": ("p (−) máx.", "Mayor succión de diseño sobre el panel"),
        "pos": ("p (+) máx.", "Mayor presión de diseño sobre el panel"),
        "qh": ("qh", "Presión dinámica de referencia"),
        "extra": ("Instalación", "Tipo de instalación calculada"),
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
        self.restablecer(avisar=False)
        self._campos["modo"].currentIndexChanged.connect(self._mostrar_grupos)
        self.conectar_cambios(lambda *_: self._timer.start())
        self._mostrar_grupos()
        self.actualizar()

    # ---------------------------------------------------------------- formulario
    def _build_formulario(self) -> None:
        inst = self.seccion("Instalación")
        inst.form.addRow("Instalación", self._combo("modo", ETIQUETA_MODO))
        inst.form.addRow("Área efectiva del elemento [m²]", self._texto("area"))

        # --- sobre techo (4.5.3 y 4.5.4)
        self.g_techo = f = self.seccion("Panel sobre techo")
        f.form.addRow("h, altura media del edificio [m]", self._texto("altura"))
        f.form.addRow("ω, ángulo panel–techo [°]", self._texto("omega"))
        f.form.addRow("θ del techo [°]", self._texto("theta_techo"))
        f.form.addRow("h2, borde superior del panel [m]", self._texto("h2"))
        f.form.addRow("d0, distancia al borde del techo [m]", self._texto("d0"))
        f.form.addRow("d1 [m] (vacío = fila simple)", self._texto("d1"))
        f.form.addRow("d2 [m] (vacío = sin definir)", self._texto("d2"))
        f.form.addRow(nota("ω de 0 a 35° y θ ≤ 7° en el Art. 4.5.3; ω ≤ 2° para paneles paralelos (Art. 4.5.4)."))

        self.g_inclinado = f = self.seccion("Bajo perfil sobre techo (Art. 4.5.3)")
        f.form.addRow("Lp, cuerda del panel [m]", self._texto("cuerda"))
        f.form.addRow("h1 [m] (vacío = no verificar)", self._texto("h1"))
        f.form.addRow("hpt, altura del parapeto [m]", self._texto("parapeto"))
        f.form.addRow("WL, mayor dimensión del edificio [m]", self._texto("wl"))
        f.form.addRow("WS, menor dimensión del edificio [m]", self._texto("ws"))
        f.form.addRow(self._check("cerca_del_borde", "A ≤ 1,5·Lp del borde expuesto de su fila (γE = 1,5)"))
        f.form.addRow(nota("Lp ≤ 2,10 m y h1 ≤ 0,65 m."))

        self.g_paralelo = f = self.seccion("Paralelo al techo (Art. 4.5.4)")
        f.form.addRow("Forma de cubierta", self._combo("forma", list(FORMAS.values())))
        f.form.addRow(self._check("voladizo", "Con voladizo (solo θ ≤ 7°)"))
        f.form.addRow(self._check("zona_1_prima", "Incluir zona 1' (θ ≤ 7°)"))
        f.form.addRow(nota("Usa los (GCp) del Cap. 5 para la zona de techo donde está el panel."))

        # --- sobre el terreno (4.5.5)
        self.g_terreno = f = self.seccion("Sobre el terreno (Art. 4.5.5)")
        f.form.addRow("Lc, cuerda del panel [m]", self._texto("lc"))
        f.form.addRow("Wg, ancho del conjunto [m]", self._texto("wg"))
        f.form.addRow("ω, ángulo panel–terreno [°]", self._texto("omega_t"))
        f.form.addRow("h, altura de referencia [m]", self._texto("h_conjunto"))
        f.form.addRow("S, separación entre filas [m]", self._texto("s_filas"))
        f.form.addRow("Sp, huelgo entre paneles [m]", self._texto("sp"))
        f.form.addRow("SL, separación longitudinal [m]", self._texto("s_l"))
        f.form.addRow("ST, separación transversal [m]", self._texto("s_t"))
        f.form.addRow("Cantidad de filas", self._texto("numero_filas"))
        f.form.addRow("n, frecuencia natural [Hz]", self._texto("frecuencia"))
        f.form.addRow(nota("Fig. 4.5-9: Lc 1,8 a 4,4 m; Wg/Lc ≥ 7; ω 0 a 60°; 0,5 ≤ h/Lc ≤ 0,8 (qh se evalúa "
                           "en h); 0,2 ≤ Lc/S ≤ 0,6; Sp ≤ 0,014·Lc; SL ≤ 0,25·Lc; ST ≤ 2·S; ≥ 3 filas. n es "
                           "opcional (para Ns)."))

        sitio = self.seccion("Viento y terreno")
        self.agregar_campos_sitio(sitio.form)

    # ------------------------------------------------------------ 3D y tarjetas
    def casos_3d(self, r) -> list[str]:
        return casos_paneles(r)

    def escena_3d(self, r, caso: str):
        return escena_paneles(r, caso)

    def paso_de_figura(self, caso: str) -> str:
        return "Presiones"

    def tarjetas_de(self, r) -> dict[str, tuple[str, str]]:
        modo = self.valor("modo").split(" (")[0]
        qh = (f"{un.fmt(r.qh, 3, signo=False)} {un.actual()}", " · ".join(f"{k} = {v:.2f}" for k, v in list(r.factores.items())[:2]))
        if r.filas:
            neg = min(r.filas, key=lambda f: f.p_negativa)
            pos = max(r.filas, key=lambda f: f.p_positiva)
            return {"neg": (f"{un.fmt(neg.p_negativa, 3)} {un.actual()}", neg.zona),
                    "pos": (f"{un.fmt(pos.p_positiva, 3)} {un.actual()}", pos.zona),
                    "qh": qh, "extra": (modo, "")}
        if r.filas_terreno:
            fn = max(r.filas_terreno, key=lambda f: f.fn_n)
            mc = max(r.filas_terreno, key=lambda f: f.mc_nm)
            return {"neg": (f"±{fn.fn_n / 1000:.2f} kN", f"Fn máx. · {fn.zona}"),
                    "pos": (f"±{mc.mc_nm / 1000:.2f} kN·m", f"Mc máx. · {mc.zona}"),
                    "qh": qh, "extra": (modo, "")}
        return {"qh": qh, "extra": (modo, "")}

    def _modo(self) -> str:
        return next(k for k, v in MODOS.items() if v == self.valor("modo"))

    def _mostrar_grupos(self) -> None:
        modo = self._modo()
        self.g_techo.setVisible(modo != "terreno")
        self.g_inclinado.setVisible(modo == "techo_inclinado")
        self.g_paralelo.setVisible(modo == "techo_paralelo")
        self.g_terreno.setVisible(modo == "terreno")
        self.renumerar()

    def _build_resultados(self) -> QWidget:
        self.tabs = QTabWidget()
        self.resumen = QLabel("")
        self.resumen.setWordWrap(True)
        self.resumen.setStyleSheet("padding: 4px; font-size: 13px;")
        self.tabla_techo = _tabla(["Zona", "Coef. (+)", "Coef. (−)", "p (+) [N/m²]", "p (−) [N/m²]", "Detalle"])
        self.tabla_terreno = _tabla(["Zona", "GCgn", "GCgm", "±Fn [N]", "±Mc [N·m]", "Fh mín [N]"])
        pagina = QWidget()
        lay = QVBoxLayout(pagina)
        lay.addWidget(self.resumen)
        lay.addWidget(self.tabla_techo, 1)
        lay.addWidget(self.tabla_terreno, 1)
        self.nota = QLabel("")
        self.nota.setWordWrap(True)
        self.nota.setStyleSheet("color: #b45309;")
        lay.addWidget(self.nota)
        self.tabs.addTab(pagina, "Resultados")
        self.reporte = MemoriaGuiada()
        self.tabs.addTab(self.reporte, "Reporte / memoria de cálculo")
        return self.tabs

    # ---------------------------------------------------------------- lectura
    def armar_args(self) -> argparse.Namespace:
        modo = self._modo()
        comunes = dict(
            modo=modo, area=self._leer_float("area", "Área efectiva"),
            v=self._leer_float("v", "Velocidad básica del viento"), exposicion=self.valor("exposicion"),
            kzt=self._leer_float("kzt", "Factor topográfico Kzt"), altitud=self._leer_float("altitud", "Altitud"))
        if modo == "terreno":
            return argparse.Namespace(
                **comunes, altura=None,
                lc=self._leer_float("lc", "Lc"), wg=self._leer_float("wg", "Wg"),
                omega=self._leer_float("omega_t", "ω"), h_conjunto=self._leer_float("h_conjunto", "h"),
                s_filas=self._leer_float("s_filas", "S"), sp=self._leer_float("sp", "Sp"),
                s_l=self._leer_float("s_l", "SL"), s_t=self._leer_float("s_t", "ST"),
                numero_filas=int(self._leer_float("numero_filas", "Cantidad de filas")),
                frecuencia=self._leer_float_opcional("frecuencia", "Frecuencia n"))
        forma = next(k for k, v in FORMAS.items() if v == self.valor("forma"))
        return argparse.Namespace(
            **comunes, altura=self._leer_float("altura", "h"), omega=self._leer_float("omega", "ω"),
            theta_techo=self._leer_float("theta_techo", "θ del techo"), altura_panel_h2=self._leer_float("h2", "h2"),
            d0=self._leer_float("d0", "d0"), d1=self._leer_float_opcional("d1", "d1"),
            d2=self._leer_float_opcional("d2", "d2"),
            cuerda=self._leer_float("cuerda", "Lp") if modo == "techo_inclinado" else 0.0,
            h1=self._leer_float_opcional("h1", "h1"), parapeto=self._leer_float("parapeto", "hpt"),
            wl=self._leer_float("wl", "WL"), ws=self._leer_float("ws", "WS"),
            cerca_del_borde=self.marcado("cerca_del_borde"), forma=forma, voladizo=self.marcado("voladizo"),
            zona_1_prima=self.marcado("zona_1_prima"))

    def restablecer(self, avisar: bool = True) -> None:
        for clave, valor in DEFECTOS.items():
            self.poner(clave, valor)
        if avisar:
            self.actualizar()

    # ---------------------------------------------------------------- cálculo
    def actualizar(self) -> None:
        """Recalcula con el formulario actual; datos inválidos se muestran como aviso, no como excepción."""
        self._timer.stop()
        try:
            args = self.armar_args()
            self._ultimo = calcular_resultados_paneles(args)
            reporte = generar_reporte_paneles(args)
        except ErrorEntrada as exc:
            self._ultimo = None
            self._sin_resultado(self.mensaje_error(exc))
            return
        except (ValueError, ZeroDivisionError) as exc:
            self._ultimo = None
            self._sin_resultado(f"Datos inválidos: {exc}")
            return
        except Exception:  # noqa: BLE001 -- se dispara en cada tecla: nunca debe romper la interfaz
            logger.exception("Error inesperado en Paneles solares")
            self._ultimo = None
            self._sin_resultado("Error inesperado: revisá los datos.")
            return
        r = self._ultimo
        self.resumen.setStyleSheet("padding: 4px; font-size: 13px;")
        texto = f"<b>qh = {un.fmt(r.qh, 3, signo=False)} {un.actual()}</b>"
        texto += "".join(f" · {k} = {v:.2f}" for k, v in r.factores.items())
        if r.expuesto is not None:
            texto += f" · panel {'expuesto' if r.expuesto else 'no expuesto'}"
        if r.dp is not None:
            texto += f" · dp = {r.dp:.1f} m"
        self.resumen.setText(texto)
        self.tabla_techo.setVisible(bool(r.filas))
        self.tabla_terreno.setVisible(bool(r.filas_terreno))
        _llenar(self.tabla_techo, [[f.zona, f"{f.coef_positivo:+.3f}", f"{f.coef_negativo:+.3f}", f"{un.fmt(f.p_positiva, 3)}",
                                    f"{un.fmt(f.p_negativa, 3)}", f.detalle] for f in r.filas])
        _llenar(self.tabla_terreno, [[f.zona, f"{f.gcgn:.3f}", f"{f.gcgm:.3f}", f"{f.fn_n:.0f}", f"{f.mc_nm:.0f}",
                                      f"{f.fh_min_n:.0f}"] for f in r.filas_terreno])
        self.nota.setText("\n".join(r.avisos))
        self.reporte.setPlainText(reporte)
        self.al_actualizar(r)

    def _sin_resultado(self, mensaje: str) -> None:
        self.resumen.setStyleSheet("padding: 4px; font-size: 13px; color: #b45309;")
        self.resumen.setText(mensaje.replace("\n", " "))
        for t in (self.tabla_techo, self.tabla_terreno):
            t.setRowCount(0)
        self.nota.setText("")
        self.reporte.setPlainText(mensaje)
        self.al_actualizar(None)

    def exportar_texto(self) -> None:
        if self._ultimo is None:
            QMessageBox.information(self, "Exportar", "Completá datos válidos antes de exportar.")
            return
        ruta, _ = QFileDialog.getSaveFileName(self, "Exportar reporte de paneles solares",
                                              "reporte_paneles_solares.txt", "Texto (*.txt)")
        if not ruta:
            return
        try:
            with open(ruta, "w", encoding="utf-8") as f:
                f.write(self.reporte.toPlainText())
        except OSError as exc:
            QMessageBox.critical(self, "No se pudo guardar", str(exc))
            return
        QMessageBox.information(self, "Reporte exportado", f"Se guardó el reporte en:\n{ruta}")
