"""Recomendaciones cuando un panel y un inversor no son compatibles.

`compute_string_limits` lanza `PanelInverterMismatchError` si ningún largo de
string entra a la vez en el rango MPPT en caliente y bajo los techos de
tensión en frío. Acá se explica por qué en términos de la ventana de tensión
del inversor, se dice qué tendría que cumplir otro equipo y se buscan en el
catálogo inversores (para el panel elegido) y paneles (para el inversor
elegido) que sí funcionen, ordenados por cercanía de potencia."""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from engine.catalog.browse import ORIGIN_CUSTOM, inverter_table, panel_table
from engine.catalog.panel import vmp_temperature_coefficient
from engine.catalog.recommend import module_max_voltage
from engine.formatting import num
from engine.sizing.string_config import (
    PanelInverterMismatchError,
    string_length_window,
    string_voltage_limit,
)

DEFAULT_SUGGESTIONS = 5
_MICRO_MAX_PAC_W = 1000.0  # mismo corte que usa la tabla del catálogo para microinversores


@dataclass(frozen=True)
class Suggestion:
    """Un equipo del catálogo que sí es compatible, con un resumen de por qué."""

    name: str
    detail: str


@dataclass
class MismatchAdvice:
    diagnosis: str
    tips: list[str] = field(default_factory=list)
    inverters: list[Suggestion] = field(default_factory=list)
    panels: list[Suggestion] = field(default_factory=list)

    def as_text(self) -> str:
        lines = [self.diagnosis]
        if self.tips:
            lines += ["", "Qué buscar:"] + [f"• {tip}" for tip in self.tips]
        if self.inverters:
            lines += ["", "Inversores compatibles con este panel:"] + [f"• {s.name} — {s.detail}" for s in self.inverters]
        if self.panels:
            lines += ["", "Paneles compatibles con este inversor:"] + [f"• {s.name} — {s.detail}" for s in self.panels]
        return "\n".join(lines)


def advise_panel_inverter_mismatch(
    error: PanelInverterMismatchError, catalog=None, limit: int = DEFAULT_SUGGESTIONS
) -> MismatchAdvice:
    """Diagnóstico y alternativas para un panel y un inversor incompatibles.

    `catalog` es el `ComponentCatalog` donde buscar alternativas; sin él solo
    se devuelven el diagnóstico y las pautas."""
    panel, inverter = error.panel, error.inverter
    t_min, t_max = error.min_cell_temp_c, error.max_cell_temp_c
    voc_cold = panel.v_oc_ref + panel.beta_oc * (t_min - 25.0)
    vmp_hot = panel.v_mp_ref + panel.beta_vmp * (t_max - 25.0)
    vmp_cold = panel.v_mp_ref + panel.beta_vmp * (t_min - 25.0)

    advice = MismatchAdvice(diagnosis=_diagnosis(error, voc_cold, vmp_hot, vmp_cold))
    advice.tips = _tips(error, voc_cold, vmp_hot, vmp_cold)
    if catalog is not None:
        advice.inverters = compatible_inverters(panel, inverter, inverter_table(catalog.inverters), t_min, t_max, limit)
        advice.panels = compatible_panels(panel, inverter, panel_table(catalog.panels), t_min, t_max, limit)
        if not advice.inverters and not advice.panels:
            advice.tips.append(
                "No se encontró en el catálogo ningún equipo compatible de potencia parecida: cargá en la pestaña "
                "Catálogo el panel o inversor que vas a usar con los datos de su ficha."
            )
    return advice


def _diagnosis(error: PanelInverterMismatchError, voc_cold: float, vmp_hot: float, vmp_cold: float) -> str:
    inverter = error.inverter
    t_min, t_max = error.min_cell_temp_c, error.max_cell_temp_c
    v_limit, limit_text = string_voltage_limit(error.panel, inverter)
    if error.max_panels < 1:
        return (
            f"Cada panel ya da en frío ({num(t_min)} °C) {num(voc_cold)} V de Voc y {num(vmp_cold)} V de Vmp, más de lo "
            f"que admite el inversor ({num(inverter.vdc_max_v)} V máx., MPPT hasta {num(inverter.mppt_high_v)} V): "
            "es un inversor de baja tensión (o un microinversor) para otro tipo de panel."
        )
    # Un string tiene que ir de n·Vmp(caliente) ≥ piso MPPT a n·Voc(frío) ≤ Vdc máx.
    # (y n·Vmp(frío) ≤ techo MPPT): el inversor tiene que tolerar entre su techo
    # y su piso al menos la misma proporción que recorre el panel.
    panel_ratio = max(voc_cold / vmp_hot * inverter.mppt_low_v / v_limit,
                      vmp_cold / vmp_hot * inverter.mppt_low_v / inverter.mppt_high_v)
    window = (
        f"Por temperatura, la tensión de cada panel va de {num(vmp_hot, 1)} V (Vmp a {num(t_max)} °C) a {num(voc_cold, 1)} V "
        f"(Voc a {num(t_min)} °C); los strings tienen que operar desde {num(inverter.mppt_low_v)} V (piso MPPT) "
        f"y no superar en frío la {limit_text} (MPPT hasta {num(inverter.mppt_high_v)} V)."
    )
    if panel_ratio > 1:
        return (
            f"{window} Esa ventana es demasiado angosta para este panel: aunque cambies la cantidad de paneles "
            f"en serie, el string se sale por arriba en frío o por abajo en calor (haría falta una ventana "
            f"{num((panel_ratio - 1) * 100)} % más amplia)."
        )
    return (
        f"{window} En proporción la ventana alcanza, pero la tensión de cada panel es grande frente a ella: "
        f"con {error.max_panels} paneles no se llega al piso MPPT en calor y con {error.min_panels} se pasa del "
        "techo en frío. No hay una cantidad entera de paneles que encaje."
    )


