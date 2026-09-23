"""Persistencia de clientes, proyectos y versiones de diseño en SQLite
(decisión de arquitectura de la Etapa 0: SQLite local para la app de
escritorio). Usa parámetros ligados en todas las consultas."""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Any, Self
from uuid import UUID, uuid4

from engine.models.project import Project
from engine.storage.client import Client
from engine.storage.diff import SnapshotDiff, diff_snapshots
from engine.storage.project_record import ProjectRecord, ProjectVersion
from engine.storage.status import ProjectStatus

_SCHEMA = """
CREATE TABLE IF NOT EXISTS clients (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    email TEXT NOT NULL DEFAULT '',
    phone TEXT NOT NULL DEFAULT '',
    address TEXT NOT NULL DEFAULT '',
    notes TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS projects (
    id TEXT PRIMARY KEY,
    client_id TEXT REFERENCES clients(id) ON DELETE SET NULL,
    status TEXT NOT NULL DEFAULT 'draft',
    data TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS project_versions (
    id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    version_number INTEGER NOT NULL,
    label TEXT NOT NULL DEFAULT '',
    design_snapshot TEXT NOT NULL,
    created_at TEXT NOT NULL,
    UNIQUE (project_id, version_number)
);
"""


class ProjectRepository:
    """Repositorio SQLite de clientes/proyectos/versiones. Usar como
    context manager (`with ProjectRepository(path) as repo:`) o llamar a
    `close()` explícitamente."""

    def __init__(self, db_path: str | Path = ":memory:"):
        self._conn = sqlite3.connect(str(db_path))
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA foreign_keys = ON")
        self._conn.executescript(_SCHEMA)
        self._conn.commit()

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *exc_info: object) -> None:
        self.close()

    def close(self) -> None:
        self._conn.close()

    # --- clientes -----------------------------------------------------

    def add_client(self, client: Client) -> Client:
        self._conn.execute(
            "INSERT INTO clients (id, name, email, phone, address, notes) VALUES (?,?,?,?,?,?)",
            (str(client.id), client.name, client.email, client.phone, client.address, client.notes),
        )
        self._conn.commit()
        return client

    def get_client(self, client_id: UUID) -> Client:
        row = self._conn.execute("SELECT * FROM clients WHERE id = ?", (str(client_id),)).fetchone()
        if row is None:
            raise KeyError(f"No existe el cliente {client_id}")
        return _row_to_client(row)

    def list_clients(self) -> list[Client]:
        rows = self._conn.execute("SELECT * FROM clients ORDER BY name").fetchall()
        return [_row_to_client(row) for row in rows]

    def update_client(self, client: Client) -> None:
        cursor = self._conn.execute(
            "UPDATE clients SET name=?, email=?, phone=?, address=?, notes=? WHERE id=?",
            (client.name, client.email, client.phone, client.address, client.notes, str(client.id)),
        )
        if cursor.rowcount == 0:
            raise KeyError(f"No existe el cliente {client.id}")
        self._conn.commit()

    def delete_client(self, client_id: UUID) -> None:
        self._conn.execute("DELETE FROM clients WHERE id = ?", (str(client_id),))
        self._conn.commit()

    # --- proyectos ------------------------------------------------------

    def save_project(
        self,
        project: Project,
        client_id: UUID | None = None,
        status: ProjectStatus = ProjectStatus.DRAFT,
    ) -> ProjectRecord:
        """Crea o actualiza (upsert por `project.id`) un proyecto."""
        now = datetime.now()  # noqa: DTZ005 - timestamps locales, consistente con engine.models.project
        existing = self._conn.execute(
            "SELECT created_at FROM projects WHERE id = ?", (str(project.id),)
        ).fetchone()
        created_at = datetime.fromisoformat(existing["created_at"]) if existing else now

        self._conn.execute(
            """
            INSERT INTO projects (id, client_id, status, data, created_at, updated_at)
            VALUES (?,?,?,?,?,?)
            ON CONFLICT(id) DO UPDATE SET
                client_id = excluded.client_id,
                status = excluded.status,
                data = excluded.data,
                updated_at = excluded.updated_at
            """,
            (
                str(project.id),
                str(client_id) if client_id else None,
                status.value,
                project.model_dump_json(),
                created_at.isoformat(),
                now.isoformat(),
            ),
        )
        self._conn.commit()
        return ProjectRecord(
            project=project, client_id=client_id, status=status, created_at=created_at, updated_at=now
        )

    def get_project(self, project_id: UUID) -> ProjectRecord:
        row = self._conn.execute("SELECT * FROM projects WHERE id = ?", (str(project_id),)).fetchone()
        if row is None:
            raise KeyError(f"No existe el proyecto {project_id}")
        return _row_to_project_record(row)

    def list_projects(
        self, client_id: UUID | None = None, status: ProjectStatus | None = None
    ) -> list[ProjectRecord]:
        query = "SELECT * FROM projects"
        clauses: list[str] = []
        params: list[Any] = []
        if client_id is not None:
            clauses.append("client_id = ?")
            params.append(str(client_id))
        if status is not None:
            clauses.append("status = ?")
            params.append(status.value)
        if clauses:
            query += " WHERE " + " AND ".join(clauses)
        query += " ORDER BY updated_at DESC"
        rows = self._conn.execute(query, params).fetchall()
        return [_row_to_project_record(row) for row in rows]

    def update_project_status(self, project_id: UUID, status: ProjectStatus) -> None:
        cursor = self._conn.execute(
            "UPDATE projects SET status = ?, updated_at = ? WHERE id = ?",
            (status.value, datetime.now().isoformat(), str(project_id)),  # noqa: DTZ005
        )
        if cursor.rowcount == 0:
            raise KeyError(f"No existe el proyecto {project_id}")
        self._conn.commit()

    def delete_project(self, project_id: UUID) -> None:
        self._conn.execute("DELETE FROM projects WHERE id = ?", (str(project_id),))
        self._conn.commit()

    # --- versiones de diseño ---------------------------------------------

    def save_version(
        self, project_id: UUID, design_snapshot: dict[str, Any], label: str = ""
    ) -> ProjectVersion:
        """Guarda una nueva versión de diseño para el proyecto, numerada
        secuencialmente (1, 2, 3, ...)."""
        if self._conn.execute(
            "SELECT 1 FROM projects WHERE id = ?", (str(project_id),)
        ).fetchone() is None:
            raise KeyError(f"No existe el proyecto {project_id}")

        next_version = self._conn.execute(
            "SELECT COALESCE(MAX(version_number), 0) + 1 FROM project_versions WHERE project_id = ?",
            (str(project_id),),
        ).fetchone()[0]

        version_id = uuid4()
        created_at = datetime.now()  # noqa: DTZ005
        self._conn.execute(
            """INSERT INTO project_versions
               (id, project_id, version_number, label, design_snapshot, created_at)
               VALUES (?,?,?,?,?,?)""",
            (
                str(version_id), str(project_id), next_version, label,
                json.dumps(design_snapshot), created_at.isoformat(),
            ),
        )
        self._conn.commit()
        return ProjectVersion(
            id=version_id, project_id=project_id, version_number=next_version, label=label,
            design_snapshot=design_snapshot, created_at=created_at,
        )

    def get_version(self, project_id: UUID, version_number: int) -> ProjectVersion:
        row = self._conn.execute(
            "SELECT * FROM project_versions WHERE project_id = ? AND version_number = ?",
            (str(project_id), version_number),
        ).fetchone()
        if row is None:
            raise KeyError(f"No existe la versión {version_number} del proyecto {project_id}")
        return _row_to_version(row)

    def list_versions(self, project_id: UUID) -> list[ProjectVersion]:
        rows = self._conn.execute(
            "SELECT * FROM project_versions WHERE project_id = ? ORDER BY version_number",
            (str(project_id),),
        ).fetchall()
        return [_row_to_version(row) for row in rows]

    def compare_versions(self, project_id: UUID, version_a: int, version_b: int) -> SnapshotDiff:
        snapshot_a = self.get_version(project_id, version_a)
        snapshot_b = self.get_version(project_id, version_b)
        return diff_snapshots(snapshot_a.design_snapshot, snapshot_b.design_snapshot)


def _row_to_client(row: sqlite3.Row) -> Client:
    return Client(
        id=UUID(row["id"]), name=row["name"], email=row["email"], phone=row["phone"],
        address=row["address"], notes=row["notes"],
    )


def _row_to_project_record(row: sqlite3.Row) -> ProjectRecord:
    return ProjectRecord(
        project=Project.model_validate_json(row["data"]),
        client_id=UUID(row["client_id"]) if row["client_id"] else None,
        status=ProjectStatus(row["status"]),
        created_at=datetime.fromisoformat(row["created_at"]),
        updated_at=datetime.fromisoformat(row["updated_at"]),
    )


def _row_to_version(row: sqlite3.Row) -> ProjectVersion:
    return ProjectVersion(
        id=UUID(row["id"]), project_id=UUID(row["project_id"]), version_number=row["version_number"],
        label=row["label"], design_snapshot=json.loads(row["design_snapshot"]),
        created_at=datetime.fromisoformat(row["created_at"]),
    )
