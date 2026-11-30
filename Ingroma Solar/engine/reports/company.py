"""Datos de la empresa para personalizar el reporte (membrete/plantilla)."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, fields
from pathlib import Path


@dataclass
class CompanyProfile:
    name: str
    logo_data_uri: str | None = None
    """Logo embebido como data URI (`data:image/png;base64,...`), para que
    el reporte HTML quede autocontenido en un solo archivo."""
    address: str = ""
    phone: str = ""
    email: str = ""
    website: str = ""
    tax_id: str = ""
    """CUIT de la empresa."""
    professional: str = ""
    """Profesional responsable y matrícula (p. ej. «Ing. Juan Pérez — Mat. 1234»)."""

    def save(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(asdict(self), ensure_ascii=False, indent=2), encoding="utf-8")

    @classmethod
    def load(cls, path: Path, default_name: str = "Ingroma Solar") -> CompanyProfile:
        """Lee los datos guardados; si no hay archivo o está dañado, una ficha
        con solo el nombre (no debe impedir generar reportes)."""
        try:
            raw = json.loads(Path(path).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return cls(name=default_name)
        known = {f.name for f in fields(cls)}
        data = {k: str(v) for k, v in raw.items() if k in known and v is not None} if isinstance(raw, dict) else {}
        data.setdefault("name", default_name)
        if not data["name"].strip():
            data["name"] = default_name
        return cls(**data)
