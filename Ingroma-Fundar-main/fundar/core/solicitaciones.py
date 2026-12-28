"""
Solicitaciones: combinaciones de carga y esfuerzos trasladados.

PRINCIPIO RECTOR (§3): dos planos que NO se mezclan.
  - Combinaciones de SERVICIO  -> verificaciones geotécnicas (Bloque A).
  - Combinaciones ÚLTIMAS       -> verificaciones estructurales (Bloque B).

Cada `Combinacion` declara su tipo; el pipeline enruta según ese tipo y es
imposible cruzar planos por accidente.

Unidades canónicas: N, Vx, Vy en kN ; Mx, My en kN·m.
Convención de signos: ver `convencion.py`.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


class TipoCombinacion(str, Enum):
    SERVICIO = "servicio"   # sin mayorar -> Bloque A (geotecnia)
    ULTIMA = "ultima"       # mayorada    -> Bloque B (estructural)


@dataclass(frozen=True)
class Combinacion:
    """Esfuerzos en el plano de arranque de columna, para una combinación.

    N positivo en compresión. Ver convención de signos en `convencion.py`.

    factor_D: factor de la carga permanente en esta combinación (1,4 / 1,2 / 0,9).
        En las ÚLTIMAS se aplica también al peso propio de la base, el relleno y
        el tronco al evaluar el contacto con el suelo. Las combinaciones armadas a
        mano, sin ese dato, usan 0,9 (el peso como acción favorable).
    N_permanente: axial de la carga permanente, sin mayorar [kN], o None si no se
        conoce. Limita la compresión que ayuda en el corte por fricción de la
        junta: el art. 22.9.4.5 solo admite la permanente.
    """

    nombre: str
    tipo: TipoCombinacion
    N: float            # kN  (compresión +)
    Vx: float = 0.0     # kN
    Vy: float = 0.0     # kN
    Mx: float = 0.0     # kN·m
    My: float = 0.0     # kN·m
    factor_D: float = 0.9
    N_permanente: float | None = None

    @property
    def es_servicio(self) -> bool:
        return self.tipo is TipoCombinacion.SERVICIO

    @property
    def es_ultima(self) -> bool:
        return self.tipo is TipoCombinacion.ULTIMA


@dataclass(frozen=True)
class EsfuerzosFundacion:
    """Esfuerzos trasladados al plano de fundación (resultado del §4).

    N_total incluye peso propio de la base y relleno de suelo sobre ella.
    e_x, e_y son las excentricidades de la resultante respecto del centro.
    """

    N_total: float      # kN
    e_x: float          # m  (a lo largo de x / L)
    e_y: float          # m  (a lo largo de y / B)
    Vx: float           # kN (se conserva para deslizamiento)
    Vy: float           # kN
    origen: str = ""    # nombre de la combinación de origen

    @property
    def V_resultante(self) -> float:
        return (self.Vx ** 2 + self.Vy ** 2) ** 0.5
