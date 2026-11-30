"""Sombras de obstáculos cercanos (engine.simulation.shading)."""

import math

import pytest

from engine.climate.horizon import Obstacle
from engine.models import InstallationType
from engine.simulation import simulate_system
from engine.simulation.shading import compute_near_shading
from engine.sizing.system import size_system


def _sizing(weather, panel, inverter):
    return size_system(InstallationType.RESIDENTIAL, weather, panel, inverter, annual_consumption_kwh=6000)


def _energy(weather, sizing, panel, inverter, obstacles=None):
    result = simulate_system(weather, sizing, panel, inverter, obstacles=obstacles)
    return result.timeseries["ac_power_w"].sum()


def test_no_obstacles_means_no_shading(representative_year_weather):
    shading = compute_near_shading(representative_year_weather.solar_position(), [])
    assert shading.diffuse_factor == 1.0 and shading.beam_factor.min() == 1.0 and shading.shaded_hours == 0


def test_diffuse_loss_is_the_sky_fraction_hidden(representative_year_weather):
    # Un muro de 45° de alto tapa sen²(45°) = 50 % del cielo en los azimuts que cubre. Uno muy
    # ancho cubre a lo sumo media vuelta (25 % del cielo); dos, opuestos, la vuelta entera (50 %).
    solar = representative_year_weather.solar_position()
    north = Obstacle(azimuth_deg=0, height_m=10, distance_m=10, width_m=10_000)
    south = Obstacle(azimuth_deg=180, height_m=10, distance_m=10, width_m=10_000)
    assert compute_near_shading(solar, [north]).diffuse_factor == pytest.approx(0.75, abs=0.01)
    assert compute_near_shading(solar, [north, south]).diffuse_factor == pytest.approx(0.5, abs=0.01)


def test_obstacle_on_the_sun_side_costs_much_more_than_on_the_shade_side(
    representative_year_weather, sample_panel, sample_inverter
):
    w = representative_year_weather
    sizing = _sizing(w, sample_panel, sample_inverter)
    clear = _energy(w, sizing, sample_panel, sample_inverter)
    # En Rosario el sol va por el norte: un edificio al norte tapa mucho, uno al sur casi nada.
    north = [Obstacle(name="Edificio", azimuth_deg=0, height_m=12, distance_m=8, width_m=30)]
    south = [Obstacle(name="Edificio", azimuth_deg=180, height_m=12, distance_m=8, width_m=30)]
    loss_north = 1 - _energy(w, sizing, sample_panel, sample_inverter, north) / clear
    loss_south = 1 - _energy(w, sizing, sample_panel, sample_inverter, south) / clear
    assert loss_north > 0.15
    assert loss_south < 0.05
    assert loss_north > 4 * loss_south


def test_affected_fraction_scales_the_loss(representative_year_weather, sample_panel, sample_inverter):
    w = representative_year_weather
    sizing = _sizing(w, sample_panel, sample_inverter)
    clear = _energy(w, sizing, sample_panel, sample_inverter)
    tree = dict(name="Árbol", azimuth_deg=60, height_m=8, distance_m=6, width_m=6)
    full = 1 - _energy(w, sizing, sample_panel, sample_inverter, [Obstacle(**tree)]) / clear
    half = 1 - _energy(w, sizing, sample_panel, sample_inverter, [Obstacle(**tree, affected_fraction=0.5)]) / clear
    assert full > 0
    assert half == pytest.approx(full / 2, rel=0.15)


def test_sun_above_the_obstacle_is_not_shaded(representative_year_weather):
    low = [Obstacle(azimuth_deg=0, height_m=1, distance_m=50, width_m=200)]  # ~1° de alto
    shading = compute_near_shading(representative_year_weather.solar_position(), low)
    elevation = representative_year_weather.solar_position()["apparent_elevation"]
    assert (shading.beam_factor[elevation > math.degrees(math.atan2(1, 50)) + 0.01] == 1.0).all()
