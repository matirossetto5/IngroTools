"""
Acciones y hipótesis de carga.

Modelo para ingresar cargas por TIPO DE ACCIÓN (D, L, Lr, W, E, S, R, H, F, T)
como en un análisis estructural real, y a partir de ellas generar
automáticamente las combinaciones (últimas y de servicio).

Convención interna (canónica, igual que el resto del motor): la `Solicitacion`
guarda N en kN con COMPRESIÓN POSITIVA, cortes Vx, Vy en kN y momentos Mx, My
en kN·m. La conversión desde la convención de la interfaz (Ton, Rz(−)=compresión)
se hace en la capa de UI, no acá.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


class TipoAccion(str, Enum):
    D = "D"     # carga permanente
    L = "L"     # sobrecarga de uso
    Lr = "Lr"   # sobrecarga de cubierta
    W = "W"     # viento
    E = "E"     # sismo
    S = "S"     # nieve y hielo
    R = "R"     # lluvia
    H = "H"     # empuje lateral de suelo o agua
    F = "F"     # presión de fluidos
    T = "T"     # deformaciones impuestas (temperatura, retracción, asent.)

    @property
    def etiqueta(self) -> str:
        return {
            "D": "Carga permanente",
            "L": "Sobrecarga de uso",
            "Lr": "Sobrecarga de cubierta",
            "W": "Viento",
            "E": "Sismo",
            "S": "Nieve y hielo",
            "R": "Lluvia",
            "H": "Empuje lateral (suelo/agua)",
            "F": "Presión de fluidos",
            "T": "Deformaciones impuestas",
        }[self.value]


@dataclass(frozen=True)
class Solicitacion:
    """Vector de solicitaciones en el plano de arranque de columna.

    N: axial [kN], COMPRESIÓN POSITIVA. Vx, Vy: corte [kN]. Mx, My: momento [kN·m].
    (Mz / torsión no interviene en la verificación de la base y se omite en v1.)
    """

    N: float = 0.0
    Vx: float = 0.0
    Vy: float = 0.0
    Mx: float = 0.0
    My: float = 0.0

    def __add__(self, o: "Solicitacion") -> "Solicitacion":
        return Solicitacion(self.N + o.N, self.Vx + o.Vx, self.Vy + o.Vy,
                            self.Mx + o.Mx, self.My + o.My)

    def escalar(self, f: float) -> "Solicitacion":
        return Solicitacion(self.N * f, self.Vx * f, self.Vy * f,
                            self.Mx * f, self.My * f)

    def es_nula(self, tol: float = 1e-9) -> bool:
        return all(abs(x) <= tol for x in (self.N, self.Vx, self.Vy, self.Mx, self.My))


CERO = Solicitacion()


@dataclass(frozen=True)
class HipotesisCarga:
    """Una hipótesis de carga (un estado de carga con nombre) de un tipo dado."""

    nombre: str
    tipo: TipoAccion
    solic: Solicitacion


@dataclass(frozen=True)
class OpcionesCombinacion:
    """Factores y opciones para generar las combinaciones (CIRSOC 101-2025, art. 2.3.2, y servicio).

    f1: factor de la sobrecarga L en las combinaciones 3, 4 y 5. 0.5 (uso general,
        Lo ≤ 5 kN/m²) ó 1.0 (lugares de reunión, garajes, Lo > 5 kN/m²).
    f2: factor de la nieve en la combinación sísmica (5): 0.2; 0.7 para cubiertas que no
        la evacúan (más exigente que el 2.3.2).
    factor_viento: factor de carga de W en las combinaciones últimas, según el NIVEL
        con que se ingresó la carga de viento:
          - 1.6 (por defecto): W a nivel de SERVICIO (CIRSOC 102-2005; CIRSOC 201-2025
            art. 5.3.5). 1.5 lo admitían los reglamentos de 2005 con sus velocidades básicas.
          - 1.0: W a nivel ÚLTIMO (CIRSOC 102-2025; es lo que entrega Ingrowind).
        Con W último, las combinaciones de servicio usan 0,6·W (ASD, ASCE 7) y la W
        que acompaña a otra acción variable (combinación 3 y la industrial) es 0,5·W; con
        W de servicio, 1,0·W y 0,8·W (ver `factor_viento_servicio` y `factor_viento_acompanante`).
    incluir_industrial: agrega la combinación 1,2·D + 1,6·L + W de acompañamiento
        (edificios industriales con puentes grúa). No está en el 2.3.2.
    """

    f1: float = 0.5
    f2: float = 0.2
    factor_viento: float = 1.6
    incluir_industrial: bool = False

    @property
    def factor_viento_servicio(self) -> float:
        """Factor de W en las combinaciones de SERVICIO (ASD): 1,0 si W se ingresó
        a nivel de servicio (factor de carga > 1), 0,6 si W es de nivel último."""
        return 1.0 if self.factor_viento > 1.0 else 0.6

    @property
    def factor_viento_acompanante(self) -> float:
        """Factor de W cuando acompaña a otra acción variable principal (combinación 3
        y la industrial): la mitad del factor de carga (0,8 con 1,6; 0,5 con 1,0)."""
        return self.factor_viento / 2.0
