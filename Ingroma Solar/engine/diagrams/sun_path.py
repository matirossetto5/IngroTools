"""Diagrama de recorrido solar con los obstáculos cercanos: altura del sol
según su azimut en los solsticios y el equinoccio, mirando hacia el ecuador
(al norte en el hemisferio sur). Donde una curva pasa por detrás de un
obstáculo, ese día y a esa hora el obstáculo tapa el sol."""

from __future__ import annotations

from xml.sax.saxutils import escape

import numpy as np
import pandas as pd

from engine.climate.horizon import Obstacle
from engine.climate.solar_position import compute_solar_position
from engine.diagrams.charts import _GRID, _MUTED, _TEXT, PALETTE, _svg
from engine.models.site import Site
from engine.simulation.shading import obstacle_elevation_deg, obstacle_half_width_deg

WIDTH, HEIGHT = 720, 320
LEFT, RIGHT, TOP, BOTTOM = 40, 14, 34, 34
OBSTACLE_FILL = "#7b8794"
_DAYS = (
    ("21 de diciembre", "12-21", PALETTE[1]),
    ("Equinoccios", "03-20", PALETTE[2]),
    ("21 de junio", "06-21", PALETTE[0]),
)


def _center_azimuth(site: Site) -> float:
    """Azimut al que mira el diagrama: al norte en el hemisferio sur."""
    return 0.0 if site.latitude < 0 else 180.0


def _relative(azimuth, center: float):
    """Azimut relativo al centro del diagrama, en (-180, 180]: positivo hacia el este."""
    return ((np.asarray(azimuth, dtype=float) - center + 180.0) % 360.0) - 180.0


def _x(rel: float) -> float:
    return LEFT + (rel + 180.0) / 360.0 * (WIDTH - LEFT - RIGHT)


def _y(elevation: float) -> float:
    return TOP + (HEIGHT - TOP - BOTTOM) * (1 - elevation / 90.0)


def sun_path_svg(site: Site, obstacles: list[Obstacle], year: int = 2025) -> str:
    center = _center_azimuth(site)
    body: list[str] = []
    for elevation in range(0, 91, 15):
        y = _y(elevation)
        body.append(f'<line x1="{LEFT}" y1="{y:.1f}" x2="{WIDTH - RIGHT}" y2="{y:.1f}" stroke="{_GRID}"/>')
        body.append(f'<text x="{LEFT - 6}" y="{y + 4:.1f}" font-size="11" text-anchor="end" fill="{_MUTED}">{elevation}°</text>')
    names = {0: "N", 90: "E", 180: "S", 270: "O"}
    for rel in range(-180, 181, 45):
        x = _x(rel)
        body.append(f'<line x1="{x:.1f}" y1="{TOP}" x2="{x:.1f}" y2="{_y(0):.1f}" stroke="{_GRID}"/>')
        absolute = int((rel + center) % 360)
        label = names.get(absolute, f"{absolute}°")
        body.append(f'<text x="{x:.1f}" y="{HEIGHT - 14}" font-size="11" text-anchor="middle" fill="{_MUTED}">{label}</text>')

    for obstacle in obstacles:
        top = obstacle_elevation_deg(obstacle)
        half = obstacle_half_width_deg(obstacle)
        start = float(_relative(obstacle.azimuth_deg - half, center))
        end = start + 2 * half
        pieces = [(start, min(end, 180.0))] + ([(-180.0, end - 360.0)] if end > 180.0 else [])
        for a, b in pieces:
            x1, x2 = _x(a), _x(b)
            body.append(
                f'<rect x="{x1:.1f}" y="{_y(top):.1f}" width="{max(x2 - x1, 1.5):.1f}" '
                f'height="{_y(0) - _y(top):.1f}" fill="{OBSTACLE_FILL}" opacity="0.55">'
                f"<title>{escape(obstacle.name or 'Obstáculo')}: {top:.0f}° de alto</title></rect>"
            )
        if obstacle.name:
            mid = _x(float(_relative(obstacle.azimuth_deg, center)))
            body.append(
                f'<text x="{mid:.1f}" y="{_y(top) - 4:.1f}" font-size="11" text-anchor="middle" '
                f'fill="{_TEXT}">{escape(obstacle.name)}</text>'
            )

    legend_x = LEFT
    for label, month_day, color in _DAYS:
        times = pd.date_range(f"{year}-{month_day} 00:00", periods=24 * 6, freq="10min", tz=site.timezone)
        pos = compute_solar_position(site, times)
        up = pos["apparent_elevation"] > 0
        rel = _relative(pos["azimuth"], center)
        points, segments = [], []
        prev = None
        for r, e, is_up in zip(rel, pos["apparent_elevation"], up, strict=True):
            if not is_up or (prev is not None and abs(r - prev) > 180):
                if points:
                    segments.append(points)
                points = []
            if is_up:
                points.append(f"{_x(r):.1f},{_y(e):.1f}")
            prev = r
        if points:
            segments.append(points)
        for seg in segments:
            body.append(f'<polyline points="{" ".join(seg)}" fill="none" stroke="{color}" stroke-width="2.2"/>')
        hours = pos[up & (pos.index.minute == 0)]
        for t, row in hours.iterrows():
            x, y = _x(float(_relative(row["azimuth"], center))), _y(row["apparent_elevation"])
            body.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="2.4" fill="{color}"/>')
            if month_day == "12-21" and t.hour % 3 == 0:
                body.append(f'<text x="{x:.1f}" y="{y - 6:.1f}" font-size="10" text-anchor="middle" fill="{_MUTED}">{t.hour} h</text>')
        body.append(f'<rect x="{legend_x}" y="8" width="11" height="11" rx="2" fill="{color}"/>')
        body.append(f'<text x="{legend_x + 16}" y="17" font-size="12" fill="{_TEXT}">{label}</text>')
        legend_x += 16 + 7 * len(label) + 20
    if obstacles:
        body.append(f'<rect x="{legend_x}" y="8" width="11" height="11" rx="2" fill="{OBSTACLE_FILL}" opacity="0.55"/>')
        body.append(f'<text x="{legend_x + 16}" y="17" font-size="12" fill="{_TEXT}">Obstáculos</text>')
    return _svg(WIDTH, HEIGHT, "".join(body), "Recorrido del sol y obstáculos")
