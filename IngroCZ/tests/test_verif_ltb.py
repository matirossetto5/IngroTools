"""
Tests de `ingrocz/verif_ltb.py` (C.3.1.2.1 general + C.3.1.4 abulonada +
C.3.1.3 factor R).

Sin ejemplos de aplicación de CIRSOC 303, la validación se apoya en:
  - Continuidad/monotonía de la fórmula de Fc (igual estrategia que
    `test_verif_corte.py` para Fv).
  - Un caso límite MUY fuerte y exacto: con longitud no arriostrada
    tendiendo a 0, C.3.1.2.1 debe reducirse EXACTAMENTE a C.3.1.1 (sección
    arriostrada) — mismo Se/Sc, mismo Mn — porque ambos artículos calculan
    la sección efectiva a f=Fy en ese límite (Fe>=2,78Fy dispara Fc=Fy).
    Esto cruza dos módulos independientes (`verif_flexion.py` y
    `verif_ltb.py`) sin compartir código de cálculo, y por eso es una
    validación real, no una tautología.
  - Tabla C.3-1 (factor R): valores de tabla en los bordes de rango.
"""
import pytest

from ingrocz.dominio import Acero, PerfilCZ, GeometriaPortico, Solape
from ingrocz.catalogo import CATALOGO_C, CATALOGO_Z
from ingrocz.seccion_calculo import SeccionCalculo
from ingrocz.verif_flexion import resistencia_nominal_flexion
from ingrocz.seccion_efectiva import propiedades_efectivas_flexion
from ingrocz.verif_ltb import (
    tension_elastica_critica_Fe, tension_critica_Fc, resistencia_nominal_ltb,
    verificar_ltb, verificar_ltb_ala_comprimida_abulonada,
    factor_R, verificar_limites_R,
    verificar_flexion_ala_traccionada_R,
)

ACERO = Acero(Fy=23.5, Fu=41.0)


def _perfil_c():
    return CATALOGO_C[0].a_perfil_cz(ACERO)


def _perfil_z():
    return CATALOGO_Z[0].a_perfil_cz(ACERO)


# ---------------------------------------------------------------------------
#  Fc: continuidad y límites
# ---------------------------------------------------------------------------
def test_Fc_nunca_supera_Fy():
    Fy = 23.5
    for Fe in (1.0, 5.0, 13.0, 20.0, 65.0, 1000.0):
        assert tension_critica_Fc(Fe, Fy) <= Fy + 1e-9


def test_Fc_igual_Fe_para_Fe_chico():
    Fy = 23.5
    Fe = 0.3 * Fy
    assert tension_critica_Fc(Fe, Fy) == pytest.approx(Fe)


def test_Fc_igual_Fy_para_Fe_grande():
    Fy = 23.5
    Fe = 5.0 * Fy
    assert tension_critica_Fc(Fe, Fy) == pytest.approx(Fy)


def test_Fc_continuo_en_los_bordes():
    Fy = 23.5
    for frontera in (2.78, 0.56):
        Fe = frontera * Fy
        f_abajo = tension_critica_Fc(Fe * 0.999999, Fy)
        f_arriba = tension_critica_Fc(Fe * 1.000001, Fy)
        assert f_abajo == pytest.approx(f_arriba, rel=1e-4)


# ---------------------------------------------------------------------------
#  Fe: sanity física
# ---------------------------------------------------------------------------
def test_Fe_decrece_con_longitud_no_arriostrada():
    perfil = _perfil_c()
    Fe_corta = tension_elastica_critica_Fe(perfil, "superior", ky=1.0, Ly=100.0, kt=1.0, Lt=100.0)
    Fe_larga = tension_elastica_critica_Fe(perfil, "superior", ky=1.0, Ly=400.0, kt=1.0, Lt=400.0)
    assert Fe_larga < Fe_corta


def test_Fe_positivo_C_y_Z():
    for perfil in (_perfil_c(), _perfil_z()):
        Fe = tension_elastica_critica_Fe(perfil, "superior", ky=1.0, Ly=200.0, kt=1.0, Lt=200.0)
        assert Fe > 0.0


