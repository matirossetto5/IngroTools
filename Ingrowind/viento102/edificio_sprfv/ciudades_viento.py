"""Velocidad básica de viento por ciudad, Figura 1.5-1D.

Fuente normativa: CIRSOC 102-25, Art. 1.5.1 (Cap. 1, pág. 23 -- página
41 del PDF), Figura 1.5-1D "Velocidades básicas del viento en
ciudades". Transcripta y verificada renderizando la página a 300 dpi y
leyendo la tabla visualmente (mismo método que el resto del proyecto
para tablas con estructura, ver ESTADO_PROYECTO.md sección 4).

**Corrección a una nota anterior del proyecto**: el docstring de
``velocidad_basica.py`` (Bloque 1a) afirmaba que "el reglamento no
incluye una tabla de localidades con V asociada" -- esto era
incorrecto. La Figura 1.5-1D sí es exactamente esa tabla; se pasó por
alto en la verificación original del Bloque 1a (aparece inmediatamente
después de la Figura 1.5-1C, antes del texto "Velocidades de viento
para servicio", fácil de confundir con comentario). Se corrige acá.

La tabla trae 3 columnas -- Categoría de Riesgo I, II, y "III y IV"
(combinadas, mismo valor para ambas) -- consistente con
``velocidad_basica.figura_mapa_viento`` (que también combina III y IV
en la Figura 1.5-1B). Todas las ciudades corresponden a capitales de
provincia argentinas (más Comodoro Rivadavia, Mar del Plata, Rawson,
Ushuaia y Viedma, que el reglamento agrega aparte); no incluye
localidades menores -- para cualquier otro punto del país hay que leer
las Figuras 1.5-1A/B/C (mapas de isolíneas) directamente.
"""

from __future__ import annotations

from dataclasses import dataclass

from .tipos import CategoriaRiesgo


@dataclass(frozen=True)
class VelocidadesCiudad:
    """V (m/s) para una ciudad, una fila de la Figura 1.5-1D."""

    categoria_i: float
    categoria_ii: float
    categoria_iii_iv: float


# Transcripción literal de la Figura 1.5-1D (V en m/s, columnas I / II / III y IV).
_TABLA_CIUDADES: dict[str, VelocidadesCiudad] = {
    "Bahía Blanca": VelocidadesCiudad(62.8, 67.4, 72.2),
    "Bariloche": VelocidadesCiudad(52.5, 56.3, 60.4),
    "Buenos Aires": VelocidadesCiudad(51.4, 55.1, 59.1),
    "Catamarca": VelocidadesCiudad(49.1, 52.7, 56.5),
    "Comodoro Rivadavia": VelocidadesCiudad(77.1, 82.7, 88.7),
    "Córdoba": VelocidadesCiudad(51.4, 55.1, 59.1),
    "Corrientes": VelocidadesCiudad(52.5, 56.3, 60.4),
    "Formosa": VelocidadesCiudad(51.4, 55.1, 59.1),
    "La Plata": VelocidadesCiudad(52.5, 56.3, 60.4),
    "La Rioja": VelocidadesCiudad(50.3, 53.9, 57.8),
    "Mar del Plata": VelocidadesCiudad(58.3, 62.5, 67.0),
    "Mendoza": VelocidadesCiudad(44.6, 47.8, 51.2),
    "Neuquén": VelocidadesCiudad(54.8, 58.8, 63.0),
    "Paraná": VelocidadesCiudad(59.4, 63.7, 68.3),
    "Posadas": VelocidadesCiudad(51.4, 55.1, 59.1),
    "Rawson": VelocidadesCiudad(68.5, 73.5, 78.8),
    "Resistencia": VelocidadesCiudad(51.4, 55.1, 59.1),
    "Río Gallegos": VelocidadesCiudad(68.5, 73.5, 78.8),
    "Rosario": VelocidadesCiudad(57.1, 61.2, 65.7),
    "Salta": VelocidadesCiudad(40.0, 42.9, 46.0),
    "San Juan": VelocidadesCiudad(45.7, 49.0, 52.5),
    "San Luis": VelocidadesCiudad(51.4, 55.1, 59.1),
    "San Miguel de Tucumán": VelocidadesCiudad(45.7, 49.0, 52.5),
    "San Salvador de Jujuy": VelocidadesCiudad(38.8, 41.6, 44.7),
    "Santa Fe": VelocidadesCiudad(58.3, 62.5, 67.0),
    "Santa Rosa": VelocidadesCiudad(57.1, 61.2, 65.7),
    "Santiago del Estero": VelocidadesCiudad(49.1, 52.7, 56.5),
    "Ushuaia": VelocidadesCiudad(68.5, 73.5, 78.8),
    "Viedma": VelocidadesCiudad(68.5, 73.5, 78.8),
}


def ciudades_disponibles() -> list[str]:
    """Nombres de las ciudades de la Figura 1.5-1D, orden alfabético
    (mismo orden en que aparecen en la tabla del reglamento)."""

    return list(_TABLA_CIUDADES)


def v_por_ciudad(ciudad: str, categoria_riesgo: CategoriaRiesgo) -> float:
    """Velocidad básica de viento V (m/s) para ``ciudad`` y
    ``categoria_riesgo``, según la Figura 1.5-1D.

    Levanta ``KeyError`` si la ciudad no está en la tabla -- para
    cualquier otra localidad hay que leer el mapa de isolíneas
    correspondiente (Figuras 1.5-1A/B/C, ``figura_mapa_viento``).
    """

    fila = _TABLA_CIUDADES[ciudad]
    if categoria_riesgo == CategoriaRiesgo.I:
        return fila.categoria_i
    if categoria_riesgo == CategoriaRiesgo.II:
        return fila.categoria_ii
    return fila.categoria_iii_iv
