"""Paquete normativo de Argentina.

Cubre reglas generales frecuentes de AEA 90364 (instalaciones eléctricas
de baja tensión) y el techo nacional de potencia de la Ley 27.424 de
generación distribuida. Las cargas de viento y nieve no se verifican: la app
se usa solo para el diseño eléctrico.

Esto NO reemplaza la verificación contra el ente regulador y la
distribuidora de cada provincia/municipio: los regímenes de generación
distribuida y sus límites de potencia varían localmente, y las reglas
eléctricas aquí son las de aplicación más general, no una transcripción
completa de la norma AEA. Se documenta cada regla con su fundamento para
que un profesional matriculado pueda auditarla."""

from __future__ import annotations

from engine.catalog.cabling import ProtectionType
from engine.electrical.grounding import required_grounding_conductor_mm2
from engine.electrical.protections import (
    CONTINUOUS_DUTY_FACTOR,
    requires_string_overcurrent_protection,
    size_dc_string_fuse_a,
    string_fuse_conflict_message,
    string_fuse_exceeds_module_rating,
)
from engine.formatting import num, num_trim
from engine.models.enums import CountryCode
from engine.regulations.base import ComplianceIssue, RegulationPackage, register
from engine.regulations.design_context import DesignContext
from engine.sizing.string_config import DEFAULT_MAX_CELL_TEMP_C, DEFAULT_MIN_CELL_TEMP_C

SIMPLIFIED_REGIME_MAX_KWP = 300.0
"""Umbral de potencia instalada que se usa como REFERENCIA del régimen simplificado de
generación distribuida (Ley 27.424 y su reglamentación). Los topes y escalones de trámite
cambian por decreto/resolución y cada provincia puede fijar los propios: el valor vigente
hay que confirmarlo con el ente regulador y la distribuidora antes de tramitar."""

RECOMMENDED_SURGE_PROTECTION_MIN_KWP = 10.0
"""A partir de este tamaño de arreglo se recomienda protección contra
sobretensiones (DPS) como buena práctica general."""


