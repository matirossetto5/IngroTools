"""Barra de identificación (Obra / Comitente / Profesional), compartida por
todas las pestañas: sus datos encabezan la memoria de cálculo de cada una.
Equivale a los tres campos de identificación de la GUI Tkinter original."""

from __future__ import annotations

from PySide6.QtWidgets import QHBoxLayout, QLabel, QLineEdit, QWidget


class IdentificacionBar(QWidget):
    CAMPOS = (("Obra", "Ej.: Nave industrial 2"), ("Comitente", "Cliente"),
              ("Profesional", "Responsable del cálculo"))

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("identificacionBar")
        self._edits: dict[str, QLineEdit] = {}
        layout = QHBoxLayout(self)
        layout.setContentsMargins(16, 6, 16, 6)
        layout.setSpacing(8)
        for etiqueta, ayuda in self.CAMPOS:
            layout.addWidget(QLabel(etiqueta))
            edit = QLineEdit()
            edit.setPlaceholderText(ayuda)
            self._edits[etiqueta] = edit
            layout.addWidget(edit, 1)

    def datos(self) -> dict[str, str]:
        """Etiqueta -> texto ingresado. Las memorias omiten los vacíos."""
        return {etiqueta: edit.text().strip() for etiqueta, edit in self._edits.items()}

    def establecer(self, datos: dict[str, str]) -> None:
        """Restaura los campos (al abrir un archivo de datos); lo que falta se vacía."""
        for etiqueta, edit in self._edits.items():
            edit.setText(str(datos.get(etiqueta, "")))
