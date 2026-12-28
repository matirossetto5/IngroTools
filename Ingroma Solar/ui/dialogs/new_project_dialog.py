"""Diálogo para crear un proyecto nuevo: datos del sitio, tipo de
instalación y cliente asociado."""

from __future__ import annotations

from datetime import datetime
from uuid import uuid4

from ingro_brand.numeros import CampoDecimal
from pydantic import ValidationError
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QVBoxLayout,
)

from engine.errors import describe_error
from engine.models.enums import CountryCode, InstallationType
from engine.models.project import Project
from engine.models.site import Site
from ui.widgets.map_picker import DEFAULT_LATITUDE, DEFAULT_LONGITUDE, MapPicker
from ui.widgets.site_weather_panel import SiteWeatherPanel

INSTALLATION_TYPE_LABELS = {
    InstallationType.RESIDENTIAL: "Residencial",
    InstallationType.COMMERCIAL_INDUSTRIAL: "Comercial/Industrial",
    InstallationType.UTILITY_SCALE: "Utility-scale",
    InstallationType.OFF_GRID: "Aislado (off-grid)",
    InstallationType.HYBRID: "Híbrido",
}


class NewProjectDialog(QDialog):
    def __init__(self, parent=None, *, project: Project | None = None, client_name: str = "", state=None):
        super().__init__(parent)
        self._editing_project = project
        self.setWindowTitle("Editar proyecto" if project else "Nuevo proyecto")
        self.setMinimumWidth(640)

        self.project_name_edit = QLineEdit()
        self.client_name_edit = QLineEdit()
        self.installation_type_combo = QComboBox()
        for installation_type, label in INSTALLATION_TYPE_LABELS.items():
            self.installation_type_combo.addItem(label, installation_type)

        self.site_name_edit = QLineEdit()
        self.latitude_spin = _degree_spin(-90, 90)
        self.latitude_spin.setValue(DEFAULT_LATITUDE)
        self.longitude_spin = _degree_spin(-180, 180)
        self.longitude_spin.setValue(DEFAULT_LONGITUDE)
        self.altitude_spin = CampoDecimal()
        self.altitude_spin.setRange(-500, 6000)
        self.altitude_spin.setDecimals(1)
        self.altitude_spin.setSuffix(" m")

        self.country_combo = QComboBox()
        for country in CountryCode:
            self.country_combo.addItem(country.label, country)

        form = QFormLayout()
        form.addRow("Nombre del proyecto", self.project_name_edit)
        form.addRow("Cliente", self.client_name_edit)
        form.addRow("Tipo de instalación", self.installation_type_combo)
        form.addRow("Nombre del sitio", self.site_name_edit)
        form.addRow("Altitud", self.altitude_spin)
        form.addRow("País", self.country_combo)

        self.map_picker = MapPicker()
        self.map_picker.location_changed.connect(self._on_map_location_changed)
        map_group = QGroupBox("Ubicación (elegí en el mapa o tipeá las coordenadas)")
        map_layout = QVBoxLayout(map_group)
        map_layout.addWidget(self.map_picker)
        coords_row = QHBoxLayout()
        coords_row.addWidget(QLabel("Latitud"))
        coords_row.addWidget(self.latitude_spin)
        coords_row.addWidget(QLabel("Longitud"))
        coords_row.addWidget(self.longitude_spin)
        map_layout.addLayout(coords_row)

        self.weather_panel = SiteWeatherPanel(state=state)
        map_layout.addWidget(self.weather_panel)

        self.latitude_spin.valueChanged.connect(self._on_spin_changed)
        self.longitude_spin.valueChanged.connect(self._on_spin_changed)

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self._on_accept)
        buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(map_group)
        layout.addWidget(buttons)

        self.project: Project | None = None
        self.client_name: str = ""

        if project is not None:
            self._load_from_project(project, client_name)

        self._request_weather()

    def _load_from_project(self, project: Project, client_name: str) -> None:
        self.project_name_edit.setText(project.name)
        self.client_name_edit.setText(client_name)
        index = self.installation_type_combo.findData(project.installation_type)
        if index >= 0:
            self.installation_type_combo.setCurrentIndex(index)
        self.site_name_edit.setText(project.site.name)
        self.latitude_spin.setValue(project.site.latitude)
        self.longitude_spin.setValue(project.site.longitude)
        self.altitude_spin.setValue(project.site.altitude_m)
        country_index = self.country_combo.findData(project.site.country)
        if country_index >= 0:
            self.country_combo.setCurrentIndex(country_index)
        self.map_picker.set_coordinates(project.site.latitude, project.site.longitude, zoom=14)

    def _on_map_location_changed(self, lat: float, lng: float) -> None:
        self.latitude_spin.blockSignals(True)
        self.longitude_spin.blockSignals(True)
        self.latitude_spin.setValue(lat)
        self.longitude_spin.setValue(lng)
        self.latitude_spin.blockSignals(False)
        self.longitude_spin.blockSignals(False)
        self._request_weather()

    def _on_spin_changed(self, _value: float) -> None:
        self.map_picker.set_coordinates(self.latitude_spin.value(), self.longitude_spin.value())
        self._request_weather()

    def _request_weather(self) -> None:
        site = Site(
            name="—",
            latitude=self.latitude_spin.value(),
            longitude=self.longitude_spin.value(),
            altitude_m=self.altitude_spin.value(),
            country=self.country_combo.currentData(),
        )
        self.weather_panel.request(site)

    def _on_accept(self) -> None:
        try:
            site = Site(
                name=self.site_name_edit.text().strip() or "Sitio sin nombre",
                latitude=self.latitude_spin.value(),
                longitude=self.longitude_spin.value(),
                altitude_m=self.altitude_spin.value(),
                country=self.country_combo.currentData(),
            )
            edited = {
                "name": self.project_name_edit.text().strip(),
                "client_name": self.client_name_edit.text().strip() or None,
                "installation_type": self.installation_type_combo.currentData(),
                "site": site,
            }
            if self._editing_project is not None:
                # Se parte del proyecto existente para no perder lo que este
                # diálogo no edita (facturas, curva de carga, consumo, notas...).
                self.project = Project.model_validate(
                    {**self._editing_project.model_dump(), **edited, "site": site.model_dump()}
                )
            else:
                self.project = Project(id=uuid4(), created_at=datetime.now(), **edited)  # noqa: DTZ005
        except ValidationError as exc:
            QMessageBox.critical(self, "Revisá los datos", describe_error(exc))
            return

        if not self.project.name:
            QMessageBox.warning(self, "Falta el nombre", "El proyecto necesita un nombre.")
            self.project = None
            return

        self.client_name = self.client_name_edit.text().strip()
        self.accept()

    def done(self, result: int) -> None:
        # Las descargas de clima en curso no deben escribir en un diálogo cerrado.
        self.weather_panel.shutdown()
        super().done(result)


def _degree_spin(min_value: float, max_value: float) -> CampoDecimal:
    spin = CampoDecimal()
    spin.setRange(min_value, max_value)
    spin.setDecimals(5)
    spin.setSuffix(" °")
    return spin
