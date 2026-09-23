"""
Materiales: hormigón y acero según CIRSOC 201.

Se trabaja en unidades SI internamente: fuerzas en N, longitudes en mm,
tensiones en MPa (N/mm^2). La UI podrá aceptar kg/cm^2 y convertir.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Hormigon:
    """Hormigón estructural.

    fc: resistencia especificada a compresión f'c [MPa].
    peso_especifico: [kN/m^3] (para peso propio de la base).
    """

    fc: float                      # MPa
    peso_especifico: float = 25.0  # kN/m^3 (hormigón armado)

    def __post_init__(self) -> None:
        if self.fc <= 0:
            raise ValueError("f'c debe ser > 0 MPa")

    @property
    def nombre(self) -> str:
        # Nomenclatura tipo H-25, H-30 (resistencia en MPa)
        return f"H-{self.fc:g}"

    @property
    def raiz_fc(self) -> float:
        """sqrt(f'c), recurrente en las expresiones de corte de CIRSOC 201."""
        return self.fc ** 0.5


@dataclass(frozen=True)
class Acero:
    """Acero de armar.

    fy: tensión de fluencia especificada [MPa].
    Es: módulo de elasticidad [MPa].
    """

    fy: float = 420.0     # MPa (ADN 420 típico en Argentina)
    Es: float = 200_000.0  # MPa

    def __post_init__(self) -> None:
        if self.fy <= 0:
            raise ValueError("fy debe ser > 0 MPa")

    @property
    def nombre(self) -> str:
        return f"ADN {self.fy:g}"

    @property
    def deformacion_fluencia(self) -> float:
        return self.fy / self.Es


# Materiales de referencia habituales
H25 = Hormigon(fc=25.0)
H30 = Hormigon(fc=30.0)
ADN420 = Acero(fy=420.0)