def test_factor_puntual_Z_es_la_mitad():
    """El factor 0,5 de simetría puntual (Z) se aplica multiplicando Fe
    entero -> reconstruir manualmente la fórmula SIN el factor y comparar."""
    perfil = _perfil_z()
    from ingrocz.geometria_seccion import propiedades_brutas
    from ingrocz.torsion_seccion import propiedades_torsion
    from ingrocz.verif_ltb import ro_centro_corte
    import math

    bruta = propiedades_brutas(perfil)
    torsion = propiedades_torsion(perfil)
    ro = ro_centro_corte(bruta, torsion)
    Sf = bruta.Sx_sup
    ky, Ly, kt, Lt = 1.0, 200.0, 1.0, 200.0
    sigma_ey = (math.pi ** 2 * perfil.acero.E) / (ky * Ly / bruta.ry) ** 2
    sigma_t = (1.0 / (bruta.area * ro ** 2)) * (
        perfil.acero.G * bruta.J + (math.pi ** 2 * perfil.acero.E * torsion.Cw) / (kt * Lt) ** 2
    )
    Fe_sin_factor = (1.0 * ro * bruta.area / Sf) * math.sqrt(sigma_ey * sigma_t)

    Fe_real = tension_elastica_critica_Fe(perfil, "superior", ky, Ly, kt, Lt)
    assert Fe_real == pytest.approx(0.5 * Fe_sin_factor)


# ---------------------------------------------------------------------------
#  ro_centro_corte — x0 rotado a ejes PRINCIPALES, no x0²+y0² local
# ---------------------------------------------------------------------------
def test_ro_centro_corte_rota_x0_y0_a_ejes_principales():
    """El reglamento pide x0 sobre el eje PRINCIPAL x. Usar x0²+y0² en ejes
    locales suma de más un término y0², del lado NO conservador: en una Z
    ANIDABLE (B≠B2, único caso donde theta_p y x0/y0 no son ambos ~0) ro
    tiene que dar estrictamente menor."""
    import math
    from ingrocz.geometria_seccion import propiedades_brutas
    from ingrocz.torsion_seccion import propiedades_torsion
    from ingrocz.verif_ltb import ro_centro_corte

    perfil = PerfilCZ("Z", H=20.0, B=7.0, B2=6.0, D=2.0, t=0.2, R=0.3, acero=ACERO)
    bruta = propiedades_brutas(perfil)
    torsion = propiedades_torsion(perfil)

    ro = ro_centro_corte(bruta, torsion)
    ro_con_y0 = math.sqrt(
        bruta.I_max / bruta.area + bruta.I_min / bruta.area + torsion.x0 ** 2 + torsion.y0 ** 2)
    assert bruta.theta_p != pytest.approx(0.0, abs=1e-6)  # asegura que el caso ejercita la rotación
    assert ro < ro_con_y0

    # Cross-check independiente de la rotación: Ixy calculado rotando
    # (Ix,Iy,Ixy) por theta_p debe anularse (define eje principal) y la
    # componente rotada debe coincidir con I_max — confirma el signo de
    # la convención de rotación usada también para x0/y0.
    theta = math.radians(bruta.theta_p)
    c, s = math.cos(theta), math.sin(theta)
    Ix_rot = bruta.Ix * c * c + bruta.Iy * s * s - 2 * bruta.Ixy * s * c
    Ixy_rot = (bruta.Ix - bruta.Iy) * s * c + bruta.Ixy * (c * c - s * s)
    assert Ix_rot == pytest.approx(bruta.I_max, rel=1e-9)
    assert Ixy_rot == pytest.approx(0.0, abs=1e-9)


def test_ro_centro_corte_perfil_C_no_cambia():
    """En la C el eje local x ya es principal (Ixy=0): theta_p≈0 e y0≈0."""
    import math
    from ingrocz.geometria_seccion import propiedades_brutas
    from ingrocz.torsion_seccion import propiedades_torsion
    from ingrocz.verif_ltb import ro_centro_corte

    perfil = _perfil_c()
    bruta = propiedades_brutas(perfil)
    torsion = propiedades_torsion(perfil)
    ro = ro_centro_corte(bruta, torsion)
    ro_esperado = math.sqrt(bruta.I_max / bruta.area + bruta.I_min / bruta.area + torsion.x0 ** 2)
    assert ro == pytest.approx(ro_esperado, rel=1e-6)


def test_en_el_empalme_resisten_dos_secciones_con_la_J_de_cada_una():
    """Dos chapas superpuestas: Fe es la de UNA (J, Cw, Iy y A se duplican por igual) y Mn el
    doble. Una sección de espesor 2t tendría J ocho veces mayor, del lado inseguro."""
    seccion = SeccionCalculo(_perfil_z())
    una = resistencia_nominal_ltb(seccion, "inferior", 1.0, 300.0, 1.0, 300.0)
    dos = resistencia_nominal_ltb(seccion.superpuesta(2), "inferior", 1.0, 300.0, 1.0, 300.0)
    assert dos.Fe == una.Fe and dos.Mn == pytest.approx(2.0 * una.Mn)


