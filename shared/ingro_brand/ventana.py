"""Piezas de ventana comunes a todas las herramientas INGROMA (PySide6).

  - `barra_marca`        franja superior con el isologo y el nombre de la herramienta
  - `IdentificacionBar`  Obra / Comitente / Ubicación / Profesional / Revisión, igual en todas; se recuerda
                         entre sesiones y entre herramientas (QSettings «INGROMA/proyecto»)
  - `PanelExportar`      botones «PDF · Word · Texto» de la memoria, iguales en todas
  - `exportar_memoria`   diálogo de guardado + aviso, único para todos los formatos
  - `VisorMemoria`       visor en pantalla de una `Memoria` (mismo HTML en todas)
  - `instalar_exportar_en_menu`  las mismas acciones en el menú Archivo
"""

from __future__ import annotations

import os
import weakref
from collections.abc import Callable

from PySide6.QtCore import QSettings, Qt
from PySide6.QtGui import QAction
from PySide6.QtWidgets import (
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMenu,
    QMessageBox,
    QPushButton,
    QTextBrowser,
    QWidget,
)

from ingro_brand.memoria import DatosProyecto, Memoria

_FORMATOS = {
    "pdf": ("PDF", "Documento PDF (*.pdf)", ".pdf"),
    "docx": ("Word", "Word (*.docx)", ".docx"),
    "txt": ("Texto", "Texto (*.txt)", ".txt"),
}


# ------------------------------------------------------------------------- marca
def barra_marca(producto: str, subtitulo: str = "", volver: QPushButton | None = None) -> QWidget:
    """Franja superior estándar: «← Tablero» (si se abrió desde el tablero), isologo, nombre de la herramienta y
    (opcional) su alcance. ``volver`` suma otro botón «← …» (`cierre.boton_volver`) para volver a una pantalla anterior
    de la propia herramienta. Quien la use puede agregar controles a la derecha con ``barra.layout().addWidget(...)``."""
    from ingro_brand import wordmark_pixmap
    from ingro_brand.cierre import boton_tablero
    barra = QWidget()
    barra.setObjectName("brandBar")
    logo = QLabel()
    pixmap = wordmark_pixmap(26)
    if not pixmap.isNull():
        logo.setPixmap(pixmap)
    nombre = QLabel(producto)
    nombre.setStyleSheet("color: #64738a; font-weight: 600; padding-left: 10px;")
    fila = QHBoxLayout(barra)
    fila.setContentsMargins(16, 10, 16, 10)
    volver_a = [b for b in (boton_tablero(), volver) if b is not None]
    for boton in volver_a:
        fila.addWidget(boton)
    if volver_a:
        fila.addSpacing(10)
    fila.addWidget(logo)
    fila.addWidget(nombre)
    if subtitulo:
        sub = QLabel(subtitulo)
        sub.setStyleSheet("color: #9aa5b1; padding-left: 12px;")
        fila.addWidget(sub)
    fila.addStretch()
    return barra


# ------------------------------------------------------------------ identificación
_ACTIVA: weakref.ref | None = None


def leer_identificacion() -> dict[str, str]:
    """Datos de la obra con los que arranca una herramienta: los de la obra del tablero desde la que se abrió o, si se
    abrió suelta, los últimos que se cargaron en cualquiera de las herramientas."""
    from ingro_brand import obras
    obra = obras.obra_activa()
    if obra is not None:
        return {campo: obra.datos.get(campo, "") for campo in obras.CAMPOS}
    ajustes = QSettings("INGROMA", "proyecto")
    return {campo: str(ajustes.value(campo, "") or "") for campo in obras.CAMPOS}


def guardar_identificacion(datos: dict[str, str]) -> None:
    """Recuerda los datos de la obra: en la propia obra si se abrió desde una, y si no para la próxima sesión."""
    from ingro_brand import obras
    obra = obras.obra_activa()
    if obra is not None:
        obra.datos.update(datos)
        try:
            obra.guardar()
        except OSError:
            pass  # carpeta de la obra sin permiso o movida: los datos siguen en pantalla
        return
    ajustes = QSettings("INGROMA", "proyecto")
    for campo, valor in datos.items():
        ajustes.setValue(campo, valor)


class IdentificacionBar(QWidget):
    """Datos de la obra, comunes a todas las pestañas y a todas las memorias de la herramienta."""

    CAMPOS = (("Obra", "Ej.: Nave industrial 2"), ("Comitente", "Cliente"), ("Ubicación", "Localidad"),
              ("Profesional", "Responsable del cálculo"), ("Revisión", "0"))

    def __init__(self, parent: QWidget | None = None, recordar: bool = True) -> None:
        global _ACTIVA
        super().__init__(parent)
        self.setObjectName("identificacionBar")
        self._edits: dict[str, QLineEdit] = {}
        fila = QHBoxLayout(self)
        fila.setContentsMargins(16, 6, 16, 6)
        fila.setSpacing(8)
        for etiqueta, ayuda in self.CAMPOS:
            fila.addWidget(QLabel(etiqueta))
            edit = QLineEdit()
            edit.setPlaceholderText(ayuda)
            if etiqueta == "Revisión":
                edit.setMaximumWidth(56)
            self._edits[etiqueta] = edit
            fila.addWidget(edit, 0 if etiqueta == "Revisión" else 1)
            if recordar:
                edit.editingFinished.connect(self._guardar)
        if recordar:  # si se abrió desde una obra del tablero son los de la obra, y lo que se edite vuelve a la obra
            self.establecer(leer_identificacion())
        _ACTIVA = weakref.ref(self)

    def _guardar(self) -> None:
        guardar_identificacion(self.datos())

    def datos(self) -> dict[str, str]:
        """Etiqueta -> texto ingresado (las memorias omiten los vacíos)."""
        return {etiqueta: edit.text().strip() for etiqueta, edit in self._edits.items()}

    def establecer(self, datos: dict[str, str]) -> None:
        """Restaura los campos (al abrir un archivo de datos); lo que falta se vacía."""
        for etiqueta, edit in self._edits.items():
            edit.setText(str(datos.get(etiqueta, "")))

    def proyecto(self) -> DatosProyecto:
        d = self.datos()
        return DatosProyecto(obra=d["Obra"], comitente=d["Comitente"], ubicacion=d["Ubicación"],
                             calculista=d["Profesional"], revision=d["Revisión"] or "0")


