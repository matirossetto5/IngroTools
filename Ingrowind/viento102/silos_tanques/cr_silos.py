"""C&R de silos, tanques y recipientes cilíndricos verticales, con
h<=40 m (caso AISLADO, espaciamiento entre unidades > 2D).

Fuente normativa: CIRSOC 102-25, Cap. 5, Parte 5, Art. 5.10.1 a 5.10.3,
5.10.5 y 5.10.7 (págs. Cap.5-159 a 162 del PDF). Verificado renderizando
las páginas del texto (177-179, 250 dpi) y la Fig. 5.10-1 (pág. 211).

--------------------------------------------------------------------
FLAG IMPORTANTE (discrepancia entre la fórmula y la figura del propio
reglamento): el Art. 5.10.2 da una fórmula cerrada para Cp(alpha)
(Ecs. 5.10-2/3/4) y remite a la Fig. 5.10-1 como la representación de
esos mismos valores. Se verificó numéricamente la fórmula contra la
tabla impresa de la Fig. 5.10-1 (13 ángulos x 6 relaciones H/D) y NO
coinciden: p. ej. en alpha=0° la fórmula da C(0)=0,85 (para cualquier
H/D, ya que kb=1 ahí) pero la tabla de la Fig. 5.10-1 da 0,7 en esa
misma celda; en alpha=90°, H/D=1, la fórmula da -1,4 y la tabla da
-1,2. La discrepancia no es un simple redondeo (hasta 0,2 de
diferencia) ni se explica con un cambio de signo de un solo término de
la fórmula. No se pudo determinar cuál de las dos fuentes tiene un
error de transcripción en la edición del PDF disponible.

Se adoptó como función PRINCIPAL ``cp_pared_aislada`` la tabla de la
Fig. 5.10-1 (interpolada bilinealmente en alpha y H/D), por ser una
figura normativa de uso directo y haberse verificado la consistencia
interna de su propio patrón (valores idénticos entre columnas de H/D
exactamente donde la fórmula predice kb=1, lo que sugiere que la tabla
sí es internamente coherente con la ESTRUCTURA de la fórmula, aunque
no con su magnitud exacta). La fórmula cerrada se expone aparte,
``cp_pared_aislada_formula``, tal cual está impresa, para trazabilidad
y para que quien la use pueda decidir con criterio propio cuál fuente
preferir en un proyecto real -- ver también Fig. C 5.10-1 (comentario)
para una tercera verificación cruzada posible, no explorada en esta
sesión.
--------------------------------------------------------------------

--------------------------------------------------------------------
NOTA sobre las Figs. 5.10-2, 5.10-3 y 5.10-4 (Arts. 5.10.4 y 5.10.6):
a diferencia de la Fig. 5.10-1, estas tres SÍ son gráficos log-x
(área efectiva de viento en m2, sin tabla de valores en el texto) --
el mismo tipo de figura que exigió lectura píxel a píxel en otros
bloques del proyecto (p. ej. Fig. 5.3-6, Fig. 5.4-1). Se renderizaron
las 3 páginas a 600 dpi (Cap.5-194 a 198 del PDF) y se midió la fila
de píxeles de cada curva en dos columnas -- el tramo plano (área<=10
m2) y el borde derecho (área=100 m2) -- calibrando la escala vertical
con regresión lineal sobre las líneas de grilla de 0,2 en 0,2
(residuo <0,02 en los tres casos). A diferencia de la Fig. 5.3-6, acá
las 3 figuras tienen exactamente 2 tramos (plano de 0,1 a 10 m2,
log-lineal de 10 a 100 m2, sin quiebre intermedio), por lo que no hubo
ambigüedad de continuidad entre curvas. Los valores medidos cayeron
todos dentro de +-0,03 de un múltiplo de 0,05, que es el valor
adoptado (mismo criterio de redondeo que Fig. 5.3-6).
--------------------------------------------------------------------
"""

from __future__ import annotations

import math
from enum import Enum

from ..edificio_cr.coeficientes_presion_cr import CasosCpCR, gcp_multitramo_log

# --- Art. 5.10.1: ensamblado --------------------------------------------


def calcular_presion_cr(qh: float, gcp: float, gcpi: float) -> float:
    """p = qh*[(GCp)-(GCpi)], Ec. (5.10-1). Sin factor G aparte (ya
    incluido en la notación "(GC..)")."""

    if qh <= 0:
        raise ValueError("qh debe ser positiva.")
    return qh * (gcp - gcpi)


