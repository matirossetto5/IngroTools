"""Comparación de dos snapshots de diseño (versiones de un proyecto)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class SnapshotDiff:
    added: dict[str, Any] = field(default_factory=dict)
    """Claves presentes solo en el snapshot más nuevo."""
    removed: dict[str, Any] = field(default_factory=dict)
    """Claves presentes solo en el snapshot más viejo."""
    changed: dict[str, tuple[Any, Any]] = field(default_factory=dict)
    """Claves presentes en ambos con valor distinto: {clave: (viejo, nuevo)}."""

    @property
    def has_changes(self) -> bool:
        return bool(self.added or self.removed or self.changed)


def diff_snapshots(old: dict[str, Any], new: dict[str, Any]) -> SnapshotDiff:
    """Diferencia superficial (un nivel) entre dos snapshots de diseño.
    Para valores anidados (dict/list) se reporta el valor completo viejo y
    nuevo en `changed` si difieren, sin bajar a comparar sub-claves."""
    old_keys, new_keys = set(old), set(new)
    added = {key: new[key] for key in new_keys - old_keys}
    removed = {key: old[key] for key in old_keys - new_keys}
    changed = {
        key: (old[key], new[key])
        for key in old_keys & new_keys
        if old[key] != new[key]
    }
    return SnapshotDiff(added=added, removed=removed, changed=changed)
