from pydantic import BaseModel, Field

from engine.models.enums import CountryCode


class Site(BaseModel):
    """Ubicación geográfica de un proyecto. Base para el módulo climático (Etapa 1)."""

    name: str
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    altitude_m: float = 0.0
    country: CountryCode
    timezone: str = "America/Argentina/Buenos_Aires"
