"""Parámetros de pérdidas del sistema, con valores por defecto típicos de
la industria (ampliamente usados como punto de partida en PVsyst/SAM).
Cada pérdida se expresa como fracción (0.02 = 2%)."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass
class LossParameters:
    soiling: float = 0.02
    """Suciedad sobre el módulo (polvo, polen): reduce la irradiancia efectiva."""
    mismatch: float = 0.02
    """Dispersión de parámetros entre módulos del mismo string."""
    dc_wiring: float = 0.015
    """Cableado DC (paneles a inversor)."""
    ac_wiring: float = 0.01
    """Cableado AC (inversor a punto de conexión)."""
    availability: float = 0.02
    """Indisponibilidad del sistema (mantenimiento, cortes de red, fallas)."""
    light_induced_degradation: float = 0.015
    """Degradación inicial por exposición a la luz (LID), primer año, según tecnología."""
    annual_degradation: float = 0.005
    """Degradación anual de potencia del panel a partir del segundo año."""

    def __post_init__(self) -> None:
        for name, value in vars(self).items():
            if not 0 <= value < 1:
                raise ValueError(f"La pérdida '{name}' debe estar en el rango [0, 1): {value}")

    @property
    def irradiance_derate(self) -> float:
        """Factor sobre la irradiancia efectiva que llega a la celda (suciedad)."""
        return 1 - self.soiling

    @property
    def dc_power_derate(self) -> float:
        """Factor combinado sobre la potencia DC del arreglo: mismatch,
        cableado DC y degradación inicial por exposición a la luz (LID)."""
        return (1 - self.mismatch) * (1 - self.dc_wiring) * (1 - self.light_induced_degradation)

    @property
    def ac_power_derate(self) -> float:
        """Factor combinado sobre la potencia AC de salida: cableado AC y
        disponibilidad del sistema."""
        return (1 - self.ac_wiring) * (1 - self.availability)
