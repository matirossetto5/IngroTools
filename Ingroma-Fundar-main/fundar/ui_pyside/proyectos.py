"""Proyectos y fundaciones (PySide6): pantalla de inicio y ventana de proyecto.

Migración de `fundar/ui/proyectos.py`:
  - `PantallaInicio`: lista los proyectos guardados (un .json por proyecto en
    `core.proyecto.carpeta_por_defecto()`), permite crear uno o abrir otro.
  - `VentanaProyecto`: sidebar con las fundaciones del proyecto (agregar / duplicar /
    renombrar / eliminar), un panel por tipo de fundación (zapata aislada, base combinada)
    que se repuebla con la fundación elegida, y el plano de fundaciones (grilla).
  - `AplicacionFundar`: navegación entre ambas (volver a proyectos, cerrar)."""

from __future__ import annotations

import os

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtGui import QAction, QKeySequence
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QRadioButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from ingro_brand import app_icon

from ..core.proyecto import (
    Fundacion,
    Proyecto,
    TipoFundacion,
    cargar,
    carpeta_por_defecto,
    guardar,
    listar_proyectos,
)
from ..reporte.memoria import memoria_docx_proyecto, memoria_pdf_proyecto
from ..ui import controlador as ctrl
from .dialogos import exportar_docx_con_autoinstall
from .main_window import barra_de_marca
from .pages.combinada_page import PanelCombinada
from .pages.grilla_page import PanelGrilla
from .panel_zapata import PanelZapata

FILTRO_PROYECTO = "Proyecto Ingroma Fundar (*.json);;Todos (*.*)"


def sanear_nombre_archivo(nombre: str) -> str:
    limpio = "".join(c if c.isalnum() or c in " -_" else "_" for c in nombre).strip()
    return limpio.replace(" ", "_") or "proyecto"


class DialogoProyecto(QDialog):
    """Datos de portada de un proyecto (nombre opcional, cliente, obra, profesional,
    matrícula, logo). `resultado` queda en None si se cancela."""

    def __init__(self, parent: QWidget | None, titulo: str, valores: dict | None = None,
                 pedir_nombre: bool = True) -> None:
        super().__init__(parent)
        self.setWindowTitle(titulo)
        self.setModal(True)
        self.resultado: dict | None = None
        valores = valores or {}
        campos = ([("nombre", "Nombre del proyecto")] if pedir_nombre else []) + [
            ("cliente", "Cliente"), ("obra", "Obra"),
            ("ingeniero", "Ingeniero / profesional"), ("matricula", "Matrícula")]
        form = QFormLayout()
        self.edits: dict[str, QLineEdit] = {}
        for clave, etiqueta in campos:
            edit = QLineEdit(valores.get(clave, ""))
            edit.setMinimumWidth(280)
            self.edits[clave] = edit
            form.addRow(etiqueta + ":", edit)
        self.edit_logo = QLineEdit(valores.get("logo_path", ""))
        self.edit_logo.setReadOnly(True)
        elegir = QPushButton("Elegir…")
        elegir.clicked.connect(self._elegir_logo)
        fila_logo = QHBoxLayout()
        fila_logo.addWidget(self.edit_logo, 1)
        fila_logo.addWidget(elegir)
        form.addRow("Logo (opcional):", fila_logo)

        botones = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        botones.accepted.connect(self._aceptar)
        botones.rejected.connect(self.reject)
        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(botones)

    def _elegir_logo(self) -> None:
        ruta, _ = QFileDialog.getOpenFileName(
            self, "Elegir logo", "", "Imágenes (*.png *.jpg *.jpeg);;Todos (*.*)")
        if ruta:
            self.edit_logo.setText(ruta)

    def _aceptar(self) -> None:
        datos = {clave: edit.text().strip() for clave, edit in self.edits.items()}
        datos["logo_path"] = self.edit_logo.text().strip()
        if "nombre" in datos and not datos["nombre"]:
            QMessageBox.critical(self, "Proyecto", "El nombre del proyecto no puede estar vacío.")
            return
        self.resultado = datos
        self.accept()


