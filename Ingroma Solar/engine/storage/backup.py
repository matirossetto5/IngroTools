"""Exportar e importar la base de datos de Ingroma Solar en un único archivo
`.zip` portable: `database.json` (clientes, proyectos con sus facturas y
versiones de diseño) más los catálogos propios en CSV. Sirve de respaldo y
para pasar el trabajo a otra computadora."""

from __future__ import annotations

import json
import tempfile
import zipfile
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from engine.catalog.catalog import ComponentCatalog
from engine.storage.repository import ProjectRepository

BACKUP_FORMAT = "ingroma-solar-backup"
BACKUP_VERSION = 1
_DB_NAME = "database.json"
_CATALOG_DIR = "catalog/"
_MAX_JSON_BYTES = 256 * 1024 * 1024
_MAX_CSV_BYTES = 32 * 1024 * 1024


class BackupError(ValueError):
    """El archivo no es un respaldo válido de Ingroma Solar."""


@dataclass
class BackupSummary:
    clients: int = 0
    projects: int = 0
    versions: int = 0
    catalog_items: int = 0
    skipped: int = 0
    invalid: int = 0


def export_backup(repository: ProjectRepository, path: str | Path, catalog: ComponentCatalog | None = None) -> BackupSummary:
    data = repository.dump_all()
    manifest = {
        "format": BACKUP_FORMAT,
        "version": BACKUP_VERSION,
        "exported_at": datetime.now().isoformat(timespec="seconds"),  # noqa: DTZ005
        "data": data,
    }
    summary = BackupSummary(
        clients=len(data["clients"]), projects=len(data["projects"]), versions=len(data["project_versions"])
    )
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr(_DB_NAME, json.dumps(manifest, ensure_ascii=False))
        if catalog is not None:
            with tempfile.TemporaryDirectory() as tmp:
                catalog.save_custom_to(Path(tmp))
                for csv_path in sorted(Path(tmp).glob("*.csv")):
                    archive.write(csv_path, _CATALOG_DIR + csv_path.name)
                    summary.catalog_items += 1
    return summary


def import_backup(
    repository: ProjectRepository,
    path: str | Path,
    catalog: ComponentCatalog | None = None,
    overwrite: bool = False,
) -> BackupSummary:
    """Fusiona un respaldo en la base actual. Sin `overwrite`, lo existente se
    conserva (mismo id / mismo nombre de componente); con `overwrite`, lo
    importado lo reemplaza. Los componentes del catálogo se incorporan al
    `catalog` en memoria; guardarlo a disco queda a cargo de quien llama."""
    try:
        archive = zipfile.ZipFile(path)
    except (zipfile.BadZipFile, OSError) as exc:
        raise BackupError(f"No se pudo abrir el archivo: {exc}") from exc

    with archive:
        try:
            info = archive.getinfo(_DB_NAME)
        except KeyError as exc:
            raise BackupError("El archivo no contiene database.json: no es un respaldo de Ingroma Solar") from exc
        if info.file_size > _MAX_JSON_BYTES:
            raise BackupError("El respaldo es demasiado grande")
        try:
            manifest = json.loads(archive.read(info))
        except json.JSONDecodeError as exc:
            raise BackupError("database.json está dañado") from exc
        if manifest.get("format") != BACKUP_FORMAT:
            raise BackupError("El archivo no es un respaldo de Ingroma Solar")
        if int(manifest.get("version", 0)) > BACKUP_VERSION:
            raise BackupError("El respaldo es de una versión más nueva de Ingroma Solar; actualizá la aplicación")

        counts = repository.restore_all(manifest.get("data", {}), overwrite=overwrite)
        summary = BackupSummary(
            clients=counts["clients"], projects=counts["projects"], versions=counts["versions"],
            skipped=counts["skipped"], invalid=counts["invalid"],
        )

        if catalog is not None:
            allowed = {_CATALOG_DIR + name: key for key, name in catalog._CUSTOM_FILES.items()}  # noqa: SLF001
            for member in archive.infolist():
                key = allowed.get(member.filename)
                if key is None or member.file_size > _MAX_CSV_BYTES or member.file_size == 0:
                    continue
                with tempfile.TemporaryDirectory() as tmp:
                    csv_path = Path(tmp) / "items.csv"
                    csv_path.write_bytes(archive.read(member))
                    target = catalog._custom_catalog(key)  # noqa: SLF001
                    incoming = type(target)(target._model)  # noqa: SLF001
                    try:
                        incoming.load_csv(csv_path)
                    except (ValueError, KeyError):
                        summary.invalid += 1
                        continue
                existing = set(target.list_names())
                for item in incoming.all():
                    if overwrite or item.name not in existing:
                        target.add(item)
                        summary.catalog_items += 1
                    else:
                        summary.skipped += 1
    return summary
