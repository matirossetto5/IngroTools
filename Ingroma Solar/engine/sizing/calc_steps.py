"""El dimensionamiento explicado: cada paso con su fórmula, los valores
reemplazados y el resultado, y la lista de métodos de cálculo usados en todo
el diseño. Lo muestran la pestaña Diseño y la memoria técnica.

No calcula nada nuevo: rehace las cuentas de `engine.sizing` con los mismos
datos (panel, inversor, temperaturas de diseño y criterio guardados en el
`SystemSizing`) para que lo que se lee coincida con lo que se usó."""

from __future__ import annotations

import math
from dataclasses import dataclass

from engine.catalog.battery import Battery
from engine.catalog.inverter import Inverter
from engine.catalog.panel import PVModule
from engine.climate.plane_of_array import (
    DEFAULT_SKY_MODEL,
    SKY_MODEL_DESCRIPTIONS,
    SKY_MODEL_LABELS,
)
from engine.formatting import num
from engine.models.enums import InstallationType
from engine.sizing.string_config import (
    compute_string_limits,
    max_panels_per_inverter,
    string_voltage_limit,
)
from engine.sizing.system import (
    CRITERION_COVERAGE,
    CRITERION_KWP,
    CRITERION_LABELS,
    CRITERION_WORST_MONTH,
    SystemSizing,
)


@dataclass(frozen=True)
class CalcStep:
    """Un paso del cálculo: qué se calcula, con qué fórmula, con qué números y qué da."""

    title: str
    formula: str
    substitution: str
    result: str
    note: str = ""


@dataclass(frozen=True)
class CalcMethod:
    """Un aspecto del cálculo y el método o criterio con que se resolvió."""

    aspect: str
    method: str
    detail: str = ""


def _v(value: float) -> str:
    return f"{num(value, 1)} V"


