"""C&R de Edificio, Parte 4: accesorios, equipamientos y estructuras
sobre techos de edificios (CIRSOC 102-25, Cap. 5, Arts. 5.6 a 5.8).

Cubre parapetos (Art. 5.6), voladizos de cubierta (Art. 5.7) y
estructuras/equipamientos sobre techos (Art. 5.8). Quedan fuera de este
módulo, dentro de la misma Parte 4: aleros adosados a paredes (Art.
5.9), paneles solares (Art. 5.11, que remite al Art. 4.5.3 -- Capítulo
4, no implementado) y solados de cubierta no adheridos (Art. 5.12).

A diferencia de las Partes 1-3, esta Parte NO define coeficientes de
presión propios (sin Figuras nuevas con tablas de GCp): reutiliza las
figuras de cubierta y pared ya implementadas (Fig. 5.3-1, 5.3-2A-G,
5.3-3 a 5.3-8, 5.4-1) combinándolas con reglas de ensamblado distintas.
Verificado leyendo el texto completo de los Arts. 5.6 a 5.8 (págs.
Cap.5-153 a 156 del PDF).
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

# --- Art. 5.6: Parapetos -----------------------------------------------


class CasoCargaParapeto(Enum):
    """Fuente: Art. 5.6, Figura 5.6-1 (descripta en el texto, sin
    coeficientes propios -- solo dos combinaciones de las figuras ya
    implementadas)."""

    A_PARAPETO_A_BARLOVENTO = "a"
    """Presión positiva de pared (Fig. 5.3-1 o 5.4-1 según h) en la cara
    de barlovento del parapeto, y presión NEGATIVA de zona de borde o
    esquina de CUBIERTA (Figs. 5.3-2 a 5.3-8 o 5.4-1, según forma) en la
    cara de sotavento."""

    B_PARAPETO_A_SOTAVENTO = "b"
    """Presión positiva de pared (barlovento) y presión NEGATIVA de
    PARED (Fig. 5.3-1 o 5.4-1) en la cara de sotavento -- ambas caras
    usan la figura de pared, no la de cubierta."""


@dataclass(frozen=True)
class PresionParapeto:
    """Fuente: Art. 5.6, Ec. (5.6-1), aplicada por separado a cada cara
    del parapeto."""

    barlovento: float
    """Presión en la cara a barlovento, en N/m2 (siempre positiva en
    magnitud, empuja hacia sotavento)."""

    sotavento: float
    """Presión en la cara a sotavento, en N/m2 (negativa: succión, tira
    también hacia sotavento)."""

    neta: float
    """Suma de los efectos de ambas caras sobre el parapeto como
    conjunto (ambas empujan en la misma dirección, hacia sotavento):
    ``barlovento - sotavento``. Para el diseño de revestimientos
    individuales, usar ``barlovento`` y ``sotavento`` por separado, no
    ``neta`` (Art. 5.6, Paso 7: "calcular la presión... sobre las caras
    a barlovento y sotavento", en plural, no un único valor neto)."""


def calcular_presion_parapeto(qp: float, gcp_barlovento: float, gcp_sotavento: float, gcpi: float) -> PresionParapeto:
    """Presión de viento de diseño sobre un parapeto, en N/m2.

    Fuente: CIRSOC 102-25, Art. 5.6, Ec. (5.6-1): p = qp*[(GCp)-(GCpi)].

    ``qp`` es la presión dinámica evaluada en la parte superior del
    parapeto (Art. 5.6: ``calcular_qz`` de ``edificio_sprfv`` con
    z = altura del edificio + altura del parapeto).

    ``gcp_barlovento`` y ``gcp_sotavento`` se obtienen de las figuras de
    pared/cubierta ya implementadas, según el Caso de carga (A o B, ver
    ``CasoCargaParapeto``) y la altura del edificio (h<=20 m -> Fig.
    5.3-1 pared / Figs. 5.3-2 a 5.3-8 cubierta; h>20 m -> Fig. 5.4-1
    para ambas). ``gcpi`` es el (GCpi) de Tabla 1.11-1 según la
    clasificación de cerramiento DEL PROPIO PARAPETO (no
    necesariamente la misma que la del edificio).
    """

    p_barlovento = qp * (gcp_barlovento - gcpi)
    p_sotavento = qp * (gcp_sotavento - gcpi)
    return PresionParapeto(barlovento=p_barlovento, sotavento=p_sotavento, neta=p_barlovento - p_sotavento)


# --- Art. 5.7: Voladizos de cubierta ------------------------------------


def calcular_gcp_voladizo(gcp_superficie_superior: float, gcp_superficie_inferior_pared: float) -> float:
    """GCp combinado de un voladizo de cubierta, para la sustentación
    (uplift) total.

    Fuente: CIRSOC 102-25, Art. 5.7, Ec. (5.7-1): "(GCp) coeficiente de
    presión externa calculado como la suma de las contribuciones del
    (GCp) para la superficie superior del voladizo... y el (GCp) para
    la superficie inferior, tomado igual a la zona de pared adyacente
    según la Figura 5.3-1 y ajustado al área efectiva de viento."

    CORRECCIÓN de signo (verificado con el ejemplo numérico del
    comentario C 5.3, Bloque 2a): el texto general dice "suma de las
    contribuciones", pero el ejemplo resuelto aclara la aritmética real:
    "para la sustentación total de un voladizo en la Zona 3... (GCp=-2,0)
    ... restar el coeficiente positivo de la pared adyacente. El (GCp)
    ... para la zona 4 sobre la pared es +1,0, por lo que la sustentación
    total tiene un coeficiente (GCp) de -3,0" -- es decir, -2,0 - (+1,0)
    = -3,0, una RESTA, no una suma aritmética directa. La "suma de
    contribuciones" se refiere a que ambas superficies contribuyen al
    mismo sentido de succión (la presión positiva de la pared, al
    reutilizarse para la cara inferior, empuja hacia arriba, en el mismo
    sentido que la succión de la cara superior), no a sumar los valores
    de GCp tal como están tabulados en sus propias convenciones de signo.

    ``gcp_superficie_superior`` sale de la figura de cubierta que
    corresponda a la zona donde se ubica el voladizo (Figs. 5.3-2A-G,
    5.3-3, 5.3-4, 5.3-5, 5.3-6 o 5.4-1, ya implementadas).
    ``gcp_superficie_inferior_pared`` es el (GCp) POSITIVO de
    ``gcp_pared`` (Fig. 5.3-1) o ``gcp_pared_h_mayor_20`` (Fig. 5.4-1)
    para la zona de pared adyacente, evaluado con la misma área
    efectiva de viento que la superficie superior (caso de sustentación
    total, el gobernante según el ejemplo del reglamento).
    """

    return gcp_superficie_superior - gcp_superficie_inferior_pared


def calcular_presion_voladizo(qh: float, gcp_total: float, gcpi: float = 0.0) -> float:
    """Presión de viento de diseño sobre un voladizo de cubierta, N/m2.

    Fuente: CIRSOC 102-25, Art. 5.7, Ec. (5.7-1): p = qh*[(GCp)-(GCpi)].

    ``qh`` es la presión dinámica a la altura media de cubierta (Art.
    1.13). ``gcp_total`` es el resultado de ``calcular_gcp_voladizo``.
    ``gcpi`` por defecto es 0,0 (Art. 5.7: "Cuando la separación de las
    superficies superior e inferior del voladizo no configure un
    volumen interno, se tomará (GCpi) = 0" -- el caso típico); si el
    voladizo sí encierra un volumen interno, pasar el (GCpi) de Tabla
    1.11-1 correspondiente.
    """

    return qh * (gcp_total - gcpi)


# --- Art. 5.8: Estructuras y equipamientos sobre techos -----------------


def calcular_presion_pared_equipo_sobre_techo(fuerza_lateral_n: float, area_pared_m2: float) -> float:
    """Presión de C&R sobre una pared de una estructura/equipamiento
    montado sobre el techo, en N/m2.

    Fuente: CIRSOC 102-25, Art. 5.8: "La presión sobre componentes y
    revestimientos de cada pared de una estructura sobre techo debe ser
    igual a la fuerza lateral calculada según el artículo 4.5.1
    dividida por el área de la superficie de pared respectiva... y se
    debe considerar que actúa hacia el interior y hacia el exterior."

    ``fuerza_lateral_n`` (Fh, en N) sale del Art. 4.5.1 (Capítulo 4,
    ``otras_estructuras.equipos_techo.calcular_fuerza_lateral``, Ec.
    4.5-2). Esta función solo hace la división por área que exige este
    artículo puntual; Fh se calcula en ese otro módulo.
    """

    if area_pared_m2 <= 0:
        raise ValueError("area_pared_m2 debe ser > 0.")
    return fuerza_lateral_n / area_pared_m2


def calcular_presion_cubierta_equipo_sobre_techo(fuerza_vertical_n: float, area_proyectada_m2: float) -> float:
    """Presión de C&R sobre la cubierta de una estructura/equipamiento
    montado sobre el techo, en N/m2 (actúa hacia arriba).

    Fuente: CIRSOC 102-25, Art. 5.8: "La presión sobre componentes y
    revestimientos de la cubierta del equipamiento o estructura debe
    ser igual a la fuerza vertical de levantamiento calculada de
    acuerdo con el artículo 4.5.1 dividida por el área proyectada
    horizontal de la cubierta... y se debe considerar que actúa en
    dirección hacia arriba."

    ``fuerza_vertical_n`` (Fv, en N) sale del Art. 4.5.1 (Capítulo 4,
    ``otras_estructuras.equipos_techo.calcular_fuerza_vertical``, Ec.
    4.5-3).
    """

    if area_proyectada_m2 <= 0:
        raise ValueError("area_proyectada_m2 debe ser > 0.")
    return fuerza_vertical_n / area_proyectada_m2
