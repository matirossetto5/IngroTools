from enum import StrEnum


class InstallationType(StrEnum):
    """Tipo de instalación fotovoltaica cubierto por el motor de dimensionamiento (Etapa 3)."""

    RESIDENTIAL = "residential"
    COMMERCIAL_INDUSTRIAL = "commercial_industrial"
    UTILITY_SCALE = "utility_scale"
    OFF_GRID = "off_grid"
    HYBRID = "hybrid"


class CountryCode(StrEnum):
    """Países soportados por el motor de normativa (Etapa 8). Se amplía sin tocar el core."""

    ARGENTINA = "AR"
