"""Temperatura de celda a partir de irradiancia POA, temperatura ambiente y
viento, con el modelo de balance térmico de PVsyst:

    Tcell = Tamb + α · POA · (1 − η) / (Uc + Uv · viento)

El coeficiente de pérdidas Uc depende de cuánto se ventila el panel, que es
lo que más pesa: sobre techo, pegado a la cubierta, el panel trabaja 15-20 °C
más caliente que en una estructura abierta y produce varios % menos en las
horas de sol fuerte. Valores de referencia de PVsyst, con Uv = 0 (el viento
satelital a 10 m de altura no representa el que llega al panel).

Antes se usaba Faiman con u0 = 25 y u1 = 6,84 para todo montaje: con viento
de 3 m/s equivale a U ≈ 45 W/m²K, más fresco que una estructura abierta, y
sobreestimaba la producción de las instalaciones sobre techo."""

from __future__ import annotations

from enum import StrEnum

import pandas as pd
from pvlib import temperature


class ThermalMounting(StrEnum):
    OPEN_RACK = "open_rack"
    ROOF_VENTILATED = "roof_ventilated"
    INTEGRATED = "integrated"

    @property
    def u_c(self) -> float:
        return _U_C[self]

    @property
    def label(self) -> str:
        return _LABELS[self]


_U_C = {
    ThermalMounting.OPEN_RACK: 29.0,
    ThermalMounting.ROOF_VENTILATED: 20.0,
    ThermalMounting.INTEGRATED: 15.0,
}
_LABELS = {
    ThermalMounting.OPEN_RACK: "Estructura abierta (suelo, techo plano con caballetes, seguidores)",
    ThermalMounting.ROOF_VENTILATED: "Sobre techo, paralelo a la cubierta con cámara de aire",
    ThermalMounting.INTEGRATED: "Integrado a la cubierta o fachada, sin ventilación",
}

DEFAULT_THERMAL_MOUNTING = ThermalMounting.OPEN_RACK
DEFAULT_MODULE_EFFICIENCY = 0.2
"""Fracción de la irradiancia que sale como electricidad y no calienta la celda."""
DEFAULT_ALPHA_ABSORPTION = 0.9


def compute_cell_temperature(
    poa_global_w_m2: pd.Series,
    temp_air_c: pd.Series,
    wind_speed_m_s: pd.Series,
    mounting: ThermalMounting = DEFAULT_THERMAL_MOUNTING,
    module_efficiency: float = DEFAULT_MODULE_EFFICIENCY,
) -> pd.Series:
    """Temperatura de celda [°C] con el modelo de PVsyst para el montaje dado."""
    return temperature.pvsyst_cell(
        poa_global_w_m2, temp_air_c, wind_speed_m_s, u_c=ThermalMounting(mounting).u_c, u_v=0.0,
        module_efficiency=module_efficiency, alpha_absorption=DEFAULT_ALPHA_ABSORPTION,
    )