def sizing_calculation_steps(
    sizing: SystemSizing,
    panel: PVModule,
    inverter: Inverter,
    annual_consumption_kwh: float = 0.0,
    target_coverage: float = 0.0,
    battery: Battery | None = None,
    autonomy_hours: float | None = None,
    autonomy_days: float | None = None,
) -> list[CalcStep]:
    """Los pasos del dimensionamiento de `sizing`, en el orden en que se hacen."""
    steps: list[CalcStep] = []
    t_min, t_max = sizing.min_cell_temp_c, sizing.max_cell_temp_c
    p_stc = panel.stc_power_w

    # 1. Producción específica
    pr = sizing.performance_ratio
    yield_ = sizing.specific_yield_kwh_per_kwp
    orientation = (
        "óptima del sitio" if sizing.optimal_orientation else "indicada por el usuario"
    )
    if sizing.is_tracker:
        steps.append(CalcStep(
            "Producción específica del sitio",
            "Ye = Σ H_plano · PR (el plano sigue al sol)",
            f"seguidor; PR = {num(pr, 2)}",
            f"{num(yield_)} kWh/kWp/año",
            sizing.orientation_label,
        ))
    else:
        h_poa = yield_ / pr if pr > 0 else 0.0
        steps.append(CalcStep(
            "Producción específica del sitio",
            "Ye = H_plano · PR",
            f"{num(h_poa)} kWh/m²·año (irradiación sobre el plano a {num(sizing.tilt_deg, 0)}° / "
            f"{num(sizing.azimuth_deg, 0)}°, orientación {orientation}) × {num(pr, 2)}",
            f"{num(yield_)} kWh/kWp/año",
            "PR fijo para estimar; la simulación horaria lo calcula con las pérdidas reales.",
        ))

    # 2. Potencia necesaria
    criterion = sizing.sizing_criterion or CRITERION_COVERAGE
    if criterion == CRITERION_COVERAGE:
        steps.append(CalcStep(
            "Potencia necesaria",
            "P = E_consumo · cobertura / Ye",
            f"{num(annual_consumption_kwh)} kWh × {num(target_coverage * 100, 0)} % / {num(yield_)} kWh/kWp",
            f"{num(sizing.target_kwp, 2)} kWp",
            CRITERION_LABELS[criterion],
        ))
    elif criterion == CRITERION_KWP:
        steps.append(CalcStep(
            "Potencia necesaria", "P = potencia objetivo indicada", "—", f"{num(sizing.target_kwp, 2)} kWp",
            CRITERION_LABELS[criterion],
        ))
    else:
        daily = annual_consumption_kwh / 365 if annual_consumption_kwh else 0.0
        worst = sizing.worst_month_yield_kwh_per_kwp_day
        margin = sizing.target_kwp * worst / daily if daily > 0 and worst > 0 else 1.1
        steps.append(CalcStep(
            "Potencia necesaria",
            "P = E_diaria · margen / Ye_mes_peor",
            f"{num(daily, 2)} kWh/día × {num(margin, 2)} / {num(worst, 2)} kWh/kWp/día",
            f"{num(sizing.target_kwp, 2)} kWp",
            CRITERION_LABELS[criterion],
        ))
    n_target = max(1, round(sizing.target_kwp * 1000 / p_stc)) if sizing.target_kwp else sizing.n_panels
    rounding = "⌈ ⌉ (aislado: hacia arriba)" if criterion == CRITERION_WORST_MONTH else "redondeado"
    if criterion == CRITERION_WORST_MONTH:
        n_target = max(1, math.ceil(sizing.target_kwp * 1000 / p_stc))
    steps.append(CalcStep(
        "Paneles buscados",
        "N = P / P_panel",
        f"{num(sizing.target_kwp * 1000, 0)} W / {num(p_stc, 0)} W ({rounding})",
        f"{n_target} paneles",
    ))

    # 3. Ventana de tensiones del string
    try:
        limits = compute_string_limits(panel, inverter, t_min, t_max)
    except ValueError:
        limits = None
    voc_cold = panel.v_oc_ref + panel.beta_oc * (t_min - 25.0)
    vmp_hot = panel.v_mp_ref + panel.beta_vmp * (t_max - 25.0)
    vmp_cold = panel.v_mp_ref + panel.beta_vmp * (t_min - 25.0)
    steps.append(CalcStep(
        "Voc del panel en frío",
        "Voc(Tmín) = Voc_STC + β_Voc · (Tmín − 25 °C)",
        f"{_v(panel.v_oc_ref)} + ({num(panel.beta_oc, 3)} V/°C) × ({num(t_min, 0)} − 25)",
        _v(voc_cold),
        f"Tmín = {num(t_min, 0)} °C",
    ))
    steps.append(CalcStep(
        "Vmp del panel en caliente",
        "Vmp(Tmáx) = Vmp_STC + β_Vmp · (Tmáx − 25 °C)",
        f"{_v(panel.v_mp_ref)} + ({num(panel.beta_vmp, 3)} V/°C) × ({num(t_max, 0)} − 25)",
        _v(vmp_hot),
        f"Tmáx = {num(t_max, 0)} °C",
    ))
    steps.append(CalcStep(
        "Vmp del panel en frío",
        "Vmp(Tmín) = Vmp_STC + β_Vmp · (Tmín − 25 °C)",
        f"{_v(panel.v_mp_ref)} + ({num(panel.beta_vmp, 3)} V/°C) × ({num(t_min, 0)} − 25)",
        _v(vmp_cold),
    ))
    if limits is not None:
        steps.append(CalcStep(
            "Largo mínimo del string",
            "n_mín = ⌈ V_MPPT,mín / Vmp(Tmáx) ⌉",
            f"⌈ {_v(inverter.mppt_low_v)} / {_v(vmp_hot)} ⌉",
            f"{limits.min_panels_per_string} paneles",
            "En caliente la tensión del string tiene que alcanzar el piso del rango MPPT.",
        ))
        v_limit, limit_text = string_voltage_limit(panel, inverter)
        steps.append(CalcStep(
            "Largo máximo del string",
            "n_máx = mín( ⌊ V_máx / Voc(Tmín) ⌋ ; ⌊ V_MPPT,máx / Vmp(Tmín) ⌋ )",
            f"mín( ⌊ {_v(v_limit)} / {_v(voc_cold)} ⌋ ; ⌊ {_v(inverter.mppt_high_v)} / {_v(vmp_cold)} ⌋ )",
            f"{limits.max_panels_per_string} paneles",
            f"V_máx = {limit_text}.",
        ))
        steps.append(CalcStep(
            "Strings en paralelo por entrada MPPT",
            "s_máx = ⌊ I_MPPT,máx / Isc ⌋",
            f"⌊ {num(inverter.mppt_current_limit_a, 1)} A / {num(panel.i_sc_ref, 2)} A ⌋",
            f"{limits.max_strings_per_mppt} por MPPT × {limits.n_mppt} MPPT = "
            f"{limits.max_strings_per_inverter} por inversor",
        ))
        by_strings = limits.max_panels_per_string * limits.max_strings_per_inverter
        by_power = math.floor(inverter.pac_max_w * sizing.max_dc_ac_ratio / p_stc)
        per_inv = max_panels_per_inverter(panel, inverter, limits, sizing.max_dc_ac_ratio)
        steps.append(CalcStep(
            "Paneles que admite un inversor",
            "N_inv = mín( n_máx · s_máx ; ⌊ P_AC · DC/AC_máx / P_panel ⌋ )",
            f"mín( {limits.max_panels_per_string} × {limits.max_strings_per_inverter} ; "
            f"⌊ {num(inverter.pac_max_w, 0)} W × {num(sizing.max_dc_ac_ratio, 2)} / {num(p_stc, 0)} W ⌋ ) "
            f"= mín( {by_strings} ; {by_power} )",
            f"{per_inv} paneles",
        ))
        steps.append(CalcStep(
            "Cantidad de inversores",
            "N_inversores = ⌈ N / N_inv ⌉",
            f"⌈ {n_target} / {per_inv} ⌉",
            f"{sizing.n_inverters} × {inverter.name}",
        ))

    # 4. Configuración elegida y verificaciones
    for group in sizing.inverter_groups:
        cfg = group.string_configuration
        prefix = f"{group.count} × " if len(sizing.inverter_groups) > 1 or group.count > 1 else ""
        steps.append(CalcStep(
            "Configuración de strings elegida",
            "strings iguales; la que menos paneles agrega y, a igualdad, la de menos strings",
            f"{prefix}inversor con {cfg.strings_per_inverter} × {cfg.panels_per_string} paneles ({cfg.mppt_label})",
            f"{cfg.n_panels} paneles por inversor",
        ))
    cfg = sizing.string_configuration
    v_limit, _ = string_voltage_limit(panel, inverter)
    voc_string = cfg.panels_per_string * voc_cold
    steps.append(CalcStep(
        "Verificación: Voc del string en frío",
        "n · Voc(Tmín) ≤ V_máx",
        f"{cfg.panels_per_string} × {_v(voc_cold)} = {_v(voc_string)} ≤ {_v(v_limit)}",
        "cumple" if voc_string <= v_limit + 1e-6 else "NO CUMPLE",
    ))
    vmp_string_hot = cfg.panels_per_string * vmp_hot
    steps.append(CalcStep(
        "Verificación: Vmp del string en caliente",
        "n · Vmp(Tmáx) ≥ V_MPPT,mín",
        f"{cfg.panels_per_string} × {_v(vmp_hot)} = {_v(vmp_string_hot)} ≥ {_v(inverter.mppt_low_v)}",
        "cumple" if vmp_string_hot >= inverter.mppt_low_v - 1e-6 else "NO CUMPLE",
    ))
    i_mppt = cfg.max_strings_per_mppt * panel.i_sc_ref
    steps.append(CalcStep(
        "Verificación: corriente por entrada MPPT",
        "s · Isc ≤ I_MPPT,máx",
        f"{cfg.max_strings_per_mppt} × {num(panel.i_sc_ref, 2)} A = {num(i_mppt, 2)} A ≤ "
        f"{num(inverter.mppt_current_limit_a, 1)} A",
        "cumple" if i_mppt <= inverter.mppt_current_limit_a + 1e-6 else "NO CUMPLE",
    ))
    ac_kw = sizing.n_inverters * inverter.pac_max_w / 1000
    ratio = sizing.array_kwp / ac_kw if ac_kw > 0 else 0.0
    steps.append(CalcStep(
        "Relación DC/AC",
        "DC/AC = P_arreglo / P_AC",
        f"{num(sizing.array_kwp, 2)} kWp / {num(ac_kw, 2)} kW",
        num(ratio, 2),
        f"máximo pedido {num(sizing.max_dc_ac_ratio, 2)}",
    ))

    # 5. Resultado energético
    steps.append(CalcStep(
        "Potencia instalada",
        "P = N_paneles · P_panel",
        f"{sizing.n_panels} × {num(p_stc, 0)} W",
        f"{num(sizing.array_kwp, 2)} kWp",
    ))
    steps.append(CalcStep(
        "Producción anual estimada",
        "E = P · Ye",
        f"{num(sizing.array_kwp, 2)} kWp × {num(yield_)} kWh/kWp",
        f"{num(sizing.estimated_annual_production_kwh)} kWh/año",
    ))
    if annual_consumption_kwh > 0:
        steps.append(CalcStep(
            "Cobertura del consumo",
            "c = mín(1 ; E / E_consumo)",
            f"{num(sizing.estimated_annual_production_kwh)} / {num(annual_consumption_kwh)} kWh",
            f"{num(sizing.estimated_coverage_ratio * 100, 0)} %",
        ))

    # 6. Baterías
    if sizing.n_batteries and battery is not None and annual_consumption_kwh > 0:
        daily = annual_consumption_kwh / 365
        if sizing.installation_type == InstallationType.OFF_GRID and autonomy_days:
            need = daily * autonomy_days
            formula, subst = "E = E_diaria · días", f"{num(daily, 2)} kWh × {num(autonomy_days, 1)} días"
        elif autonomy_hours:
            need = daily * autonomy_hours / 24
            formula, subst = "E = E_diaria · horas / 24", f"{num(daily, 2)} kWh × {num(autonomy_hours, 0)} h / 24"
        else:
            need = None
        if need is not None:
            steps.append(CalcStep("Energía que tiene que entregar el banco", formula, subst, f"{num(need, 2)} kWh"))
            steps.append(CalcStep(
                "Energía que entrega una batería",
                "E_bat = E_útil · √η (E_útil = capacidad · descarga máxima)",
                f"{num(battery.usable_capacity_kwh, 2)} kWh × √{num(battery.round_trip_efficiency, 2)}",
                f"{num(battery.deliverable_energy_kwh, 2)} kWh",
                "η: eficiencia de ida y vuelta; la mitad de la pérdida ocurre al descargar.",
            ))
            steps.append(CalcStep(
                "Cantidad de baterías",
                "N_bat = ⌈ E / E_bat ⌉",
                f"⌈ {num(need, 2)} / {num(battery.deliverable_energy_kwh, 2)} kWh ⌉",
                f"{sizing.n_batteries} × {battery.name} ({num(sizing.battery_bank_usable_kwh, 1)} kWh útiles)",
            ))
    return steps


