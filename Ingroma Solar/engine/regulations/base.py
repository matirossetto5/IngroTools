from abc import ABC, abstractmethod

from pydantic import BaseModel

from engine.models.enums import CountryCode
from engine.regulations.design_context import DesignContext


class ComplianceIssue(BaseModel):
    """Un ítem de incumplimiento o advertencia detectado al validar un proyecto."""

    code: str
    message: str
    severity: str = "error"  # "error" | "warning"

    @property
    def severity_label(self) -> str:
        return "No cumple" if self.severity == "error" else "Advertencia"


class RegulationPackage(ABC):
    """Paquete normativo de un país. Cada país agrega uno nuevo sin tocar el
    resto del motor. Reúne las constantes y reglas de verificación que dependen
    de la normativa local (eléctrica, de conexión a red)."""

    country: CountryCode

    @abstractmethod
    def check_compliance(self, context: DesignContext) -> list[ComplianceIssue]:
        """Devuelve la lista de incumplimientos/advertencias para el diseño dado."""
        raise NotImplementedError


_REGISTRY: dict[CountryCode, RegulationPackage] = {}


def register(package: RegulationPackage) -> None:
    _REGISTRY[package.country] = package


def get_regulation_package(country: CountryCode) -> RegulationPackage:
    try:
        return _REGISTRY[country]
    except KeyError as exc:
        raise ValueError(f"No hay paquete normativo registrado para {country}") from exc
