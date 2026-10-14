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
    summarize_climate,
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


def test_vectorized_poa_matches_pvlib_isotropic(representative_year_weather):
    """La búsqueda vectorizada debe dar exactamente la irradiancia de pvlib."""
    import numpy as np
    from pvlib import irradiance

    from engine.climate.optimal_angle import _PoaGrid

    weather = representative_year_weather
    grid = _PoaGrid(weather)
    solar = weather.solar_position()
    for tilt, azimuth in ((0, 0), (25, 0), (40, 30), (75, 330), (90, 180)):
        expected = irradiance.get_total_irradiance(
            tilt, azimuth, solar["apparent_zenith"], solar["azimuth"],
            weather.data["dni"], weather.data["ghi"], weather.data["dhi"], model="isotropic",
        )["poa_global"].sum()
        ours = grid.poa_wh_m2(np.array([tilt]), azimuth).sum()
        assert ours == pytest.approx(expected, rel=1e-9)


def test_optimal_angle_is_cached_per_weather_series(representative_year_weather):
    first = find_optimal_tilt_azimuth(representative_year_weather)
    assert find_optimal_tilt_azimuth(representative_year_weather) is first


def test_worst_month_objective_favors_winter(representative_year_weather):
    annual = find_optimal_tilt_azimuth(representative_year_weather)
    winter = find_optimal_tilt_azimuth(representative_year_weather, objective="worst_month")
    assert winter.tilt_deg > annual.tilt_deg
    assert winter.worst_month_poa_kwh_m2_day is not None
    assert winter.annual_poa_kwh_m2 <= annual.annual_poa_kwh_m2
    with pytest.raises(ValueError):
        find_optimal_tilt_azimuth(representative_year_weather, objective="otro")


def test_summarize_climate_integrates_with_the_real_time_step(representative_year_weather):
    from engine.climate.weather import WeatherSeries

    coarse = summarize_climate(representative_year_weather)  # serie de 3 h
    hourly_data = representative_year_weather.data.resample("1h").interpolate()
    hourly = summarize_climate(WeatherSeries(hourly_data, "x", representative_year_weather.site))
    assert coarse.annual_ghi_kwh_m2 == pytest.approx(hourly.annual_ghi_kwh_m2, rel=0.05)


def test_pvgis_loader_accepts_old_and_new_pvlib_return_shapes(monkeypatch, representative_year_weather):
    from engine.climate import weather as weather_module

    data = representative_year_weather.data
    site = representative_year_weather.site
    monkeypatch.setattr(weather_module.iotools, "get_pvgis_tmy", lambda **_k: (data, {"meta": 1}))
    assert weather_module.load_pvgis_tmy(site).metadata == {"meta": 1}
    monkeypatch.setattr(weather_module.iotools, "get_pvgis_tmy", lambda **_k: (data, [1], {"inputs": 1}, {"meta": 2}))
    assert weather_module.load_pvgis_tmy(site).metadata == {"meta": 2}
