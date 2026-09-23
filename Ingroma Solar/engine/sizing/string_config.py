"""Compatibilidad eléctrica panel-inversor: cuántos paneles por string y
cuántos strings por MPPT son admisibles, según límites de tensión y
corriente del inversor. El cálculo detallado de caída de tensión,
protecciones y cortocircuito se hace en la Etapa 4; acá solo se resuelve
la configuración serie/paralelo para el dimensionamiento."""

from __future__ import annotations

import math
from dataclasses import dataclass

from engine.catalog.inverter import Inverter
from engine.catalog.panel import PVModule

DEFAULT_MIN_CELL_TEMP_C = -10.0
DEFAULT_MAX_CELL_TEMP_C = 70.0


@dataclass
class StringLimits:
    min_panels_per_string: int
    max_panels_per_string: int
    max_strings_per_mppt: int


@dataclass
class StringConfiguration:
    panels_per_string: int
    strings_per_mppt: int
    n_panels: int


def compute_string_limits(
    panel: PVModule,
    inverter: Inverter,
    min_cell_temp_c: float = DEFAULT_MIN_CELL_TEMP_C,
    max_cell_temp_c: float = DEFAULT_MAX_CELL_TEMP_C,
) -> StringLimits:
    """Límites de configuración serie/paralelo entre un panel y un inversor.

    - `max_panels_per_string`: la Voc a la temperatura mínima de diseño no
      debe superar la tensión máxima DC del inversor.
    - `min_panels_per_string`: la Vmp a la temperatura máxima de diseño debe
      quedar dentro del rango MPPT del inversor.
    - `max_strings_per_mppt`: la corriente de cortocircuito combinada no debe
      superar la corriente DC máxima del inversor.

    Se usa el coeficiente de temperatura de Voc (`beta_oc`) también para
    corregir la Vmp, una aproximación conservadora estándar cuando no se
    dispone de un coeficiente de Vmp separado.
    """
    voc_at_min_temp = panel.v_oc_ref + panel.beta_oc * (min_cell_temp_c - 25.0)
    vmp_at_max_temp = panel.v_mp_ref + panel.beta_oc * (max_cell_temp_c - 25.0)
    vmp_at_min_temp = panel.v_mp_ref + panel.beta_oc * (min_cell_temp_c - 25.0)

    max_panels = math.floor(inverter.vdc_max_v / voc_at_min_temp)
    min_panels = math.ceil(inverter.mppt_low_v / vmp_at_max_temp)
    # El string tampoco debe superar el techo MPPT en el instante más frío.
    max_panels_mppt = math.floor(inverter.mppt_high_v / vmp_at_min_temp)
    max_panels = max(1, min(max_panels, max_panels_mppt))
    min_panels = max(1, min_panels)

    max_strings = max(1, math.floor(inverter.idc_max_a / panel.i_sc_ref))

    return StringLimits(
        min_panels_per_string=min_panels,
        max_panels_per_string=max_panels,
        max_strings_per_mppt=max_strings,
    )


def pick_string_configuration(n_panels: int, limits: StringLimits) -> StringConfiguration:
    """Elige, entre las configuraciones admisibles, la que use la mayor
    cantidad de paneles por string (dentro de los límites) y reparte el
    resto en strings adicionales lo más parejos posible."""
    if n_panels < limits.min_panels_per_string:
        raise ValueError(
            f"Se necesitan al menos {limits.min_panels_per_string} paneles para armar un string válido"
        )

    best_panels_per_string = limits.min_panels_per_string
    for candidate in range(limits.max_panels_per_string, limits.min_panels_per_string - 1, -1):
        if n_panels % candidate == 0:
            best_panels_per_string = candidate
            break
    else:
        # Ningún tamaño de string divide exacto: usamos el máximo posible
        # y aceptamos un string final más corto (se ajusta en el catálogo real).
        best_panels_per_string = limits.max_panels_per_string

    strings_per_mppt = math.ceil(n_panels / best_panels_per_string)
    if strings_per_mppt > limits.max_strings_per_mppt:
        raise ValueError(
            f"Se requieren {strings_per_mppt} strings en paralelo, "
            f"por encima del máximo admitido por MPPT ({limits.max_strings_per_mppt})"
        )

    # Con paneles no divisibles exactamente, todos los strings quedan del
    # mismo largo (no hay strings "cortos" — el modelo no los representa),
    # así que la cantidad de paneles realmente cableada puede superar a la
    # solicitada. Se devuelve la cantidad real para que quien haga BOM,
    # cableado y protecciones no subestime el array.
    return StringConfiguration(
        panels_per_string=best_panels_per_string,
        strings_per_mppt=strings_per_mppt,
        n_panels=best_panels_per_string * strings_per_mppt,
    )
