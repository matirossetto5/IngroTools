"""Posición solar para un sitio y una serie temporal dada."""

from __future__ import annotations

import pandas as pd
from pvlib import solarposition

from engine.models.site import Site


def compute_solar_position(site: Site, times: pd.DatetimeIndex) -> pd.DataFrame:
    """Devuelve un DataFrame con `apparent_zenith`, `zenith`, `apparent_elevation`,
    `elevation`, `azimuth` y `equation_of_time` para cada instante de `times`."""
    return solarposition.get_solarposition(
        time=times,
        latitude=site.latitude,
        longitude=site.longitude,
        altitude=site.altitude_m,
    )
