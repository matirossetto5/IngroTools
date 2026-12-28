from __future__ import annotations

from ingro_brand.cierre import puede_cerrarse
from ingro_brand.ventana import barra_marca
from PySide6.QtWidgets import QMainWindow, QTabWidget, QVBoxLayout, QWidget

from ui.branding import app_icon
from ui.pages.catalog_page import CatalogPage
from ui.pages.climate_page import ClimatePage
from ui.pages.design_page import DesignPage
from ui.pages.projects_page import ProjectsPage
from ui.pages.quick_page import QuickPage
from ui.state import AppState
from ui.widgets.forms import compact_forms


class MainWindow(QMainWindow):
    def __init__(self, state: AppState):
        super().__init__()
        self._state = state
        self.setWindowTitle("Ingroma Solar")
        self.setWindowIcon(app_icon())
        self.resize(1000, 800)

        self.tabs = QTabWidget()
        self.quick_page = QuickPage(state)
        self.projects_page = ProjectsPage(state)
        self.design_page = DesignPage(state)
        self.climate_page = ClimatePage(state)
        self.catalog_page = CatalogPage(state)
        self.tabs.addTab(self.quick_page, "Asistente rápido")
        self.tabs.addTab(self.projects_page, "Proyectos")
        self.tabs.addTab(self.design_page, "Diseño")
        self.tabs.addTab(self.climate_page, "Clima")
        self.tabs.addTab(self.catalog_page, "Catálogo")
        for page in (self.projects_page, self.design_page, self.climate_page):
            compact_forms(page)

        self.projects_page.project_opened.connect(self._on_project_opened)
        self.quick_page.project_created.connect(lambda *_: self.projects_page.refresh())
        self.quick_page.open_requested.connect(self._on_project_opened)
        self.projects_page.quick_requested.connect(self._on_quick_requested)
        self.projects_page.project_edited.connect(self._on_project_edited)
        self.projects_page.project_deleted.connect(self._on_project_deleted)
        self.projects_page.database_imported.connect(self._on_database_imported)

        central = QWidget()
        layout = QVBoxLayout(central)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(barra_marca("Ingroma Solar", "Instalaciones fotovoltaicas"))
        layout.addWidget(self.tabs)
        self.setCentralWidget(central)

    def closeEvent(self, event) -> None:
        # Diseño se guarda solo, con una pequeña demora después de cada cambio: lo último que se tocó no se pierde al
        # cerrar la ventana. Lo único que se puede perder es una propuesta del asistente sin guardar como proyecto.
        self.design_page.flush_design_inputs()
        event.setAccepted(puede_cerrarse(
            self, self.quick_page.has_unsaved_proposal(), lambda: self.quick_page.save_as_project() is not None,
            "La propuesta del asistente rápido no está guardada.", "¿Guardarla como proyecto antes de cerrar?"))

    def _on_project_opened(self, project, client_id) -> None:
        self._state.select_project(project, client_id)
        self.design_page.load_project()
        self.climate_page.set_project(project)
        self.tabs.setCurrentWidget(self.design_page)

    def _on_quick_requested(self, project, client_id) -> None:
        if self.quick_page.load_project(project, client_id):
            self.tabs.setCurrentWidget(self.quick_page)

    def _on_project_edited(self, project, client_id) -> None:
        current = self._state.current_project
        if current is not None and current.id == project.id:
            # El proyecto editado es el que está abierto en Diseño: se
            # actualiza el sitio/nombre en memoria sin perder el progreso
            # del diseño en curso (panel/inversor elegidos, dimensionamiento, etc.).
            self._state.current_project = project
            self._state.current_client_id = client_id
            self.design_page.refresh_project_header()
            self.climate_page.set_project(project)

    def _on_project_deleted(self, project_id) -> None:
        current = self._state.current_project
        if current is not None and current.id == project_id:
            # Sin esto, Diseño seguía mostrando el proyecto borrado y, al tocar el
            # consumo, lo volvía a guardar en la base (lo "resucitaba").
            self._state.close_project()
            self.design_page.load_project()
            self.climate_page.set_project(None)

    def _on_database_imported(self) -> None:
        self.catalog_page.refresh()
        self.design_page.refresh_catalog()
