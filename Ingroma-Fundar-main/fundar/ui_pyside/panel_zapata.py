"""Panel de una zapata aislada: las cinco pestañas (Cargas, Geometría y datos, Vista 3D,
Cómputos, Informe) más la barra de estado, sobre un `EstadoFundacion` propio.

Es el equivalente Qt de `fundar.ui.app.FundarApp` dentro de un proyecto: la ventana de
proyecto lo embebe una sola vez y lo repuebla con los datos de la fundación elegida
(`cargar_datos`), igual que la Tkinter. Implementa la misma interfaz mínima común a los
paneles de fundación: `obtener_datos`, `cargar_datos`, `set_meta_proyecto`."""

from __future__ import annotations

from PySide6.QtWidgets import QHBoxLayout, QLabel, QTabWidget, QVBoxLayout, QWidget

from .estado import ERROR, FALLA, OK, EstadoFundacion
from .pages.cargas_page import CargasPage
from .pages.computos_page import ComputosPage
from .pages.datos_page import DatosPage
from .pages.informe_page import InformePage
from .pages.vista3d_page import Vista3DPage


class PanelZapata(QWidget):
    def __init__(self, estado: EstadoFundacion | None = None,
                 parent: QWidget | None = None) -> None:
        super().__init__(parent)
        # Estado compartido: todas las pestañas leen/escriben los mismos datos y
        # ven el mismo resultado (ver estado.py).
        self.estado = estado or EstadoFundacion()
        self.tabs = QTabWidget()
        self.tabs.addTab(CargasPage(self.estado), "Cargas")
        self.tabs.addTab(DatosPage(self.estado), "Geometría y datos")
        self.tabs.addTab(Vista3DPage(self.estado), "Vista 3D")
        self.tabs.addTab(ComputosPage(self.estado), "Cómputos")
        self.tabs.addTab(InformePage(self.estado), "Informe")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self.tabs)
        layout.addWidget(self._build_barra_estado())
        self.estado.resultado_cambiado.connect(self._actualizar_barra_estado)
        self.estado.recalcular()

    # ----------------------------------------------- interfaz común de paneles
    def obtener_datos(self) -> dict:
        return {"campos": dict(self.estado.campos),
                "hipotesis": [dict(h) for h in self.estado.hipotesis]}

    def cargar_datos(self, campos: dict, hipotesis: list[dict],
                     nombre_fundacion: str | None = None) -> None:
        if nombre_fundacion is not None:
            self.estado.nombre_fundacion = nombre_fundacion
        self.estado.reemplazar(campos, hipotesis)

    def set_nombre_fundacion(self, nombre: str) -> None:
        self.estado.nombre_fundacion = nombre

    def set_meta_proyecto(self, meta: dict) -> None:
        self.estado.meta_proyecto = dict(meta)

    # ------------------------------------------------------------ barra de estado
    def _build_barra_estado(self) -> QWidget:
        barra = QWidget()
        barra.setObjectName("statusBar")
        self._lbl_estado = QLabel("")
        self._lbl_estado.setStyleSheet("font-size: 14px; font-weight: bold;")
        self._lbl_detalle = QLabel("")
        self._lbl_detalle.setStyleSheet("color: #6b7280;")
        fila = QHBoxLayout(barra)
        fila.setContentsMargins(16, 6, 16, 6)
        fila.addWidget(self._lbl_estado)
        fila.addWidget(self._lbl_detalle, 1)
        return barra

    def _actualizar_barra_estado(self) -> None:
        e = self.estado
        color = {OK: "#15803d", FALLA: "#b91c1c", ERROR: "#b91c1c"}.get(e.nivel_estado, "#6b7280")
        self._lbl_estado.setText(e.texto_estado)
        self._lbl_estado.setStyleSheet(f"font-size: 14px; font-weight: bold; color: {color};")
        self._lbl_detalle.setText(e.mensaje)
