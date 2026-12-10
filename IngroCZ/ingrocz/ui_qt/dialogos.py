"""Diálogos de IngroCZ: hipótesis de carga, propuesta de catálogo, alta de correa, resumen y cómputo, predefinidos,
perfiles de stock y estudio de correas."""

from __future__ import annotations

import logging

from PySide6.QtCore import Qt
from PySide6.QtGui import QBrush, QColor, QFont
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ..dominio import TipoAccion
from ..estudio_correas import (
    STOCK_POR_DEFECTO_TEXTO,
    FilaEstudio,
    ParametrosEstudio,
    ejecutar_estudio,
    parsear_lista_numeros,
    parsear_lista_perfiles,
)
from ..excel_estudio import escribir_estudio
from ..predefinidos import (
    cargar_predefinido,
    leer_stock_texto,
    listar_predefinidos,
    referencias_de_proyecto,
    guardar_stock_texto,
)
from ..proyecto import NOMBRES_TIPO_CORREA, TIPOS_CORREA, Proyecto
from ..seleccion_catalogo import CandidatoCatalogo, ResultadoSeleccionCatalogo
from .campos import Num, ayuda
from .progreso import DialogoProgreso

logger = logging.getLogger(__name__)

VERDE = QColor("#1E7B1E")
ROJO = QColor("#B00020")
TIPOS_ACCION = [t.value for t in TipoAccion]
ORIGEN_PROYECTO = "Proyecto abierto"


def tabla(columnas: list[str], anchos: list[int] | None = None, alto_min: int = 120) -> QTableWidget:
    """Tabla de solo lectura, con selección por fila."""
    t = QTableWidget(0, len(columnas))
    t.setHorizontalHeaderLabels(columnas)
    t.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
    t.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
    t.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
    t.verticalHeader().setVisible(False)
    t.setAlternatingRowColors(True)
    t.setMinimumHeight(alto_min)
    for i, a in enumerate(anchos or []):
        t.setColumnWidth(i, a)
    t.horizontalHeader().setStretchLastSection(True)
    return t


def agregar_fila(t: QTableWidget, valores, color: QColor | None = None, negrita: bool = False,
                 centrar: tuple[int, ...] = ()) -> int:
    fila = t.rowCount()
    t.insertRow(fila)
    for j, v in enumerate(valores):
        item = QTableWidgetItem(str(v))
        if j in centrar:
            item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
        if color is not None:
            item.setForeground(QBrush(color))
        if negrita:
            f = QFont(item.font())
            f.setBold(True)
            item.setFont(f)
        t.setItem(fila, j, item)
    return fila


def vaciar(t: QTableWidget) -> None:
    t.setRowCount(0)


def _botones(dlg: QDialog, aceptar: str = "Aceptar") -> QDialogButtonBox:
    b = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
    b.button(QDialogButtonBox.StandardButton.Ok).setText(aceptar)
    b.button(QDialogButtonBox.StandardButton.Cancel).setText("Cancelar")
    b.rejected.connect(dlg.reject)
    return b


