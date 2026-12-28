"""
Conducciones a presion: calculo de un tramo y seleccion de diametro.

Usa `core.presion` (Darcy-Weisbach / Colebrook) con las tablas de rugosidad y
viscosidad de `datos/`. Las rugosidades de la tabla estan en mm y algunas son un
rango (p. ej. concreto 0,3-3 mm): por defecto se toma el extremo SUPERIOR (mayor
perdida, del lado seguro).
"""

from __future__ import annotations

from ..core import presion
from ..datos import presion as datos_presion
from ..datos import rugosidad as datos_rugosidad
from ..datos import viscosidad as datos_viscosidad

FLUIDO_DEFECTO = "Agua"
VELOCIDAD_MAX_DEFECTO = 2.0  # [m/s] limite habitual de velocidad en impulsiones de agua


def rugosidad_mm(material: str, criterio: str = "conservador") -> float:
    """Rugosidad absoluta [mm] del material. Si la tabla trae un rango:
    "conservador" = maximo, "minimo" = minimo, "medio" = promedio."""
    valor = datos_rugosidad.rugosidad(material)
    if isinstance(valor, tuple):
        minimo, maximo = valor
        return {"conservador": maximo, "minimo": minimo,
                "medio": 0.5 * (minimo + maximo)}[criterio]
    return float(valor)


def calcular_tramo(caudal_ls: float, diametro_mm: float, longitud_m: float,
                   material: str, fluido: str = FLUIDO_DEFECTO,
                   suma_k: float = 0.0, criterio_rugosidad: str = "conservador"):
    """Perdida de carga de un tramo. Caudal en l/s, diametro (interno) en mm."""
    return presion.perdida_tramo(
        caudal_ls / 1000.0, diametro_mm / 1000.0, longitud_m,
        rugosidad_mm(material, criterio_rugosidad) / 1000.0,
        datos_viscosidad.viscosidad(fluido), suma_k)


def caudal_disponible(carga_m: float, diametro_mm: float, longitud_m: float, material: str,
                      fluido: str = FLUIDO_DEFECTO, suma_k: float = 0.0, criterio_rugosidad: str = "conservador"):
    """Problema inverso: el caudal que pasa por el tramo cuando se dispone de `carga_m` metros de carga (por ejemplo, la
    altura de un tanque). Devuelve el `ResultadoPresion` de ese caudal."""
    q = presion.caudal_para_perdida(
        carga_m, diametro_mm / 1000.0, longitud_m, rugosidad_mm(material, criterio_rugosidad) / 1000.0,
        datos_viscosidad.viscosidad(fluido), suma_k)
    return calcular_tramo(q * 1000.0, diametro_mm, longitud_m, material, fluido, suma_k, criterio_rugosidad)


def seleccionar_diametro(caudal_ls: float, longitud_m: float, material: str,
                         fluido: str = FLUIDO_DEFECTO, suma_k: float = 0.0,
                         velocidad_max: float = VELOCIDAD_MAX_DEFECTO,
                         perdida_max_m: float | None = None,
                         diametros_mm: list[float] | None = None,
                         criterio_rugosidad: str = "conservador"):
    """Menor diametro de la lista que cumple V <= `velocidad_max` y, si se
    indica, perdida total <= `perdida_max_m`. Devuelve `ResultadoPresion`, o
    None si ninguno alcanza.

    `diametros_mm` son diametros INTERNOS: por defecto se usan los nominales de
    `datos.presion`; para un tubo concreto pasar la lista de su catalogo."""
    candidatos = sorted(diametros_mm if diametros_mm is not None
                        else datos_presion.DIAMETROS_MM)
    for diametro in candidatos:
        res = calcular_tramo(caudal_ls, diametro, longitud_m, material, fluido,
                             suma_k, criterio_rugosidad)
        if res.velocidad > velocidad_max:
            continue
        if perdida_max_m is not None and res.perdida_total > perdida_max_m:
            continue
        return res
    return None
