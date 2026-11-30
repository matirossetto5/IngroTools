"""Datos de la empresa para el encabezado y el pie de la propuesta comercial
y de la memoria técnica. Se guardan en un archivo junto a la base de datos y
valen para todos los proyectos."""

from __future__ import annotations

import base64
import mimetypes
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap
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
    QVBoxLayout,
    QWidget,
)

from engine.reports.company import CompanyProfile

MAX_LOGO_BYTES = 1_000_000


class CompanyDialog(QDialog):
    def __init__(self, company: CompanyProfile, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Datos de la empresa")
        self.setMinimumWidth(520)
        self._logo_data_uri = company.logo_data_uri

        intro = QLabel(
            "Aparecen en el encabezado y el pie de las propuestas comerciales y de la memoria técnica. "
            "Valen para todos los proyectos."
        )
        intro.setWordWrap(True)

        self.name_edit = QLineEdit(company.name)
        self.address_edit = QLineEdit(company.address)
        self.phone_edit = QLineEdit(company.phone)
        self.email_edit = QLineEdit(company.email)
        self.website_edit = QLineEdit(company.website)
        self.tax_id_edit = QLineEdit(company.tax_id)
        self.tax_id_edit.setPlaceholderText("30-12345678-9")
        self.professional_edit = QLineEdit(company.professional)
        self.professional_edit.setPlaceholderText("Ing. Nombre Apellido — Mat. 1234")

        self.logo_preview = QLabel()
        self.logo_preview.setMinimumHeight(48)
        self.logo_preview.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        choose = QPushButton("Elegir logo…")
        choose.clicked.connect(self._choose_logo)
        clear = QPushButton("Usar el de Ingroma")
        clear.clicked.connect(self._clear_logo)
        logo_row = QWidget()
        row = QHBoxLayout(logo_row)
        row.setContentsMargins(0, 0, 0, 0)
        row.addWidget(self.logo_preview, stretch=1)
        row.addWidget(choose)
        row.addWidget(clear)
        self._refresh_logo_preview()

        form = QFormLayout()
        form.addRow("Nombre", self.name_edit)
        form.addRow("Dirección", self.address_edit)
        form.addRow("Teléfono", self.phone_edit)
        form.addRow("Correo", self.email_edit)
        form.addRow("Sitio web", self.website_edit)
        form.addRow("CUIT", self.tax_id_edit)
        form.addRow("Profesional y matrícula", self.professional_edit)
        form.addRow("Logo", logo_row)

        buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self._on_accept)
        buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.addWidget(intro)
        layout.addLayout(form)
        layout.addWidget(buttons)
        self.company: CompanyProfile | None = None

    def _choose_logo(self) -> None:
        path_str, _ = QFileDialog.getOpenFileName(self, "Elegir logo", "", "Imágenes (*.png *.jpg *.jpeg *.svg)")
        if path_str:
            self.set_logo_file(Path(path_str))

    def set_logo_file(self, path: Path) -> bool:
        try:
            data = path.read_bytes()
        except OSError as exc:
            QMessageBox.critical(self, "No se pudo leer el logo", str(exc))
            return False
        if len(data) > MAX_LOGO_BYTES:
            QMessageBox.warning(self, "Logo muy pesado", "Elegí una imagen de menos de 1 MB.")
            return False
        mime = mimetypes.guess_type(path.name)[0] or "image/png"
        self._logo_data_uri = f"data:{mime};base64,{base64.b64encode(data).decode('ascii')}"
        self._refresh_logo_preview()
        return True

    def _clear_logo(self) -> None:
        self._logo_data_uri = None
        self._refresh_logo_preview()

    def _refresh_logo_preview(self) -> None:
        if not self._logo_data_uri:
            self.logo_preview.setPixmap(QPixmap())
            self.logo_preview.setText("(logo de Ingroma)")
            return
        pixmap = QPixmap()
        try:
            pixmap.loadFromData(base64.b64decode(self._logo_data_uri.split(",", 1)[1]))
        except (ValueError, IndexError):
            pass
        if pixmap.isNull():
            self.logo_preview.setText("(logo cargado)")
        else:
            self.logo_preview.setPixmap(pixmap.scaledToHeight(44, Qt.SmoothTransformation))

    def _on_accept(self) -> None:
        name = self.name_edit.text().strip()
        if not name:
            QMessageBox.warning(self, "Falta el nombre", "La empresa necesita un nombre.")
            return
        self.company = CompanyProfile(
            name=name,
            logo_data_uri=self._logo_data_uri,
            address=self.address_edit.text().strip(),
            phone=self.phone_edit.text().strip(),
            email=self.email_edit.text().strip(),
            website=self.website_edit.text().strip(),
            tax_id=self.tax_id_edit.text().strip(),
            professional=self.professional_edit.text().strip(),
        )
        self.accept()
