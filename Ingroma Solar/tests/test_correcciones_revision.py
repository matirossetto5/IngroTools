"""Regresiones de la revisión de octubre de 2026 (cada test falla con el código anterior)."""

import math
import sqlite3

import numpy as np
import pytest

from engine.catalog.cabling import ProtectionDevice, ProtectionType
from engine.catalog.panel import vmp_temperature_coefficient
from engine.electrical import recommend_reference_protections, select_protection_device
from engine.financial.metrics import compute_discounted_payback_years, compute_simple_payback_years
from engine.models import CountryCode, InstallationType, Project, Site
from engine.regulations import DesignContext, get_regulation_package
from engine.sizing.string_config import StringConfiguration, compute_string_limits
from engine.storage.repository import SCHEMA_VERSION, ProjectRepository, SchemaTooNewError


# --- payback con anticipo 0 % ---------------------------------------------------
def test_payback_no_es_cero_si_el_primer_flujo_es_cero_y_siguen_negativos():
    # Todo financiado: año 0 = 0, cinco años de cuotas > ahorro, luego ahorro neto.
    flujos = [0.0] + [-2000.0] * 5 + [1900.0] * 20
    pb = compute_simple_payback_years(flujos)
    assert pb is not None and pb > 5
    assert compute_discounted_payback_years(flujos, 0.10) > 5


def test_payback_de_proyecto_normal_no_cambia():
    assert compute_simple_payback_years([-1000.0, 400.0, 400.0, 400.0]) == pytest.approx(2.5)
    assert compute_simple_payback_years([-1000.0, 100.0, 100.0]) is None


def test_payback_cero_solo_si_nunca_hubo_inversion():
    assert compute_simple_payback_years([100.0, 50.0, 50.0]) == 0.0


# --- coeficiente de temperatura de Vmp -------------------------------------------
def test_beta_vmp_es_mas_negativo_que_beta_voc_en_silicio(sample_panel):
    assert sample_panel.beta_vmp < sample_panel.beta_oc < 0
    # Pmp = Vmp·Imp  =>  γ ≈ β_Vmp/Vmp + α_Isc/Isc
    gamma = sample_panel.beta_vmp / sample_panel.v_mp_ref + sample_panel.alpha_sc / sample_panel.i_sc_ref
    assert gamma * 100 == pytest.approx(sample_panel.gamma_r, rel=1e-9)


def test_vmp_temperature_coefficient_usa_voc_si_faltan_datos_y_funciona_vectorizado():
    assert vmp_temperature_coefficient(36.0, 9.0, 0.004, float("nan"), -0.15) == pytest.approx(-0.15)
    r = vmp_temperature_coefficient(np.array([36.0, 36.0]), np.array([9.0, 9.0]), np.array([0.004, 0.004]),
                                    np.array([-0.40, float("nan")]), np.array([-0.10, -0.10]))
    assert r[0] < -0.10 and r[1] == pytest.approx(-0.10)


def test_string_minimo_usa_vmp_en_caliente_real(sample_panel, sample_inverter):
    """Con β_Voc para Vmp el string mínimo quedaba corto: en caliente no alcanzaba el piso MPPT."""
    t_max = 70.0
    vmp_hot_viejo = sample_panel.v_mp_ref + sample_panel.beta_oc * (t_max - 25.0)      # código anterior
    vmp_hot_real = sample_panel.v_mp_ref + sample_panel.beta_vmp * (t_max - 25.0)
    assert vmp_hot_real < vmp_hot_viejo
    # piso MPPT justo en lo que 8 paneles alcanzaban con el coeficiente de Voc
    inv = sample_inverter.model_copy(update={"mppt_low_v": 8 * vmp_hot_viejo})
    limites = compute_string_limits(sample_panel, inv)
    assert limites.min_panels_per_string == 9                       # antes: 8 (quedaba bajo el piso en verano)
    assert limites.min_panels_per_string * vmp_hot_real >= inv.mppt_low_v
    assert 8 * vmp_hot_real < inv.mppt_low_v


# --- selección de protecciones con datos faltantes ---------------------------------
def test_dispositivo_sin_tension_no_se_elige_si_se_pide_tension():
    sin_dato = ProtectionDevice(name="Fusible sin tensión", protection_type=ProtectionType.FUSE, rated_current_a=16)
    con_dato = ProtectionDevice(name="Fusible 1000 V", protection_type=ProtectionType.FUSE,
                                rated_current_a=20, rated_voltage_v=1000)
    elegido = select_protection_device([sin_dato, con_dato], ProtectionType.FUSE, 15, required_voltage_v=1000)
    assert elegido.name == "Fusible 1000 V"
    with pytest.raises(ValueError):
        select_protection_device([sin_dato], ProtectionType.FUSE, 15, required_voltage_v=1000)
    # sin requisito de tensión, el dispositivo sin dato sigue siendo válido
    assert select_protection_device([sin_dato], ProtectionType.FUSE, 15).name == "Fusible sin tensión"


