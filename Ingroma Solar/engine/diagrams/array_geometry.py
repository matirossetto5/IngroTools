"""Geometría del arreglo para dibujarlo: cómo se ubican los paneles en filas
y columnas, a qué string pertenece cada uno y, para filas inclinadas sobre
techo plano o suelo, qué separación hace falta para que una fila no le haga
sombra a la siguiente al mediodía del solsticio de invierno.

Convención de azimut de pvlib (la de la app): 0° norte, 90° este, 180° sur."""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from enum import StrEnum


class DrawingMount(StrEnum):
    FLUSH = "flush"
    """Paralelo a la cubierta: los paneles siguen la pendiente del techo, filas pegadas."""
    RACKS = "racks"
    """Filas inclinadas sobre techo plano o suelo, separadas para no hacerse sombra."""


WINTER_SOLSTICE_DECLINATION_DEG = 23.45
PANEL_GAP_M = 0.02
FLUSH_ROW_GAP_M = 0.02
MIN_SUN_ELEVATION_DEG = 10.0
"""Piso de la altura solar para calcular la separación (latitudes muy altas)."""


@dataclass(frozen=True)
class PanelSlot:
    row: int
    col: int
    string_index: int
    position_in_string: int
    inverter_index: int = 0


@dataclass(frozen=True)
class InverterBlock:
    """Paneles de un inversor: un bloque rectangular de la grilla."""

    number: int
    row0: int
    col0: int
    rows: int
    cols: int
    n_strings: int
    panels_per_string: int


@dataclass
class ArrayLayout:
    rows: int
    cols: int
    slots: list[PanelSlot]
    panel_along_row_m: float
    """Lado del panel a lo largo de la fila (horizontal)."""
    panel_up_slope_m: float
    """Lado del panel en la pendiente (de la fila de abajo hacia arriba)."""
    tilt_deg: float
    azimuth_deg: float
    mount: DrawingMount
    row_pitch_m: float
    """Distancia horizontal entre el borde inferior de una fila y el de la siguiente."""
    n_strings: int
    panels_per_string: int
    winter_noon_elevation_deg: float
    blocks: list[InverterBlock] = field(default_factory=list)
    """Un bloque por inversor (vacío = un solo inversor, toda la grilla)."""

    @property
    def n_inverters(self) -> int:
        return max(1, len(self.blocks))

    @property
    def n_panels(self) -> int:
        return len(self.slots)

    @property
    def row_length_m(self) -> float:
        return self.cols * self.panel_along_row_m + (self.cols - 1) * PANEL_GAP_M

    @property
    def row_depth_m(self) -> float:
        """Proyección horizontal de una fila (en la dirección de la pendiente)."""
        return self.panel_up_slope_m * math.cos(math.radians(self.tilt_deg))

    @property
    def total_depth_m(self) -> float:
        return (self.rows - 1) * self.row_pitch_m + self.row_depth_m

    @property
    def free_gap_m(self) -> float:
        """Pasillo libre entre filas (0 en montaje paralelo a la cubierta)."""
        if self.mount == DrawingMount.FLUSH:
            return 0.0
        return max(0.0, self.row_pitch_m - self.row_depth_m)


def winter_noon_sun_elevation_deg(latitude: float) -> float:
    return max(MIN_SUN_ELEVATION_DEG, 90.0 - abs(latitude) - WINTER_SOLSTICE_DECLINATION_DEG)


def rack_row_pitch_m(panel_up_slope_m: float, tilt_deg: float, latitude: float) -> float:
    """Separación entre filas para que al mediodía del solsticio de invierno la
    sombra de una fila no llegue a la siguiente: L·cos β + L·sen β / tan h."""
    beta = math.radians(tilt_deg)
    h = math.radians(winter_noon_sun_elevation_deg(latitude))
    return panel_up_slope_m * math.cos(beta) + panel_up_slope_m * math.sin(beta) / math.tan(h)


def default_panels_per_row(n_panels: int, panels_per_string: int) -> int:
    """Una fila por string si el string es corto; si es largo, en dos filas."""
    if panels_per_string <= 14:
        return min(n_panels, panels_per_string)
    return math.ceil(panels_per_string / 2)


