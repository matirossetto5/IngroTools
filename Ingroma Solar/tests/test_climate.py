import pandas as pd
import pytest
from pvlib.location import Location

from engine.climate import (
    WeatherSeries,
    compute_solar_position,
    find_optimal_tilt_azimuth,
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
    weather = load_custom_tmy(csv_path, ROSARIO, require_full_year=False)
    assert weather.source.startswith("custom:")
    assert len(weather.data) == 2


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
    assert weather_module.load_pvgis_tmy(site, use_cache=False).metadata == {"meta": 1}
    monkeypatch.setattr(weather_module.iotools, "get_pvgis_tmy", lambda **_k: (data, [1], {"inputs": 1}, {"meta": 2}))
    assert weather_module.load_pvgis_tmy(site, use_cache=False).metadata == {"meta": 2}


# --- caché en disco del TMY de PVGIS -------------------------------


def _count_downloads(monkeypatch, data):
    from engine.climate import weather as weather_module

    calls = []

    def fake(**kwargs):
        calls.append(kwargs)
        return data, {"meta": 1}

    monkeypatch.setattr(weather_module.iotools, "get_pvgis_tmy", fake)
    return calls


def test_pvgis_tmy_is_cached_and_reused_without_network(monkeypatch, representative_year_weather):
    from engine.climate import weather as weather_module

    data, site = representative_year_weather.data, representative_year_weather.site
    calls = _count_downloads(monkeypatch, data)
    first = weather_module.load_pvgis_tmy(site)
    assert len(calls) == 1 and first.metadata.get("cache") != "hit"

    def offline(**_k):
        raise ConnectionError("sin internet")

    monkeypatch.setattr(weather_module.iotools, "get_pvgis_tmy", offline)
    second = weather_module.load_pvgis_tmy(site)
    assert second.metadata["cache"] == "hit"
    pd.testing.assert_frame_equal(second.data, first.data)
    assert summarize_climate(second) == summarize_climate(first)


def test_pvgis_cache_key_rounds_location_to_about_one_km(monkeypatch, representative_year_weather):
    from engine.climate import weather as weather_module

    data, site = representative_year_weather.data, representative_year_weather.site
    calls = _count_downloads(monkeypatch, data)
    weather_module.load_pvgis_tmy(site)
    near = site.model_copy(update={"latitude": site.latitude + 0.001, "longitude": site.longitude - 0.001})
    far = site.model_copy(update={"latitude": site.latitude + 0.05})
    weather_module.load_pvgis_tmy(near)
    assert len(calls) == 1
    weather_module.load_pvgis_tmy(far)
    assert len(calls) == 2


def test_pvgis_corrupt_cache_is_redownloaded_and_use_cache_false_skips_it(monkeypatch, representative_year_weather):
    from engine.climate import weather as weather_module

    data, site = representative_year_weather.data, representative_year_weather.site
    calls = _count_downloads(monkeypatch, data)
    weather_module.load_pvgis_tmy(site)
    path = weather_module._pvgis_cache_path(site, weather_module.default_cache_dir())
    path.write_bytes(b"no es un pickle")
    weather_module.load_pvgis_tmy(site)
    assert len(calls) == 2
    weather_module.load_pvgis_tmy(site, use_cache=False)
    assert len(calls) == 3


def test_pvgis_unwritable_cache_does_not_break_loading(monkeypatch, tmp_path, representative_year_weather):
    from engine.climate import weather as weather_module

    data, site = representative_year_weather.data, representative_year_weather.site
    _count_downloads(monkeypatch, data)
    blocker = tmp_path / "archivo"
    blocker.write_text("x")  # una carpeta de caché que en realidad es un archivo
    assert weather_module.load_pvgis_tmy(site, cache_dir=blocker / "sub").source == "pvgis_tmy"


# --- TMY propio con zona horaria -----------------------------------


def _write_local_year_csv(path, site, tz="America/Argentina/Buenos_Aires", year=2023, drop_cols=()):
    """CSV de un año con el cielo despejado calculado en UTC pero escrito en hora local."""
    utc = pd.date_range(f"{year}-01-01", f"{year + 1}-01-01", freq="1h", tz="UTC", inclusive="left")
    clear = Location(site.latitude, site.longitude, altitude=site.altitude_m).get_clearsky(utc)
    df = clear[["ghi", "dni", "dhi"]].copy()
    df["temp_air"] = 20.0
    df["wind_speed"] = 2.0
    df.index = utc.tz_convert(tz).tz_localize(None)
    df.index.name = "time"
    df = df.drop(columns=list(drop_cols))
    df.to_csv(path)
    return clear


def test_custom_tmy_in_local_time_does_not_shift_the_sun_3_hours(tmp_path):
    from engine.climate import load_custom_tmy

    clear = _write_local_year_csv(tmp_path / "tmy.csv", ROSARIO)
    weather = load_custom_tmy(tmp_path / "tmy.csv", ROSARIO)  # zona por defecto: Buenos Aires
    assert str(weather.data.index.tz) == "UTC"
    assert weather.metadata["timezone"] == "America/Argentina/Buenos_Aires"
    pd.testing.assert_series_equal(weather.data["ghi"], clear["ghi"], check_freq=False, check_names=False, atol=1e-6)
    # el máximo diario de irradiancia cae cerca del mediodía solar (≈15:00 UTC en Rosario), no 3 h corrido
    peak_hour_utc = weather.data["ghi"].groupby(weather.data.index.hour).mean().idxmax()
    assert peak_hour_utc in (15, 16)


def test_custom_tmy_explicit_timezone_changes_the_conversion(tmp_path):
    from engine.climate import load_custom_tmy

    _write_local_year_csv(tmp_path / "tmy.csv", ROSARIO)
    as_utc = load_custom_tmy(tmp_path / "tmy.csv", ROSARIO, timezone="UTC")
    as_local = load_custom_tmy(tmp_path / "tmy.csv", ROSARIO)
    assert as_utc.data.index[0] != as_local.data.index[0]
    assert (as_local.data.index[0] - as_utc.data.index[0]) == pd.Timedelta(hours=3)


def test_custom_tmy_rejects_missing_columns(tmp_path):
    from engine.climate import WeatherFileError, load_custom_tmy

    _write_local_year_csv(tmp_path / "tmy.csv", ROSARIO, drop_cols=("dni",))
    with pytest.raises(WeatherFileError, match="Faltan columnas"):
        load_custom_tmy(tmp_path / "tmy.csv", ROSARIO)


def test_custom_tmy_rejects_partial_year_bad_units_gaps_duplicates_and_bad_timezone(tmp_path):
    from engine.climate import WeatherFileError, load_custom_tmy

    path = tmp_path / "tmy.csv"
    _write_local_year_csv(path, ROSARIO)
    full = pd.read_csv(path)

    full.iloc[:4000].to_csv(path, index=False)
    with pytest.raises(WeatherFileError, match="año completo"):
        load_custom_tmy(path, ROSARIO)
    assert len(load_custom_tmy(path, ROSARIO, require_full_year=False).data) == 4000

    bad = full.copy()
    bad.loc[10, "ghi"] = 90000
    bad.to_csv(path, index=False)
    with pytest.raises(WeatherFileError, match="unidades"):
        load_custom_tmy(path, ROSARIO)

    bad = full.copy()
    bad.loc[5, "temp_air"] = None
    bad.to_csv(path, index=False)
    with pytest.raises(WeatherFileError, match="vacíos"):
        load_custom_tmy(path, ROSARIO)

    bad = full.copy()
    bad.loc[7, "time"] = bad.loc[6, "time"]
    bad.to_csv(path, index=False)
    with pytest.raises(WeatherFileError, match="repetidas"):
        load_custom_tmy(path, ROSARIO)

    full.to_csv(path, index=False)
    with pytest.raises(WeatherFileError, match="Zona horaria"):
        load_custom_tmy(path, ROSARIO, timezone="Marte/Olympus")


# --- NASA POWER como fuente alternativa y comparación ---------------


def _nasa_year(site, year, ghi_scale=1.0, temp=20.0):
    """Lo que devolvería iotools.get_nasa_power para un año: horario, UTC."""
    times = pd.date_range(f"{year}-01-01", f"{year + 1}-01-01", freq="1h", tz="UTC", inclusive="left")
    df = Location(site.latitude, site.longitude, altitude=site.altitude_m).get_clearsky(times)
    df["ghi"] *= ghi_scale
    df["temp_air"] = temp
    df["wind_speed"] = 3.0
    return df


def test_nasa_typical_year_averages_years_drops_leap_day_and_is_cached(monkeypatch):
    from engine.climate import weather as weather_module

    scales = {2022: 0.9, 2023: 1.0, 2024: 1.1}  # 2024 es bisiesto
    calls = []

    def fake(latitude, longitude, start, end, parameters):
        calls.append(start.year)
        return _nasa_year(ROSARIO, start.year, ghi_scale=scales[start.year]), {"src": "nasa"}

    monkeypatch.setattr(weather_module.iotools, "get_nasa_power", fake)
    weather = weather_module.load_nasa_power_tmy(ROSARIO, years=3, last_year=2024)
    assert calls == [2022, 2023, 2024]
    assert weather.source == "nasa_power" and weather.metadata["years"] == "2022-2024"
    assert len(weather.data) == 8760 and str(weather.data.index.tz) == "UTC"
    # el promedio de 0.9, 1.0 y 1.1 es el cielo despejado sin escalar
    base = _nasa_year(ROSARIO, 2023).set_index(weather.data.index)
    assert weather.data["ghi"].sum() == pytest.approx(base["ghi"].sum(), rel=2e-3)
    # cada dato es el promedio de su hora: va a la mitad, no al comienzo
    assert set(weather.data.index.minute) == {30}

    def offline(**_k):
        raise ConnectionError("sin internet")

    monkeypatch.setattr(weather_module.iotools, "get_nasa_power", offline)
    again = weather_module.load_nasa_power_tmy(ROSARIO, years=3, last_year=2024)
    assert again.metadata["cache"] == "hit" and len(calls) == 3


def test_nasa_data_is_placed_where_the_sun_was(monkeypatch):
    """NASA rotula cada promedio con el comienzo de su hora. Con el cielo despejado promediado
    así, el pico de radiación tiene que caer con el sol más alto, no media hora antes."""
    from engine.climate import weather as weather_module

    def hourly_means(latitude, longitude, start, end, parameters):
        fine = pd.date_range(f"{start.year}-01-01 00:05", f"{start.year + 1}-01-01", freq="10min", tz="UTC")
        sky = Location(ROSARIO.latitude, ROSARIO.longitude, altitude=ROSARIO.altitude_m).get_clearsky(
            fine, model="haurwitz")
        frame = sky.reindex(columns=["ghi"]).resample("1h", label="left", closed="left").mean()
        frame["dni"], frame["dhi"], frame["temp_air"], frame["wind_speed"] = 0.0, frame["ghi"], 20.0, 3.0
        return frame, {}

    monkeypatch.setattr(weather_module.iotools, "get_nasa_power", hourly_means)
    weather = weather_module.load_nasa_power_tmy(ROSARIO, years=1, last_year=2023, use_cache=False)
    sky = Location(ROSARIO.latitude, ROSARIO.longitude, altitude=ROSARIO.altitude_m).get_clearsky(
        weather.data.index, model="haurwitz")["ghi"]
    summer, winter = weather.data["ghi"]["2023-01"], weather.data["ghi"]["2023-07"]
    for month in (summer, winter):
        by_hour = month.groupby(month.index.hour).mean()
        expected = sky.loc[month.index].groupby(month.index.hour).mean()
        # las horas de salida y puesta del sol no son simétricas: se miran las del medio del día
        assert (by_hour / expected).loc[13:19].tolist() == pytest.approx([1.0] * 7, abs=0.02)


def test_nasa_incomplete_data_raises_clear_error(monkeypatch):
    from engine.climate import WeatherFileError
    from engine.climate import weather as weather_module

    monkeypatch.setattr(
        weather_module.iotools,
        "get_nasa_power",
        lambda **k: (_nasa_year(ROSARIO, k["start"].year).iloc[:5000], {}),
    )
    with pytest.raises(WeatherFileError, match="incompletos"):
        weather_module.load_nasa_power_tmy(ROSARIO, years=1, last_year=2023, use_cache=False)


def test_compare_climate_sources_reports_percent_difference(representative_year_weather):
    from engine.climate import compare_climate_sources

    ref = representative_year_weather
    scaled = ref.data.copy()
    scaled["ghi"] *= 1.08
    scaled["temp_air"] += 1.5
    other = WeatherSeries(data=scaled, source="nasa_power", site=ref.site)
    comparison = compare_climate_sources(ref, other)
    assert comparison.ghi_diff_pct == pytest.approx(8.0, abs=1e-6)
    assert comparison.dni_diff_pct == pytest.approx(0.0, abs=1e-9)
    assert comparison.temp_diff_c == pytest.approx(1.5)
    assert (comparison.reference_source, comparison.other_source) == (ref.source, "nasa_power")
