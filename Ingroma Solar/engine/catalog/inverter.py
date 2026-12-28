"""Modelo de inversor (parámetros del modelo Sandia, formato CEC/SAM)."""

from __future__ import annotations

from enum import StrEnum

import pandas as pd
from pvlib.inverter import sandia
from pydantic import BaseModel, Field


class InverterType(StrEnum):
    STRING = "string"
    CENTRAL = "central"
    MICRO = "micro"
    HYBRID = "hybrid"

    @property
    def label(self) -> str:
        return INVERTER_TYPE_LABELS[self]


INVERTER_TYPE_LABELS = {
    InverterType.STRING: "String",
    InverterType.CENTRAL: "Central",
    InverterType.MICRO: "Microinversor",
    InverterType.HYBRID: "Híbrido",
}


class Inverter(BaseModel):
    """Inversor con los parámetros del modelo Sandia, suficientes para
    calcular la potencia AC de salida a partir de la tensión y potencia DC."""

    name: str
    manufacturer: str = ""
    inverter_type: InverterType = InverterType.STRING

    pac_max_w: float = Field(gt=0, description="Potencia AC nominal (Paco)")
    pdc0_w: float = Field(gt=0, description="Potencia DC de referencia (Pdco)")
    vdc0_v: float = Field(gt=0, description="Tensión DC de referencia (Vdco)")
    pso_w: float = Field(ge=0, description="Potencia de arranque (Pso)")
    c0: float
    c1: float
    c2: float
    c3: float
    pnt_w: float = Field(ge=0, description="Consumo standby/nocturno (Pnt)")

    vdc_max_v: float = Field(gt=0)
    idc_max_a: float = Field(gt=0, description="Corriente DC máxima de entrada, total del inversor")
    mppt_low_v: float = Field(gt=0)
    mppt_high_v: float = Field(gt=0)
    vac_nominal_v: float = Field(gt=0)

    n_mppt: int = Field(default=1, ge=1, description="Cantidad de entradas MPPT independientes")
    mppt_max_current_a: float | None = Field(
        default=None, gt=0, description="Corriente máxima de entrada por MPPT (ficha); sin dato = total / MPPT")
    mppt_max_isc_a: float | None = Field(
        default=None, gt=0, description="Corriente de cortocircuito máxima por MPPT (ficha)")

    @property
    def mppt_current_limit_a(self) -> float:
        """Corriente con la que se limita la Isc de los strings de UNA entrada
        MPPT: la de cortocircuito por MPPT de la ficha si está; si no, la de
        entrada por MPPT; si tampoco, la total repartida entre los MPPT (la
        base CEC solo trae la total, y para ella `n_mppt` = 1)."""
        if self.mppt_max_isc_a is not None:
            return self.mppt_max_isc_a
        if self.mppt_max_current_a is not None:
            return self.mppt_max_current_a
        return self.idc_max_a / self.n_mppt

    @property
    def nominal_efficiency_pct(self) -> float:
        """Eficiencia a potencia nominal (Paco / Pdco) [%]."""
        return self.pac_max_w / self.pdc0_w * 100.0

    def ac_power(self, v_dc, p_dc):
        """Potencia AC de salida [W] para una tensión y potencia DC de
        entrada. Acepta tanto valores escalares como series/arrays (se
        devuelve el mismo tipo que reciba, vectorizado por pvlib)."""
        params = pd.Series(
            {
                "Paco": self.pac_max_w,
                "Pdco": self.pdc0_w,
                "Vdco": self.vdc0_v,
                "Pso": self.pso_w,
                "C0": self.c0,
                "C1": self.c1,
                "C2": self.c2,
                "C3": self.c3,
                "Pnt": self.pnt_w,
            }
        )
        return sandia(v_dc, p_dc, params)

    @classmethod
    def from_cec_series(cls, name: str, row: pd.Series) -> Inverter:
        """Construye un `Inverter` a partir de una fila de la base CEC de
        pvlib (`pvlib.pvsystem.retrieve_sam('CECInverter')`)."""
        cec_type = str(row.get("CEC_Type", "") or "")
        return cls(
            name=name,
            inverter_type=InverterType.CENTRAL if "Utility" in cec_type else InverterType.STRING,
            pac_max_w=float(row["Paco"]),
            pdc0_w=float(row["Pdco"]),
            vdc0_v=float(row["Vdco"]),
            pso_w=float(row["Pso"]),
            c0=float(row["C0"]),
            c1=float(row["C1"]),
            c2=float(row["C2"]),
            c3=float(row["C3"]),
            pnt_w=float(row["Pnt"]),
            vdc_max_v=float(row["Vdcmax"]),
            idc_max_a=float(row["Idcmax"]),
            mppt_low_v=float(row["Mppt_low"]),
            mppt_high_v=float(row["Mppt_high"]),
            vac_nominal_v=float(row["Vac"]),
        )
