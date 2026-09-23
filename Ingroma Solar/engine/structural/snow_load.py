"""Carga de nieve sobre estructuras FV, con la metodología general de
CIRSOC 104 / ASCE 7 (carga de nieve sobre techo plano, reducida por
inclinación). Estimación preliminar de diseño; el valor de carga de nieve
de terreno (`ground_snow_load_kn_m2`) depende del mapa de zonificación
local y debe cargarlo el usuario o resolverse en la Etapa 8 por país."""

from __future__ import annotations

GRAVITY_MS2 = 9.81


def compute_flat_roof_snow_load_kn_m2(
    ground_snow_load_kn_m2: float,
    exposure_coefficient: float = 1.0,
    thermal_coefficient: float = 1.0,
    importance_factor: float = 1.0,
) -> float:
    """Carga de nieve sobre techo plano [kN/m2]: pf = 0.7 * Ce * Ct * I * pg."""
    if ground_snow_load_kn_m2 < 0:
        raise ValueError("ground_snow_load_kn_m2 no puede ser negativo")
    return 0.7 * exposure_coefficient * thermal_coefficient * importance_factor * ground_snow_load_kn_m2


def compute_slope_factor(tilt_deg: float, is_slippery_surface: bool = True) -> float:
    """Factor de reducción por inclinación (Cs): 1.0 hasta el umbral de la
    superficie (5° si es resbaladiza -vidrio de panel FV-, 30° si no lo es),
    decreciendo linealmente a 0 a partir de 70°."""
    if not 0 <= tilt_deg <= 90:
        raise ValueError("tilt_deg debe estar en el rango [0, 90]")
    threshold_deg = 5.0 if is_slippery_surface else 30.0
    zero_deg = 70.0
    if tilt_deg <= threshold_deg:
        return 1.0
    if tilt_deg >= zero_deg:
        return 0.0
    return 1.0 - (tilt_deg - threshold_deg) / (zero_deg - threshold_deg)


def compute_sloped_array_snow_load_kn_m2(
    flat_roof_snow_load_kn_m2: float,
    tilt_deg: float,
    is_slippery_surface: bool = True,
) -> float:
    """Carga de nieve sobre el plano inclinado del arreglo [kN/m2]: ps = Cs * pf."""
    slope_factor = compute_slope_factor(tilt_deg, is_slippery_surface)
    return flat_roof_snow_load_kn_m2 * slope_factor


def kn_m2_to_kg_m2(value_kn_m2: float) -> float:
    """Convierte una carga distribuida de kN/m2 a kg/m2 (peso equivalente),
    la unidad usada por `MountingStructure.max_snow_load_kg_m2`."""
    return value_kn_m2 * 1000.0 / GRAVITY_MS2
