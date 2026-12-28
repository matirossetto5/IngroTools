"""Presiones de la carga de viento de diseño mínima.

Fuente normativa: CIRSOC 102-25, Art. 2.1.5 "Cargas de viento de diseño
mínimas" (Cap. 2, pág. 72): la carga de viento del SPRFV para un
edificio cerrado o parcialmente cerrado no debe ser menor que
0,75 kN/m2 por el área de pared, y 0,4 kN/m2 por el área de cubierta
(proyectadas sobre un plano vertical normal a la dirección del viento,
aplicadas simultáneamente). Para edificios abiertos, no menor que
0,75 kN/m2 por el área frontal Af.

Este artículo define un caso de carga MÍNIMO adicional y separado, no
un piso que deba aplicarse zona por zona: no corresponde recortar
(clip) los valores de presión de diseño calculados en ``ensamblado.py``
a este mínimo. El caso se arma y se compara en
``gui.ejecutar_edificio_sprfv.calcular_carga_minima``.
"""

from __future__ import annotations

PRESION_MINIMA_PARED_KN_M2: float = 0.75
PRESION_MINIMA_CUBIERTA_KN_M2: float = 0.4
PRESION_MINIMA_EDIFICIO_ABIERTO_KN_M2: float = 0.75
