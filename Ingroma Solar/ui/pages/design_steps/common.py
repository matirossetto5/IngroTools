"""Constantes y funciones auxiliares compartidas por los pasos de Diseño."""

from __future__ import annotations

import pandas as pd
from ingro_brand.numeros import CampoDecimal
from PySide6.QtWidgets import (
    QFormLayout,
    QFrame,
    QGroupBox,
    QLabel,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from engine.financial import (
    CompensationScheme,
)
from engine.formatting import num
from ui.state import climate_key

# Pasos de cálculo encadenados: cada uno usa el resultado del anterior.
_CALC_ORDER = ("sizing", "simulation", "economics")


_SUN_MOMENTS = (
    ("winter_noon", "Invierno, mediodía"), ("winter_9", "Invierno, 9 h"), ("winter_15", "Invierno, 15 h"),
    ("summer_noon", "Verano, mediodía"), ("summer_9", "Verano, 9 h"), ("summer_15", "Verano, 15 h"),
)


# Campos de Diseño que NO van en `Project.design_inputs`: el consumo ya se
# guarda aparte (facturas, perfil, consumo adoptado) y los selectores de
# panel/inversor se guardan por nombre de equipo.
_NOT_PERSISTED_INPUTS = frozenset({
    "consumption_spin", "panel_combo", "inverter_combo", "results_text",
    "sizing_coverage_spin",  # espejo de `coverage_spin`, que es el que se guarda
})


_INPUTS_SAVE_DELAY_MS = 600


# Tipo de cambio inicial ($ por US$); el usuario lo actualiza al del día.
DEFAULT_EXCHANGE_RATE = 1450.0


# Valor del campo de temperatura mínima que significa «tomarla del clima».
_AUTO_MIN_TEMP = -41.0


_CALC_STEP_INDEX = {"sizing": 3, "simulation": 4, "economics": 5}


_CALC_NAMES = {"sizing": "el dimensionamiento", "simulation": "la simulación", "economics": "la economía"}


_CALC_BUTTONS = {"sizing": "Calcular dimensionamiento", "simulation": "Simular producción", "economics": "Calcular economía"}


_COMPENSATION_LABELS = {
    CompensationScheme.SELF_CONSUMPTION_ONLY: "Solo autoconsumo",
    CompensationScheme.NET_BILLING: "Net billing (precio de inyección)",
    CompensationScheme.NET_METERING: "Net metering (1:1)",
}


_FALLBACK_WARNING = (
    "Clima estimado sin conexión a PVGIS (cielo despejado, sin nubes): la producción y la economía quedan "
    "sobrestimadas. Reintentá la descarga (pestaña Clima → «Actualizar datos») antes de entregar el diseño."
)


def _same_location(a, b) -> bool:
    return climate_key(a) == climate_key(b)


def _money_spin(default: float) -> CampoDecimal:
    spin = CampoDecimal()
    spin.setRange(0, 10_000_000)
    spin.setDecimals(2)
    spin.setValue(default)
    return spin


def _percent_spin(default: float, minimum: float = 0.0, maximum: float = 50.0) -> CampoDecimal:
    spin = CampoDecimal()
    spin.setRange(minimum, maximum)
    spin.setDecimals(1)
    spin.setSingleStep(0.5)
    spin.setSuffix(" %")
    spin.setValue(default)
    return spin


def _int_spin(default: int, minimum: int, maximum: int) -> CampoDecimal:
    spin = CampoDecimal()
    spin.setDecimals(0)
    spin.setRange(minimum, maximum)
    spin.setValue(default)
    return spin


def _metric_spin(default: float, suffix: str) -> CampoDecimal:
    spin = CampoDecimal()
    spin.setRange(0, 10_000)
    spin.setDecimals(2)
    spin.setSuffix(suffix)
    spin.setValue(default)
    return spin


def _section_title(text: str) -> QLabel:
    label = QLabel(text)
    label.setStyleSheet("font-weight: bold; font-size: 14px; margin-top: 10px;")
    return label


def _step_intro(text: str) -> QLabel:
    label = QLabel(text)
    label.setObjectName("stepIntro")
    label.setWordWrap(True)
    return label


def _origin(row: dict) -> str:
    """« (marca, catálogo)»; el catálogo ya trae «(sin marca)» entre paréntesis."""
    brand = str(row.get("manufacturer", "")).strip("()")
    return f"   ({brand}, {row.get('origin', '')})"


def _describe_panel(row: dict) -> str:
    area = row.get("area_m2")
    efficiency = row.get("efficiency_pct")
    parts = [
        f"{num(row['stc_power_w'])} W", str(row.get("technology", "")),
        f"Voc {num(row['v_oc'], 1)} V · Isc {num(row['i_sc'], 2)} A · Vmp {num(row['v_mp'], 1)} V · Imp {num(row['i_mp'], 2)} A",
    ]
    if pd.notna(efficiency):
        parts.append(f"eficiencia {num(efficiency, 1)} %")
    if pd.notna(area):
        parts.append(f"{num(area, 2)} m²")
    return "  ·  ".join(p for p in parts if p) + _origin(row)


def _mppt_text(row: dict) -> str:
    n = row.get("n_mppt")
    try:
        n = int(n)
    except (TypeError, ValueError):
        return ""
    return f" en {n} MPPT ({num(row['mppt_current_a'], 1)} A c/u)" if n > 1 else ""


def _describe_inverter(row: dict) -> str:
    return (
        f"{num(row['pac_w'] / 1000, 2)} kW AC · {row.get('inverter_type', '')} · MPPT {num(row['mppt_low_v'])}–"
        f"{num(row['mppt_high_v'])} V · Vdc máx {num(row['vdc_max_v'])} V · Idc máx {num(row['idc_max_a'], 1)} A"
        f"{_mppt_text(row)} · "
        f"AC {num(row['vac_v'])} V" + _origin(row)
    )


def _years_suffix(spin) -> None:
    """Sufijo «año»/«años» según el valor (antes decía «1 años»)."""
    def update(value) -> None:
        spin.setSuffix(" año" if round(value) == 1 else " años")

    spin.valueChanged.connect(update)
    update(spin.value())


def _sub_form(title: str) -> tuple[QGroupBox, QFormLayout]:
    box = QGroupBox(title)
    box.setObjectName("subGroup")
    return box, QFormLayout(box)


def _prelim_card(caption: str, accent: bool = False) -> tuple[QFrame, QLabel, QLabel]:
    """Tarjeta del predimensionado: título chico, valor grande y un detalle."""
    card = QFrame()
    card.setObjectName("prelimCard")
    box = QVBoxLayout(card)
    box.setContentsMargins(14, 10, 14, 10)
    box.setSpacing(2)
    caption_label = QLabel(caption)
    caption_label.setObjectName("prelimCardCaption")
    value_label = QLabel("—")
    value_label.setObjectName("prelimCardValue")
    value_label.setProperty("accent", accent)
    detail_label = QLabel("")
    detail_label.setObjectName("prelimCardDetail")
    detail_label.setWordWrap(True)
    box.addWidget(caption_label)
    box.addWidget(value_label)
    box.addWidget(detail_label)
    return card, value_label, detail_label


def _wrap_scroll(widget: QWidget) -> QScrollArea:
    scroll = QScrollArea()
    scroll.setWidgetResizable(True)
    scroll.setWidget(widget)
    return scroll
