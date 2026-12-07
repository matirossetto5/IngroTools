"""Tablas navegables de los catálogos de paneles e inversores.

Unen la base estándar CEC/SAM (miles de equipos, de sólo lectura) con los
ítems propios en un único `DataFrame` con columnas legibles, para poder
mostrarlos, ordenarlos y filtrarlos (por texto, marca, tecnología, potencia,
tensiones, etc.) sin armar un `PVModule`/`Inverter` completo por cada fila.
"""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

import numpy as np
import pandas as pd

ORIGIN_CEC = "Base CEC"
ORIGIN_CUSTOM = "Propio"
SEARCH_COLUMN = "_search"
"""Columna oculta con el texto de búsqueda ya normalizado (modelo + marca en
minúsculas): armarlo para 20.000 filas en cada tecla era lo más lento del filtro."""

_TECH_LABELS = {
    "mono_c_si": "Monocristalino",
    "poly_c_si": "Policristalino",
    "thin_film_cdte": "Capa fina (CdTe)",
    "thin_film_cigs": "Capa fina (CIGS)",
    "other": "Otra",
}
_CEC_TECH_LABELS = {
    "Mono-c-Si": "Monocristalino",
    "Multi-c-Si": "Policristalino",
    "Thin Film": "Capa fina",
    "CdTe": "Capa fina (CdTe)",
    "CIGS": "Capa fina (CIGS)",
}
_INVERTER_TYPE_LABELS = {
    "string": "String",
    "central": "Central",
    "micro": "Microinversor",
    "hybrid": "Híbrido",
}

_WORD = re.compile(r"^[A-Za-zÁÉÍÓÚÑáéíóúñ][A-Za-zÁÉÍÓÚÑáéíóúñ.&]*$")


@dataclass(frozen=True)
class ColumnSpec:
    """Una columna de una tabla navegable: cómo se llama, cómo se muestra y
    si admite filtro por rango (numérica) o por valor (categórica)."""

    key: str
    label: str
    kind: str = "text"  # "text" | "number" | "choice"
    decimals: int = 1
    unit: str = ""

    @property
    def header(self) -> str:
        return f"{self.label} [{self.unit}]" if self.unit else self.label


PANEL_COLUMNS: tuple[ColumnSpec, ...] = (
    ColumnSpec("name", "Modelo"),
    ColumnSpec("manufacturer", "Marca", "choice"),
    ColumnSpec("stc_power_w", "Potencia (STC)", "number", 0, "W"),
    ColumnSpec("technology", "Tecnología", "choice"),
    ColumnSpec("bifacial", "Bifacial", "choice"),
    ColumnSpec("efficiency_pct", "Eficiencia", "number", 1, "%"),
    ColumnSpec("v_oc", "Voc", "number", 1, "V"),
    ColumnSpec("i_sc", "Isc", "number", 2, "A"),
    ColumnSpec("v_mp", "Vmp", "number", 1, "V"),
    ColumnSpec("i_mp", "Imp", "number", 2, "A"),
    ColumnSpec("cells", "Celdas", "number", 0),
    ColumnSpec("gamma_pmp", "Coef. temp. Pmp", "number", 2, "%/°C"),
    ColumnSpec("max_system_v", "Tensión máx. sistema", "number", 0, "V"),
    ColumnSpec("max_series_fuse_a", "Fusible serie máx.", "number", 0, "A"),
    ColumnSpec("bifaciality", "Bifacialidad", "number", 2),
    ColumnSpec("length_m", "Largo", "number", 3, "m"),
    ColumnSpec("width_m", "Ancho", "number", 3, "m"),
    ColumnSpec("area_m2", "Área", "number", 2, "m²"),
    ColumnSpec("origin", "Origen", "choice"),
)

PANEL_HIDDEN_COLUMNS = ("beta_oc", "alpha_sc")
"""Columnas de la tabla de paneles que no se muestran pero hacen falta para
cálculos sobre todo el catálogo (p. ej. buscar paneles compatibles con un
inversor): `beta_oc` es el coeficiente de temperatura de Voc [V/°C] y `alpha_sc` el de Isc [A/°C]
(con `gamma_pmp` permiten estimar el de Vmp)."""

