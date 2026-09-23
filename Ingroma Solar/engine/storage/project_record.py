"""Registros que envuelven un `Project` (Etapa 0) con los metadatos que
agrega la Etapa 11: cliente asociado, estado y versiones de diseño."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any
from uuid import UUID

from engine.models.project import Project
from engine.storage.status import ProjectStatus


@dataclass
class ProjectRecord:
    project: Project
    client_id: UUID | None
    status: ProjectStatus
    created_at: datetime
    updated_at: datetime


@dataclass
class ProjectVersion:
    id: UUID
    project_id: UUID
    version_number: int
    label: str
    design_snapshot: dict[str, Any] = field(default_factory=dict)
    """Snapshot arbitrario y serializable a JSON del diseño en ese momento
    (dimensionamiento, componentes elegidos, resultados financieros, etc.).
    Se guarda como un dict libre en vez de modelar cada campo en tablas
    relacionales, para no atar el esquema a los resultados de cada etapa
    del motor, que siguen creciendo."""
    created_at: datetime = field(default_factory=datetime.now)
