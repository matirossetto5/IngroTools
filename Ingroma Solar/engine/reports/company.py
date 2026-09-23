"""Datos de la empresa para personalizar el reporte (membrete/plantilla)."""

from __future__ import annotations

from dataclasses import dataclass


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
