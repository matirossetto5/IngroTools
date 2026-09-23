"""Núcleo de cálculo de Silos, Tanques y Recipientes Cilíndricos
Verticales, SPRFV y C&R, CIRSOC 102-25.

Fuente normativa: Cap. 4, Art. 4.5.2 (SPRFV, "otras estructuras") y
Cap. 5, Parte 5, Art. 5.10 (C&R).

Cobertura completa: caso AISLADO (espaciamiento entre unidades > 2D,
SPRFV + C&R de paredes/techos/fondos) y caso AGRUPADO (espaciamiento
< 1,25D, SPRFV + C&R de paredes/techos, este último leído píxel a
píxel de las Figs. 5.10-2/3/4 -- ver ``cr_silos``). El caso de
espaciamiento INTERMEDIO (1,25D<s<2D) se resuelve con
``espaciamiento.interpolar_espaciamiento_intermedio`` (interpolación
lineal genérica, aplicable a cualquier Cp/Cf de este paquete).

Explícitamente NO implementado: el C&R de cubiertas aisladas
distingue Clase 1/Clase 2 por ángulo pero no requiere una segunda
fuente geométrica más allá de la ya cubierta; lo que queda fuera de
este paquete es la derivación automática de qué zonas de pared/techo
corresponden a la geometría en planta de un grupo real de silos (más
de 2 unidades, posiciones no alineadas, etc.) -- mismo criterio que el
resto del proyecto para geometría derivada.
"""
