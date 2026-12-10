"""Editor de UNA correa del proyecto: pestañas Perfil y geometría, Cargas, Configuración, Resultado y Diagramas.

No conoce archivos ni proyectos: edita el dict `caso` recibido y lo devuelve con `obtener_caso()`; el cálculo es
el mismo de siempre (`entrada.construir_entrada` + `main.calcular_correa*`)."""

from __future__ import annotations

import logging

from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg
from matplotlib.figure import Figure
from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QCompleter,
    QFormLayout,
    QFrame,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QRadioButton,
    QScrollArea,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from ..cargas import carga_correa_local, pasos_de_combinacion, pasos_hipotesis
from ..catalogo import CATALOGO_C, CATALOGO_Z, buscar_c, buscar_z
from ..dominio import (
    Acero,
    ConfiguracionArmado,
    GeometriaPortico,
    OpcionesCombinacion,
    PerfilCZ,
    TipoArmado,
    perfil_con_espesor,
)
from ..entrada import (
    CB_FIJO,
    FRACCION_EMPALME_Z_POR_LADO,
    SEPARACION_TORNILLOS_CM,
    configuracion_ltb_dict,
    construir_entrada,
    entrada_comun,
    f_opt,
    longitud_empalme_z,
    longitud_solape_de_geometria,
    opciones_combinacion_dict,
    solapes_automaticos,
    validar_entrada,
)
from ..main import (
    ReporteCorrea,
    calcular_correa,
    calcular_correa_dos_secciones,
    calcular_correa_verificacion_empalmes,
)
from ..materiales import CATALOGO_ACEROS
from ..materiales import acero as acero_por_nombre
from ..proyecto import CORREA_LATERAL_POR_TIPO, NOMBRES_TIPO_CORREA, TIPO_ELEMENTO_FLECHA_POR_TIPO
from ..seleccion_catalogo import CandidatoCatalogo, proponer_perfil_catalogo
from ..ui_dibujos import (
    dibujar_carga_correa,
    dibujar_diagrama_corte,
    dibujar_diagrama_flecha,
    dibujar_diagrama_momento,
    dibujar_elevacion_correa,
    dibujar_pendiente,
    dibujar_seccion,
    dibujar_seccion_espalda_espalda,
    dibujar_seccion_tubo,
)
from .campos import Num, al_cambiar, ayuda, poner_combo, poner_texto, texto_numero
from .dialogos import (
    ROJO,
    VERDE,
    DialogoHipotesis,
    DialogoPropuestaCatalogo,
    agregar_fila,
    tabla,
    vaciar,
)
from .progreso import DialogoProgreso

logger = logging.getLogger(__name__)

TIPOS_ELEMENTO_FLECHA = ["cubierta", "lateral", "entrepiso"]
# Lo que puede fallar al leer el formulario mientras el usuario todavía tipea: número a medio escribir (ValueError)
# o perfil de catálogo inexistente (KeyError). Otra excepción es un bug: se deja propagar.
_ERRORES_DE_FORMULARIO = (ValueError, KeyError)

# Nivel con que se cargó la acción de viento W (factor de carga en las combinaciones últimas).
_ETIQUETA_VIENTO = {
    "1.6": "1,6 — W de servicio (CIRSOC 102-2005)",
    "1.5": "1,5 — W de servicio (admisible, nota (*) de A.4.3)",
    "1": "1,0 — W último (CIRSOC 102-25 / Ingrowind)",
}
_NOMBRES_ARMADO = {"simple": "SIMPLE", "espalda_espalda": "ESPALDA CON ESPALDA", "tubo": "TUBO (dos C enfrentadas)"}
# Espesores normalizados de chapa conformada en frío del catálogo PENTA-KA: candidatos para la propuesta automática
# de espesor de vanos intermedios, de más delgado a más grueso.
_ESPESORES_CATALOGO_MM = (0.9, 1.25, 1.6, 2.0, 2.5, 3.2, 4.75)
_ETIQUETAS_A_CLAVE = {"Vanos intermedios": "intermedio", "Tramo con empalme": "con_empalme",
                      "Tramo sin empalme": "sin_empalme"}
_CLAVE_A_MOSTRAR = {"extremo": "vanos extremos", "intermedio": "vanos intermedios", "con_empalme": "tramo con empalme",
                    "sin_empalme": "tramo sin empalme"}


def _pagina(contenido: QWidget) -> QScrollArea:
    """Pestaña con scroll vertical."""
    area = QScrollArea()
    area.setWidgetResizable(True)
    area.setFrameShape(QFrame.Shape.NoFrame)
    area.setWidget(contenido)
    return area


def _grupo(titulo: str) -> tuple[QGroupBox, QFormLayout]:
    g = QGroupBox(titulo)
    form = QFormLayout(g)
    form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
    return g, form


def _negrita(texto: str) -> QLabel:
    lab = QLabel(texto)
    lab.setStyleSheet("font-weight: 600;")
    return lab


def _fmt_gob(valor: float, unidad: str, c) -> str:
    return "— (sin combinaciones de este tipo)" if c is None else f"{c.nombre} → {valor:.4f} {unidad}"


