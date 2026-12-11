import pandas as pd
import pytest
from pvlib.location import Location

from engine.catalog import Battery, ComponentCatalog, Inverter
from engine.climate.weather import WeatherSeries
from engine.models import CountryCode, Site

ROSARIO = Site(
    name="Rosario",
    latitude=-32.9468,
    longitude=-60.6393,
    altitude_m=25,
    country=CountryCode.ARGENTINA,
)

KNOWN_PANEL_NAME = "Advance_Power_API_M310"  # mono-Si 72 celdas, ~310 Wp, Voc~45V


@pytest.fixture
def site_rosario() -> Site:
    return ROSARIO


@pytest.fixture(scope="session")
def representative_year_weather() -> WeatherSeries:
    """Año completo en cielo despejado a resolución de 3 horas: suficiente
    para que las sumas/promedios anuales y mensuales sean representativos,
    y rápido de generar en los tests de dimensionamiento."""
    location = Location(ROSARIO.latitude, ROSARIO.longitude, altitude=ROSARIO.altitude_m)
    times = pd.date_range("2024-01-01", "2025-01-01", freq="3h", tz="UTC", inclusive="left")
    df = location.get_clearsky(times)
    df["temp_air"] = 20.0
    df["wind_speed"] = 2.0
    return WeatherSeries(data=df, source="synthetic_annual_coarse", site=ROSARIO)


@pytest.fixture
def sample_panel():
    return ComponentCatalog().panels.get(KNOWN_PANEL_NAME)


@pytest.fixture
def sample_inverter(sample_panel) -> Inverter:
    """Inversor de prueba con ventana de tensión/corriente amplia, elegido
    para que el panel de prueba arme strings de varios paneles (a diferencia
    de algunos microinversores reales de la base CEC pensados para 1 panel)."""
    return Inverter(
        name="Test String Inverter 5kW",
        pac_max_w=5000,
        pdc0_w=5200,
        vdc0_v=360,
        pso_w=15,
        c0=0.0,
        c1=0.0,
        c2=0.0,
        c3=0.0,
        pnt_w=1.0,
        vdc_max_v=550,
        idc_max_a=20,
        mppt_low_v=80,
        mppt_high_v=500,
        vac_nominal_v=400,
    )


@pytest.fixture
def sample_battery() -> Battery:
    return Battery(
        name="Test LFP 5kWh",
        nominal_capacity_kwh=5,
        nominal_voltage_v=51.2,
        max_dod=0.9,
        max_charge_power_kw=2.5,
        max_discharge_power_kw=2.5,
    )


@pytest.fixture(autouse=True)
def _isolated_weather_cache(tmp_path_factory, monkeypatch):
    """Ningún test lee ni escribe el caché de clima real del usuario."""
    monkeypatch.setenv("INGROMA_SOLAR_CACHE_DIR", str(tmp_path_factory.mktemp("weather_cache")))
