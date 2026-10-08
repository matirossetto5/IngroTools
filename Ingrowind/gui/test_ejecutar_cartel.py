"""Runner de cartel libre lleno (Art. 4.4.1, Fig. 4.4-1). Los Cf esperados se leen de la tabla
transcripta en el núcleo; las fuerzas se recalculan a mano con F = qh·G·Cf·As."""

from __future__ import annotations

import argparse

import pytest

from gui.ejecutar_cartel import calcular_cartel, generar_reporte_cartel
from gui.ejecutar_edificio_sprfv import ErrorEntrada


def _args(**kw) -> argparse.Namespace:
    base = dict(ancho=10.0, altura_cartel=3.0, altura_superior=8.0, v=45.0, exposicion="C",
                kzt=1.0, altitud=0.0, g=None, epsilon=1.0, caras_cerradas=False, espesor=None)
    base.update(kw)
    return argparse.Namespace(**base)


def _por_caso(r, caso):
    return [f for f in r.filas if f.caso == caso]


def test_casos_a_y_b_con_formula_a_mano():
    r = calcular_cartel(_args())
    assert r.s_h == pytest.approx(3 / 8) and r.b_s == pytest.approx(10 / 3)
    (a,), (b,) = _por_caso(r, "A"), _por_caso(r, "B")
    assert a.cf == b.cf and a.area_m2 == 30.0
    assert a.fuerza_kn == pytest.approx(r.qh * 0.85 * a.cf * 30.0 / 1000)
    assert r.z_resultante_m == 6.5 and r.excentricidad_m == pytest.approx(2.0)   # e = 0,2·B
    assert "excéntrica" in b.ubicacion and "centro" in a.ubicacion


def test_cf_pared_en_el_suelo_tabla_exacta():
    # s = h (s/h = 1) y B/s = 5: Cf de la fila s/h = 1,0, columna B/s = 5 -> 1,35 (Fig. 4.4-1).
    r = calcular_cartel(_args(ancho=25.0, altura_cartel=5.0, altura_superior=5.0))
    assert _por_caso(r, "A")[0].cf == pytest.approx(1.35)


def test_g_forzado():
    r = calcular_cartel(_args(g=0.9))
    assert r.g == 0.9 and _por_caso(r, "A")[0].fuerza_kn == pytest.approx(
        r.qh * 0.9 * _por_caso(r, "A")[0].cf * 30 / 1000)


def test_sin_caso_c_si_b_s_menor_a_2():
    r = calcular_cartel(_args(ancho=5.0))
    assert not r.caso_c_requerido and _por_caso(r, "C") == []


def test_caso_c_bandas_para_b_s_2_exacto():
    r = calcular_cartel(_args(ancho=12.0, altura_cartel=6.0, altura_superior=8.0))   # B/s = 2
    c = _por_caso(r, "C")
    assert [f.region for f in c] == ["0 a s", "s a 2s"]
    assert [f.cf for f in c] == [pytest.approx(2.25), pytest.approx(1.50)]
    assert [f.area_m2 for f in c] == [36.0, 36.0]
    assert c[0].fuerza_kn == pytest.approx(r.qh * 0.85 * 2.25 * 36 / 1000)
    assert [(f.x0_m, f.x1_m) for f in c] == [(0.0, 6.0), (6.0, 12.0)]


def test_caso_c_tabla_alta_b_s_45():
    r = calcular_cartel(_args(ancho=135.0, altura_cartel=3.0, altura_superior=10.0))   # B/s = 45
    c = _por_caso(r, "C")
    assert [f.region for f in c] == ["0 a s", "s a 2s", "2s a 3s", "3s a 4s", "4s a 5s",
                                     "5s a 10s", ">10s"]
    assert c[0].cf == pytest.approx(4.30) and c[-1].cf == pytest.approx(0.55)
    assert sum(f.area_m2 for f in c) == pytest.approx(135 * 3)        # las franjas cubren el cartel


def test_franja_sin_valor_en_la_tabla_se_informa_sin_romper():
    r = calcular_cartel(_args())                                       # B/s = 3,33: «3s-10s» sin dato
    sin = [f for f in _por_caso(r, "C") if f.cf is None]
    assert sin and sin[0].fuerza_kn is None and "sin valor" in sin[0].nota


def test_caso_c_entre_10_y_13_no_se_inventa():
    r = calcular_cartel(_args(ancho=36.0, altura_cartel=3.0, altura_superior=8.0))     # B/s = 12
    assert _por_caso(r, "C") == [] and any("10 < B/s < 13" in a for a in r.avisos)


def test_nota_3_s_h_mayor_0_8_reduce_el_caso_c():
    r = calcular_cartel(_args(ancho=12.0, altura_cartel=6.0, altura_superior=6.5))     # s/h = 0,923
    c0 = _por_caso(r, "C")[0]
    assert c0.cf == pytest.approx(2.25 * (1.8 - 6 / 6.5))
    assert any("Nota 3" in a for a in r.avisos)


def test_nota_1_porosidad_reduce_todos_los_casos():
    lleno = calcular_cartel(_args(ancho=12.0, altura_cartel=6.0))
    poroso = calcular_cartel(_args(ancho=12.0, altura_cartel=6.0, epsilon=0.8))
    k = 1 - (1 - 0.8) ** 1.5
    assert poroso.factor_porosidad == pytest.approx(k)
    for fl, fp in zip(lleno.filas, poroso.filas):
        assert fp.cf == pytest.approx(fl.cf * k)


def test_nota_2_dos_caras_cerradas_afecta_a_y_b_pero_no_c():
    base = calcular_cartel(_args(ancho=12.0, altura_cartel=6.0))
    cc = calcular_cartel(_args(ancho=12.0, altura_cartel=6.0, caras_cerradas=True, espesor=0.6))
    r_min, r_max = 0.6 / 6, 0.6 / 12
    assert cc.factor_caras_cerradas == pytest.approx(1 - 0.133 * r_min)
    assert cc.excentricidad_m == pytest.approx((0.2 - 0.25 * r_max) * 12)
    assert _por_caso(cc, "A")[0].cf == pytest.approx(_por_caso(base, "A")[0].cf * (1 - 0.133 * r_min))
    assert _por_caso(cc, "C")[0].cf == _por_caso(base, "C")[0].cf


def test_nota_2_fuera_de_rango_avisa():
    r = calcular_cartel(_args(ancho=1.0, altura_cartel=1.0, altura_superior=8.0,
                              caras_cerradas=True, espesor=0.9))                      # Rmin = 0,9
    assert r.factor_caras_cerradas == 1.0 and any("0,75" in a for a in r.avisos)


@pytest.mark.parametrize("cambio,mensaje", [
    (dict(ancho=0.0), "mayores que cero"),
    (dict(altura_cartel=9.0), "no puede superar"),
    (dict(epsilon=0.5), "ε"),
    (dict(epsilon=1.2), "ε"),
    (dict(exposicion="Z"), "exposición"),
    (dict(g=0.0), "ráfaga"),
    (dict(caras_cerradas=True), "espesor"),
])
def test_datos_invalidos(cambio, mensaje):
    with pytest.raises(ErrorEntrada, match=mensaje):
        calcular_cartel(_args(**cambio))


def test_reporte_tiene_citas_y_avisos():
    texto = generar_reporte_cartel(calcular_cartel(_args(ancho=12.0, altura_cartel=6.0)))
    for esperado in ("MEMORIA DE CÁLCULO", "Ec. 4.4-1", "Caso A", "Caso C — franja 0 a s",
                     "Art. 4.4.2", "esquina de retorno"):
        assert esperado in texto
