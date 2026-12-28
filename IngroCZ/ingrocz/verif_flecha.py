"""
Verificación de servicio — flecha admisible (plano SERVICIO: combinaciones sin mayorar).

CIRSOC 303 no fija un límite de flecha para correas: es un criterio de uso y lo elige el
proyectista. Por defecto, según el tipo de elemento:
    - correas de cubierta o laterales (pared): L/150;
    - correas de entrepiso: L/300;
y se puede indicar otro denominador (L/180, L/200…) cuando lo pide el revestimiento o el
pliego.
"""

from __future__ import annotations

from .dominio import PasoCalculo, ResultadoVerificacion

DENOMINADOR_CUBIERTA_LATERAL = 150.0
DENOMINADOR_ENTREPISO = 300.0

_DENOMINADORES: dict[str, float] = {
    "cubierta": DENOMINADOR_CUBIERTA_LATERAL,
    "lateral": DENOMINADOR_CUBIERTA_LATERAL,
    "entrepiso": DENOMINADOR_ENTREPISO,
}


def denominador_limite(tipo_elemento: str, propio: float | None = None) -> float:
    """El n de L/n: el `propio` si se indicó, o el del uso del elemento."""
    if tipo_elemento not in _DENOMINADORES:
        raise ValueError(
            f"tipo_elemento inválido {tipo_elemento!r}. Valores válidos: "
            f"{sorted(_DENOMINADORES)}."
        )
    if propio is None:
        return _DENOMINADORES[tipo_elemento]
    if not 50.0 <= propio <= 2000.0:
        raise ValueError(f"El límite de flecha L/{propio:g} no es razonable: usá un denominador entre 50 y 2000.")
    return propio


def flecha_admisible(L: float, tipo_elemento: str, denominador: float | None = None) -> float:
    """Límite de flecha [m], L/n. `L` = distancia entre apoyos del plano que se verifica [m]."""
    return L / denominador_limite(tipo_elemento, denominador)


def verificar_flecha(
    L: float, flecha_max: float, tipo_elemento: str,
    nombre: str = "Flecha admisible", denominador: float | None = None,
) -> ResultadoVerificacion:
    """Verifica flecha_max <= L/n. `flecha_max` [m]: la mayor entre todas las combinaciones
    de SERVICIO. `denominador`: límite propio del proyecto (`None` = según `tipo_elemento`)."""
    n = denominador_limite(tipo_elemento, denominador)
    admisible = L / n
    origen = "según el uso del elemento" if denominador is None else "indicado por el usuario"
    return ResultadoVerificacion.comparar(
        nombre, "Servicio (criterio de uso, no CIRSOC 303)", "SERVICIO", flecha_max, admisible, unidad="m",
        notas=f"elemento: {tipo_elemento}; límite L/{n:g} ({origen}) = {admisible:.4f} m; L={L:.3f} m.",
        formula=f"δ ≤ L/{n:g}",
        formula_tex=rf"\delta \leq \frac{{L}}{{{n:g}}}",
        pasos=[
            PasoCalculo("L", "Distancia entre apoyos", L, "m", simbolo_tex="L"),
            PasoCalculo("n", f"Denominador del límite ({origen})", n, "-",
                        "Criterio de servicio, no CIRSOC 303", simbolo_tex="n"),
            PasoCalculo("δadm", "Flecha admisible", admisible, "m", simbolo_tex=r"\delta_{adm}"),
        ],
    )
