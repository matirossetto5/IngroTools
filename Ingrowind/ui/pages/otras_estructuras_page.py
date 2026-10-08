"""Página «Otras estructuras» (PySide6): accesorios y estructuras sobre edificios — equipos sobre
techo (Art. 4.5.1 / 5.8), parapetos (Art. 2.4.5 / 5.6), voladizos de cubierta (Art. 2.4.4 / 5.7) y
aleros adosados (Art. 5.9). La modalidad elegida decide qué campos se muestran. Se recalcula sola
al editar; los errores de datos se muestran en el panel. El cálculo vive en
``gui/ejecutar_otras_estructuras.py`` (sin Qt)."""

from __future__ import annotations

from datetime import date

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import (
    QCheckBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from gui.ejecutar_edificio_cr import FORMAS_CUBIERTA
from gui.ejecutar_edificio_sprfv import ErrorEntrada
from gui.ejecutar_otras_estructuras import (
    CLASIFICACIONES,
    MODOS,
    calcular_otras,
    generar_reporte_otras,
)

from ..modelo_edificio import mensaje_de_error
from ..modelo_otras import (
    CAMPOS_DE_MODO,
    CHECKS_DE_MODO,
    POR_DEFECTO_DE_MODO,
    VALORES_POR_DEFECTO,
    armar_args_otras,
)
from ..widgets.formulario import Formulario
from ..widgets.reporte_view import ReporteView
from ..widgets.tabla_secciones import crear_tabla, poblar
from .cr_edificio_page import MAL, MUTED, RETARDO_MS, escribir_pdf

ETIQUETAS = {
    "B": "Ancho del edificio B [m]", "L": "Largo del edificio L [m]",
    "Af": "Área proyectada vertical del equipo Af [m²]",
    "Ar": "Área proyectada horizontal del equipo Ar [m²]",
    "A_pared": "Área de la pared del equipo [m²] (vacío = omitir)",
    "hp": "Altura del parapeto hp [m]", "theta_techo": "Ángulo del techo θ [grados]",
    "cp_superior_sprfv": "Cp superior Fig. 2.4-1 [opcional, para el SPRFV]",
    "hc_he": "Relación hc/he del alero", "areas": "Áreas efectivas de viento [m²]",
}
CHECKS = {
    "con_voladizo": "Cubierta con voladizo (Fig. 5.3-2A, Nota 7)",
    "volumen_interno": "El voladizo encierra un volumen interno (aplica GCpi)",
    "interpolar": "Interpolar en h (20 m < h < 30 m, Excepciones del Art. 5.9)",
}
NOTAS = {
    "equipos": "Equipos sobre el techo de un edificio: B y L son las dimensiones del edificio; qh se "
               "evalúa a su altura media h.",
    "parapetos": "El SPRFV vale para cualquier h; el C&R usa las figuras de la Parte 1 (h ≤ 20 m).",
    "voladizos": "El GCp de la cara inferior es el de la pared adyacente (zona 4 o 5), con el mismo "
                 "área que la cara superior. Solo h ≤ 20 m.",
    "aleros": "Alero adosado a una pared, con pendiente ≤ 2 %. p = qh·(GCp), sin GCpi.",
}


class OtrasEstructurasPage(QWidget):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._resultado = None
        self._fm = Formulario(self, VALORES_POR_DEFECTO)
        self._edits = self._fm.edits
        self._combos = self._fm.combos
        self._checks: dict[str, QCheckBox] = {}
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(RETARDO_MS)
        self._timer.timeout.connect(self.calcular)

        raiz = QHBoxLayout(self)
        raiz.addWidget(self._construir_formulario())
        raiz.addWidget(self._construir_resultado(), 1)
        self._fm.conectar_cambios(self._programar)
        for check in self._checks.values():
            check.toggled.connect(self._programar)
        self._modo.currentIndexChanged.connect(self._on_modo)
        self._on_modo(aplicar_defectos=False)
        self.calcular()

    # ------------------------------------------------------------------ formulario
    def _construir_formulario(self) -> QWidget:
        panel = QWidget()
        panel.setFixedWidth(400)
        layout = QVBoxLayout(panel)
        layout.addWidget(QLabel("<b>Accesorios y otras estructuras</b>"))
        self._form = form = QFormLayout()
        fm = self._fm
        self._modo = fm.combo(form, "modo", "Modalidad", MODOS)
        self._modo.clear()
        for clave, texto in MODOS.items():
            self._modo.addItem(texto, clave)
        self.lbl_nota = QLabel("")
        self.lbl_nota.setWordWrap(True)
        self.lbl_nota.setStyleSheet(f"color: {MUTED};")
        form.addRow(self.lbl_nota)
        fm.campo(form, "h", "Altura h del edificio [m]")
        for clave in ("B", "L", "Af", "Ar", "A_pared", "hp"):
            fm.campo(form, clave, ETIQUETAS[clave])
        self._clasif = fm.combo(form, "clasificacion", "Cerramiento del parapeto / voladizo",
                                list(CLASIFICACIONES))
        self._forma = fm.combo(form, "forma_cubierta", "Forma de cubierta", FORMAS_CUBIERTA)
        self._forma.clear()
        for k, texto in FORMAS_CUBIERTA.items():
            self._forma.addItem(texto, k)
        self._forma.setCurrentIndex(self._forma.findData("dos_aguas"))
        fm.campo(form, "theta_techo", ETIQUETAS["theta_techo"])
        self._zona = fm.combo(form, "zona_pared", "Zona de pared adyacente", ["4", "5"])
        fm.campo(form, "cp_superior_sprfv", ETIQUETAS["cp_superior_sprfv"])
        fm.campo(form, "hc_he", ETIQUETAS["hc_he"])
        for clave, texto in CHECKS.items():
            check = QCheckBox(texto)
            check.setChecked(clave == "con_voladizo")
            self._checks[clave] = check
            form.addRow(check)
        fm.campo(form, "areas", ETIQUETAS["areas"])
        fm.agregar_viento(form)                  # sin cerramiento del edificio
        layout.addLayout(form)

        fila = QHBoxLayout()
        restablecer = QPushButton("Restablecer valores")
        restablecer.clicked.connect(self.restablecer)
        fila.addWidget(restablecer)
        fila.addStretch()
        layout.addLayout(fila)
        exportar = QPushButton("Exportar memoria de cálculo (PDF)…")
        exportar.clicked.connect(self.exportar_pdf)
        layout.addWidget(exportar)
        layout.addStretch()
        return panel

    def modo(self) -> str:
        return self._modo.currentData()

    def valores(self) -> dict:
        v = self._fm.valores()
        v["modo"] = self.modo()
        v["forma_cubierta"] = self._forma.currentData()
        return v

    def _widget_de(self, clave: str):
        return {"forma_cubierta": self._forma, "clasificacion": self._clasif,
                "zona_pared": self._zona}.get(clave) or self._edits[clave]

    def _on_modo(self, *_args, aplicar_defectos: bool = True) -> None:
        modo = self.modo()
        usa = set(CAMPOS_DE_MODO[modo])
        if aplicar_defectos:
            for clave, valor in POR_DEFECTO_DE_MODO[modo].items():
                self._combos[clave].setCurrentText(valor)
        todos = {c for campos in CAMPOS_DE_MODO.values() for c in campos}
        for clave in todos:
            self._form.setRowVisible(self._widget_de(clave), clave in usa)
        usados = set(CHECKS_DE_MODO.get(modo, ()))
        for clave, check in self._checks.items():
            check.setVisible(clave in usados)
        self.lbl_nota.setText(NOTAS[modo])
        self._programar()

    # ------------------------------------------------------------------- resultado
    def _construir_resultado(self) -> QWidget:
        self.tabs = QTabWidget()
        pagina = QWidget()
        lp = QVBoxLayout(pagina)
        self.lbl_resumen = QLabel("")
        self.lbl_resumen.setWordWrap(True)
        lp.addWidget(self.lbl_resumen)
        self.tabla = crear_tabla()
        lp.addWidget(self.tabla, 1)
        self.lbl_avisos = QLabel("")
        self.lbl_avisos.setWordWrap(True)
        self.lbl_avisos.setStyleSheet(f"color: {MAL};")
        lp.addWidget(self.lbl_avisos)
        self.lbl_error = QLabel("")
        self.lbl_error.setWordWrap(True)
        self.lbl_error.setStyleSheet(f"color: {MAL}; font-weight: bold;")
        lp.addWidget(self.lbl_error)
        self.tabs.addTab(pagina, "Resultados")
        self.reporte = ReporteView()
        self.tabs.addTab(self.reporte, "Reporte / memoria de cálculo")
        return self.tabs

    def _programar(self, *_args) -> None:
        self._timer.start()

    def calcular(self) -> bool:
        """Recalcula con los datos actuales. Devuelve True si hay un resultado válido."""
        self._timer.stop()
        try:
            self._resultado = calcular_otras(armar_args_otras(
                self.valores(), {k: c.isChecked() for k, c in self._checks.items()}))
        except ErrorEntrada as exc:
            self._resultado = None
            self.lbl_error.setText(mensaje_de_error(exc))
            self.lbl_resumen.setText("")
            self.lbl_avisos.setText("")
            self.tabla.setRowCount(0)
            self.reporte.set_resultado("")
            return False
        self.lbl_error.setText("")
        r = self._resultado
        self.lbl_resumen.setText(f"<b>qh = {r.qh:.0f} N/m²</b> (z = h) · {MODOS[r.modo]}<br>"
                                 + " ".join(r.parametros))
        poblar(self.tabla, r.secciones)
        self.lbl_avisos.setText("\n".join("⚠ " + a for a in r.avisos))
        self.reporte.set_resultado(generar_reporte_otras(r))
        return True

    def restablecer(self) -> None:
        self._fm.restablecer()
        self._forma.setCurrentIndex(self._forma.findData("dos_aguas"))
        for clave, check in self._checks.items():
            check.setChecked(clave == "con_voladizo")
        self._modo.setCurrentIndex(self._modo.findData("equipos"))
        self._on_modo(aplicar_defectos=True)
        self.calcular()

    # ------------------------------------------------------------------- exportar
    def exportar_pdf(self) -> None:
        if self._resultado is None and not self.calcular():
            QMessageBox.critical(self, "No se puede exportar", self.lbl_error.text())
            return
        ruta, _ = QFileDialog.getSaveFileName(
            self, "Exportar memoria de cálculo",
            f"memoria_calculo_otras_estructuras_{date.today().isoformat()}.pdf",
            "Documento PDF (*.pdf)")
        if not ruta:
            return
        try:
            escribir_pdf(ruta, generar_reporte_otras(self._resultado),
                         "Memoria de cálculo — Otras estructuras")
        except OSError as exc:
            QMessageBox.critical(self, "No se pudo guardar el PDF", str(exc))
            return
        QMessageBox.information(self, "Memoria exportada",
                                f"Se guardó la memoria de cálculo en:\n{ruta}")
