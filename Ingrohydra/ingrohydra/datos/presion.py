"""
Diametros de cano para conducciones a presion [mm], de menor a mayor.

Son los nominales (exteriores) habituales de PVC y polietileno para agua. El calculo los toma como diametro INTERNO: el
real es algo menor y depende de la clase (PN) y del fabricante, asi que el diametro elegido hay que confirmarlo
cargando el interno del catalogo.
"""

from __future__ import annotations

DIAMETROS_MM: list[float] = [20, 25, 32, 40, 50, 63, 75, 90, 110, 125, 140, 160, 200, 250, 315, 355, 400]