# ---------------------------------------------------------------------------
#  Caso límite: Lu->0 debe reproducir EXACTO C.3.1.1 (sección arriostrada)
# ---------------------------------------------------------------------------
def test_ltb_reproduce_flexion_arriostrada_con_Lu_chico():
    for perfil, lado in ((_perfil_c(), "superior"), (_perfil_z(), "inferior")):
        r_ltb = resistencia_nominal_ltb(perfil, lado, ky=1.0, Ly=1e-3, kt=1.0, Lt=1e-3)
        assert r_ltb.Fc == pytest.approx(perfil.acero.Fy, rel=1e-6)

        assert r_ltb.Mn == pytest.approx(resistencia_nominal_flexion(perfil, lado), rel=1e-6)


def test_ltb_nunca_supera_flexion_arriostrada():
    """Para cualquier longitud, C.3.1.2.1 no puede dar más capacidad que
    C.3.1.1 (arriostrada continua es el caso más favorable)."""
    perfil = _perfil_c()
    Mn_arriostrada = resistencia_nominal_flexion(perfil, "superior")
    for L in (50.0, 150.0, 300.0, 600.0):
        r_ltb = resistencia_nominal_ltb(perfil, "superior", ky=1.0, Ly=L, kt=1.0, Lt=L)
        assert r_ltb.Mn <= Mn_arriostrada + 1e-9


def test_verificar_ltb_ratio_coherente():
    perfil = _perfil_c()
    r = resistencia_nominal_ltb(perfil, "superior", ky=1.0, Ly=200.0, kt=1.0, Lt=200.0)
    Md = 0.90 * r.Mn
    v = verificar_ltb(perfil, "superior", Mu=Md * 0.5, ky=1.0, Ly=200.0, kt=1.0, Lt=200.0)
    assert v.verifica
    assert v.ratio == pytest.approx(0.5, rel=1e-6)
    v2 = verificar_ltb(perfil, "superior", Mu=Md * 1.5, ky=1.0, Ly=200.0, kt=1.0, Lt=200.0)
    assert not v2.verifica


# ---------------------------------------------------------------------------
#  C.3.1.4 — ala comprimida abulonada (Lu = 2×separación de tornillos)
# ---------------------------------------------------------------------------
def test_c314_con_separacion_chica_tiende_a_arriostrada():
    perfil = _perfil_c()
    Mn_arriostrada = resistencia_nominal_flexion(perfil, "superior")

    v = verificar_ltb_ala_comprimida_abulonada(
        perfil, "superior", Mu=1.0, separacion_tornillos=0.001,
    )
    Mn_c314 = v.capacidad / 0.90
    assert Mn_c314 == pytest.approx(Mn_arriostrada, rel=1e-4)


def test_c314_equivale_a_c312_con_L_2x_separacion():
    perfil = _perfil_c()
    separacion = 30.0  # cm
    v_c314 = verificar_ltb_ala_comprimida_abulonada(perfil, "superior", Mu=1.0, separacion_tornillos=separacion)
    v_c312 = verificar_ltb(perfil, "superior", Mu=1.0, ky=1.0, Ly=2 * separacion, kt=1.0, Lt=2 * separacion)
    assert v_c314.capacidad == pytest.approx(v_c312.capacidad, rel=1e-9)


def test_c314_reporta_su_propio_articulo():
    """C.3.1.4 usa la fórmula de C.3.1.2.1, pero el artículo que se informa
    es el que se está verificando."""
    perfil = _perfil_c()
    v = verificar_ltb_ala_comprimida_abulonada(perfil, "superior", Mu=1.0, separacion_tornillos=30.0)
    assert v.articulo == "CIRSOC 303 C.3.1.4"

    v_general = verificar_ltb(perfil, "superior", Mu=1.0, ky=1.0, Ly=100.0, kt=1.0, Lt=100.0)
    assert v_general.articulo == "CIRSOC 303 C.3.1.2.1"


# ---------------------------------------------------------------------------
#  C.3.1.3 — factor R (Tabla C.3-1)
# ---------------------------------------------------------------------------
def test_tabla_R_un_tramo_bordes():
    acero = ACERO
    assert factor_R(PerfilCZ("C", H=16.0, B=5, D=2, t=0.15, R=0.3, acero=acero)) == pytest.approx(0.70)
    assert factor_R(PerfilCZ("C", H=20.0, B=5, D=2, t=0.2, R=0.3, acero=acero)) == pytest.approx(0.65)
    assert factor_R(PerfilCZ("C", H=25.0, B=5, D=2, t=0.2, R=0.3, acero=acero)) == pytest.approx(0.40)
    assert factor_R(PerfilCZ("Z", H=25.0, B=5, D=2, t=0.2, R=0.3, acero=acero)) == pytest.approx(0.50)


def test_tabla_R_fuera_de_rango_lanza_error():
    perfil = PerfilCZ("C", H=30.0, B=5, D=2, t=0.2, R=0.3, acero=ACERO)  # H=300mm > 292mm
    with pytest.raises(ValueError):
        factor_R(perfil)