def build_array_layout(
    n_strings: int,
    panels_per_string: int,
    panel_length_m: float,
    panel_width_m: float,
    tilt_deg: float,
    azimuth_deg: float,
    latitude: float,
    orientation: str = "portrait",
    panels_per_row: int | None = None,
    mount: DrawingMount = DrawingMount.FLUSH,
) -> ArrayLayout:
    """Ubica `n_strings × panels_per_string` paneles en filas de
    `panels_per_row`, string tras string y en zigzag (como se cablean), con el
    lado largo del panel en la pendiente (`portrait`) o a lo largo de la fila."""
    if n_strings <= 0 or panels_per_string <= 0:
        raise ValueError("n_strings y panels_per_string deben ser positivos")
    if orientation not in ("portrait", "landscape"):
        raise ValueError("orientation debe ser 'portrait' o 'landscape'")
    n_panels = n_strings * panels_per_string
    cols = max(1, min(n_panels, panels_per_row or default_panels_per_row(n_panels, panels_per_string)))
    rows = math.ceil(n_panels / cols)
    along, up = (panel_width_m, panel_length_m) if orientation == "portrait" else (panel_length_m, panel_width_m)

    slots: list[PanelSlot] = []
    for k in range(n_panels):
        row, col = divmod(k, cols)
        if row % 2 == 1:
            col = cols - 1 - col  # zigzag: así se cablea un string que sigue en la fila de arriba
        slots.append(PanelSlot(row, col, k // panels_per_string, k % panels_per_string))

    tilt = max(0.0, min(90.0, float(tilt_deg)))
    if mount == DrawingMount.RACKS:
        pitch = rack_row_pitch_m(up, tilt, latitude)
    else:
        pitch = up * math.cos(math.radians(tilt)) + FLUSH_ROW_GAP_M
    return ArrayLayout(
        rows=rows, cols=cols, slots=slots, panel_along_row_m=along, panel_up_slope_m=up, tilt_deg=tilt,
        azimuth_deg=float(azimuth_deg) % 360, mount=mount, row_pitch_m=pitch, n_strings=n_strings,
        panels_per_string=panels_per_string, winter_noon_elevation_deg=winter_noon_sun_elevation_deg(latitude),
    )


def build_system_layout(
    groups: list[tuple[int, int, int]],
    panel_length_m: float,
    panel_width_m: float,
    tilt_deg: float,
    azimuth_deg: float,
    latitude: float,
    orientation: str = "portrait",
    panels_per_row: int | None = None,
    mount: DrawingMount = DrawingMount.FLUSH,
) -> ArrayLayout:
    """Todo el sistema: `groups` es (strings por inversor, paneles por string,
    cantidad de inversores) de cada grupo de inversores iguales. Cada inversor
    es un bloque de la grilla, con una fila y una columna libres entre bloques
    (pasillo de servicio). Los bloques se acomodan para que el conjunto quede
    más ancho que profundo, como suele ser un techo o un terreno."""
    if not groups or any(count <= 0 for _, _, count in groups):
        raise ValueError("Hace falta al menos un grupo con un inversor")
    blocks_cfg = [(n_strings, pps) for n_strings, pps, count in groups for _ in range(count)]
    singles = [
        build_array_layout(n_strings, pps, panel_length_m, panel_width_m, tilt_deg, azimuth_deg, latitude,
                           orientation, panels_per_row, mount)
        for n_strings, pps in blocks_cfg
    ]
    base = singles[0]
    if len(singles) == 1:
        block = InverterBlock(1, 0, 0, base.rows, base.cols, base.n_strings, base.panels_per_string)
        base.blocks = [block]
        return base
    max_rows = max(layout.rows for layout in singles)
    max_cols = max(layout.cols for layout in singles)
    n = len(singles)
    cell_length = (max_cols + 1) * base.panel_along_row_m
    cell_depth = (max_rows + 1) * (base.row_pitch_m if mount == DrawingMount.RACKS else base.panel_up_slope_m)
    per_line = max(1, min(n, round(math.sqrt(2.0 * n * cell_depth / cell_length))))
    slots: list[PanelSlot] = []
    blocks: list[InverterBlock] = []
    string_offset = 0
    for b, layout in enumerate(singles):
        line, column = divmod(b, per_line)
        row0, col0 = line * (max_rows + 1), column * (max_cols + 1)
        blocks.append(InverterBlock(b + 1, row0, col0, layout.rows, layout.cols, layout.n_strings,
                                    layout.panels_per_string))
        for slot in layout.slots:
            slots.append(PanelSlot(row0 + slot.row, col0 + slot.col, string_offset + slot.string_index,
                                   slot.position_in_string, b))
        string_offset += layout.n_strings
    lines = math.ceil(n / per_line)
    return ArrayLayout(
        rows=lines * (max_rows + 1) - 1, cols=min(n, per_line) * (max_cols + 1) - 1, slots=slots,
        panel_along_row_m=base.panel_along_row_m, panel_up_slope_m=base.panel_up_slope_m, tilt_deg=base.tilt_deg,
        azimuth_deg=base.azimuth_deg, mount=mount, row_pitch_m=base.row_pitch_m, n_strings=string_offset,
        panels_per_string=max(layout.panels_per_string for layout in singles),
        winter_noon_elevation_deg=base.winter_noon_elevation_deg, blocks=blocks,
    )
