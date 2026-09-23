"""Temperatura de celda a partir de irradiancia POA, temperatura ambiente
y viento (modelo de Faiman, usado por PVsyst y SAM como opción estándar)."""

from __future__ import annotations

import pandas as pd
from pvlib import temperature

DEFAULT_U0 = 25.0
DEFAULT_U1 = 6.84


def compute_cell_temperature(
    poa_global_w_m2: pd.Series,
    temp_air_c: pd.Series,
    wind_speed_m_s: pd.Series,
    u0: float = DEFAULT_U0,
    u1: float = DEFAULT_U1,
) -> pd.Series:
    """Temperatura de celda [°C] con el modelo de Faiman:
    Tcell = Tamb + POA / (u0 + u1 * viento)."""
    return temperature.faiman(poa_global_w_m2, temp_air_c, wind_speed_m_s, u0=u0, u1=u1)
