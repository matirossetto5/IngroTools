"""Estado compartido de la aplicación de escritorio: conexión a la base de
datos local y el proyecto/diseño que se está editando en un momento dado."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from engine.catalog.catalog import ComponentCatalog
from engine.climate.weather import WeatherSeries
from engine.models.project import Project
from engine.models.site import Site
from engine.reports.company import CompanyProfile
from engine.storage.repository import ProjectRepository

DEFAULT_DB_PATH = Path.home() / ".ingroma_solar" / "ingroma_solar.db"
DEFAULT_CATALOG_DIR = Path.home() / ".ingroma_solar" / "catalog"


@dataclass
class DesignSession:
    """Resultados intermedios del diseño en curso para el proyecto
    seleccionado, en memoria hasta que el usuario guarda una versión."""

    panel_name: str | None = None
    inverter_name: str | None = None
    sizing_result: Any = None
    simulation_summary: Any = None
    economic_result: Any = None
    capex: Any = None
    compliance_issues: list[Any] = field(default_factory=list)
    energy_balance: Any = None
    battery_name: str | None = None
    daily_profile: Any = None
    heatmap: Any = None
    tariff_structure: Any = None
    economic_scheme: Any = None
    economic_currency: str = "ARS"
    """Moneda del análisis con el que se calculó `economic_result` ("ARS" o "USD")."""
    economic_exchange_rate: float = 1.0
    """Tipo de cambio inicial (pesos por dólar) usado en ese análisis."""
    consumption_source: str = ""
    electrical: Any = None
    """Cables y protecciones (`ElectricalDesign`) del dimensionamiento vigente."""
    weather: Any = None
    """Serie de clima con la que se dimensionó (la simulación usa la misma)."""

    def to_snapshot(self) -> dict[str, Any]:
        """Reduce el estado del diseño a un dict serializable a JSON, para
        guardarlo como versión (Etapa 11)."""
        snapshot: dict[str, Any] = {}
        if self.panel_name:
            snapshot["panel_name"] = self.panel_name
        if self.inverter_name:
            snapshot["inverter_name"] = self.inverter_name
        if self.sizing_result is not None:
            snapshot["array_kwp"] = round(self.sizing_result.array_kwp, 3)
            snapshot["n_panels"] = self.sizing_result.n_panels
            snapshot["n_inverters"] = getattr(self.sizing_result, "n_inverters", 1)
            snapshot["tilt_deg"] = round(self.sizing_result.tilt_deg, 1)
            snapshot["azimuth_deg"] = round(self.sizing_result.azimuth_deg, 1)
        if self.battery_name:
            snapshot["battery_name"] = self.battery_name
            snapshot["n_batteries"] = self.sizing_result.n_batteries
        if self.simulation_summary is not None:
            snapshot["specific_yield_kwh_per_kwp"] = round(
                self.simulation_summary.specific_yield_kwh_per_kwp, 1
            )
            snapshot["performance_ratio"] = round(self.simulation_summary.performance_ratio, 4)
        if self.energy_balance is not None:
            snapshot["annual_consumption_kwh"] = round(self.energy_balance.consumption_kwh, 1)
            snapshot["self_consumption_ratio"] = round(self.energy_balance.self_consumption_ratio, 4)
            snapshot["self_sufficiency_ratio"] = round(self.energy_balance.self_sufficiency_ratio, 4)
        if self.economic_result is not None:
            snapshot["npv"] = round(self.economic_result.npv, 2)
            snapshot["irr"] = (
                round(self.economic_result.irr, 4) if self.economic_result.irr is not None else None
            )
            snapshot["lcoe_per_kwh"] = round(self.economic_result.lcoe_per_kwh, 4)
            snapshot["economic_currency"] = self.economic_currency
        return snapshot


@dataclass
class AppState:
    repository: ProjectRepository
    catalog: ComponentCatalog = field(default_factory=ComponentCatalog)
    current_project: Project | None = None
    current_client_id: Any = None
    design: DesignSession = field(default_factory=DesignSession)
    catalog_dir: Path = DEFAULT_CATALOG_DIR
    climate_cache: dict[tuple[float, float], Any] = field(default_factory=dict)
    """Clima ya descargado por ubicación (lat, lon redondeadas): (WeatherSeries, ángulo óptimo)."""
    weather_choice_serial: int = 0
    """Sube cada vez que el usuario elige a mano otra fuente de clima (NASA POWER,
    TMY propio…); las pantallas que guardan su propia copia la descartan al verlo cambiar."""

    @classmethod
    def create(cls, db_path: Path = DEFAULT_DB_PATH, catalog_dir: Path = DEFAULT_CATALOG_DIR) -> AppState:
        db_path.parent.mkdir(parents=True, exist_ok=True)
        state = cls(repository=ProjectRepository(db_path), catalog_dir=catalog_dir)
        state.catalog.load_custom_from(catalog_dir)
        return state

    @property
    def company_path(self) -> Path:
        """Datos de la empresa, junto al catálogo propio (fuera de la base de proyectos)."""
        return self.catalog_dir.parent / "empresa.json"

    @property
    def quick_defaults_path(self) -> Path:
        """Supuestos del asistente rápido que el usuario fijó como propios (costo por Wp, dólar...)."""
        return self.catalog_dir.parent / "asistente_supuestos.json"

    def load_quick_defaults(self) -> dict[str, float]:
        """Valores guardados; si no hay archivo o está dañado, `{}` (se usan los de fábrica)."""
        try:
            raw = json.loads(self.quick_defaults_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
        if not isinstance(raw, dict):
            return {}
        return {k: float(v) for k, v in raw.items() if isinstance(v, int | float) and not isinstance(v, bool)}

    def save_quick_defaults(self, values: dict[str, float] | None) -> None:
        """Guarda los supuestos propios; con `None` se borran y vuelven los de fábrica."""
        path = self.quick_defaults_path
        if values is None:
            path.unlink(missing_ok=True)
            return
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(values, indent=2), encoding="utf-8")

    def load_company(self) -> CompanyProfile:
        return CompanyProfile.load(self.company_path)

    def save_company(self, company: CompanyProfile) -> None:
        company.save(self.company_path)

    def save_catalog(self) -> None:
        """Persiste los catálogos propios (custom) a disco. Llamar después
        de agregar, editar o borrar un ítem desde la pestaña Catálogo."""
        self.catalog.save_custom_to(self.catalog_dir)

    def select_project(self, project: Project, client_id: Any = None) -> None:
        self.current_project = project
        self.current_client_id = client_id
        self.design = DesignSession()

    def close_project(self) -> None:
        """Deja la app sin proyecto abierto (p. ej. tras borrar el que estaba abierto)."""
        self.current_project = None
        self.current_client_id = None
        self.design = DesignSession()

    # --- clima descargado, compartido entre pestañas ------------------------

    def cached_weather(self, site: Site) -> Any:
        """Clima ya descargado para la ubicación de `site` (o `None`), con el
        sitio del proyecto (altitud y zona horaria) aunque lo haya bajado otra
        pantalla para la misma ubicación."""
        entry = self.climate_cache.get(climate_key(site))
        if entry is None:
            return None
        weather = entry[0]
        if (weather.site.altitude_m, weather.site.timezone) == (site.altitude_m, site.timezone):
            return weather
        return WeatherSeries(data=weather.data, source=weather.source, site=site, metadata=weather.metadata)

    def remember_weather(self, weather: Any, optimal: Any = None) -> None:
        """Guarda un clima descargado para que las otras pantallas no lo vuelvan
        a bajar. Las estimaciones de respaldo (sin conexión) no se guardan, así
        una descarga posterior las reemplaza."""
        if weather is None or weather.is_fallback:
            return
        key = climate_key(weather.site)
        previous = self.climate_cache.get(key)
        if optimal is None and previous is not None and previous[0] is weather:
            optimal = previous[1]
        self.climate_cache[key] = (weather, optimal)

    def adopt_weather(self, weather: Any, optimal: Any = None) -> None:
        """El usuario eligió esta serie como clima del proyecto: reemplaza a la
        guardada para la ubicación y avisa a las otras pantallas."""
        self.remember_weather(weather, optimal)
        self.weather_choice_serial += 1


def climate_key(site: Site) -> tuple[float, float]:
    """Clave del clima descargado: la ubicación redondeada a ~100 m."""
    return (round(site.latitude, 3), round(site.longitude, 3))
