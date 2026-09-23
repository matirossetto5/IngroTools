"""Tarjeta de proyecto para el tablero (grid) de la pestaña Proyectos."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QFrame, QLabel, QSizePolicy, QVBoxLayout

from engine.storage.project_record import ProjectRecord
from engine.storage.status import ProjectStatus

STATUS_LABELS = {
    ProjectStatus.DRAFT: "Borrador",
    ProjectStatus.IN_PROGRESS: "En curso",
    ProjectStatus.APPROVED: "Aprobado",
    ProjectStatus.INSTALLED: "Instalado",
    ProjectStatus.CANCELLED: "Cancelado",
}

# Colores apagados (evitar tonos saturados/vivos): un acento por estado,
# usado solo como borde/texto de un badge con relleno claro.
STATUS_COLORS = {
    ProjectStatus.DRAFT: "#78828e",
    ProjectStatus.IN_PROGRESS: "#9c7a3c",
    ProjectStatus.APPROVED: "#3d6a8a",
    ProjectStatus.INSTALLED: "#3f7d63",
    ProjectStatus.CANCELLED: "#a24f48",
}

TYPE_ABBREVIATIONS = {
    "residential": "RES",
    "commercial_industrial": "C&I",
    "utility_scale": "UTY",
    "off_grid": "OFG",
    "hybrid": "HYB",
}


class ProjectCard(QFrame):
    clicked = Signal()
    opened = Signal()

    def __init__(self, record: ProjectRecord, type_label: str, client_name: str, parent=None):
        super().__init__(parent)
        self.record = record
        self.setObjectName("projectCard")
        self.setProperty("selected", False)
        self.setFixedWidth(260)
        self.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Minimum)
        self.setCursor(Qt.PointingHandCursor)

        header_row = QLabel(record.project.name)
        header_row.setObjectName("projectCardTitle")
        header_row.setWordWrap(True)

        client = QLabel(f"Cliente: {client_name}")
        client.setObjectName("projectCardSubtitle")

        site = QLabel(f"Sitio: {record.project.site.name}")
        site.setObjectName("projectCardSubtitle")
        site.setWordWrap(True)

        abbreviation = TYPE_ABBREVIATIONS.get(record.project.installation_type.value, "—")
        type_badge = QLabel(f"{abbreviation} · {type_label}")
        type_badge.setObjectName("projectCardTypeBadge")

        status = STATUS_LABELS.get(record.status, record.status.value)
        color = STATUS_COLORS.get(record.status, "#78828e")
        status_badge = QLabel(status)
        status_badge.setObjectName("projectCardStatusBadge")
        status_badge.setStyleSheet(
            f"color: {color}; border: 1px solid {color}; border-radius: 8px; padding: 2px 10px; "
            f"background-color: transparent;"
        )

        updated = QLabel(f"Actualizado {record.updated_at.strftime('%d/%m/%Y %H:%M')}")
        updated.setObjectName("projectCardFooter")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 12, 14, 12)
        layout.setSpacing(6)
        layout.addWidget(header_row)
        layout.addWidget(client)
        layout.addWidget(site)
        layout.addWidget(type_badge)
        layout.addWidget(status_badge)
        layout.addStretch()
        layout.addWidget(updated)

    def set_selected(self, selected: bool) -> None:
        self.setProperty("selected", selected)
        self.style().unpolish(self)
        self.style().polish(self)

    def mousePressEvent(self, event) -> None:
        self.clicked.emit()
        super().mousePressEvent(event)

    def mouseDoubleClickEvent(self, event) -> None:
        self.opened.emit()
        super().mouseDoubleClickEvent(event)
