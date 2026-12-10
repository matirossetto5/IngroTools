"""Ventana del proyecto de IngroCZ: lista de correas, barra de marca y de identificación, menús estándar
(Archivo / Herramientas) y exportación de la memoria por el motor común."""

from __future__ import annotations

import json
import logging
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QAction, QCloseEvent, QKeySequence
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QFileDialog,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from ingro_brand import app_icon
from ingro_brand.ventana import IdentificacionBar, barra_marca, instalar_exportar_en_menu

from ..entrada import caso_por_defecto_para_tipo
from ..proyecto import (
    CORREA_LATERAL_POR_TIPO,
    NOMBRES_TIPO_CORREA,
    TIPO_ELEMENTO_FLECHA_POR_TIPO,
    CorreaProyecto,
    Proyecto,
    cargar_proyecto,
    guardar_proyecto,
    proyecto_nuevo,
)
from .dialogos import (
    DialogoCorrea,
    DialogoEstudio,
    DialogoResumen,
    DialogoStock,
    agregar_fila,
    elegir_predefinido,
    tabla,
    vaciar,
)
from .editor import EditorCorrea
from .progreso import DialogoProgreso

logger = logging.getLogger(__name__)

PRODUCTO = "IngroCZ"
SUBTITULO = "Correas C y Z — CIRSOC 303-2009"


class VentanaCorrea(QDialog):
    """Ventana de edición de UNA correa (no modal: se pueden tener varias abiertas)."""

    def __init__(self, parent: QWidget, correa: CorreaProyecto, on_guardar) -> None:
        super().__init__(parent)
        self.correa = correa
        self.on_guardar = on_guardar
        self.setWindowTitle(self._titulo())
        self.resize(1180, 820)
        self.setWindowFlag(Qt.WindowType.WindowMaximizeButtonHint, True)
        self.editor = EditorCorrea(correa.caso, tipo_correa=correa.tipo_correa)
        col = QVBoxLayout(self)
        col.addWidget(self.editor, 1)
        fila = QHBoxLayout()
        fila.addStretch()
        cerrar = QPushButton("Cerrar sin guardar")
        cerrar.clicked.connect(self._descartar)
        guardar = QPushButton("Guardar y cerrar")
        guardar.setObjectName("primaryButton")
        guardar.clicked.connect(self.guardar_y_cerrar)
        fila.addWidget(cerrar)
        fila.addWidget(guardar)
        col.addLayout(fila)

    def _titulo(self) -> str:
        return f"IngroCZ — {self.correa.nombre} [{NOMBRES_TIPO_CORREA[self.correa.tipo_correa]}]"

    def actualizar_titulo(self) -> None:
        self.setWindowTitle(self._titulo())
        self.editor.set_tipo_correa(self.correa.tipo_correa)

    def guardar_y_cerrar(self) -> bool:
        """True si se cerró (False: dato inválido, la ventana sigue abierta)."""
        try:
            caso = self.editor.obtener_caso()
        except Exception as exc:  # noqa: BLE001 -- borde de la interfaz: se informa y se loguea
            logger.exception("Error en la interfaz")
            QMessageBox.critical(self, "Error al guardar", str(exc))
            return False
        self.on_guardar(caso)
        self.done(0)
        return True

    def _descartar(self) -> None:
        self.done(0)

    def closeEvent(self, ev: QCloseEvent) -> None:        # cerrar con la X guarda en el proyecto
        if self.guardar_y_cerrar():
            ev.accept()
        else:
            ev.ignore()

    def reject(self) -> None:                             # Esc
        self.guardar_y_cerrar()


