"""Ensamblado final de la fuerza de viento de diseño para paredes
libres llenas y carteles libres llenos (SPRFV).

Fuente normativa: CIRSOC 102-25, Art. 4.4.1, Ec. (4.4-1):
F = qh * G * Cf * As

donde qh es la presión dinámica a la altura h del cartel (Art. 1.13.2,
``edificio_sprfv.presion_dinamica.calcular_qh``) y G es el factor de
efecto de ráfaga (Art. 1.9, ``edificio_sprfv.factor_rafaga``) -- ambos
ya implementados en el Cap. 1, no se duplican acá.

--------------------------------------------------------------------
Art. 4.4.2 (Carteles llenos adosados a pared) -- NO tiene coeficientes
propios: el reglamento remite literalmente a "los procedimientos para
las presiones de viento sobre las paredes de acuerdo con el Capítulo 5,
tomando (GCpi) igual a 0". Esto ya está implementado en
``edificio_cr.coeficientes_presion_cr.gcp_pared`` /
``edificio_cr.zonificacion.calcular_a`` (paredes de la Fig. 5.3-1) --
para un cartel adosado, se usa esa función con el GCpi del ensamblado
final puesto en 0 (o, de forma equivalente, usando directamente el GCp
externo sin restar presión interna). No se agrega código nuevo acá
para no duplicar esa lógica: este módulo solo documenta el dispatch.

Condiciones geométricas del Art. 4.4.2 para que aplique esta
equivalencia (verificar antes de reusar el módulo de paredes):
- El cartel está en contacto directo con la pared, o separado <= 1 m; y
- El borde del cartel queda al menos 1 m hacia el interior de los
  bordes libres de la pared (laterales, superior, e inferior si la
  pared está elevada).
--------------------------------------------------------------------
"""

from __future__ import annotations


def calcular_fuerza_cartel(qh: float, g: float, cf: float, area_m2: float) -> float:
    """Fuerza de viento de diseño, en N, Ec. (4.4-1): F = qh*G*Cf*As.

    ``area_m2`` es el área total del cartel/pared libre (Caso A/B) o de
    la franja correspondiente (Caso C, ancho de la franja * s, salvo la
    franja final "Resto").
    """

    if qh <= 0:
        raise ValueError("qh debe ser positiva.")
    if area_m2 <= 0:
        raise ValueError("area_m2 debe ser positiva.")
    return qh * g * cf * area_m2