def _tips(error: PanelInverterMismatchError, voc_cold: float, vmp_hot: float, vmp_cold: float) -> list[str]:
    inverter = error.inverter
    v_limit, _ = string_voltage_limit(error.panel, inverter)
    if error.max_panels < 1:
        return [
            (
                f"Un inversor con tensión DC máxima de al menos {num(voc_cold)} V y MPPT hasta {num(vmp_cold)} V o más "
                "(cualquier inversor string de 1000 o 1500 V)."
            ),
            "Si querés mantener este inversor, un panel de menor tensión (menos celdas en serie).",
        ]
    tips = []
    short = error.max_panels  # el string más largo que respeta los techos en frío
    tips.append(
        f"Un inversor con MPPT desde {num(short * vmp_hot)} V o menos, para usar strings de {short} paneles "
        f"(hasta {num(short * voc_cold)} V en frío)."
    )
    long_ = error.min_panels  # el string más corto que llega al piso MPPT en calor
    tips.append(
        f"O un inversor con tensión DC máxima de al menos {num(long_ * voc_cold)} V y MPPT hasta "
        f"{num(long_ * vmp_cold)} V o más, para usar strings de {long_} paneles."
    )
    if v_limit < inverter.vdc_max_v:
        tips.append(
            f"El que limita es el panel ({num(v_limit)} V de tensión máxima del sistema): un panel de 1500 V "
            "aprovecharía toda la tensión del inversor. Si la ficha del panel dice 1500 V, cargalo en el Catálogo."
        )
    inverter_ratio = v_limit / inverter.mppt_low_v
    if voc_cold / vmp_hot > inverter_ratio:
        tips.append(
            f"Si querés mantener este inversor, un panel cuya Voc en frío no supere {num(inverter_ratio, 2)} veces su "
            f"Vmp en calor ({num(v_limit)} V / {num(inverter.mppt_low_v)} V); el elegido llega a "
            f"{num(voc_cold / vmp_hot, 2)}. Eso pide paneles con menor coeficiente de temperatura de Voc."
        )
    else:
        tips.append(
            "Si querés mantener este inversor, un panel de otra tensión (más o menos celdas en serie) para que "
            "una cantidad entera de paneles caiga dentro de la ventana."
        )
    tips.append(
        "En la pestaña Catálogo podés filtrar inversores por «MPPT mín.», «MPPT máx.» y «Tensión DC máx.»."
    )
    return tips