class VentanaProyecto(QMainWindow):
    def __init__(self, proyecto: Proyecto | None = None, ruta_actual: str | None = None) -> None:
        super().__init__()
        self.proyecto = proyecto or proyecto_nuevo("Proyecto sin nombre")
        self.ruta_actual = ruta_actual
        self._modificado = False
        self._ventanas: dict[int, VentanaCorrea] = {}
        self.setWindowIcon(app_icon())
        self.resize(900, 620)

        centro = QWidget()
        col = QVBoxLayout(centro)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(0)
        col.addWidget(barra_marca(PRODUCTO, SUBTITULO))
        self.identificacion = IdentificacionBar()
        col.addWidget(self.identificacion)

        cuerpo = QVBoxLayout()
        cuerpo.setContentsMargins(16, 12, 16, 8)
        titulo = QLabel("Correas del proyecto (doble clic para editar):")
        titulo.setStyleSheet("font-weight: 600;")
        cuerpo.addWidget(titulo)
        self.tabla = tabla(["Tipo", "Nombre", "Cantidad"], [180, 400, 90], 260)
        self.tabla.doubleClicked.connect(lambda *_: self.editar_correa())
        cuerpo.addWidget(self.tabla, 1)
        fila = QHBoxLayout()
        for texto, accion in (("Agregar correa", self.agregar_correa), ("Editar", self.editar_correa),
                              ("Duplicar", self.duplicar_correa), ("Nombre / tipo / cantidad", self.renombrar_correa),
                              ("Eliminar", self.eliminar_correa)):
            b = QPushButton(texto)
            b.clicked.connect(lambda _=False, a=accion: a())
            fila.addWidget(b)
        fila.addStretch()
        resumen = QPushButton("Resumen y cómputo…")
        resumen.clicked.connect(self.resumen)
        fila.addWidget(resumen)
        cuerpo.addLayout(fila)
        col.addLayout(cuerpo, 1)
        self.setCentralWidget(centro)

        self.estado = QLabel("Listo.")
        self.statusBar().addWidget(self.estado, 1)
        self._construir_menu()
        self._refrescar_titulo()
        self._refrescar_lista()

    # -- título / estado
    def _refrescar_titulo(self) -> None:
        ruta = f" — {self.ruta_actual}" if self.ruta_actual else ""
        self.setWindowTitle(f"IngroCZ — Proyecto: {self.proyecto.nombre_proyecto}{ruta}{' *' if self._modificado else ''}")

    def marcar_modificado(self, modificado: bool = True) -> None:
        self._modificado = modificado
        self._refrescar_titulo()

    def _estado(self, texto: str) -> None:
        self.estado.setText(texto)

    # -- editores abiertos
    def volcar_editores_abiertos(self) -> bool:
        """Pasa al proyecto lo que haya en las ventanas de correa abiertas (igual que cerrarlas con la X) y las cierra.
        False si alguna no se pudo volcar (dato inválido): queda abierta y la operación se interrumpe."""
        for ventana in list(self._ventanas.values()):
            if not ventana.guardar_y_cerrar():
                return False
        return True

    def confirmar_descartar(self) -> bool:
        """Antes de Salir/Nuevo/Abrir: vuelca las correas abiertas y, si hay cambios sin guardar, pregunta."""
        if not self.volcar_editores_abiertos():
            return False
        if not self._modificado:
            return True
        r = QMessageBox.question(
            self, "Cambios sin guardar",
            f"El proyecto «{self.proyecto.nombre_proyecto}» tiene cambios sin guardar.\n\n¿Guardarlos antes de "
            "continuar?", QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
            | QMessageBox.StandardButton.Cancel)
        if r == QMessageBox.StandardButton.Cancel:
            return False
        return self.guardar_proyecto() if r == QMessageBox.StandardButton.Yes else True

    def closeEvent(self, ev: QCloseEvent) -> None:
        if self.confirmar_descartar():
            ev.accept()
        else:
            ev.ignore()

    # -- menú
    def _construir_menu(self) -> None:
        barra = self.menuBar()
        archivo = barra.addMenu("&Archivo")

        def accion(menu, texto, f, atajo=None):
            a = QAction(texto, self)
            if atajo:
                a.setShortcut(QKeySequence(atajo))
            a.triggered.connect(lambda _=False: f())
            menu.addAction(a)
            return a

        accion(archivo, "Nuevo proyecto", self.nuevo_proyecto, QKeySequence.StandardKey.New)
        accion(archivo, "Nuevo desde proyecto predefinido…", self.nuevo_desde_predefinido)
        accion(archivo, "Abrir proyecto…", self.abrir_proyecto, QKeySequence.StandardKey.Open)
        accion(archivo, "Guardar proyecto", self.guardar_proyecto, QKeySequence.StandardKey.Save)
        accion(archivo, "Guardar proyecto como…", self.guardar_proyecto_como, QKeySequence.StandardKey.SaveAs)
        archivo.addSeparator()
        instalar_exportar_en_menu(self, archivo, self.memoria_informe, "informe_correas", formatos=("pdf", "docx", "txt"))
        archivo.addSeparator()
        accion(archivo, "Salir", self.close, QKeySequence.StandardKey.Quit)

        herr = barra.addMenu("&Herramientas")
        accion(herr, "Estudio de correas (más liviana por m²)…", self.abrir_estudio)
        accion(herr, "Perfiles de stock del estudio…", lambda: DialogoStock(self).exec())
        herr.addSeparator()
        accion(herr, "Guardar como proyecto predefinido…", self.guardar_como_predefinido)

    # -- lista
    def _refrescar_lista(self) -> None:
        vaciar(self.tabla)
        for c in self.proyecto.correas:
            fila = agregar_fila(self.tabla, (NOMBRES_TIPO_CORREA[c.tipo_correa], c.nombre, c.cantidad), centrar=(2,))
            self.tabla.item(fila, 0).setData(Qt.ItemDataRole.UserRole, c.id)

    def correa_seleccionada(self) -> CorreaProyecto | None:
        fila = self.tabla.currentRow()
        if fila < 0:
            return None
        id_ = self.tabla.item(fila, 0).data(Qt.ItemDataRole.UserRole)
        return next((c for c in self.proyecto.correas if c.id == id_), None)

    # -- correas
    def agregar_correa(self) -> None:
        d = DialogoCorrea(self)
        if not d.exec() or not d.resultado:
            return
        r = d.resultado
        correa = CorreaProyecto(id=self.proyecto.siguiente_id(), tipo_correa=r["tipo_correa"], nombre=r["nombre"],
                                caso=caso_por_defecto_para_tipo(r["tipo_correa"]), cantidad=r["cantidad"])
        self.proyecto.correas.append(correa)
        self._refrescar_lista()
        self.marcar_modificado()
        self._estado(f"Correa agregada: {correa.nombre}")

    def editar_correa(self) -> None:
        correa = self.correa_seleccionada()
        if correa is None:
            return
        abierta = self._ventanas.get(correa.id)
        if abierta is not None:
            abierta.showNormal()
            abierta.raise_()
            abierta.activateWindow()
            return

        def al_guardar(caso: dict) -> None:
            if json.dumps(caso, sort_keys=True) != json.dumps(correa.caso, sort_keys=True):
                self.marcar_modificado()
            correa.caso = caso
            self._estado(f"Correa actualizada: {correa.nombre}")

        ventana = VentanaCorrea(self, correa, al_guardar)
        self._ventanas[correa.id] = ventana
        ventana.finished.connect(lambda *_: self._ventanas.pop(correa.id, None))
        ventana.show()

    def duplicar_correa(self) -> None:
        correa = self.correa_seleccionada()
        if correa is None:
            return
        copia = CorreaProyecto(id=self.proyecto.siguiente_id(), tipo_correa=correa.tipo_correa,
                               nombre=f"{correa.nombre} (copia)", caso=json.loads(json.dumps(correa.caso)),
                               cantidad=correa.cantidad)
        self.proyecto.correas.append(copia)
        self._refrescar_lista()
        self.marcar_modificado()
        self._estado(f"Correa duplicada: {copia.nombre}")

    def renombrar_correa(self) -> None:
        correa = self.correa_seleccionada()
        if correa is None:
            return
        anterior = correa.tipo_correa
        d = DialogoCorrea(self, inicial={"nombre": correa.nombre, "tipo_correa": anterior, "cantidad": correa.cantidad})
        if not d.exec() or not d.resultado:
            return
        correa.nombre = d.resultado["nombre"]
        correa.cantidad = d.resultado["cantidad"]
        nuevo = d.resultado["tipo_correa"]
        if nuevo != anterior and QMessageBox.question(
                self, "Tipo de correa cambiado",
                f"Cambiaste el tipo de correa de «{NOMBRES_TIPO_CORREA[anterior]}» a «{NOMBRES_TIPO_CORREA[nuevo]}».\n\n"
                "¿Actualizar también 'Correa lateral' (pestaña Geometría) y el límite de flecha admisible (pestaña "
                "Configuración) para que coincidan con el tipo nuevo?\n\nElegí 'No' si esta correa ya tiene esos "
                "campos cargados a mano a propósito y no querés pisarlos.") == QMessageBox.StandardButton.Yes:
            # si hay una ventana abierta, se vuelca primero para no perder lo que se esté editando
            abierta = self._ventanas.get(correa.id)
            if abierta is not None and not abierta.guardar_y_cerrar():
                return
            correa.caso["geometria"]["correa_lateral"] = CORREA_LATERAL_POR_TIPO.get(nuevo, False)
            correa.caso["configuracion"]["tipo_elemento_flecha"] = TIPO_ELEMENTO_FLECHA_POR_TIPO.get(nuevo, "cubierta")
        correa.tipo_correa = nuevo
        abierta = self._ventanas.get(correa.id)
        if abierta is not None:
            abierta.actualizar_titulo()
        self._refrescar_lista()
        self.marcar_modificado()

    def eliminar_correa(self) -> None:
        correa = self.correa_seleccionada()
        if correa is None:
            return
        if QMessageBox.question(self, "Eliminar correa", f"¿Eliminar la correa «{correa.nombre}»?") \
                != QMessageBox.StandardButton.Yes:
            return
        abierta = self._ventanas.pop(correa.id, None)
        if abierta is not None:
            abierta.done(0)              # se elimina la correa: lo que tenga abierto se descarta
        self.proyecto.correas.remove(correa)
        self._refrescar_lista()
        self.marcar_modificado()

    # -- archivo (proyecto completo)
    def nuevo_proyecto(self) -> None:
        if not self.confirmar_descartar():
            return
        nombre, ok = QInputDialog.getText(self, "Nuevo proyecto", "Nombre del proyecto:")
        if not ok or not nombre.strip():
            return
        self.proyecto = proyecto_nuevo(nombre.strip())
        self.ruta_actual = None
        self.marcar_modificado(False)
        self._refrescar_lista()
        self._estado("Proyecto nuevo.")

    def nuevo_desde_predefinido(self) -> None:
        if not self.confirmar_descartar():
            return
        proyecto = elegir_predefinido(self)
        if proyecto is None:
            return
        self.proyecto = proyecto
        self.ruta_actual = None
        self.marcar_modificado(True)          # todavía no tiene archivo propio
        self._refrescar_lista()
        self._estado(f"Proyecto nuevo desde el predefinido «{proyecto.nombre_proyecto}».")

    def abrir_proyecto(self, ruta: str | None = None) -> None:
        if not self.confirmar_descartar():
            return
        if not ruta:
            ruta, _ = QFileDialog.getOpenFileName(self, "Abrir proyecto", "", "Proyecto IngroCZ (JSON) (*.json)")
        if not ruta:
            return
        try:
            self.proyecto = cargar_proyecto(ruta)
        except Exception as exc:  # noqa: BLE001 -- borde de la interfaz: se informa y se loguea
            logger.exception("Error en la interfaz")
            QMessageBox.critical(self, "Error al abrir", str(exc))
            return
        self.ruta_actual = ruta
        self.marcar_modificado(False)
        self._refrescar_lista()
        self._estado(f"Proyecto abierto: {ruta}")

    def guardar_proyecto(self) -> bool:
        """True si quedó guardado (lo usa `confirmar_descartar`)."""
        if not self.volcar_editores_abiertos():
            return False
        if not self.ruta_actual:
            return self.guardar_proyecto_como()
        return self._escribir(self.ruta_actual)

    def guardar_proyecto_como(self) -> bool:
        if not self.volcar_editores_abiertos():
            return False
        ruta, _ = QFileDialog.getSaveFileName(self, "Guardar proyecto", "proyecto_correas.json",
                                              "Proyecto IngroCZ (JSON) (*.json)")
        if not ruta:
            return False
        if not ruta.lower().endswith(".json"):
            ruta += ".json"
        return self._escribir(ruta)

    def _escribir(self, ruta: str) -> bool:
        try:
            guardar_proyecto(self.proyecto, ruta)
        except Exception as exc:  # noqa: BLE001 -- borde de la interfaz: se informa y se loguea
            logger.exception("Error en la interfaz")
            QMessageBox.critical(self, "Error al guardar", str(exc))
            return False
        self.ruta_actual = ruta
        self.marcar_modificado(False)
        self._estado(f"Proyecto guardado: {ruta}")
        return True

    # -- resumen, estudio, predefinidos
    def resumen(self) -> None:
        from ..resumen_proyecto import resumir_proyecto
        if not self.volcar_editores_abiertos():
            return
        if not self.proyecto.correas:
            QMessageBox.information(self, "Sin correas", "El proyecto no tiene correas.")
            return
        proyecto = self.proyecto
        self._progreso = DialogoProgreso(
            self, "Calculando correas del proyecto", lambda progreso: resumir_proyecto(proyecto, progreso),
            lambda filas: DialogoResumen(self, proyecto.nombre_proyecto, filas).exec(),
            lambda exc: QMessageBox.critical(self, "Error en el resumen", str(exc)))

    def abrir_estudio(self) -> None:
        if self.volcar_editores_abiertos():
            DialogoEstudio(self, self.proyecto).exec()

    def guardar_como_predefinido(self) -> None:
        from ..predefinidos import existe_predefinido, guardar_como_predefinido
        if not self.volcar_editores_abiertos():
            return
        if not self.proyecto.correas:
            QMessageBox.information(self, "Sin correas", "El proyecto no tiene correas.")
            return
        nombre, ok = QInputDialog.getText(
            self, "Proyecto predefinido", "Nombre del predefinido (p. ej. «Nave – Mar del Plata, exp. C, chapa»):",
            text=self.proyecto.nombre_proyecto)
        if not ok or not nombre.strip():
            return
        nombre = nombre.strip()
        if existe_predefinido(nombre) and QMessageBox.question(
                self, "Proyecto predefinido", f"Ya existe «{nombre}». ¿Reemplazarlo?") != QMessageBox.StandardButton.Yes:
            return
        try:
            ruta = guardar_como_predefinido(self.proyecto, nombre)
        except Exception as exc:  # noqa: BLE001 -- borde de la interfaz: se informa y se loguea
            logger.exception("Error en la interfaz")
            QMessageBox.critical(self, "Error al guardar", str(exc))
            return
        self._estado(f"Predefinido guardado: {ruta}")

    # -- memoria (informe del proyecto) por el motor común
    def memoria_informe(self):
        """Memoria del proyecto completo, o None si no hay correas (las que no se pueden calcular se omiten y se avisa)."""
        from ..informe_pdf import memoria_proyecto
        if not self.volcar_editores_abiertos():
            return None
        if not self.proyecto.correas:
            QMessageBox.information(self, "Sin correas", "El proyecto no tiene correas para exportar.")
            return None
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            memoria, saltadas = memoria_proyecto(self.proyecto)
        finally:
            QApplication.restoreOverrideCursor()
        if saltadas:
            QMessageBox.warning(
                self, "Informe generado con advertencias",
                "No se pudieron calcular (datos incompletos o inválidos) y se omitieron del informe:\n"
                + "\n".join(f"- {n}: {msg}" for n, msg in saltadas))
        return memoria


def abrir_ventana(ruta: str | None = None) -> VentanaProyecto:
    v = VentanaProyecto()
    if ruta and Path(ruta).is_file():
        v.abrir_proyecto(ruta)
    return v
