"""Agrega el proyecto (Etapa 0) y el diseño resuelto en las etapas
anteriores (catálogo, dimensionamiento, eléctrico, estructural) en un solo
objeto para que un paquete normativo pueda verificar cumplimiento.

Todos los campos de diseño son opcionales a propósito: un paquete
normativo evalúa solo las reglas para las que tiene datos disponibles, así
el checklist se puede correr en cualquier etapa del proceso de diseño
(por ejemplo, antes de tener la lista de protecciones elegida)."""

from __future__ import annotations

from dataclasses import dataclass, field

from engine.catalog.battery import Battery
from engine.catalog.cabling import CableSpec, ProtectionDevice
from engine.catalog.inverter import Inverter
from engine.catalog.panel import PVModule
from engine.catalog.structure import MountingStructure
from engine.models.project import Project
from engine.sizing.string_config import StringConfiguration


@dataclass
class DesignContext:
    project: Project
    array_kwp: float
    panel: PVModule | None = None
    inverter: Inverter | None = None
    string_configuration: StringConfiguration | None = None
    structure: MountingStructure | None = None
    design_wind_speed_kmh: float | None = None
    design_snow_load_kg_m2: float | None = None
    dc_cable: CableSpec | None = None
    ac_cable: CableSpec | None = None
    grounding_cable: CableSpec | None = None
    protections: list[ProtectionDevice] = field(default_factory=list)
    battery: Battery | None = None
