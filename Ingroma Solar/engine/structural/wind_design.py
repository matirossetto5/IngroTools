"""Cargas de viento de diseño sobre los paneles de un proyecto: junta los
datos que ingresa el usuario (velocidad básica, exposición, geometría) y
llama al núcleo CIRSOC 102-25 vía `wind_cirsoc102`. Devuelve la presión,
una tabla lista para mostrar/imprimir y los avisos del reglamento."""

from __future__ import annotations

from dataclasses import dataclass, field

from engine.formatting import num
from engine.structural import wind_cirsoc102 as wind


@dataclass
class WindInputs:
    mount: str
    """`roof` (panel inclinado sobre techo plano/baja pendiente, Art. 4.5.3) o `ground` (terreno, Art. 4.5.5)."""
    basic_speed_ms: float
    exposure: str = "C"
    height_m: float = 6.0
    altitude_m: float = 0.0
    zone: int = 2
    tilt_deg: float = 15.0
    panel_length_m: float = 1.7
    panel_width_m: float = 1.0
    panels_in_area: int = 1
    """Cantidad de paneles que forman el área efectiva evaluada."""
    roof_length_m: float = 20.0
    roof_width_m: float = 10.0
    parapet_m: float = 0.0
    exposed: bool = True


@dataclass
class WindDesignResult:
    qh_pa: float
    uplift_pa: float
    downward_pa: float
    uplift_kn_per_panel: float
    design_speed_kmh: float
    rows: dict[str, str]
    warnings: list[str] = field(default_factory=list)


def evaluate_panel_wind(inputs: WindInputs) -> WindDesignResult:
    if not wind.is_available():
        raise ImportError("No se encontró el núcleo de viento CIRSOC 102-25 (carpeta Ingrowind).")
    if inputs.mount not in ("roof", "ground"):
        raise ValueError("mount debe ser 'roof' o 'ground'")
    if inputs.panels_in_area < 1:
        raise ValueError("panels_in_area debe ser al menos 1")

    area = inputs.panel_length_m * inputs.panel_width_m * inputs.panels_in_area
    chord = inputs.panel_length_m
    qh = wind.compute_velocity_pressure_cirsoc102_pa(
        inputs.basic_speed_ms, inputs.height_m, inputs.exposure, altitude_m=inputs.altitude_m
    )
    if inputs.mount == "roof":
        result = wind.compute_roof_panel_wind_pressure(
            qh, inputs.zone, area, inputs.tilt_deg, inputs.height_m, inputs.roof_length_m,
            inputs.roof_width_m, chord, inputs.parapet_m, inputs.exposed,
        )
        kind = "Panel inclinado sobre techo (Art. 4.5.3)"
    else:
        result = wind.compute_ground_panel_wind_load(qh, min(inputs.zone, 2), area, inputs.tilt_deg, chord)
        kind = "Panel sobre terreno, inclinación fija (Art. 4.5.5)"

    panel_area = inputs.panel_length_m * inputs.panel_width_m
    rows = {
        "Tipo de montaje": kind,
        "Velocidad básica de viento": f"{num(inputs.basic_speed_ms, 1)} m/s ({num(inputs.basic_speed_ms * 3.6)} km/h)",
        "Exposición / altura de referencia": f"{inputs.exposure.upper()} / {num(inputs.height_m, 1)} m",
        "Presión dinámica qh": f"{num(qh)} Pa",
        "Zona": str(inputs.zone),
        "Área efectiva evaluada": f"{num(area, 2)} m² ({inputs.panels_in_area} panel/es)",
        "Coeficiente de succión": f"{num(result.uplift_coefficient, 2)}",
        "Succión de diseño (levantamiento)": f"{num(result.uplift_pa)} Pa  =  {num(result.uplift_pa / 9.80665)} kgf/m²",
        "Presión de diseño hacia el soporte": f"{num(result.downward_pa)} Pa",
        "Succión por panel": f"{num(result.uplift_pa * panel_area / 1000, 2)} kN",
        "Referencia": result.reference,
    }
    if isinstance(result, wind.GroundPanelWindLoad):
        rows["Fuerza normal Fn (estática)"] = f"{num(result.normal_force_n / 1000, 2)} kN"
        rows["Momento Mc (estático)"] = f"{num(result.moment_nm / 1000, 2)} kN·m"
    return WindDesignResult(
        qh_pa=qh, uplift_pa=result.uplift_pa, downward_pa=result.downward_pa,
        uplift_kn_per_panel=result.uplift_pa * panel_area / 1000,
        design_speed_kmh=inputs.basic_speed_ms * 3.6, rows=rows, warnings=list(result.warnings),
    )