# ------------------------------------------------------------------------ hipótesis
class DialogoHipotesis(QDialog):
    """Alta/edición de una hipótesis de carga; `resultado` queda en None si se cancela."""

    def __init__(self, parent: QWidget | None, inicial: dict | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Hipótesis de carga")
        self.resultado: dict | None = None
        inicial = inicial or {"tipo": "D", "nombre": "", "valor_ton": 0.0, "es_valor_lineal": False}
        self.tipo = QComboBox()
        self.tipo.addItems(TIPOS_ACCION)
        self.tipo.setCurrentText(inicial["tipo"])
        self.nombre = QLineEdit(inicial["nombre"])
        self.valor = Num(inicial["valor_ton"], "Valor de la hipótesis")
        self.lineal = QCheckBox("Es valor lineal (Ton/m, no Ton/m²)")
        self.lineal.setChecked(bool(inicial["es_valor_lineal"]))
        form = QFormLayout()
        form.addRow("Tipo (D/L/Lr/W/E/S/R/H/F/T)", self.tipo)
        form.addRow("Nombre", self.nombre)
        form.addRow("Valor [Ton/m² o Ton/m]", self.valor)
        form.addRow("", self.lineal)
        col = QVBoxLayout(self)
        col.addLayout(form)
        col.addWidget(ayuda("Signo: + hacia la cubierta, − succión/levantamiento."))
        botones = _botones(self)
        botones.accepted.connect(self._aceptar)
        col.addWidget(botones)

    def _aceptar(self) -> None:
        try:
            valor = float(self.valor.valor())
        except ValueError as exc:
            QMessageBox.critical(self, "Dato inválido", str(exc))
            return
        nombre = self.nombre.text().strip()
        if not nombre:
            QMessageBox.critical(self, "Dato inválido", "El nombre no puede estar vacío.")
            return
        self.resultado = {"tipo": self.tipo.currentText(), "nombre": nombre, "valor_ton": valor,
                          "es_valor_lineal": self.lineal.isChecked()}
        self.accept()


# ------------------------------------------------------------------ propuesta de catálogo
class DialogoPropuestaCatalogo(QDialog):
    """Todos los candidatos del catálogo recorrido (por área/peso), con la propuesta (el más liviano que verifica)
    resaltada; cualquier fila se puede aplicar al perfil actual con doble clic o «Usar este perfil»."""

    def __init__(self, parent: QWidget | None, resultado: ResultadoSeleccionCatalogo, on_elegir) -> None:
        super().__init__(parent)
        self.on_elegir = on_elegir
        self.setWindowTitle(f"Propuesta de sección de catálogo — {resultado.tipo}")
        self.resize(720, 540)
        propuesta = resultado.propuesta
        n_total = len(resultado.candidatos)
        n_verifica = sum(1 for c in resultado.candidatos if c.verifica)
        if propuesta is not None:
            resumen = (f"Propuesta: {propuesta.nombre}  (área {propuesta.area:.2f} cm², "
                       f"ratio {propuesta.reporte.ratio_max_global:.3f})\n"
                       f"{n_verifica} de {n_total} perfiles {resultado.tipo} verifican — se muestra el de MENOR "
                       "área (proxy de peso) entre los que verifican.")
        else:
            resumen = (f"Ningún perfil {resultado.tipo} del catálogo verifica para esta correa ({n_total} "
                       "evaluados) — probá con Z, otro acero, u otra configuración.")
        col = QVBoxLayout(self)
        lab = QLabel(resumen)
        lab.setWordWrap(True)
        col.addWidget(lab)
        self.tabla = tabla(["Perfil", "Área [cm²]", "Peso [kg/m]", "Ratio", "Estado"], [190, 90, 100, 80, 200], 300)
        self.tabla.setSortingEnabled(False)
        self._candidatos: list[CandidatoCatalogo] = []
        fila_propuesta = None
        for c in resultado.candidatos:
            if c.reporte is not None:
                ratio, estado = f"{c.reporte.ratio_max_global:.3f}", "VERIFICA" if c.verifica else "NO VERIFICA"
            else:
                ratio, estado = "—", f"ERROR: {c.error}"
            i = agregar_fila(self.tabla, (c.nombre, f"{c.area:.2f}", f"{c.peso_kg_m:.2f}", ratio, estado),
                             color=VERDE if c.verifica else ROJO, negrita=propuesta is not None and c is propuesta)
            self._candidatos.append(c)
            if propuesta is not None and c is propuesta:
                fila_propuesta = i
        if fila_propuesta is not None:
            self.tabla.selectRow(fila_propuesta)
            self.tabla.scrollToItem(self.tabla.item(fila_propuesta, 0))
        self.tabla.doubleClicked.connect(lambda *_: self._usar())
        col.addWidget(self.tabla, 1)
        fila = QHBoxLayout()
        fila.addStretch()
        usar = QPushButton("Usar este perfil")
        usar.clicked.connect(self._usar)
        cerrar = QPushButton("Cerrar")
        cerrar.clicked.connect(self.reject)
        fila.addWidget(usar)
        fila.addWidget(cerrar)
        col.addLayout(fila)

    def _usar(self) -> None:
        fila = self.tabla.currentRow()
        if fila < 0:
            QMessageBox.information(self, "Elegí un perfil", "Seleccioná una fila de la lista.")
            return
        c = self._candidatos[fila]
        if not c.verifica and QMessageBox.question(
                self, "Perfil que no verifica",
                f"{c.nombre} NO verifica para esta correa. ¿Usarlo igual?") != QMessageBox.StandardButton.Yes:
            return
        self.on_elegir(c)
        self.accept()


# ------------------------------------------------------------------------------ correa
class DialogoCorrea(QDialog):
    """Alta/edición de una correa del proyecto (nombre, tipo, cantidad)."""

    def __init__(self, parent: QWidget | None, inicial: dict | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Correa")
        self.resultado: dict | None = None
        inicial = inicial or {"nombre": "", "tipo_correa": "cubierta", "cantidad": 1}
        self.nombre = QLineEdit(inicial["nombre"])
        self.tipo = QComboBox()
        for clave in TIPOS_CORREA:
            self.tipo.addItem(NOMBRES_TIPO_CORREA[clave], clave)
        self.tipo.setCurrentIndex(max(0, self.tipo.findData(inicial["tipo_correa"])))
        self.cantidad = Num(inicial.get("cantidad", 1), "Cantidad de líneas", entero=True, ancho=80)
        form = QFormLayout()
        form.addRow("Nombre", self.nombre)
        form.addRow("Tipo de correa", self.tipo)
        form.addRow("Cantidad de líneas iguales en la obra", self.cantidad)
        col = QVBoxLayout(self)
        col.addLayout(form)
        botones = _botones(self)
        botones.accepted.connect(self._aceptar)
        col.addWidget(botones)

    def _aceptar(self) -> None:
        nombre = self.nombre.text().strip()
        if not nombre:
            QMessageBox.critical(self, "Dato inválido", "El nombre no puede estar vacío.")
            return
        try:
            cantidad = int(self.cantidad.valor())
            if cantidad < 1:
                raise ValueError
        except ValueError:
            QMessageBox.critical(self, "Dato inválido", "La cantidad tiene que ser un entero ≥ 1.")
            return
        self.resultado = {"nombre": nombre, "tipo_correa": self.tipo.currentData(), "cantidad": cantidad}
        self.accept()


def elegir_predefinido(parent: QWidget | None) -> Proyecto | None:
    """Pide elegir un proyecto predefinido y devuelve una COPIA (proyecto nuevo, sin archivo) o None."""
    nombres = listar_predefinidos()
    if not nombres:
        QMessageBox.information(
            parent, "Proyectos predefinidos",
            "Todavía no hay proyectos predefinidos. Armá un proyecto con las correas de referencia y usá "
            "Herramientas → Guardar como proyecto predefinido.")
        return None
    dlg = QDialog(parent)
    dlg.setWindowTitle("Nuevo desde proyecto predefinido")
    combo = QComboBox()
    combo.addItems(nombres)
    combo.setMinimumWidth(360)
    col = QVBoxLayout(dlg)
    col.addWidget(QLabel("Proyecto predefinido:"))
    col.addWidget(combo)
    botones = _botones(dlg)
    botones.accepted.connect(dlg.accept)
    col.addWidget(botones)
    if dlg.exec() != QDialog.DialogCode.Accepted:
        return None
    return Proyecto.desde_dict(cargar_predefinido(combo.currentText()).a_dict())


# ------------------------------------------------------------------------------ resumen
class DialogoResumen(QDialog):
    """Resumen del proyecto: una fila por correa (sección, verifica, ratio y gobernante, cómputo de acero por línea y
    total) y los totales — ver `resumen_proyecto.py`. Exporta a Excel."""

    def __init__(self, parent: QWidget | None, nombre_proyecto: str, filas) -> None:
        from ..resumen_proyecto import COLUMNAS_RESUMEN, formato_kg, totales, valores_fila
        super().__init__(parent)
        self.setWindowTitle(f"Resumen y cómputo — {nombre_proyecto}")
        self.resize(1180, 480)
        self.nombre_proyecto, self.filas = nombre_proyecto, filas
        self.tabla = tabla([t for t, _ in COLUMNAS_RESUMEN], [int(a * 7) for _, a in COLUMNAS_RESUMEN], 260)
        for f in filas:
            agregar_fila(self.tabla, ["—" if v is None else v for v in valores_fila(f)],
                         color=VERDE if f.verifica else ROJO)
        t = totales(filas)
        n_no = sum(1 for f in filas if f.verifica is not True)
        pie = QLabel(f"Perfiles: {formato_kg(t['perfiles_kg'])} kg   ·   Tillas: {formato_kg(t['tillas_kg'])} kg   ·   "
                     f"TOTAL: {formato_kg(t['total_kg'])} kg")
        pie.setStyleSheet("font-weight: 600;")
        col = QVBoxLayout(self)
        col.addWidget(self.tabla, 1)
        col.addWidget(pie)
        if n_no:
            aviso = QLabel(f"⚠ {n_no} correa(s) no verifican o no se pudieron calcular")
            aviso.setStyleSheet("color: #B00020;")
            col.addWidget(aviso)
        fila = QHBoxLayout()
        fila.addStretch()
        excel = QPushButton("Exportar a Excel…")
        excel.clicked.connect(self._exportar)
        cerrar = QPushButton("Cerrar")
        cerrar.clicked.connect(self.accept)
        fila.addWidget(excel)
        fila.addWidget(cerrar)
        col.addLayout(fila)

    def _exportar(self) -> None:
        from ..resumen_proyecto import escribir_resumen_excel
        ruta, _ = QFileDialog.getSaveFileName(self, "Exportar resumen", f"Cómputo de correas - {self.nombre_proyecto}.xlsx",
                                              "Excel (*.xlsx)")
        if not ruta:
            return
        try:
            escribir_resumen_excel(ruta, self.nombre_proyecto, self.filas)
        except Exception as exc:  # noqa: BLE001 -- borde de la interfaz: se informa y se loguea
            logger.exception("Error en la interfaz")
            QMessageBox.critical(self, "Error al exportar", str(exc))
            return
        QMessageBox.information(self, "Resumen exportado", f"Excel generado en:\n{ruta}")


# ------------------------------------------------------------------------------ estudio
def _texto_stock() -> str:
    return leer_stock_texto() or STOCK_POR_DEFECTO_TEXTO


class DialogoStock(QDialog):
    """Lista de perfiles de stock del estudio (una designación por línea); se valida antes de guardar."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Perfiles de stock del estudio")
        self.resize(440, 540)
        col = QVBoxLayout(self)
        col.addWidget(ayuda("Una designación por línea: C h×b×c×t o Z h×b1×b2×c×t [mm]. Las líneas que empiezan "
                            "con # se ignoran.", 410))
        self.texto = QPlainTextEdit(_texto_stock())
        col.addWidget(self.texto, 1)
        fila = QHBoxLayout()
        restaurar = QPushButton("Restaurar lista original")
        restaurar.clicked.connect(lambda: self.texto.setPlainText(STOCK_POR_DEFECTO_TEXTO))
        guardar = QPushButton("Guardar")
        guardar.clicked.connect(self._guardar)
        cancelar = QPushButton("Cancelar")
        cancelar.clicked.connect(self.reject)
        fila.addWidget(restaurar)
        fila.addStretch()
        fila.addWidget(guardar)
        fila.addWidget(cancelar)
        col.addLayout(fila)

    def _guardar(self) -> None:
        texto = self.texto.toPlainText()
        try:
            perfiles = parsear_lista_perfiles(texto)
            if not perfiles:
                raise ValueError("La lista está vacía.")
        except ValueError as exc:
            QMessageBox.critical(self, "Lista inválida", str(exc))
            return
        guardar_stock_texto(texto)
        QMessageBox.information(self, "Perfiles de stock", f"Lista guardada ({len(perfiles)} perfiles).")
        self.accept()


class DialogoEstudio(QDialog):
    """Parámetros del estudio, ejecución en segundo plano, tabla de resultados y exportación a Excel."""

    def __init__(self, parent: QWidget | None, proyecto: Proyecto) -> None:
        super().__init__(parent)
        self.proyecto = proyecto
        self.setWindowTitle("Estudio de correas — solución más liviana por m²")
        self.resize(1040, 660)
        self._filas: list[FilaEstudio] = []
        self._parametros: ParametrosEstudio | None = None
        self._referencias: list[dict] = []
        self._titulo = ""
        d = ParametrosEstudio(stock=[])

        self.origen = QComboBox()
        self.origen.addItems([ORIGEN_PROYECTO] + listar_predefinidos())
        self.luces = QLineEdit(" ".join(f"{v:g}" for v in d.luces_m))
        self.seps = QLineEdit(" ".join(f"{v:g}" for v in d.separaciones_m))
        self.chk_c = QCheckBox("C (simplemente apoyada)")
        self.chk_c.setChecked("C" in d.tipos)
        self.chk_z = QCheckBox("Z (continua con empalme)")
        self.chk_z.setChecked("Z" in d.tipos)
        self.max_tillas = QSpinBox()
        self.max_tillas.setRange(0, 12)
        self.max_tillas.setValue(d.max_tillas)
        form = QFormLayout()
        form.addRow("Cargas de:", self.origen)
        form.addRow("Luces entre pórticos [m]:", self.luces)
        form.addRow("Separaciones entre correas [m]:", self.seps)
        tipos = QHBoxLayout()
        tipos.addWidget(self.chk_c)
        tipos.addWidget(self.chk_z)
        tipos.addStretch()
        form.addRow("Tipos:", tipos)
        form.addRow("Máximo de tillas por luz:", self.max_tillas)

        stock = QPushButton("Perfiles de stock…")
        stock.clicked.connect(lambda: DialogoStock(self).exec())
        self.btn_ejecutar = QPushButton("Ejecutar estudio")
        self.btn_ejecutar.setObjectName("primaryButton")
        self.btn_ejecutar.clicked.connect(self._ejecutar)
        self.btn_excel = QPushButton("Exportar a Excel…")
        self.btn_excel.setEnabled(False)
        self.btn_excel.clicked.connect(self._exportar)
        botones = QHBoxLayout()
        botones.addWidget(stock)
        botones.addWidget(self.btn_ejecutar)
        botones.addWidget(self.btn_excel)
        botones.addStretch()

        self.tabla = tabla(["Ubicación", "Tipo", "Luz [m]", "Sep. [m]", "Sección adoptada", "Tillas",
                            "Total [kg/m²]", "Ratio", "Verificación gobernante / observaciones"],
                           [120, 50, 70, 70, 190, 55, 100, 70, 320], 300)
        self.estado = QLabel("Elegí los parámetros y presioná Ejecutar estudio.")
        self.estado.setStyleSheet("color: #64738a;")
        col = QVBoxLayout(self)
        col.addWidget(ayuda("Se usa una correa de referencia por ubicación: la primera de cada tipo.", 700))
        col.addLayout(form)
        col.addLayout(botones)
        col.addWidget(self.tabla, 1)
        col.addWidget(self.estado)

    def _leer_parametros(self) -> tuple[ParametrosEstudio, list[dict], str]:
        tipos = [t for t, c in (("C", self.chk_c), ("Z", self.chk_z)) if c.isChecked()]
        if not tipos:
            raise ValueError("Elegí al menos un tipo de perfil (C y/o Z).")
        stock = parsear_lista_perfiles(_texto_stock())
        if not any(s.tipo in tipos for s in stock):
            raise ValueError("La lista de perfiles de stock no tiene perfiles del tipo elegido.")
        p = ParametrosEstudio(
            luces_m=parsear_lista_numeros(self.luces.text()), separaciones_m=parsear_lista_numeros(self.seps.text()),
            tipos=tipos, stock=stock, max_tillas=self.max_tillas.value())
        origen = self.origen.currentText()
        if origen == ORIGEN_PROYECTO:
            refs, titulo = referencias_de_proyecto(self.proyecto), self.proyecto.nombre_proyecto
        else:
            refs, titulo = referencias_de_proyecto(cargar_predefinido(origen)), origen
        if not refs:
            raise ValueError("El proyecto elegido no tiene correas: agregá al menos una (sus cargas son la base "
                             "del estudio).")
        return p, refs, titulo

    def _ejecutar(self) -> None:
        try:
            p, refs, titulo = self._leer_parametros()
        except (ValueError, KeyError) as exc:
            QMessageBox.critical(self, "Parámetros inválidos", str(exc))
            return
        por_ubicacion = {r["ubicacion"]: r["caso"] for r in refs}

        def al_terminar(filas):
            self._filas, self._parametros, self._referencias, self._titulo = filas, p, refs, titulo
            self._mostrar(filas)
            self.btn_excel.setEnabled(True)

        def al_fallar(exc):
            QMessageBox.critical(self, "Error en el estudio", str(exc))
            self.estado.setText(f"Error: {exc}")

        self.estado.setText("Calculando…")
        self._progreso = DialogoProgreso(
            self, "Estudio de correas", lambda progreso: ejecutar_estudio(por_ubicacion, p, progreso),
            al_terminar, al_fallar, al_cancelar=lambda: self.estado.setText("Estudio cancelado."))

    def _mostrar(self, filas: list[FilaEstudio]) -> None:
        vaciar(self.tabla)
        # La opción más liviana de cada (ubicación, luz) entre C y Z, en negrita.
        mejor: dict[tuple, FilaEstudio] = {}
        for f in filas:
            if f.tiene_solucion:
                clave = (f.ubicacion, f.luz_m)
                if clave not in mejor or f.total_kg_m2 < mejor[clave].total_kg_m2:
                    mejor[clave] = f
        for f in filas:
            if f.tiene_solucion:
                agregar_fila(self.tabla, (f.ubicacion, f.tipo, f"{f.luz_m:g}", f"{f.separacion_m:g}", f.perfil.nombre,
                                          f.n_tillas, f"{f.total_kg_m2:.2f}", f"{f.ratio:.3f}", f.gobernante),
                             negrita=mejor.get((f.ubicacion, f.luz_m)) is f)
            else:
                agregar_fila(self.tabla, (f.ubicacion, f.tipo, f"{f.luz_m:g}", f"{f.separacion_m:g}", "—", "—", "—", "—",
                                          f.observaciones), color=ROJO)
        n_sin = sum(1 for f in filas if not f.tiene_solucion)
        self.estado.setText(f"{len(filas)} casos — {len(filas) - n_sin} con solución"
                            + (f", {n_sin} sin perfil que verifique" if n_sin else "")
                            + ". En negrita: la opción más liviana de cada ubicación y luz.")

    def _exportar(self) -> None:
        if not self._filas or self._parametros is None:
            return
        ruta, _ = QFileDialog.getSaveFileName(self, "Exportar estudio", f"Estudio de correas - {self._titulo}.xlsx",
                                              "Excel (*.xlsx)")
        if not ruta:
            return
        try:
            escribir_estudio(ruta, self._filas, self._parametros, self._referencias, self._titulo)
        except Exception as exc:  # noqa: BLE001 -- borde de la interfaz: se informa y se loguea
            logger.exception("Error exportando el estudio")
            QMessageBox.critical(self, "Error al exportar", str(exc))
            return
        self.estado.setText(f"Estudio exportado: {ruta}")
        QMessageBox.information(self, "Estudio exportado", f"Excel generado en:\n{ruta}")
