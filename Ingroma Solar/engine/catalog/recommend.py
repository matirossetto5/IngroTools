"""Recomendación de panel e inversor según la guía «Cómo elegir panel e
inversor» del paso Catálogo.

Trabaja sobre las tablas de `engine.catalog.browse` (miles de equipos) de
forma vectorizada y devuelve el subconjunto recomendado, ya ordenado del más
conveniente al menos conveniente, con una columna `reason` que explica por
qué cada equipo entra en la lista. Los criterios son los de la guía:

- Panel: potencia práctica para el tipo de instalación, buena eficiencia,
  coeficiente de temperatura bajo si el sitio es caluroso y, si ya hay un
  inversor elegido, que se puedan armar strings dentro de su ventana MPPT.
- Inversor: relación DC/AC entre 1,0 y 1,3 respecto del arreglo objetivo
  (con la cantidad de inversores que haga falta), tensión de red
  monofásica o trifásica, soporte de batería si el sistema la lleva y,
  si ya hay un panel elegido, compatibilidad de strings con ese panel.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
import pandas as pd

from engine.catalog.browse import ORIGIN_CUSTOM
from engine.catalog.panel import (
    DEFAULT_MODULE_MAX_SYSTEM_VOLTAGE_V,
    vmp_temperature_coefficient,
)
from engine.formatting import num
from engine.models.enums import InstallationType
from engine.sizing.string_config import (
    DEFAULT_MAX_CELL_TEMP_C,
    DEFAULT_MIN_CELL_TEMP_C,
    string_length_window,
)

DC_AC_MIN = 1.0
DC_AC_MAX = 1.3
DC_AC_TARGET = 1.15
"""Relación DC/AC buscada: el centro del rango 1,0–1,3 de la guía."""

GRID_ANY, GRID_SINGLE, GRID_THREE = "any", "single", "three"
GRID_LABELS = {
    GRID_ANY: "Cualquiera",
    GRID_SINGLE: "Monofásica (220 V)",
    GRID_THREE: "Trifásica (380 V)",
}
THREE_PHASE_MIN_VAC = 300.0
"""Mismo umbral que usa el diseño para decidir si el inversor es trifásico."""
SINGLE_PHASE_MIN_VAC = 180.0

MIN_PANEL_EFFICIENCY_PCT = 18.0
HOT_SITE_AIR_TEMP_C = 35.0
"""Si la máxima del aire supera esto, se pide un coeficiente de temperatura bajo."""
HOT_SITE_MIN_GAMMA = -0.40
"""Coeficiente de temperatura de Pmp mínimo [%/°C] para sitios calurosos."""

_ROOF_TYPES = (InstallationType.RESIDENTIAL, InstallationType.HYBRID, InstallationType.OFF_GRID)
_HYBRID_LABEL = "Híbrido"
_MICRO_LABEL = "Microinversor"


@dataclass(frozen=True)
class RecommendationCriteria:
    """Datos del proyecto que usan las recomendaciones."""

    target_kwp: float | None = None
    """Potencia del arreglo buscada (p. ej. la del predimensionado). Sin ella
    no se filtra el inversor por relación DC/AC."""
    installation_type: InstallationType = InstallationType.RESIDENTIAL
    grid: str = GRID_ANY
    max_air_temp_c: float | None = None
    """Máxima del aire del sitio (del clima); None si todavía no se conoce."""
    min_cell_temp_c: float = DEFAULT_MIN_CELL_TEMP_C
    max_cell_temp_c: float = DEFAULT_MAX_CELL_TEMP_C

    @property
    def needs_battery(self) -> bool:
        return self.installation_type in (InstallationType.HYBRID, InstallationType.OFF_GRID)

    @property
    def hot_site(self) -> bool:
        return self.max_air_temp_c is not None and self.max_air_temp_c >= HOT_SITE_AIR_TEMP_C

    @property
    def panel_power_range_w(self) -> tuple[float, float | None]:
        """Techo: paneles medianos-grandes pero manejables; suelo/C&I: los más grandes."""
        if self.installation_type in _ROOF_TYPES:
            return 350.0, 650.0
        return 400.0, None


def panel_criteria_text(criteria: RecommendationCriteria, inverter: dict | None) -> list[str]:
    """Criterios de panel en palabras, para mostrarlos al usuario."""
    low, high = criteria.panel_power_range_w
    power = f"entre {num(low)} y {num(high)} W" if high else f"de {num(low)} W o más"
    lines = [f"Potencia {power}", f"Eficiencia de {num(MIN_PANEL_EFFICIENCY_PCT)} % o más (las más altas primero)"]
    if criteria.hot_site:
        lines.append(
            f"Sitio caluroso (máx. {num(criteria.max_air_temp_c)} °C): coef. de temperatura "
            f"≥ {num(HOT_SITE_MIN_GAMMA, 2)} %/°C"
        )
    if inverter:
        lines.append(f"Strings compatibles con el inversor elegido ({inverter['name']})")
    return lines


def inverter_criteria_text(criteria: RecommendationCriteria, panel: dict | None) -> list[str]:
    lines = []
    if criteria.target_kwp:
        lines.append(
            f"Relación DC/AC entre {num(DC_AC_MIN, 1)} y {num(DC_AC_MAX, 1)} para {num(criteria.target_kwp, 2)} kWp "
            "(menos inversores primero)"
        )
    else:
        lines.append("Sin potencia objetivo: calculá el predimensionado o cargala para filtrar por DC/AC")
    if criteria.grid != GRID_ANY:
        lines.append(f"Red {GRID_LABELS[criteria.grid][0].lower()}{GRID_LABELS[criteria.grid][1:]}")
    if criteria.needs_battery:
        lines.append("Con soporte de batería (inversor híbrido)")
    if panel:
        lines.append(f"Strings compatibles con el panel elegido ({panel['name']})")
    lines.append("Sin microinversores")
    return lines


def recommend_panels(
    panels: pd.DataFrame, criteria: RecommendationCriteria, inverter: dict | None = None
) -> pd.DataFrame:
    """Paneles recomendados (subconjunto ordenado de `panels`, con `reason`)."""
    numeric = panels[["stc_power_w", "efficiency_pct", "gamma_pmp", "v_oc", "v_mp", "i_sc", "beta_oc", "alpha_sc"]]
    numeric = numeric.apply(pd.to_numeric, errors="coerce")
    low, high = criteria.panel_power_range_w
    ok = (numeric["stc_power_w"] >= low) & (numeric["efficiency_pct"] >= MIN_PANEL_EFFICIENCY_PCT)
    if high is not None:
        ok &= numeric["stc_power_w"] <= high
    if criteria.hot_site:
        ok &= numeric["gamma_pmp"] >= HOT_SITE_MIN_GAMMA

    strings = pd.Series("", index=panels.index)
    if inverter:
        beta_vmp = vmp_temperature_coefficient(
            numeric["v_mp"], numeric["i_sc"], numeric["alpha_sc"], numeric["gamma_pmp"], numeric["beta_oc"]
        )
        voc_cold = numeric["v_oc"] + numeric["beta_oc"] * (criteria.min_cell_temp_c - 25.0)
        vmp_hot = numeric["v_mp"] + beta_vmp * (criteria.max_cell_temp_c - 25.0)
        vmp_cold = numeric["v_mp"] + beta_vmp * (criteria.min_cell_temp_c - 25.0)
        valid = (voc_cold > 0) & (vmp_hot > 0) & (vmp_cold > 0)
        with np.errstate(invalid="ignore", divide="ignore"):
            s_low, s_high = string_length_window(
                voc_cold.where(valid), vmp_hot.where(valid), vmp_cold.where(valid),
                _f(inverter.get("vdc_max_v")), _f(inverter.get("mppt_low_v")), _f(inverter.get("mppt_high_v")),
                module_max_v=module_max_voltage(panels),
            )
        s_low, s_high = pd.Series(s_low, index=panels.index), pd.Series(s_high, index=panels.index)
        ok &= valid & (s_high >= 1) & (s_low <= s_high) & (numeric["i_sc"] <= _mppt_current_of(inverter))
        strings = " · strings de " + s_low.map(_int_text) + _upto(s_low, s_high) + " paneles"

    if not ok.any():
        return panels.iloc[0:0].assign(reason=pd.Series(dtype=str))
    chosen = panels[ok].copy()
    chosen["reason"] = (
        numeric.loc[ok, "stc_power_w"].map(lambda w: f"{num(w)} W")
        + " · eficiencia " + numeric.loc[ok, "efficiency_pct"].map(lambda e: f"{num(e, 1)} %")
        + " · coef. temp. " + numeric.loc[ok, "gamma_pmp"].map(lambda g: f"{num(g, 2)} %/°C")
        + strings[ok]
    )
    order = pd.DataFrame({
        "own_first": chosen["origin"] != ORIGIN_CUSTOM,
        "efficiency": -numeric.loc[ok, "efficiency_pct"],
        "power": -numeric.loc[ok, "stc_power_w"],
    })
    return chosen.loc[order.sort_values(["own_first", "efficiency", "power"]).index]


def recommend_inverters(
    inverters: pd.DataFrame, criteria: RecommendationCriteria, panel: dict | None = None
) -> pd.DataFrame:
    """Inversores recomendados (subconjunto ordenado de `inverters`, con
    `reason`, `units` y `dc_ac`)."""
    numeric = inverters[["pac_w", "vdc_max_v", "mppt_low_v", "mppt_high_v", "idc_max_a", "vac_v"]].copy()
    numeric["mppt_current_a"] = inverters["mppt_current_a"] if "mppt_current_a" in inverters else inverters["idc_max_a"]
    numeric = numeric.apply(pd.to_numeric, errors="coerce")
    pac = numeric["pac_w"]
    # Inversores CEC con tensión AC 0 no se pueden cargar (el modelo la exige positiva).
    ok = (pac > 0) & (numeric["vac_v"] > 0) & (inverters["inverter_type"] != _MICRO_LABEL)

    if criteria.grid == GRID_SINGLE:
        ok &= (numeric["vac_v"] >= SINGLE_PHASE_MIN_VAC) & (numeric["vac_v"] < THREE_PHASE_MIN_VAC)
    elif criteria.grid == GRID_THREE:
        ok &= numeric["vac_v"] >= THREE_PHASE_MIN_VAC

    if criteria.needs_battery:
        ok &= inverters["inverter_type"] == _HYBRID_LABEL

    target_w = (criteria.target_kwp or 0.0) * 1000.0
    if target_w > 0:
        with np.errstate(invalid="ignore", divide="ignore"):
            units = np.maximum(1, np.round(target_w / (pac * DC_AC_TARGET)))
            dc_ac = target_w / (units * pac)
        units, dc_ac = pd.Series(units, index=inverters.index), pd.Series(dc_ac, index=inverters.index)
        ok &= (dc_ac >= DC_AC_MIN - 1e-9) & (dc_ac <= DC_AC_MAX + 1e-9)
    else:
        units = pd.Series(1.0, index=inverters.index)
        dc_ac = pd.Series(np.nan, index=inverters.index)

    strings = pd.Series("", index=inverters.index)
    if panel:
        voc_cold, vmp_hot, vmp_cold = _panel_string_voltages(panel, criteria)
        with np.errstate(invalid="ignore", divide="ignore"):
            s_low, s_high = string_length_window(
                voc_cold, vmp_hot, vmp_cold, numeric["vdc_max_v"], numeric["mppt_low_v"], numeric["mppt_high_v"],
                module_max_v=_module_max_voltage_of(panel),
            )
        s_low, s_high = pd.Series(s_low, index=inverters.index), pd.Series(s_high, index=inverters.index)
        ok &= (
            (s_high >= 1) & (s_low <= s_high)
            & (numeric["mppt_high_v"] > numeric["mppt_low_v"])
            & (numeric["mppt_current_a"] >= _f(panel.get("i_sc")))
        )
        strings = " · strings de " + s_low.map(_int_text) + _upto(s_low, s_high) + " paneles"

    if not ok.any():
        return inverters.iloc[0:0].assign(reason=pd.Series(dtype=str), units=pd.Series(dtype=int),
                                          dc_ac=pd.Series(dtype=float))
    chosen = inverters[ok].copy()
    chosen["units"] = units[ok].astype(int)
    chosen["dc_ac"] = dc_ac[ok]
    power = pac[ok].map(lambda w: f"{num(w / 1000, 1)} kW AC")
    count = chosen["units"].map(lambda n: f"{n} × " if n > 1 else "")
    ratio = chosen["dc_ac"].map(lambda r: "" if math.isnan(r) else f" · DC/AC {num(r, 2)}")
    chosen["reason"] = count + power + ratio + strings[ok]
    order = pd.DataFrame({
        "own_first": chosen["origin"] != ORIGIN_CUSTOM,
        "units": chosen["units"],
        "distance": (chosen["dc_ac"] - DC_AC_TARGET).abs().fillna(0.0),
    })
    return chosen.loc[order.sort_values(["own_first", "units", "distance"]).index]


def _mppt_current_of(inverter: dict) -> float:
    """Corriente por MPPT de una fila de `inverter_table` (la total si la fila es vieja)."""
    value = _f(inverter.get("mppt_current_a"))
    return _f(inverter.get("idc_max_a")) if math.isnan(value) else value


def module_max_voltage(panels: pd.DataFrame) -> pd.Series:
    """Tensión máxima del sistema de cada panel de una tabla de `panel_table`,
    con `DEFAULT_MODULE_MAX_SYSTEM_VOLTAGE_V` donde la ficha no la trae."""
    if "max_system_v" not in panels:
        return pd.Series(DEFAULT_MODULE_MAX_SYSTEM_VOLTAGE_V, index=panels.index)
    return pd.to_numeric(panels["max_system_v"], errors="coerce").fillna(DEFAULT_MODULE_MAX_SYSTEM_VOLTAGE_V)


def _module_max_voltage_of(panel: dict) -> float:
    value = _f(panel.get("max_system_v"))
    return DEFAULT_MODULE_MAX_SYSTEM_VOLTAGE_V if math.isnan(value) or value <= 0 else value


def _panel_string_voltages(panel: dict, criteria: RecommendationCriteria) -> tuple[float, float, float]:
    beta_oc = _f(panel.get("beta_oc"))
    beta_vmp = float(vmp_temperature_coefficient(
        _f(panel.get("v_mp")), _f(panel.get("i_sc")), _f(panel.get("alpha_sc")),
        _f(panel.get("gamma_pmp")), beta_oc,
    ))
    v_oc, v_mp = _f(panel.get("v_oc")), _f(panel.get("v_mp"))
    return (
        v_oc + beta_oc * (criteria.min_cell_temp_c - 25.0),
        v_mp + beta_vmp * (criteria.max_cell_temp_c - 25.0),
        v_mp + beta_vmp * (criteria.min_cell_temp_c - 25.0),
    )


def _f(value) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return float("nan")


def _int_text(value: float) -> str:
    return "" if pd.isna(value) else str(int(value))


def _upto(low: pd.Series, high: pd.Series) -> pd.Series:
    return pd.Series(
        ["" if pd.isna(lo) or pd.isna(hi) or lo == hi else f" a {int(hi)}" for lo, hi in zip(low, high, strict=True)],
        index=low.index,
    )


__all__ = [
    "DC_AC_MAX",
    "DC_AC_MIN",
    "GRID_ANY",
    "GRID_LABELS",
    "GRID_SINGLE",
    "GRID_THREE",
    "RecommendationCriteria",
    "inverter_criteria_text",
    "panel_criteria_text",
    "recommend_inverters",
    "recommend_panels",
]
