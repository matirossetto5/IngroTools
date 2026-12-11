"""Ciudades argentinas de referencia para el asistente rápido: el usuario
elige una de la lista y no necesita saber coordenadas ni zona horaria."""

from __future__ import annotations

from dataclasses import dataclass

from engine.models import CountryCode, Site


@dataclass(frozen=True)
class City:
    name: str
    province: str
    latitude: float
    longitude: float
    altitude_m: float

    @property
    def label(self) -> str:
        return f"{self.name}, {self.province}"

    def to_site(self) -> Site:
        return Site(
            name=self.label, latitude=self.latitude, longitude=self.longitude,
            altitude_m=self.altitude_m, country=CountryCode.ARGENTINA,
        )


ARGENTINE_CITIES: tuple[City, ...] = (
    City("Buenos Aires", "CABA", -34.61, -58.38, 25),
    City("La Plata", "Buenos Aires", -34.92, -57.95, 25),
    City("Mar del Plata", "Buenos Aires", -38.00, -57.55, 20),
    City("Bahía Blanca", "Buenos Aires", -38.72, -62.27, 20),
    City("Tandil", "Buenos Aires", -37.32, -59.13, 175),
    City("Rosario", "Santa Fe", -32.95, -60.64, 25),
    City("Santa Fe", "Santa Fe", -31.63, -60.70, 20),
    City("Rafaela", "Santa Fe", -31.25, -61.49, 100),
    City("Córdoba", "Córdoba", -31.42, -64.18, 400),
    City("Río Cuarto", "Córdoba", -33.12, -64.35, 430),
    City("Paraná", "Entre Ríos", -31.73, -60.52, 70),
    City("Corrientes", "Corrientes", -27.47, -58.83, 60),
    City("Posadas", "Misiones", -27.37, -55.90, 130),
    City("Resistencia", "Chaco", -27.45, -58.99, 55),
    City("Formosa", "Formosa", -26.18, -58.17, 60),
    City("Santiago del Estero", "Santiago del Estero", -27.78, -64.26, 190),
    City("San Miguel de Tucumán", "Tucumán", -26.82, -65.22, 450),
    City("Salta", "Salta", -24.78, -65.41, 1190),
    City("San Salvador de Jujuy", "Jujuy", -24.19, -65.30, 1260),
    City("Catamarca", "Catamarca", -28.47, -65.78, 520),
    City("La Rioja", "La Rioja", -29.41, -66.86, 520),
    City("San Juan", "San Juan", -31.54, -68.54, 650),
    City("Mendoza", "Mendoza", -32.89, -68.84, 750),
    City("San Luis", "San Luis", -33.30, -66.34, 730),
    City("Santa Rosa", "La Pampa", -36.62, -64.29, 190),
    City("Neuquén", "Neuquén", -38.95, -68.06, 270),
    City("Viedma", "Río Negro", -40.81, -63.00, 10),
    City("San Carlos de Bariloche", "Río Negro", -41.13, -71.31, 770),
    City("Trelew", "Chubut", -43.25, -65.31, 40),
    City("Comodoro Rivadavia", "Chubut", -45.86, -67.48, 60),
    City("Río Gallegos", "Santa Cruz", -51.62, -69.22, 20),
    City("Ushuaia", "Tierra del Fuego", -54.80, -68.30, 10),
)


def find_city(label: str) -> City | None:
    """Busca por nombre completo («Rosario, Santa Fe») o solo por ciudad, sin importar mayúsculas."""
    wanted = label.strip().lower()
    for city in ARGENTINE_CITIES:
        if wanted in (city.label.lower(), city.name.lower()):
            return city
    return None