def proyecto_activo() -> DatosProyecto | None:
    """Datos de la obra de la barra de identificación de la ventana (None si la ventana no tiene)."""
    barra = _ACTIVA() if _ACTIVA is not None else None
    return barra.proyecto() if barra is not None else None


# ---------------------------------------------------------------------- exportar
def exportar_memoria(parent: QWidget | None, memoria: Memoria, formato: str, nombre_base: str) -> str | None:
    """Pide el archivo y escribe la memoria en ``formato`` ('pdf', 'docx' o 'txt'). Devuelve la ruta o None."""
    from ingro_brand import memoria as motor
    nombre, filtro, extension = _FORMATOS[formato]
    if formato == "docx":
        from ingro_brand.memoria import docx_
        if not docx_.DISPONIBLE:
            QMessageBox.warning(parent, "Falta python-docx", "La exportación a Word requiere el paquete "
                                "'python-docx'.\nInstalar con:  pip install python-docx")
            return None
    proyecto = proyecto_activo()
    if proyecto is not None:
        memoria.proyecto = proyecto
    ruta, _ = QFileDialog.getSaveFileName(parent, f"Exportar memoria ({nombre})", nombre_base + extension, filtro)
    if not ruta:
        return None
    if not ruta.lower().endswith(extension):
        ruta += extension
    try:
        {"pdf": motor.exportar_pdf, "docx": motor.exportar_docx, "txt": motor.exportar_texto}[formato](memoria, ruta)
    except (OSError, RuntimeError, ValueError) as exc:
        QMessageBox.critical(parent, "No se pudo exportar", str(exc))
        return None
    QMessageBox.information(parent, "Memoria exportada", f"Guardada en:\n{os.path.normpath(ruta)}")
    return ruta


class PanelExportar(QWidget):
    """Fila de botones «PDF · Word · Texto», igual en todas las herramientas. ``obtener`` devuelve la `Memoria`
    a exportar (o None si todavía no hay cálculo: el panel avisa)."""

    def __init__(self, obtener: Callable[[], Memoria | None], nombre_base: str, parent: QWidget | None = None):
        super().__init__(parent)
        self._obtener, self._nombre = obtener, nombre_base
        fila = QHBoxLayout(self)
        fila.setContentsMargins(0, 0, 0, 0)
        self.botones: dict[str, QPushButton] = {}
        for clave, texto in (("pdf", "Memoria PDF"), ("docx", "Word"), ("txt", "Texto")):
            b = QPushButton(texto)
            b.setToolTip(f"Exportar la memoria de cálculo en {_FORMATOS[clave][0]}")
            b.clicked.connect(lambda _=False, c=clave: self.exportar(c))
            self.botones[clave] = b
            fila.addWidget(b)

    def set_habilitado(self, si: bool) -> None:
        for b in self.botones.values():
            b.setEnabled(si)

    def exportar(self, formato: str) -> str | None:
        memoria = self._obtener()
        if memoria is None:
            QMessageBox.information(self, "Sin datos", "Primero ejecutá un cálculo.")
            return None
        return exportar_memoria(self, memoria, formato, self._nombre)


def instalar_exportar_en_menu(ventana: QWidget, menu: QMenu, obtener: Callable[[], Memoria | None],
                              nombre_base: str, formatos: tuple[str, ...] = ("pdf", "docx", "txt")) -> list[QAction]:
    """Agrega «Exportar memoria (PDF / Word / Texto)…» al menú Archivo, con las mismas acciones en todas.
    ``formatos`` limita cuáles (una herramienta con PDF propio, p. ej. con vistas 3D, agrega el suyo aparte)."""
    acciones = []
    for clave in formatos:
        nombre = _FORMATOS[clave][0]
        accion = QAction(f"Exportar memoria ({nombre})…", ventana)
        accion.triggered.connect(lambda _=False, c=clave: _desde_menu(ventana, obtener, nombre_base, c))
        menu.addAction(accion)
        acciones.append(accion)
    return acciones


def _desde_menu(ventana, obtener, nombre_base, formato) -> None:
    memoria = obtener()
    if memoria is None:
        QMessageBox.information(ventana, "Sin datos", "Primero ejecutá un cálculo.")
        return
    exportar_memoria(ventana, memoria, formato, nombre_base)


# ------------------------------------------------------------------------ visor
class VisorMemoria(QTextBrowser):
    """Memoria en pantalla: el mismo contenido y colores que el PDF y el Word."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setOpenExternalLinks(False)
        self.setTextInteractionFlags(Qt.TextBrowserInteraction | Qt.TextSelectableByKeyboard)

    def mostrar(self, memoria: Memoria | None) -> None:
        from ingro_brand.memoria import a_html
        self.setHtml(a_html(memoria) if memoria is not None else "")
