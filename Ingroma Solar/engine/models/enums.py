from enum import StrEnum


class InstallationType(StrEnum):
    """Tipo de instalación fotovoltaica que sabe dimensionar el motor."""

    RESIDENTIAL = "residential"
    COMMERCIAL_INDUSTRIAL = "commercial_industrial"
    UTILITY_SCALE = "utility_scale"
    OFF_GRID = "off_grid"
    HYBRID = "hybrid"


class CountryCode(StrEnum):
    """Países con paquete normativo (`engine.regulations`)."""

    ARGENTINA = "AR"

    @property
    def label(self) -> str:
        return {"AR": "Argentina"}[self.value]
