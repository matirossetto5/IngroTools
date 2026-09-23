r"""
Convención de ejes, signos y geometría de referencia (§7 de la spec).

SE FIJA UNA VEZ Y SE USA EN TODO EL MOTOR. Validada por el usuario.

Sistema de coordenadas
----------------------
- Ejes horizontales x, y ; eje z vertical hacia ARRIBA.
- Origen en el CENTRO de la cara inferior de la base.
- Dimensión L a lo largo de x ; dimensión B a lo largo de y.

        y (B)
        ^
        |   esquina (-L/2,+B/2)      esquina (+L/2,+B/2)
        |            +-----------------------+
        |            |                       |
        |            |           o-----> x (L)
        |            |         centro        |
        |            |                       |
        |            +-----------------------+
            esquina (-L/2,-B/2)      esquina (+L/2,-B/2)

Esfuerzos (medidos en el plano de ARRANQUE de columna, a altura h sobre la
base; h = distancia del arranque al plano de fundación)
--------------------------------------------------------
- N   : axial. POSITIVO en COMPRESIÓN (hacia -z, baja a la base).
- Vx  : corte en dirección +x.
- Vy  : corte en dirección +y.
- Mx  : momento vector según eje x (regla de la mano derecha).
- My  : momento vector según eje y (regla de la mano derecha).

Traslado al plano de fundación y excentricidades (§4)
-----------------------------------------------------
El corte, al bajar la altura h hasta el plano de fundación, agrega momento.
Con la regla de la mano derecha y los sentidos de arriba:

    e_x = (My + Vx * h) / N_total          (excentricidad a lo largo de x, dir. L)
    e_y = (Mx + Vy * h) / N_total          (excentricidad a lo largo de y, dir. B)

donde N_total = N + peso propio de la base + peso del relleno sobre la base.

NOTA DE SIGNOS: el sentido con que Vx*h se suma a My (y Vy*h a Mx) depende de
si Mx, My y Vx, Vy se dieron en un sistema estrictamente dextrógiro con N hacia
abajo. Aquí se adopta suma directa (+) según el diagrama. Si el usuario ingresa
los esfuerzos ya en el plano de fundación, debe pasar h = 0.

Presiones de contacto
---------------------
- Presión de contacto POSITIVA en COMPRESIÓN sobre el suelo.
- El suelo no toma tracción: presión negativa => despegue (la base se levanta
  en esa zona) y hay que resolver el área comprimida real.
"""

from __future__ import annotations


# Índice de esquinas en orden fijo, usado en todo el motor.
# Cada esquina es (signo_x, signo_y) respecto del centro.
ESQUINAS: tuple[tuple[int, int], ...] = (
    (+1, +1),   # 0: (+L/2, +B/2)
    (-1, +1),   # 1: (-L/2, +B/2)
    (-1, -1),   # 2: (-L/2, -B/2)
    (+1, -1),   # 3: (+L/2, -B/2)
)


def coordenadas_esquinas(L: float, B: float) -> list[tuple[float, float]]:
    """Coordenadas (x, y) de las 4 esquinas en el orden de ESQUINAS."""
    return [(sx * L / 2.0, sy * B / 2.0) for sx, sy in ESQUINAS]
