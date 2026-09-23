"""Proyección de producción a lo largo de la vida útil del sistema, aplicando
la degradación anual de potencia del panel al resultado del primer año."""

from __future__ import annotations

import pandas as pd

DEFAULT_LIFETIME_YEARS = 25


def project_multi_year_production(
    first_year_ac_energy_kwh: float,
    annual_degradation: float,
    years: int = DEFAULT_LIFETIME_YEARS,
) -> pd.Series:
    """Producción AC estimada para cada año de vida útil [kWh], asumiendo
    degradación de potencia constante desde el primer año. El índice va de
    1 a `years`."""
    if first_year_ac_energy_kwh < 0:
        raise ValueError("first_year_ac_energy_kwh no puede ser negativo")
    if not 0 <= annual_degradation < 1:
        raise ValueError("annual_degradation debe estar en el rango [0, 1)")
    if years <= 0:
        raise ValueError("years debe ser positivo")

    year_index = pd.RangeIndex(1, years + 1, name="year")
    factors = (1 - annual_degradation) ** (year_index - 1)
    return pd.Series(first_year_ac_energy_kwh * factors, index=year_index, name="ac_energy_kwh")
