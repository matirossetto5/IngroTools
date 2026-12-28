"""Editor de UNA correa: pestañas Perfil y geometría, Cargas, Configuración, Resultado y Diagramas.

No conoce archivos ni proyectos: recibe el dict `caso` y lo devuelve con `obtener_caso()`. Los datos del motor salen
siempre de `entrada.py`, también los de los esquemas en vivo."""

from __future__ import annotations

import logging

from ingro_brand.buscable import hacer_buscable
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg
from matplotlib.figure import Figure
from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QButtonGroup,
    QCheckBox,
    QComboBox,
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

from .. import etiquetas
from ..cargas import carga_correa_local, pasos_de_combinacion, pasos_hipotesis
from ..catalogo import CATALOGO_C, CATALOGO_Z
from ..dominio import ConfiguracionArmado, GeometriaPortico, OpcionesCombinacion, PerfilCZ, TipoAccion
from ..entrada import (
    CB_FIJO,
    FRACCION_EMPALME_Z_POR_LADO,
    SEPARACION_TORNILLOS_CM,
    armado_de_caso,
    calcular_caso,
    caso_por_defecto,
    geometria_de_caso,
    longitud_empalme_z,
    longitud_solape_de_geometria,
    opciones_combinacion_dict,
    perfil_de_caso,
)
from ..main import ReporteCorrea
from ..materiales import CATALOGO_ACEROS
from ..proyecto import CORREA_LATERAL_POR_TIPO, NOMBRES_TIPO_CORREA, TIPO_ELEMENTO_FLECHA_POR_TIPO
from ..seleccion_catalogo import (
    CandidatoCatalogo,
    PropuestaEspesor,
    proponer_espesor_intermedio,
    proponer_perfil_catalogo,
)
from ..ui_dibujos import (
    dibujar_carga_correa,
    dibujar_diagrama_corte,
    dibujar_diagrama_flecha,
    dibujar_diagrama_momento,
    dibujar_elevacion_correa,
    dibujar_pendiente,
    dibujar_seccion,
)
from .campos import ComboClave, Num, al_cambiar, aviso_en_barra, ayuda, poner_combo, poner_texto, texto_numero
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

# Al leer el formulario mientras el usuario todavía tipea se atrapa solo `ValueError` (un número a medio escribir, un
# perfil que no está en el catálogo). Otra excepción es un error de programa: se deja propagar.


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
    return "—" if c is None else f"{c.nombre} → {valor:.3f} {unidad}"


