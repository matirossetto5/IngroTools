"""Ventana de un proyecto abierto (PySide6): barra lateral con sus fundaciones
(agregar/duplicar/renombrar/eliminar), el plano de replanteo y, a la derecha, el panel
de la fundación seleccionada (uno por tipo, creado bajo demanda y reutilizado).

Migración de `VentanaProyecto` de `fundar/ui/proyectos.py`."""

from __future__ import annotations

import json
import os

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QAction, QKeySequence
from PySide6.QtWidgets import (
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QListWidget,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from ingro_brand import app_icon
from ingro_brand.cierre import boton_volver, puede_cerrarse
from ingro_brand.ventana import barra_marca

from ..core.proyecto import Fundacion, Proyecto, TipoFundacion, carpeta_por_defecto, guardar
from ..reporte.memoria import memoria_docx_proyecto, memoria_pdf_proyecto, memoria_txt_proyecto
from .. import controlador as ctrl
from .dialogos import exportar_docx_con_autoinstall
from .pages.combinada_page import CombinadaPage
from .pages.grilla_page import GrillaPage
from .proyecto_dialogos import DialogoProyecto, DialogoTipoFundacion
from .zapata_widget import ZapataWidget


def sanear_nombre_archivo(nombre: str) -> str:
    limpio = "".join(c if c.isalnum() or c in " -_" else "_" for c in nombre).strip()
    return limpio.replace(" ", "_") or "proyecto"


def _panel_en_desarrollo(tipo: TipoFundacion) -> QWidget:
    """Placeholder para tipos sin motor de cálculo: cumple la interfaz mínima de los paneles."""
    class _Panel(QLabel):
        def obtener_datos(self): return {"campos": {}, "hipotesis": []}
        def cargar_datos(self, campos, hipotesis, nombre_fundacion=None): pass
        def set_meta_proyecto(self, meta): pass
        def set_nombre_fundacion(self, nombre): pass
    panel = _Panel(f"{tipo.etiqueta}: todavía en desarrollo.\n"
                   "Este tipo de fundación no tiene motor de cálculo.")
    panel.setAlignment(Qt.AlignCenter)
    return panel


class VentanaProyecto(QMainWindow):
    def __init__(self, proyecto: Proyecto, ruta: str) -> None:
        super().__init__()
        self.proyecto = proyecto
        self.ruta = ruta
        self.al_volver = None          # callable opcional: se invoca tras «Volver a proyectos»
        self._idx_actual: int | None = None
        self._paneles: dict[TipoFundacion, QWidget] = {}
        self._panel_grilla: GrillaPage | None = None
        self.panel: QWidget | None = None
        self._cambiando_lista = False
        self._cerrado = False          # True: ya se preguntó por los cambios, closeEvent no vuelve a preguntar

        self.setWindowTitle(f"Ingroma Fundar — {proyecto.nombre}[*]")
        self.setWindowIcon(app_icon())
        self.resize(1320, 880)
        if not proyecto.fundaciones:
            proyecto.fundaciones.append(Fundacion(
                nombre="Fundación 1", campos=ctrl.campos_por_defecto(),
                hipotesis=ctrl.hipotesis_por_defecto()))
        self._construir()
        self._refrescar_lista()
        self._referencia = self._foto()
        self._seleccionar(0)
        self._reloj = QTimer(self)     # asterisco del título
        self._reloj.setInterval(1500)
        self._reloj.timeout.connect(lambda: self.setWindowModified(self.hay_cambios()))
        self._reloj.start()

    # ==== Cambios sin guardar ===========================================
    def _foto(self) -> str:
        return json.dumps(self.proyecto.to_dict(), sort_keys=True)

    def hay_cambios(self) -> bool:
        """¿Hay algo distinto de lo que está en el archivo? (comparación, no bandera: deshacer un cambio no cuenta)"""
        self._sincronizar_actual()
        return self._foto() != self._referencia

    # ==== Construcción ==================================================
    def _construir(self) -> None:
        menu = self.menuBar().addMenu("&Archivo")

        def accion(texto, slot, atajo=None):
            a = QAction(texto, self)
            a.triggered.connect(lambda _=False: slot())
            if atajo:
                a.setShortcut(QKeySequence(atajo))
            menu.addAction(a)
            return a
        accion("Guardar", self._guardar, "Ctrl+S")
        accion("Guardar como…", self._guardar_como, "Ctrl+Shift+S")
        menu.addSeparator()
        accion("Datos del proyecto…", self._editar_datos)
        accion("Exportar informe del proyecto (PDF)", self._exportar_proyecto_pdf)
        accion("Exportar informe del proyecto (Word)", self._exportar_proyecto_docx)
        accion("Exportar informe del proyecto (texto)", self._exportar_proyecto_txt)
        menu.addSeparator()
        accion("Volver a proyectos", self._volver)
        accion("Salir", self.close)

        self._lista = QListWidget()
        self._lista.currentRowChanged.connect(self._on_seleccion)
        botones1, botones2 = QHBoxLayout(), QHBoxLayout()
        for lay, texto, slot in ((botones1, "+ Agregar", self._agregar),
                                 (botones1, "Duplicar", self._duplicar),
                                 (botones2, "Renombrar", self._renombrar),
                                 (botones2, "Eliminar", self._eliminar)):
            b = QPushButton(texto)
            b.clicked.connect(lambda _=False, s=slot: s())
            lay.addWidget(b)
        titulo_f = QLabel("Fundaciones")
        titulo_f.setStyleSheet("font-weight: bold;")
        titulo_p = QLabel("Proyecto")
        titulo_p.setStyleSheet("font-weight: bold;")
        plano = QPushButton("Plano de fundaciones")
        plano.clicked.connect(self._mostrar_grilla)
        linea = QFrame()
        linea.setFrameShape(QFrame.HLine)

        lateral = QWidget()
        lateral.setFixedWidth(240)
        lat = QVBoxLayout(lateral)
        lat.addWidget(titulo_f)
        lat.addWidget(self._lista, 1)
        lat.addLayout(botones1)
        lat.addLayout(botones2)
        lat.addWidget(linea)
        lat.addWidget(titulo_p)
        lat.addWidget(plano)

        self._pila = QStackedWidget()
        cuerpo = QWidget()
        fila = QHBoxLayout(cuerpo)
        fila.setContentsMargins(0, 0, 0, 0)
        fila.addWidget(lateral)
        fila.addWidget(self._pila, 1)

        central = QWidget()
        lay = QVBoxLayout(central)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        lay.addWidget(barra_marca(self.proyecto.nombre, "Proyecto de fundaciones", boton_volver(
            "Proyectos", self._volver, "Cerrar este proyecto y volver a la lista (si hay cambios, pregunta antes)")))
        lay.addWidget(cuerpo, 1)
        self.setCentralWidget(central)

    def _meta(self) -> dict:
        p = self.proyecto
        return {"proyecto": p.nombre, "cliente": p.cliente, "obra": p.obra,
                "ingeniero": p.ingeniero, "matricula": p.matricula, "logo_path": p.logo_path}

    # ==== Paneles (uno por tipo, creados bajo demanda) ===================
    def _panel_para(self, tipo: TipoFundacion) -> QWidget:
        if tipo not in self._paneles:
            if tipo is TipoFundacion.ZAPATA_AISLADA:
                panel = ZapataWidget()
            elif tipo is TipoFundacion.BASE_COMBINADA:
                panel = CombinadaPage()
            else:
                panel = _panel_en_desarrollo(tipo)
            panel.set_meta_proyecto(self._meta())
            self._pila.addWidget(panel)
            self._paneles[tipo] = panel
        return self._paneles[tipo]

    def _mostrar_panel(self, tipo: TipoFundacion) -> None:
        self.panel = self._panel_para(tipo)
        self._pila.setCurrentWidget(self.panel)

    # ==== Plano de fundaciones ==========================================
    def _nombres_fundaciones(self) -> list[str]:
        return [f.nombre for f in self.proyecto.fundaciones]

    def _mostrar_grilla(self) -> None:
        self._sincronizar_actual()
        if self._panel_grilla is None:
            self._panel_grilla = GrillaPage(self.proyecto.grilla, self._nombres_fundaciones)
            self._pila.addWidget(self._panel_grilla)
        else:
            self._panel_grilla.refrescar()
        self._pila.setCurrentWidget(self._panel_grilla)
        self._cambiando_lista = True
        self._lista.setCurrentRow(-1)
        self._cambiando_lista = False
        self._idx_actual = None

    # ==== Fundaciones ====================================================
    def _refrescar_lista(self) -> None:
        self._cambiando_lista = True
        self._lista.clear()
        for f in self.proyecto.fundaciones:
            sufijo = "" if f.tipo is TipoFundacion.ZAPATA_AISLADA else f"  [{f.tipo.etiqueta}]"
            self._lista.addItem(f.nombre + sufijo)
        self._cambiando_lista = False

    def _sincronizar_actual(self) -> None:
        """Vuelca al `Fundacion` en memoria los datos del panel de la fundación actual."""
        if self._idx_actual is None or self._idx_actual >= len(self.proyecto.fundaciones):
            return
        if self.panel is None:
            return
        datos = self.panel.obtener_datos()
        f = self.proyecto.fundaciones[self._idx_actual]
        f.campos, f.hipotesis = datos["campos"], datos["hipotesis"]

    def _seleccionar(self, idx: int) -> None:
        sin_cambios = not self.hay_cambios()
        self._idx_actual = idx
        self._cambiando_lista = True
        self._lista.setCurrentRow(idx)
        self._cambiando_lista = False
        f = self.proyecto.fundaciones[idx]
        self._mostrar_panel(f.tipo)
        self.panel.cargar_datos(f.campos, f.hipotesis, nombre_fundacion=f.nombre)
        self._sincronizar_actual()
        if sin_cambios:                # los campos que el panel completa solo no son cambios del usuario
            self._referencia = self._foto()

    def _on_seleccion(self, fila: int) -> None:
        if self._cambiando_lista or fila < 0:
            return
        if fila != self._idx_actual or self._pila.currentWidget() is self._panel_grilla:
            self._seleccionar(fila)

    @staticmethod
    def _campos_e_hipotesis_por_defecto(tipo: TipoFundacion) -> tuple[dict, list[dict]]:
        if tipo is TipoFundacion.ZAPATA_AISLADA:
            return ctrl.campos_por_defecto(), ctrl.hipotesis_por_defecto()
        if tipo is TipoFundacion.BASE_COMBINADA:
            return ctrl.campos_por_defecto_combinada(), ctrl.hipotesis_por_defecto_combinada()
        return {}, []

    def _agregar(self) -> None:
        self._sincronizar_actual()
        dlg = DialogoTipoFundacion(self)
        if dlg.exec() != DialogoTipoFundacion.Accepted or dlg.resultado is None:
            return
        tipo = dlg.resultado
        campos, hipotesis = self._campos_e_hipotesis_por_defecto(tipo)
        self.proyecto.fundaciones.append(Fundacion(
            nombre=f"Fundación {len(self.proyecto.fundaciones) + 1}", tipo=tipo,
            campos=campos, hipotesis=hipotesis))
        self._refrescar_lista()
        self._seleccionar(len(self.proyecto.fundaciones) - 1)

    def _duplicar(self) -> None:
        if self._idx_actual is None:
            return
        self._sincronizar_actual()
        f = self.proyecto.fundaciones[self._idx_actual]
        copia = Fundacion(nombre=f"{f.nombre} (copia)", tipo=f.tipo, campos=dict(f.campos),
                          hipotesis=[dict(h) for h in f.hipotesis])
        self.proyecto.fundaciones.insert(self._idx_actual + 1, copia)
        self._refrescar_lista()
        self._seleccionar(self._idx_actual + 1)

    def _renombrar(self) -> None:
        if self._idx_actual is None:
            return
        f = self.proyecto.fundaciones[self._idx_actual]
        nuevo, ok = QInputDialog.getText(self, "Renombrar fundación", "Nombre:", text=f.nombre)
        if ok and nuevo.strip():
            viejo = f.nombre
            f.nombre = nuevo.strip()
            self.proyecto.grilla.renombrar_fundacion(viejo, f.nombre)
            self.panel.set_nombre_fundacion(f.nombre)
            self._refrescar_lista()
            self._cambiando_lista = True
            self._lista.setCurrentRow(self._idx_actual)
            self._cambiando_lista = False

    def _eliminar(self) -> None:
        if self._idx_actual is None:
            return
        if len(self.proyecto.fundaciones) <= 1:
            QMessageBox.information(self, "Fundaciones",
                                    "El proyecto debe tener al menos una fundación.")
            return
        if QMessageBox.question(self, "Eliminar",
                                "¿Eliminar la fundación seleccionada?") != QMessageBox.Yes:
            return
        idx = self._idx_actual
        eliminado = self.proyecto.fundaciones[idx].nombre
        del self.proyecto.fundaciones[idx]
        # Si ninguna otra fundación conserva ese nombre, se quita del plano.
        if eliminado not in self._nombres_fundaciones():
            self.proyecto.grilla.quitar_fundacion(eliminado)
        self._idx_actual = None      # evita re-sincronizar sobre el índice ya borrado
        self._refrescar_lista()
        self._seleccionar(min(idx, len(self.proyecto.fundaciones) - 1))

    # ==== Proyecto: guardar / datos / exportar ==========================
    def _guardar(self) -> bool:
        return self._escribir(self.ruta)

    def _escribir(self, ruta: str) -> bool:
        self._sincronizar_actual()
        try:
            guardar(self.proyecto, ruta)
        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(self, "Proyecto", f"No se pudo guardar:\n{exc}")
            return False
        self.ruta = ruta
        self._referencia = self._foto()
        self.setWindowModified(False)
        self.statusBar().showMessage(f"Proyecto guardado en {os.path.normpath(ruta)}", 6000)
        return True

    def _guardar_como(self) -> None:
        inicial = os.path.join(os.path.dirname(self.ruta) or carpeta_por_defecto(),
                               sanear_nombre_archivo(self.proyecto.nombre) + ".json")
        ruta, _ = QFileDialog.getSaveFileName(
            self, "Guardar proyecto como…", inicial,
            "Proyecto Ingroma Fundar (*.json);;Todos (*.*)")
        if not ruta:
            return
        if not os.path.splitext(ruta)[1]:
            ruta += ".json"
        self._escribir(ruta)

    def _editar_datos(self) -> None:
        p = self.proyecto
        dlg = DialogoProyecto(self, "Datos del proyecto", pedir_nombre=False, valores={
            "cliente": p.cliente, "obra": p.obra, "ingeniero": p.ingeniero,
            "matricula": p.matricula, "logo_path": p.logo_path})
        if dlg.exec() != DialogoProyecto.Accepted or not dlg.resultado:
            return
        d = dlg.resultado
        p.cliente, p.obra = d["cliente"], d["obra"]
        p.ingeniero, p.matricula = d["ingeniero"], d["matricula"]
        p.logo_path = d["logo_path"]
        for panel in self._paneles.values():
            panel.set_meta_proyecto(self._meta())

    def _recolectar_resultados_proyecto(self) -> tuple[dict, list[str]]:
        # El informe del proyecto solo sabe armar zapatas aisladas; las bases combinadas se
        # exportan desde su propio panel.
        self._sincronizar_actual()
        resultados, errores = {}, []
        for f in self.proyecto.fundaciones:
            if f.tipo is not TipoFundacion.ZAPATA_AISLADA:
                errores.append(f"{f.nombre}: {f.tipo.etiqueta} — exportar desde su propio panel")
                continue
            try:
                rz, _combos = ctrl.calcular_desde_hipotesis(f.campos, f.hipotesis)
                resultados[f.nombre] = rz
            except Exception as exc:  # noqa: BLE001
                errores.append(f"{f.nombre}: {exc}")
        return resultados, errores

    def _pedir_ruta(self, extension: str, filtro: str) -> str:
        inicial = f"memoria_{sanear_nombre_archivo(self.proyecto.nombre)}.{extension}"
        ruta, _ = QFileDialog.getSaveFileName(self, "Exportar informe del proyecto", inicial, filtro)
        return ruta

    @staticmethod
    def _mensaje_exito(ruta: str, errores: list[str]) -> str:
        msg = f"Memoria del proyecto guardada en:\n{ruta}"
        if errores:
            msg += "\n\nNo se incluyeron (datos inválidos):\n" + "\n".join(errores)
        return msg

    def _exportar_proyecto_pdf(self) -> None:
        resultados, errores = self._recolectar_resultados_proyecto()
        if not resultados:
            QMessageBox.critical(self, "Exportar",
                                 "Ninguna fundación tiene datos válidos:\n" + "\n".join(errores))
            return
        ruta = self._pedir_ruta("pdf", "PDF (*.pdf)")
        if not ruta:
            return
        try:
            memoria_pdf_proyecto(self.proyecto, resultados, ruta)
        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(self, "PDF", f"No se pudo generar el PDF:\n{exc}")
            return
        QMessageBox.information(self, "PDF", self._mensaje_exito(ruta, errores))

    def _exportar_proyecto_txt(self) -> None:
        resultados, errores = self._recolectar_resultados_proyecto()
        if not resultados:
            QMessageBox.critical(self, "Exportar",
                                 "Ninguna fundación tiene datos válidos:\n" + "\n".join(errores))
            return
        ruta = self._pedir_ruta("txt", "Texto (*.txt)")
        if not ruta:
            return
        try:
            memoria_txt_proyecto(self.proyecto, resultados, ruta)
        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(self, "Texto", f"No se pudo guardar la memoria:\n{exc}")
            return
        QMessageBox.information(self, "Texto", self._mensaje_exito(ruta, errores))

    def _exportar_proyecto_docx(self) -> None:
        resultados, errores = self._recolectar_resultados_proyecto()
        if not resultados:
            QMessageBox.critical(self, "Exportar",
                                 "Ninguna fundación tiene datos válidos:\n" + "\n".join(errores))
            return
        ruta = self._pedir_ruta("docx", "Word (*.docx)")
        if not ruta:
            return
        exportar_docx_con_autoinstall(
            self, lambda: memoria_docx_proyecto(self.proyecto, resultados, ruta),
            exito=lambda: QMessageBox.information(self, "Word", self._mensaje_exito(ruta, errores)))

    # ==== Cierre =========================================================
    def _confirmar(self) -> bool:
        return puede_cerrarse(self, self.hay_cambios(), self._guardar,
                              f"El proyecto «{self.proyecto.nombre}» tiene cambios sin guardar.")

    def _volver(self) -> None:
        if not self._confirmar():
            return
        self._cerrado = True
        # Primero se muestra la pantalla de inicio: si no, cerrar esta ventana dejaría a la
        # aplicación sin ventanas visibles y Qt la terminaría.
        if self.al_volver:
            self.al_volver()
        self.close()

    def closeEvent(self, event) -> None:
        event.setAccepted(self._cerrado or self._confirmar())
        if event.isAccepted():
            self._cerrado = True
            self._reloj.stop()
