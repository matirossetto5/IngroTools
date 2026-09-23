"""Factor de direccionalidad del viento, Kd.

Fuente normativa: CIRSOC 102-25, Art. 1.6 "Direccionalidad del viento" y
Tabla 1.6-1 "Factor de direccionalidad de viento, Kd" (Cap. 1, pág. 27).

Advertencia normativa (nota al pie de Tabla 1.6-1 y texto del Art. 1.6):
Kd solo se debe incluir quando se usan las combinaciones de carga del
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
