"""Panel de «Base combinada» (N columnas alineadas) en PySide6.

A diferencia de la zapata aislada, este panel es autocontenido (no usa `EstadoFundacion`):
guarda sus propios campos e hipótesis. Expone la misma interfaz que usa la gestión de
proyectos: `obtener_datos`, `cargar_datos` y `set_meta_proyecto`.

Sub-pestañas: Geometría y datos (base, N columnas, bloque por columna con su
tronco, materiales y suelo), Cargas (una fila por hipótesis con las cargas de cada
columna una al lado de la otra), Resultado (verificaciones, armaduras y exportación),
Esquemas (planta, cortes, diagramas V/M y troncos: las figuras del PDF), Vista 3D y
Cómputos. Al entrar a cualquiera de las de resultados se recalcula si cambió algún dato."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QFont, QTextCharFormat
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFileDialog,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from ... import controlador as ctrl
from ...calculo.combinada import limites_tributarios
from ...reporte.dibujo3d import dibujar_base_combinada_3d
from ...reporte.memoria import memoria_docx_combinada, memoria_pdf_combinada, memoria_txt_combinada
from ..dialogos import exportar_docx_con_autoinstall
from ..esquemas import VISTAS_COMBINADA, VisorFiguras
from .computos_page import TablaComputos
from .vista3d_page import Visor3D

N_COLUMNAS_MIN = ctrl.MIN_COLUMNAS
N_COLUMNAS_MAX = 8
PRIMERA_PESTANA_DE_RESULTADOS = 2        # después de «Geometría y datos» y «Cargas»

# Exportación: extensión -> (nombre, filtro del diálogo, función que la escribe).
_FORMATOS = {"pdf": ("PDF", "PDF (*.pdf)", memoria_pdf_combinada),
             "docx": ("Word", "Word (*.docx)", memoria_docx_combinada),
             "txt": ("Texto", "Texto (*.txt)", memoria_txt_combinada)}

_CAMPOS_BASE = [
    ("L", "L (largo, eje x) [m]"), ("B", "B (ancho, eje y) [m]"),
    ("h", "h (canto) [m]"), ("Df", "Df (profundidad) [m]"),
    ("recub", "Recubrimiento [m]"),
]
_CAMPOS_MATERIALES = [
    ("fc", "f'c [kg/cm²]"), ("fy", "fy [kg/cm²]"),
    ("db", "Ø barra flexión [m]"), ("d_agg", "Tamaño máx. agregado [m]"),
]
_CAMPOS_SUELO = [
    ("gamma_suelo", "γ suelo [t/m³]"), ("q_adm", "q_adm [t/m²] (modo directo)"),
    ("cohesion", "Cohesión c [t/m²] (modo cálculo)"), ("phi", "φ [°] (modo cálculo)"),
    ("delta", "δ fricción base-suelo [°]"),
]
_CAMPOS_COLUMNA = [
    ("bx", "bx [m]"), ("by", "by [m]"), ("pos_x", "pos_x [m]"), ("pos_y", "pos_y [m]"),
]
_CAMPOS_TRONCO = [
    ("tronco_h", "h tronco sobre NTN [m]"),
    ("tronco_n_esquina", "n barras esquina"), ("tronco_n_cara_x", "n barras cara X (c/u)"),
    ("tronco_n_cara_y", "n barras cara Y (c/u)"),
    ("tronco_de_esq", "d_b esquina [m]"), ("tronco_de_cx", "d_b cara X [m]"),
    ("tronco_de_cy", "d_b cara Y [m]"),
    ("tronco_de", "d_b estribos [m]"),
    ("tronco_se", "sep. estribos [cm]"), ("tronco_recub", "recubrimiento [m]"),
    ("tronco_patilla", "long. patilla [cm]"),
]
_TIPOS_COLUMNA = ["interior", "borde", "esquina"]
_TIPOS_ACCION = ["D", "L", "Lr", "W", "E", "S", "R", "H", "F", "T"]
_COLS_HIP_COLUMNA = ["Rx", "Ry", "Rz", "Mx", "My"]
_FACTORES = (("f1", "f1", "0.5"), ("f2", "f2", "0.2"), ("factor_viento", "Factor viento", "1.6"))


def _cols_hip(n_columnas: int) -> list[str]:
    cols = ["tipo", "nombre"]
    for i in range(1, n_columnas + 1):
        cols += [f"{c}_{i}" for c in _COLS_HIP_COLUMNA]
    return cols


def _etiqueta_hip(clave: str) -> str:
    if clave == "tipo":
        return "Tipo"
    if clave == "nombre":
        return "Nombre"
    base, _, i = clave.rpartition("_")
    return f"{base} col.{i}"


def _a_float(texto: str, defecto: float = 0.0) -> float:
    try:
        return float((texto or "").replace(",", "."))
    except ValueError:
        return defecto


class CombinadaPage(QWidget):
    """Panel de cálculo de una base combinada (N columnas)."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._nombre_fundacion = "Fundación"
        self._meta_proyecto: dict = {}
        self._widgets: dict[str, QWidget] = {}   # clave de campo -> widget de entrada
        self._extra: dict = {}                   # campos sin widget propio (se conservan)
        self._hipotesis: list[dict] = []
        self._resultado = None
        self._calculado: dict | None = None      # datos con los que se obtuvo `_resultado`
        self._n_columnas = N_COLUMNAS_MIN
        self._cargando_tabla = False

        self.tabs = QTabWidget()
        self.tabs.addTab(self._build_datos(), "Geometría y datos")
        self.tabs.addTab(self._build_cargas(), "Cargas")
        self.tabs.addTab(self._build_resultado(), "Resultado")
        self.esquemas = VisorFiguras(
            VISTAS_COMBINADA, mensaje_vacio="Apretá «Calcular» para ver los esquemas.")
        self.tabs.addTab(self._con_boton_calcular(self.esquemas), "Esquemas")
        self.vista3d = Visor3D()
        self.tabs.addTab(self._con_boton_calcular(self.vista3d), "Vista 3D")
        self.computos = TablaComputos()
        self.tabs.addTab(self._con_boton_calcular(self.computos), "Cómputos")
        self.tabs.currentChanged.connect(self._al_cambiar_de_pestana)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.tabs)

        self.cargar_datos(ctrl.campos_por_defecto_combinada(self._n_columnas),
                          ctrl.hipotesis_por_defecto_combinada(self._n_columnas))

    # ==== Interfaz con la gestión de proyectos ==========================
    def set_meta_proyecto(self, meta: dict) -> None:
        self._meta_proyecto = dict(meta)

    def set_nombre_fundacion(self, nombre: str) -> None:
        self._nombre_fundacion = nombre

    def obtener_datos(self) -> dict:
        return {"campos": self._leer_campos(), "hipotesis": [dict(h) for h in self._hipotesis]}

    def cargar_datos(self, campos: dict, hipotesis: list[dict],
                     nombre_fundacion: str | None = None) -> None:
        if nombre_fundacion is not None:
            self._nombre_fundacion = nombre_fundacion
        campos = campos or ctrl.campos_por_defecto_combinada(self._n_columnas)
        n = ctrl.n_columnas_combinada(campos)
        self._n_columnas = n
        self._spin_n.blockSignals(True)
        self._spin_n.setValue(n)
        self._spin_n.blockSignals(False)
        self._reconstruir_bloques_columnas()
        self._precargar(campos)
        self._hipotesis = [dict(h) for h in
                           (hipotesis or ctrl.hipotesis_por_defecto_combinada(n))]
        self._reconstruir_tabla_hip()
        self._sin_resultado("Sin calcular.")
        self._al_cambiar_de_pestana(self.tabs.currentIndex())

    # ==== Construcción de la UI =========================================
    def _campo(self, clave: str, ancho: int = 110) -> QLineEdit:
        edit = QLineEdit()
        edit.setMaximumWidth(ancho)
        self._widgets[clave] = edit
        return edit

    def _grupo_campos(self, titulo: str, campos, sufijo: str = "") -> QGroupBox:
        grupo = QGroupBox(titulo)
        grilla = QGridLayout(grupo)
        for i, (clave, etiqueta) in enumerate(campos):
            fila, col = divmod(i, 2)
            grilla.addWidget(QLabel(etiqueta + ":"), fila, col * 2)
            grilla.addWidget(self._campo(clave + sufijo), fila, col * 2 + 1)
        grilla.setColumnStretch(4, 1)
        return grupo

    def _build_datos(self) -> QWidget:
        cuerpo = QWidget()
        self._lay_datos = QVBoxLayout(cuerpo)
        self._lay_datos.addWidget(self._grupo_campos("Base (rectangular, une las columnas)", _CAMPOS_BASE))

        grupo_n = QGroupBox("Cantidad de columnas")
        fila = QHBoxLayout(grupo_n)
        fila.addWidget(QLabel("N columnas:"))
        self._spin_n = QSpinBox()
        self._spin_n.setRange(N_COLUMNAS_MIN, N_COLUMNAS_MAX)
        self._spin_n.setValue(self._n_columnas)
        fila.addWidget(self._spin_n)
        boton = QPushButton("Aplicar")
        boton.clicked.connect(self._aplicar_n_columnas)
        fila.addWidget(boton)
        ayuda = QLabel("Cambia la cantidad de bloques de columna y de columnas en la grilla de "
                       "hipótesis (conserva los datos cargados).")
        ayuda.setWordWrap(True)
        ayuda.setStyleSheet("color: #6b7280;")
        fila.addWidget(ayuda, 1)
        self._lay_datos.addWidget(grupo_n)

        self._marco_columnas = QWidget()
        self._lay_columnas = QVBoxLayout(self._marco_columnas)
        self._lay_columnas.setContentsMargins(0, 0, 0, 0)
        self._lay_datos.addWidget(self._marco_columnas)

        self._lay_datos.addWidget(self._grupo_campos("Materiales", _CAMPOS_MATERIALES))
        self._lay_datos.addWidget(self._grupo_campos("Suelo", _CAMPOS_SUELO))
        self._lay_datos.addStretch(1)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(cuerpo)
        return scroll

    @staticmethod
    def _es_clave_columna(base: str) -> bool:
        return (base in {c for c, _ in _CAMPOS_COLUMNA} | {c for c, _ in _CAMPOS_TRONCO}
                or base in ("tipo_columna", "tronco_gancho"))

    def _columna_de(self, clave: str) -> int | None:
        """Índice de columna al que pertenece un campo (`bx_3` -> 3), o None."""
        base, _, sufijo = clave.rpartition("_")
        return int(sufijo) if sufijo.isdigit() and self._es_clave_columna(base) else None

    def _reconstruir_bloques_columnas(self) -> None:
        """(Re)crea los N bloques «Columna i» (datos + tronco) VACÍOS: descarta los widgets
        viejos (también los de columnas que sobran, para que achicar N y volver a agrandarlo no
        resucite datos viejos). Quien llama repuebla con `_precargar`."""
        for clave in list(self._widgets):
            if self._columna_de(clave) is not None:
                del self._widgets[clave]
        while self._lay_columnas.count():
            item = self._lay_columnas.takeAt(0)
            if item.widget() is not None:
                item.widget().deleteLater()
        for i in range(1, self._n_columnas + 1):
            self._lay_columnas.addWidget(self._bloque_columna(i))

    def _bloque_columna(self, i: int) -> QGroupBox:
        sufijo = f"_{i}"
        grupo = QGroupBox(f"Columna {i}")
        lay = QVBoxLayout(grupo)
        lay.addWidget(self._grupo_campos("", _CAMPOS_COLUMNA, sufijo))
        fila = QHBoxLayout()
        fila.addWidget(QLabel("Tipo (punzonado):"))
        combo = QComboBox()
        combo.addItems(_TIPOS_COLUMNA)
        self._widgets["tipo_columna" + sufijo] = combo
        fila.addWidget(combo)
        fila.addStretch(1)
        lay.addLayout(fila)

        tronco = self._grupo_campos(f"Tronco de columna {i}", _CAMPOS_TRONCO, sufijo)
        # Gancho en la espera: opcional; con el peso propio del tronco aumenta la capacidad
        # al levantamiento (B.9).
        gancho = QCheckBox("Gancho en espera (25.4.3)")
        self._widgets["tronco_gancho" + sufijo] = gancho
        tronco.layout().addWidget(gancho, (len(_CAMPOS_TRONCO) + 1) // 2, 0, 1, 4)
        lay.addWidget(tronco)
        return grupo

    def _aplicar_n_columnas(self) -> None:
        n = self._spin_n.value()
        if n == self._n_columnas:
            return
        n_anterior = self._n_columnas
        campos_previos = self._leer_campos()
        self._n_columnas = n
        self._reconstruir_bloques_columnas()
        self._precargar(campos_previos)
        # Columnas nuevas: se reparten dentro de la L ya cargada, sin tocar la geometría existente.
        if n > n_anterior:
            L_actual = _a_float(campos_previos.get("L", ""))
            if L_actual <= 0:
                L_actual = 2.4 * n
            paso = L_actual / (n + 1)
            for i in range(n_anterior + 1, n + 1):
                pos_x = -L_actual / 2.0 + paso * i
                for clave, valor in (("bx", "0.4"), ("by", "0.4"),
                                     ("pos_x", f"{pos_x:g}"), ("pos_y", "0")):
                    w = self._widgets.get(f"{clave}_{i}")
                    if isinstance(w, QLineEdit) and not w.text():
                        w.setText(valor)
        self._reconstruir_tabla_hip()

    # ---- Cargas ---------------------------------------------------------
    def _build_cargas(self) -> QWidget:
        pagina = QWidget()
        lay = QVBoxLayout(pagina)
        ayuda = QLabel("Hipótesis de carga (Ton, Ton·m; Rz(−)=compresión). Se cargan las de cada "
                       "columna en la misma fila.")
        ayuda.setStyleSheet("color: #6b7280;")
        ayuda.setWordWrap(True)
        lay.addWidget(ayuda)

        self._tabla = QTableWidget()
        self._tabla.setSelectionBehavior(QTableWidget.SelectRows)
        self._tabla.itemChanged.connect(self._on_item_cambiado)
        lay.addWidget(self._tabla, 1)

        botones = QHBoxLayout()
        agregar = QPushButton("+ Agregar hipótesis")
        agregar.clicked.connect(self._agregar_hip)
        quitar = QPushButton("Quitar seleccionada")
        quitar.clicked.connect(self._quitar_hip)
        botones.addWidget(agregar)
        botones.addWidget(quitar)
        botones.addStretch(1)
        lay.addLayout(botones)

        grupo = QGroupBox("Factores de combinación (CIRSOC 101-2025, 2.3.2)")
        fila = QGridLayout(grupo)
        for i, (clave, etiqueta, defecto) in enumerate(_FACTORES):
            fila.addWidget(QLabel(f"{etiqueta}:"), 0, i * 2)
            edit = self._campo(clave, 80)
            edit.setText(defecto)
            fila.addWidget(edit, 0, i * 2 + 1)
        # Correr o no las comprobaciones de los troncos (Bloque C): destildada, los troncos
        # siguen contando para el peso propio, el dibujo y el cómputo, pero no se verifican.
        verificar = QCheckBox("Verificar troncos (Bloque C)")
        verificar.setChecked(True)
        self._widgets["tronco_verificar"] = verificar
        fila.addWidget(verificar, 1, 0, 1, 6)
        fila.setColumnStretch(6, 1)
        lay.addWidget(grupo)
        return pagina

    def _reconstruir_tabla_hip(self) -> None:
        """Recrea las columnas de la tabla según `_n_columnas`, conservando las filas cargadas
        (rellena con «0» las columnas nuevas)."""
        cols = _cols_hip(self._n_columnas)
        for fila in self._hipotesis:
            for clave in cols[2:]:
                fila.setdefault(clave, "0")
        self._cargando_tabla = True
        try:
            self._tabla.setColumnCount(len(cols))
            self._tabla.setHorizontalHeaderLabels([_etiqueta_hip(c) for c in cols])
            self._tabla.setRowCount(len(self._hipotesis))
            for r, fila in enumerate(self._hipotesis):
                for c, clave in enumerate(cols):
                    item = QTableWidgetItem(str(fila.get(clave, "")))
                    if c >= 2:
                        item.setTextAlignment(Qt.AlignCenter)
                    self._tabla.setItem(r, c, item)
        finally:
            self._cargando_tabla = False

    def _on_item_cambiado(self, item: QTableWidgetItem) -> None:
        if self._cargando_tabla:
            return
        cols = _cols_hip(self._n_columnas)
        if 0 <= item.row() < len(self._hipotesis) and 0 <= item.column() < len(cols):
            self._hipotesis[item.row()][cols[item.column()]] = item.text()

    def _agregar_hip(self) -> None:
        fila = {"tipo": "D", "nombre": f"H{len(self._hipotesis) + 1}"}
        for clave in _cols_hip(self._n_columnas)[2:]:
            fila[clave] = "0"
        self._hipotesis.append(fila)
        self._reconstruir_tabla_hip()

    def _quitar_hip(self) -> None:
        fila = self._tabla.currentRow()
        if 0 <= fila < len(self._hipotesis):
            del self._hipotesis[fila]
            self._reconstruir_tabla_hip()

    # ---- Esquemas y Vista 3D --------------------------------------------
    def _con_boton_calcular(self, contenido: QWidget) -> QWidget:
        pagina = QWidget()
        lay = QVBoxLayout(pagina)
        fila = QHBoxLayout()
        boton = QPushButton("Calcular")
        boton.clicked.connect(self._calcular)
        fila.addWidget(boton)
        fila.addStretch()
        lay.addLayout(fila)
        lay.addWidget(contenido, 1)
        return pagina

    def _actualizar_dibujos(self) -> None:
        rc = self._resultado
        self.esquemas.mostrar(rc)
        self.computos.mostrar(rc)
        azim, elev = self.vista3d.limpiar()
        ax = self.vista3d.ax
        if rc is None:
            ax.set_axis_off()
            ax.text2D(0.5, 0.5, "Apretá «Calcular» para ver el modelo 3D.",
                      transform=ax.transAxes, ha="center", va="center", color="#6b7280")
            self.vista3d.terminar(azim, elev)
            return
        ax.set_axis_on()
        base, columnas = rc.entrada["base"], rc.entrada["columnas"]
        dibujar_base_combinada_3d(
            ax, base.L, base.B, base.h, base.Df, columnas,
            limites_tributarios=limites_tributarios(base, columnas),
            troncos=rc.entrada.get("troncos") or [None] * len(columnas),
            arm=rc.armaduras, recub=base.recubrimiento, cotas=True)
        self.vista3d.terminar(
            azim, elev, f"$L$={base.L:g} × $B$={base.B:g} × $h$={base.h:g} m  —  "
                        f"$D_f$={base.Df:g} m  —  {len(columnas)} columnas")

    # ---- Resultado -------------------------------------------------------
    def _build_resultado(self) -> QWidget:
        pagina = QWidget()
        lay = QVBoxLayout(pagina)
        botones = QHBoxLayout()
        self._boton_calcular = QPushButton("Calcular")
        self._boton_calcular.clicked.connect(self._calcular)
        botones.addWidget(self._boton_calcular)
        # mismo orden y mismo motor que en la zapata y el resto de las herramientas: PDF · Word · texto
        for ext, texto in (("pdf", "Exportar PDF…"), ("docx", "Exportar Word…"), ("txt", "Exportar texto…")):
            boton = QPushButton(texto)
            boton.clicked.connect(lambda _=False, e=ext: self._exportar(e))
            botones.addWidget(boton)
        self._lbl_estado = QLabel("Sin calcular.")
        botones.addWidget(self._lbl_estado, 1)
        lay.addLayout(botones)

        self._texto = QPlainTextEdit()
        self._texto.setReadOnly(True)
        fuente = QFont("Consolas")
        fuente.setStyleHint(QFont.Monospace)
        fuente.setPointSize(9)
        self._texto.setFont(fuente)
        lay.addWidget(self._texto, 1)
        return pagina

    # ==== Datos <-> UI ===================================================
    def _precargar(self, campos: dict) -> None:
        self._extra = {k: v for k, v in campos.items()
                       if k not in self._widgets and k != "n_columnas"
                       and (self._columna_de(k) or 0) <= self._n_columnas}
        for clave, w in self._widgets.items():
            if clave not in campos:
                continue
            valor = campos[clave]
            if isinstance(w, QCheckBox):
                w.setChecked(bool(valor))
            elif isinstance(w, QComboBox):
                idx = w.findText(str(valor))
                if idx >= 0:
                    w.setCurrentIndex(idx)
            else:
                w.setText(str(valor))

    def _leer_campos(self) -> dict:
        campos = dict(self._extra)
        for clave, w in self._widgets.items():
            if isinstance(w, QCheckBox):
                campos[clave] = w.isChecked()
            elif isinstance(w, QComboBox):
                campos[clave] = w.currentText()
            else:
                campos[clave] = w.text()
        campos["n_columnas"] = str(self._n_columnas)
        return campos

    # ==== Cálculo ========================================================
    def _al_dia(self) -> bool:
        """True si lo que se muestra corresponde a los datos cargados."""
        return self._resultado is not None and self._calculado == self.obtener_datos()

    def _al_cambiar_de_pestana(self, indice: int) -> None:
        """Las pestañas de resultados nunca muestran un cálculo viejo: si se tocaron los
        datos, se recalcula al entrar (sin diálogos: el motivo queda escrito en el estado)."""
        if indice >= PRIMERA_PESTANA_DE_RESULTADOS and not self._al_dia():
            motivo = self._recalcular()
            if motivo:
                self._sin_resultado(motivo)

    def _recalcular(self) -> str:
        """Calcula con los datos cargados; devuelve el motivo si no se pudo."""
        datos = self.obtener_datos()
        try:
            rc, _combos = ctrl.calcular_desde_hipotesis_combinada(datos["campos"], datos["hipotesis"])
        except ctrl.EntradaInvalida as exc:
            return f"Datos incompletos: {exc}"
        except Exception as exc:  # noqa: BLE001 -- se informa al usuario
            return f"Error de cálculo: {exc}"
        self._resultado, self._calculado = rc, datos
        self._mostrar_resultado(rc)
        self._actualizar_dibujos()
        return ""

    def _calcular(self) -> bool:
        """Botón «Calcular»: a diferencia del cambio de pestaña, avisa con un diálogo."""
        motivo = self._recalcular()
        if motivo:
            self._sin_resultado(motivo)
            QMessageBox.critical(self, "Base combinada", motivo)
        return not motivo

    def _sin_resultado(self, mensaje: str) -> None:
        self._resultado = self._calculado = None
        self._lbl_estado.setText(mensaje)
        self._lbl_estado.setStyleSheet("")
        self._texto.clear()
        self._actualizar_dibujos()

    def _mostrar_resultado(self, rc) -> None:
        estado = "VERIFICA" if rc.verifica else "NO VERIFICA"
        self._lbl_estado.setText(f"{estado} — {rc.titulo}")
        self._lbl_estado.setStyleSheet(
            f"font-weight: bold; color: {'#15803d' if rc.verifica else '#b91c1c'};")
        self._texto.clear()

        def escribir(texto: str, color: str | None = None, negrita: bool = False) -> None:
            fmt = QTextCharFormat()
            if color:
                fmt.setForeground(Qt.GlobalColor.darkGreen if color == "ok" else Qt.GlobalColor.darkRed)
            if negrita:
                fmt.setFontWeight(QFont.Bold)
            cursor = self._texto.textCursor()
            cursor.movePosition(cursor.MoveOperation.End)
            cursor.insertText(texto, fmt)

        escribir(f"=== {rc.titulo} — {estado} ===\n\n", negrita=True)
        for grupo, titulo in ((rc.verif_servicio, "Bloque A — Servicio (geotécnicas)"),
                              (rc.verif_ultima, "Bloque B — Última (estructurales)")):
            escribir(f"\n--- {titulo} ---\n", negrita=True)
            for v in grupo:
                escribir(v.resumen() + "\n\n", "ok" if v.estado.value == "VERIFICA" else "mal")
        a = rc.armaduras
        escribir("\n--- Armaduras adoptadas ---\n", negrita=True)
        for i, As_y in enumerate(a["As_y"]):
            escribir(f"Transversal columna {i + 1}: As = {As_y:.0f} mm² "
                     f"(franja tributaria {a['trib'][i]:.2f} m); "
                     f"espera columna {i + 1}: {a['espera'][i]:.0f} mm²\n")
        escribir(f"Longitudinal superior: As = {a['As_x_top']:.0f} mm² "
                 f"({a['n_barras_top']} Ø, s={a['separacion_top'] * 1000:.0f} mm)\n"
                 f"Longitudinal inferior: As = {a['As_x_bot']:.0f} mm² "
                 f"({a['n_barras_bot']} Ø, s={a['separacion_bot'] * 1000:.0f} mm)\n")
        self._texto.moveCursor(self._texto.textCursor().MoveOperation.Start)

    # ==== Exportación ====================================================
    def _nombre_archivo(self) -> str:
        return (self._nombre_fundacion or "base_combinada").replace(" ", "_")

    def _meta(self) -> dict:
        return {**self._meta_proyecto, "fundacion": self._nombre_fundacion}

    def _exportar(self, extension: str) -> None:
        """Memoria en PDF, Word o texto, siempre con los datos cargados (recalcula si cambiaron)."""
        if not self._al_dia() and not self._calcular():
            return
        formato, filtro, generar = _FORMATOS[extension]
        ruta, _ = QFileDialog.getSaveFileName(
            self, "Exportar memoria", f"memoria_{self._nombre_archivo()}.{extension}", filtro)
        if not ruta:
            return

        def exito() -> None:
            QMessageBox.information(self, formato, f"Memoria guardada en:\n{ruta}")

        if extension == "docx":
            exportar_docx_con_autoinstall(
                self, lambda: generar(self._resultado, ruta, self._meta()), exito=exito)
            return
        try:
            generar(self._resultado, ruta, self._meta())
        except Exception as exc:  # noqa: BLE001 -- se informa al usuario
            QMessageBox.critical(self, formato, f"No se pudo generar la memoria:\n{exc}")
            return
        exito()
