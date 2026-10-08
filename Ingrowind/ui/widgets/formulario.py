"""Formulario de datos de las páginas de Ingrowind: campos de texto y combos con sus valores
por defecto, más el bloque de «viento y terreno» que comparten todas las tipologías (V con
ciudad y categoría de riesgo de la Fig. 1.5-1D, exposición, cerramiento, Kzt y altitud)."""

from __future__ import annotations

from PySide6.QtCore import QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QComboBox,
    QFormLayout,
    QHBoxLayout,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QWidget,
)

from viento102.edificio_sprfv.ciudades_viento import ciudades_disponibles, v_por_ciudad
from viento102.edificio_sprfv.tipos import CategoriaRiesgo

from .. import reglamento
from .visor_pagina import VisorPagina


class Formulario:
    def __init__(self, parent: QWidget, defectos: dict) -> None:
        self.parent = parent
        self.defectos = defectos
        self.edits: dict[str, QLineEdit] = {}
        self.combos: dict[str, QComboBox] = {}
        self._visor: VisorPagina | None = None

    # ------------------------------------------------------------------ campos
    def campo(self, form: QFormLayout, clave: str, etiqueta: str) -> QLineEdit:
        edit = QLineEdit(self.defectos[clave])
        self.edits[clave] = edit
        form.addRow(etiqueta, edit)
        return edit

    def combo(self, form: QFormLayout, clave: str, etiqueta: str, opciones) -> QComboBox:
        combo = QComboBox()
        combo.addItems(list(opciones))
        combo.setCurrentText(self.defectos[clave])
        self.combos[clave] = combo
        form.addRow(etiqueta, combo)
        return combo

    def valores(self) -> dict:
        v = {clave: edit.text() for clave, edit in self.edits.items()}
        v.update({clave: combo.currentText() for clave, combo in self.combos.items()})
        return v

    def restablecer(self) -> None:
        for clave, valor in self.defectos.items():
            if clave in self.edits:
                self.edits[clave].setText(valor)
            elif clave in self.combos:
                self.combos[clave].setCurrentText(valor)

    def conectar_cambios(self, callback, excluir: tuple[str, ...] = ("ciudad",)) -> None:
        for clave, edit in self.edits.items():
            if clave not in excluir:
                edit.textChanged.connect(callback)
        for combo in self.combos.values():
            combo.currentTextChanged.connect(callback)

    # ------------------------------------------------------------ viento y terreno
    def agregar_viento(self, form: QFormLayout, clasificaciones=None,
                      al_cambiar_clasificacion=None) -> None:
        """V, ciudad, categoría de riesgo, botones de mapa/reglamento, exposición,
        cerramiento (si ``clasificaciones`` no es None), Kzt y altitud. Elegir ciudad completa V (Fig. 1.5-1D, Art. 1.5.1); para
        otras localidades el reglamento no trae V y el mapa real se muestra con el botón."""
        self.campo(form, "v", "Velocidad básica del viento V [m/s]")
        self.combo(form, "ciudad", "Ciudad (Fig. 1.5-1D, opcional)",
                   ["(Personalizado)"] + ciudades_disponibles())
        self.combo(form, "categoria_riesgo", "Categoría de Riesgo (Art. 1.14)",
                   ["I", "II", "III", "IV"])
        self.combos["ciudad"].currentTextChanged.connect(self._on_ciudad_o_riesgo)
        self.combos["categoria_riesgo"].currentTextChanged.connect(self._on_ciudad_o_riesgo)
        botones = QHBoxLayout()
        mapa = QPushButton("Ver mapa de viento")
        mapa.clicked.connect(self.ver_mapa_viento)
        completo = QPushButton("Ver reglamento completo")
        completo.clicked.connect(self.ver_reglamento_completo)
        botones.addWidget(mapa)
        botones.addWidget(completo)
        form.addRow(botones)
        self.combo(form, "exposicion", "Categoría de exposición", ["B", "C", "D"])
        if clasificaciones is not None:
            self.combo(form, "clasificacion", "Clasificación de cerramiento", clasificaciones)
            if al_cambiar_clasificacion is not None:
                self.combos["clasificacion"].currentTextChanged.connect(al_cambiar_clasificacion)
        self.campo(form, "kzt", "Factor topográfico Kzt (1,0 = sin efectos)")
        self.campo(form, "altitud", "Altitud del terreno s.n.m. [m]")

    def _on_ciudad_o_riesgo(self, *_args) -> None:
        ciudad = self.combos["ciudad"].currentText()
        if ciudad == "(Personalizado)":
            return
        categoria = CategoriaRiesgo[self.combos["categoria_riesgo"].currentText()]
        self.edits["v"].setText(f"{v_por_ciudad(ciudad, categoria):.1f}")

    def ver_mapa_viento(self) -> None:
        pagina = reglamento.pagina_de_mapa(self.combos["ciudad"].currentText(),
                                           self.combos["categoria_riesgo"].currentText())
        try:
            imagen = reglamento.renderizar_pagina(pagina, dpi=150)
        except reglamento.ReglamentoNoDisponible as exc:
            QMessageBox.critical(self.parent, "Reglamento", str(exc))
            return
        self._visor = VisorPagina(imagen, f"CIRSOC 102-25 — página {pagina}", self.parent)
        self._visor.show()

    def ver_reglamento_completo(self) -> None:
        if not reglamento.RUTA_REGLAMENTO.exists():
            QMessageBox.critical(self.parent, "Reglamento",
                                 f"No está el archivo:\n{reglamento.RUTA_REGLAMENTO}")
            return
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(reglamento.RUTA_REGLAMENTO)))
