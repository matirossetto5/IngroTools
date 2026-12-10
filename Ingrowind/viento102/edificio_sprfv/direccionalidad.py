"""Factor de direccionalidad del viento, Kd.

Fuente normativa: CIRSOC 102-25, Art. 1.6 "Direccionalidad del viento" y
Tabla 1.6-1 "Factor de direccionalidad de viento, Kd" (Cap. 1, pág. 27).

Advertencia normativa (nota al pie de Tabla 1.6-1 y texto del Art. 1.6):
Kd solo se debe incluir cuando se usan las combinaciones de carga del
Apéndice B (factor de carga de viento = 1,0). Si el edificio se combina
con otro criterio de combinación de cargas, Kd podría no corresponder
aplicarlo del mismo modo; este núcleo asume el uso del Apéndice B, que es
el caso estándar para el Procedimiento Direccional de este reglamento.
"""

from __future__ import annotations

# Tabla 1.6-1: para edificios, el SPRFV tiene Kd = 0,85 sea cual sea su
# forma (mismo valor que Componentes y Revestimientos y que cubiertas
# abovedadas). No depende de geometría ni de categoría de riesgo/exposición.
KD_EDIFICIO_SPRFV: float = 0.85


def obtener_kd_edificio() -> float:
    """Factor de direccionalidad Kd para el SPRFV de un edificio.

    Fuente: CIRSOC 102-25, Tabla 1.6-1, fila "Edificios - Sistema
    principal resistente a la fuerza de viento" -> Kd = 0,85.
    """

    return KD_EDIFICIO_SPRFV


KD_TANQUE_REDONDO: float = 1.0
KD_TANQUE_REDONDO_SISTEMA_SIMETRICO: float = 0.95


def obtener_kd_tanque_redondo(sistema_resistente_simetrico: bool = False) -> float:
    """Factor de direccionalidad Kd para tanques, silos y estructuras similares de planta redonda.

    Fuente: CIRSOC 102-25, Tabla 1.6-1, fila «Tanques y estructuras similares — redondas»: Kd = 1,0, o
    0,95 si el sistema resistente lateral es simétrico respecto de todas las direcciones del viento.

    **Verificado contra el PDF** (2026-12-09, pág. 45 / Cap. 1-27): redondas y octogonales 1,00; la nota α permite
    0,95 para «estructuras con sistemas estructurales no asimétricos». Hasta esa fecha el runner de silos usaba el
    Kd de edificios (0,85); el cambio sube qz ~18 %. Tabla completa: edificios 0,85; cubiertas abovedadas 0,85;
    chimeneas/tanques cuadrados 0,90, hexagonales 0,95; carteles 0,85; torres reticuladas 0,85 (triangular,
    cuadrada, rectangular) o 0,95 (otra sección).
    """

    return KD_TANQUE_REDONDO_SISTEMA_SIMETRICO if sistema_resistente_simetrico else KD_TANQUE_REDONDO
