"""Pestaña "Geometría y datos" (PySide6): base, excentricidad, tronco,
materiales, suelo, asentamientos y opciones de armado, más el resumen de
verificaciones. Migración de `fundar/ui/app.py::_build_datos` (Tkinter).

Los widgets leen y escriben el `EstadoFundacion` compartido: cada edición actualiza
`estado.campos` (los mismos textos que consume `fundar.ui.controlador`) y agenda el
recálculo. Los esquemas en planta y cortes todavía no están migrados (pendiente en
ESTADO_MIGRACION_PYSIDE6.md)."""

from __future__ import annotations

import re

from PySide6.QtCore import QSignalBlocker, Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QScrollArea,
    QSplitter,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from ..descripciones import DESCRIPCIONES
from ..estado import ERROR, FALLA, OK, EstadoFundacion

# (clave, etiqueta, unidad). "X_sub" se muestra con subíndice.
CAMPOS_BASE = [
    ("L", "L (largo, x)", "m"), ("B", "B (ancho, y)", "m"),
    ("h", "h (canto)", "m"), ("Df", "D_f (profundidad)", "m"),
    ("recub", "recubrimiento", "m"),
]
CAMPOS_MAT = [("fc", "f'_c", "kg/cm²"), ("fy", "f_y", "kg/cm²")]
CAMPOS_SUELO = [
    ("q_adm", "q_adm (directo)", "t/m²"), ("gamma_suelo", "γ suelo", "t/m³"),
    ("delta", "δ base-suelo", "°"),
    ("cohesion", "c (si se calcula)", "t/m²"), ("phi", "φ (si se calcula)", "°"),
]
CAMPOS_ASENT = [
    ("Es", "Es (inmediato)", "kg/cm²"), ("nu", "ν Poisson", ""),
    ("Cc", "Cc (consolid.)", ""), ("e0", "e0", ""),
    ("H_compresible", "H estrato compr.", "m"),
]
ECC_LADOS = ["centrada", "+x", "-x", "+y", "-y", "+x/+y", "+x/-y", "-x/+y", "-x/-y"]
DIAMETROS_MM = ["6", "8", "10", "12", "16", "20", "25", "30"]
TIPOS_COLUMNA = ["interior", "borde", "esquina"]
JUNTAS = ["no_rugoso", "rugoso", "monolitico"]

# Combos de diámetro del tronco: clave -> valor que muestra la interfaz cuando el
# dato está vacío (la Tkinter hace lo mismo: el combo siempre muestra un diámetro).
DIAMETROS_TRONCO = {
    "tronco_de_esq": "12", "tronco_de_cx": "12", "tronco_de_cy": "12", "tronco_de": "6",
}

_SUB = re.compile(r"_([A-Za-z0-9]+)")


def etiqueta_html(texto: str) -> str:
    """'f_y' -> 'f<sub>y</sub>' (los subíndices que dibujaba la Tkinter a mano)."""
    return _SUB.sub(r"<sub>\1</sub>", texto)


def mm_a_m(texto: str) -> str:
    """'16' (mm) -> '0.016' (m), el formato que espera el controlador; '' queda ''."""
    texto = (texto or "").strip()
    if not texto:
        return ""
    try:
        return str(float(texto) / 1000.0)
    except ValueError:
        return ""


def m_a_mm(texto: str, defecto: str = "") -> str:
    """'0.016' (m) -> '16' (mm) para mostrarlo en el combo de diámetros."""
    try:
        return str(int(round(float(texto) * 1000))) if str(texto).strip() else defecto
    except (TypeError, ValueError):
        return defecto


