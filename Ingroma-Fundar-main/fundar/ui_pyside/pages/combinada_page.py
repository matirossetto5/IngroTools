"""Panel de una BASE COMBINADA (N columnas alineadas), PySide6.

Migración de `fundar/ui/app_combinada.py::FundarAppCombinada`: mismas tres pestañas
(Geometría y datos, Cargas, Resultado), misma convención de campos (`controlador`:
sufijos `_1.._N` por columna) y mismo cálculo (`calcular_desde_hipotesis_combinada`).
A diferencia de la zapata aislada no hay recálculo automático: se calcula con el botón,
como en la Tkinter. Implementa la interfaz común de los paneles de fundación
(`obtener_datos`, `cargar_datos`, `set_meta_proyecto`)."""

from __future__ import annotations

from html import escape

from PySide6.QtCore import Qt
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
    QPushButton,
    QScrollArea,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from ...reporte.memoria import memoria_docx_combinada, memoria_pdf_combinada
from ...ui import controlador as ctrl
from ..dialogos import exportar_docx_con_autoinstall

N_COLUMNAS_MIN = ctrl.MIN_COLUMNAS
N_COLUMNAS_MAX = 8

CAMPOS_BASE = [
    ("L", "L (largo, eje x) [m]"), ("B", "B (ancho, eje y) [m]"),
    ("h", "h (canto) [m]"), ("Df", "Df (profundidad) [m]"),
    ("recub", "Recubrimiento [m]"),
]
CAMPOS_MATERIALES = [
    ("fc", "f'c [kg/cm²]"), ("fy", "fy [kg/cm²]"),
    ("db", "Ø barra flexión [m]"), ("d_agg", "Tamaño máx. agregado [m]"),
]
CAMPOS_SUELO = [
    ("gamma_suelo", "γ suelo [t/m³]"), ("q_adm", "q_adm [t/m²] (modo directo)"),
    ("cohesion", "Cohesión c [t/m²] (modo cálculo)"), ("phi", "φ [°] (modo cálculo)"),
    ("delta", "δ fricción base-suelo [°]"),
]
CAMPOS_COLUMNA = [
    ("bx", "bx [m]"), ("by", "by [m]"), ("pos_x", "pos_x [m]"), ("pos_y", "pos_y [m]"),
]
CAMPOS_TRONCO = [
    ("tronco_h", "h tronco sobre NTN [m]"),
    ("tronco_n_esquina", "n barras esquina"), ("tronco_n_cara_x", "n barras cara X (c/u)"),
    ("tronco_n_cara_y", "n barras cara Y (c/u)"),
    ("tronco_de_esq", "d_b esquina [m]"), ("tronco_de_cx", "d_b cara X [m]"),
    ("tronco_de_cy", "d_b cara Y [m]"),
    ("tronco_de", "d_b estribos [m]"),
    ("tronco_se", "sep. estribos [cm]"), ("tronco_recub", "recubrimiento [m]"),
    ("tronco_patilla", "long. patilla [cm]"),
]
TIPOS_COLUMNA = ["interior", "borde", "esquina"]
TIPOS_ACCION = ["D", "L", "Lr", "W", "E", "S", "R", "H", "F", "T"]
COLS_HIP_COLUMNA = ["Rx", "Ry", "Rz", "Mx", "My"]
FACTORES = (("f1", "f1", "0.5"), ("f2", "f2", "0.2"), ("factor_viento", "Factor viento", "1.6"))

OK_COLOR, MAL_COLOR, MUTED = "#15803d", "#b91c1c", "#6b7280"


def cols_hip(n_columnas: int) -> list[str]:
    cols = ["tipo", "nombre"]
    for i in range(1, n_columnas + 1):
        cols += [f"{c}_{i}" for c in COLS_HIP_COLUMNA]
    return cols


def etq_hip(clave: str) -> str:
    if clave in ("tipo", "nombre"):
        return clave.capitalize()
    base, _, i = clave.rpartition("_")
    return f"{base} col.{i}"


