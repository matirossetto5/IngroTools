"""Catálogos de componentes: acceso a las bases estándar CEC/SAM (offline,
incluidas en pvlib) para paneles e inversores, y catálogos en memoria para
componentes propios o sin base estándar (baterías, estructuras,
electrodomésticos), con import/export a CSV."""

from __future__ import annotations

import io
from pathlib import Path
from typing import ClassVar, Generic, TypeVar, get_args

import pandas as pd
from pvlib.pvsystem import retrieve_sam
from pydantic import BaseModel

from engine.catalog.appliance import GENERIC_APPLIANCES, Appliance
from engine.catalog.battery import Battery
from engine.catalog.inverter import Inverter
from engine.catalog.panel import PVModule
from engine.catalog.structure import MountingStructure

T = TypeVar("T", bound=BaseModel)


class InMemoryCatalog(Generic[T]):
    """Catálogo simple en memoria para un tipo de componente sin base
    estándar (baterías, estructuras, electrodomésticos) o para
    componentes propios agregados a mano."""

    def __init__(self, model: type[T]):
        self._model = model
        self._items: dict[str, T] = {}

    def add(self, item: T) -> None:
        self._items[item.name] = item

    def remove(self, name: str) -> None:
        self._items.pop(name, None)

    def get(self, name: str) -> T:
        try:
            return self._items[name]
        except KeyError as exc:
            raise KeyError(f"No se encontró '{name}' en el catálogo") from exc

    def list_names(self) -> list[str]:
        return sorted(self._items)

    def all(self) -> list[T]:
        return list(self._items.values())

    def search(self, query: str) -> list[str]:
        needle = query.lower()
        return [name for name in self.list_names() if needle in name.lower()]

    def load_csv(self, path: str | Path) -> list[T]:
        """Importa componentes desde un CSV cuyas columnas coincidan con
        los campos del modelo. Devuelve los componentes cargados. Las
        celdas vacías se omiten para que el modelo use su valor por defecto.

        Todo se lee como texto y lo convierte el modelo: un componente llamado
        «5000», «NA» o «1e3» conserva su nombre en vez de volverse un número o
        una celda vacía. Acepta también los CSV que guarda Excel en español
        (separados por punto y coma y con coma decimal)."""
        text = _read_text(path)
        header = text.partition("\n")[0]
        delimiter = ";" if header.count(";") > header.count(",") else ","
        df = pd.read_csv(io.StringIO(text), sep=delimiter, dtype=str, keep_default_na=False)
        items = [self._model.model_validate(_clean_row(row, self._model)) for row in df.to_dict(orient="records")]
        for item in items:
            self.add(item)
        return items

    def export_csv(self, path: str | Path) -> None:
        rows = [item.model_dump() for item in self._items.values()]
        pd.DataFrame(rows).to_csv(path, index=False)

    def __len__(self) -> int:
        return len(self._items)

    def __contains__(self, name: object) -> bool:
        return name in self._items


class PanelCatalog:
    """Acceso a la base CEC de paneles de pvlib (offline) más un catálogo
    de paneles propios/custom cargados a mano o desde CSV."""

    def __init__(self) -> None:
        self._cec_df: pd.DataFrame | None = None
        self.custom: InMemoryCatalog[PVModule] = InMemoryCatalog(PVModule)

    def _cec(self) -> pd.DataFrame:
        if self._cec_df is None:
            self._cec_df = retrieve_sam("CECMod")
        return self._cec_df

    def list_names(self) -> list[str]:
        return sorted(set(self._cec().columns) | set(self.custom.list_names()))

    def search(self, query: str, limit: int = 20) -> list[str]:
        needle = query.lower()
        matches = [name for name in self.list_names() if needle in name.lower()]
        return matches[:limit]

    def get(self, name: str) -> PVModule:
        if name in self.custom:
            return self.custom.get(name)
        df = self._cec()
        if name not in df.columns:
            raise KeyError(f"No se encontró el panel '{name}' en la base CEC ni en el catálogo custom")
        return PVModule.from_cec_series(name, df[name])


