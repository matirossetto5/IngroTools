"""Solados no adheridos (piezas apoyadas sin fijaciones sobre
pedestales) de cubiertas de edificios de todas las alturas, con
inclinaciones <=7°.

Fuente normativa: CIRSOC 102-25, Cap. 5, Art. 5.12, Ec. (5.12-1) (pág.
Cap.5-163 del PDF). Verificado leyendo el texto completo del
artículo.

Este artículo NO trae coeficientes propios: el propio texto da 3
alternativas para CLnet --
(a) tomarlo directamente igual al (GCp) de la Fig. 5.3-2A (techos
    h<=20m, ya implementado en
    ``edificio_cr.coeficientes_presion_cr.gcp_cubierta_baja_pendiente``)
    o de la Fig. 5.4-1 (techos h>20m, ya implementado en
    ``edificio_cr.parte2_h_mayor_20m.gcp_cubierta_pared_h_mayor_20``);
(b) ensayos en túnel de viento (Cap. 6, no implementado en este
    proyecto);
(c) métodos de literatura reconocida (fuera de alcance).

No se duplica la lógica de (a): se documenta el dispatch acá y se
deja a cargo de quien ensambla el cálculo elegir la figura según la
altura del edificio (mismo criterio que el Art. 4.4.2 del Bloque
Cartel-1 y el Art. 5.11 del Bloque PS-1, ambos dispatch puros sin
función propia). Este módulo solo aporta la Ec. (5.12-1).
"""

from __future__ import annotations


def calcular_presion_solado(qh: float, cl_net: float) -> float:
    """p = qh*CLnet, Ec. (5.12-1): presión de diseño neta de
    levantamiento para piezas de solado de cubierta.

    ``qh`` evaluada a la altura media h de la cubierta sobre la que
    se apoya el solado, exposición del Art. 1.7.3. ``cl_net`` es el
    (GCp) de la Fig. 5.3-2A o 5.4-1 según corresponda (opción (a) del
    Art. 5.12) -- ver docstring del módulo.
    """

    if qh <= 0:
        raise ValueError("qh debe ser positiva.")
    return qh * cl_net