# --- Art. 5.10.2/5.10.4: paredes, fórmula cerrada (Ecs. 5.10-2/3/4) -----


def _c_alpha(alpha_deg: float) -> float:
    a = math.radians(alpha_deg)
    return (
        -0.5
        + 0.4 * math.cos(a)
        + 0.8 * math.cos(2 * a)
        + 0.3 * math.cos(3 * a)
        - 0.1 * math.cos(4 * a)
        - 0.05 * math.cos(5 * a)
    )


def cp_pared_aislada_formula(alpha_deg: float, h_d: float) -> float:
    """Cp(alpha) de pared de silo/tanque aislado, Ecs. (5.10-2/3/4),
    tal como están impresas en el reglamento. Ver FLAG del docstring
    del módulo: esta fórmula NO reproduce exactamente la Fig. 5.10-1
    en la verificación hecha en esta sesión -- usar
    ``cp_pared_aislada`` (tabla) como referencia principal.
    """

    if not (0.25 <= h_d <= 4.0):
        raise ValueError("H/D debe estar en [0,25; 4,0] (Art. 5.10.2).")
    c = _c_alpha(alpha_deg)
    if c >= -0.15:
        kb = 1.0
    else:
        kb = 1.0 - 0.55 * (c + 0.15) * math.log10(h_d)
    return kb * c


# --- Art. 5.10.2 / Fig. 5.10-1: paredes, tabla (fuente principal) ------

_ALPHAS_TABLA: list[float] = [0.0, 15.0, 30.0, 45.0, 60.0, 75.0, 90.0, 105.0, 120.0, 135.0, 150.0, 165.0, 180.0]
_H_D_COLUMNAS_TABLA: list[float] = [0.25, 0.5, 1.0, 2.0, 3.0, 4.0]

_GCP_PARED_TABLA: list[list[float]] = [
    [0.7, 0.7, 0.7, 0.7, 0.7, 0.7],  # 0°
    [0.6, 0.6, 0.6, 0.6, 0.6, 0.6],  # 15°
    [0.3, 0.3, 0.3, 0.3, 0.3, 0.3],  # 30°
    [-0.2, -0.2, -0.2, -0.3, -0.3, -0.3],  # 45°
    [-0.6, -0.7, -0.8, -0.9, -1.0, -1.1],  # 60°
    [-0.7, -0.9, -1.2, -1.4, -1.6, -1.7],  # 75°
    [-0.7, -0.9, -1.2, -1.4, -1.6, -1.7],  # 90°
    [-0.6, -0.8, -0.9, -1.1, -1.1, -1.2],  # 105°
    [-0.5, -0.6, -0.6, -0.7, -0.7, -0.7],  # 120°
    [-0.4, -0.4, -0.4, -0.5, -0.5, -0.5],  # 135°
    [-0.3, -0.4, -0.4, -0.4, -0.4, -0.4],  # 150°
    [-0.3, -0.4, -0.4, -0.4, -0.4, -0.4],  # 165°
    [-0.3, -0.4, -0.4, -0.4, -0.4, -0.4],  # 180°
]


def _interpolar_1d(x: float, xs: list[float], ys: list[float]) -> float:
    if x <= xs[0]:
        return ys[0]
    if x >= xs[-1]:
        return ys[-1]
    for x0, x1, y0, y1 in zip(xs, xs[1:], ys, ys[1:]):
        if x0 <= x <= x1:
            t = (x - x0) / (x1 - x0)
            return y0 + t * (y1 - y0)
    raise AssertionError("x fuera de rango no contemplado")  # pragma: no cover


def cp_pared_aislada(alpha_deg: float, h_d: float) -> float:
    """(GCp) de pared de silo/tanque aislado, Fig. 5.10-1 (tabla),
    interpolación bilineal en alpha y H/D. Fuente PRINCIPAL recomendada
    -- ver FLAG del docstring del módulo sobre la discrepancia con la
    fórmula cerrada.

    Por simetría del cilindro respecto del eje del viento, alpha entre
    180° y 360° se resuelve reflejando: Cp(alpha) = Cp(360-alpha).
    """

    if not (0.25 <= h_d <= 4.0):
        raise ValueError("H/D debe estar en [0,25; 4,0] (Art. 5.10.2).")
    alpha = alpha_deg % 360.0
    if alpha > 180.0:
        alpha = 360.0 - alpha

    filas_interpoladas = [_interpolar_1d(h_d, _H_D_COLUMNAS_TABLA, fila) for fila in _GCP_PARED_TABLA]
    return _interpolar_1d(alpha, _ALPHAS_TABLA, filas_interpoladas)


