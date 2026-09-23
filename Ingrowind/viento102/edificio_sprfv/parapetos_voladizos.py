"""Parapetos y voladizos de cubierta, SPRFV de Edificio.

Fuente normativa: CIRSOC 102-25, Cap. 2, Arts. 2.4.4 "Voladizos de
cubierta" y 2.4.5 "Parapetos" (pág. Cap.2-92 del PDF). Estos dos
artículos habían quedado sin implementar en los Bloques 1e/1f
(``coeficientes_presion.py`` / ``ensamblado.py`` cubrían solo paredes y
cubierta "llana", Fig. 2.4-1) -- se completan acá.

También resuelven, por remisión directa del propio reglamento, el
SPRFV de parapetos y voladizos de "otras estructuras" (Cap. 4, Arts.
4.6 y 4.7: "las cargas de viento sobre parapetos/voladizos de cubierta
se especifican en el artículo 2.4.5/2.4.4 para edificios de todas las
alturas" -- sin coeficientes propios de Cap. 4, se usa este módulo tal
cual).
"""

from __future__ import annotations

# --- Art. 2.4.5: Parapetos -------------------------------------------------

GCPN_PARAPETO_BARLOVENTO: float = 1.5
"""Ec. (2.4-4), Art. 2.4.5: (GCpn) para parapeto a barlovento."""

GCPN_PARAPETO_SOTAVENTO: float = -1.0
"""Ec. (2.4-4), Art. 2.4.5: (GCpn) para parapeto a sotavento."""


def calcular_presion_parapeto_sprfv(qp: float, gcpn: float) -> float:
    """Presión neta combinada sobre un parapeto, para el SPRFV, en
    N/m2. Fuente: CIRSOC 102-25, Art. 2.4.5, Ec. (2.4-4): pp = qp*(GCpn).

    Sin factor G explícito: (GCpn) ya es un coeficiente combinado que
    incluye el efecto de ráfaga y la cancelación de la presión interna
    del propio parapeto (ver comentario C 4.6, citado en el docstring
    del módulo) -- mismo criterio que (GCp)/(GCpi) en el resto del
    reglamento, que tampoco se multiplican por G por separado.

    ``qp`` es la presión dinámica evaluada en la parte superior del
    parapeto (``edificio_sprfv.presion_dinamica.calcular_qz`` con
    z = altura del edificio + altura del parapeto).
    """

    if qp <= 0:
        raise ValueError("qp debe ser positiva.")
    return qp * gcpn


# --- Art. 2.4.4: Voladizos de cubierta -------------------------------------

CP_VOLADIZO_INFERIOR_BARLOVENTO: float = 0.8
"""Art. 2.4.4: Cp de la superficie inferior de un voladizo de cubierta
a barlovento (presión externa positiva, constante, sin tabla)."""


def calcular_presion_voladizo_sprfv(qh: float, g: float, cp_superior: float, cp_inferior: float = CP_VOLADIZO_INFERIOR_BARLOVENTO) -> float:
    """Presión neta de diseño sobre un voladizo de cubierta a
    barlovento, para el SPRFV, en N/m2.

    Fuente: CIRSOC 102-25, Art. 2.4.4: "la presión externa positiva en
    la superficie inferior... Cp=+0,8... combinada con las presiones en
    la superficie superior calculadas usando la Figura 2.4-1."

    FLAG de modelado (el artículo no da una fórmula explícita de
    combinación, a diferencia del C&R análogo -- Art. 5.7, que sí trae
    un ejemplo numérico resuelto en el comentario C 5.3, ver
    ``edificio_cr.parte4_accesorios.calcular_gcp_voladizo``): por
    analogía directa con ese caso ya verificado (misma físca: succión
    en la cara superior + presión positiva en la cara inferior, ambas
    contribuyen al mismo sentido de sustentación), se adopta la misma
    convención de RESTA: p = qh*G*(Cp_superior - Cp_inferior). Si en un
    caso real esto resulta antiintuitivo, verificar manualmente contra
    el Art. 2.4.4 (no hay ejemplo del propio reglamento para este caso
    puntual de SPRFV).

    ``cp_superior`` sale de las funciones de cubierta ya implementadas
    (``edificio_sprfv.coeficientes_presion``, Fig. 2.4-1) para la zona
    del voladizo.
    """

    if qh <= 0:
        raise ValueError("qh debe ser positiva.")
    return qh * g * (cp_superior - cp_inferior)