class InverterCatalog:
    """Acceso a la base CEC de inversores de pvlib (offline) más un
    catálogo de inversores propios/custom."""

    def __init__(self) -> None:
        self._cec_df: pd.DataFrame | None = None
        self.custom: InMemoryCatalog[Inverter] = InMemoryCatalog(Inverter)

    def _cec(self) -> pd.DataFrame:
        if self._cec_df is None:
            self._cec_df = retrieve_sam("CECInverter")
        return self._cec_df

    def list_names(self) -> list[str]:
        return sorted(set(self._cec().columns) | set(self.custom.list_names()))

    def search(self, query: str, limit: int = 20) -> list[str]:
        needle = query.lower()
        matches = [name for name in self.list_names() if needle in name.lower()]
        return matches[:limit]

    def get(self, name: str) -> Inverter:
        if name in self.custom:
            return self.custom.get(name)
        df = self._cec()
        if name not in df.columns:
            raise KeyError(
                f"No se encontró el inversor '{name}' en la base CEC ni en el catálogo custom"
            )
        return Inverter.from_cec_series(name, df[name])


class ComponentCatalog:
    """Punto de acceso único a todos los catálogos de componentes."""

    def __init__(self) -> None:
        self.panels = PanelCatalog()
        self.inverters = InverterCatalog()
        self.batteries: InMemoryCatalog[Battery] = InMemoryCatalog(Battery)
        self.structures: InMemoryCatalog[MountingStructure] = InMemoryCatalog(MountingStructure)
        self.appliances: InMemoryCatalog[Appliance] = InMemoryCatalog(Appliance)

    # --- persistencia de los catálogos propios/custom en disco ---------
    # (la base CEC de paneles/inversores es de solo lectura, provista por
    # pvlib; lo que se persiste acá son los ítems agregados a mano.)

    _CUSTOM_FILES: ClassVar[dict[str, str]] = {
        "panels": "panels_custom.csv",
        "inverters": "inverters_custom.csv",
        "batteries": "batteries.csv",
        "structures": "structures.csv",
        "appliances": "appliances.csv",
    }

    def _custom_catalog(self, key: str) -> InMemoryCatalog:
        if key in ("panels", "inverters"):
            return getattr(self, key).custom
        return getattr(self, key)

    def load_custom_from(self, directory: Path) -> None:
        """Carga los catálogos propios desde CSVs en `directory`, si
        existen. Si no hay CSV de electrodomésticos todavía, siembra la
        lista genérica por defecto (primer uso de la app)."""
        directory = Path(directory)
        for key, filename in self._CUSTOM_FILES.items():
            path = directory / filename
            if path.exists() and path.stat().st_size > 0:
                self._custom_catalog(key).load_csv(path)
        if not (directory / self._CUSTOM_FILES["appliances"]).exists():
            for appliance in GENERIC_APPLIANCES:
                self.appliances.add(appliance)

    def save_custom_to(self, directory: Path) -> None:
        directory = Path(directory)
        directory.mkdir(parents=True, exist_ok=True)
        for key, filename in self._CUSTOM_FILES.items():
            catalog = self._custom_catalog(key)
            path = directory / filename
            if len(catalog) == 0:
                path.unlink(missing_ok=True)
                continue
            catalog.export_csv(path)


def _read_text(path: str | Path) -> str:
    raw = Path(path).read_bytes()
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        return raw.decode("cp1252")  # así guarda los CSV Excel en Windows


def _clean_row(row: dict[str, str], model: type[BaseModel]) -> dict[str, str]:
    """Saca las celdas vacías y pasa la coma decimal a punto en los campos que no son texto."""
    out: dict[str, str] = {}
    for key, value in row.items():
        text = value.strip()
        if not text:
            continue
        info = model.model_fields.get(key)
        is_number = info is not None and any(t in (int, float) for t in (get_args(info.annotation) or (info.annotation,)))
        out[key] = text.replace(",", ".") if is_number and text.count(",") == 1 and "." not in text else text
    return out