# --- Art. 5.10.3: presión interna, abiertos en la parte superior -------


def gcpi_abierto_arriba(h_d: float) -> float:
    """(GCpi) = -0,9 - 0,35*log10(H/D), Ec. (5.10-5), para silos/
    tanques/recipientes abiertos en la parte superior."""

    if h_d <= 0:
        raise ValueError("h_d debe ser positivo.")
    return -0.9 - 0.35 * math.log10(h_d)


# --- Art. 5.10.5: superficie inferior, aislados separados del suelo ----


GCP_FONDO_ZONA_3: tuple[float, float] = (1.2, -0.9)
"""Art. 5.10.5: (GCp) de la Zona 3 del fondo, ambos casos a verificar."""

GCP_FONDO_ZONAS_1_2: tuple[float, float] = (0.8, 0.6)
"""Art. 5.10.5: (GCp) de las Zonas 1 y 2 del fondo, ambos casos a
verificar (el reglamento da los dos valores positivos tal cual, sin
un caso negativo separado para estas zonas)."""


# --- Art. 5.10.7: fuerza total de empuje --------------------------------


def calcular_fuerza_empuje_total(qh: float, d: float, h: float) -> float:
    """Fe = 0,63*qh*D*H, Ec. (5.10-7): fuerza total de empuje en la
    pared de depósitos/silos/tanques circulares, elevados o apoyados
    en el terreno."""

    if qh <= 0 or d <= 0 or h <= 0:
        raise ValueError("qh, d y h deben ser positivos.")
    return 0.63 * qh * d * h


# --- Art. 5.10.4 / Fig. 5.10-2: cubiertas, AISLADAS ---------------------


class ZonaCubiertaSiloAislada(Enum):
    ZONA_1 = "1"
    ZONA_2 = "2"
    ZONA_3 = "3"
    ZONA_4 = "4"


_GCP_CUBIERTA_AISLADA_NEGATIVO: dict[ZonaCubiertaSiloAislada, list[tuple[float, float]]] = {
    ZonaCubiertaSiloAislada.ZONA_1: [(10.0, -0.80), (100.0, -0.65)],
    ZonaCubiertaSiloAislada.ZONA_2: [(10.0, -0.50), (100.0, -0.40)],
    ZonaCubiertaSiloAislada.ZONA_3: [(10.0, -1.20), (100.0, -0.95)],
    ZonaCubiertaSiloAislada.ZONA_4: [(10.0, -1.40), (100.0, -1.15)],
}
"""Fig. 5.10-2, curvas negativas por zona (lectura píxel a píxel, ver
NOTA del docstring del módulo). Zona 3: bordes a barlovento con
theta<=30°. Zona 4: región cercana al ápex, solo para theta>15°
(Art. 5.10.4) -- la selección de qué zonas aplican según theta es
responsabilidad de quien ensambla el cálculo, mismo criterio que el
resto del proyecto para geometría/aplicabilidad derivada."""

_GCP_CUBIERTA_AISLADA_POSITIVO_A: list[tuple[float, float]] = [(10.0, 0.30), (100.0, 0.20)]
"""Línea A (Nota 6 de la Fig. 5.10-2): techos con theta<10°."""

_GCP_CUBIERTA_AISLADA_POSITIVO_B: list[tuple[float, float]] = [(10.0, 0.50), (100.0, 0.40)]
"""Línea B (Nota 7 de la Fig. 5.10-2): techos con theta>=10°."""


