"""(GCp) de C&R de cubiertas que no son a dos / cuatro aguas — CIRSOC 102-2005, h ≤ 20 m.

Curvas leídas de las figuras del PDF (ampliadas y contrastadas con los valores impresos al borde de cada gráfico):
- Figura 5C (escalonadas), p. Figuras-38: usa la Fig. 5B (θ ≤ 10°) con reglas propias en la intersección con el muro superior.
- Figura 6 (dos aguas múltiples), p. Figuras-39: 10° < θ ≤ 30° y 30° < θ ≤ 45°; θ ≤ 10° → Fig. 5B (Nota 5).
- Figura 7A (vertiente única), pp. Figuras-40 y -41: 3° < θ ≤ 10° (zonas 1, 2, 2', 3, 3') y 10° < θ ≤ 30°; θ ≤ 3° → Fig. 5B.
- Figura 7B (diente de sierra), p. Figuras-42: θ > 10° (θ ≤ 10° → Fig. 5B, Nota 5).
Cúpulas y cubiertas abovedadas: la edición 2005 no da GCp de C&R en las Figs. 5 a 8 (solo Cp del SPRFV en la Tabla 8)."""

from __future__ import annotations

from ..edificio_cr.coeficientes_presion_cr import CasosCpCR, ZonaCubierta, ZonaPared, gcp_multitramo_log
from . import coeficientes as c5

Curva = list[tuple[float, float]]

FORMAS_ADICIONALES_2005 = ("escalonada", "dos_aguas_multiple", "vertiente_unica", "diente_sierra")

# --- Figura 6: dos aguas múltiples ----------------------------------------------------------------------------------
_F6 = {
    "10-30": ([(1.0, 0.6), (10.0, 0.4)], {"1": [(1.0, -1.6), (10.0, -1.4)], "2": [(1.0, -2.2), (10.0, -1.7)],
                                           "3": [(1.0, -2.7), (10.0, -1.7)]}),
    "30-45": ([(1.0, 1.0), (10.0, 0.8)], {"1": [(1.0, -2.0), (10.0, -1.1)], "2": [(1.0, -2.5), (10.0, -1.7)],
                                           "3": [(1.0, -2.6), (10.0, -1.7)]}),
}

# --- Figura 7A: vertiente única -------------------------------------------------------------------------------------
_F7A = {
    "3-10": ([(1.0, 0.3), (10.0, 0.2)], {"1": [(1.0, -1.1), (10.0, -1.1)], "2": [(1.0, -1.3), (10.0, -1.2)],
                                         "2'": [(1.0, -1.6), (10.0, -1.5)], "3": [(1.0, -1.8), (10.0, -1.2)],
                                         "3'": [(1.0, -2.6), (10.0, -1.6)]}),
    "10-30": ([(1.0, 0.4), (10.0, 0.3)], {"1": [(1.0, -1.3), (10.0, -1.1)], "2": [(1.0, -1.6), (10.0, -1.2)],
                                          "3": [(1.0, -2.9), (10.0, -2.0)]}),
}

# --- Figura 7B: diente de sierra (θ > 10°) --------------------------------------------------------------------------
_F7B_POSITIVO = {"1": [(1.0, 0.7), (50.0, 0.4)], "2": [(1.0, 1.1), (10.0, 0.8)], "3": [(1.0, 0.8), (10.0, 0.7)]}
_F7B_NEGATIVO = {"1": [(1.0, -2.2), (50.0, -1.1)], "2": [(1.0, -3.2), (50.0, -1.6)],
                 "3A": [(1.0, -4.1), (10.0, -3.7), (50.0, -2.1)], "3BCD": [(1.0, -2.6), (10.0, -2.6), (50.0, -1.9)]}

THETA_MAX = {"escalonada": 10.0, "dos_aguas_multiple": 45.0, "vertiente_unica": 30.0, "diente_sierra": 45.0}


def _zona_5b(clave: str) -> ZonaCubierta:
    return {"1": ZonaCubierta.ZONA_1, "2": ZonaCubierta.ZONA_2, "3": ZonaCubierta.ZONA_3}[clave]


