"""Modelo de panel fotovoltaico (parámetros de modelo de un diodo, formato CEC)."""

from __future__ import annotations

from enum import StrEnum
from typing import Any

import numpy as np
import pandas as pd
from pvlib.pvsystem import calcparams_cec, singlediode
from pydantic import BaseModel, Field

DEFAULT_BIFACIALITY = 0.70
"""Bifacialidad (potencia trasera / delantera) que se supone para un panel
bifacial sin ese dato: 0,70 es el valor típico más bajo (PERC); TOPCon y HJT
andan en 0,80-0,90."""

DEFAULT_MODULE_MAX_SYSTEM_VOLTAGE_V = 1000.0
"""Tensión máxima del sistema que se supone para un panel sin ese dato en su
ficha (base CEC o panel propio cargado sin él): 1000 V es la clase más baja
habitual en paneles de silicio, así que es el supuesto conservador."""


class CellTechnology(StrEnum):
    MONO_C_SI = "mono_c_si"
    POLY_C_SI = "poly_c_si"
    THIN_FILM_CDTE = "thin_film_cdte"
    THIN_FILM_CIGS = "thin_film_cigs"
    OTHER = "other"

    @property
    def label(self) -> str:
        return CELL_TECHNOLOGY_LABELS[self]


CELL_TECHNOLOGY_LABELS = {
    CellTechnology.MONO_C_SI: "Monocristalino",
    CellTechnology.POLY_C_SI: "Policristalino",
    CellTechnology.THIN_FILM_CDTE: "Capa fina (CdTe)",
    CellTechnology.THIN_FILM_CIGS: "Capa fina (CIGS)",
    CellTechnology.OTHER: "Otra",
}