class DialogoTipoFundacion(QDialog):
    """Selector del tipo de fundación a agregar."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Tipo de fundación")
        self.setModal(True)
        self.resultado: TipoFundacion | None = None
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("<b>Elegí el tipo de fundación a calcular:</b>"))
        self._radios: dict[TipoFundacion, QRadioButton] = {}
        for tipo in TipoFundacion:
            texto = tipo.etiqueta if tipo.implementado else f"{tipo.etiqueta} (en desarrollo)"
            radio = QRadioButton(texto)
            self._radios[tipo] = radio
            layout.addWidget(radio)
        self._radios[TipoFundacion.ZAPATA_AISLADA].setChecked(True)
        botones = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        botones.accepted.connect(self._aceptar)
        botones.rejected.connect(self.reject)
        layout.addWidget(botones)

    def _aceptar(self) -> None:
        self.resultado = next(t for t, r in self._radios.items() if r.isChecked())
        self.accept()


class PanelEnDesarrollo(QWidget):
    """Placeholder de los tipos sin motor de cálculo (muro de contención): cumple la
    interfaz común de los paneles sin hacer nada."""

    def __init__(self, tipo: TipoFundacion, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        etiqueta = QLabel(f"{tipo.etiqueta}: todavía en desarrollo.\n"
                          "Este tipo de fundación no tiene motor de cálculo.")
        etiqueta.setAlignment(Qt.AlignCenter)
        etiqueta.setStyleSheet("font-size: 16px;")
        QVBoxLayout(self).addWidget(etiqueta)

    def obtener_datos(self) -> dict:
        return {"campos": {}, "hipotesis": []}

    def cargar_datos(self, campos, hipotesis, nombre_fundacion=None) -> None:
        pass

    def set_nombre_fundacion(self, nombre: str) -> None:
        pass

    def set_meta_proyecto(self, meta: dict) -> None:
        pass


class PantallaInicio(QMainWindow):
    """Pantalla de entrada: lista, crea y abre proyectos."""

    proyecto_abierto = Signal(object, str)      # (Proyecto, ruta)

    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("Ingroma Fundar — Proyectos")
        self.setWindowIcon(app_icon())
        self.resize(680, 520)
        self._rutas: list[str] = []

        menu = self.menuBar().addMenu("Archivo")
        menu.addAction("Nuevo proyecto", self._nuevo)
        menu.addAction("Abrir proyecto…", self._abrir_dialogo)
        menu.addAction("Abrir seleccionado", self._abrir_seleccion)
        menu.addSeparator()
        menu.addAction("Salir", self.close)

        central = QWidget()
        layout = QVBoxLayout(central)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(barra_de_marca())
        cuerpo = QVBoxLayout()
        cuerpo.setContentsMargins(16, 16, 16, 16)
        cuerpo.addWidget(QLabel("<b>Proyectos guardados</b>"))
        self.lista = QListWidget()
        self.lista.itemDoubleClicked.connect(lambda _item: self._abrir_seleccion())
        cuerpo.addWidget(self.lista, 1)
        botones = QHBoxLayout()
        for texto, accion in (("Nuevo proyecto", self._nuevo),
                              ("Abrir proyecto…", self._abrir_dialogo),
                              ("Abrir seleccionado", self._abrir_seleccion)):
            boton = QPushButton(texto)
            boton.clicked.connect(accion)
            botones.addWidget(boton)
        botones.addStretch()
        cuerpo.addLayout(botones)
        carpeta = QLabel(f"Carpeta: {carpeta_por_defecto()}")
        carpeta.setStyleSheet("color: #6b7280;")
        cuerpo.addWidget(carpeta)
        layout.addLayout(cuerpo, 1)
        self.setCentralWidget(central)
        self.refrescar()

    def refrescar(self) -> None:
        self.lista.clear()
        self._rutas = listar_proyectos()
        for ruta in self._rutas:
            self.lista.addItem(os.path.splitext(os.path.basename(ruta))[0])
        if not self._rutas:
            self.lista.addItem("  (todavía no hay proyectos guardados)")

    def _nuevo(self) -> None:
        dlg = DialogoProyecto(self, "Nuevo proyecto", pedir_nombre=True)
        if dlg.exec() != QDialog.Accepted or not dlg.resultado:
            return
        d = dlg.resultado
        proy = Proyecto(nombre=d["nombre"], cliente=d["cliente"], obra=d["obra"],
                        ingeniero=d["ingeniero"], matricula=d["matricula"],
                        logo_path=d["logo_path"])
        ruta, _ = QFileDialog.getSaveFileName(
            self, "Guardar proyecto como…",
            os.path.join(carpeta_por_defecto(), sanear_nombre_archivo(d["nombre"]) + ".json"),
            FILTRO_PROYECTO)
        if not ruta:
            return
        try:
            guardar(proy, ruta)
        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(self, "Proyecto", f"No se pudo crear el proyecto:\n{exc}")
            return
        self.proyecto_abierto.emit(proy, ruta)

    def _abrir_dialogo(self) -> None:
        ruta, _ = QFileDialog.getOpenFileName(
            self, "Abrir proyecto", carpeta_por_defecto(), FILTRO_PROYECTO)
        if ruta:
            self.abrir_ruta(ruta)

    def _abrir_seleccion(self) -> None:
        fila = self.lista.currentRow()
        if 0 <= fila < len(self._rutas):
            self.abrir_ruta(self._rutas[fila])

    def abrir_ruta(self, ruta: str) -> None:
        try:
            proy = cargar(ruta)
        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(self, "Proyecto", f"No se pudo abrir el proyecto:\n{exc}")
            return
        self.proyecto_abierto.emit(proy, ruta)


class VentanaProyecto(QMainWindow):
    """Proyecto abierto: sidebar de fundaciones + editor de la fundación elegida."""

    volver_solicitado = Signal()

    def __init__(self, proyecto: Proyecto, ruta: str) -> None:
        super().__init__()
        self.proyecto = proyecto
        self.ruta = ruta
        self._idx_actual: int | None = None
        self._cerrando_ok = False
        self.setWindowTitle(f"Ingroma Fundar — {proyecto.nombre}")
        self.setWindowIcon(app_icon())
        self.resize(1320, 880)
        if not self.proyecto.fundaciones:
            self.proyecto.fundaciones.append(Fundacion(
                nombre="Fundación 1", campos=ctrl.campos_por_defecto(),
                hipotesis=ctrl.hipotesis_por_defecto()))

        self._paneles: dict[TipoFundacion, QWidget] = {}
        self._panel_grilla: PanelGrilla | None = None
        self._mostrando_grilla = False
        self.panel: QWidget | None = None
        self._construir()
        self._refrescar_lista()
        self._seleccionar(0)

    # ------------------------------------------------------------ construcción
    def _construir(self) -> None:
        menu = self.menuBar().addMenu("Archivo")
        guardar_a = QAction("Guardar", self)
        guardar_a.setShortcut(QKeySequence.Save)
        guardar_a.triggered.connect(self._guardar)
        menu.addAction(guardar_a)
        menu.addAction("Guardar como…", self._guardar_como)
        menu.addSeparator()
        menu.addAction("Datos del proyecto…", self._editar_datos)
        menu.addAction("Exportar informe del proyecto (PDF)", self._exportar_proyecto_pdf)
        menu.addAction("Exportar informe del proyecto (Word)", self._exportar_proyecto_docx)
        menu.addSeparator()
        menu.addAction("Volver a proyectos", self._volver)
        menu.addAction("Salir", self.close)

        central = QWidget()
        raiz = QVBoxLayout(central)
        raiz.setContentsMargins(0, 0, 0, 0)
        raiz.setSpacing(0)
        raiz.addWidget(barra_de_marca())
        raiz.addWidget(self._barra_proyecto())

        cuerpo = QHBoxLayout()
        cuerpo.setContentsMargins(0, 0, 0, 0)
        lateral = QWidget()
        lateral.setFixedWidth(240)
        lat = QVBoxLayout(lateral)
        lat.addWidget(QLabel("<b>Fundaciones</b>"))
        self.lista = QListWidget()
        self.lista.currentRowChanged.connect(self._on_fila)
        lat.addWidget(self.lista, 1)
        fila1, fila2 = QHBoxLayout(), QHBoxLayout()
        for fila, textos in ((fila1, (("+ Agregar", self._agregar), ("Duplicar", self._duplicar))),
                             (fila2, (("Renombrar", self._renombrar), ("Eliminar", self._eliminar)))):
            for texto, accion in textos:
                boton = QPushButton(texto)
                boton.clicked.connect(accion)
                fila.addWidget(boton)
            lat.addLayout(fila)
        lat.addSpacing(10)
        lat.addWidget(QLabel("<b>Proyecto</b>"))
        boton_plano = QPushButton("Plano de fundaciones")
        boton_plano.clicked.connect(self._mostrar_grilla)
        lat.addWidget(boton_plano)
        cuerpo.addWidget(lateral)

        self.pila = QStackedWidget()
        cuerpo.addWidget(self.pila, 1)
        raiz.addLayout(cuerpo, 1)
        self.setCentralWidget(central)

    def _barra_proyecto(self) -> QWidget:
        barra = QWidget()
        barra.setObjectName("statusBar")
        self._lbl_proyecto = QLabel(self.proyecto.nombre)
        self._lbl_proyecto.setStyleSheet("font-size: 15px; font-weight: bold;")
        fila = QHBoxLayout(barra)
        fila.setContentsMargins(16, 6, 16, 6)
        fila.addWidget(self._lbl_proyecto)
        return barra

    def _meta(self) -> dict:
        p = self.proyecto
        return {"proyecto": p.nombre, "cliente": p.cliente, "obra": p.obra,
                "ingeniero": p.ingeniero, "matricula": p.matricula, "logo_path": p.logo_path}

    # ------------------------------------------------ paneles (uno por tipo, a demanda)
    def _panel_para(self, tipo: TipoFundacion) -> QWidget:
        if tipo not in self._paneles:
            if tipo is TipoFundacion.ZAPATA_AISLADA:
                panel = PanelZapata()
            elif tipo is TipoFundacion.BASE_COMBINADA:
                panel = PanelCombinada()
            else:
                panel = PanelEnDesarrollo(tipo)
            panel.set_meta_proyecto(self._meta())
            self.pila.addWidget(panel)
            self._paneles[tipo] = panel
        return self._paneles[tipo]

    def _mostrar_panel(self, tipo: TipoFundacion) -> None:
        self._mostrando_grilla = False
        self.panel = self._panel_para(tipo)
        self.pila.setCurrentWidget(self.panel)

    # ----------------------------------------------- plano de fundaciones (grilla)
    def _nombres_fundaciones(self) -> list[str]:
        return [f.nombre for f in self.proyecto.fundaciones]

    def _mostrar_grilla(self) -> None:
        self._sincronizar_actual()
        if self._panel_grilla is None:
            self._panel_grilla = PanelGrilla(self.proyecto.grilla, self._nombres_fundaciones)
            self.pila.addWidget(self._panel_grilla)
        else:
            self._panel_grilla.refrescar()
        self.pila.setCurrentWidget(self._panel_grilla)
        self._mostrando_grilla = True
        self.lista.blockSignals(True)
        self.lista.setCurrentRow(-1)
        self.lista.blockSignals(False)

    # ------------------------------------------------------------- fundaciones
    def _refrescar_lista(self) -> None:
        self.lista.blockSignals(True)
        self.lista.clear()
        for f in self.proyecto.fundaciones:
            sufijo = "" if f.tipo is TipoFundacion.ZAPATA_AISLADA else f"  [{f.tipo.etiqueta}]"
            self.lista.addItem(f.nombre + sufijo)
        if self._idx_actual is not None and not self._mostrando_grilla:
            self.lista.setCurrentRow(self._idx_actual)
        self.lista.blockSignals(False)

    def _sincronizar_actual(self) -> None:
        """Vuelca al `Fundacion` en memoria los datos que el panel tiene cargados."""
        if (self._idx_actual is None or self._idx_actual >= len(self.proyecto.fundaciones)
                or self.panel is None):
            return
        datos = self.panel.obtener_datos()
        f = self.proyecto.fundaciones[self._idx_actual]
        f.campos, f.hipotesis = datos["campos"], datos["hipotesis"]

    def _seleccionar(self, idx: int) -> None:
        self._sincronizar_actual()
        self._idx_actual = idx
        self.lista.blockSignals(True)
        self.lista.setCurrentRow(idx)
        self.lista.blockSignals(False)
        f = self.proyecto.fundaciones[idx]
        self._mostrar_panel(f.tipo)
        self.panel.cargar_datos(f.campos, f.hipotesis, nombre_fundacion=f.nombre)

    def _on_fila(self, fila: int) -> None:
        if fila >= 0 and (self._mostrando_grilla or fila != self._idx_actual):
            self._seleccionar(fila)

    def _elegir_tipo_fundacion(self) -> TipoFundacion | None:
        dlg = DialogoTipoFundacion(self)
        return dlg.resultado if dlg.exec() == QDialog.Accepted else None

    @staticmethod
    def _por_defecto(tipo: TipoFundacion) -> tuple[dict, list[dict]]:
        if tipo is TipoFundacion.ZAPATA_AISLADA:
            return ctrl.campos_por_defecto(), ctrl.hipotesis_por_defecto()
        if tipo is TipoFundacion.BASE_COMBINADA:
            return ctrl.campos_por_defecto_combinada(), ctrl.hipotesis_por_defecto_combinada()
        return {}, []

    def _agregar(self, tipo: TipoFundacion | None = None) -> None:
        self._sincronizar_actual()
        tipo = tipo or self._elegir_tipo_fundacion()
        if tipo is None:
            return
        campos, hipotesis = self._por_defecto(tipo)
        n = len(self.proyecto.fundaciones) + 1
        self.proyecto.fundaciones.append(Fundacion(
            nombre=f"Fundación {n}", tipo=tipo, campos=campos, hipotesis=hipotesis))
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

    def _renombrar(self, nuevo: str | None = None) -> None:
        if self._idx_actual is None:
            return
        f = self.proyecto.fundaciones[self._idx_actual]
        if nuevo is None:
            nuevo, ok = QInputDialog.getText(self, "Renombrar fundación", "Nombre:", text=f.nombre)
            if not ok:
                return
        nuevo = (nuevo or "").strip()
        if not nuevo:
            return
        viejo, f.nombre = f.nombre, nuevo
        self.proyecto.grilla.renombrar_fundacion(viejo, nuevo)
        self.panel.set_nombre_fundacion(nuevo)
        self._refrescar_lista()

    def _eliminar(self, confirmar: bool = True) -> None:
        if self._idx_actual is None:
            return
        if len(self.proyecto.fundaciones) <= 1:
            QMessageBox.information(self, "Fundaciones",
                                    "El proyecto debe tener al menos una fundación.")
            return
        if confirmar and QMessageBox.question(
                self, "Eliminar", "¿Eliminar la fundación seleccionada?") != QMessageBox.Yes:
            return
        idx = self._idx_actual
        eliminado = self.proyecto.fundaciones[idx].nombre
        del self.proyecto.fundaciones[idx]
        # Si ninguna otra fundación conserva ese nombre, quitarlo del plano.
        if eliminado not in self._nombres_fundaciones():
            self.proyecto.grilla.quitar_fundacion(eliminado)
        self._idx_actual = None      # evita re-sincronizar sobre el índice ya borrado
        self._refrescar_lista()
        self._seleccionar(min(idx, len(self.proyecto.fundaciones) - 1))

    # ------------------------------------------------- proyecto: guardar / datos / exportar
    def _guardar(self, avisar: bool = True) -> bool:
        self._sincronizar_actual()
        try:
            guardar(self.proyecto, self.ruta)
        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(self, "Proyecto", f"No se pudo guardar:\n{exc}")
            return False
        if avisar:
            QMessageBox.information(self, "Proyecto", f"Proyecto guardado en:\n{self.ruta}")
        return True

    def _guardar_como(self) -> None:
        self._sincronizar_actual()
        ruta, _ = QFileDialog.getSaveFileName(
            self, "Guardar proyecto como…",
            os.path.join(os.path.dirname(self.ruta) or carpeta_por_defecto(),
                         sanear_nombre_archivo(self.proyecto.nombre) + ".json"),
            FILTRO_PROYECTO)
        if not ruta:
            return
        try:
            guardar(self.proyecto, ruta)
        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(self, "Proyecto", f"No se pudo guardar:\n{exc}")
            return
        self.ruta = ruta
        QMessageBox.information(self, "Proyecto", f"Proyecto guardado en:\n{ruta}")

    def _editar_datos(self) -> None:
        p = self.proyecto
        dlg = DialogoProyecto(self, "Datos del proyecto", pedir_nombre=False, valores={
            "cliente": p.cliente, "obra": p.obra, "ingeniero": p.ingeniero,
            "matricula": p.matricula, "logo_path": p.logo_path})
        if dlg.exec() != QDialog.Accepted or not dlg.resultado:
            return
        d = dlg.resultado
        p.cliente, p.obra = d["cliente"], d["obra"]
        p.ingeniero, p.matricula, p.logo_path = d["ingeniero"], d["matricula"], d["logo_path"]
        for panel in self._paneles.values():
            panel.set_meta_proyecto(self._meta())

    def _recolectar_resultados_proyecto(self) -> tuple[dict, list[str]]:
        # El informe del proyecto solo sabe armar el de zapatas aisladas (esquemas y vista
        # 3D propios de ese tipo); las bases combinadas se exportan desde su propio panel.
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

    def _pedir_ruta_informe(self, extension: str, filtro: str) -> str:
        ruta, _ = QFileDialog.getSaveFileName(
            self, "Exportar informe del proyecto",
            f"memoria_{sanear_nombre_archivo(self.proyecto.nombre)}.{extension}", filtro)
        return ruta

    def _exportar_proyecto_pdf(self) -> None:
        resultados, errores = self._recolectar_resultados_proyecto()
        if not resultados:
            QMessageBox.critical(
                self, "Exportar", "Ninguna fundación tiene datos válidos:\n" + "\n".join(errores))
            return
        ruta = self._pedir_ruta_informe("pdf", "PDF (*.pdf)")
        if not ruta:
            return
        try:
            memoria_pdf_proyecto(self.proyecto, resultados, ruta)
        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(self, "PDF", f"No se pudo generar el PDF:\n{exc}")
            return
        self._avisar_exportado("PDF", ruta, errores)

    def _exportar_proyecto_docx(self) -> None:
        resultados, errores = self._recolectar_resultados_proyecto()
        if not resultados:
            QMessageBox.critical(
                self, "Exportar", "Ninguna fundación tiene datos válidos:\n" + "\n".join(errores))
            return
        ruta = self._pedir_ruta_informe("docx", "Word (*.docx)")
        if not ruta:
            return
        exportar_docx_con_autoinstall(
            self, lambda: memoria_docx_proyecto(self.proyecto, resultados, ruta),
            exito=lambda: self._avisar_exportado("Word", ruta, errores))

    def _avisar_exportado(self, titulo: str, ruta: str, errores: list[str]) -> None:
        msg = f"Memoria del proyecto guardada en:\n{ruta}"
        if errores:
            msg += "\n\nNo se incluyeron (datos inválidos):\n" + "\n".join(errores)
        QMessageBox.information(self, titulo, msg)

    # ------------------------------------------------------------------ cierre
    def _volver(self) -> None:
        self._sincronizar_actual()
        respuesta = QMessageBox.question(
            self, "Guardar", "¿Guardar los cambios antes de volver?",
            QMessageBox.Yes | QMessageBox.No | QMessageBox.Cancel)
        if respuesta == QMessageBox.Cancel:
            return
        if respuesta == QMessageBox.Yes and not self._guardar(avisar=False):
            return
        self._cerrando_ok = True
        self.volver_solicitado.emit()

    def closeEvent(self, evento) -> None:
        if self._cerrando_ok:
            evento.accept()
            return
        self._sincronizar_actual()
        respuesta = QMessageBox.question(
            self, "Salir", "¿Guardar los cambios antes de salir?",
            QMessageBox.Yes | QMessageBox.No | QMessageBox.Cancel)
        if respuesta == QMessageBox.Cancel or (
                respuesta == QMessageBox.Yes and not self._guardar(avisar=False)):
            evento.ignore()
            return
        evento.accept()


class AplicacionFundar(QObject):
    """Navegación: pantalla de inicio <-> ventana de proyecto."""

    def __init__(self) -> None:
        super().__init__()
        self.inicio: PantallaInicio | None = None
        self.ventana: VentanaProyecto | None = None

    def mostrar_inicio(self) -> None:
        self.inicio = PantallaInicio()
        self.inicio.proyecto_abierto.connect(self.abrir_proyecto)
        self.inicio.show()

    def abrir_proyecto(self, proyecto: Proyecto, ruta: str) -> None:
        self.ventana = VentanaProyecto(proyecto, ruta)
        self.ventana.volver_solicitado.connect(self._volver)
        self.ventana.show()
        if self.inicio is not None:
            self.inicio.close()
            self.inicio = None

    def _volver(self) -> None:
        ventana, self.ventana = self.ventana, None
        self.mostrar_inicio()
        if ventana is not None:
            ventana.close()