def compatible_inverters(
    panel, current_inverter, inverters: pd.DataFrame, min_cell_temp_c: float, max_cell_temp_c: float,
    limit: int = DEFAULT_SUGGESTIONS,
) -> list[Suggestion]:
    """Inversores de `inverters` (tabla de `inverter_table`) que admiten algún
    largo de string con `panel`, los más parecidos en potencia AC primero (los
    propios antes que los de la base CEC a igual cercanía)."""
    voc_cold = panel.v_oc_ref + panel.beta_oc * (min_cell_temp_c - 25.0)
    vmp_hot = panel.v_mp_ref + panel.beta_vmp * (max_cell_temp_c - 25.0)
    vmp_cold = panel.v_mp_ref + panel.beta_vmp * (min_cell_temp_c - 25.0)
    table = inverters[inverters["name"] != current_inverter.name]
    # `vac_v` entra al filtro de positivos: hay inversores CEC con tensión AC 0 que no se pueden cargar.
    numeric = table[["pac_w", "vdc_max_v", "mppt_low_v", "mppt_high_v", "mppt_current_a", "vac_v"]].apply(
        pd.to_numeric, errors="coerce")
    with np.errstate(invalid="ignore", divide="ignore"):
        low, high = string_length_window(
            voc_cold, vmp_hot, vmp_cold, numeric["vdc_max_v"], numeric["mppt_low_v"], numeric["mppt_high_v"],
            module_max_v=panel.design_max_system_voltage_v,
        )
    ok = (
        numeric.gt(0).all(axis=1)
        & (high >= 1) & (low <= high)
        & (numeric["mppt_high_v"] > numeric["mppt_low_v"])
        & (numeric["mppt_current_a"] >= panel.i_sc_ref)  # que entre al menos un string por MPPT
    )
    if current_inverter.pac_max_w >= _MICRO_MAX_PAC_W:
        ok &= numeric["pac_w"] >= _MICRO_MAX_PAC_W
    if not ok.any():
        return []
    candidates = pd.DataFrame({
        "name": table["name"], "origin": table["origin"], "low": low, "high": high, **numeric,
    })[ok]
    candidates["distance"] = np.abs(np.log(candidates["pac_w"] / current_inverter.pac_max_w))
    candidates["own_first"] = candidates["origin"] != ORIGIN_CUSTOM
    candidates["slack"] = -(candidates["high"] - candidates["low"])
    best = candidates.sort_values(["distance", "own_first", "slack"]).head(limit)
    return [
        Suggestion(
            row.name,
            f"{_power(row.pac_w)} AC · MPPT {num(row.mppt_low_v)}–{num(row.mppt_high_v)} V · "
            f"Vdc máx. {num(row.vdc_max_v)} V · strings de {_range(row.low, row.high)} paneles",
        )
        for row in best.itertuples(index=False)
    ]


def compatible_panels(
    current_panel, inverter, panels: pd.DataFrame, min_cell_temp_c: float, max_cell_temp_c: float,
    limit: int = DEFAULT_SUGGESTIONS,
) -> list[Suggestion]:
    """Paneles de `panels` (tabla de `panel_table`) que admiten algún largo de
    string con `inverter`, los más parecidos en potencia STC primero."""
    table = panels[panels["name"] != current_panel.name]
    numeric = table[["stc_power_w", "v_oc", "v_mp", "i_sc", "beta_oc", "alpha_sc", "gamma_pmp"]].apply(
        pd.to_numeric, errors="coerce")
    beta_vmp = vmp_temperature_coefficient(
        numeric["v_mp"], numeric["i_sc"], numeric["alpha_sc"], numeric["gamma_pmp"], numeric["beta_oc"])
    voc_cold = numeric["v_oc"] + numeric["beta_oc"] * (min_cell_temp_c - 25.0)
    vmp_hot = numeric["v_mp"] + beta_vmp * (max_cell_temp_c - 25.0)
    vmp_cold = numeric["v_mp"] + beta_vmp * (min_cell_temp_c - 25.0)
    valid = (voc_cold > 0) & (vmp_hot > 0) & (vmp_cold > 0) & (numeric["stc_power_w"] > 0)
    with np.errstate(invalid="ignore", divide="ignore"):
        low, high = string_length_window(
            voc_cold.where(valid), vmp_hot.where(valid), vmp_cold.where(valid),
            inverter.vdc_max_v, inverter.mppt_low_v, inverter.mppt_high_v,
            module_max_v=module_max_voltage(table),
        )
    ok = valid & (high >= 1) & (low <= high) & (numeric["i_sc"] <= inverter.mppt_current_limit_a)
    if not ok.any():
        return []
    candidates = pd.DataFrame({"name": table["name"], "origin": table["origin"], "low": low, "high": high, **numeric})[ok]
    candidates["distance"] = np.abs(np.log(candidates["stc_power_w"] / current_panel.stc_power_w))
    candidates["own_first"] = candidates["origin"] != ORIGIN_CUSTOM
    candidates["slack"] = -(candidates["high"] - candidates["low"])
    best = candidates.sort_values(["distance", "own_first", "slack"]).head(limit)
    return [
        Suggestion(
            row.name,
            f"{num(row.stc_power_w)} W · Voc {num(row.v_oc, 1)} V · Vmp {num(row.v_mp, 1)} V · "
            f"strings de {_range(row.low, row.high)} paneles",
        )
        for row in best.itertuples(index=False)
    ]


def _power(watts: float) -> str:
    return f"{num(watts / 1000, 1)} kW" if watts < 10_000 else f"{num(watts / 1000)} kW"


def _range(low: float, high: float) -> str:
    low, high = int(low), int(high)
    return str(low) if low == high else f"{low} a {high}"


__all__ = [
    "MismatchAdvice",
    "Suggestion",
    "advise_panel_inverter_mismatch",
    "compatible_inverters",
    "compatible_panels",
]
