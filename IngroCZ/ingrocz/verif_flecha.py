"""
Verificación de servicio — flecha admisible (plano SERVICIO, nunca se mezcla
con MAYORADA, ver ARQUITECTURA_FASE0.md).

CIRSOC 303 no fija por sí mismo un límite de flecha para correas (no es un
artículo de resistencia, es un criterio de servicio/uso). El límite L/xxx a
aplicar depende del USO del elemento — decisión del usuario/proyectista, no
derivable del reglamento ni de la geometría de la sección (mismo principio
que `union_apoyo`/`caso_carga`/`posicion` en `verif_aplastamiento.py` o
`R`/aislación en `verif_ltb.py`):
    - correas de CUBIERTA o LATERALES (pared): L/150.
    - correas de ENTREPISO: L/300.

`analisis_correa.py::EnvolventeCorrea.gobernante_flecha` ya da la
combinación de SERVICIO con mayor flecha (`flecha_max`, en metros, ver
convención de signo en `viga_continua.py`); este módulo solo compara ese
valor contra el límite y arma el `ResultadoVerificacion` correspondiente,
igual que el resto de las verificaciones del proyecto.
"""

from __future__ import annotations
from dataclasses import dataclass

from .dominio import PasoCalculo, ResultadoVerificacion

DENOMINADOR_CUBIERTA_LATERAL = 150.0
DENOMINADOR_ENTREPISO = 300.0

_DENOMINADORES: dict[str, float] = {
    "cubierta": DENOMINADOR_CUBIERTA_LATERAL,
    "lateral": DENOMINADOR_CUBIERTA_LATERAL,
    "entrepiso": DENOMINADOR_ENTREPISO,
}


def denominador_limite(tipo_elemento: str) -> float:
    """xxx en L/xxx según el uso del elemento (ver encabezado del módulo)."""
    if tipo_elemento not in _DENOMINADORES:
        raise ValueError(
            f"tipo_elemento inválido {tipo_elemento!r}. Valores válidos: "
            f"{sorted(_DENOMINADORES)}."
        )
    return _DENOMINADORES[tipo_elemento]


def flecha_admisible(L: float, tipo_elemento: str) -> float:
    """Límite de flecha [m], L/xxx. `L` = luz de cálculo [m] (`GeometriaPortico.separacion_porticos`)."""
    return L / denominador_limite(tipo_elemento)


def verificar_flecha(
    L: float, flecha_max: float, tipo_elemento: str,
    nombre: str = "Flecha admisible",
) -> ResultadoVerificacion:
    """
    Verifica flecha_max <= L/xxx. `flecha_max` [m] es la mayor flecha entre
    TODAS las combinaciones de SERVICIO (típicamente
    `EnvolventeCorrea.gobernante_flecha.flecha_max`, ver
    `analisis_correa.py`) — ya en valor absoluto. `tipo_elemento` define el
    límite L/xxx (`'cubierta'`, `'lateral'` o `'entrepiso'`).
    """
    denom = denominador_limite(tipo_elemento)
    admisible = L / denom
    ratio = abs(flecha_max) / admisible if admisible > 0 else float("inf")
    return ResultadoVerificacion(
        nombre=nombre,
        articulo="Servicio (criterio de uso, no CIRSOC 303)",
        plano="SERVICIO",
        metodo="NORMATIVO",
        demanda=abs(flecha_max),
        capacidad=admisible,
        ratio=ratio,
        verifica=ratio <= 1.0,
        notas=f"tipo_elemento={tipo_elemento!r}; límite=L/{denom:.0f}={admisible:.4f} m; L={L:.3f} m.",
        formula=f"δ ≤ L/{denom:.0f}",
        formula_tex=rf"\delta \leq \frac{{L}}{{{denom:.0f}}}",
        pasos=[
            PasoCalculo("L", "Luz de cálculo", L, "m", simbolo_tex="L"),
            PasoCalculo("denom", "Denominador del límite (según uso del elemento)", denom, "-",
                        "Criterio de servicio, no CIRSOC 303", simbolo_tex="n"),
            PasoCalculo("admisible", "Flecha admisible", admisible, "m", simbolo_tex=r"\delta_{adm}"),
        ],
    )