def test_R_continua():
    perfil_c = PerfilCZ("C", H=25.0, B=5, D=2, t=0.2, R=0.3, acero=ACERO)
    perfil_z = PerfilCZ("Z", H=25.0, B=5, D=2, t=0.2, R=0.3, acero=ACERO)
    assert factor_R(perfil_c, continua=True) == pytest.approx(0.60)
    assert factor_R(perfil_z, continua=True) == pytest.approx(0.70)


def test_verificar_flexion_ala_traccionada_R_relacion_directa():
    perfil = _perfil_c()
    resultado_efectiva = propiedades_efectivas_flexion(perfil, "inferior")
    Se = resultado_efectiva.propiedades.Sx_inf
    R = factor_R(perfil)
    Mn_esperado = R * Se * perfil.acero.Fy / 100.0

    v = verificar_flexion_ala_traccionada_R(perfil, "inferior", Mu=1.0)
    Mn_obtenido = v.capacidad / 0.90
    assert Mn_obtenido == pytest.approx(Mn_esperado, rel=1e-9)


def test_verificar_limites_R_perfil_catalogo():
    perfil = _perfil_c()
    lim = verificar_limites_R(perfil, luz_m=6.0)
    assert lim.H_menor_292mm
    assert lim.luz_ok is True
    # todas_ok es una conjunción -> debe ser booleano coherente con los campos
    assert lim.todas_ok == (lim.H_menor_292mm and lim.esbeltez_alma_ok
                             and lim.relacion_H_B_ok and lim.esbeltez_ala_ok)


def test_verificar_limites_R_sin_luz_no_bloquea():
    perfil = _perfil_c()
    lim = verificar_limites_R(perfil)
    assert lim.luz_ok is None


# ---------------------------------------------------------------------------
#  Condición (6) art. C.3.1.3 — solape >= 1,5·d en apoyos interiores
# ---------------------------------------------------------------------------
def test_solape_interior_ok_none_sin_geo():
    perfil = _perfil_c()
    assert verificar_limites_R(perfil).solape_interior_ok is None


def test_solape_interior_ok_none_correa_simple():
    perfil = _perfil_c()
    geo = GeometriaPortico(separacion_porticos=6.0, separacion_correas=1.5)
    assert verificar_limites_R(perfil, geo=geo).solape_interior_ok is None


def test_solape_interior_ok_true_cuando_solape_alcanza_1_5d():
    perfil = _perfil_c()
    d_m = perfil.H / 100.0
    geo = GeometriaPortico(
        separacion_porticos=6.0, separacion_correas=1.5,
        condicion_apoyo="continua", n_luces=3,
        solapes=[Solape(1, 1.5 * d_m), Solape(2, 1.5 * d_m)],
    )
    lim = verificar_limites_R(perfil, geo=geo)
    assert lim.solape_interior_ok is True


def test_solape_interior_ok_false_cuando_solape_insuficiente():
    perfil = _perfil_c()
    d_m = perfil.H / 100.0
    geo = GeometriaPortico(
        separacion_porticos=6.0, separacion_correas=1.5,
        condicion_apoyo="continua", n_luces=3,
        solapes=[Solape(1, 0.5 * d_m), Solape(2, 1.5 * d_m)],
    )
    lim = verificar_limites_R(perfil, geo=geo)
    assert lim.solape_interior_ok is False
    assert not lim.todas_ok


def test_verificar_flexion_ala_traccionada_R_embebe_limites_en_notas():
    """Las notas de la verificación con factor R dicen qué condiciones
    geométricas del artículo se cumplen."""
    perfil = _perfil_c()
    v = verificar_flexion_ala_traccionada_R(perfil, "inferior", Mu=1.0, luz_m=6.0)
    assert "H<292 mm: cumple" in v.notas
    assert "TODAS:" in v.notas


# ---------------------------------------------------------------------------
#  B.2 — advertencia de no-convergencia del ancho efectivo propagada a LTB
# ---------------------------------------------------------------------------
def test_verificar_ltb_propaga_advertencia_de_no_convergencia(monkeypatch):
    import ingrocz.verif_ltb as verif_ltb_mod

    perfil = _perfil_c()
    original = verif_ltb_mod.resistencia_nominal_ltb

    def _fake(*args, **kwargs):
        r = original(*args, **kwargs)
        from dataclasses import replace
        seccion_no_convergida = replace(r.seccion_efectiva, convergio=False, iteraciones=30)
        return replace(r, seccion_efectiva=seccion_no_convergida)

    monkeypatch.setattr(verif_ltb_mod, "resistencia_nominal_ltb", _fake)
    v = verif_ltb_mod.verificar_ltb(perfil, "superior", Mu=1.0, ky=1.0, Ly=200.0, kt=1.0, Lt=200.0)
    assert "NO convergió" in v.notas
