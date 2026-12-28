"""Perfil de carga horario a partir del consumo mensual, y balance de
energía entre producción solar y consumo (autoconsumo, excedente, compra).

Sin un medidor inteligente no se conoce la curva de carga real, así que el
consumo mensual se reparte dentro del día con una forma típica. El resultado
de autoconsumo es por lo tanto una estimación: depende de ese perfil."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

import pandas as pd

LOAD_SHAPES: dict[str, tuple[str, list[float]]] = {
    "residential": (
        "Residencial típico (picos de mañana y noche)",
        [0.45, 0.40, 0.38, 0.38, 0.40, 0.55, 0.85, 1.00, 0.80, 0.65, 0.60, 0.65,
         0.75, 0.70, 0.60, 0.60, 0.70, 0.90, 1.30, 1.60, 1.70, 1.50, 1.10, 0.70],
    ),
    "residential_home_office": (
        "Residencial con presencia diurna (home office / jubilados)",
        [0.45, 0.40, 0.38, 0.38, 0.40, 0.55, 0.85, 1.00, 1.00, 1.00, 1.00, 1.10,
         1.20, 1.10, 1.00, 1.00, 1.00, 1.10, 1.30, 1.50, 1.50, 1.30, 1.00, 0.70],
    ),
    "commercial_daytime": (
        "Comercial / oficina diurno",
        [0.30, 0.30, 0.30, 0.30, 0.30, 0.40, 0.70, 1.20, 1.60, 1.70, 1.70, 1.70,
         1.60, 1.70, 1.70, 1.70, 1.60, 1.30, 0.90, 0.60, 0.45, 0.35, 0.30, 0.30],
    ),
    "flat": ("Plano (24 h, p. ej. industria continua)", [1.0] * 24),
}
DEFAULT_LOAD_SHAPE = "residential"


def build_load_series(
    monthly_kwh: Sequence[float],
    index: pd.DatetimeIndex,
    timezone: str,
    shape: str = DEFAULT_LOAD_SHAPE,
    profile_12x24: Sequence[Sequence[float]] | None = None,
) -> pd.Series:
    """Consumo [kWh] por intervalo de `index`. Cada mes reparte su total
    entre sus intervalos con los pesos de la forma diaria elegida (hora
    local del sitio, no UTC). Si se pasa `profile_12x24` (curva medida), los
    pesos salen de la fila del mes en vez de la forma genérica. La suma
    anual es `sum(monthly_kwh)`."""
    if len(monthly_kwh) != 12:
        raise ValueError("monthly_kwh debe tener 12 valores")
    if shape not in LOAD_SHAPES:
        raise ValueError(f"Perfil de carga desconocido: {shape}")

    local = index.tz_localize("UTC") if index.tz is None else index
    local = local.tz_convert(timezone)
    weights_by_hour = LOAD_SHAPES[shape][1]
    if profile_12x24 is not None:
        if len(profile_12x24) != 12 or any(len(row) != 24 for row in profile_12x24):
            raise ValueError("profile_12x24 debe ser de 12 filas x 24 columnas")
        rows = [list(r) if sum(r) > 0 else list(weights_by_hour) for r in profile_12x24]
        weights = pd.Series([rows[m - 1][h] for m, h in zip(local.month, local.hour, strict=True)], index=index, dtype=float)
    else:
        weights = pd.Series([weights_by_hour[h] for h in local.hour], index=index, dtype=float)
    months = pd.Series(local.month, index=index)

    month_weight_sum = weights.groupby(months).transform("sum")
    monthly = pd.Series([monthly_kwh[m - 1] for m in local.month], index=index, dtype=float)
    return (monthly * weights / month_weight_sum).fillna(0.0)


@dataclass
class EnergyBalance:
    production_kwh: float
    consumption_kwh: float
    self_consumed_kwh: float
    exported_kwh: float
    imported_kwh: float
    self_consumption_ratio: float
    """Fracción de lo producido que se consume en el sitio."""
    self_sufficiency_ratio: float
    """Fracción del consumo que cubre la generación solar."""
    monthly: pd.DataFrame
    """Índice 1-12, columnas: production, consumption, self_consumed, exported, imported [kWh]."""
    battery_discharged_kwh: float = 0.0
    """Energía que entregó la batería en el año (0 sin batería): da los ciclos equivalentes."""
    battery_losses_kwh: float = 0.0
    """Energía que se pierde al cargar y descargar la batería (0 sin batería). No se exporta."""


def compute_energy_balance(production_kwh: pd.Series, load_kwh: pd.Series, timezone: str) -> EnergyBalance:
    """Balance intervalo a intervalo: lo que se produce y se consume a la
    vez es autoconsumo, el resto de la producción se exporta y el resto del
    consumo se compra a la red. Ambas series deben compartir índice."""
    if not production_kwh.index.equals(load_kwh.index):
        raise ValueError("production_kwh y load_kwh deben tener el mismo índice")
    self_consumed = pd.concat([production_kwh, load_kwh], axis=1).min(axis=1)
    return balance_from_flows(production_kwh, load_kwh, self_consumed, timezone)


def balance_from_flows(
    production_kwh: pd.Series, load_kwh: pd.Series, self_consumed_kwh: pd.Series, timezone: str,
    exported_kwh: pd.Series | None = None,
) -> EnergyBalance:
    """Arma el `EnergyBalance` a partir de la energía consumida en sitio de
    cada intervalo (directa o vía batería). Lo no consumido de la producción
    se exporta (o se recorta, en un sistema aislado) y lo no cubierto del
    consumo se compra a la red (o queda sin servir, en un sistema aislado).
    Con batería hay que dar `exported_kwh`: parte de lo producido y no
    consumido se guarda o se pierde en ella, no sale a la red."""
    local = production_kwh.index.tz_localize("UTC") if production_kwh.index.tz is None else production_kwh.index
    months = local.tz_convert(timezone).month

    frame = pd.DataFrame(
        {
            "production": production_kwh,
            "consumption": load_kwh,
            "self_consumed": self_consumed_kwh,
            "exported": production_kwh - self_consumed_kwh if exported_kwh is None else exported_kwh,
            "imported": load_kwh - self_consumed_kwh,
        }
    )
    monthly = frame.groupby(months).sum().reindex(range(1, 13), fill_value=0.0)
    monthly.index.name = "month"

    production_total = float(frame["production"].sum())
    consumption_total = float(frame["consumption"].sum())
    self_total = float(frame["self_consumed"].sum())
    return EnergyBalance(
        production_kwh=production_total,
        consumption_kwh=consumption_total,
        self_consumed_kwh=self_total,
        exported_kwh=float(frame["exported"].sum()),
        imported_kwh=consumption_total - self_total,
        self_consumption_ratio=self_total / production_total if production_total > 0 else 0.0,
        self_sufficiency_ratio=self_total / consumption_total if consumption_total > 0 else 0.0,
        monthly=monthly,
    )
