"""
Intensidades de lluvia de diseno (I) por localidad, en mm/h.

Los valores provienen del analisis estadistico de series pluviograficas
historicas ajustadas con curvas IDF (Intensidad-Duracion-Frecuencia). La
formulacion habitual en Argentina es la ecuacion de Sherman:

    I(d, T) = A * T^m / (d + C)^n

donde d = duracion [min], T = periodo de retorno [anos] y A, m, C, n son
coeficientes empiricos locales.

Esta tabla fija, para un periodo de retorno de referencia T = 10 anos (estandar
de microdrenaje y desagues pluviales de edificios), los rangos de intensidad a
tres duraciones (10, 30 y 60 min). Para el diseno de canaletas y bajantes de
cubiertas el tiempo de concentracion es corto, por lo que gobierna la duracion
de 10 min: es la que se adopta por defecto (`DURACION_DISENO`) y, dentro de su
rango, se toma el extremo superior como valor de diseno conservador
(`valor_diseno`).

COBERTURA: estan las 24 capitales (23 provincias + CABA) y varias ciudades de
gran relevancia (Rosario, Mar del Plata, Comodoro Rivadavia, Bahia Blanca,
San Carlos de Bariloche, Concordia, Rio Cuarto).

PROCEDENCIA DE LOS VALORES (`estimado`):
  - `estimado = False`: rangos tomados de la tabla de referencia provista
    (13 localidades: capitales del NEA/Litoral/Centro/NOA/Cuyo/Patagonia mas
    Rosario y Mar del Plata).
  - `estimado = True`: rangos ESTIMADOS por analogia climatica regional (misma
    region / regimen pluvial y precipitacion media anual similar a una
    localidad con dato). Son orientativos; para proyecto ejecutivo deben
    verificarse contra la curva IDF de la estacion mas proxima. La memoria de
    calculo marca este caso explicitamente.

Fuentes oficiales: INA (curvas IDF regionales), DNV (Manual de Hidrologia,
Hidraulica y Drenaje), SMN (series pluviometricas) y centros universitarios
(FICH-UNL, CURIHAM-UNR, LHA-UBA, CETA-UNC, IHLLA).

Nota sobre el periodo de retorno segun la obra (referencia):
    Microdrenaje urbano ............ T = 2 a 10 anos
    Macrodrenaje urbano ............ T = 25 a 50 anos
    Alcantarillas viales (DNV) ..... T = 10 a 25 anos
    Desagues pluviales de edificios  T = 10 a 50 anos (CIRSOC / municipal)
"""

from __future__ import annotations
from dataclasses import dataclass, field

# Periodo de retorno de la tabla y duracion que gobierna el diseno de cubiertas.
RETORNO_ANOS = 10
DURACION_DISENO = 10  # [min]

# Opcion del combo que habilita la carga manual de la intensidad.
LOCALIDAD_PERSONALIZADA = "Personalizado"


@dataclass(frozen=True)
class IntensidadLocal:
    """Intensidades IDF de una localidad para T = RETORNO_ANOS anos.

    `rangos` mapea duracion [min] -> (I_min, I_max) en mm/h.
    `estimado` = True cuando el rango es una estimacion por analogia regional
    (no proviene de la tabla de referencia); la memoria lo aclara.
    """
    localidad: str
    provincia: str
    region: str
    rangos: dict[int, tuple[float, float]] = field(default_factory=dict)
    precip_anual_mm: float = 0.0  # precipitacion media anual (referencia)
    estimado: bool = False

    def rango(self, duracion: int = DURACION_DISENO) -> tuple[float, float]:
        """(I_min, I_max) [mm/h] para la duracion pedida."""
        return self.rangos[duracion]

    def diseno(self, duracion: int = DURACION_DISENO) -> float:
        """Valor de diseno [mm/h]: extremo superior del rango (conservador)."""
        return self.rango(duracion)[1]


# Registros. `I` = IntensidadLocal.  Orden geografico aproximado (NEA/Litoral,
# Centro/Pampa, NOA, Cuyo, Patagonia) para un desplegable con sentido; el combo
# ademas es buscable por texto.  Rangos para T = 10 anos.
def _I(loc, prov, region, r10, r30, r60, precip, estimado=False):
    return IntensidadLocal(loc, prov, region,
                           {10: r10, 30: r30, 60: r60}, precip, estimado)