def gcp_cubierta_aislada(zona: ZonaCubiertaSiloAislada, area_m2: float, theta: float) -> CasosCpCR:
    """(GCp) de cubierta/tapa de silo, tanque o recipiente cilíndrico
    vertical AISLADO (Fig. 5.10-2), por zona y área efectiva de
    viento. El caso positivo es común a las 4 zonas y depende solo de
    theta (Línea A si theta<10°, Línea B si theta>=10°, Notas 6/7)."""

    if area_m2 <= 0:
        raise ValueError("area_m2 debe ser > 0.")
    negativo = gcp_multitramo_log(area_m2, _GCP_CUBIERTA_AISLADA_NEGATIVO[zona])
    puntos_positivo = _GCP_CUBIERTA_AISLADA_POSITIVO_A if theta < 10.0 else _GCP_CUBIERTA_AISLADA_POSITIVO_B
    positivo = gcp_multitramo_log(area_m2, puntos_positivo)
    return CasosCpCR(positivo=positivo, negativo=negativo)


def dimension_b_zona1_techo_aislado(h_d: float, h: float, d: float) -> float:
    """b: ancho de la Zona 1 en techos con theta<10° (Fig. 5.10-2,
    tabla H/D -> b).

    Fórmula IDÉNTICA a la de la Fig. 4.5-5 (SPRFV de silos aislados,
    Art. 4.5.2.2): se reutiliza directamente
    ``sprfv_silos.dimension_b_zona1_techo`` en vez de duplicar la
    tabla -- ver ese módulo para el detalle de la interpolación.
    """

    from .sprfv_silos import dimension_b_zona1_techo

    return dimension_b_zona1_techo(h_d, h, d)


# --- Art. 5.10.6 / Fig. 5.10-3: cubiertas, AGRUPADAS --------------------


class ZonaCubiertaSiloAgrupada(Enum):
    ZONA_1 = "1"
    ZONA_2 = "2"
    ZONA_3A = "3a"
    ZONA_3B = "3b"
    ZONA_4 = "4"


_GCP_CUBIERTA_AGRUPADA_NEGATIVO: dict[ZonaCubiertaSiloAgrupada, list[tuple[float, float]]] = {
    ZonaCubiertaSiloAgrupada.ZONA_1: [(10.0, -1.30), (100.0, -1.05)],
    ZonaCubiertaSiloAgrupada.ZONA_2: [(10.0, -0.70), (100.0, -0.60)],
    ZonaCubiertaSiloAgrupada.ZONA_3A: [(10.0, -2.60), (100.0, -2.10)],
    ZonaCubiertaSiloAgrupada.ZONA_3B: [(10.0, -2.00), (100.0, -1.60)],
    ZonaCubiertaSiloAgrupada.ZONA_4: [(10.0, -2.00), (100.0, -1.60)],
}
"""Fig. 5.10-3, curvas negativas por zona (lectura píxel a píxel).
Zonas 3b y 4 comparten la MISMA curva en la figura impresa (un único
trazo etiquetado "3b, 4"), a diferencia de la Fig. 5.10-2 donde 3 y 4
son curvas distintas. Zona 3a: bordes a barlovento, la succión más
alta de la figura. Zona 4: solo aplica a theta>15° (Nota 7)."""

_GCP_CUBIERTA_AGRUPADA_POSITIVO_A: list[tuple[float, float]] = [(10.0, 0.30), (100.0, 0.20)]
"""Línea A (Nota 5 de la Fig. 5.10-3): techos con theta<10°."""

_GCP_CUBIERTA_AGRUPADA_POSITIVO_B: list[tuple[float, float]] = [(10.0, 0.50), (100.0, 0.45)]
"""Línea B (Nota 6 de la Fig. 5.10-3): techos con theta>=10°."""


def gcp_cubierta_agrupada(zona: ZonaCubiertaSiloAgrupada, area_m2: float, theta: float) -> CasosCpCR:
    """(GCp) de cubierta de silo/tanque AGRUPADO (espaciamiento de
    centro a centro < 1,25D), Fig. 5.10-3, Art. 5.10.6. Mismo patrón
    que ``gcp_cubierta_aislada``: positivo común a todas las zonas,
    según theta (Línea A/B, Notas 5/6)."""

    if area_m2 <= 0:
        raise ValueError("area_m2 debe ser > 0.")
    negativo = gcp_multitramo_log(area_m2, _GCP_CUBIERTA_AGRUPADA_NEGATIVO[zona])
    puntos_positivo = _GCP_CUBIERTA_AGRUPADA_POSITIVO_A if theta < 10.0 else _GCP_CUBIERTA_AGRUPADA_POSITIVO_B
    positivo = gcp_multitramo_log(area_m2, puntos_positivo)
    return CasosCpCR(positivo=positivo, negativo=negativo)


