"""Agrega el proyecto (Etapa 0) y el diseño resuelto en las etapas
anteriores (catálogo, dimensionamiento, eléctrico) en un solo
objeto para que un paquete normativo pueda verificar cumplimiento.

Todos los campos de diseño son opcionales a propósito: un paquete
normativo evalúa solo las reglas para las que tiene datos disponibles, así
el checklist se puede correr en cualquier etapa del proceso de diseño
(por ejemplo, antes de tener la lista de protecciones elegida)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from engine.catalog.battery import Battery
from engine.catalog.cabling import CableSpec, ProtectionDevice
from engine.catalog.inverter import Inverter
from engine.catalog.panel import PVModule
from engine.models.project import Project
from engine.sizing.string_config import StringConfiguration

if TYPE_CHECKING:
    from engine.electrical.system_design import ElectricalDesign


@dataclass
class DesignContext:
    project: Project
    array_kwp: float
    panel: PVModule | None = None
    inverter: Inverter | None = None
    string_configuration: StringConfiguration | None = None
    dc_cable: CableSpec | None = None
    ac_cable: CableSpec | None = None
    grounding_cable: CableSpec | None = None
    protections: list[ProtectionDevice] = field(default_factory=list)
    protections_specified: bool = True
    """True (por defecto): `protections` es la lista real de protecciones del diseño, y
    que falte un fusible/seccionador es un incumplimiento. False: el diseño todavía no
    tiene lista de protecciones (p. ej. la interfaz, que no las carga): en vez de marcar
    «faltantes» se emite una única advertencia de que no se pudo verificar."""
    battery: Battery | None = None
    string_configurations: list[StringConfiguration] = field(default_factory=list)
    """Configuración de cada grupo de inversores distinto (si hay más de uno);
    si queda vacía se usa `string_configuration`."""
    electrical: ElectricalDesign | None = None
    """Diseño eléctrico completo (cables por grupo con su caída de tensión y los límites
    elegidos); permite verificar la caída de tensión de cada circuito."""
    min_cell_temp_c: float | None = None
    """Temperatura de celda mínima de diseño (Voc máxima); `None` = la del motor."""
    max_cell_temp_c: float | None = None
    """Temperatura de celda máxima de diseño (Vmp mínima); `None` = la del motor."""

    def all_string_configurations(self) -> list[StringConfiguration]:
        if self.string_configurations:
            return list(self.string_configurations)
        return [self.string_configuration] if self.string_configuration is not None else []