def calculation_methods(
    sizing: SystemSizing | None = None,
    sky_model: str = DEFAULT_SKY_MODEL,
    thermal_label: str | None = None,
    weather_label: str | None = None,
    losses_manual: bool | None = None,
) -> list[CalcMethod]:
    """Los métodos y criterios de cálculo del diseño, para dejarlos a la vista."""
    methods: list[CalcMethod] = []
    if weather_label:
        methods.append(CalcMethod("Datos climáticos", weather_label, "Año meteorológico típico, paso horario."))
    methods.append(CalcMethod(
        "Posición del sol", "Algoritmo NREL SPA (pvlib)", "Elevación y azimut solar hora a hora."
    ))
    methods.append(CalcMethod(
        "Irradiancia sobre el plano (simulación)", SKY_MODEL_LABELS.get(sky_model, sky_model),
        SKY_MODEL_DESCRIPTIONS.get(sky_model, ""),
    ))
    if sizing is not None:
        methods.append(CalcMethod(
            "Irradiancia sobre el plano (dimensionamiento)", SKY_MODEL_LABELS[DEFAULT_SKY_MODEL],
            "Estimación rápida; la producción definitiva sale de la simulación.",
        ))
        criterion = sizing.sizing_criterion or CRITERION_COVERAGE
        methods.append(CalcMethod(
            "Criterio de dimensionamiento", CRITERION_LABELS[criterion],
            f"Producción específica estimada con PR = {num(sizing.performance_ratio, 2)}.",
        ))
        if sizing.is_tracker:
            orientation = sizing.orientation_label
        elif sizing.optimal_orientation:
            orientation = (
                "Óptima para el mes más desfavorable" if criterion == CRITERION_WORST_MONTH
                else "Óptima de máxima irradiación anual"
            )
        else:
            orientation = "Fija, indicada por el usuario"
        methods.append(CalcMethod(
            "Orientación", orientation, f"{num(sizing.tilt_deg, 0)}° / {num(sizing.azimuth_deg, 0)}°"
            if not sizing.is_tracker else "",
        ))
        methods.append(CalcMethod(
            "Temperaturas de diseño del string",
            f"Tmín {num(sizing.min_cell_temp_c, 0)} °C · Tmáx {num(sizing.max_cell_temp_c, 0)} °C",
            "Mínima del año típico menos 5 °C (nunca más templada que −10 °C); máxima del aire + 30 °C "
            "(nunca menos de 70 °C), salvo que se indique la mínima.",
        ))
        methods.append(CalcMethod(
            "Configuración de strings",
            "Ventana de tensiones Voc/Vmp corregidas por temperatura",
            "Strings iguales repartidos en las entradas MPPT; corriente por MPPT con Isc.",
        ))
    methods.append(CalcMethod(
        "Reflexión (IAM)", "ASHRAE, b₀ = 0,05", "Sobre la componente directa."
    ))
    methods.append(CalcMethod(
        "Temperatura de celda",
        "Balance térmico de PVsyst (Uc, Uv = 0)" + (f": {thermal_label}" if thermal_label else ""),
        "Tc = Ta + α · G · (1 − η) / Uc",
    ))
    methods.append(CalcMethod(
        "Potencia DC del módulo", "Modelo de un diodo CEC (pvlib)", "Curva I-V hora a hora."
    ))
    methods.append(CalcMethod(
        "Potencia AC del inversor", "Modelo Sandia (pvlib)", "Con recorte a la potencia AC nominal y consumo nocturno."
    ))
    if losses_manual is not None:
        methods.append(CalcMethod(
            "Pérdidas de cableado",
            "Valor manual" if losses_manual else "Caída de tensión de los cables calculados",
            "Suciedad, mismatch, LID, indisponibilidad y degradación como porcentajes.",
        ))
    return methods
