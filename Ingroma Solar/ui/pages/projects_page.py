"""Pestaña de gestión de proyectos: tablero visual con tarjetas, búsqueda y
filtros, más creación y apertura de proyectos (CRM básico de la Etapa 11)."""

from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QComboBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from engine.storage.client import Client
from ui.dialogs.new_project_dialog import INSTALLATION_TYPE_LABELS, NewProjectDialog
from ui.state import AppState
from ingro_brand.flow_layout import FlowLayout
from ui.widgets.project_card import STATUS_LABELS, ProjectCard

_ALL_TYPES = "__all_types__"
_ALL_STATUSES = "__all_statuses__"


class ProjectsPage(QWidget):
    project_opened = Signal(object, object)  # (Project, client_id | None)
    project_edited = Signal(object, object)  # (Project, client_id | None)

    def __init__(self, state: AppState, parent=None):
        super().__init__(parent)
        self._state = state
        self._records = []
        self._cards: dict = {}
        self._selected_id = None

        header = QLabel("Tablero de proyectos")
        header.setObjectName("pageHeader")
        subheader = QLabel("Elegí un proyecto para abrirlo en Diseño, o creá uno nuevo.")
        subheader.setObjectName("pageSubheader")

        self.search_edit = QLineEdit()
        self.search_edit.setPlaceholderText("Buscar por nombre de proyecto o cliente…")
        self.search_edit.textChanged.connect(self._apply_filters)

        self.type_filter = QComboBox()
        self.type_filter.addItem("Todos los tipos", _ALL_TYPES)
        for installation_type, label in INSTALLATION_TYPE_LABELS.items():
            self.type_filter.addItem(label, installation_type)
        self.type_filter.currentIndexChanged.connect(self._apply_filters)

        self.status_filter = QComboBox()
        self.status_filter.addItem("Todos los estados", _ALL_STATUSES)
        for status, label in STATUS_LABELS.items():
            self.status_filter.addItem(label, status)
        self.status_filter.currentIndexChanged.connect(self._apply_filters)

        new_button = QPushButton("+ Nuevo proyecto")
        new_button.setObjectName("primaryButton")
        new_button.clicked.connect(self._create_project)
        open_button = QPushButton("Abrir en Diseño")
        open_button.clicked.connect(self._open_selected)
        edit_button = QPushButton("Editar")
        edit_button.clicked.connect(self._edit_selected)
        delete_button = QPushButton("Eliminar")
        delete_button.setObjectName("dangerButton")
        delete_button.clicked.connect(self._delete_selected)
        refresh_button = QPushButton("Actualizar")
        refresh_button.clicked.connect(self.refresh)

        filters_row = QHBoxLayout()
        filters_row.addWidget(self.search_edit, stretch=2)
        filters_row.addWidget(self.type_filter, stretch=1)
        filters_row.addWidget(self.status_filter, stretch=1)

        toolbar = QHBoxLayout()
        toolbar.addWidget(new_button)
        toolbar.addWidget(open_button)
        toolbar.addWidget(edit_button)
        toolbar.addWidget(delete_button)
        toolbar.addStretch()
        toolbar.addWidget(refresh_button)

        self.board = QWidget()
        self.board_layout = FlowLayout(self.board, margin=4, h_spacing=14, v_spacing=14)

        self.empty_label = QLabel("Todavía no hay proyectos. Creá el primero con «+ Nuevo proyecto».")
        self.empty_label.setObjectName("emptyStateLabel")

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(self.board)

        layout = QVBoxLayout(self)
        layout.addWidget(header)
        layout.addWidget(subheader)
        layout.addLayout(filters_row)
        layout.addLayout(toolbar)
        layout.addWidget(self.empty_label)
        layout.addWidget(scroll, stretch=1)

        self.refresh()

    def refresh(self) -> None:
        self._records = self._state.repository.list_projects()
        self._selected_id = None
        self._rebuild_board()

    def _rebuild_board(self) -> None:
        while self.board_layout.count():
            item = self.board_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()
        self._cards = {}

        for record in self._records:
            type_label = INSTALLATION_TYPE_LABELS.get(
                record.project.installation_type, record.project.installation_type.value
            )
            client_name = self._client_name(record.client_id)
            card = ProjectCard(record, type_label, client_name)
            card.clicked.connect(lambda r=record: self._select(r))
            card.opened.connect(lambda r=record: self._open(r))
            self.board_layout.addWidget(card)
            self._cards[record.project.id] = card

        self._apply_filters()

    def _apply_filters(self) -> None:
        query = self.search_edit.text().strip().lower()
        type_value = self.type_filter.currentData()
        status_value = self.status_filter.currentData()

        visible_count = 0
        for record in self._records:
            card = self._cards.get(record.project.id)
            if card is None:
                continue
            matches_query = (
                not query
                or query in record.project.name.lower()
                or query in self._client_name(record.client_id).lower()
            )
            matches_type = type_value == _ALL_TYPES or record.project.installation_type == type_value
            matches_status = status_value == _ALL_STATUSES or record.status == status_value
            visible = matches_query and matches_type and matches_status
            card.setVisible(visible)
            if visible:
                visible_count += 1

        self.empty_label.setVisible(visible_count == 0)
        if self._records and visible_count == 0:
            self.empty_label.setText("Ningún proyecto coincide con la búsqueda o los filtros.")
        else:
            self.empty_label.setText("Todavía no hay proyectos. Creá el primero con «+ Nuevo proyecto».")

    def _client_name(self, client_id) -> str:
        if client_id is None:
            return "—"
        try:
            return self._state.repository.get_client(client_id).name
        except KeyError:
            return "—"

    def _create_project(self) -> None:
        dialog = NewProjectDialog(self)
        if dialog.exec() != NewProjectDialog.Accepted or dialog.project is None:
            return

        client_id = None
        if dialog.client_name:
            client = self._state.repository.add_client(Client(name=dialog.client_name))
            client_id = client.id

        self._state.repository.save_project(dialog.project, client_id=client_id)
        self.refresh()

    def _edit_selected(self) -> None:
        record = self._selected_record()
        if record is None:
            QMessageBox.information(self, "Nada seleccionado", "Elegí un proyecto del tablero primero.")
            return

        client_name = self._client_name(record.client_id)
        if client_name == "—":
            client_name = ""
        dialog = NewProjectDialog(self, project=record.project, client_name=client_name)
        if dialog.exec() != NewProjectDialog.Accepted or dialog.project is None:
            return

        client_id = record.client_id
        new_client_name = dialog.client_name
        if new_client_name:
            if client_id is not None:
                client = self._state.repository.get_client(client_id)
                client.name = new_client_name
                self._state.repository.update_client(client)
            else:
                client = self._state.repository.add_client(Client(name=new_client_name))
                client_id = client.id
        else:
            client_id = None

        self._state.repository.save_project(dialog.project, client_id=client_id, status=record.status)
        self.refresh()
        self.project_edited.emit(dialog.project, client_id)

    def _select(self, record) -> None:
        if self._selected_id is not None and self._selected_id in self._cards:
            self._cards[self._selected_id].set_selected(False)
        self._selected_id = record.project.id
        self._cards[self._selected_id].set_selected(True)

    def _open(self, record) -> None:
        self._select(record)
        self.project_opened.emit(record.project, record.client_id)

    def _selected_record(self):
        if self._selected_id is None:
            return None
        return next((r for r in self._records if r.project.id == self._selected_id), None)

    def _open_selected(self) -> None:
        record = self._selected_record()
        if record is None:
            QMessageBox.information(self, "Nada seleccionado", "Elegí un proyecto del tablero primero.")
            return
        self.project_opened.emit(record.project, record.client_id)

    def _delete_selected(self) -> None:
        record = self._selected_record()
        if record is None:
            QMessageBox.information(self, "Nada seleccionado", "Elegí un proyecto del tablero primero.")
            return
        confirm = QMessageBox.question(
            self, "Eliminar proyecto",
            f"¿Eliminar el proyecto '{record.project.name}' y todas sus versiones?",
        )
        if confirm == QMessageBox.Yes:
            self._state.repository.delete_project(record.project.id)
            self.refresh()
