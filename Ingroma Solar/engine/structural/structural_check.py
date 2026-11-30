"""Verificación de que las cargas de diseño (viento, nieve) no superen la
capacidad admisible declarada por el fabricante de la estructura (Etapa 2)."""

from __future__ import annotations

from engine.catalog.structure import MountingStructure
from engine.formatting import num
from engine.regulations.base import ComplianceIssue


def check_structure_against_design_loads(
    structure: MountingStructure,
    design_wind_speed_kmh: float,
    design_snow_load_kg_m2: float | None = None,
) -> list[ComplianceIssue]:
    """Compara las cargas de diseño del sitio contra los máximos admisibles
    de la estructura elegida. Devuelve la lista de incumplimientos (vacía
    si la estructura es apta)."""
    issues: list[ComplianceIssue] = []

    if design_wind_speed_kmh > structure.max_wind_speed_kmh:
        issues.append(
            ComplianceIssue(
                code="wind_exceeds_structure_rating",
                message=(
                    f"Velocidad de viento de diseño ({num(design_wind_speed_kmh)} km/h) supera "
                    f"el máximo admisible de la estructura '{structure.name}' "
                    f"({num(structure.max_wind_speed_kmh)} km/h)"
                ),
                severity="error",
            )
        )

    if (
        design_snow_load_kg_m2 is not None
        and structure.max_snow_load_kg_m2 is not None
        and design_snow_load_kg_m2 > structure.max_snow_load_kg_m2
    ):
        issues.append(
            ComplianceIssue(
                code="snow_exceeds_structure_rating",
                message=(
                    f"Carga de nieve de diseño ({num(design_snow_load_kg_m2, 1)} kg/m2) supera "
                    f"el máximo admisible de la estructura '{structure.name}' "
                    f"({num(structure.max_snow_load_kg_m2, 1)} kg/m2)"
                ),
                severity="error",
            )
        )

    return issues