class EditorCorrea(QWidget):
    """Reproduce las pestañas de entrada y de resultados de una correa."""

    def __init__(self, caso: dict, tipo_correa: str = "cubierta", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.caso = caso
        self.tipo_correa = tipo_correa
        self.hipotesis: list[dict] = []
        self._reportes: dict[str, ReporteCorrea | None] = {
            "extremo": None, "intermedio": None, "con_empalme": None, "sin_empalme": None}
        self._reporte_actual: ReporteCorrea | None = None
        self._cargando = False
        self._pasos_res: list[list] = []
        self._notas_res: list[str] = []
        self._formulas_res: list[str] = []
        self._pasos_cargas: list[list] = []

        self._timer_dibujo = QTimer(self)
        self._timer_dibujo.setSingleShot(True)
        self._timer_dibujo.setInterval(150)
        self._timer_dibujo.timeout.connect(self._dibujar_esquemas)

        col = QVBoxLayout(self)
        col.setContentsMargins(0, 0, 0, 0)
        col.addLayout(self._barra_superior())
        col.addWidget(self._banner())
        self.tabs = QTabWidget()
        self.tab_perfil = self._tab_perfil_geometria()
        self.tab_cargas = self._tab_cargas()
        self.tab_cfg = self._tab_configuracion()
        self.tab_res = self._tab_resultado()
        self.tab_diag = self._tab_diagramas()
        for w, nombre in ((self.tab_perfil, "Perfil y geometría"), (self.tab_cargas, "Cargas"),
                          (self.tab_cfg, "Configuración"), (self.tab_res, "Resultado"),
                          (self.tab_diag, "Diagramas")):
            self.tabs.addTab(_pagina(w), nombre)
        col.addWidget(self.tabs, 1)
        self.status = QLabel("Listo.")
        self.status.setStyleSheet("color: #64738a; padding: 4px 8px;")
        col.addWidget(self.status)

        self._conectar_cambios()
        self.cargar_caso(caso)

    # ------------------------------------------------------------------ barra y banner
    def _barra_superior(self) -> QHBoxLayout:
        fila = QHBoxLayout()
        fila.setContentsMargins(8, 8, 8, 4)
        self.btn_calcular = QPushButton("Calcular")
        self.btn_calcular.setObjectName("primaryButton")
        self.btn_calcular.clicked.connect(self.calcular)
        fila.addWidget(self.btn_calcular)
        fila.addWidget(ayuda("Cargá los datos en las pestañas y presioná Calcular para ver el Resultado.", 700))
        fila.addStretch()
        return fila

    def _banner(self) -> QWidget:
        """Franja SIEMPRE visible: tipo de correa, armado de la sección y avisos si 'Correa lateral' o el límite
        de flecha ya no coinciden con el tipo de correa del proyecto."""
        w = QWidget()
        fila = QHBoxLayout(w)
        fila.setContentsMargins(8, 2, 8, 2)
        self.lbl_banner_tipo = _negrita("")
        self.lbl_banner_armado = _negrita("")
        self.lbl_banner_aviso = QLabel("")
        self.lbl_banner_aviso.setStyleSheet("color: #B45309;")
        self.lbl_banner_aviso.setWordWrap(True)
        fila.addWidget(self.lbl_banner_tipo)
        fila.addWidget(QLabel("·"))
        fila.addWidget(self.lbl_banner_armado)
        fila.addWidget(self.lbl_banner_aviso, 1)
        return w

    def _actualizar_banner(self) -> None:
        self.lbl_banner_tipo.setText(
            f"Tipo de correa: {NOMBRES_TIPO_CORREA.get(self.tipo_correa, self.tipo_correa).upper()}")
        armado = self.combo_armado.currentText()
        self.lbl_banner_armado.setText(f"Armado: {_NOMBRES_ARMADO.get(armado, armado.upper())}")
        avisos = []
        if self.chk_lateral.isChecked() != CORREA_LATERAL_POR_TIPO.get(self.tipo_correa, False):
            avisos.append("⚠ 'Correa lateral' (Geometría) no coincide con el tipo de correa del proyecto.")
        esperada = TIPO_ELEMENTO_FLECHA_POR_TIPO.get(self.tipo_correa, "cubierta")
        if self.combo_flecha.currentText() != esperada:
            avisos.append(f"⚠ El límite de flecha (Configuración) está en «{self.combo_flecha.currentText()}»; "
                          f"para este tipo de correa se esperaría «{esperada}».")
        self.lbl_banner_aviso.setText("   ".join(avisos))

    def set_tipo_correa(self, tipo: str) -> None:
        self.tipo_correa = tipo
        self._actualizar_banner()

    # ------------------------------------------------------------------ pestaña Perfil y geometría
    def _tab_perfil_geometria(self) -> QWidget:
        w = QWidget()
        fila = QHBoxLayout(w)
        izq = QVBoxLayout()
        izq.addWidget(self._bloque_perfil())
        izq.addWidget(self._bloque_geometria())
        izq.addStretch()
        cont_izq = QWidget()
        cont_izq.setLayout(izq)
        cont_izq.setFixedWidth(420)
        fila.addWidget(cont_izq)
        self.fig_esquemas = Figure(figsize=(5.4, 8.2), dpi=90)
        self.ax_seccion = self.fig_esquemas.add_subplot(3, 1, 1)
        self.ax_elevacion = self.fig_esquemas.add_subplot(3, 1, 2)
        self.ax_pendiente = self.fig_esquemas.add_subplot(3, 1, 3)
        self.canvas_esquemas = FigureCanvasQTAgg(self.fig_esquemas)
        self.canvas_esquemas.setMinimumSize(380, 640)
        fila.addWidget(self.canvas_esquemas, 1)
        return w

    def _bloque_perfil(self) -> QWidget:
        w = QWidget()
        col = QVBoxLayout(w)
        col.setContentsMargins(0, 0, 0, 0)

        modo = QHBoxLayout()
        self.rb_cat = QRadioButton("Catálogo")
        self.rb_man = QRadioButton("Manual")
        self.rb_cat.setChecked(True)
        grupo_modo = QButtonGroup(w)
        grupo_modo.addButton(self.rb_cat)
        grupo_modo.addButton(self.rb_man)
        modo.addWidget(self.rb_cat)
        modo.addWidget(self.rb_man)
        modo.addStretch()
        col.addLayout(modo)

        # catálogo
        self.frame_cat, f_cat = _grupo("Perfil de catálogo (PENTA-KA)")
        tipos = QHBoxLayout()
        self.rb_cat_c = QRadioButton("C")
        self.rb_cat_z = QRadioButton("Z")
        self.rb_cat_c.setChecked(True)
        grupo_tipo = QButtonGroup(w)
        grupo_tipo.addButton(self.rb_cat_c)
        grupo_tipo.addButton(self.rb_cat_z)
        tipos.addWidget(self.rb_cat_c)
        tipos.addWidget(self.rb_cat_z)
        tipos.addStretch()
        f_cat.addRow(tipos)
        self.combo_cat = QComboBox()
        self.combo_cat.setEditable(True)
        self.combo_cat.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        completer = self.combo_cat.completer()
        completer.setFilterMode(Qt.MatchFlag.MatchContains)
        completer.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        completer.setCompletionMode(QCompleter.CompletionMode.PopupCompletion)
        f_cat.addRow("Perfil (escribí para filtrar)", self.combo_cat)
        self.btn_proponer = QPushButton("Proponer sección de catálogo…")
        self.btn_proponer.clicked.connect(self._proponer_seccion_catalogo)
        f_cat.addRow(self.btn_proponer)
        col.addWidget(self.frame_cat)
        self._refrescar_lista_catalogo()

        # manual
        self.frame_man, f_man = _grupo("Dimensiones manuales (mm, exteriores)")
        self.combo_tipo_man = QComboBox()
        self.combo_tipo_man.addItems(["C", "Z"])
        self.ent_H = Num(180.0, "Altura H (mm)")
        self.ent_B = Num(100.0, "Ancho de ala B (mm)")
        self.ent_B2 = Num("", "B2 (mm)")
        self.ent_D = Num(30.0, "Labio D (mm)")
        self.ent_t = Num(2.5, "Espesor t (mm)")
        self.ent_R = Num(2.5, "Radio R (mm)")
        for etq, wd in (("Tipo (C/Z)", self.combo_tipo_man), ("H (altura alma) [mm]", self.ent_H),
                        ("B (ancho ala sup.) [mm]", self.ent_B), ("B2 (ancho ala inf., vacío=B) [mm]", self.ent_B2),
                        ("D (longitud labio) [mm]", self.ent_D), ("t (espesor) [mm]", self.ent_t),
                        ("R (radio interior) [mm]", self.ent_R)):
            f_man.addRow(etq, wd)
        col.addWidget(self.frame_man)

        # acero
        g_acero, f_acero = _grupo("Acero")
        modo_a = QHBoxLayout()
        self.rb_ac_cat = QRadioButton("Catálogo")
        self.rb_ac_man = QRadioButton("Manual (Fy/Fu)")
        self.rb_ac_cat.setChecked(True)
        grupo_a = QButtonGroup(w)
        grupo_a.addButton(self.rb_ac_cat)
        grupo_a.addButton(self.rb_ac_man)
        modo_a.addWidget(self.rb_ac_cat)
        modo_a.addWidget(self.rb_ac_man)
        modo_a.addStretch()
        f_acero.addRow(modo_a)
        self.combo_acero = QComboBox()
        self.combo_acero.addItems(sorted(CATALOGO_ACEROS))
        self.combo_acero.setCurrentText("F-24")
        self.ent_Fy = Num(23.5, "Fy")
        self.ent_Fu = Num(41.0, "Fu")
        f_acero.addRow("Acero", self.combo_acero)
        f_acero.addRow("Fy [kN/cm²]", self.ent_Fy)
        f_acero.addRow("Fu [kN/cm²]", self.ent_Fu)
        self._filas_acero = (f_acero, self.combo_acero, self.ent_Fy, self.ent_Fu)
        col.addWidget(g_acero)

        # armado
        g_armado, f_armado = _grupo("Configuración de armado")
        self.combo_armado = QComboBox()
        self.combo_armado.addItems(["simple", "espalda_espalda", "tubo"])
        self.ent_sep_almas = Num(0.0, "Separación entre almas (mm)")
        self.lbl_nota_armado = ayuda("")
        f_armado.addRow("Armado", self.combo_armado)
        f_armado.addRow("Separación entre almas [mm]", self.ent_sep_almas)
        f_armado.addRow(self.lbl_nota_armado)
        col.addWidget(g_armado)
        return w

    def _bloque_geometria(self) -> QWidget:
        w = QWidget()
        col = QVBoxLayout(w)
        col.setContentsMargins(0, 0, 0, 0)
        g, f = _grupo("Geometría")
        self.ent_sep_porticos = Num(6.0, "Luz entre pórticos (m)")
        self.ent_sep_correas = Num(1.5, "Separación entre correas (m)")
        self.ent_n_tillas = Num(0, "Cantidad de tillas", entero=True)
        self.combo_cond = QComboBox()
        self.combo_cond.addItems(["simple", "continua"])
        # n_porticos = n_luces + 1 (cada pórtico es un apoyo). El caso/JSON guarda n_luces; la UI pide n_porticos.
        self.ent_n_porticos = Num(2, "Cantidad de pórticos", entero=True)
        self.ent_pendiente = Num(10.0, "Pendiente de cubierta (°)")
        f.addRow("Luz entre pórticos [m]", self.ent_sep_porticos)
        f.addRow("Separación entre correas [m]", self.ent_sep_correas)
        f.addRow("Cantidad de tillas", self.ent_n_tillas)
        f.addRow("Condición de apoyo", self.combo_cond)
        f.addRow("Cantidad de pórticos", self.ent_n_porticos)
        f.addRow("Pendiente del techo [grados]", self.ent_pendiente)
        self.chk_lateral = QCheckBox("Correa lateral (cerramiento de pared, sin proyección por pendiente)")
        f.addRow(self.chk_lateral)
        f.addRow(ayuda("Si está activo: el viento sigue yendo al eje fuerte, pero las cargas gravitatorias (D, L, Lr, "
                       "S, R) ya NO se proyectan con la pendiente de arriba (no aplica a un paramento vertical)."))
        self.lbl_lu = _negrita("—")
        f.addRow("Separación entre tillas (Lu, long. no arriostrada) =", self.lbl_lu)
        col.addWidget(g)

        # solape (solo Z continua) — automático en TODOS los apoyos internos; el usuario solo indica la longitud
        g_sol, f_sol = _grupo("Solape (solo Z continua)")
        self.ent_solape = Num(0.0, "Longitud de solape (m)")
        f_sol.addRow("Longitud de empalme [m]", self.ent_solape)
        f_sol.addRow(ayuda(
            f"Correas Z: SIEMPRE continuas, empalme fijo = {FRACCION_EMPALME_Z_POR_LADO:.0%} de la luz entre pórticos "
            f"a cada lado del apoyo ({2 * FRACCION_EMPALME_Z_POR_LADO:.0%} en total, valor mostrado), en todos los "
            "apoyos internos."))
        f_sol.addRow(ayuda(
            "Con longitud de empalme > 0 se verifican SIEMPRE los dos tramos: el tramo con empalme (zona de solape, "
            "perfil a doble espesor) y el tramo sin empalme (perfil simple), cada uno contra sus propias "
            "solicitaciones. No se puede combinar con «vanos intermedios»."))
        col.addWidget(g_sol)

        # vanos intermedios (solo Z continua) — mismo perfil, solo cambia el espesor respecto de los vanos extremos
        g_int, f_int = _grupo("Vanos intermedios (solo Z continua, opcional)")
        self.chk_t_int = QCheckBox("Usar espesor distinto en los vanos intermedios")
        self.ent_t_int = Num(2.5, "Espesor de vanos intermedios (mm)")
        self.btn_proponer_t = QPushButton("Proponer espesor de vanos intermedios…")
        self.btn_proponer_t.clicked.connect(self._proponer_t_intermedio)
        self.lbl_aviso_t = QLabel("")
        self.lbl_aviso_t.setWordWrap(True)
        self.lbl_aviso_t.setStyleSheet("color: #a15c00;")
        f_int.addRow(self.chk_t_int)
        f_int.addRow("Espesor vanos intermedios, t [mm]", self.ent_t_int)
        f_int.addRow(self.btn_proponer_t)
        f_int.addRow(self.lbl_aviso_t)
        f_int.addRow(ayuda(
            "Mismo perfil (H, B, D, R) que el definido arriba, solo cambia el espesor. Los vanos extremos (1° y "
            "último — siempre los más solicitados) SIEMPRE usan el espesor del perfil de arriba: los intermedios "
            "normalmente están MENOS solicitados y admiten un espesor igual o menor — el botón busca el más delgado "
            "del catálogo que todavía verifica."))
        col.addWidget(g_int)
        return w

    # -- listas de catálogo
    def _tipo_perfil(self) -> str:
        """'C'/'Z' del perfil cargado, sin armar el `PerfilCZ` completo (puede fallar con datos a medio cargar)."""
        if self.rb_cat.isChecked():
            return "C" if self.rb_cat_c.isChecked() else "Z"
        return self.combo_tipo_man.currentText()

    def _refrescar_lista_catalogo(self) -> None:
        entradas = CATALOGO_C if self.rb_cat_c.isChecked() else CATALOGO_Z
        nombres = [e.nombre for e in entradas]
        actual = self.combo_cat.currentText()
        self.combo_cat.blockSignals(True)
        self.combo_cat.clear()
        self.combo_cat.addItems(nombres)
        # El nombre puede quedar de un tipo anterior (C tras pasar a Z): se resincroniza con la lista nueva.
        self.combo_cat.setCurrentText(actual if actual in nombres else (nombres[0] if nombres else ""))
        self.combo_cat.blockSignals(False)

    # ------------------------------------------------------------------ reglas del formulario
    def _conectar_cambios(self) -> None:
        for rb in (self.rb_cat, self.rb_man, self.rb_ac_cat, self.rb_ac_man):
            rb.toggled.connect(lambda *_: self._cambio())
        self.rb_cat_c.toggled.connect(lambda *_: (self._refrescar_lista_catalogo(), self._cambio()))
        self.combo_cond.currentTextChanged.connect(lambda *_: (self._coaccionar_condicion(), self._cambio()))
        for wd in (self.combo_cat, self.combo_tipo_man, self.combo_acero, self.combo_armado,
                   self.ent_H, self.ent_B, self.ent_B2, self.ent_D, self.ent_t, self.ent_R, self.ent_Fy, self.ent_Fu,
                   self.ent_sep_almas, self.ent_sep_porticos, self.ent_sep_correas, self.ent_n_tillas,
                   self.ent_n_porticos, self.ent_pendiente, self.ent_solape, self.chk_lateral, self.chk_t_int,
                   self.ent_t_int):
            al_cambiar(wd, self._cambio)
        self.chk_apoyo.toggled.connect(lambda *_: self._cambio())
        self.combo_flecha.currentTextChanged.connect(lambda *_: self._cambio())

    def _cambio(self) -> None:
        if self._cargando:
            return
        self._reglas()
        self._timer_dibujo.start()

    def _leer(self, f, defecto=None):
        try:
            return f()
        except _ERRORES_DE_FORMULARIO:
            return defecto

    def _coaccionar_condicion(self) -> None:
        """Al elegir la condición de apoyo: 'simple' = 2 pórticos, sin solape ni espesor intermedio; 'continua' = al
        menos 3 pórticos."""
        if self.combo_cond.currentText() == "simple":
            poner_texto(self.ent_n_porticos, "2")
            poner_texto(self.ent_solape, "0")
            self.chk_t_int.blockSignals(True)
            self.chk_t_int.setChecked(False)
            self.chk_t_int.blockSignals(False)
        else:
            n = self._leer(self.ent_n_porticos.valor)
            if n is not None and n < 3:
                poner_texto(self.ent_n_porticos, "3")

    def _hay_empalme(self) -> bool:
        """True si hay solape configurado (longitud > 0): a partir de ahí se verifican SIEMPRE con/sin empalme."""
        if self.combo_cond.currentText() != "continua":
            return False
        longitud = self._leer(self.ent_solape.valor)
        return longitud is not None and float(longitud) > 0

    def _reglas(self) -> None:
        """Habilita/deshabilita campos según tipo de perfil, condición de apoyo, armado y solape (idempotente)."""
        tipo = self._tipo_perfil()
        # armado: 'tubo' solo con perfiles C (en un Z los labios no quedan del mismo lado: no cierra una celda)
        valores = ["simple", "espalda_espalda", "tubo"] if tipo == "C" else ["simple", "espalda_espalda"]
        actual = self.combo_armado.currentText()
        if [self.combo_armado.itemText(i) for i in range(self.combo_armado.count())] != valores:
            self.combo_armado.blockSignals(True)
            self.combo_armado.clear()
            self.combo_armado.addItems(valores)
            self.combo_armado.setCurrentText(actual if actual in valores else "simple")
            self.combo_armado.blockSignals(False)
        armado = self.combo_armado.currentText()
        self.ent_sep_almas.setEnabled(armado == "espalda_espalda")
        self.lbl_nota_armado.setText({
            "espalda_espalda": "Espalda con espalda: dos perfiles idénticos al de arriba, unidos alma con alma, "
                               "formando una I. 0 mm = almas en contacto directo (caso típico).",
            "tubo": "Tubo: dos perfiles C idénticos al de arriba, enfrentados por las alas, formando una celda "
                    "cerrada — solo disponible para perfiles C. Sin separación configurable (unión directa ala con "
                    "ala). Aproximación de ingeniería sin validar aún contra AISI S100 B4 — ver advertencia en el "
                    "reporte de pandeo lateral-torsional.",
        }.get(armado, "Simple: un solo perfil, comportamiento original."))

        self.frame_cat.setVisible(self.rb_cat.isChecked())
        self.frame_man.setVisible(self.rb_man.isChecked())
        manual = self.rb_ac_man.isChecked()
        f_acero, combo, fy, fu = self._filas_acero
        combo.setVisible(not manual)
        f_acero.labelForField(combo).setVisible(not manual)
        for w in (fy, fu):
            w.setVisible(manual)
            f_acero.labelForField(w).setVisible(manual)

        # Correas Z: siempre continuas y con el empalme fijo (ver `entrada.geometria_efectiva`)
        if tipo == "Z":
            if self.combo_cond.currentText() != "continua":
                poner_combo(self.combo_cond, "continua")
                self._coaccionar_condicion()
            self.combo_cond.setEnabled(False)
            sep = self._leer(self.ent_sep_porticos.valor)
            if sep is not None:
                longitud = round(longitud_empalme_z(float(sep)), 4)
                if self._leer(self.ent_solape.valor) != longitud:
                    poner_texto(self.ent_solape, texto_numero(longitud))
            self.ent_solape.setEnabled(False)
        else:
            self.combo_cond.setEnabled(True)
            self.ent_solape.setEnabled(self.combo_cond.currentText() == "continua")

        continua = self.combo_cond.currentText() == "continua"
        self.ent_n_porticos.setEnabled(continua)
        if self._hay_empalme() and self.chk_t_int.isChecked():
            # empalme y vanos intermedios son mutuamente excluyentes en esta interfaz
            self.chk_t_int.blockSignals(True)
            self.chk_t_int.setChecked(False)
            self.chk_t_int.blockSignals(False)
        self.chk_t_int.setEnabled(continua and not self._hay_empalme())
        self.ent_t_int.setEnabled(continua and self.chk_t_int.isChecked())
        self.btn_proponer_t.setEnabled(continua and not self._hay_empalme())

        apoyo = self.chk_apoyo.isChecked()
        self.frame_apoyo_detalle.setEnabled(apoyo)
        self._actualizar_banner()

    # ------------------------------------------------------------------ lectura del formulario
    def _acero_actual(self) -> Acero:
        if self.rb_ac_cat.isChecked():
            return acero_por_nombre(self.combo_acero.currentText())
        return Acero(Fy=float(self.ent_Fy.valor()), Fu=float(self.ent_Fu.valor()))

    def _perfil_actual(self) -> PerfilCZ:
        """`PerfilCZ` desde el formulario (vista previa). Puede lanzar excepción con campos incompletos."""
        ac = self._acero_actual()
        if self.rb_cat.isChecked():
            nombre = self.combo_cat.currentText().strip()
            if nombre.upper().startswith("C"):
                return buscar_c(nombre).a_perfil_cz(ac)
            if nombre.upper().startswith("Z"):
                return buscar_z(nombre).a_perfil_cz(ac)
            raise ValueError(f"nombre_catalogo {nombre!r} no empieza con 'C' ni 'Z'.")
        b2_mm = f_opt(self.ent_B2.text())
        return PerfilCZ(
            tipo=self.combo_tipo_man.currentText(), H=float(self.ent_H.valor()) / 10.0,
            B=float(self.ent_B.valor()) / 10.0, B2=(b2_mm / 10.0 if b2_mm is not None else None),
            D=float(self.ent_D.valor()) / 10.0, t=float(self.ent_t.valor()) / 10.0,
            R=float(self.ent_R.valor()) / 10.0, acero=ac)

    def _geo_actual(self) -> GeometriaPortico:
        n_luces = int(self.ent_n_porticos.valor()) - 1
        return GeometriaPortico(
            separacion_porticos=float(self.ent_sep_porticos.valor()),
            separacion_correas=float(self.ent_sep_correas.valor()),
            n_tillas=int(self.ent_n_tillas.valor()), condicion_apoyo=self.combo_cond.currentText(),
            n_luces=n_luces, pendiente_grados=float(self.ent_pendiente.valor()),
            solapes=solapes_automaticos(n_luces, float(self.ent_solape.valor())),
            correa_lateral=self.chk_lateral.isChecked())

    def _armado_actual(self) -> ConfiguracionArmado:
        return ConfiguracionArmado(tipo=TipoArmado(self.combo_armado.currentText()),
                                   separacion_almas=float(self.ent_sep_almas.valor()) / 10.0)

    # ------------------------------------------------------------------ esquemas en vivo
    def _dibujar_esquemas(self) -> None:
        perfil = self._leer(self._perfil_actual)
        geo = self._leer(self._geo_actual)
        if perfil is not None:
            armado = self._leer(self._armado_actual, ConfiguracionArmado())
            lateral = self.chk_lateral.isChecked()
            try:
                if armado.tipo == TipoArmado.SIMPLE:
                    dibujar_seccion(self.ax_seccion, perfil, correa_lateral=lateral)
                elif armado.tipo == TipoArmado.TUBO:
                    dibujar_seccion_tubo(self.ax_seccion, perfil, correa_lateral=lateral)
                else:
                    dibujar_seccion_espalda_espalda(self.ax_seccion, perfil, armado.separacion_almas,
                                                    correa_lateral=lateral)
            except ValueError:
                logger.debug("Redibujado en vivo: sección inválida (p. ej. tubo con perfil no-C)", exc_info=True)
        if geo is not None:
            dibujar_elevacion_correa(self.ax_elevacion, geo)
            dibujar_pendiente(self.ax_pendiente, geo)
            self.lbl_lu.setText(f"{geo.longitud_no_arriostrada:.3f} m")
        else:
            self.lbl_lu.setText("—")
        self.fig_esquemas.tight_layout(pad=2.5)
        self.canvas_esquemas.draw_idle()
        self._aviso_t_intermedio(perfil)

    def _aviso_t_intermedio(self, perfil_extremo: PerfilCZ | None) -> None:
        """Avisa si el espesor de los vanos intermedios es MAYOR O IGUAL al de los extremos (suele ser un error de
        carga: los intermedios están menos solicitados). Solo un aviso, no bloquea el cálculo."""
        if not self.chk_t_int.isChecked() or perfil_extremo is None:
            self.lbl_aviso_t.setText("")
            return
        t_int = self._leer(self.ent_t_int.valor)
        if t_int is None:
            self.lbl_aviso_t.setText("")
            return
        t_ext = perfil_extremo.t * 10.0
        self.lbl_aviso_t.setText(
            f"⚠ El espesor de los vanos intermedios ({t_int:.2f} mm) no es menor que el de los vanos extremos "
            f"({t_ext:.2f} mm). Los intermedios suelen estar MENOS solicitados (momentos flectores menores) — revisá "
            "si corresponde un espesor más delgado." if t_int >= t_ext - 1e-6 else "")

    # ------------------------------------------------------------------ propuestas
    def _proponer_seccion_catalogo(self) -> None:
        """Recorre TODO el catálogo del tipo (C/Z) elegido con la geometría, cargas y configuración YA cargadas."""
        try:
            caso = self.obtener_caso()
            geo, hipotesis, opciones, config = entrada_comun(caso)
            if not hipotesis:
                raise ValueError("Cargá al menos una hipótesis de carga (pestaña 'Cargas') antes de proponer una "
                                 "sección.")
            ac = self._acero_actual()
            armado = self._armado_actual()
            validar_entrada(armado, bool(geo.solapes), None)
        except Exception as exc:  # noqa: BLE001 -- borde de la interfaz: se informa y se loguea
            logger.exception("Error en la interfaz")
            QMessageBox.critical(self, "Error", str(exc))
            return
        tipo = self._tipo_perfil()

        def al_terminar(resultado):
            self.status.setText("Listo.")
            self._dlg_propuesta = DialogoPropuestaCatalogo(self, resultado, on_elegir=self._aplicar_perfil_propuesto)
            self._dlg_propuesta.show()

        def al_fallar(exc):
            self.status.setText(f"Error: {exc}")
            QMessageBox.critical(self, "Error al proponer sección", str(exc))

        self.status.setText(f"Recorriendo catálogo {tipo}…")
        self._progreso = DialogoProgreso(
            self, f"Proponiendo sección de catálogo {tipo}",
            lambda progreso: proponer_perfil_catalogo(tipo, geo, hipotesis, opciones, config, ac, armado=armado,
                                                      progreso=progreso),
            al_terminar, al_fallar, al_cancelar=lambda: self.status.setText("Propuesta cancelada."))

    def _aplicar_perfil_propuesto(self, candidato: CandidatoCatalogo) -> None:
        """Vuelca el perfil elegido en los widgets de catálogo; no cambia acero ni ninguna otra pestaña."""
        tipo = candidato.nombre.strip()[:1].upper()
        self._cargando = True
        self.rb_cat.setChecked(True)
        (self.rb_cat_z if tipo == "Z" else self.rb_cat_c).setChecked(True)
        self._refrescar_lista_catalogo()
        poner_combo(self.combo_cat, candidato.nombre)
        self._cargando = False
        self._cambio()
        self.status.setText(f"Perfil aplicado: {candidato.nombre}")

    def _proponer_t_intermedio(self) -> None:
        """Busca el espesor normalizado MÁS DELGADO que el del vano extremo que todavía verifica en los vanos
        intermedios (`calcular_correa_dos_secciones`)."""
        try:
            perfil_extremo = self._perfil_actual()
            caso = self.obtener_caso()
            geo, hipotesis, opciones, config = entrada_comun(caso)
            if not hipotesis:
                raise ValueError("Cargá al menos una hipótesis de carga (pestaña 'Cargas') antes de proponer un "
                                 "espesor.")
            if geo.n_luces <= 2:
                raise ValueError("Con 2 luces o menos no hay vanos intermedios (los dos únicos tramos son "
                                 "extremos) — no hay nada que proponer acá.")
        except Exception as exc:  # noqa: BLE001 -- borde de la interfaz: se informa y se loguea
            logger.exception("Error en la interfaz")
            QMessageBox.critical(self, "Error", str(exc))
            return
        t_extremo_mm = perfil_extremo.t * 10.0
        candidatos_mm = [t for t in _ESPESORES_CATALOGO_MM if t < t_extremo_mm - 1e-6]

        def buscar(progreso):
            for i, t_mm in enumerate(candidatos_mm):          # de más delgado a más grueso
                progreso(i, len(candidatos_mm), f"t = {t_mm:g} mm")
                intermedio = perfil_con_espesor(perfil_extremo, t_mm / 10.0)
                try:
                    dos = calcular_correa_dos_secciones(perfil_extremo, intermedio, geo, hipotesis, opciones, config)
                except (ValueError, ArithmeticError):
                    # Falla "esperada" de ese espesor candidato; cualquier otra excepción es un bug y se propaga.
                    logger.debug("Propuesta de t_intermedio: %.2f mm falló", t_mm, exc_info=True)
                    continue
                if dos.intermedio is not None and dos.intermedio.verifica_global:
                    return t_mm
            return None

        def al_fallar(exc):
            self.status.setText(f"Error: {exc}")
            QMessageBox.critical(self, "Error al proponer espesor", str(exc))

        self.status.setText("Buscando espesor de vanos intermedios…")
        self._progreso = DialogoProgreso(
            self, "Proponiendo espesor de vanos intermedios", buscar,
            lambda elegido: self._aplicar_t_intermedio(elegido, t_extremo_mm), al_fallar,
            al_cancelar=lambda: self.status.setText("Propuesta cancelada."))

    def _aplicar_t_intermedio(self, elegido_mm: float | None, t_extremo_mm: float) -> None:
        self.status.setText("Listo.")
        if elegido_mm is None:
            QMessageBox.information(
                self, "Propuesta de espesor",
                f"Ningún espesor de catálogo más delgado que el de los vanos extremos ({t_extremo_mm:.2f} mm) "
                "verifica en los vanos intermedios — dejá el mismo espesor que en los extremos (o revisá "
                "manualmente un valor intermedio no catalogado).")
            return
        self.chk_t_int.setChecked(True)
        self.ent_t_int.poner(elegido_mm)
        QMessageBox.information(
            self, "Propuesta de espesor",
            f"Espesor propuesto para los vanos intermedios: {elegido_mm:.2f} mm (vanos extremos: "
            f"{t_extremo_mm:.2f} mm) — verifica todas las verificaciones normativas de esos vanos.")

    # ------------------------------------------------------------------ pestaña Cargas
    def _tab_cargas(self) -> QWidget:
        w = QWidget()
        col = QVBoxLayout(w)
        col.addWidget(_negrita("Hipótesis de carga"))
        col.addWidget(ayuda(
            "Tipo: D/L/Lr/W/E/S/R/H/F/T. Valor en Ton/m² de superficie de cubierta, medida sobre el faldón (o Ton/m "
            "si es lineal). Una carga dada en proyección horizontal (Lr, nieve) cargada así queda del lado seguro "
            "(1/cos θ). Signo: + hacia la cubierta, − succión/levantamiento.", 900))
        self.tabla_hip = tabla(["Tipo", "Nombre", "Valor [Ton]", "¿Lineal?"], [70, 300, 110, 80], 180)
        self.tabla_hip.doubleClicked.connect(lambda *_: self._editar_hipotesis())
        col.addWidget(self.tabla_hip)
        botones = QHBoxLayout()
        for texto, accion in (("Agregar", self._agregar_hipotesis), ("Editar seleccionada", self._editar_hipotesis),
                              ("Eliminar seleccionada", self._eliminar_hipotesis)):
            b = QPushButton(texto)
            b.clicked.connect(accion)
            botones.addWidget(b)
        botones.addStretch()
        col.addLayout(botones)

        # opciones de combinación: f1, f2, industriales y sobrecarga alternada son fijos según CIRSOC 101
        g, f = _grupo("Opciones de combinación (CIRSOC 101)")
        d = OpcionesCombinacion()
        for etq, valor in (("f1 (sobrecarga L con W/E)", f"{d.f1:g}"),
                           ("f2 (sobrecarga de cubierta Lr con W/E)", f"{d.f2:g}"),
                           ("Combinaciones industriales", "sí" if d.incluir_industrial else "no"),
                           ("Sobrecarga de uso L alternada por vanos (continuas)",
                            "sí" if d.sobrecarga_alternada else "no")):
            f.addRow(f"{etq} (fijo):", _negrita(valor))
        self.combo_viento = QComboBox()
        self.combo_viento.addItems(list(_ETIQUETA_VIENTO.values()))
        self.combo_viento.setCurrentText(_ETIQUETA_VIENTO[f"{d.factor_viento:g}"])
        f.addRow("Nivel de la carga de viento W cargada:", self.combo_viento)
        f.addRow(ayuda("Define el factor de W en las combinaciones últimas (1,6 ó 1,5 ó 1,0) y en las de servicio "
                       "(1,0 con W de servicio; 0,6 con W último). Ingrowind entrega W a nivel último.", 800))
        col.addWidget(g)

        g2, f2 = _grupo("Combinación pésima (se completa al presionar Calcular)")
        self.lbl_gob = [_negrita("—") for _ in range(4)]
        for etq, lab in zip(("M+ (ala superior comprimida) — plano ÚLTIMA",
                             "M− (ala inferior comprimida: succión, o apoyo interior de una continua) — plano ÚLTIMA",
                             "V (corte) — plano ÚLTIMA", "Flecha — plano SERVICIO"), self.lbl_gob, strict=True):
            f2.addRow(etq + ":", lab)
        col.addWidget(g2)
        col.addStretch()
        return w

    def _refrescar_tabla_hipotesis(self) -> None:
        vaciar(self.tabla_hip)
        for h in self.hipotesis:
            agregar_fila(self.tabla_hip, (h["tipo"], h["nombre"], h["valor_ton"], "sí" if h["es_valor_lineal"] else "no"),
                         centrar=(0, 2, 3))

    def _agregar_hipotesis(self) -> None:
        d = DialogoHipotesis(self)
        if d.exec() and d.resultado:
            self.hipotesis.append(d.resultado)
            self._refrescar_tabla_hipotesis()

    def _editar_hipotesis(self) -> None:
        i = self.tabla_hip.currentRow()
        if i < 0:
            return
        d = DialogoHipotesis(self, inicial=self.hipotesis[i])
        if d.exec() and d.resultado:
            self.hipotesis[i] = d.resultado
            self._refrescar_tabla_hipotesis()

    def _eliminar_hipotesis(self) -> None:
        i = self.tabla_hip.currentRow()
        if i >= 0:
            del self.hipotesis[i]
            self._refrescar_tabla_hipotesis()

    def _factor_viento(self) -> float:
        return float(self.combo_viento.currentText().split(" ")[0].replace(",", "."))

    # ------------------------------------------------------------------ pestaña Configuración
    def _tab_configuracion(self) -> QWidget:
        w = QWidget()
        rej = QGridLayout(w)
        rej.setAlignment(Qt.AlignmentFlag.AlignTop)

        g1, f1 = _grupo("LTB ala SUPERIOR comprimida (M+) — fijo")
        f1.addRow(ayuda("Ala superior abulonada a la chapa de cubierta (art. C.3.1.4), tornillos cada "
                        f"{SEPARACION_TORNILLOS_CM:g} cm. Cb = {CB_FIJO:g}."))
        g2, f2 = _grupo("LTB ala INFERIOR comprimida (M−: succión, o apoyo interior de una continua)")
        f2.addRow(ayuda("Método general (art. C.3.1.2.1). Longitud no arriostrada Ly = Lt = separación entre tillas "
                        f"(de Perfil y geometría). Cb = {CB_FIJO:g} (criterio fijo)."))
        self.chk_cb = QCheckBox("Calcular Cb del diagrama de momentos (por segmento entre tillas)")
        f2.addRow(self.chk_cb)
        f2.addRow(ayuda("Opcional, menos conservador: Cb = 12,5·Mmáx/(2,5·Mmáx+3·MA+4·MB+3·MC) en cada segmento "
                        "entre apoyos y tillas, y se verifica el segmento más exigido."))
        g3, f3 = _grupo("Servicio")
        self.combo_flecha = QComboBox()
        self.combo_flecha.addItems(TIPOS_ELEMENTO_FLECHA)
        f3.addRow("Tipo de elemento (límite de flecha admisible)", self.combo_flecha)
        f3.addRow(ayuda("Define el límite L/xxx de flecha admisible: 'cubierta' y 'lateral' (pared) usan L/150; "
                        "'entrepiso' usa L/300 (más exigente, es piso transitable). L = luz entre pórticos."))
        g4, f4 = _grupo("Apoyo — aplastamiento C.3.4.1 / interacción C.3.5")
        self.chk_apoyo = QCheckBox("Incluir estas 2 verificaciones")
        f4.addRow(self.chk_apoyo)
        f4.addRow(ayuda("Verifica que el alma no colapse localmente bajo la reacción de apoyo. Requiere el detalle "
                        "constructivo real del apoyo (no se puede derivar de la geometría de la correa) — si no se "
                        "completa, estas 2 verificaciones se omiten."))
        self.frame_apoyo_detalle = QWidget()
        fd = QFormLayout(self.frame_apoyo_detalle)
        self.ent_apoyo_N = Num(10.0, "Longitud de apoyo N (cm)")
        self.combo_apoyo_union = QComboBox()
        self.combo_apoyo_union.addItems(["unida", "sin_unir"])
        self.combo_apoyo_union.setCurrentText("sin_unir")
        self.combo_apoyo_caso = QComboBox()
        self.combo_apoyo_caso.addItems(["un_ala", "dos_alas"])
        self.combo_apoyo_pos = QComboBox()
        self.combo_apoyo_pos.addItems(["extrema", "interior"])
        self.combo_apoyo_pos.setCurrentText("interior")
        self.ent_apoyo_theta = Num(90.0, "Ángulo θ del apoyo (°)")
        for etq, wd, txt in (
                ("Longitud real de apoyo, N [cm]", self.ent_apoyo_N,
                 "Largo de la superficie de contacto entre la correa y el pórtico/tilla de apoyo, medido a lo largo "
                 "de la correa."),
                ("Unión al apoyo", self.combo_apoyo_union,
                 "'unida': el ala está atornillada al apoyo. 'sin_unir': apenas apoyada, sin fijación."),
                ("Caso de carga (Tablas C.3-3/C.3-4)", self.combo_apoyo_caso,
                 "'un_ala': la distancia libre a la próxima carga/reacción de sentido contrario es mayor a 1,5×h. "
                 "'dos_alas': esa distancia es menor o igual a 1,5×h."),
                ("Posición del apoyo en la correa", self.combo_apoyo_pos,
                 "'extrema': apoyo a menos de 1,5×h del extremo de la barra (típicamente el primer/último apoyo). "
                 "'interior': cualquier otro apoyo intermedio."),
                ("Ángulo entre alma y superficie de apoyo, θ [grados]", self.ent_apoyo_theta,
                 "90° = correa apoyada plana sobre la estructura (caso normal). Solo cambia si el alma no es "
                 "perpendicular al apoyo.")):
            fd.addRow(etq, wd)
            fd.addRow(ayuda(txt))
        f4.addRow(self.frame_apoyo_detalle)
        g5, f5 = _grupo("Avanzado (opcional)")
        f5.addRow(ayuda(
            "Solo para tramos SOLAPADOS (dos correas superpuestas sobre un pórtico): permite indicar una rigidez a "
            "flexión (EI) distinta a la del tramo simple, para el cálculo de flecha. Dejar vacío en el caso normal — "
            "con longitud de empalme indicada, el EI del solape ya se autocalcula (perfil a doble espesor); este "
            "campo solo hace falta para forzar otro criterio.", 900))
        self.ent_EI = Num("", "EI en el solape, eje fuerte")
        self.ent_EI_debil = Num("", "EI en el solape, eje débil")
        f5.addRow("Rigidez a flexión en el solape, eje fuerte, EI [kN·m²] (vacío = usa el EI normal)", self.ent_EI)
        f5.addRow("Rigidez a flexión en el solape, eje débil, EI [kN·m²] (vacío = ídem, eje débil)", self.ent_EI_debil)
        rej.addWidget(g1, 0, 0)
        rej.addWidget(g2, 1, 0)
        rej.addWidget(g3, 0, 1)
        rej.addWidget(g4, 1, 1)
        rej.addWidget(g5, 2, 0, 1, 2)
        return w

    # ------------------------------------------------------------------ pestaña Resultado
    def _tab_resultado(self) -> QWidget:
        w = QWidget()
        col = QVBoxLayout(w)
        self.frame_seccion = QWidget()
        fs = QHBoxLayout(self.frame_seccion)
        fs.setContentsMargins(0, 0, 0, 0)
        fs.addWidget(QLabel("Sección:"))
        self.combo_seccion = QComboBox()
        self.combo_seccion.addItem("Vanos extremos")
        self.combo_seccion.currentTextChanged.connect(lambda *_: self._mostrar_reporte_seleccionado())
        fs.addWidget(self.combo_seccion)
        fs.addStretch()
        self.frame_seccion.setVisible(False)       # solo con dos secciones (ver `calcular`)
        col.addWidget(self.frame_seccion)

        g, f = _grupo("Resumen")
        self.lbl_r = {k: _negrita("—") for k in ("gobernante", "articulo", "ratio", "verifica")}
        f.addRow("Verificación gobernante:", self.lbl_r["gobernante"])
        f.addRow("Artículo:", self.lbl_r["articulo"])
        f.addRow("Ratio máximo:", self.lbl_r["ratio"])
        f.addRow("Verifica:", self.lbl_r["verifica"])
        col.addWidget(g)
        self.lbl_advertencias = QLabel("")
        self.lbl_advertencias.setWordWrap(True)
        self.lbl_advertencias.setStyleSheet("color: #B06000;")
        col.addWidget(self.lbl_advertencias)

        col.addWidget(_negrita("Verificaciones normativas (CIRSOC 303, vinculantes)"))
        self.tabla_res = tabla(["Nombre", "Artículo", "Plano", "Demanda", "Capacidad", "Ratio", "Verifica"],
                               [240, 180, 80, 90, 90, 80, 110], 230)
        self.tabla_res.itemSelectionChanged.connect(self._mostrar_detalle)
        col.addWidget(self.tabla_res)
        col.addWidget(QLabel("Notas de la verificación seleccionada:"))
        self.txt_notas = QPlainTextEdit()
        self.txt_notas.setReadOnly(True)
        self.txt_notas.setMaximumHeight(90)
        col.addWidget(self.txt_notas)
        col.addWidget(QLabel("Fórmula:"))
        self.fig_formula = Figure(figsize=(7, 0.9), dpi=100)
        self.ax_formula = self.fig_formula.add_subplot(1, 1, 1)
        self.ax_formula.axis("off")
        self.canvas_formula = FigureCanvasQTAgg(self.fig_formula)
        self.canvas_formula.setFixedHeight(90)
        col.addWidget(self.canvas_formula)
        col.addWidget(QLabel("Memoria de cálculo — términos intermedios:"))
        cols_pasos = ["Variable", "Descripción", "Valor", "Unidad", "Origen"]
        anchos_pasos = [80, 340, 100, 80, 260]
        self.tabla_pasos = tabla(cols_pasos, anchos_pasos, 160)
        col.addWidget(self.tabla_pasos)

        col.addWidget(_negrita("Análisis de cargas — desarrollo completo (hipótesis y combinaciones)"))
        self.tabla_cargas = tabla(["Hipótesis / Combinación", "Tipo", "q_fuerte [kN/m]", "q_débil [kN/m]"],
                                  [380, 100, 120, 120], 240)
        self.tabla_cargas.itemSelectionChanged.connect(self._mostrar_detalle_carga)
        col.addWidget(self.tabla_cargas)
        col.addWidget(QLabel("Desarrollo numérico del ítem seleccionado (nada queda sin mostrar):"))
        self.tabla_pasos_cargas = tabla(cols_pasos, anchos_pasos, 180)
        col.addWidget(self.tabla_pasos_cargas)
        return w

    def _llenar_pasos(self, t, pasos: list) -> None:
        vaciar(t)
        for p in pasos:
            agregar_fila(t, (p.variable, p.descripcion, f"{p.valor:.4f}", p.unidad, p.origen), centrar=(0, 2, 3))

    def _mostrar_detalle(self) -> None:
        i = self.tabla_res.currentRow()
        ok = 0 <= i < len(self._notas_res)
        self.txt_notas.setPlainText(self._notas_res[i] if ok else "")
        formula = self._formulas_res[i] if ok else ""
        self.ax_formula.clear()
        self.ax_formula.axis("off")
        if formula:
            self.ax_formula.text(0.5, 0.5, f"${formula}$", fontsize=15, ha="center", va="center")
        self.canvas_formula.draw_idle()
        self._llenar_pasos(self.tabla_pasos, self._pasos_res[i] if ok else [])

    def _mostrar_detalle_carga(self) -> None:
        i = self.tabla_cargas.currentRow()
        self._llenar_pasos(self.tabla_pasos_cargas, self._pasos_cargas[i] if 0 <= i < len(self._pasos_cargas) else [])

    def _poblar_analisis_cargas(self, r: ReporteCorrea) -> None:
        vaciar(self.tabla_cargas)
        self._pasos_cargas = []
        agregar_fila(self.tabla_cargas, ("— PASO 1: hipótesis de carga → q_fuerte/q_debil —", "", "", ""), negrita=True)
        self._pasos_cargas.append([])
        for h in r.hipotesis:
            s = carga_correa_local(h, r.geo)
            agregar_fila(self.tabla_cargas, (f"{h.tipo.value} — {h.nombre}", h.tipo.etiqueta, f"{s.q_fuerte:.4f}",
                                             f"{s.q_debil:.4f}"), centrar=(1, 2, 3))
            self._pasos_cargas.append(pasos_hipotesis(h, r.geo))
        agregar_fila(self.tabla_cargas, ("— PASO 2: combinaciones CIRSOC 101 —", "", "", ""), negrita=True)
        self._pasos_cargas.append([])
        for c in r.combinaciones:
            agregar_fila(self.tabla_cargas, (c.nombre, "Servicio" if c.es_servicio else "Última", f"{c.q_fuerte:.4f}",
                                             f"{c.q_debil:.4f}"), centrar=(1, 2, 3))
            self._pasos_cargas.append(pasos_de_combinacion(c))

    def _mostrar_gobernantes(self, r: ReporteCorrea) -> None:
        for lab, texto in zip(self.lbl_gob, (_fmt_gob(r.M_pos_max, "kN·m", r.c_M_pos),
                                            _fmt_gob(r.M_neg_min, "kN·m", r.c_M_neg),
                                            _fmt_gob(r.V_max_abs, "kN", r.c_V),
                                            _fmt_gob(r.flecha_max, "m", r.c_flecha)), strict=True):
            lab.setText(texto)

    def _mostrar_reporte_seleccionado(self) -> None:
        clave = _ETIQUETAS_A_CLAVE.get(self.combo_seccion.currentText(), "extremo")
        r = self._reportes.get(clave)
        if r is not None:
            self._mostrar_reporte(r)

    def _mostrar_reporte(self, r: ReporteCorrea) -> None:
        self._mostrar_gobernantes(r)
        self._actualizar_lista_diagramas(r)
        self._poblar_analisis_cargas(r)
        self.lbl_r["gobernante"].setText(r.gobernante.nombre)
        self.lbl_r["articulo"].setText(r.gobernante.articulo)
        self.lbl_r["ratio"].setText(f"{r.ratio_max_global:.3f}")
        self.lbl_r["verifica"].setText("SÍ" if r.verifica_global else "NO")
        self.lbl_r["verifica"].setStyleSheet(f"font-weight: 600; color: {'#1E7B1E' if r.verifica_global else '#B00020'};")
        self.lbl_advertencias.setText("\n".join(f"⚠ {a}" for a in r.advertencias_limites))
        vaciar(self.tabla_res)
        self._notas_res, self._pasos_res, self._formulas_res = [], [], []
        for v in r.verificaciones_normativas:
            agregar_fila(self.tabla_res, (v.nombre, v.articulo, v.plano, f"{v.demanda:.4f}", f"{v.capacidad:.4f}",
                                          f"{v.ratio:.4f}", "OK" if v.verifica else "NO VERIFICA"),
                         color=VERDE if v.verifica else ROJO, centrar=(2, 3, 4, 5, 6))
            self._notas_res.append(v.notas)
            self._pasos_res.append(v.pasos)
            self._formulas_res.append(v.formula_tex)
        self._mostrar_detalle()

    # ------------------------------------------------------------------ pestaña Diagramas
    def _tab_diagramas(self) -> QWidget:
        w = QWidget()
        col = QVBoxLayout(w)
        barra = QHBoxLayout()
        barra.addWidget(QLabel("Combinación:"))
        self.combo_diag = QComboBox()
        self.combo_diag.setMinimumWidth(420)
        self.combo_diag.currentIndexChanged.connect(lambda *_: self._dibujar_diagrama_seleccionado())
        barra.addWidget(self.combo_diag)
        barra.addWidget(QLabel("Plano:"))
        self.combo_plano = QComboBox()
        self.combo_plano.addItems(["fuerte", "débil"])
        self.combo_plano.currentIndexChanged.connect(lambda *_: self._dibujar_diagrama_seleccionado())
        barra.addWidget(self.combo_plano)
        barra.addWidget(ayuda("Calculá primero para poblar esta lista.", 400))
        barra.addStretch()
        col.addLayout(barra)
        self.fig_diag = Figure(figsize=(8.6, 9.4), dpi=90)
        self.ax_diag_carga = self.fig_diag.add_subplot(4, 1, 1)
        self.ax_diag_M = self.fig_diag.add_subplot(4, 1, 2)
        self.ax_diag_V = self.fig_diag.add_subplot(4, 1, 3)
        self.ax_diag_flecha = self.fig_diag.add_subplot(4, 1, 4)
        self.canvas_diag = FigureCanvasQTAgg(self.fig_diag)
        self.canvas_diag.setMinimumHeight(760)
        col.addWidget(self.canvas_diag, 1)
        return w

    def _actualizar_lista_diagramas(self, r: ReporteCorrea) -> None:
        """Puebla el combo con TODAS las combinaciones resueltas (plano fuerte) y dibuja la que gobierna el momento."""
        self._reporte_actual = r
        etiquetas = [f"[{'ELU' if res.combinacion.es_ultima else 'Servicio'}] {res.combinacion.nombre}"
                     for res in r.envolvente.resultados]
        self.combo_diag.blockSignals(True)
        self.combo_diag.clear()
        self.combo_diag.addItems(etiquetas)
        gob = r.envolvente.gobernante_momento or r.envolvente.gobernante_flecha
        idx = next((i for i, res in enumerate(r.envolvente.resultados) if res is gob), 0)
        if etiquetas:
            self.combo_diag.setCurrentIndex(idx)
        self.combo_diag.blockSignals(False)
        self._dibujar_diagrama_seleccionado()

    def _dibujar_diagrama_seleccionado(self) -> None:
        r = self._reporte_actual
        idx = self.combo_diag.currentIndex()
        if r is None or idx < 0 or not r.envolvente.resultados:
            return
        def etiqueta(res) -> str:
            return "servicio" if res.combinacion.es_servicio else "combinación ÚLTIMA (la flecha se verifica en servicio)"

        if self.combo_plano.currentText() == "débil":
            res = r.envolvente_debil.resultados[idx]
            dibujar_carga_correa(self.ax_diag_carga, r.geo, res.combinacion.q_debil, res.resultado.reacciones,
                                 plano_label="débil", tillas_como_apoyo=True,
                                 q_por_luz=res.combinacion.q_por_luz("debil", r.geo.n_luces))
            dibujar_diagrama_momento(self.ax_diag_M, res.resultado.x, res.resultado.M, plano_label="débil",
                                     rangos_verificados=r.rangos_x)
            dibujar_diagrama_corte(self.ax_diag_V, res.resultado.x, res.resultado.V, plano_label="débil",
                                   rangos_verificados=r.rangos_x)
            dibujar_diagrama_flecha(self.ax_diag_flecha, res.resultado.x, res.resultado.v_diag, plano_label="débil",
                                    flecha_admisible=r.v_flecha_debil.capacidad, combinacion=etiqueta(res))
        else:
            res = r.envolvente.resultados[idx]
            # El punto de «momento/corte de cálculo» solo se marca sobre la combinación que lo generó.
            x_pos = r.x_M_pos if res.combinacion is r.c_M_pos else None
            x_neg = r.x_M_neg if res.combinacion is r.c_M_neg else None
            x_v = r.x_V if res.combinacion is r.c_V else None
            dibujar_carga_correa(self.ax_diag_carga, r.geo, res.combinacion.q_fuerte, res.resultado.reacciones,
                                 plano_label="fuerte", q_por_luz=res.combinacion.q_por_luz("fuerte", r.geo.n_luces))
            dibujar_diagrama_momento(self.ax_diag_M, res.resultado.x, res.resultado.M, plano_label="fuerte",
                                     x_diseno_pos=x_pos, x_diseno_neg=x_neg, rangos_verificados=r.rangos_x)
            dibujar_diagrama_corte(self.ax_diag_V, res.resultado.x, res.resultado.V, plano_label="fuerte",
                                   x_diseno=x_v, rangos_verificados=r.rangos_x)
            dibujar_diagrama_flecha(self.ax_diag_flecha, res.resultado.x, res.resultado.v_diag, plano_label="fuerte",
                                    flecha_admisible=r.v_flecha.capacidad, combinacion=etiqueta(res))
        self.fig_diag.tight_layout(pad=2.5)
        self.canvas_diag.draw_idle()

    # ------------------------------------------------------------------ caso <-> widgets
    def obtener_caso(self) -> dict:
        """El dict `caso` con lo que hay en el formulario (lanza ValueError nombrando el campo si no es número)."""
        perfil = {
            "modo": "catalogo" if self.rb_cat.isChecked() else "manual",
            "nombre_catalogo": self.combo_cat.currentText(), "tipo": self.combo_tipo_man.currentText(),
            "H_mm": self.ent_H.valor(), "B_mm": self.ent_B.valor(), "B2_mm": self.ent_B2.text(),
            "D_mm": self.ent_D.valor(), "t_mm": self.ent_t.valor(), "R_mm": self.ent_R.valor(),
            "acero_modo": "catalogo" if self.rb_ac_cat.isChecked() else "manual",
            "acero_nombre": self.combo_acero.currentText(), "Fy": self.ent_Fy.valor(), "Fu": self.ent_Fu.valor(),
            "armado_tipo": self.combo_armado.currentText(),
            "armado_separacion_almas_mm": self.ent_sep_almas.valor(),
        }
        geometria = {
            "separacion_porticos_m": self.ent_sep_porticos.valor(),
            "separacion_correas_m": self.ent_sep_correas.valor(),
            "n_tillas": self.ent_n_tillas.valor(), "condicion_apoyo": self.combo_cond.currentText(),
            "n_luces": self.ent_n_porticos.valor() - 1, "pendiente_grados": self.ent_pendiente.valor(),
            "longitud_solape_m": self.ent_solape.valor(), "usar_t_intermedio": self.chk_t_int.isChecked(),
            "t_intermedio_mm": self.ent_t_int.valor(), "correa_lateral": self.chk_lateral.isChecked(),
        }
        configuracion = {
            **configuracion_ltb_dict(),
            "tipo_elemento_flecha": self.combo_flecha.currentText(), "ltb_Cb_calculado": self.chk_cb.isChecked(),
            "apoyo_incluir": self.chk_apoyo.isChecked(), "apoyo_N_cm": self.ent_apoyo_N.valor(),
            "apoyo_union_apoyo": self.combo_apoyo_union.currentText(),
            "apoyo_caso_carga": self.combo_apoyo_caso.currentText(),
            "apoyo_posicion": self.combo_apoyo_pos.currentText(), "apoyo_theta_grados": self.ent_apoyo_theta.valor(),
            "EI_solape_kNm2": self.ent_EI.text(), "EI_debil_solape_kNm2": self.ent_EI_debil.text(),
        }
        return {"perfil": perfil, "geometria": geometria, "hipotesis": [dict(h) for h in self.hipotesis],
                "opciones": opciones_combinacion_dict(self._factor_viento()), "configuracion": configuracion}

    def cargar_caso(self, caso: dict) -> None:
        self.caso = caso
        self._cargando = True
        try:
            p = caso["perfil"]
            (self.rb_cat if p["modo"] == "catalogo" else self.rb_man).setChecked(True)
            nombre = p["nombre_catalogo"]
            (self.rb_cat_z if nombre.strip().upper().startswith("Z") else self.rb_cat_c).setChecked(True)
            self._refrescar_lista_catalogo()
            poner_combo(self.combo_cat, nombre)
            poner_combo(self.combo_tipo_man, p["tipo"])
            for ent, clave in ((self.ent_H, "H_mm"), (self.ent_B, "B_mm"), (self.ent_B2, "B2_mm"),
                               (self.ent_D, "D_mm"), (self.ent_t, "t_mm"), (self.ent_R, "R_mm"),
                               (self.ent_Fy, "Fy"), (self.ent_Fu, "Fu")):
                ent.poner(p[clave])
            (self.rb_ac_cat if p["acero_modo"] == "catalogo" else self.rb_ac_man).setChecked(True)
            poner_combo(self.combo_acero, p["acero_nombre"])
            self._reglas()                                # deja bien la lista de armados antes de elegir uno
            poner_combo(self.combo_armado, p.get("armado_tipo", "simple"))
            self.ent_sep_almas.poner(p.get("armado_separacion_almas_mm", 0.0))

            g = caso["geometria"]
            self.ent_sep_porticos.poner(g["separacion_porticos_m"])
            self.ent_sep_correas.poner(g["separacion_correas_m"])
            self.ent_n_tillas.poner(g["n_tillas"])
            poner_combo(self.combo_cond, g["condicion_apoyo"])
            self.ent_n_porticos.poner(g["n_luces"] + 1)
            self.ent_pendiente.poner(g["pendiente_grados"])
            self.ent_solape.poner(longitud_solape_de_geometria(g))
            self.chk_t_int.setChecked(bool(g.get("usar_t_intermedio", False)))
            self.ent_t_int.poner(g.get("t_intermedio_mm", 2.5))
            self.chk_lateral.setChecked(bool(g.get("correa_lateral", False)))

            self.hipotesis = [dict(h) for h in caso["hipotesis"]]
            self._refrescar_tabla_hipotesis()
            fw = (caso.get("opciones") or {}).get("factor_viento", OpcionesCombinacion().factor_viento)
            self.combo_viento.setCurrentText(_ETIQUETA_VIENTO.get(f"{float(fw):g}", _ETIQUETA_VIENTO["1.6"]))
            c = caso["configuracion"]
            poner_combo(self.combo_flecha, c["tipo_elemento_flecha"])
            self.chk_cb.setChecked(bool(c.get("ltb_Cb_calculado", False)))
            self.chk_apoyo.setChecked(bool(c["apoyo_incluir"]))
            self.ent_apoyo_N.poner(c["apoyo_N_cm"])
            poner_combo(self.combo_apoyo_union, c["apoyo_union_apoyo"])
            poner_combo(self.combo_apoyo_caso, c["apoyo_caso_carga"])
            poner_combo(self.combo_apoyo_pos, c["apoyo_posicion"])
            self.ent_apoyo_theta.poner(c["apoyo_theta_grados"])
            self.ent_EI.poner(c["EI_solape_kNm2"])
            self.ent_EI_debil.poner(c["EI_debil_solape_kNm2"])
        finally:
            self._cargando = False
        self._reglas()
        self._dibujar_esquemas()

    # ------------------------------------------------------------------ cálculo
    def calcular(self) -> None:
        try:
            caso = self.obtener_caso()
            perfil, geo, hipotesis, opciones, config, perfil_intermedio, verificar_empalme, armado = \
                construir_entrada(caso)
            if not hipotesis:
                raise ValueError("Cargá al menos una hipótesis de carga (pestaña 'Cargas').")
            validar_entrada(armado, verificar_empalme, perfil_intermedio)
            if verificar_empalme:
                emp = calcular_correa_verificacion_empalmes(perfil, geo, hipotesis, opciones, config)
                reportes = {"con_empalme": emp.con_empalme, "sin_empalme": emp.sin_empalme}
                valores_combo = ["Tramo con empalme", "Tramo sin empalme"]
                primero = emp.con_empalme
            elif perfil_intermedio is None:
                reportes = {"extremo": calcular_correa(perfil, geo, hipotesis, opciones, config, armado=armado)}
                valores_combo = ["Vanos extremos"]
                primero = reportes["extremo"]
            else:
                dos = calcular_correa_dos_secciones(perfil, perfil_intermedio, geo, hipotesis, opciones, config)
                reportes = {"extremo": dos.extremo}
                valores_combo = ["Vanos extremos"]
                if dos.intermedio is not None:
                    reportes["intermedio"] = dos.intermedio
                    valores_combo.append("Vanos intermedios")
                primero = dos.extremo
        except Exception as exc:  # noqa: BLE001 -- borde de la interfaz: se informa y se loguea
            logger.exception("Error en la interfaz")
            QMessageBox.critical(self, "Error al calcular", str(exc))
            self.status.setText(f"Error: {exc}")
            return

        self._reportes = {"extremo": None, "intermedio": None, "con_empalme": None, "sin_empalme": None}
        self._reportes.update(reportes)
        self.combo_seccion.blockSignals(True)
        self.combo_seccion.clear()
        self.combo_seccion.addItems(valores_combo)
        self.combo_seccion.blockSignals(False)
        self.frame_seccion.setVisible(len(valores_combo) > 1)
        self._mostrar_reporte(primero)
        self.tabs.setCurrentIndex(3)                       # Resultado

        peor = max(reportes.values(), key=lambda r: r.ratio_max_global)
        etiqueta_peor = ""
        if len(reportes) > 1:
            clave = next(k for k, r in reportes.items() if r is peor)
            etiqueta_peor = f" ({_CLAVE_A_MOSTRAR.get(clave, clave)})"
        self.status.setText(
            f"Calculado. Gobernante: {peor.gobernante.nombre}{etiqueta_peor} (ratio {peor.ratio_max_global:.3f}) — "
            + ("VERIFICA" if all(r.verifica_global for r in reportes.values()) else "NO VERIFICA"))