def zonas_forma(forma: str, theta: float) -> tuple[list[str], str]:
    """(claves de zona de cubierta, figura) de la forma y la inclinación."""
    if forma not in FORMAS_ADICIONALES_2005:
        raise ValueError(f"Forma {forma!r} sin figura en la edición 2005.")
    if theta < 0 or theta > THETA_MAX[forma]:
        raise ValueError(f"θ = {theta:g}° fuera del rango de la figura de la cubierta {forma.replace('_', ' ')} "
                         f"(0° a {THETA_MAX[forma]:g}°).")
    if forma == "escalonada":
        return ["1", "2", "3"], "Fig. 5C (con valores de la Fig. 5B, θ ≤ 10°)"
    if forma == "vertiente_unica":
        if theta <= 3.0:
            return ["1", "2", "3"], "Fig. 7A, Nota 5 (θ ≤ 3°: valores de la Fig. 5B)"
        if theta <= 10.0:
            return ["1", "2", "2'", "3", "3'"], "Fig. 7A (3° < θ ≤ 10°)"
        return ["1", "2", "3"], "Fig. 7A cont. (10° < θ ≤ 30°)"
    if theta <= 10.0:
        nombre = "Fig. 6" if forma == "dos_aguas_multiple" else "Fig. 7B"
        return ["1", "2", "3"], f"{nombre}, Nota 5 (θ ≤ 10°: valores de la Fig. 5B)"
    if forma == "dos_aguas_multiple":
        return ["1", "2", "3"], "Fig. 6 (10° < θ ≤ 30°)" if theta <= 30 else "Fig. 6 (30° < θ ≤ 45°)"
    return ["1", "2", "3"], "Fig. 7B (θ > 10°)"


def gcp_forma_2005(forma: str, theta: float, clave: str, area_m2: float, modulo_a: bool = True) -> CasosCpCR:
    """GCp de la zona ``clave`` («1», «2», «2'», «3», «3'») de la cubierta ``forma`` con inclinación θ.

    ``modulo_a``: solo diente de sierra; True = vano A (a barlovento), False = vanos B, C y D (cambia la zona 3)."""
    claves, _ = zonas_forma(forma, theta)
    if clave not in claves:
        raise ValueError(f"La zona {clave!r} no existe en esa figura para θ = {theta:g}°.")
    if forma == "escalonada" or theta <= (3.0 if forma == "vertiente_unica" else 10.0):
        return c5.gcp_cubierta_2005(min(theta, 10.0), _zona_5b(clave), area_m2)
    if forma == "dos_aguas_multiple":
        pos, neg = _F6["10-30" if theta <= 30 else "30-45"]
        return CasosCpCR(gcp_multitramo_log(area_m2, pos), gcp_multitramo_log(area_m2, neg[clave]))
    if forma == "vertiente_unica":
        pos, neg = _F7A["3-10" if theta <= 10 else "10-30"]
        return CasosCpCR(gcp_multitramo_log(area_m2, pos), gcp_multitramo_log(area_m2, neg[clave]))
    neg_clave = clave if clave != "3" else ("3A" if modulo_a else "3BCD")
    return CasosCpCR(gcp_multitramo_log(area_m2, _F7B_POSITIVO[clave]), gcp_multitramo_log(area_m2, _F7B_NEGATIVO[neg_clave]))


def gcp_escalonada_interseccion_2005(clave: str, area_m2: float, theta: float) -> CasosCpCR:
    """Fig. 5C, Nota 1: en la intersección con el muro superior la zona 3 se trata como zona 2 y la zona 2 como zona 1; el GCp
    positivo es el de las paredes (Fig. 5A) en la franja rayada de ancho b."""
    reemplazo = {"3": "2", "2": "1", "1": "1"}[clave]
    neg = c5.gcp_cubierta_2005(min(theta, 10.0), _zona_5b(reemplazo), area_m2).negativo
    pos = c5.gcp_pared_2005(ZonaPared.ZONA_4, area_m2, theta).positivo
    return CasosCpCR(pos, neg)


def ancho_franja_b(h1: float) -> float:
    """Fig. 5C: b = 1,5·h1, no mayor que 30 m (h1 ≥ 3 m)."""
    if h1 < 3.0:
        raise ValueError("h1 debe ser ≥ 3 m (Fig. 5C).")
    return min(1.5 * h1, 30.0)