def _como_bool(valor) -> bool:
    if isinstance(valor, str):
        return valor.strip().lower() in ("1", "true", "si", "sí", "yes")
    return bool(valor)


class PanelCombinada(QWidget):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._nombre_fundacion = "Fundación"
        self._meta_proyecto: dict = {}
        self._edits: dict[str, QLineEdit] = {}
        self._combos: dict[str, QComboBox] = {}
        self._checks: dict[str, QCheckBox] = {}
        self._hipotesis: list[dict] = []
        self._resultado = None
        self._n_columnas = N_COLUMNAS_MIN
        self._poblando = False

        self.tabs = QTabWidget()
        self.tabs.addTab(self._build_datos(), "Geometría y datos")
        self.tabs.addTab(self._build_cargas(), "Cargas")
        self.tabs.addTab(self._build_resultado(), "Resultado")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.tabs)

        self._reconstruir_bloques_columnas()
        self.cargar_datos(ctrl.campos_por_defecto_combinada(self._n_columnas),
                          ctrl.hipotesis_por_defecto_combinada(self._n_columnas))

    # ----------------------------------------------- interfaz común de paneles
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
        if n != self._n_columnas:
            self._n_columnas = n
            self._spin_n.blockSignals(True)
            self._spin_n.setValue(n)
            self._spin_n.blockSignals(False)
            self._reconstruir_bloques_columnas()
        self._precargar(campos)
        self._hipotesis = [dict(h) for h in (
            hipotesis or ctrl.hipotesis_por_defecto_combinada(self._n_columnas))]
        self._reconstruir_tabla_hip()
        self._resultado = None
        self._lbl_estado.setText("Sin calcular.")
        self._lbl_estado.setStyleSheet(f"color: {MUTED};")
        self.texto.clear()

    # -------------------------------------------------------- Geometría y datos
    def _grupo_campos(self, titulo: str, campos, sufijo: str = "") -> QGroupBox:
        caja = QGroupBox(titulo)
        grilla = QGridLayout(caja)
        for i, (clave, etiqueta) in enumerate(campos):
            grilla.addWidget(QLabel(etiqueta + ":"), i // 2, (i % 2) * 2)
            edit = QLineEdit()
            edit.setMaximumWidth(130)
            self._edits[clave + sufijo] = edit
            grilla.addWidget(edit, i // 2, (i % 2) * 2 + 1)
        return caja

    def _build_datos(self) -> QWidget:
        cuerpo = QWidget()
        self._layout_datos = QVBoxLayout(cuerpo)
        self._layout_datos.addWidget(self._grupo_campos(
            "Base (rectangular, une las columnas)", CAMPOS_BASE))

        caja_n = QGroupBox("Cantidad de columnas")
        fila = QHBoxLayout(caja_n)
        fila.addWidget(QLabel("N columnas:"))
        self._spin_n = QSpinBox()
        self._spin_n.setRange(N_COLUMNAS_MIN, N_COLUMNAS_MAX)
        self._spin_n.setValue(self._n_columnas)
        fila.addWidget(self._spin_n)
        aplicar = QPushButton("Aplicar")
        aplicar.clicked.connect(self._aplicar_n_columnas)
        fila.addWidget(aplicar)
        nota = QLabel("Cambia la cantidad de bloques de columna y de columnas en la grilla "
                      "de hipótesis (conserva los datos cargados).")
        nota.setWordWrap(True)
        nota.setStyleSheet(f"color: {MUTED};")
        fila.addWidget(nota, 1)
        self._layout_datos.addWidget(caja_n)

        self._marco_columnas = QWidget()
        self._layout_columnas = QVBoxLayout(self._marco_columnas)
        self._layout_columnas.setContentsMargins(0, 0, 0, 0)
        self._layout_datos.addWidget(self._marco_columnas)

        self._layout_datos.addWidget(self._grupo_campos("Materiales", CAMPOS_MATERIALES))
        self._layout_datos.addWidget(self._grupo_campos("Suelo", CAMPOS_SUELO))
        self._layout_datos.addStretch()

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(cuerpo)
        return scroll

    def _reconstruir_bloques_columnas(self) -> None:
        """(Re)crea los N bloques «Columna i» (datos + tipo + tronco) conservando los
        valores ya cargados de las columnas que siguen existiendo. Los widgets de las
        columnas que sobran se descartan, así que achicar y volver a agrandar N no
        resucita datos de una columna ya borrada."""
        previos = self._leer_campos() if self._edits else {}
        sobran = [k for k in self._edits if self._sufijo_columna(k) is not None]
        for registro in (self._edits, self._combos, self._checks):
            for clave in [k for k in registro if self._sufijo_columna(k) is not None]:
                del registro[clave]
        del sobran
        while self._layout_columnas.count():
            item = self._layout_columnas.takeAt(0)
            if item.widget() is not None:
                item.widget().deleteLater()

        for i in range(1, self._n_columnas + 1):
            sufijo = f"_{i}"
            caja = QGroupBox(f"Columna {i}")
            interior = QVBoxLayout(caja)
            interior.addWidget(self._grupo_campos("", CAMPOS_COLUMNA, sufijo))
            fila_tipo = QHBoxLayout()
            fila_tipo.addWidget(QLabel("Tipo (punzonado):"))
            combo = QComboBox()
            combo.addItems(TIPOS_COLUMNA)
            self._combos["tipo_columna" + sufijo] = combo
            fila_tipo.addWidget(combo)
            fila_tipo.addStretch()
            interior.addLayout(fila_tipo)
            self._layout_columnas.addWidget(caja)

            tronco = self._grupo_campos(f"Tronco de columna {i}", CAMPOS_TRONCO, sufijo)
            # Opcional: sin «h tronco» no se computa el Tronco (controlador).
            # El gancho en la espera y el peso propio del tronco suman al levantamiento (B.9).
            grilla = tronco.layout()
            fila_gancho = (len(CAMPOS_TRONCO) + 1) // 2
            grilla.addWidget(QLabel("Gancho en espera (25.4.3):"), fila_gancho, 0)
            gancho = QCheckBox()
            self._checks["tronco_gancho" + sufijo] = gancho
            grilla.addWidget(gancho, fila_gancho, 1)
            self._layout_columnas.addWidget(tronco)
        if previos:
            self._precargar(previos)

    @staticmethod
    def _sufijo_columna(clave: str) -> int | None:
        base, _, sufijo = clave.rpartition("_")
        columnas = {c for c, _ in CAMPOS_COLUMNA} | {"tipo_columna", "tronco_gancho"} | {
            c for c, _ in CAMPOS_TRONCO}
        return int(sufijo) if base in columnas and sufijo.isdigit() else None

    def _aplicar_n_columnas(self) -> None:
        n = self._spin_n.value()
        if n == self._n_columnas:
            return
        n_anterior = self._n_columnas
        previos = self._leer_campos()
        self._n_columnas = n
        self._reconstruir_bloques_columnas()
        # Columnas nuevas: se reparten dentro de la L YA cargada (no se toca la
        # geometría existente; el usuario ajusta bx/pos_x después).
        if n > n_anterior:
            try:
                L_actual = float((previos.get("L") or "0").replace(",", "."))
            except ValueError:
                L_actual = 0.0
            if L_actual <= 0:
                L_actual = 2.4 * n
            paso = L_actual / (n + 1)
            for i in range(n_anterior + 1, n + 1):
                pos_x = -L_actual / 2.0 + paso * i
                for clave, valor in (("bx", "0.4"), ("by", "0.4"),
                                     ("pos_x", f"{pos_x:g}"), ("pos_y", "0")):
                    edit = self._edits.get(f"{clave}_{i}")
                    if edit is not None and not edit.text():
                        edit.setText(valor)
                if self._edits.get(f"tronco_se_{i}") is not None and not self._edits[f"tronco_se_{i}"].text():
                    self._edits[f"tronco_se_{i}"].setText("15")
        self._reconstruir_tabla_hip()

    # ------------------------------------------------------------------ Cargas
    def _build_cargas(self) -> QWidget:
        pagina = QWidget()
        layout = QVBoxLayout(pagina)
        nota = QLabel("Hipótesis de carga (Ton, Ton·m; Rz(−)=compresión). "
                      "Se cargan las de cada columna en la misma fila.")
        nota.setWordWrap(True)
        nota.setStyleSheet(f"color: {MUTED};")
        layout.addWidget(nota)

        self.tabla = QTableWidget()
        self.tabla.setSelectionBehavior(QTableWidget.SelectRows)
        self.tabla.itemChanged.connect(self._item_cambiado)
        layout.addWidget(self.tabla, 1)

        botones = QHBoxLayout()
        agregar = QPushButton("+ Agregar hipótesis")
        agregar.clicked.connect(self._agregar_hip)
        quitar = QPushButton("Quitar seleccionada")
        quitar.clicked.connect(self._quitar_hip)
        botones.addWidget(agregar)
        botones.addWidget(quitar)
        botones.addStretch()
        layout.addLayout(botones)

        caja = QGroupBox("Factores de combinación (A.4.3)")
        fila = QGridLayout(caja)
        for i, (clave, etiqueta, defecto) in enumerate(FACTORES):
            fila.addWidget(QLabel(f"{etiqueta}:"), 0, i * 2)
            edit = QLineEdit(defecto)
            edit.setMaximumWidth(80)
            self._edits[clave] = edit
            fila.addWidget(edit, 0, i * 2 + 1)
        # Elección global: correr o no las comprobaciones de los troncos (Bloque C).
        # Destildada, los troncos siguen contando para el peso propio (vuelco y
        # levantamiento B.9), el dibujo y el cómputo, pero no se verifican.
        verificar = QCheckBox("Verificar troncos (Bloque C)")
        verificar.setChecked(True)
        self._checks["tronco_verificar"] = verificar
        fila.addWidget(verificar, 1, 0, 1, 6)
        layout.addWidget(caja)
        return pagina

    def _reconstruir_tabla_hip(self) -> None:
        """Recrea las columnas de la grilla según N, conservando las filas cargadas
        (rellena con «0» las claves de las columnas nuevas)."""
        cols = cols_hip(self._n_columnas)
        for fila in self._hipotesis:
            for clave in cols[2:]:
                fila.setdefault(clave, "0")
        self._refrescar_tabla()

    def _refrescar_tabla(self) -> None:
        cols = cols_hip(self._n_columnas)
        self._poblando = True
        try:
            self.tabla.clear()
            self.tabla.setColumnCount(len(cols))
            self.tabla.setHorizontalHeaderLabels([etq_hip(c) for c in cols])
            self.tabla.setRowCount(len(self._hipotesis))
            for r, fila in enumerate(self._hipotesis):
                for c, clave in enumerate(cols):
                    if clave == "tipo":
                        combo = QComboBox()
                        combo.addItems(TIPOS_ACCION)
                        if fila.get("tipo") not in TIPOS_ACCION:
                            combo.addItem(str(fila.get("tipo", "")))
                        combo.setCurrentText(str(fila.get("tipo", "D")))
                        combo.currentTextChanged.connect(
                            lambda texto, f=fila: f.__setitem__("tipo", texto))
                        self.tabla.setCellWidget(r, c, combo)
                    else:
                        item = QTableWidgetItem(str(fila.get(clave, "")))
                        if clave != "nombre":
                            item.setTextAlignment(Qt.AlignCenter)
                        self.tabla.setItem(r, c, item)
            self.tabla.resizeColumnsToContents()
        finally:
            self._poblando = False

    def _item_cambiado(self, item: QTableWidgetItem) -> None:
        if self._poblando:
            return
        cols = cols_hip(self._n_columnas)
        self._hipotesis[item.row()][cols[item.column()]] = item.text()

    def _agregar_hip(self) -> None:
        fila = {"tipo": "D", "nombre": f"H{len(self._hipotesis) + 1}"}
        for clave in cols_hip(self._n_columnas)[2:]:
            fila[clave] = "0"
        self._hipotesis.append(fila)
        self._refrescar_tabla()

    def _quitar_hip(self) -> None:
        fila = self.tabla.currentRow()
        if 0 <= fila < len(self._hipotesis):
            del self._hipotesis[fila]
            self._refrescar_tabla()

    # ---------------------------------------------------------------- Resultado
    def _build_resultado(self) -> QWidget:
        pagina = QWidget()
        layout = QVBoxLayout(pagina)
        botones = QHBoxLayout()
        self.boton_calcular = QPushButton("Calcular")
        self.boton_calcular.clicked.connect(self.calcular)
        self.boton_texto = QPushButton("Exportar memoria (texto)…")
        self.boton_texto.clicked.connect(self._exportar_texto)
        self.boton_pdf = QPushButton("Exportar informe (PDF)…")
        self.boton_pdf.clicked.connect(self._exportar_pdf)
        self.boton_word = QPushButton("Exportar informe (Word)…")
        self.boton_word.clicked.connect(self._exportar_docx)
        for b in (self.boton_calcular, self.boton_texto, self.boton_pdf, self.boton_word):
            botones.addWidget(b)
        self._lbl_estado = QLabel("Sin calcular.")
        botones.addWidget(self._lbl_estado, 1)
        layout.addLayout(botones)
        self.texto = QTextBrowser()
        self.texto.setStyleSheet("font-family: Consolas, monospace; font-size: 9pt;")
        layout.addWidget(self.texto, 1)
        return pagina

    # ------------------------------------------------------------- datos <-> UI
    def _precargar(self, campos: dict) -> None:
        for clave, edit in self._edits.items():
            if clave in campos:
                edit.setText(str(campos[clave]))
        for clave, combo in self._combos.items():
            if clave in campos and str(campos[clave]) in TIPOS_COLUMNA:
                combo.setCurrentText(str(campos[clave]))
        for clave, check in self._checks.items():
            if clave in campos:
                check.setChecked(_como_bool(campos[clave]))

    def _leer_campos(self) -> dict:
        campos: dict = {clave: edit.text() for clave, edit in self._edits.items()}
        campos.update({clave: combo.currentText() for clave, combo in self._combos.items()})
        campos.update({clave: check.isChecked() for clave, check in self._checks.items()})
        campos["n_columnas"] = str(self._n_columnas)
        return campos

    # ------------------------------------------------------------------ cálculo
    def calcular(self, avisar: bool = True) -> bool:
        """Calcula y muestra el resultado. Devuelve True si hay un resultado válido."""
        try:
            rc, _combos = ctrl.calcular_desde_hipotesis_combinada(
                self._leer_campos(), self._hipotesis)
        except ctrl.EntradaInvalida as exc:
            self._resultado = None
            self._lbl_estado.setText("Datos incompletos.")
            self._lbl_estado.setStyleSheet(f"color: {MUTED};")
            if avisar:
                QMessageBox.warning(self, "Datos incompletos", str(exc))
            return False
        except Exception as exc:  # noqa: BLE001 -- se informa al usuario
            self._resultado = None
            self._lbl_estado.setText("Error de cálculo.")
            self._lbl_estado.setStyleSheet(f"color: {MAL_COLOR};")
            if avisar:
                QMessageBox.critical(self, "Error de cálculo", str(exc))
            return False
        self._resultado = rc
        self._mostrar_resultado(rc)
        return True

    def _mostrar_resultado(self, rc) -> None:
        estado = "VERIFICA" if rc.verifica else "NO VERIFICA"
        self._lbl_estado.setText(f"{estado} — {rc.titulo}")
        self._lbl_estado.setStyleSheet(
            f"font-weight: bold; color: {OK_COLOR if rc.verifica else MAL_COLOR};")
        partes = [f"<h3>{escape(rc.titulo)} — {estado}</h3>"]
        for grupo, titulo in ((rc.verif_servicio, "Bloque A — Servicio (geotécnicas)"),
                              (rc.verif_ultima, "Bloque B — Última (estructurales)")):
            partes.append(f"<h4>{titulo}</h4>")
            for v in grupo:
                color = OK_COLOR if v.estado.value == "VERIFICA" else MAL_COLOR
                partes.append(f"<pre style='color:{color}'>{escape(v.resumen())}</pre>")
        a = rc.armaduras
        partes.append("<h4>Armaduras adoptadas</h4><pre>")
        for i, As_y in enumerate(a["As_y"]):
            partes.append(
                f"Transversal columna {i + 1}: As = {As_y:.0f} mm² "
                f"(franja tributaria {a['trib'][i]:.2f} m); "
                f"espera columna {i + 1}: {a['espera'][i]:.0f} mm²")
        partes.append(
            f"Longitudinal superior (hogging): As = {a['As_x_top']:.0f} mm² "
            f"({a['n_barras_top']} Ø, s={a['separacion_top'] * 1000:.0f} mm)\n"
            f"Longitudinal inferior (sagging): As = {a['As_x_bot']:.0f} mm² "
            f"({a['n_barras_bot']} Ø, s={a['separacion_bot'] * 1000:.0f} mm)</pre>")
        self.texto.setHtml("".join(partes))

    # ------------------------------------------------------------------ exportar
    def _sin_resultado(self, titulo: str) -> bool:
        if self._resultado is None:
            QMessageBox.information(self, titulo, "Calculá primero la base combinada.")
            return True
        return False

    def _nombre_base(self) -> str:
        return (self._nombre_fundacion or "base_combinada").replace(" ", "_")

    def _meta(self) -> dict:
        return {**self._meta_proyecto, "fundacion": self._nombre_fundacion}

    def texto_memoria(self) -> str:
        rc = self._resultado
        lineas = [f"=== {rc.titulo} — {'VERIFICA' if rc.verifica else 'NO VERIFICA'} ===", ""]
        for v in rc.verificaciones:
            lineas += [v.resumen(), ""]
        return "\n".join(lineas)

    def _exportar_texto(self) -> None:
        if self._sin_resultado("Memoria"):
            return
        ruta, _ = QFileDialog.getSaveFileName(
            self, "Exportar memoria", f"memoria_{self._nombre_base()}.txt", "Texto (*.txt)")
        if not ruta:
            return
        try:
            with open(ruta, "w", encoding="utf-8") as f:
                f.write(self.texto_memoria())
        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(self, "Memoria", f"No se pudo guardar:\n{exc}")
            return
        QMessageBox.information(self, "Memoria", f"Memoria guardada en:\n{ruta}")

    def _exportar_pdf(self) -> None:
        if self._sin_resultado("Informe"):
            return
        ruta, _ = QFileDialog.getSaveFileName(
            self, "Exportar informe", f"memoria_{self._nombre_base()}.pdf", "PDF (*.pdf)")
        if not ruta:
            return
        try:
            memoria_pdf_combinada(self._resultado, ruta, self._meta())
        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(self, "PDF", f"No se pudo generar el PDF:\n{exc}")
            return
        QMessageBox.information(self, "PDF", f"Memoria guardada en:\n{ruta}")

    def _exportar_docx(self) -> None:
        if self._sin_resultado("Informe"):
            return
        ruta, _ = QFileDialog.getSaveFileName(
            self, "Exportar informe", f"memoria_{self._nombre_base()}.docx", "Word (*.docx)")
        if not ruta:
            return
        exportar_docx_con_autoinstall(
            self, lambda: memoria_docx_combinada(self._resultado, ruta, self._meta()),
            exito=lambda: QMessageBox.information(self, "Word", f"Memoria guardada en:\n{ruta}"))