class ArgentinaRegulationPackage(RegulationPackage):
    country = CountryCode.ARGENTINA

    def check_compliance(self, context: DesignContext) -> list[ComplianceIssue]:
        issues: list[ComplianceIssue] = []
        issues += self._check_string_electrical_limits(context)
        issues += self._check_grounding(context)
        issues += self._check_voltage_drop(context)
        issues += self._check_protections_not_specified(context)
        issues += self._check_dc_string_protection(context)
        issues += self._check_string_fuse_vs_module(context)
        issues += self._check_disconnect_switch(context)
        issues += self._check_surge_protection(context)
        issues += self._check_distributed_generation_threshold(context)
        return issues

    def _check_grounding(self, context: DesignContext) -> list[ComplianceIssue]:
        if context.dc_cable is None or context.grounding_cable is None:
            return []
        required = required_grounding_conductor_mm2(context.dc_cable.cross_section_mm2)
        if context.grounding_cable.cross_section_mm2 < required:
            return [
                ComplianceIssue(
                    code="ar_grounding_undersized",
                    message=(
                        f"El conductor de puesta a tierra ({num_trim(context.grounding_cable.cross_section_mm2)} "
                        f"mm²) es menor al mínimo requerido ({num_trim(required)} mm²) para un conductor de fase "
                        f"de {num_trim(context.dc_cable.cross_section_mm2)} mm² (regla simplificada IEC 60364-5-54)"
                    ),
                    severity="error",
                )
            ]
        return []

    def _check_voltage_drop(self, context: DesignContext) -> list[ComplianceIssue]:
        """Caída de tensión de cada circuito contra el límite elegido en el diseño eléctrico
        (AEA 90364-5-52 recomienda no superar ~3 % entre el origen y el consumo; el límite
        por tramo lo fija el proyectista). Con la sección dimensionada por caída no debería
        saltar; sí lo hace cuando ni la mayor sección normalizada alcanza (tendido muy largo)."""
        design = context.electrical
        if design is None:
            return []
        issues: list[ComplianceIssue] = []
        for tramo, limit, pick in (
            ("DC", design.inputs.dc_max_drop_pct, lambda g: g.dc_cable),
            ("AC", design.inputs.ac_max_drop_pct, lambda g: g.ac_cable),
        ):
            for group in design.groups:
                cable = pick(group)
                if cable.voltage_drop_pct > limit + 1e-9:
                    where = f" ({group.title})" if len(design.groups) > 1 else ""
                    issues.append(ComplianceIssue(
                        code="ar_voltage_drop_exceeds_limit",
                        message=(
                            f"Caída de tensión {tramo}{where}: {num(cable.voltage_drop_pct, 2)} % con "
                            f"{num_trim(cable.section_mm2)} mm² y {num_trim(cable.length_m)} m, supera el límite elegido "
                            f"({num_trim(limit)} %): acortá el tendido, subí la tensión del circuito (más paneles "
                            "por string) o aceptá un límite mayor"
                        ),
                        severity="warning",
                    ))
        return issues

    def _check_string_electrical_limits(self, context: DesignContext) -> list[ComplianceIssue]:
        """AEA 90364-7-712: los equipos del lado DC deben soportar la tensión de
        circuito abierto máxima del generador (Voc a la temperatura mínima) y la
        corriente de cortocircuito; además el string debe operar dentro del
        rango MPPT del inversor en todo el rango de temperaturas."""
        panel, inverter = context.panel, context.inverter
        if panel is None or inverter is None:
            return []
        t_min = DEFAULT_MIN_CELL_TEMP_C if context.min_cell_temp_c is None else context.min_cell_temp_c
        t_max = DEFAULT_MAX_CELL_TEMP_C if context.max_cell_temp_c is None else context.max_cell_temp_c
        voc_cold = panel.v_oc_ref + panel.beta_oc * (t_min - 25.0)
        vmp_cold = panel.v_mp_ref + panel.beta_vmp * (t_min - 25.0)
        vmp_hot = panel.v_mp_ref + panel.beta_vmp * (t_max - 25.0)
        issues: list[ComplianceIssue] = []
        seen: set[tuple[int, int, int]] = set()
        for cfg in context.all_string_configurations():
            key = (cfg.panels_per_string, cfg.strings_per_inverter, cfg.mppt_inputs)
            if key in seen:
                continue
            seen.add(key)
            n = cfg.panels_per_string
            label = f"{n} paneles por string" + (f" ({cfg.mppt_label})" if cfg.strings_per_inverter > 1 else "")
            if voc_cold * n > inverter.vdc_max_v:
                issues.append(ComplianceIssue(
                    code="ar_string_overvoltage",
                    message=(
                        f"{label}: Voc a {num(t_min)} °C = {num(voc_cold * n)} V supera la tensión DC máxima del "
                        f"inversor ({num(inverter.vdc_max_v)} V) (AEA 90364-7-712): acortá el string"
                    ),
                    severity="error",
                ))
            module_v = panel.design_max_system_voltage_v
            if voc_cold * n > module_v:
                origen = (
                    "supuesta: la ficha no trae el dato; si el panel es de 1500 V, cargalo así en el Catálogo"
                    if panel.max_system_voltage_assumed else "de la ficha"
                )
                issues.append(ComplianceIssue(
                    code="ar_string_exceeds_module_voltage",
                    message=(
                        f"{label}: Voc a {num(t_min)} °C = {num(voc_cold * n)} V supera la tensión máxima del sistema "
                        f"del panel ({num(module_v)} V, {origen}) (AEA 90364-7-712 / IEC 61730): acortá el string"
                    ),
                    severity="error",
                ))
            if vmp_hot * n < inverter.mppt_low_v:
                issues.append(ComplianceIssue(
                    code="ar_string_below_mppt",
                    message=(
                        f"{label}: Vmp a {num(t_max)} °C = {num(vmp_hot * n)} V queda por debajo del rango MPPT "
                        f"({num(inverter.mppt_low_v)} V): el inversor pierde el punto de máxima potencia en verano"
                    ),
                    severity="warning",
                ))
            if vmp_cold * n > inverter.mppt_high_v:
                issues.append(ComplianceIssue(
                    code="ar_string_above_mppt",
                    message=(
                        f"{label}: Vmp a {num(t_min)} °C = {num(vmp_cold * n)} V supera el rango MPPT "
                        f"({num(inverter.mppt_high_v)} V): el inversor recorta en días fríos"
                    ),
                    severity="warning",
                ))
            isc_max = panel.i_sc_ref * CONTINUOUS_DUTY_FACTOR * cfg.max_strings_per_mppt
            if isc_max > inverter.mppt_current_limit_a:
                issues.append(ComplianceIssue(
                    code="ar_dc_current_exceeds_inverter",
                    message=(
                        f"{label}: corriente de cortocircuito de diseño por MPPT {num(isc_max, 1)} A "
                        f"(1,25 × Isc × {cfg.max_strings_per_mppt} strings) supera la corriente por MPPT del "
                        f"inversor ({num(inverter.mppt_current_limit_a, 1)} A): "
                        "verificá la corriente de cortocircuito admisible en la ficha del inversor"
                    ),
                    severity="warning",
                ))
        return issues

    def _check_protections_not_specified(self, context: DesignContext) -> list[ComplianceIssue]:
        """Si el diseño todavía no tiene lista de protecciones (`protections_specified=False`,
        porque los cables no se pudieron dimensionar) no se puede verificar fusible de string,
        seccionador ni DPS: es una sola advertencia, que recuerda qué corresponde."""
        if context.protections_specified:
            return []
        parallel = max((cfg.max_strings_per_mppt for cfg in context.all_string_configurations()), default=0)
        partes = ["seccionador DC/AC accesible entre el generador y la instalación (AEA 90364-7-712)"]
        if requires_string_overcurrent_protection(parallel):
            partes.insert(0, f"fusible por string ({parallel} strings en paralelo por MPPT)")
        if context.array_kwp >= RECOMMENDED_SURGE_PROTECTION_MIN_KWP:
            partes.append(f"DPS (arreglo de {num(context.array_kwp, 1)} kWp)")
        return [ComplianceIssue(
            code="ar_protections_not_specified",
            message=(
                "No se cargó la lista de protecciones: no se pudo verificar. Para este diseño "
                "corresponde prever " + "; ".join(partes) + "."
            ),
            severity="warning",
        )]

    def _check_dc_string_protection(self, context: DesignContext) -> list[ComplianceIssue]:
        if not context.protections_specified:
            return []          # lo cubre `_check_protections_not_specified`
        parallel = max((cfg.max_strings_per_mppt for cfg in context.all_string_configurations()), default=0)
        if not requires_string_overcurrent_protection(parallel):
            return []
        has_fuse = any(p.protection_type == ProtectionType.FUSE for p in context.protections)
        if not has_fuse:
            return [
                ComplianceIssue(
                    code="ar_missing_string_fuse",
                    message=(
                        f"Con {parallel} strings en paralelo por "
                        "MPPT se requiere fusible de protección por string y no se encontró ninguno "
                        "en la lista de protecciones"
                    ),
                    severity="error",
                )
            ]
        return []

    def _check_string_fuse_vs_module(self, context: DesignContext) -> list[ComplianceIssue]:
        """IEC 60364-7-712: el fusible de string no puede superar el fusible serie
        máximo de la ficha del panel. Se verifican los fusibles de la lista de
        protecciones si la hay; si no, el que corresponde por cálculo (1,56 × Isc)."""
        panel = context.panel
        if panel is None or panel.max_series_fuse_a is None:
            return []
        parallel = max((cfg.max_strings_per_mppt for cfg in context.all_string_configurations()), default=0)
        if not requires_string_overcurrent_protection(parallel):
            return []
        if context.protections_specified and context.protections:
            fuses = [p.rated_current_a for p in context.protections
                     if p.protection_type == ProtectionType.FUSE and p.rated_current_a is not None]
        else:
            fuses = [size_dc_string_fuse_a(panel.i_sc_ref)]
        worst = max(fuses, default=None)
        if not string_fuse_exceeds_module_rating(worst, panel.max_series_fuse_a):
            return []
        return [ComplianceIssue(
            code="ar_string_fuse_exceeds_module_rating",
            message=string_fuse_conflict_message(panel.i_sc_ref, worst, panel.max_series_fuse_a),
            severity="error",
        )]

    def _check_disconnect_switch(self, context: DesignContext) -> list[ComplianceIssue]:
        if not context.protections_specified or not context.protections:
            return []          # sin lista: lo cubre `_check_protections_not_specified`
        has_disconnect = any(
            p.protection_type == ProtectionType.DISCONNECT_SWITCH for p in context.protections
        )
        if not has_disconnect:
            return [
                ComplianceIssue(
                    code="ar_missing_disconnect_switch",
                    message=(
                        "AEA 90364-7-712 exige un medio de seccionamiento accesible entre el "
                        "generador FV y la instalación; no se encontró un seccionador en la lista "
                        "de protecciones"
                    ),
                    severity="error",
                )
            ]
        return []

    def _check_surge_protection(self, context: DesignContext) -> list[ComplianceIssue]:
        if (context.array_kwp < RECOMMENDED_SURGE_PROTECTION_MIN_KWP or not context.protections_specified
                or not context.protections):
            return []
        has_spd = any(
            p.protection_type == ProtectionType.SURGE_PROTECTOR for p in context.protections
        )
        if not has_spd:
            return [
                ComplianceIssue(
                    code="ar_missing_surge_protection",
                    message=(
                        f"Se recomienda protección contra sobretensiones (DPS) para arreglos de "
                        f"{num(context.array_kwp, 1)} kWp o mayores"
                    ),
                    severity="warning",
                )
            ]
        return []

    def _check_distributed_generation_threshold(self, context: DesignContext) -> list[ComplianceIssue]:
        if context.array_kwp <= SIMPLIFIED_REGIME_MAX_KWP:
            return []
        return [
            ComplianceIssue(
                code="ar_exceeds_simplified_regime",
                message=(
                    f"La potencia instalada ({num(context.array_kwp, 1)} kWp) supera el umbral de referencia de "
                    f"{num(SIMPLIFIED_REGIME_MAX_KWP)} kWp del régimen simplificado de generación distribuida "
                    "(Ley 27.424): probablemente se requiera el procedimiento general y habilitaciones "
                    "adicionales. Confirmá el tope vigente con el ente regulador provincial y la distribuidora"
                ),
                severity="warning",
            )
        ]


register(ArgentinaRegulationPackage())
