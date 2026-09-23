"""
Suelo de fundación.

Dos modos de capacidad portante (validado con el usuario en Fase 0):
  - MODO DIRECTO: se ingresa q_adm del estudio geotécnico.
  - MODO CÁLCULO: se ingresan c, φ, γ y se calcula q_ult (ecuación general de
    capacidad de carga) y luego q_adm = q_ult / FS.  [Bloque A.2, fase posterior]

Unidades canónicas: presiones (q_adm, c) en kPa, peso específico en kN/m³,
ángulos en grados. (Las presiones de suelo son coherentes con kN y m: kN/m²=kPa.)

Referencias: Terzaghi–Peck–Mesri; Meyerhof (1963); Brinch Hansen (1970);
Vesić (1973/75); Bowles, *Foundation Analysis and Design*; Das.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


class ModoPortante(str, Enum):
    DIRECTO = "directo"     # q_adm dada
    CALCULO = "calculo"     # q_ult desde c, φ, γ


@dataclass(frozen=True)
class Suelo:
    """Parámetros del suelo de fundación.

    q_adm: tensión admisible [kPa] (modo DIRECTO). None si se calcula.
    peso_especifico: γ del suelo sobre la base [kN/m³] (para peso de relleno).
    cohesion: c [kPa] (modo CÁLCULO).
    phi: ángulo de fricción interna [grados] (modo CÁLCULO).
    delta: ángulo de fricción base-suelo para deslizamiento [grados].
    adherencia: c_a base-suelo [kPa] para deslizamiento (opcional).

    Parámetros de asentamiento (A.5, todos opcionales; si faltan los de un
    componente, ese componente simplemente no se evalúa):
    Es: módulo de elasticidad del suelo [MPa] (asentamiento inmediato).
    nu: coeficiente de Poisson del suelo (asentamiento inmediato).
    Cc: índice de compresión (asentamiento por consolidación).
    e0: relación de vacíos inicial (consolidación).
    H_compresible: espesor del estrato compresible bajo la base [m] (consolidación).
    """

    peso_especifico: float = 18.0        # kN/m³
    q_adm: float | None = None           # kPa (modo directo)
    cohesion: float | None = None        # kPa (modo cálculo)
    phi: float | None = None             # grados (modo cálculo)
    delta: float | None = None           # grados (deslizamiento)
    adherencia: float = 0.0              # kPa (deslizamiento)
    # A.5 — asentamientos (opcionales)
    Es: float | None = None              # MPa
    nu: float = 0.30
    Cc: float | None = None
    e0: float | None = None
    H_compresible: float | None = None   # m

    def __post_init__(self) -> None:
        if self.q_adm is None and (self.cohesion is None or self.phi is None):
            raise ValueError(
                "Definir q_adm (modo directo) o (cohesion y phi) (modo cálculo)."
            )
        if self.q_adm is not None and self.q_adm <= 0:
            raise ValueError("q_adm debe ser > 0 kPa")
        if self.peso_especifico <= 0:
            raise ValueError("peso_especifico del suelo debe ser > 0 kN/m³")
        if self.phi is not None and not (0 <= self.phi < 90):
            raise ValueError("phi debe estar en [0, 90) grados")
        if not (0 <= self.nu < 0.5):
            raise ValueError("nu debe estar en [0, 0.5)")
        if self.Es is not None and self.Es <= 0:
            raise ValueError("Es debe ser > 0 MPa")
        if self.Cc is not None and self.Cc <= 0:
            raise ValueError("Cc debe ser > 0")
        if self.e0 is not None and self.e0 <= -1:
            raise ValueError("e0 debe ser > -1")

    @property
    def modo(self) -> ModoPortante:
        return ModoPortante.DIRECTO if self.q_adm is not None else ModoPortante.CALCULO
