"""Coeficientes de presión externa Cp (Figura 3, CIRSOC 102-2005): paredes y cubiertas del SPRFV.

Fuente: Figura 3 «Coeficientes de presión externa, Cp — Edificios cerrados total o parcialmente», para todo h
(PDF 2005, págs. Figuras-31 y -32), leída de la imagen de la página. Las paredes son idénticas a la 2025; las
cubiertas difieren en que la 2005 NO da un segundo valor (-0,18) en las celdas donde la 2025 sí. Los valores con
asterisco («*», p. ej. 0,0*) «se dan para fines de interpolación» y no son un caso de carga real (Nota 2): por eso el
caso de presión se informa solo si resulta positivo (> 0).

Se reutiliza el motor de interpolación del núcleo 2025 (misma regla: Nota 2 de ambas figuras, interpolación lineal
entre valores del mismo signo, 0,0 donde no hay valor del mismo signo, sin extrapolar).
"""

from __future__ import annotations

import math

from ..edificio_sprfv import coeficientes_presion as c25
from ..edificio_sprfv.coeficientes_presion import CasosCp, _ZonaBajaPendiente

# Paredes (Figura 3, tabla de paredes): idénticas a la 2025.
cp_pared_barlovento = c25.cp_pared_barlovento
cp_pared_lateral = c25.cp_pared_lateral
cp_pared_sotavento = c25.cp_pared_sotavento
factor_reduccion_area = c25.factor_reduccion_area  # Figura 3, nota **: 10 m² → 1,0; 25 → 0,9; ≥ 100 → 0,8

# Cubierta a barlovento, normal a la cumbrera, θ ≥ 10°: (succión, presión). None = la tabla no imprime valor.
_BARLOVENTO_2005: dict[float, dict[float, tuple[float | None, float | None]]] = {
    0.25: {
        10: (-0.7, None), 15: (-0.5, 0.0), 20: (-0.3, 0.2), 25: (-0.2, 0.3),
        30: (-0.2, 0.3), 35: (0.0, 0.4), 45: (None, 0.4),
    },
    0.5: {
        10: (-0.9, None), 15: (-0.7, None), 20: (-0.4, 0.0), 25: (-0.3, 0.2),
        30: (-0.2, 0.2), 35: (-0.2, 0.3), 45: (0.0, 0.4),
    },
    1.0: {
        10: (-1.3, None),  # nota ** (reducible por área)
        15: (-1.0, None), 20: (-0.7, None), 25: (-0.5, 0.0), 30: (-0.3, 0.2), 35: (-0.2, 0.2), 45: (0.0, 0.3),
    },
}

_SOTAVENTO_2005: dict[float, dict[float, float]] = {
    0.25: {10: -0.3, 15: -0.5, 20: -0.6},
    0.5: {10: -0.5, 15: -0.5, 20: -0.6},
    1.0: {10: -0.7, 15: -0.6, 20: -0.6},
}

# Normal a la cumbrera con θ < 10° y paralela a la cumbrera (cualquier θ): por distancia al borde de barlovento.
_ZONAS_BAJA_2005: dict[float, list[_ZonaBajaPendiente]] = {
    0.5: [
        _ZonaBajaPendiente(0.0, 0.5, -0.9, 0.0, False),
        _ZonaBajaPendiente(0.5, 1.0, -0.9, 0.0, False),
        _ZonaBajaPendiente(1.0, 2.0, -0.5, 0.0, False),
        _ZonaBajaPendiente(2.0, math.inf, -0.3, 0.0, False),
    ],
    1.0: [
        _ZonaBajaPendiente(0.0, 0.5, -1.3, 0.0, True),
        _ZonaBajaPendiente(0.5, math.inf, -0.7, 0.0, False),
    ],
}


def cp_cubierta_normal_cumbrera_barlovento(theta: float, h: float, L: float) -> CasosCp:
    """Cp de cubierta a barlovento, viento normal a la cumbrera, θ ≥ 10° (Figura 3). Usar con qh."""

    if theta < 10:
        raise ValueError("Para θ < 10° con viento normal a la cumbrera corresponde cp_cubierta_zona_baja_pendiente.")
    hl = h / L
    return CasosCp(
        succion=c25._interpolar_rama_h_l_barlovento(_BARLOVENTO_2005, theta, hl, indice_rama=0),
        presion=c25._interpolar_rama_h_l_barlovento(_BARLOVENTO_2005, theta, hl, indice_rama=1),
    )


def cp_cubierta_normal_cumbrera_sotavento(theta: float, h: float, L: float) -> float:
    """Cp de cubierta a sotavento, viento normal a la cumbrera, θ ≥ 10° (Figura 3). Usar con qh."""

    if theta < 10:
        raise ValueError("Para θ < 10° con viento normal a la cumbrera corresponde cp_cubierta_zona_baja_pendiente.")
    return c25._interpolar_h_l_sotavento(_SOTAVENTO_2005, theta, h / L)


def cp_cubierta_zona_baja_pendiente(h: float, L: float, distancia_borde: float) -> CasosCp:
    """Cp de cubierta por distancia al borde de barlovento (θ < 10° normal a la cumbrera, o paralela a la
    cumbrera con cualquier θ) (Figura 3); h/L se interpola entre 0,5 y 1,0 sin extrapolar. Usar con qh."""

    if distancia_borde < 0:
        raise ValueError("distancia_borde debe ser >= 0.")
    keys = sorted(_ZONAS_BAJA_2005)
    hl = min(max(h / L, keys[0]), keys[-1])

    def valor(clave: float) -> float:
        d = distancia_borde / h
        zonas = _ZONAS_BAJA_2005[clave]
        for z in zonas:
            if z.distancia_desde <= d < z.distancia_hasta:
                return z.succion
        return zonas[-1].succion

    succion = c25._interpolar_lineal(hl, keys[0], valor(keys[0]), keys[-1], valor(keys[-1]))
    return CasosCp(succion=succion, presion=0.0)
