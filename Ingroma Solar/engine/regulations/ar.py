"""Paquete normativo de Argentina.

Cubre reglas generales frecuentes de AEA 90364 (instalaciones eléctricas
de baja tensión), el cálculo estructural de la Etapa 5 (CIRSOC) y el techo
nacional de potencia de la Ley 27.424 de generación distribuida.

Esto NO reemplaza la verificación contra el ente regulador y la
distribuidora de cada provincia/municipio: los regímenes de generación
distribuida y sus límites de potencia varían localmente, y las reglas
eléctricas aquí son las de aplicación más general, no una transcripción
completa de la norma AEA. Se documenta cada regla con su fundamento para
que un profesional matriculado pueda auditarla."""

from __future__ import annotations

from engine.catalog.cabling import ProtectionType
from engine.electrical.grounding import required_grounding_conductor_mm2
from engine.electrical.protections import requires_string_overcurrent_protection
from engine.models.enums import CountryCode
from engine.regulations.base import ComplianceIssue, RegulationPackage, register
from engine.regulations.design_context import DesignContext

SIMPLIFIED_REGIME_MAX_KWP = 300.0
"""Techo de potencia instalada para el régimen simplificado de generación
distribuida a nivel nacional (Ley 27.424). Cada provincia puede fijar
límites propios más restrictivos; validar contra el ente regulador local."""

RECOMMENDED_SURGE_PROTECTION_MIN_KWP = 10.0
"""A partir de este tamaño de arreglo se recomienda protección contra
sobretensiones (DPS) como buena práctica general."""


class ArgentinaRegulationPackage(RegulationPackage):
    country = CountryCode.ARGENTINA

    def check_compliance(self, context: DesignContext) -> list[ComplianceIssue]:
        issues: list[ComplianceIssue] = []
        issues += self._check_grounding(context)
        issues += self._check_dc_string_protection(context)
        issues += self._check_disconnect_switch(context)
        issues += self._check_surge_protection(context)
        issues += self._check_structural_loads(context)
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
                        f"El conductor de puesta a tierra ({context.grounding_cable.cross_section_mm2} "
                        f"mm2) es menor al mínimo requerido ({required} mm2) para un conductor de fase "
                        f"de {context.dc_cable.cross_section_mm2} mm2 (regla simplificada IEC 60364-5-54)"
                    ),
                    severity="error",
                )
            ]
        return []

    def _check_dc_string_protection(self, context: DesignContext) -> list[ComplianceIssue]:
        if context.string_configuration is None:
            return []
        if not requires_string_overcurrent_protection(context.string_configuration.strings_per_mppt):
            return []
        has_fuse = any(p.protection_type == ProtectionType.FUSE for p in context.protections)
        if not has_fuse:
            return [
                ComplianceIssue(
                    code="ar_missing_string_fuse",
                    message=(
                        f"Con {context.string_configuration.strings_per_mppt} strings en paralelo por "
                        "MPPT se requiere fusible de protección por string y no se encontró ninguno "
                        "en la lista de protecciones"
                    ),
                    severity="error",
                )
            ]
        return []

    def _check_disconnect_switch(self, context: DesignContext) -> list[ComplianceIssue]:
        if not context.protections:
            return []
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
        if context.array_kwp < RECOMMENDED_SURGE_PROTECTION_MIN_KWP or not context.protections:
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
                        f"{context.array_kwp:.1f} kWp o mayores"
                    ),
                    severity="warning",
                )
            ]
        return []

    def _check_structural_loads(self, context: DesignContext) -> list[ComplianceIssue]:
        if context.structure is None or context.design_wind_speed_kmh is None:
            return []
        # Import diferido: `engine.structural` importa `engine.regulations.base`,
        # así que importarlo arriba arma un ciclo si se entra por `engine.structural`.
        from engine.structural.structural_check import check_structure_against_design_loads

        return check_structure_against_design_loads(
            context.structure, context.design_wind_speed_kmh, context.design_snow_load_kg_m2
        )

    def _check_distributed_generation_threshold(self, context: DesignContext) -> list[ComplianceIssue]:
        if context.array_kwp <= SIMPLIFIED_REGIME_MAX_KWP:
            return []
        return [
            ComplianceIssue(
                code="ar_exceeds_simplified_regime",
                message=(
                    f"La potencia instalada ({context.array_kwp:.1f} kWp) supera el techo nacional de "
                    f"{SIMPLIFIED_REGIME_MAX_KWP:.0f} kWp de la Ley 27.424 para el régimen simplificado "
                    "de generación distribuida; se requiere el procedimiento general y habilitaciones "
                    "adicionales según el ente regulador provincial"
                ),
                severity="warning",
            )
        ]


register(ArgentinaRegulationPackage())