INVERTER_COLUMNS: tuple[ColumnSpec, ...] = (
    ColumnSpec("name", "Modelo"),
    ColumnSpec("manufacturer", "Marca", "choice"),
    ColumnSpec("pac_w", "Potencia AC", "number", 0, "W"),
    ColumnSpec("inverter_type", "Tipo", "choice"),
    ColumnSpec("pdc_w", "Potencia DC máx.", "number", 0, "W"),
    ColumnSpec("efficiency_pct", "Pac/Pdc nominal", "number", 1, "%"),
    ColumnSpec("vdc_max_v", "Tensión DC máx.", "number", 0, "V"),
    ColumnSpec("mppt_low_v", "MPPT mín.", "number", 0, "V"),
    ColumnSpec("mppt_high_v", "MPPT máx.", "number", 0, "V"),
    ColumnSpec("idc_max_a", "Corriente DC máx.", "number", 1, "A"),
    ColumnSpec("n_mppt", "MPPT", "number", 0),
    ColumnSpec("mppt_current_a", "Corriente por MPPT", "number", 1, "A"),
    ColumnSpec("vac_v", "Tensión AC", "number", 0, "V"),
    ColumnSpec("origin", "Origen", "choice"),
)


def split_manufacturers(names: Sequence[str], separator: str = "_") -> dict[str, str]:
    """Deduce la marca de cada modelo de la base CEC.

    pvlib guarda los nombres con los espacios reemplazados por `_` (p. ej.
    `Canadian_Solar_Inc._CS6K_280M`), así que la marca no tiene un
    delimitador propio. Se toma la primera palabra y se suman las siguientes
    mientras sean palabras (sin dígitos) que acompañan a esa primera palabra
    en la mayoría de los modelos de la marca (`Solar`, `Inc.`, `Technology`…).
    """
    tokens = {name: name.split(separator) for name in names}
    first_counts = Counter(t[0] for t in tokens.values())
    second_counts: Counter[tuple[str, str]] = Counter()
    third_counts: Counter[tuple[str, str, str]] = Counter()
    for t in tokens.values():
        if len(t) > 2 and _WORD.match(t[1]):
            second_counts[(t[0], t[1])] += 1
            if len(t) > 3 and _WORD.match(t[2]):
                third_counts[(t[0], t[1], t[2])] += 1

    def extends(first: str, word: str, earlier: list[str]) -> bool:
        # Las siglas en mayúsculas tras una marca en minúsculas ya son parte del modelo (`Trina_Solar_TSM`).
        return word not in earlier and not (word.isupper() and not first.isupper())

    result: dict[str, str] = {}
    for name, t in tokens.items():
        brand = [t[0]]
        if (
            len(t) > 2 and _WORD.match(t[1]) and extends(t[0], t[1], brand)
            and second_counts[(t[0], t[1])] >= 0.6 * first_counts[t[0]]
        ):
            brand.append(t[1])
            if (
                len(t) > 3 and _WORD.match(t[2]) and extends(t[0], t[2], brand)
                and third_counts[(t[0], t[1], t[2])] >= 0.6 * second_counts[(t[0], t[1])]
            ):
                brand.append(t[2])
        result[name] = " ".join(brand)
    return result


def panel_table(catalog) -> pd.DataFrame:
    """Tabla con todos los paneles (base CEC + propios) del `PanelCatalog`."""
    frames = [_cec_panel_table(catalog)]
    custom = _custom_panel_table(catalog.custom.all())
    if not custom.empty:
        frames.append(custom)
    table = pd.concat(frames, ignore_index=True)
    return _with_search(table.sort_values(["manufacturer", "name"], key=lambda s: s.str.lower()).reset_index(drop=True))


def inverter_table(catalog) -> pd.DataFrame:
    """Tabla con todos los inversores (base CEC + propios) del `InverterCatalog`."""
    frames = [_cec_inverter_table(catalog)]
    custom = _custom_inverter_table(catalog.custom.all())
    if not custom.empty:
        frames.append(custom)
    table = pd.concat(frames, ignore_index=True)
    return _with_search(table.sort_values(["manufacturer", "name"], key=lambda s: s.str.lower()).reset_index(drop=True))


def _search_text(table: pd.DataFrame) -> pd.Series:
    haystack = table["name"].astype(str).str.lower().str.replace("_", " ")
    if "manufacturer" in table:
        haystack = haystack + " " + table["manufacturer"].astype(str).str.lower()
    return haystack


def _with_search(table: pd.DataFrame) -> pd.DataFrame:
    table[SEARCH_COLUMN] = _search_text(table)
    return table


