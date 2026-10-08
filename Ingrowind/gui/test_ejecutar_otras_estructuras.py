"""Tests del runner de otras estructuras y accesorios (sin UI)."""

import argparse

import pytest

from gui.ejecutar_otras_estructuras import MODOS, ErrorEntrada, calcular_resultados_oe, generar_reporte_oe
from viento102.edificio_cr import parte4_aleros as al
from viento102.otras_estructuras import equipos_techo as eq


def _a(**kw) -> argparse.Namespace:
    base = dict(modo="equipo", altura=10, theta=3, v=45, exposicion="C", kzt=1.0, altitud=0, clasificacion="cerrado",
                g=None, area=2.0, forma="dos_aguas", zona_pared="4", zona_cubierta="2", normal_cumbrera=20, b=20, l=40,
                af=6, ar=8, area_pared_equipo=6, altura_parapeto=1.0, hc_he=0.7)
    base.update(kw)
    return argparse.Namespace(**base)


def _f(r, seccion, texto):
    return next(f for f in r.filas if f.seccion == seccion and texto in f.concepto)


# ------------------------------------------------------------------ equipo
def test_equipo_fuerzas_y_presiones_de_cr():
    r = calcular_resultados_oe(_a())
    fh = _f(r, "SPRFV", "Fh")
    assert fh.coef == pytest.approx(eq.gcr_lateral(6, 20, 10)) and fh.valor == pytest.approx(r.qh * fh.coef * 6)
    fv = _f(r, "SPRFV", "Fv")
    assert fv.valor == pytest.approx(r.qh * eq.gcr_vertical(8, 20, 40) * 8)
    assert _f(r, "C&R", "pared").valor == pytest.approx(fh.valor / 6)           # Art. 5.8: fuerza / área
    assert _f(r, "C&R", "cubierta").valor == pytest.approx(fv.valor / 8)


def test_equipo_carga_minima_del_art_4_8_avisa_solo_si_gobierna():
    normal = calcular_resultados_oe(_a())                                      # Fh ≈ 12 kN > 0,8·6 = 4,8 kN
    assert _f(normal, "Control", "mínima").valor == pytest.approx(0.8 * 6)
    assert not any("Art. 4.8" in x for x in normal.avisos)
    viento_bajo = calcular_resultados_oe(_a(v=15))                             # Fh ≈ 1,3 kN < 4,8 kN
    assert any("Art. 4.8" in x for x in viento_bajo.avisos)


def test_equipo_gcr_se_reduce_con_el_area():
    pequeno = _f(calcular_resultados_oe(_a(af=5)), "SPRFV", "Fh").coef
    grande = _f(calcular_resultados_oe(_a(af=150)), "SPRFV", "Fh").coef
    assert pequeno == pytest.approx(1.9) and 1.0 < grande < 1.9


# ------------------------------------------------------------------ parapeto
def test_parapeto_sprfv_usa_qp_a_la_altura_del_parapeto():
    r = calcular_resultados_oe(_a(modo="parapeto"))
    assert r.q_extra[0] == "qp" and r.q_extra[1] > r.qh
    assert _f(r, "SPRFV", "barlovento").valor == pytest.approx(r.q_extra[1] * 1.5)
    assert _f(r, "SPRFV", "sotavento").valor == pytest.approx(-r.q_extra[1])


def test_parapeto_cr_ocho_filas_y_gcpi_restado():
    r = calcular_resultados_oe(_a(modo="parapeto"))
    cr = [f for f in r.filas if f.seccion == "C&R"]
    assert len(cr) == 8
    mas = next(f for f in cr if f.concepto.startswith("Caso A, cara a barlovento") and "+GCpi" in f.concepto)
    menos = next(f for f in cr if f.concepto.startswith("Caso A, cara a barlovento") and "−GCpi" in f.concepto)
    assert mas.valor == pytest.approx(r.q_extra[1] * (mas.coef - 0.18)) and menos.valor > mas.valor


# ------------------------------------------------------------------ voladizo
def test_voladizo_cr_resta_la_presion_positiva_de_la_pared():
    r = calcular_resultados_oe(_a(modo="voladizo"))
    f = _f(r, "C&R", "Voladizo")
    assert f.coef < -2.5                                                       # −2,14 − (+0,85): sustentación total
    assert f.valor == pytest.approx(r.qh * f.coef)                             # GCpi = 0
    sp = _f(r, "SPRFV", "Voladizo")
    assert sp.valor == pytest.approx(r.qh * r.g * (sp.coef - 0.8))


def test_voladizo_con_theta_alto_usa_cp_de_barlovento_de_la_fig_2_4_1():
    r = calcular_resultados_oe(_a(modo="voladizo", theta=20))
    assert _f(r, "SPRFV", "Voladizo").coef < 0


# ------------------------------------------------------------------ alero
def test_alero_adosado_h20_y_h_mayor_20():
    r = calcular_resultados_oe(_a(modo="alero"))
    neto = _f(r, "C&R", "(GCpn) negativo")
    assert neto.coef == pytest.approx(al.gcp_alero_adosado_neto_h20(0.7, 2.0).negativo)
    assert neto.valor == pytest.approx(r.qh * neto.coef)
    assert len([f for f in r.filas if f.seccion == "C&R"]) == 6
    alto = calcular_resultados_oe(_a(modo="alero", altura=30, hc_he=0.5))
    assert "h > 20" in alto.filas[0].ref
    with pytest.raises(ErrorEntrada):                                          # la tabla h>20 no define hc/he ≤ 0,1
        calcular_resultados_oe(_a(modo="alero", altura=30, hc_he=0.05))


@pytest.mark.parametrize("cambios", [
    dict(modo="x"), dict(altura=0), dict(modo="equipo", af=0), dict(modo="equipo", area_pared_equipo=0),
    dict(modo="parapeto", altura=30), dict(modo="parapeto", altura_parapeto=0), dict(modo="voladizo", altura=30),
    dict(modo="voladizo", theta=50), dict(modo="alero", hc_he=0), dict(modo="alero", hc_he=1.5), dict(clasificacion="x"),
])
def test_entradas_invalidas(cambios):
    with pytest.raises(ErrorEntrada):
        calcular_resultados_oe(_a(**cambios))


def test_reportes_de_cada_elemento_con_secciones_numeradas():
    citas = {"equipo": "Ec. 4.5-2", "parapeto": "Ec. 5.6-1", "voladizo": "Ec. 5.7-1", "alero": "Ec. 5.9-1"}
    for modo in MODOS:
        t = generar_reporte_oe(_a(modo=modo))
        assert citas[modo] in t
        numeros = [int(l.split(".")[0]) for l in t.splitlines() if l[:1].isdigit()]
        assert numeros == list(range(1, len(numeros) + 1))