_REGISTROS: tuple[IntensidadLocal, ...] = (
    # --- NEA / Litoral -------------------------------------------------------
    _I("Posadas (Misiones)", "Misiones", "NEA",
       (150, 180), (90, 110), (55, 70), 1900),
    _I("Formosa (Formosa)", "Formosa", "NEA",
       (140, 170), (85, 105), (50, 65), 1350, estimado=True),
    _I("Resistencia (Chaco)", "Chaco", "NEA",
       (140, 170), (85, 105), (50, 65), 1300),
    _I("Corrientes (Corrientes)", "Corrientes", "NEA",
       (140, 170), (85, 105), (50, 65), 1300),
    _I("Concordia (Entre Rios)", "Entre Rios", "Litoral",
       (120, 150), (72, 90), (44, 56), 1250, estimado=True),
    _I("Parana (Entre Rios)", "Entre Rios", "Litoral",
       (108, 132), (66, 80), (39, 49), 1000, estimado=True),
    _I("Santa Fe (Santa Fe)", "Santa Fe", "Litoral",
       (110, 135), (68, 82), (40, 50), 1000),
    _I("Rosario (Santa Fe)", "Santa Fe", "Litoral",
       (115, 140), (70, 85), (42, 52), 1050),
    # --- Centro / Pampa ------------------------------------------------------
    _I("Cordoba (Cordoba)", "Cordoba", "Centro",
       (100, 125), (60, 75), (35, 45), 800),
    _I("Rio Cuarto (Cordoba)", "Cordoba", "Centro",
       (100, 125), (60, 75), (35, 45), 800, estimado=True),
    _I("San Luis (San Luis)", "San Luis", "Centro",
       (90, 115), (52, 66), (30, 40), 600, estimado=True),
    _I("Santa Rosa (La Pampa)", "La Pampa", "Pampeana",
       (90, 115), (52, 66), (30, 40), 700, estimado=True),
    _I("Buenos Aires (CABA)", "CABA", "Pampeana",
       (110, 135), (65, 80), (40, 50), 1200),
    _I("La Plata (Buenos Aires)", "Buenos Aires", "Pampeana",
       (110, 130), (65, 80), (38, 48), 1100),
    _I("Mar del Plata (Buenos Aires)", "Buenos Aires", "Pampeana",
       (90, 115), (55, 68), (32, 42), 920),
    _I("Bahia Blanca (Buenos Aires)", "Buenos Aires", "Pampeana",
       (85, 110), (50, 64), (28, 38), 550, estimado=True),
    # --- NOA -----------------------------------------------------------------
    _I("San Salvador de Jujuy (Jujuy)", "Jujuy", "NOA",
       (95, 120), (55, 70), (32, 42), 900, estimado=True),
    _I("Salta (Salta)", "Salta", "NOA",
       (95, 120), (55, 70), (32, 42), 750),
    _I("San Miguel de Tucuman (Tucuman)", "Tucuman", "NOA",
       (120, 150), (75, 95), (45, 60), 980),
    _I("Santiago del Estero (Santiago del Estero)", "Santiago del Estero", "NOA",
       (100, 125), (58, 72), (33, 43), 570, estimado=True),
    _I("San Fernando del Valle de Catamarca (Catamarca)", "Catamarca", "NOA",
       (90, 115), (52, 66), (30, 40), 400, estimado=True),
    _I("La Rioja (La Rioja)", "La Rioja", "NOA",
       (85, 110), (50, 64), (28, 38), 350, estimado=True),
    # --- Cuyo ----------------------------------------------------------------
    _I("Mendoza (Mendoza)", "Mendoza", "Cuyo",
       (70, 95), (35, 50), (20, 30), 220),
    _I("San Juan (San Juan)", "San Juan", "Cuyo",
       (65, 90), (33, 48), (18, 28), 95, estimado=True),
    # --- Patagonia -----------------------------------------------------------
    _I("Neuquen (Neuquen)", "Neuquen", "Patagonia",
       (35, 50), (20, 30), (12, 18), 200),
    _I("Viedma (Rio Negro)", "Rio Negro", "Patagonia",
       (38, 52), (20, 30), (12, 18), 350, estimado=True),
    _I("San Carlos de Bariloche (Rio Negro)", "Rio Negro", "Patagonia",
       (30, 48), (17, 27), (10, 16), 900, estimado=True),
    _I("Rawson (Chubut)", "Chubut", "Patagonia",
       (30, 45), (15, 25), (10, 15), 200, estimado=True),
    _I("Comodoro Rivadavia (Chubut)", "Chubut", "Patagonia",
       (30, 45), (15, 25), (10, 15), 240, estimado=True),
    _I("Rio Gallegos (Santa Cruz)", "Santa Cruz", "Patagonia",
       (28, 42), (14, 22), (9, 14), 250, estimado=True),
    _I("Ushuaia (Tierra del Fuego)", "Tierra del Fuego", "Patagonia",
       (25, 40), (14, 22), (9, 14), 530, estimado=True),
)

# localidad -> IntensidadLocal.
_TABLA: dict[str, IntensidadLocal] = {d.localidad: d for d in _REGISTROS}


def localidades() -> list[str]:
    """Lista de localidades disponibles (en el orden de la tabla)."""
    return list(_TABLA)


def datos(localidad: str) -> IntensidadLocal:
    """Devuelve el registro IDF de una localidad (KeyError si no existe)."""
    return _TABLA[localidad]


def valor_diseno(localidad: str, duracion: int = DURACION_DISENO) -> float:
    """Intensidad de diseno [mm/h] de una localidad (extremo superior del rango).

    Por defecto usa la duracion de 10 min, que gobierna el diseno de cubiertas.
    """
    return _TABLA[localidad].diseno(duracion)


def es_estimada(localidad: str) -> bool:
    """True si el valor de la localidad es una ESTIMACION por analogia regional
    (a verificar contra la IDF local). False para valores de la tabla de
    referencia y para localidades desconocidas o "Personalizado"."""
    registro = _TABLA.get(localidad)
    return bool(registro and registro.estimado)
