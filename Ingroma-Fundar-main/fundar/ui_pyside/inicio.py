"""Pantalla de entrada (PySide6): lista, crea y abre proyectos. Migración de `PantallaInicio`
de `fundar/ui/proyectos.py`."""

from __future__ import annotations

import os

from PySide6.QtWidgets import (
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from ingro_brand import app_icon

from ..core.proyecto import Proyecto, cargar, carpeta_por_defecto, guardar, listar_proyectos
from .marca import barra_marca
from .proyecto_dialogos import DialogoProyecto
from .ventana_proyecto import VentanaProyecto, sanear_nombre_archivo

_FILTRO = "Proyecto Ingroma Fundar (*.json);;Todos (*.*)"


class PantallaInicio(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("Ingroma Fundar — Proyectos")
        self.setWindowIcon(app_icon())
        self.resize(680, 480)
        self._rutas: list[str] = []
        self.ventana_proyecto: VentanaProyecto | None = None
        self._construir()
        self._refrescar()

    def _construir(self) -> None:
        menu = self.menuBar().addMenu("&Archivo")
        for texto, slot in (("Nuevo proyecto", self._nuevo),
                            ("Abrir proyecto…", self._abrir_dialogo),
                            ("Abrir seleccionado", self._abrir_seleccion)):
            menu.addAction(texto).triggered.connect(lambda _=False, s=slot: s())
        menu.addSeparator()
        menu.addAction("Salir").triggered.connect(self.close)

        self._lista = QListWidget()
        self._lista.itemDoubleClicked.connect(lambda _item: self._abrir_seleccion())
        botones = QHBoxLayout()
        for texto, slot in (("Nuevo proyecto", self._nuevo),
                            ("Abrir proyecto…", self._abrir_dialogo),
                            ("Abrir seleccionado", self._abrir_seleccion)):
            b = QPushButton(texto)
            b.clicked.connect(lambda _=False, s=slot: s())
            botones.addWidget(b)
        botones.addStretch(1)
        titulo = QLabel("Proyectos guardados")
        titulo.setStyleSheet("font-weight: bold;")
        carpeta = QLabel(f"Carpeta: {carpeta_por_defecto()}")
        carpeta.setStyleSheet("color: #6b7280;")

        cuerpo = QWidget()
        lay = QVBoxLayout(cuerpo)
        lay.addWidget(titulo)
        lay.addWidget(self._lista, 1)
        lay.addLayout(botones)
        lay.addWidget(carpeta)

        central = QWidget()
        col = QVBoxLayout(central)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(0)
        col.addWidget(barra_marca(subtitulo="Proyectos de fundaciones"))
        col.addWidget(cuerpo, 1)
        self.setCentralWidget(central)

    def _refrescar(self) -> None:
        self._lista.clear()
        self._rutas = listar_proyectos()
        for ruta in self._rutas:
            self._lista.addItem(os.path.splitext(os.path.basename(ruta))[0])
        if not self._rutas:
            self._lista.addItem("  (todavía no hay proyectos guardados)")

    def _nuevo(self) -> None:
        try:
            from ingro_brand.obras import obra_activa
            obra = obra_activa()  # abierta desde una obra del tablero: los datos vienen cargados
        except ImportError:
            obra = None
        valores = ({"nombre": obra.datos["Obra"], "obra": obra.datos["Obra"], "cliente": obra.datos["Comitente"],
                    "ingeniero": obra.datos["Profesional"]} if obra is not None else None)
        dlg = DialogoProyecto(self, "Nuevo proyecto", valores, pedir_nombre=True)
        if dlg.exec() != DialogoProyecto.Accepted or not dlg.resultado:
            return
        d = dlg.resultado
        proy = Proyecto(nombre=d["nombre"], cliente=d["cliente"], obra=d["obra"],
                        ingeniero=d["ingeniero"], matricula=d["matricula"],
                        logo_path=d["logo_path"])
        inicial = os.path.join(carpeta_por_defecto(), sanear_nombre_archivo(d["nombre"]) + ".json")
        ruta, _ = QFileDialog.getSaveFileName(self, "Guardar proyecto como…", inicial, _FILTRO)
        if not ruta:
            return
        if not os.path.splitext(ruta)[1]:
            ruta += ".json"
        try:
            guardar(proy, ruta)
        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(self, "Proyecto", f"No se pudo crear el proyecto:\n{exc}")
            return
        self._abrir_proyecto(proy, ruta)

    def _abrir_dialogo(self) -> None:
        ruta, _ = QFileDialog.getOpenFileName(
            self, "Abrir proyecto", carpeta_por_defecto(), _FILTRO)
        if ruta:
            self._abrir_ruta(ruta)

    def _abrir_seleccion(self) -> None:
        fila = self._lista.currentRow()
        if 0 <= fila < len(self._rutas):
            self._abrir_ruta(self._rutas[fila])

    def _abrir_ruta(self, ruta: str) -> None:
        try:
            proy = cargar(ruta)
        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(self, "Proyecto", f"No se pudo abrir el proyecto:\n{exc}")
            return
        self._abrir_proyecto(proy, ruta)

    def _abrir_proyecto(self, proy: Proyecto, ruta: str) -> None:
        self.ventana_proyecto = VentanaProyecto(proy, ruta)
        self.ventana_proyecto.al_volver = self._reaparecer
        self.ventana_proyecto.show()
        self.hide()

    def _reaparecer(self) -> None:
        self._refrescar()
        self.show()
