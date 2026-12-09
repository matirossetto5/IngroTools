"""Clasificación de cerramiento a partir de las áreas de aberturas (Art. 1.10).

Fuente normativa: CIRSOC 102-25, Art. 1.10 (clasificación de cerramiento) y definiciones del Art. 1.2
(edificio abierto, parcialmente abierto, parcialmente cerrado y cerrado). La clasificación es la entrada de
la Tabla 1.11-1 (GCpi, ver ``presion_interna.py``).

Hasta ahora la clasificación era una entrada directa del usuario. Este módulo la deriva de las áreas
brutas y de aberturas de cada superficie, siguiendo el mismo criterio que la calculadora web «CIRSOC
Viento» (beta, 2026-12-09), con la que se contrastó Ingrowind (``estado/13-contraste-cirsoc-viento-web.md``):

- **Abierto**: cada pared tiene al menos el 80 % de su área abierta, ``Ao >= 0,8·Ag``.
- **Cerrado**: en cada pared, ``Ao <= min(0,4 m²; 0,01·Ag)``.
- **Parcialmente cerrado**: alguna pared cumple a la vez
  1. ``Ao > 1,10·Aoi`` (Aoi: aberturas del resto de la envolvente, cubierta incluida),
  2. ``Ao > min(0,4 m²; 0,01·Ag)`` y
  3. ``Aoi/Agi <= 0,20`` (Agi: área bruta del resto de la envolvente).
- **Parcialmente abierto**: todo lo que no encuadra en las anteriores (categoría residual).

La precedencia es abierto → cerrado → parcialmente cerrado → parcialmente abierto (el abierto prevalece,
Art. 1.10.5 según la web).

**PENDIENTE DE VERIFICAR CONTRA EL PDF**: los umbrales (0,8; 0,4 m²; 0,01; 1,10; 0,20) se tomaron de la
calculadora web y coinciden con las definiciones de ASCE 7-22 (Sec. 26.2, con 4 ft² ≈ 0,37 m² redondeado
a 0,4 m²), en la que se basa la edición 2025. No se releyeron en el PDF del reglamento en esta sesión
(no está en el repositorio).

Comparaciones con tolerancia relativa (como la web): solo para no cambiar de categoría por redondeo de
coma flotante justo en un límite inclusivo/estricto.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from .tipos import ClasificacionCerramiento

AREA_LIMITE_CERRADO_M2 = 0.4
"""Tope absoluto del área de aberturas de una pared «cerrada» (Art. 1.2), en m²."""
FRACCION_LIMITE_CERRADO = 0.01
"""Fracción del área bruta de la pared que puede estar abierta en un edificio cerrado (Art. 1.2)."""
FRACCION_ABIERTO = 0.8
"""Fracción mínima abierta de cada pared en un edificio abierto (Art. 1.2)."""
FACTOR_DOMINANTE = 1.10
"""Ao > 1,10·Aoi: la pared con aberturas dominantes (Art. 1.2, parcialmente cerrado)."""
FRACCION_RESTO_MAXIMA = 0.20
"""Aoi/Agi <= 0,20: el resto de la envolvente sigue mayormente cerrado (Art. 1.2, parcialmente cerrado)."""

CUBIERTA = "cubierta"


def _mayor(a: float, b: float) -> bool:
    """a > b, sin que el redondeo de coma flotante cambie un límite."""
    return a - b > 32 * 2.220446049250313e-16 * max(1.0, abs(a), abs(b))


@dataclass(frozen=True)
class Superficie:
    """Área bruta y área de aberturas de una superficie de la envolvente, en m²."""

    area_bruta: float
    area_aberturas: float

    def __post_init__(self) -> None:
        if not (math.isfinite(self.area_bruta) and self.area_bruta > 0):
            raise ValueError("El área bruta de cada superficie debe ser positiva.")
        if not (math.isfinite(self.area_aberturas) and self.area_aberturas >= 0):
            raise ValueError("El área de aberturas no puede ser negativa (cero si no hay).")
        if self.area_aberturas > self.area_bruta * (1 + 1e-9):
            raise ValueError(
                f"El área de aberturas ({self.area_aberturas:g} m²) supera el área bruta de la superficie "
                f"({self.area_bruta:g} m²)."
            )


@dataclass(frozen=True)
class ComparacionPared:
    """Las tres condiciones de la definición evaluadas para una pared."""

    nombre: str
    area_bruta: float
    area_aberturas: float
    limite_cerrado: float
    aberturas_resto: float
    area_bruta_resto: float
    cerrada: bool
    abierta: bool
    dominante: bool
    supera_limite_cerrado: bool
    resto_dentro_del_limite: bool

    @property
    def parcialmente_cerrada(self) -> bool:
        return self.dominante and self.supera_limite_cerrado and self.resto_dentro_del_limite

    @property
    def relacion_resto(self) -> float:
        return self.aberturas_resto / self.area_bruta_resto if self.area_bruta_resto > 0 else 0.0


@dataclass(frozen=True)
class ResultadoClasificacion:
    clasificacion: ClasificacionCerramiento
    comparaciones: list[ComparacionPared]

    @property
    def paredes_dominantes(self) -> list[str]:
        return [c.nombre for c in self.comparaciones if c.parcialmente_cerrada]

    def resumen(self) -> list[str]:
        """Líneas de texto para la memoria: una por pared con las tres condiciones."""
        lineas = []
        for c in self.comparaciones:
            lineas.append(
                f"{c.nombre}: Ag = {c.area_bruta:.2f} m², Ao = {c.area_aberturas:.2f} m² "
                f"(límite de cerrado min(0,4; 0,01·Ag) = {c.limite_cerrado:.2f} m²); "
                f"Aoi = {c.aberturas_resto:.2f} m², Aoi/Agi = {c.relacion_resto:.3f}"
                + (" → abertura dominante (parcialmente cerrado)" if c.parcialmente_cerrada else "")
            )
        return lineas


def clasificar_cerramiento(paredes: dict[str, Superficie], cubierta: Superficie | None = None) -> ResultadoClasificacion:
    """Clasificación de cerramiento según las definiciones del Art. 1.2 / Art. 1.10.

    ``paredes``: cada pared exterior (al menos dos) con su área bruta y de aberturas. ``cubierta``:
    opcional; sus aberturas cuentan en el «resto de la envolvente» (Aoi, Agi) de cada pared, pero la
    cubierta no se evalúa como pared que recibe presión positiva.
    """

    if len(paredes) < 2:
        raise ValueError("Se necesitan al menos dos paredes para clasificar el cerramiento.")
    superficies = dict(paredes)
    if cubierta is not None:
        superficies[CUBIERTA] = cubierta
    bruta_total = sum(s.area_bruta for s in superficies.values())
    aberturas_total = sum(s.area_aberturas for s in superficies.values())

    comparaciones = []
    for nombre, s in paredes.items():
        limite = min(AREA_LIMITE_CERRADO_M2, FRACCION_LIMITE_CERRADO * s.area_bruta)
        resto_aberturas = aberturas_total - s.area_aberturas
        resto_bruta = bruta_total - s.area_bruta
        relacion_resto = resto_aberturas / resto_bruta
        comparaciones.append(ComparacionPared(
            nombre=nombre,
            area_bruta=s.area_bruta,
            area_aberturas=s.area_aberturas,
            limite_cerrado=limite,
            aberturas_resto=resto_aberturas,
            area_bruta_resto=resto_bruta,
            cerrada=not _mayor(s.area_aberturas, limite),
            abierta=not _mayor(FRACCION_ABIERTO * s.area_bruta, s.area_aberturas),
            dominante=_mayor(s.area_aberturas, FACTOR_DOMINANTE * resto_aberturas),
            supera_limite_cerrado=_mayor(s.area_aberturas, limite),
            resto_dentro_del_limite=not _mayor(relacion_resto, FRACCION_RESTO_MAXIMA),
        ))

    if all(c.abierta for c in comparaciones):
        clasificacion = ClasificacionCerramiento.ABIERTO
    elif all(c.cerrada for c in comparaciones):
        clasificacion = ClasificacionCerramiento.CERRADO
    elif any(c.parcialmente_cerrada for c in comparaciones):
        clasificacion = ClasificacionCerramiento.PARCIALMENTE_CERRADO
    else:
        clasificacion = ClasificacionCerramiento.PARCIALMENTE_ABIERTO
    return ResultadoClasificacion(clasificacion=clasificacion, comparaciones=comparaciones)


def areas_brutas_nave_dos_aguas(
    dimension_cumbrera: float, dimension_normal_cumbrera: float, h: float, theta: float
) -> tuple[dict[str, float], float]:
    """Áreas brutas de una nave a dos aguas simétrica (o plana) a partir de los datos del SPRFV.

    ``h`` es la altura media de cubierta (Art. 1.3), igual que en el resto del núcleo: para θ <= 10° el
    alero está a h; si no, a ``h − (normal/4)·tan θ`` (mismo criterio que ``reportes/visual_edificio.py``).
    Devuelve (paredes, cubierta): las dos paredes longitudinales (paralelas a la cumbrera) son rectángulos
    alero × cumbrera; los dos hastiales suman el triángulo del techo; la cubierta es el área real
    (planta / cos θ).
    """

    if min(dimension_cumbrera, dimension_normal_cumbrera, h) <= 0:
        raise ValueError("Las dimensiones y la altura deben ser positivas.")
    tan_theta = math.tan(math.radians(theta))
    subida = dimension_normal_cumbrera / 2 * tan_theta
    alero = h if theta <= 10 else h - subida / 2
    if alero <= 0:
        raise ValueError("Con esa pendiente y altura media el alero queda bajo el terreno.")
    longitudinal = dimension_cumbrera * alero
    hastial = dimension_normal_cumbrera * (alero + subida / 2)
    paredes = {
        "Pared longitudinal 1": longitudinal,
        "Pared longitudinal 2": longitudinal,
        "Hastial 1": hastial,
        "Hastial 2": hastial,
    }
    cubierta = dimension_cumbrera * dimension_normal_cumbrera / math.cos(math.radians(theta))
    return paredes, cubierta
