"""
Dimensionado de bajantes pluviales verticales por tramo.

Cada tramo de canaleta descarga en una bajada (ver `core.cubierta`: n_tramos =
n_bajadas). Este modulo toma el caudal a evacuar de cada tramo y le asigna la
bajante vertical que lo evacua, usando la capacidad de flujo anular de
Wyly-Eaton (`core.bajante`).

Flujo de trabajo
----------------
1. `core.lluvia.aporte` da el caudal por tramo (a partir del area de cada
   bajada y la intensidad de lluvia).
2. `seleccionar` elige el menor diametro comercial cuya capacidad cubre ese
   caudal.
3. `dimensionar_tramos` repite la seleccion para una lista de tramos.

La verificacion (capacidad >= aporte) se mantiene separada del aporte pluvial,
igual que en `procedimientos.canales`, para no acoplar la bajante al metodo de
lluvia.
"""

from __future__ import annotations
from dataclasses import dataclass

from ..core import bajante as _bajante
from ..datos import bajantes as _datos


@dataclass
class ResultadoBajante:
    """Bajante asignada a un tramo y su verificacion."""
    tramo: str                 # nombre/etiqueta del tramo
    aporte_m3s: float          # caudal a evacuar del tramo [m3/s]
    nominal: str | None        # diametro comercial elegido (o None si no hay)
    diametro_mm: float         # diametro interno de calculo [mm]
    capacidad_m3s: float       # capacidad de la bajante [m3/s]
    factor_llenado: float      # f usado [-]
    eficiencia: float          # capacidad / aporte  (>= 1 => verifica)
    verifica: bool             # capacidad >= aporte
    detalle: dict              # datos para la memoria


def verificar(capacidad_m3s: float, aporte_m3s: float) -> bool:
    """True si la bajante evacua el caudal aportado por el tramo."""
    return capacidad_m3s >= aporte_m3s


def seleccionar(aporte_m3s: float, tramo: str = "",
                factor_llenado: float = _bajante.FACTOR_LLENADO_DEFECTO,
                rugosidad_mm: float = _bajante.RUGOSIDAD_DEFECTO_MM,
                comerciales: list[tuple[str, float]] | None = None
                ) -> ResultadoBajante:
    """Elige el menor diametro comercial que evacua `aporte_m3s`.

    `comerciales` es una lista de pares (nominal, interno_mm); por defecto usa
    la tabla de `datos.bajantes`. Si ningun diametro alcanza, devuelve el mayor
    disponible con `verifica = False` (queda a la vista que no hay seccion
    suficiente y hay que desdoblar el tramo o subir el factor de llenado).
    """
    if aporte_m3s < 0:
        raise ValueError("El caudal a evacuar no puede ser negativo.")
    if comerciales is None:
        comerciales = _datos.diametros_comerciales()
    if not comerciales:
        raise ValueError("La lista de diametros comerciales esta vacia.")
    # El algoritmo de abajo asume `comerciales` ordenados de menor a mayor
    # diametro interno (busca el "primer diametro que alcanza"); se ordena
    # siempre aca para no depender de que quien llame con una lista propia
    # la haya ordenado (si no, el resultado podria no ser el menor real).
    comerciales = sorted(comerciales, key=lambda par: par[1])

    d_teorico = _bajante.diametro_requerido(aporte_m3s, factor_llenado,
                                            rugosidad_mm)

    elegido = None
    for nominal, interno in comerciales:          # ordenados de menor a mayor
        cap = _bajante.capacidad(interno, factor_llenado, rugosidad_mm)
        if cap.caudal_m3s >= aporte_m3s:
            elegido = (nominal, interno, cap)
            break
    if elegido is None:                            # ninguno alcanza: el mayor
        nominal, interno = comerciales[-1]
        cap = _bajante.capacidad(interno, factor_llenado, rugosidad_mm)
        elegido = (nominal, interno, cap)

    nominal, interno, cap = elegido
    eficiencia = cap.caudal_m3s / aporte_m3s if aporte_m3s > 0 else float("inf")
    return ResultadoBajante(
        tramo=tramo,
        aporte_m3s=aporte_m3s,
        nominal=nominal,
        diametro_mm=interno,
        capacidad_m3s=cap.caudal_m3s,
        factor_llenado=factor_llenado,
        eficiencia=eficiencia,
        verifica=verificar(cap.caudal_m3s, aporte_m3s),
        detalle={"diametro_teorico_mm": d_teorico,
                 "rugosidad_mm": rugosidad_mm,
                 "capacidad_ls": cap.caudal_ls,
                 "aporte_ls": aporte_m3s * 1000.0})


def dimensionar_tramos(aportes: list[tuple[str, float]],
                       factor_llenado: float = _bajante.FACTOR_LLENADO_DEFECTO,
                       rugosidad_mm: float = _bajante.RUGOSIDAD_DEFECTO_MM,
                       comerciales: list[tuple[str, float]] | None = None
                       ) -> list[ResultadoBajante]:
    """Dimensiona la bajante de cada tramo.

    `aportes` es una lista de pares (nombre_tramo, caudal_m3s). Devuelve un
    `ResultadoBajante` por tramo, en el mismo orden.
    """
    return [seleccionar(caudal, tramo=nombre, factor_llenado=factor_llenado,
                        rugosidad_mm=rugosidad_mm, comerciales=comerciales)
            for nombre, caudal in aportes]
