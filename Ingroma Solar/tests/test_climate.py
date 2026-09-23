import pandas as pd
import pytest
from pvlib.location import Location

from engine.climate import (
    HorizonProfile,
    Obstacle,
    WeatherSeries,
    apply_horizon_shading,
    compute_solar_position,
    find_optimal_tilt_azimuth,
    horizon_from_obstacles,
    load_custom_tmy,
)
from engine.models import CountryCode, Site

ROSARIO = Site(
    name="Rosario",
    latitude=-32.9468,
    longitude=-60.6393,
    altitude_m=25,
    country=CountryCode.ARGENTINA,
)


def _synthetic_weather(site: Site, days: int = 3) -> WeatherSeries:
    times = pd.date_range("2024-06-15", periods=24 * days, freq="h", tz="UTC")
    location = Location(site.latitude, site.longitude, altitude=site.altitude_m)
    clearsky = location.get_clearsky(times)
    df = clearsky.rename(columns={"ghi": "ghi", "dni": "dni", "dhi": "dhi"})
    df["temp_air"] = 20.0
    df["wind_speed"] = 2.0
    return WeatherSeries(data=df, source="synthetic", site=site)


# --- solar position -----------------------------------------------------


def test_solar_position_has_expected_columns():
    times = pd.date_range("2024-06-15", periods=24, freq="h", tz="UTC")
    pos = compute_solar_position(ROSARIO, times)
    assert {"apparent_zenith", "elevation", "azimuth"}.issubset(pos.columns)
    assert len(pos) == 24


def test_solar_position_max_elevation_is_plausible_for_winter_in_southern_hemisphere():
    times = pd.date_range("2024-06-15", periods=24, freq="h", tz="UTC")
    pos = compute_solar_position(ROSARIO, times)
    # Invierno en el hemisferio sur: el sol no debería pasar de ~40° de elevación en Rosario.
    assert 0 < pos["apparent_elevation"].max() < 45


# --- weather series -------------------------------------------------------


def test_weather_series_rejects_missing_columns():
    df = pd.DataFrame(
        {"ghi": [100, 200]},
        index=pd.date_range("2024-01-01", periods=2, freq="h"),
    )
    with pytest.raises(ValueError):
        WeatherSeries(data=df, source="test", site=ROSARIO)


def test_weather_series_rejects_non_datetime_index():
    df = pd.DataFrame(
        {c: [0, 0] for c in ("ghi", "dni", "dhi", "temp_air", "wind_speed")},
        index=[0, 1],
    )
    with pytest.raises(TypeError):
        WeatherSeries(data=df, source="test", site=ROSARIO)


def test_load_custom_tmy(tmp_path):
    csv_path = tmp_path / "custom_tmy.csv"
    csv_path.write_text(
        "time,ghi,dni,dhi,temp_air,wind_speed\n"
        "2024-01-01 12:00,800,600,150,28,3\n"
        "2024-01-01 13:00,750,580,140,29,3\n"
    )
    weather = load_custom_tmy(csv_path, ROSARIO)
    assert weather.source.startswith("custom:")
    assert len(weather.data) == 2


# --- horizon / sombreado ---------------------------------------------------


def test_horizon_from_obstacles_blocks_expected_azimuth():
    obstacle = Obstacle(name="Edificio vecino", azimuth_deg=90, height_m=20, distance_m=10)
    horizon = horizon_from_obstacles([obstacle])
    assert horizon.elevation_at(90) == pytest.approx(63.43, abs=0.5)
    assert horizon.elevation_at(270) == pytest.approx(0.0, abs=0.1)


def test_apply_horizon_shading_flags_low_sun_behind_obstacle():
    solar_position = pd.DataFrame(
        {
            "apparent_elevation": [10.0, 50.0],
            "azimuth": [90.0, 90.0],
        },
        index=pd.date_range("2024-01-01 08:00", periods=2, freq="h"),
    )
    horizon = HorizonProfile(elevation_by_azimuth=pd.Series({0: 0.0, 90: 30.0, 180: 0.0, 270: 0.0}))
    shaded = apply_horizon_shading(solar_position, horizon)
    assert shaded.tolist() == [True, False]


# --- ángulo óptimo ----------------------------------------------------------


def test_find_optimal_tilt_azimuth_returns_plausible_result():
    weather = _synthetic_weather(ROSARIO, days=3)
    result = find_optimal_tilt_azimuth(
        weather,
        tilt_range=(0.0, 60.0, 20.0),
        azimuth_span_deg=20.0,
        azimuth_step_deg=20.0,
        refine=False,
    )
    assert 0.0 <= result.tilt_deg <= 60.0
    # Rosario está en el hemisferio sur: la orientación óptima mira al norte (azimut ~0/360).
    assert result.azimuth_deg <= 20.0 or result.azimuth_deg >= 340.0
    assert result.annual_poa_kwh_m2 > 0