class PVModule(BaseModel):
    """Panel fotovoltaico con los parámetros del modelo de un diodo (CEC),
    suficientes para calcular su curva I-V en cualquier condición de
    irradiancia y temperatura de celda."""

    name: str
    manufacturer: str = ""
    technology: CellTechnology = CellTechnology.OTHER
    bifacial: bool = False

    stc_power_w: float = Field(gt=0)
    v_oc_ref: float = Field(gt=0)
    i_sc_ref: float = Field(gt=0)
    v_mp_ref: float = Field(gt=0)
    i_mp_ref: float = Field(gt=0)
    cells_in_series: int = Field(gt=0)

    alpha_sc: float = Field(description="Coef. de temperatura de Isc [A/°C]")
    beta_oc: float = Field(description="Coef. de temperatura de Voc [V/°C]")
    gamma_r: float = Field(description="Coef. de temperatura de Pmp [%/°C]")

    a_ref: float
    i_l_ref: float
    i_o_ref: float
    r_s: float
    r_sh_ref: float
    adjust: float = 0.0

    length_m: float | None = Field(default=None, gt=0)
    width_m: float | None = Field(default=None, gt=0)

    max_system_voltage_v: float | None = Field(
        default=None, gt=0, description="Tensión máxima del sistema de la ficha (1000 o 1500 V)")
    max_series_fuse_a: float | None = Field(
        default=None, gt=0, description="Fusible serie máximo de la ficha [A]")
    bifaciality: float | None = Field(
        default=None, gt=0, le=1, description="Bifacialidad de la ficha (p. ej. 0,70 o 0,80)")

    @property
    def design_bifaciality(self) -> float:
        """Bifacialidad con la que se simula: 0 si el panel no es bifacial; la de
        la ficha o `DEFAULT_BIFACIALITY` si lo es."""
        if not self.bifacial:
            return 0.0
        return self.bifaciality or DEFAULT_BIFACIALITY

    @property
    def design_max_system_voltage_v(self) -> float:
        """Tensión máxima del sistema a usar en el diseño: la de la ficha o,
        si falta, `DEFAULT_MODULE_MAX_SYSTEM_VOLTAGE_V` (ver
        `max_system_voltage_assumed`)."""
        return self.max_system_voltage_v or DEFAULT_MODULE_MAX_SYSTEM_VOLTAGE_V

    @property
    def max_system_voltage_assumed(self) -> bool:
        """`True` si la tensión máxima del sistema no viene de la ficha y se supuso."""
        return self.max_system_voltage_v is None

    @property
    def beta_vmp(self) -> float:
        """Coef. de temperatura de Vmp [V/°C], estimado (ver `vmp_temperature_coefficient`)."""
        return float(vmp_temperature_coefficient(
            self.v_mp_ref, self.i_sc_ref, self.alpha_sc, self.gamma_r, self.beta_oc))

    @property
    def area_m2(self) -> float | None:
        if self.length_m is None or self.width_m is None:
            return None
        return self.length_m * self.width_m

    def iv_curve(self, effective_irradiance: float, temp_cell: float) -> dict[str, float]:
        """Calcula `i_sc`, `v_oc`, `i_mp`, `v_mp`, `p_mp` para las condiciones
        de irradiancia efectiva [W/m2] y temperatura de celda [°C] dadas,
        usando el modelo de un diodo (CEC)."""
        params = calcparams_cec(
            effective_irradiance,
            temp_cell,
            self.alpha_sc,
            self.a_ref,
            self.i_l_ref,
            self.i_o_ref,
            self.r_sh_ref,
            self.r_s,
            self.adjust,
        )
        # Con irradiancia muy baja el buscador de raíces de scipy divide 0/0
        # en pasos intermedios (el resultado final es correcto): sin avisos.
        with np.errstate(divide="ignore", invalid="ignore"):
            return singlediode(*params)

    @classmethod
    def from_cec_series(cls, name: str, row: pd.Series) -> PVModule:
        """Construye un `PVModule` a partir de una fila de la base CEC de
        pvlib (`pvlib.pvsystem.retrieve_sam('CECMod')`)."""

        def _get(field: str) -> Any:
            value = row.get(field)
            return None if value is None or (isinstance(value, float) and pd.isna(value)) else value

        return cls(
            name=name,
            technology=_map_cec_technology(row.get("Technology", "")),
            bifacial=bool(_get("Bifacial") or 0),
            stc_power_w=float(row["STC"]),
            v_oc_ref=float(row["V_oc_ref"]),
            i_sc_ref=float(row["I_sc_ref"]),
            v_mp_ref=float(row["V_mp_ref"]),
            i_mp_ref=float(row["I_mp_ref"]),
            cells_in_series=int(row["N_s"]),
            alpha_sc=float(row["alpha_sc"]),
            beta_oc=float(row["beta_oc"]),
            gamma_r=float(row["gamma_r"]),
            a_ref=float(row["a_ref"]),
            i_l_ref=float(row["I_L_ref"]),
            i_o_ref=float(row["I_o_ref"]),
            r_s=float(row["R_s"]),
            r_sh_ref=float(row["R_sh_ref"]),
            adjust=float(_get("Adjust") or 0.0),
            length_m=float(_get("Length")) if _get("Length") is not None else None,
            width_m=float(_get("Width")) if _get("Width") is not None else None,
        )


def vmp_temperature_coefficient(v_mp_ref, i_sc_ref, alpha_sc, gamma_pmp_pct, beta_oc):
    """Coeficiente de temperatura de Vmp [V/°C] (escalares, arrays o Series).

    Las fichas rara vez lo traen. Como Pmp = Vmp·Imp, γ_Pmp ≈ β_Vmp/Vmp + α_Isc/Isc,
    así que β_Vmp ≈ Vmp·(γ_Pmp/100 − α_Isc/Isc). En paneles de silicio es MÁS negativo
    que β_Voc (p. ej. −0,50 vs −0,32 %/°C): usar β_Voc para Vmp subestima la caída de
    Vmp en caliente (string demasiado corto para el piso MPPT) y la subida en frío.
    Se toma el más negativo entre la estimación y β_Voc (conservador en ambos sentidos);
    si faltan datos (NaN) se usa β_Voc."""
    estimado = v_mp_ref * (gamma_pmp_pct / 100.0 - alpha_sc / i_sc_ref)
    return np.fmin(estimado, beta_oc)


def _map_cec_technology(value: str) -> CellTechnology:
    text = (value or "").lower()
    if "mono" in text:
        return CellTechnology.MONO_C_SI
    if "multi" in text or "poly" in text:
        return CellTechnology.POLY_C_SI
    if "cdte" in text:
        return CellTechnology.THIN_FILM_CDTE
    if "cigs" in text:
        return CellTechnology.THIN_FILM_CIGS
    return CellTechnology.OTHER