class EditorCorrea(QWidget):
    def __init__(self, caso: dict, tipo_correa: str = "cubierta", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.caso = caso
        self.tipo_correa = tipo_correa
        self.hipotesis: list[dict] = []
        self._reportes: dict[str, ReporteCorrea] = {}      # por tramo; vacío hasta calcular
        self._caso_calculado: dict | None = None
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
        self.lbl_desactualizado = QLabel("⚠ Los datos cambiaron después del último cálculo: los resultados y diagramas "
                                         "que se ven son los anteriores. Presioná Calcular para actualizarlos.")
        self.lbl_desactualizado.setWordWrap(True)
        self.lbl_desactualizado.setStyleSheet("background: #FEF3C7; color: #92400E; padding: 6px 10px;")
        self.lbl_desactualizado.setVisible(False)
        col.addWidget(self.lbl_desactualizado)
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
        self.lbl_guia = aviso_en_barra("Cargá los datos en las pestañas y presioná Calcular para ver el Resultado.")
        fila.addWidget(self.lbl_guia)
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
        self.lbl_banner_armado.setText(f"Armado: {self.combo_armado.currentText()}")
        avisos = []
        if self.chk_lateral.isChecked() != CORREA_LATERAL_POR_TIPO.get(self.tipo_correa, False):
            avisos.append("⚠ 'Correa lateral' (Geometría) no coincide con el tipo de correa del proyecto.")
        esperada = TIPO_ELEMENTO_FLECHA_POR_TIPO.get(self.tipo_correa, "cubierta")
        if self.combo_flecha.clave() != esperada:
            avisos.append(f"⚠ El tipo de elemento (Configuración) está en «{self.combo_flecha.currentText()}»; "
                          f"para este tipo de correa se esperaría «{etiquetas.ELEMENTOS_FLECHA[esperada]}».")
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
        hacer_buscable(self.combo_cat)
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
        self.combo_armado = ComboClave(etiquetas.ARMADOS)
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
        self.combo_cond = ComboClave(etiquetas.CONDICIONES_APOYO)
        # El caso guarda la cantidad de luces; acá se pide la de pórticos (una más).
        self.ent_n_porticos = Num(2, "Cantidad de pórticos", entero=True)
        self.ent_pendiente = Num(10.0, "Pendiente de cubierta (°)")
        f.addRow("Luz entre pórticos [m]", self.ent_sep_porticos)
        f.addRow("Separación entre correas [m]", self.ent_sep_correas)
        f.addRow("Cantidad de tillas por luz", self.ent_n_tillas)
        f.addRow("Condición de apoyo", self.combo_cond)
        f.addRow("Cantidad de pórticos", self.ent_n_porticos)
        f.addRow("Pendiente del techo [grados]", self.ent_pendiente)
        self.chk_lateral = QCheckBox("Correa lateral (cerramiento de pared)")
        f.addRow(self.chk_lateral)
        f.addRow(ayuda("El perfil va con el alma horizontal: el viento carga el eje fuerte y el peso del revestimiento, "
                       "íntegro, el eje débil (apoyado en los pórticos y en las tillas). La pendiente no interviene."))
        self.lbl_lu = _negrita("—")
        f.addRow("Longitud no arriostrada, Lu", self.lbl_lu)
        col.addWidget(g)

        g_sol, f_sol = _grupo("Empalme en los apoyos internos (correas continuas)")
        self.ent_solape = Num(0.0, "Longitud de empalme (m)")
        f_sol.addRow("Longitud total [m] (0 = sin empalme)", self.ent_solape)
        f_sol.addRow(ayuda(
            "En el empalme se superponen dos perfiles. Se verifican por separado esa zona y el resto de la correa, cada "
            "una con sus solicitaciones."))
        f_sol.addRow(ayuda(
            f"Correas Z: longitud fija, {FRACCION_EMPALME_Z_POR_LADO:.0%} de la luz a cada lado del apoyo. Correas C: "
            "la que se indique; no se combina con otro espesor en los vanos intermedios."))
        col.addWidget(g_sol)

        g_int, f_int = _grupo("Vanos intermedios (C continua sin empalme, opcional)")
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
            "El mismo perfil con otro espesor. Los vanos de los extremos, los más exigidos, llevan siempre el espesor "
            "del perfil de arriba; los intermedios suelen admitir uno menor. El botón busca el más delgado del "
            "catálogo que verifica."))
        col.addWidget(g_int)
        return w

    # -- listas de catálogo
    def _tipo_perfil(self) -> str:
        """'C'/'Z' del perfil elegido, aunque sus medidas estén a medio cargar."""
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
                   self.ent_t_int, self.combo_viento, self.chk_cb, self.combo_flecha, self.ent_flecha,
                   self.chk_apoyo, self.ent_apoyo_N, self.combo_apoyo_union, self.combo_apoyo_caso,
                   self.combo_apoyo_pos, self.ent_apoyo_theta, self.ent_EI, self.ent_EI_debil):
            al_cambiar(wd, self._cambio)

    def _cambio(self) -> None:
        if self._cargando:
            return
        self._reglas()
        self._avisar_si_cambio()
        self._timer_dibujo.start()

    def _avisar_si_cambio(self) -> None:
        """Muestra el aviso mientras los datos no sean los del último cálculo."""
        self.lbl_desactualizado.setVisible(
            self._caso_calculado is not None and self._leer(self.obtener_caso) != self._caso_calculado)

    def _leer(self, f, defecto=None):
        try:
            return f()
        except ValueError:
            return defecto

    def _coaccionar_condicion(self) -> None:
        """Al elegir la condición de apoyo: 'simple' = 2 pórticos, sin empalme ni espesor intermedio; 'continua' = al
        menos 3 pórticos."""
        if self.combo_cond.clave() == "simple":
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
        return self.combo_cond.clave() == "continua" and self._leer(self.ent_solape.valor, 0.0) > 0

    def _reglas(self) -> None:
        """Habilita los campos que corresponden al tipo de perfil, la condición de apoyo, el armado y el empalme."""
        tipo = self._tipo_perfil()
        # Las secciones armadas son solo con perfiles C (ver `geometria_seccion.reflejo_segundo_perfil`).
        self.combo_armado.poner_opciones(
            {k: v for k, v in etiquetas.ARMADOS.items() if tipo == "C" or k == "simple"})
        self.ent_sep_almas.setEnabled(self.combo_armado.clave() == "espalda_espalda")
        self.lbl_nota_armado.setText({
            "espalda_espalda": "Dos perfiles iguales al de arriba, unidos alma con alma, formando una I. Separación 0 = "
                               "almas en contacto (caso típico).",
            "tubo": "Dos perfiles C iguales al de arriba, unidos ala con ala, formando una celda cerrada. El pandeo "
                    "lateral-torsional es una aproximación: ver las notas de esa verificación.",
        }.get(self.combo_armado.clave(), "" if tipo == "C" else "Las correas Z van con perfil simple: el empalme en los "
                                                               "apoyos no se combina con una sección armada."))

        self.frame_cat.setVisible(self.rb_cat.isChecked())
        self.frame_man.setVisible(self.rb_man.isChecked())
        manual = self.rb_ac_man.isChecked()
        f_acero, combo, fy, fu = self._filas_acero
        combo.setVisible(not manual)
        f_acero.labelForField(combo).setVisible(not manual)
        for w in (fy, fu):
            w.setVisible(manual)
            f_acero.labelForField(w).setVisible(manual)

        # Reglas fijas de `entrada.geometria_efectiva`: la Z es siempre continua, con su empalme.
        if tipo == "Z":
            if self.combo_cond.clave() != "continua":
                self.combo_cond.poner_clave("continua")
                self._coaccionar_condicion()
            self.combo_cond.setEnabled(False)
            sep = self._leer(self.ent_sep_porticos.valor)
            if sep is not None:
                longitud = round(longitud_empalme_z(sep), 4)
                if self._leer(self.ent_solape.valor) != longitud:
                    poner_texto(self.ent_solape, texto_numero(longitud))
            self.ent_solape.setEnabled(False)
        else:
            self.combo_cond.setEnabled(True)
            self.ent_solape.setEnabled(self.combo_cond.clave() == "continua")

        continua = self.combo_cond.clave() == "continua"
        self.ent_n_porticos.setEnabled(continua)
        if self._hay_empalme() and self.chk_t_int.isChecked():
            # no se combinan (ver `main.validar_tramos`)
            self.chk_t_int.blockSignals(True)
            self.chk_t_int.setChecked(False)
            self.chk_t_int.blockSignals(False)
        self.chk_t_int.setEnabled(continua and not self._hay_empalme())
        self.ent_t_int.setEnabled(continua and self.chk_t_int.isChecked())
        self.btn_proponer_t.setEnabled(continua and not self._hay_empalme())

        entrepiso = self.combo_flecha.clave() == "entrepiso"        # horizontal: sin pendiente ni alma acostada
        self.chk_lateral.setEnabled(not entrepiso)
        self.ent_pendiente.setEnabled(not entrepiso and not self.chk_lateral.isChecked())
        self.frame_apoyo_detalle.setEnabled(self.chk_apoyo.isChecked())
        for ent in (self.ent_EI, self.ent_EI_debil):
            ent.setEnabled(self._hay_empalme())
        self._actualizar_banner()

    # ------------------------------------------------------------------ esquemas en vivo
    def _perfil_actual(self) -> PerfilCZ:
        return perfil_de_caso(self._datos_perfil())

    def _geo_actual(self) -> GeometriaPortico:
        return geometria_de_caso({"perfil": self._cual_perfil(), "geometria": self._datos_geometria(),
                                  "configuracion": {"tipo_elemento_flecha": self.combo_flecha.clave()}})

    def _dibujar_esquemas(self) -> None:
        """Lo que se pueda dibujar con lo cargado hasta ahora; lo demás queda como estaba."""
        perfil = self._leer(self._perfil_actual)
        geo = self._leer(self._geo_actual)
        lateral = geo.correa_lateral if geo is not None else self.chk_lateral.isChecked()
        if perfil is not None:
            armado = self._leer(lambda: armado_de_caso(self._datos_perfil()), ConfiguracionArmado())
            dibujar_seccion(self.ax_seccion, perfil, armado, correa_lateral=lateral)
        if geo is not None:
            dibujar_elevacion_correa(self.ax_elevacion, geo)
            if lateral:
                self.ax_pendiente.clear()
                self.ax_pendiente.axis("off")
            else:
                dibujar_pendiente(self.ax_pendiente, geo)
        self.lbl_lu.setText("—" if geo is None else f"{geo.longitud_no_arriostrada:.3f} m")
        self.fig_esquemas.tight_layout(pad=2.5)
        self.canvas_esquemas.draw_idle()
        self._aviso_t_intermedio(perfil)

    def _aviso_t_intermedio(self, perfil_extremo: PerfilCZ | None) -> None:
        """Avisa si los vanos intermedios llevan un espesor mayor o igual al de los extremos: suele ser un error de
        carga. No impide calcular."""
        t_int = self._leer(self.ent_t_int.valor) if self.chk_t_int.isChecked() else None
        t_ext = perfil_extremo.t * 10.0 if perfil_extremo is not None else None
        self.lbl_aviso_t.setText(
            f"⚠ El espesor de los vanos intermedios ({t_int:g} mm) no es menor que el de los extremos ({t_ext:g} mm), que "
            "suelen ser los más exigidos: revisalo." if t_int is not None and t_ext is not None and t_int >= t_ext - 1e-6
            else "")

    # ------------------------------------------------------------------ propuestas
    def _proponer(self, titulo: str, tarea, al_terminar) -> None:
        """Corre `tarea(caso, progreso)` en segundo plano con los datos cargados."""
        try:
            caso = self.obtener_caso()
        except ValueError as exc:
            QMessageBox.critical(self, "Dato inválido", str(exc))
            return

        def terminar(resultado) -> None:
            self.status.setText("Listo.")
            al_terminar(resultado)

        def fallar(exc: Exception) -> None:
            self.status.setText(f"Error: {exc}")
            QMessageBox.critical(self, titulo, str(exc))

        self.status.setText(f"{titulo}…")
        self._progreso = DialogoProgreso(self, titulo, lambda progreso: tarea(caso, progreso), terminar, fallar,
                                         al_cancelar=lambda: self.status.setText("Propuesta cancelada."))

    def _proponer_seccion_catalogo(self) -> None:
        """Calcula la correa con TODO el catálogo del tipo elegido y muestra los que verifican."""
        tipo = "C" if self.rb_cat_c.isChecked() else "Z"

        def mostrar(resultado) -> None:
            self._dlg_propuesta = DialogoPropuestaCatalogo(self, resultado, on_elegir=self._aplicar_perfil_propuesto)
            self._dlg_propuesta.show()

        self._proponer(f"Proponiendo sección de catálogo {tipo}",
                       lambda caso, progreso: proponer_perfil_catalogo(tipo, caso, progreso), mostrar)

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
        self._proponer("Proponiendo espesor de vanos intermedios", proponer_espesor_intermedio,
                       self._aplicar_t_intermedio)

    def _aplicar_t_intermedio(self, p: PropuestaEspesor) -> None:
        if p.t_mm is None:
            QMessageBox.information(
                self, "Propuesta de espesor",
                f"Ningún espesor de catálogo menor que el de los vanos extremos ({p.t_extremo_mm:g} mm) verifica en los "
                "vanos intermedios: dejá el mismo espesor en toda la correa.")
            return
        self.chk_t_int.setChecked(True)
        self.ent_t_int.poner(p.t_mm)
        QMessageBox.information(
            self, "Propuesta de espesor",
            f"Espesor propuesto para los vanos intermedios: {p.t_mm:g} mm (extremos: {p.t_extremo_mm:g} mm)."
            + ("" if p.extremos_verifican else "\n\n⚠ Con ese espesor los vanos EXTREMOS no verifican: el perfil de "
                                               "arriba es insuficiente."))

    # ------------------------------------------------------------------ pestaña Cargas
    def _tab_cargas(self) -> QWidget:
        w = QWidget()
        col = QVBoxLayout(w)
        col.addWidget(_negrita("Hipótesis de carga"))
        col.addWidget(ayuda(
            "Valor en ton por m² de faldón, o en ton/m si es lineal. Signo: + hacia la cubierta, − succión o "
            "levantamiento. Una carga dada en proyección horizontal (Lr, nieve) cargada así queda del lado seguro.", 900))
        self.tabla_hip = tabla(["Tipo", "Nombre", "Valor", "Unidad"], [200, 300, 110, 80], 180, elastica=1)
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

        g, f = _grupo("Combinaciones (CIRSOC 101-2025, art. 2.3.2)")
        d = OpcionesCombinacion()
        for etq, valor in (("Factor f1, de la sobrecarga de uso L junto con Lr, S, W o E", f"{d.f1:g}"),
                           ("Factor f2, de la nieve S junto con el sismo E", f"{d.f2:g}"),
                           ("Combinación adicional de naves industriales", "sí" if d.incluir_industrial else "no"),
                           ("Sobrecarga de uso L alternada por vanos (continuas)",
                            "sí" if d.sobrecarga_alternada else "no")):
            f.addRow(f"{etq} (fijo):", _negrita(valor))
        self.combo_viento = ComboClave(etiquetas.NIVELES_VIENTO, etiquetas.clave_viento(d.factor_viento))
        f.addRow("Nivel de la carga de viento W cargada:", self.combo_viento)
        f.addRow(ayuda("Define el factor de W en las combinaciones últimas (1,6 ó 1,5 ó 1,0) y en las de servicio "
                       "(1,0 con W de servicio; 0,6 con W último). Ingrowind entrega W a nivel último.", 800))
        col.addWidget(g)

        g2, f2 = _grupo("Combinación pésima (se completa al presionar Calcular)")
        self.lbl_gob = [_negrita("—") for _ in range(4)]
        for etq, lab in zip(("M+ (ala superior comprimida)",
                             "M− (ala inferior comprimida: succión, o apoyo interior de una continua)",
                             "V (corte)", "Flecha (combinaciones de servicio)"), self.lbl_gob, strict=True):
            f2.addRow(etq + ":", lab)
        col.addWidget(g2)
        col.addStretch()
        return w

    def _refrescar_tabla_hipotesis(self) -> None:
        vaciar(self.tabla_hip)
        for h in self.hipotesis:
            agregar_fila(self.tabla_hip, (f"{h['tipo']} — {TipoAccion(h['tipo']).etiqueta}", h["nombre"],
                                          texto_numero(h["valor_ton"]), "ton/m" if h["es_valor_lineal"] else "ton/m²"),
                         centrar=(2, 3))
        self._avisar_si_cambio()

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
        return float(self.combo_viento.clave())

    # ------------------------------------------------------------------ pestaña Configuración
    def _tab_configuracion(self) -> QWidget:
        w = QWidget()
        rej = QGridLayout(w)
        rej.setAlignment(Qt.AlignmentFlag.AlignTop)

        g1, f1 = _grupo("Pandeo lateral-torsional, ala SUPERIOR comprimida (M+)")
        f1.addRow(ayuda("Ala superior abulonada a la chapa de cubierta (art. C.3.1.4), tornillos cada "
                        f"{SEPARACION_TORNILLOS_CM:g} cm. Cb = {CB_FIJO:g}."))
        g2, f2 = _grupo("Pandeo lateral-torsional, ala INFERIOR comprimida (M−)")
        f2.addRow(ayuda("Método general (art. C.3.1.2.1). Longitud no arriostrada Ly = Lt = separación entre tillas "
                        f"(de Perfil y geometría). Cb = {CB_FIJO:g} (criterio fijo)."))
        self.chk_cb = QCheckBox("Calcular Cb del diagrama de momentos (por segmento entre tillas)")
        f2.addRow(self.chk_cb)
        f2.addRow(ayuda("Opcional, menos conservador: Cb = 12,5·Mmáx/(2,5·Mmáx+3·MA+4·MB+3·MC) en cada segmento "
                        "entre apoyos y tillas, y se verifica el segmento más exigido."))
        g3, f3 = _grupo("Servicio")
        self.combo_flecha = ComboClave(etiquetas.ELEMENTOS_FLECHA)
        self.ent_flecha = Num("", "Límite de flecha propio, L/")
        f3.addRow("Tipo de elemento (flecha admisible)", self.combo_flecha)
        f3.addRow("Límite propio, L/ (vacío = el del tipo)", self.ent_flecha)
        f3.addRow(ayuda("CIRSOC 303 no fija la flecha de las correas: son criterios de uso. Si el revestimiento o el pliego "
                        "piden otro, indicá el denominador (p. ej. 200 para L/200). L = luz entre pórticos en el eje "
                        "fuerte y separación entre tillas en el débil."))
        g4, f4 = _grupo("Apoyo — aplastamiento C.3.4.1 / interacción C.3.5")
        self.chk_apoyo = QCheckBox("Incluir estas 2 verificaciones")
        f4.addRow(self.chk_apoyo)
        f4.addRow(ayuda("Verifica que el alma no colapse localmente bajo la reacción de apoyo. Requiere el detalle "
                        "constructivo real del apoyo (no se puede derivar de la geometría de la correa) — si no se "
                        "completa, estas 2 verificaciones se omiten. Se verifican todos los apoyos."))
        self.frame_apoyo_detalle = QWidget()
        fd = QFormLayout(self.frame_apoyo_detalle)
        self.ent_apoyo_N = Num(10.0, "Longitud de apoyo N (cm)")
        self.combo_apoyo_union = ComboClave(etiquetas.UNIONES_APOYO, "sin_unir")
        self.combo_apoyo_caso = ComboClave(etiquetas.CASOS_CARGA_APOYO)
        self.combo_apoyo_pos = ComboClave(etiquetas.POSICIONES_APOYO)
        self.ent_apoyo_theta = Num(90.0, "Ángulo θ del apoyo (°)")
        for etq, wd, txt in (
                ("Longitud real de apoyo, N [cm]", self.ent_apoyo_N,
                 "Largo de la superficie de contacto entre la correa y el pórtico/tilla de apoyo, medido a lo largo "
                 "de la correa."),
                ("Unión al apoyo", self.combo_apoyo_union, "Si el ala está atornillada al apoyo o apenas apoyada."),
                ("Caso de carga (Tablas C.3-3/C.3-4)", self.combo_apoyo_caso, etiquetas.AYUDA_CASO_CARGA),
                ("Posición del apoyo en la correa", self.combo_apoyo_pos, etiquetas.AYUDA_POSICION),
                ("Ángulo entre alma y superficie de apoyo, θ [grados]", self.ent_apoyo_theta,
                 "90° = alma perpendicular al apoyo (caso normal).")):
            fd.addRow(etq, wd)
            fd.addRow(ayuda(txt))
        f4.addRow(self.frame_apoyo_detalle)
        g5, f5 = _grupo("Avanzado (opcional)")
        f5.addRow(ayuda(
            "Rigidez a flexión en la zona de empalme, para el cálculo de esfuerzos y flechas. Vacío = la de los dos "
            "perfiles superpuestos trabajando juntos (2·EI). Indicarla solo para usar otro criterio.", 900))
        self.ent_EI = Num("", "EI en el empalme, eje fuerte")
        self.ent_EI_debil = Num("", "EI en el empalme, eje débil")
        f5.addRow("EI en el empalme, eje fuerte [kN·m²]", self.ent_EI)
        f5.addRow("EI en el empalme, eje débil [kN·m²]", self.ent_EI_debil)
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
        fs.addWidget(QLabel("Tramo de la correa:"))
        self.combo_seccion = ComboClave({})
        self.combo_seccion.currentIndexChanged.connect(lambda *_: self._mostrar_reporte_seleccionado())
        fs.addWidget(self.combo_seccion)
        fs.addStretch()
        self.frame_seccion.setVisible(False)       # solo con más de un tramo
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
                               [240, 210, 90, 100, 100, 70, 110], 230, elastica=0)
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
        cols_pasos = ["Variable", "Descripción", "Valor", "Origen"]
        anchos_pasos = [80, 360, 140, 280]
        self.tabla_pasos = tabla(cols_pasos, anchos_pasos, 160, elastica=1)
        col.addWidget(self.tabla_pasos)

        col.addWidget(_negrita("Análisis de cargas — desarrollo completo (hipótesis y combinaciones)"))
        self.tabla_cargas = tabla(["Hipótesis / Combinación", "Tipo", "q_fuerte [kN/m]", "q_débil [kN/m]"],
                                  [380, 100, 120, 120], 240, elastica=0)
        self.tabla_cargas.itemSelectionChanged.connect(self._mostrar_detalle_carga)
        col.addWidget(self.tabla_cargas)
        col.addWidget(QLabel("Desarrollo numérico del ítem seleccionado:"))
        self.tabla_pasos_cargas = tabla(cols_pasos, anchos_pasos, 180, elastica=1)
        col.addWidget(self.tabla_pasos_cargas)
        return w

    def _llenar_pasos(self, t, pasos: list) -> None:
        vaciar(t)
        for p in pasos:
            agregar_fila(t, (p.variable, p.descripcion, p.valor_texto, p.origen), centrar=(0, 2))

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
        agregar_fila(self.tabla_cargas, ("— PASO 1: hipótesis de carga → q_fuerte / q_débil —", "", "", ""), negrita=True)
        self._pasos_cargas.append([])
        for h in r.hipotesis:
            s = carga_correa_local(h, r.geo)
            agregar_fila(self.tabla_cargas, (f"{h.tipo.value} — {h.nombre}", h.tipo.etiqueta, f"{s.q_fuerte:.4f}",
                                             f"{s.q_debil:.4f}"), centrar=(1, 2, 3))
            self._pasos_cargas.append(pasos_hipotesis(h, r.geo))
        agregar_fila(self.tabla_cargas, ("— PASO 2: combinaciones CIRSOC 101-2025, art. 2.3.2 —", "", "", ""), negrita=True)
        self._pasos_cargas.append([])
        for c in r.combinaciones:
            agregar_fila(self.tabla_cargas, (c.nombre, "Servicio" if c.es_servicio else "Última", f"{c.q_fuerte:.4f}",
                                             f"{c.q_debil:.4f}"), centrar=(1, 2, 3))
            self._pasos_cargas.append(pasos_de_combinacion(c))

    def _mostrar_gobernantes(self, r: ReporteCorrea) -> None:
        for lab, texto in zip(self.lbl_gob, (_fmt_gob(r.M_pos_max, "kN·m", r.c_M_pos),
                                            _fmt_gob(r.M_neg_min, "kN·m", r.c_M_neg),
                                            _fmt_gob(r.V_max_abs, "kN", r.c_V),
                                            _fmt_gob(r.flecha_max * 1000.0, "mm", r.c_flecha)), strict=True):
            lab.setText(texto)

    def _mostrar_reporte_seleccionado(self) -> None:
        r = self._reportes.get(self.combo_seccion.clave())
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
            agregar_fila(self.tabla_res, (v.nombre, v.articulo, v.plano, v.demanda_texto, v.capacidad_texto,
                                          f"{v.ratio:.4f}", "OK" if v.verifica else "NO VERIFICA"),
                         color=VERDE if v.verifica else ROJO, centrar=(2, 3, 4, 5, 6))
            self._notas_res.append(v.notas)
            self._pasos_res.append(v.pasos)
            self._formulas_res.append(v.formula_tex)
        self.tabla_res.selectRow(r.verificaciones_normativas.index(r.gobernante))        # muestra su detalle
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
        self.lbl_guia_diag = aviso_en_barra("Calculá primero para poblar esta lista.")
        barra.addWidget(self.lbl_guia_diag)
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
        """Lista TODAS las combinaciones y dibuja la que gobierna el momento."""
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
    def _cual_perfil(self) -> dict:
        """La parte de `caso["perfil"]` que dice de qué tipo es, legible aunque falte cargar medidas."""
        return {"modo": "catalogo" if self.rb_cat.isChecked() else "manual",
                "nombre_catalogo": self.combo_cat.currentText(), "tipo": self.combo_tipo_man.currentText()}

    def _datos_perfil(self) -> dict:
        return {
            **self._cual_perfil(),
            "H_mm": self.ent_H.valor(), "B_mm": self.ent_B.valor(), "B2_mm": self.ent_B2.text(),
            "D_mm": self.ent_D.valor(), "t_mm": self.ent_t.valor(), "R_mm": self.ent_R.valor(),
            "acero_modo": "catalogo" if self.rb_ac_cat.isChecked() else "manual",
            "acero_nombre": self.combo_acero.currentText(), "Fy": self.ent_Fy.valor(), "Fu": self.ent_Fu.valor(),
            "armado_tipo": self.combo_armado.clave(), "armado_separacion_almas_mm": self.ent_sep_almas.valor(),
        }

    def _datos_geometria(self) -> dict:
        return {
            "separacion_porticos_m": self.ent_sep_porticos.valor(),
            "separacion_correas_m": self.ent_sep_correas.valor(),
            "n_tillas": self.ent_n_tillas.valor(), "condicion_apoyo": self.combo_cond.clave(),
            "n_luces": self.ent_n_porticos.valor() - 1, "pendiente_grados": self.ent_pendiente.valor(),
            "longitud_solape_m": self.ent_solape.valor(), "usar_t_intermedio": self.chk_t_int.isChecked(),
            "t_intermedio_mm": self.ent_t_int.valor(), "correa_lateral": self.chk_lateral.isChecked(),
        }

    def obtener_caso(self) -> dict:
        """El dict `caso` con lo que hay en el formulario (lanza ValueError nombrando el campo si no es número)."""
        configuracion = {
            "tipo_elemento_flecha": self.combo_flecha.clave(), "denominador_flecha": self.ent_flecha.text(),
            "ltb_Cb_calculado": self.chk_cb.isChecked(),
            "apoyo_incluir": self.chk_apoyo.isChecked(), "apoyo_N_cm": self.ent_apoyo_N.valor(),
            "apoyo_union_apoyo": self.combo_apoyo_union.clave(), "apoyo_caso_carga": self.combo_apoyo_caso.clave(),
            "apoyo_posicion": self.combo_apoyo_pos.clave(), "apoyo_theta_grados": self.ent_apoyo_theta.valor(),
            "EI_solape_kNm2": self.ent_EI.text(), "EI_debil_solape_kNm2": self.ent_EI_debil.text(),
        }
        return {"perfil": self._datos_perfil(), "geometria": self._datos_geometria(),
                "hipotesis": [dict(h) for h in self.hipotesis],
                "opciones": opciones_combinacion_dict(self._factor_viento()), "configuracion": configuracion}

    def cargar_caso(self, caso: dict) -> None:
        """Llena el formulario. Lo que un caso guardado con una versión anterior no traiga toma el valor de un caso
        nuevo."""
        self.caso = caso
        self._reportes, self._caso_calculado = {}, None
        self._cargando = True
        defecto = caso_por_defecto(self.tipo_correa)
        try:
            p = defecto["perfil"] | caso["perfil"]
            (self.rb_cat if p["modo"] == "catalogo" else self.rb_man).setChecked(True)
            nombre = p["nombre_catalogo"]
            (self.rb_cat_z if nombre.strip().upper().startswith("Z") else self.rb_cat_c).setChecked(True)
            self._refrescar_lista_catalogo()
            poner_combo(self.combo_cat, nombre)
            poner_combo(self.combo_tipo_man, p["tipo"])
            for ent, clave in ((self.ent_H, "H_mm"), (self.ent_B, "B_mm"), (self.ent_B2, "B2_mm"),
                               (self.ent_D, "D_mm"), (self.ent_t, "t_mm"), (self.ent_R, "R_mm"),
                               (self.ent_Fy, "Fy"), (self.ent_Fu, "Fu"),
                               (self.ent_sep_almas, "armado_separacion_almas_mm")):
                ent.poner(p[clave])
            (self.rb_ac_cat if p["acero_modo"] == "catalogo" else self.rb_ac_man).setChecked(True)
            poner_combo(self.combo_acero, p["acero_nombre"])
            self._reglas()                                # deja bien la lista de armados antes de elegir uno
            self.combo_armado.poner_clave(p["armado_tipo"])

            g = {k: v for k, v in defecto["geometria"].items() if k != "longitud_solape_m"} | caso["geometria"]
            self.combo_cond.poner_clave(g["condicion_apoyo"])
            for ent, valor in ((self.ent_sep_porticos, g["separacion_porticos_m"]),
                               (self.ent_sep_correas, g["separacion_correas_m"]), (self.ent_n_tillas, g["n_tillas"]),
                               (self.ent_n_porticos, g["n_luces"] + 1), (self.ent_pendiente, g["pendiente_grados"]),
                               (self.ent_solape, longitud_solape_de_geometria(g)),
                               (self.ent_t_int, g["t_intermedio_mm"])):
                ent.poner(valor)
            self.chk_t_int.setChecked(bool(g["usar_t_intermedio"]))
            self.chk_lateral.setChecked(bool(g["correa_lateral"]))

            self.hipotesis = [dict(h) for h in caso["hipotesis"]]
            self._refrescar_tabla_hipotesis()
            fw = (caso.get("opciones") or defecto["opciones"]).get("factor_viento", OpcionesCombinacion().factor_viento)
            self.combo_viento.poner_clave(etiquetas.clave_viento(float(fw)))
            c = defecto["configuracion"] | caso["configuracion"]
            self.combo_flecha.poner_clave(c["tipo_elemento_flecha"])
            self.chk_cb.setChecked(bool(c["ltb_Cb_calculado"]))
            self.chk_apoyo.setChecked(bool(c["apoyo_incluir"]))
            self.combo_apoyo_union.poner_clave(c["apoyo_union_apoyo"])
            self.combo_apoyo_caso.poner_clave(c["apoyo_caso_carga"])
            self.combo_apoyo_pos.poner_clave(c["apoyo_posicion"])
            for ent, clave in ((self.ent_flecha, "denominador_flecha"), (self.ent_apoyo_N, "apoyo_N_cm"),
                               (self.ent_apoyo_theta, "apoyo_theta_grados"), (self.ent_EI, "EI_solape_kNm2"),
                               (self.ent_EI_debil, "EI_debil_solape_kNm2")):
                ent.poner(c[clave])
        finally:
            self._cargando = False
        self._reglas()
        self._avisar_si_cambio()
        self._dibujar_esquemas()

    # ------------------------------------------------------------------ cálculo
    def calcular(self) -> None:
        try:
            caso = self.obtener_caso()
            reportes = calcular_caso(caso)
        except ValueError as exc:
            self._error_al_calcular(str(exc))
            return
        except Exception as exc:  # noqa: BLE001 -- borde de la interfaz: se informa y se loguea
            logger.exception("Error al calcular")
            self._error_al_calcular(f"Error interno ({type(exc).__name__}): {exc}")
            return

        self._reportes, self._caso_calculado = reportes, caso
        self.lbl_guia.setVisible(False)
        self.lbl_guia_diag.setVisible(False)
        clave_peor = max(reportes, key=lambda k: reportes[k].ratio_max_global)
        peor = reportes[clave_peor]
        self.combo_seccion.blockSignals(True)
        self.combo_seccion.poner_opciones({k: etiquetas.TRAMOS[k] for k in reportes})
        self.combo_seccion.poner_clave(clave_peor)
        self.combo_seccion.blockSignals(False)
        self.frame_seccion.setVisible(len(reportes) > 1)
        self._mostrar_reporte(peor)
        self._avisar_si_cambio()
        self.tabs.setCurrentIndex(3)                       # Resultado

        tramo = f" ({etiquetas.TRAMOS[clave_peor].lower()})" if len(reportes) > 1 else ""
        self.status.setText(
            f"Calculado. Gobernante: {peor.gobernante.nombre}{tramo} (ratio {peor.ratio_max_global:.3f}) — "
            + ("VERIFICA" if all(r.verifica_global for r in reportes.values()) else "NO VERIFICA"))

    def _error_al_calcular(self, texto: str) -> None:
        QMessageBox.critical(self, "Error al calcular", texto)
        self.status.setText(f"Error: {texto}")
