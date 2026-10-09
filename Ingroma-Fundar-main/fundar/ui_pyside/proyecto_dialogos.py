"""Diálogos de la gestión de proyectos (versión Qt de `_DialogoProyecto` y
`_DialogoTipoFundacion` de `fundar/ui/proyectos.py`)."""

from __future__ import annotations

from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QRadioButton,
    QVBoxLayout,
    QWidget,
)

from ..core.proyecto import TipoFundacion


class DialogoProyecto(QDialog):
    """Datos de portada de un proyecto (nombre opcional, cliente, obra, profesional,
    matrícula, logo). `resultado` queda en None si se cancela."""

    def __init__(self, parent: QWidget | None, titulo: str, valores: dict | None = None,
                 pedir_nombre: bool = True) -> None:
        super().__init__(parent)
        self.setWindowTitle(titulo)
        self.resultado: dict | None = None
        valores = valores or {}
        campos = [("nombre", "Nombre del proyecto")] if pedir_nombre else []
        campos += [("cliente", "Cliente"), ("obra", "Obra"),
                   ("ingeniero", "Ingeniero / profesional"), ("matricula", "Matrícula")]
        form = QFormLayout()
        self._edits: dict[str, QLineEdit] = {}
        for clave, etiqueta in campos:
            edit = QLineEdit(valores.get(clave, ""))
            edit.setMinimumWidth(280)
            self._edits[clave] = edit
            form.addRow(etiqueta + ":", edit)
        self._logo = QLineEdit(valores.get("logo_path", ""))
        self._logo.setReadOnly(True)
        elegir = QPushButton("Elegir…")
        elegir.clicked.connect(self._elegir_logo)
        fila = QHBoxLayout()
        fila.addWidget(self._logo, 1)
        fila.addWidget(elegir)
        form.addRow("Logo (opcional):", fila)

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
            self._logo.setText(ruta)

    def _aceptar(self) -> None:
        datos = {clave: e.text().strip() for clave, e in self._edits.items()}
        datos["logo_path"] = self._logo.text().strip()
        if "nombre" in datos and not datos["nombre"]:
            QMessageBox.critical(self, "Proyecto", "El nombre del proyecto no puede estar vacío.")
            return
        self.resultado = datos
        self.accept()


class DialogoTipoFundacion(QDialog):
    """Selector del tipo de fundación a agregar. `resultado` queda en None si se cancela."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Tipo de fundación")
        self.resultado: TipoFundacion | None = None
        layout = QVBoxLayout(self)
        titulo = QLabel("Elegí el tipo de fundación a calcular:")
        titulo.setStyleSheet("font-weight: bold;")
        layout.addWidget(titulo)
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
        for tipo, radio in self._radios.items():
            if radio.isChecked():
                self.resultado = tipo
        self.accept()
