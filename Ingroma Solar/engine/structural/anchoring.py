"""Fuerzas de diseño de anclajes/lastre a partir de la carga de viento."""

from __future__ import annotations

GRAVITY_MS2 = 9.81
DEFAULT_UPLIFT_SAFETY_FACTOR = 1.5


def compute_wind_uplift_force_n(design_pressure_pa: float, tributary_area_m2: float) -> float:
    """Fuerza de succión [N] sobre el área tributaria de un anclaje/lastre."""
    if tributary_area_m2 <= 0:
        raise ValueError("tributary_area_m2 debe ser positivo")
    return abs(design_pressure_pa) * tributary_area_m2


def compute_overturning_moment_nm(force_n: float, lever_arm_m: float) -> float:
    """Momento de vuelco [N·m] de una fuerza aplicada a un brazo de palanca dado."""
    if lever_arm_m < 0:
        raise ValueError("lever_arm_m no puede ser negativo")
    return force_n * lever_arm_m


def required_ballast_mass_kg(
    uplift_force_n: float,
    safety_factor: float = DEFAULT_UPLIFT_SAFETY_FACTOR,
    gravity_ms2: float = GRAVITY_MS2,
) -> float:
    """Masa de lastre [kg] necesaria para contrarrestar la succión de viento
    con el factor de seguridad dado (estructuras lastradas sobre techo plano,
    sin anclaje mecánico a la cubierta)."""
    if uplift_force_n < 0:
        raise ValueError("uplift_force_n no puede ser negativo")
    if safety_factor <= 0:
        raise ValueError("safety_factor debe ser positivo")
    return uplift_force_n * safety_factor / gravity_ms2