def _cec_panel_table(catalog) -> pd.DataFrame:
    cached = getattr(catalog, "_browse_cec_table", None)
    if cached is not None:
        return cached
    raw = catalog._cec().T
    length = pd.to_numeric(raw["Length"], errors="coerce")
    width = pd.to_numeric(raw["Width"], errors="coerce")
    area = (length * width).where(length.notna() & width.notna(), pd.to_numeric(raw["A_c"], errors="coerce"))
    power = pd.to_numeric(raw["STC"], errors="coerce")
    names = [str(n) for n in raw.index]
    brands = split_manufacturers(names)
    table = pd.DataFrame(
        {
            "name": names,
            "manufacturer": [brands[n] for n in names],
            "technology": [_CEC_TECH_LABELS.get(str(t), str(t)) for t in raw["Technology"]],
            "bifacial": ["Sí" if _truthy(b) else "No" for b in raw["Bifacial"]],
            "origin": ORIGIN_CEC,
            "stc_power_w": power.to_numpy(),
            "efficiency_pct": (power / (area * 1000.0) * 100.0).where(area > 0).to_numpy(),
            "v_oc": pd.to_numeric(raw["V_oc_ref"], errors="coerce").to_numpy(),
            "i_sc": pd.to_numeric(raw["I_sc_ref"], errors="coerce").to_numpy(),
            "v_mp": pd.to_numeric(raw["V_mp_ref"], errors="coerce").to_numpy(),
            "i_mp": pd.to_numeric(raw["I_mp_ref"], errors="coerce").to_numpy(),
            "cells": pd.to_numeric(raw["N_s"], errors="coerce").to_numpy(),
            "gamma_pmp": pd.to_numeric(raw["gamma_r"], errors="coerce").to_numpy(),
            "beta_oc": pd.to_numeric(raw["beta_oc"], errors="coerce").to_numpy(),
            "alpha_sc": pd.to_numeric(raw["alpha_sc"], errors="coerce").to_numpy(),
            # La base CEC no trae tensión máxima del sistema ni fusible serie:
            # vacíos (el diseño supone 1000 V, ver `DEFAULT_MODULE_MAX_SYSTEM_VOLTAGE_V`).
            "max_system_v": np.nan,
            "max_series_fuse_a": np.nan,
            "bifaciality": np.nan,
            "length_m": length.to_numpy(),
            "width_m": width.to_numpy(),
            "area_m2": area.to_numpy(),
        }
    )
    catalog._browse_cec_table = table
    return table


def _custom_panel_table(items) -> pd.DataFrame:
    rows = []
    for p in items:
        area = p.area_m2
        rows.append(
            {
                "name": p.name,
                "manufacturer": p.manufacturer or "(sin marca)",
                "technology": _TECH_LABELS.get(str(p.technology.value), str(p.technology.value)),
                "bifacial": "Sí" if p.bifacial else "No",
                "origin": ORIGIN_CUSTOM,
                "stc_power_w": p.stc_power_w,
                "efficiency_pct": p.stc_power_w / (area * 1000.0) * 100.0 if area else float("nan"),
                "v_oc": p.v_oc_ref,
                "i_sc": p.i_sc_ref,
                "v_mp": p.v_mp_ref,
                "i_mp": p.i_mp_ref,
                "cells": p.cells_in_series,
                "gamma_pmp": p.gamma_r,
                "beta_oc": p.beta_oc,
                "alpha_sc": p.alpha_sc,
                "max_system_v": p.max_system_voltage_v if p.max_system_voltage_v is not None else float("nan"),
                "max_series_fuse_a": p.max_series_fuse_a if p.max_series_fuse_a is not None else float("nan"),
                "bifaciality": p.bifaciality if p.bifaciality is not None else float("nan"),
                "length_m": p.length_m if p.length_m is not None else float("nan"),
                "width_m": p.width_m if p.width_m is not None else float("nan"),
                "area_m2": area if area is not None else float("nan"),
            }
        )
    return pd.DataFrame(rows, columns=[c.key for c in PANEL_COLUMNS] + list(PANEL_HIDDEN_COLUMNS))


