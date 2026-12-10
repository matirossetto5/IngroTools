"""Diálogo «Datos de la obra» que se pide al exportar una memoria a PDF (carátula y membrete). Recuerda los
últimos valores con QSettings, así no hay que volver a escribirlos en cada exportación."""

from __future__ import annotations

from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QDialog, QDialogButtonBox, QFormLayout, QLabel, QLineEdit, QVBoxLayout, QWidget

from reportes.documento_pdf import DatosProyecto

CAMPOS = (("obra", "Obra"), ("comitente", "Comitente"), ("ubicacion", "Ubicación"),
          ("calculista", "Calculista"), ("revision", "Revisión"))


def _ajustes() -> QSettings:
    return QSettings("INGROMA", "Ingrowind")


def ultimos_datos() -> DatosProyecto:
    ajustes = _ajustes()
    valores = {clave: str(ajustes.value(f"proyecto/{clave}", "") or "") for clave, _ in CAMPOS}
    valores["revision"] = valores["revision"] or "0"
    return DatosProyecto(**valores)


class DialogoDatosProyecto(QDialog):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Datos de la obra")
        self.setMinimumWidth(420)
        previos = ultimos_datos()
        self.campos: dict[str, QLineEdit] = {}
        form = QFormLayout()
        for clave, etiqueta in CAMPOS:
            edit = QLineEdit(getattr(previos, clave))
            self.campos[clave] = edit
            form.addRow(etiqueta, edit)
        ayuda = QLabel("Van en la carátula y el membrete de la memoria. Se pueden dejar vacíos.")
        ayuda.setWordWrap(True)
        ayuda.setStyleSheet("color: #64738a;")
        botones = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        botones.button(QDialogButtonBox.Ok).setText("Continuar")
        botones.button(QDialogButtonBox.Cancel).setText("Cancelar")
        botones.accepted.connect(self.accept)
        botones.rejected.connect(self.reject)
        lay = QVBoxLayout(self)
        lay.addWidget(ayuda)
        lay.addLayout(form)
        lay.addWidget(botones)

    def datos(self) -> DatosProyecto:
        valores = {clave: edit.text().strip() for clave, edit in self.campos.items()}
        valores["revision"] = valores["revision"] or "0"
        return DatosProyecto(**valores)

    def accept(self) -> None:
        ajustes = _ajustes()
        for clave, edit in self.campos.items():
            ajustes.setValue(f"proyecto/{clave}", edit.text().strip())
        super().accept()


def pedir_datos_proyecto(parent: QWidget | None = None) -> DatosProyecto | None:
    """Datos de la obra de la barra de identificación de la ventana (la misma en todas las herramientas); sin
    barra (p. ej. una pestaña abierta suelta) se pregunta en un diálogo. None si el usuario cancela."""
    from ingro_brand.ventana import proyecto_activo
    activo = proyecto_activo()
    if activo is not None:
        return activo
    dialogo = DialogoDatosProyecto(parent)
    return dialogo.datos() if dialogo.exec() == QDialog.Accepted else None
