"""Paneles solares paralelos a la superficie del techo (tolerancia
2°), h2<=0,25 m, en edificios cerrados, parcialmente cerrados o
parcialmente abiertos de todas las alturas e inclinaciones de techo.

Fuente normativa: CIRSOC 102-25, Cap. 4, Art. 4.5.4, Ec. (4.5-7), Fig.
4.5-8 (págs. Cap.4-111/112 y Cap.4-131 del PDF). Verificado leyendo el
texto completo del artículo y renderizando la Fig. 4.5-8 (250 dpi):
gráfico log-x con un único quiebre entre A=1 y A=10 m2, ambos puntos
caen exactos sobre grilla -- no hizo falta pixel-conteo.

Campo de aplicación (no validado por este módulo, son límites de
instalación): omega<=2° (paralelo al techo), h2<=0,25 m, huelgo>=6 mm
entre paneles con separación entre huelgos<=2,1 m, conjunto a >=2*h2
del borde del techo/cumbrera/limatesa.

A diferencia del Art. 4.5.3 (paneles inclinados, con curvas de
(GCrn)nom propias en la Fig. 4.5-7), este artículo NO trae
coeficientes de presión propios: (GCp) se toma directamente de "las
figuras apropiadas del Capítulo 5" (C&R de techos, ya implementadas
en ``edificio_cr.coeficientes_presion_cr`` u otros módulos de C&R
según la forma de cubierta) -- no se duplica esa lógica acá, solo se
combina con los factores E y ``gamma_a`` propios de este artículo.
"""

from __future__ import annotations

from ..edificio_cr.coeficientes_presion_cr import gcp_multitramo_log

_GAMMA_A_PUNTOS: list[tuple[float, float]] = [(1.0, 0.8), (10.0, 0.4)]
"""Fig. 4.5-8: plateau en 0,8 para A<=1 m2, log-lineal hasta 0,4 en
A=10 m2, plateau en 0,4 para A>=10 m2."""


def factor_ecualizacion_presion(area_m2: float) -> float:
    """gamma_a: factor de ecualización de presión de la matriz solar
    (Fig. 4.5-8), según el área de viento efectiva del panel/elemento
    considerado (no normalizada, a diferencia de An del Art. 4.5.3)."""

    if area_m2 <= 0:
        raise ValueError("area_m2 debe ser > 0.")
    return gcp_multitramo_log(area_m2, _GAMMA_A_PUNTOS)


def panel_expuesto_paralelo(d0: float, h: float, d1: float | None = None, d2: float | None = None) -> bool:
    """Un panel se define como expuesto (Art. 4.5.4) si d0>0,5h Y
    (d1>1,25 m O d2>1,25 m).

    A diferencia de ``techo_bajo_perfil.panel_expuesto`` (Art. 4.5.3),
    el umbral acá es fijo en 1,25 m (sin el término máx(4h2;...): h2
    está limitado a 0,25 m en este artículo, por lo que 4h2<=1,0 m
    nunca supera el piso de 1,25 m del Art. 4.5.3 -- el reglamento
    directamente omite ese término acá). ``d1``/``d2`` en ``None``
    cuando la distancia no está definida (fila simple), igual criterio
    que en el Art. 4.5.3: se toma como condición cumplida.
    """

    if h <= 0:
        raise ValueError("h debe ser positiva.")
    if d0 <= 0.5 * h:
        return False
    cond1 = d1 is None or d1 > 1.25
    cond2 = d2 is None or d2 > 1.25
    return cond1 or cond2


def factor_borde_conjunto_paralelo(gcp: float, expuesto: bool) -> float:
    """E: factor de borde de conjunto (Art. 4.5.4, igual definición
    que en el Art. 4.5.3). A diferencia de ``techo_bajo_perfil``
    (donde (GCrn)nom es una magnitud sin signo propio y el signo lo
    decide el llamador), acá (GCp) ya viene con signo desde las
    figuras del Cap. 5: E=1,5 solo si la carga es de levantamiento
    (gcp<0) y el panel está expuesto; E=1,0 en cualquier otro caso.
    """

    if gcp < 0.0 and expuesto:
        return 1.5
    return 1.0


def calcular_presion_panel_paralelo(qh: float, gcp: float, e: float, gamma_a: float) -> float:
    """p = qh*(GCp)*E*gamma_a, Ec. (4.5-7). ``qh`` evaluada a la
    altura media de cubierta h."""

    if qh <= 0:
        raise ValueError("qh debe ser positiva.")
    return qh * gcp * e * gamma_a