# --- Art. 5.10.6 / Fig. 5.10-4: paredes, AGRUPADAS ----------------------


class ZonaParedSiloAgrupada(Enum):
    ZONA_5A = "5a"
    ZONA_5B = "5b"
    ZONA_8 = "8"
    ZONA_9 = "9"


class CasoSiloAgrupado(Enum):
    """Fig. 5.10-4, Nota 6 / Notación de la Fig. 5.10-4 (Diagramas):
    S = espacio libre entre silos adyacentes."""

    CASO_A = "A"
    """0 < S < 0,25D: silo con hueco chico pero no nulo -- planta con
    5 zonas (5a barlovento, 9-9 laterales, 8, 5b sotavento)."""

    CASO_B = "B"
    """Silos intermedios de un conjunto (excluyendo los finales) con
    S<=0 (silos tocándose o solapados en planta): planta con solo 2
    zonas (5a barlovento, 5b sotavento), cada una la mitad del muro."""


_ZONAS_POR_CASO_PARED_AGRUPADA: dict[CasoSiloAgrupado, tuple[ZonaParedSiloAgrupada, ...]] = {
    CasoSiloAgrupado.CASO_A: (
        ZonaParedSiloAgrupada.ZONA_5A,
        ZonaParedSiloAgrupada.ZONA_9,
        ZonaParedSiloAgrupada.ZONA_8,
        ZonaParedSiloAgrupada.ZONA_5B,
    ),
    CasoSiloAgrupado.CASO_B: (
        ZonaParedSiloAgrupada.ZONA_5A,
        ZonaParedSiloAgrupada.ZONA_5B,
    ),
}


def zonas_pared_agrupada(caso: CasoSiloAgrupado) -> tuple[ZonaParedSiloAgrupada, ...]:
    """Zonas de pared aplicables según el Caso A o B (Fig. 5.10-4,
    Elevación Caso A / Caso B). No deriva la geometría en planta
    (ancho de cada franja) -- ver Notación de la figura (0,2D/0,6D/
    0,1D/0,1D para Caso A; 0,5D/0,5D para Caso B), fuera de alcance
    del proyecto (igual que el resto de la derivación geométrica)."""

    return _ZONAS_POR_CASO_PARED_AGRUPADA[caso]


_GCP_PARED_AGRUPADA: dict[ZonaParedSiloAgrupada, list[tuple[float, float]]] = {
    ZonaParedSiloAgrupada.ZONA_5A: [(10.0, 1.20), (100.0, 1.00)],
    ZonaParedSiloAgrupada.ZONA_5B: [(10.0, -1.20), (100.0, -1.00)],
    ZonaParedSiloAgrupada.ZONA_8: [(10.0, -1.60), (100.0, -1.30)],
    ZonaParedSiloAgrupada.ZONA_9: [(10.0, -2.50), (100.0, -2.00)],
}
"""Fig. 5.10-4, curvas por zona (lectura píxel a píxel). A diferencia
de las cubiertas (Figs. 5.10-2/3), cada zona de pared trae UN SOLO
signo (no un par positivo/negativo): Zona 5a es la única positiva
(cara de barlovento con presión amplificada por el efecto de embudo
entre silos -- el comentario C 5.10.6 menciona un incremento medido
de 70% respecto del aislado, consistente con 1,20 vs. el 0,70 de la
Fig. 5.10-1 aislada en alpha=0°); Zonas 5b/8/9 son succión (5b
sotavento, 8 intermedia, 9 la más severa: hueco entre silos y
esquinas exteriores del grupo, Nota 5)."""


def gcp_pared_agrupada(zona: ZonaParedSiloAgrupada, area_m2: float) -> float:
    """(GCp) de pared de silo/tanque AGRUPADO (Fig. 5.10-4, Art.
    5.10.6), por zona y área efectiva de viento. Un solo valor por
    zona (sin par positivo/negativo, a diferencia de las cubiertas de
    este mismo artículo) -- ver docstring de ``_GCP_PARED_AGRUPADA``."""

    if area_m2 <= 0:
        raise ValueError("area_m2 debe ser > 0.")
    return gcp_multitramo_log(area_m2, _GCP_PARED_AGRUPADA[zona])
