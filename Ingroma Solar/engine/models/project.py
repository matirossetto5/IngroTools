from datetime import datetime
from uuid import UUID, uuid4

from pydantic import BaseModel, Field

from engine.consumption.bills import ElectricBill
from engine.models.enums import InstallationType
from engine.models.site import Site


class Project(BaseModel):
    """Proyecto de diseño fotovoltaico. Contenedor raíz que irán completando las
    próximas etapas (catálogo seleccionado, dimensionamiento, resultados, reportes)."""

    id: UUID = Field(default_factory=uuid4)
    name: str
    client_name: str | None = None
    installation_type: InstallationType
    site: Site
    created_at: datetime = Field(default_factory=datetime.now)
    notes: str = ""
    consumption_bills: list[ElectricBill] = Field(default_factory=list)
    """Facturas eléctricas cargadas para el sitio (base del consumo mensual/anual)."""
    annual_consumption_kwh: float | None = None
    """Consumo anual adoptado para el diseño (de facturas, artefactos o ingreso directo)."""
    load_profile_12x24: list[list[float]] | None = None
    """Perfil horario medido (12 meses x 24 h) si se importó una curva de medidor."""
    load_shape: str = "residential"
    """Forma diaria del consumo (ver `engine.consumption.LOAD_SHAPES`)."""