def _cec_inverter_table(catalog) -> pd.DataFrame:
    cached = getattr(catalog, "_browse_cec_table", None)
    if cached is not None:
        return cached
    raw = catalog._cec().T
    names = [str(n) for n in raw.index]
    brands = _inverter_brands(names)
    pac = pd.to_numeric(raw["Paco"], errors="coerce")
    pdc = pd.to_numeric(raw["Pdco"], errors="coerce")
    is_micro = pac < 1000
    table = pd.DataFrame(
        {
            "name": names,
            "manufacturer": [brands[n] for n in names],
            "inverter_type": [
                "Microinversor" if m else ("Central" if "Utility" in str(t) and a >= 100_000 else "String")
                for m, t, a in zip(is_micro, raw["CEC_Type"], pac, strict=True)
            ],
            "origin": ORIGIN_CEC,
            "pac_w": pac.to_numpy(),
            "pdc_w": pdc.to_numpy(),
            "efficiency_pct": (pac / pdc * 100.0).where(pdc > 0).to_numpy(),
            "vdc_max_v": pd.to_numeric(raw["Vdcmax"], errors="coerce").to_numpy(),
            "mppt_low_v": pd.to_numeric(raw["Mppt_low"], errors="coerce").to_numpy(),
            "mppt_high_v": pd.to_numeric(raw["Mppt_high"], errors="coerce").to_numpy(),
            "idc_max_a": pd.to_numeric(raw["Idcmax"], errors="coerce").to_numpy(),
            # La base CEC no trae la cantidad de MPPT: se toma 1 con toda la corriente.
            "n_mppt": 1,
            "mppt_current_a": pd.to_numeric(raw["Idcmax"], errors="coerce").to_numpy(),
            "vac_v": pd.to_numeric(raw["Vac"], errors="coerce").to_numpy(),
        }
    )
    catalog._browse_cec_table = table
    return table


def _custom_inverter_table(items) -> pd.DataFrame:
    rows = [
        {
            "name": i.name,
            "manufacturer": i.manufacturer or "(sin marca)",
            "inverter_type": _INVERTER_TYPE_LABELS.get(str(i.inverter_type.value), str(i.inverter_type.value)),
            "origin": ORIGIN_CUSTOM,
            "pac_w": i.pac_max_w,
            "pdc_w": i.pdc0_w,
            "efficiency_pct": i.pac_max_w / i.pdc0_w * 100.0,
            "vdc_max_v": i.vdc_max_v,
            "mppt_low_v": i.mppt_low_v,
            "mppt_high_v": i.mppt_high_v,
            "idc_max_a": i.idc_max_a,
            "n_mppt": i.n_mppt,
            "mppt_current_a": i.mppt_current_limit_a,
            "vac_v": i.vac_nominal_v,
        }
        for i in items
    ]
    return pd.DataFrame(rows, columns=[c.key for c in INVERTER_COLUMNS])


def _inverter_brands(names: Sequence[str]) -> dict[str, str]:
    """Los nombres CEC de inversores separan la marca del modelo con `__`
    (`SMA_America__SB5000TL_US_22__240V_`); si falta, se deduce como en paneles."""
    brands = {n: n.split("__")[0].replace("_", " ").strip() for n in names if "__" in n}
    missing = [n for n in names if n not in brands]
    if missing:
        brands.update(split_manufacturers(missing))
    return brands


def _truthy(value) -> bool:
    try:
        return bool(int(float(value)))
    except (TypeError, ValueError):
        return False


def table_from_models(items: Sequence, columns: Sequence[ColumnSpec], labels: Mapping[str, Mapping] | None = None) -> pd.DataFrame:
    """Tabla genérica a partir de modelos pydantic (baterías, estructuras,
    electrodomésticos). `labels` traduce valores de enums a etiquetas legibles
    por columna, p. ej. `{"chemistry": {BatteryChemistry.LFP: "Litio LFP"}}`."""
    labels = labels or {}
    rows = []
    for item in items:
        row = {}
        for col in columns:
            value = getattr(item, col.key, "")
            if col.key in labels:
                value = labels[col.key].get(value, value)
            elif isinstance(value, bool):
                value = "Sí" if value else "No"
            row[col.key] = value
        rows.append(row)
    return pd.DataFrame(rows, columns=[c.key for c in columns])


def filter_table(
    table: pd.DataFrame,
    text: str = "",
    choices: Mapping[str, object] | None = None,
    ranges: Mapping[str, tuple[float | None, float | None]] | None = None,
) -> pd.DataFrame:
    """Filtra `table` por texto (todas las palabras deben aparecer en el
    modelo o la marca, sin distinguir mayúsculas), por valores exactos de
    columnas categóricas y por rangos [mín, máx] de columnas numéricas (los
    extremos `None` no limitan). Las filas sin dato (NaN) no pasan un filtro
    de rango activo."""
    mask = pd.Series(True, index=table.index)
    words = [w for w in re.split(r"[\s_]+", text.lower()) if w]
    if words:
        haystack = table[SEARCH_COLUMN] if SEARCH_COLUMN in table else _search_text(table)
        for word in words:
            mask &= haystack.str.contains(word, regex=False)
    for key, value in (choices or {}).items():
        if value not in (None, "") and key in table:
            mask &= table[key] == value
    for key, (low, high) in (ranges or {}).items():
        if key not in table:
            continue
        column = pd.to_numeric(table[key], errors="coerce")
        if low is not None:
            mask &= column >= low
        if high is not None:
            mask &= column <= high
    return table[mask]