def test_dispositivo_sin_poder_de_corte_no_se_elige_si_se_pide():
    d = ProtectionDevice(name="Térmica", protection_type=ProtectionType.CIRCUIT_BREAKER, rated_current_a=25, rated_voltage_v=400)
    with pytest.raises(ValueError):
        select_protection_device([d], ProtectionType.CIRCUIT_BREAKER, 20, required_breaking_capacity_ka=6)


# --- cumplimiento sin lista de protecciones ----------------------------------------
def _ctx(**kw):
    site = Site(name="s", latitude=-32.9, longitude=-60.6, country=CountryCode.ARGENTINA)
    proj = Project(name="p", installation_type=InstallationType.RESIDENTIAL, site=site)
    return DesignContext(project=proj, array_kwp=kw.pop("kwp", 12.0), **kw)


def test_sin_lista_de_protecciones_es_una_advertencia_no_un_error_falso():
    ctx = _ctx(string_configuration=StringConfiguration(8, 3, 24), protections_specified=False)
    issues = get_regulation_package(CountryCode.ARGENTINA).check_compliance(ctx)
    codigos = [i.code for i in issues]
    assert "ar_protections_not_specified" in codigos
    assert "ar_missing_string_fuse" not in codigos
    aviso = next(i for i in issues if i.code == "ar_protections_not_specified")
    assert aviso.severity == "warning" and "fusible por string" in aviso.message and "DPS" in aviso.message


def test_con_lista_explicita_sigue_marcando_el_fusible_faltante():
    ctx = _ctx(string_configuration=StringConfiguration(8, 3, 24))      # protections_specified=True
    codigos = [i.code for i in get_regulation_package(CountryCode.ARGENTINA).check_compliance(ctx)]
    assert "ar_missing_string_fuse" in codigos and "ar_protections_not_specified" not in codigos


def test_protecciones_de_referencia():
    r = recommend_reference_protections(i_sc_module_a=9.0, strings_per_mppt=3,
                                        inverter_ac_power_w=10000.0, inverter_ac_voltage_v=400.0)
    assert r.string_fuse_a == 16.0                      # 9·1,5625 = 14,06 -> 16 A
    assert r.max_dc_short_circuit_a == pytest.approx(9.0 * 3 * 1.25)
    assert r.ac_phases == 3 and r.ac_nominal_current_a == pytest.approx(10000 / (math.sqrt(3) * 400))
    assert r.ac_breaker_a == 20.0                       # 14,43 A · 1,25 = 18,0 -> 20 A
    mono = recommend_reference_protections(9.0, 2, 3000.0, 230.0)
    assert mono.string_fuse_a is None and mono.ac_phases == 1
    assert mono.ac_breaker_a == 20.0                    # 13,04 A · 1,25 = 16,3 -> 20 A


# --- orientación parcial -----------------------------------------------------------
def test_inclinacion_sin_azimut_se_rechaza(representative_year_weather, sample_panel, sample_inverter):
    from engine.sizing.system import size_system
    with pytest.raises(ValueError, match="juntos"):
        size_system(InstallationType.COMMERCIAL_INDUSTRIAL, representative_year_weather, sample_panel,
                    sample_inverter, annual_consumption_kwh=20000, tilt_deg=30.0)
    with pytest.raises(ValueError, match="juntos"):
        size_system(InstallationType.COMMERCIAL_INDUSTRIAL, representative_year_weather, sample_panel,
                    sample_inverter, annual_consumption_kwh=20000, azimuth_deg=0.0)


# --- esquema de la base ------------------------------------------------------------
def test_el_repositorio_sella_la_version_del_esquema(tmp_path):
    ruta = tmp_path / "p.db"
    with ProjectRepository(ruta):
        pass
    assert sqlite3.connect(ruta).execute("PRAGMA user_version").fetchone()[0] == SCHEMA_VERSION


def test_base_de_una_version_mas_nueva_se_rechaza_con_mensaje(tmp_path):
    ruta = tmp_path / "p.db"
    con = sqlite3.connect(ruta)
    con.execute(f"PRAGMA user_version = {SCHEMA_VERSION + 1}")
    con.commit()
    con.close()
    with pytest.raises(SchemaTooNewError, match="más nueva"):
        ProjectRepository(ruta)


def test_base_vieja_sin_version_se_migra(tmp_path):
    ruta = tmp_path / "viejo.db"
    with ProjectRepository(ruta):
        pass
    con = sqlite3.connect(ruta)
    con.execute("PRAGMA user_version = 0")
    con.commit()
    con.close()
    with ProjectRepository(ruta):
        pass
    assert sqlite3.connect(ruta).execute("PRAGMA user_version").fetchone()[0] == SCHEMA_VERSION