class DatosPage(QWidget):
    def __init__(self, estado: EstadoFundacion, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._estado = estado
        self._edits: dict[str, QLineEdit] = {}
        self._combos: dict[str, QComboBox] = {}
        self._checks: dict[str, QCheckBox] = {}

        splitter = QSplitter(Qt.Horizontal)
        splitter.addWidget(self._build_formulario())
        splitter.addWidget(self._build_derecha())
        splitter.setStretchFactor(0, 0)
        splitter.setStretchFactor(1, 1)
        splitter.setSizes([700, 520])
        layout = QVBoxLayout(self)
        layout.addWidget(splitter)

        self._poblar_desde_estado()
        estado.datos_reemplazados.connect(self._poblar_desde_estado)
        estado.resultado_cambiado.connect(self._mostrar_resumen)
        self._mostrar_resumen()

    # ------------------------------------------------------------- formulario
    def _build_formulario(self) -> QWidget:
        col1, col2 = QVBoxLayout(), QVBoxLayout()
        col1.addWidget(self._grupo("Base", CAMPOS_BASE))
        col1.addWidget(self._grupo_excentricidad())
        col1.addWidget(self._grupo_tronco())
        col1.addWidget(self._grupo("Materiales", CAMPOS_MAT))
        col1.addStretch()
        col2.addWidget(self._grupo("Suelo", CAMPOS_SUELO))
        col2.addWidget(self._grupo("Asentamientos (A.5, opcional)", CAMPOS_ASENT))
        col2.addWidget(self._grupo_opciones())
        col2.addStretch()

        contenido = QWidget()
        fila = QHBoxLayout(contenido)
        fila.addLayout(col1)
        fila.addLayout(col2)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(contenido)
        return scroll

    def _etiqueta(self, texto: str, clave: str) -> QLabel:
        label = QLabel(etiqueta_html(texto))
        label.setTextFormat(Qt.RichText)
        if clave in DESCRIPCIONES:
            label.setToolTip(DESCRIPCIONES[clave])
        return label

    def _entrada(self, clave: str, unidad: str = "") -> QWidget:
        edit = QLineEdit()
        edit.setMaximumWidth(110)
        edit.setToolTip(DESCRIPCIONES.get(clave, ""))
        edit.textEdited.connect(lambda texto, k=clave: self._estado.set_campo(k, texto))
        self._edits[clave] = edit
        fila = QWidget()
        h = QHBoxLayout(fila)
        h.setContentsMargins(0, 0, 0, 0)
        h.addWidget(edit)
        if unidad:
            h.addWidget(QLabel(unidad))
        h.addStretch()
        return fila

    def _combo(self, clave: str, valores: list[str], unidad: str = "",
               a_estado=None) -> QWidget:
        """Combo cuyo valor se guarda en el estado (con `a_estado` si requiere conversión)."""
        combo = QComboBox()
        combo.addItems(valores)
        combo.setMaximumWidth(110)
        combo.setToolTip(DESCRIPCIONES.get(clave, ""))
        convertir = a_estado or (lambda t: t)
        combo.currentTextChanged.connect(
            lambda texto, k=clave, f=convertir: self._estado.set_campo(k, f(texto)))
        self._combos[clave] = combo
        fila = QWidget()
        h = QHBoxLayout(fila)
        h.setContentsMargins(0, 0, 0, 0)
        h.addWidget(combo)
        if unidad:
            h.addWidget(QLabel(unidad))
        h.addStretch()
        return fila

    def _check(self, clave: str) -> QCheckBox:
        check = QCheckBox()
        check.setToolTip(DESCRIPCIONES.get(clave, ""))
        check.toggled.connect(lambda marcado, k=clave: self._estado.set_campo(k, bool(marcado)))
        self._checks[clave] = check
        return check

    def _grupo(self, titulo: str, campos: list[tuple[str, str, str]]) -> QGroupBox:
        grupo = QGroupBox(titulo)
        form = QFormLayout(grupo)
        for clave, etiqueta, unidad in campos:
            form.addRow(self._etiqueta(etiqueta, clave), self._entrada(clave, unidad))
        return grupo

    def _grupo_excentricidad(self) -> QGroupBox:
        grupo = QGroupBox("Excentricidad (medianera)")
        form = QFormLayout(grupo)
        form.addRow(self._etiqueta("Lado/esquina", "ecc_lado"),
                    self._combo("ecc_lado", ECC_LADOS))
        form.addRow(self._etiqueta("dist. al borde", "ecc_dist"), self._entrada("ecc_dist", "m"))
        self._combos["ecc_lado"].currentTextChanged.connect(self._actualizar_habilitados)
        self._combos["ecc_lado"].currentTextChanged.connect(self._limpiar_dist_si_centrada)
        return grupo

    def _grupo_tronco(self) -> QGroupBox:
        grupo = QGroupBox("Tronco (armadura)")
        form = QFormLayout(grupo)
        for clave, etiqueta, unidad in (
                ("bx", "b_x", "m"), ("by", "b_y", "m"),
                ("tronco_h", "h tronco (sobre NTN)", "m"),
                ("tronco_n_esquina", "n barras esquina", ""),
                ("tronco_n_cara_x", "n barras cara X (c/u)", ""),
                ("tronco_n_cara_y", "n barras cara Y (c/u)", "")):
            form.addRow(self._etiqueta(etiqueta, clave), self._entrada(clave, unidad))
        for clave, etiqueta in (("tronco_de_esq", "d_b esquina"), ("tronco_de_cx", "d_b cara X"),
                                ("tronco_de_cy", "d_b cara Y"), ("tronco_de", "d_b estribos")):
            form.addRow(self._etiqueta(etiqueta, clave), self._combo(clave, DIAMETROS_MM, "mm"))
        form.addRow(self._etiqueta("sep. estribos", "tronco_se"), self._entrada("tronco_se", "cm"))
        form.addRow(self._etiqueta("recubrimiento", "tronco_recub"),
                    self._entrada("tronco_recub", "m"))
        form.addRow(self._etiqueta("gancho en espera", "tronco_gancho"),
                    self._check("tronco_gancho"))
        form.addRow(self._etiqueta("long. patilla", "tronco_patilla"),
                    self._entrada("tronco_patilla", "cm"))
        form.addRow(self._etiqueta("verificar tronco (Bloque C)", "tronco_verificar"),
                    self._check("tronco_verificar"))
        return grupo

    def _grupo_opciones(self) -> QGroupBox:
        grupo = QGroupBox("Opciones de armado")
        form = QFormLayout(grupo)
        form.addRow(self._etiqueta("d_b (barra)", "db"),
                    self._combo("db", DIAMETROS_MM, "mm", a_estado=mm_a_m))
        form.addRow(self._etiqueta("armadura superior", "incluir_sup"), self._check("incluir_sup"))
        form.addRow(self._etiqueta("d_b superior (opc.)", "db_top"),
                    self._combo("db_top", [""] + DIAMETROS_MM, "mm", a_estado=mm_a_m))
        form.addRow(self._etiqueta("d_agg", "d_agg"), self._entrada("d_agg", "m"))
        form.addRow(self._etiqueta("Columna", "tipo_columna"),
                    self._combo("tipo_columna", TIPOS_COLUMNA))
        form.addRow(self._etiqueta("Junta", "superficie_junta"),
                    self._combo("superficie_junta", JUNTAS))
        form.addRow(self._etiqueta("patilla inferior", "patilla_inf"),
                    self._entrada("patilla_inf", "cm"))
        form.addRow(self._etiqueta("patilla superior", "patilla_sup"),
                    self._entrada("patilla_sup", "cm"))
        self._checks["incluir_sup"].toggled.connect(self._actualizar_habilitados)
        return grupo

    # ----------------------------------------------------------------- resumen
    def _build_derecha(self) -> QWidget:
        w = QWidget()
        layout = QVBoxLayout(w)
        grupo = QGroupBox("Resumen de verificaciones")
        v = QVBoxLayout(grupo)
        self._estado_label = QLabel("")
        self._estado_label.setStyleSheet("font-size: 15px; font-weight: bold;")
        self.resumen = QTextBrowser()
        v.addWidget(self._estado_label)
        v.addWidget(self.resumen)
        layout.addWidget(grupo, 1)
        nota = QLabel("Los esquemas en planta y corte todavía no están migrados a esta "
                      "interfaz: disponibles en la versión completa (python run_ui.py).")
        nota.setWordWrap(True)
        nota.setStyleSheet("color: #6b7280;")
        layout.addWidget(nota)
        return w

    def _mostrar_resumen(self) -> None:
        e = self._estado
        color = {OK: "#15803d", FALLA: "#b91c1c", ERROR: "#b91c1c"}.get(e.nivel_estado, "#6b7280")
        self._estado_label.setText(e.texto_estado)
        self._estado_label.setStyleSheet(f"font-size: 15px; font-weight: bold; color: {color};")
        if e.resultado is None:
            texto = e.mensaje or "Se completa al calcular."
            self.resumen.setHtml(f"<i style='color:#6b7280'>{texto}</i>")
            return
        orden: list[str] = []
        falla: dict[str, bool] = {}
        for v in e.resultado.verificaciones:
            if v.nombre not in falla:
                orden.append(v.nombre)
                falla[v.nombre] = False
            if v.demanda > v.capacidad:
                falla[v.nombre] = True
        orden.sort(key=lambda n: not falla[n])          # las que fallan, primero
        if not orden:
            self.resumen.setHtml("<i style='color:#6b7280'>Sin verificaciones calculadas.</i>")
            return
        filas = []
        for nombre in orden:
            icono, c = ("✘", "#b91c1c") if falla[nombre] else ("✔", "#15803d")
            filas.append(f"<span style='color:{c}; font-weight:bold'>{icono}&nbsp; {nombre}</span>")
        self.resumen.setHtml("<br>".join(filas))

    # -------------------------------------------------------------- sincronía
    def _poblar_desde_estado(self) -> None:
        """Vuelca `estado.campos` a los widgets (sin disparar señales de edición)."""
        campos = self._estado.campos
        defectos: dict[str, str] = {}
        for clave, edit in self._edits.items():
            with QSignalBlocker(edit):
                edit.setText(str(campos.get(clave, "") or ""))
        for clave, combo in self._combos.items():
            valor = str(campos.get(clave, "") or "")
            if clave in ("db", "db_top"):
                valor = m_a_mm(valor, defecto="16" if clave == "db" else "")
                if clave == "db" and not campos.get("db"):
                    defectos["db"] = mm_a_m(valor)
            elif clave in DIAMETROS_TRONCO and not valor:
                valor = DIAMETROS_TRONCO[clave]
                defectos[clave] = valor      # el combo muestra un diámetro: el dato lo acompaña
            elif clave == "ecc_lado" and not valor:
                valor = "centrada"
            with QSignalBlocker(combo):
                combo.setCurrentText(valor)
        for clave, check in self._checks.items():
            with QSignalBlocker(check):
                check.setChecked(bool(campos.get(clave, clave in ("incluir_sup", "tronco_verificar"))))
        self._actualizar_habilitados()
        if defectos:
            self._estado.set_campos(**defectos)

    def _limpiar_dist_si_centrada(self, lado: str) -> None:
        """Con la columna centrada no hay distancia al borde (igual que la Tkinter)."""
        if lado == "centrada":
            with QSignalBlocker(self._edits["ecc_dist"]):
                self._edits["ecc_dist"].clear()
            self._estado.set_campo("ecc_dist", "")

    def _actualizar_habilitados(self, *_args) -> None:
        self._edits["ecc_dist"].setEnabled(self._combos["ecc_lado"].currentText() != "centrada")
        con_sup = self._checks["incluir_sup"].isChecked()
        self._combos["db_top"].setEnabled(con_sup)
        self._edits["patilla_sup"].setEnabled(con_sup)
