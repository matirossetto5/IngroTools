"""Runner de silos y tanques (Arts. 4.5.2 y 5.10). Valores esperados recalculados a mano con las
fórmulas del reglamento y las tablas transcriptas en el núcleo."""

from __future__ import annotations

import argparse
import math

import pytest

from gui.ejecutar_edificio_sprfv import ErrorEntrada
from gui.ejecutar_silos_tanques import (
    calcular_silo,
    generar_reporte_silo,
    parsear_areas,
    regimen_espaciamiento,
)
from viento102.silos_tanques import cr_silos as cr


def _args(**kw) -> argparse.Namespace:
    base = dict(D=10.0, H=15.0, h=16.0, C=0.0, theta=5.0, abierto=False, s=None, caso_pared="A",
                v=45.0, exposicion="C", kzt=1.0, altitud=0.0, g=None, areas=[1.0, 10.0, 50.0])
    base.update(kw)
    return argparse.Namespace(**base)


def _sec(r, prefijo):
    return next(s for s in r.secciones if s.titulo.startswith(prefijo))


def _fila(sec, etiqueta):
    return next(f for f in sec.filas if f.etiqueta == etiqueta)


def test_parsear_areas():
    assert parsear_areas("10, 1; 5 5") == [1.0, 5.0, 10.0]
    for malo in ("", "a", "0", "-3"):
        with pytest.raises(ErrorEntrada):
            parsear_areas(malo)


def test_regimen_de_espaciamiento():
    assert regimen_espaciamiento(None, 10) == ("aislado", 1.0)
    assert regimen_espaciamiento(20, 10) == ("aislado", 1.0)
    assert regimen_espaciamiento(12.5, 10) == ("agrupado", 0.0)
    reg, t = regimen_espaciamiento(15.0, 10)                          # a mitad de camino entre 1,25D y 2D
    assert reg == "intermedio" and t == pytest.approx((15 - 12.5) / 7.5)


def test_sprfv_pared_aislada_a_mano():
    r = calcular_silo(_args())
    f = _fila(_sec(r, "SPRFV — fuerza"), "Aislado").valores
    assert r.z_pared == 7.5 and f["cf"] == 0.63
    assert f["f"] == pytest.approx(r.qz_pared * 0.85 * 0.63 * (10 * 15) / 1000)
    assert r.qz_pared < r.qh                                           # qz a 7,5 m < qh a 16 m


def test_sprfv_pared_agrupada_usa_qh_y_cf_de_h_d():
    r = calcular_silo(_args(s=11.0))                                   # agrupado; H/D = 1,5
    f = _fila(_sec(r, "SPRFV — fuerza"), "Agrupado").valores
    assert f["cf"] == pytest.approx(1.2) and f["q"] == pytest.approx(r.qh)     # Cf entre 1,3 (H/D 1) y 1,1 (2)
    assert f["f"] == pytest.approx(r.qh * 0.85 * 1.2 * 150 / 1000)
    assert not any("(aislado)" in s.titulo for s in r.secciones)


def test_sprfv_techo_aislado_y_ancho_b():
    r = calcular_silo(_args())
    sec = _sec(r, "SPRFV — techo")
    assert _fila(sec, "Zona 1 (aislado)").valores["cp"] == -0.8
    assert _fila(sec, "Zona 2 (aislado)").valores["p"] == pytest.approx(r.qh * -0.5)   # GCpi = 0
    assert "b = 7.60 m" in sec.notas[0]                                # 0,1·h + 0,6·D = 1,6 + 6


def test_intermedio_interpola_pared_y_techo_y_informa_ambos_casos():
    r = calcular_silo(_args(s=15.0))
    t = r.peso_aislado
    pared = _sec(r, "SPRFV — fuerza")
    fa, fg = _fila(pared, "Aislado").valores["f"], _fila(pared, "Agrupado").valores["f"]
    assert _fila(pared, "Intermedio (interpolado en s)").valores["f"] == pytest.approx(t * fa + (1 - t) * fg)
    techo = _sec(r, "SPRFV — techo")
    assert _fila(techo, "Zona 1 (interpolado)").valores["cp"] == pytest.approx(t * -0.8 + (1 - t) * -1.3)
    titulos = [s.titulo for s in r.secciones]
    assert "C&R — paredes (aislado)" in titulos and "C&R — paredes (agrupado)" in titulos
    assert any("intermedio" in a for a in r.avisos)


def test_fondo_de_silo_elevado():
    r = calcular_silo(_args(C=3.0, h=19.0))
    sec = _sec(r, "SPRFV — fondo")
    assert _fila(sec, "Cp (+)").valores["cp"] == pytest.approx(0.8 * 3.0 / (19.0 / 3))   # C < h/3: interpola
    assert _fila(calcular_silo(_args(C=8.0, h=24.0)).secciones[2], "Cp (−)").valores["cp"] == -0.6
    fondo = _sec(r, "C&R — fondo")
    assert _fila(fondo, "Zona 3").valores["pa"] == pytest.approx(r.qh * 1.2)
    assert r.z_pared == 3.0 + 7.5                                       # qz a C + H/2


def test_silo_apoyado_no_tiene_fondo():
    r = calcular_silo(_args())
    assert not any("fondo" in s.titulo for s in r.secciones)


def test_cr_pared_aislada_tabla_formula_y_presion():
    r = calcular_silo(_args())
    sec = _sec(r, "C&R — paredes (aislado)")
    f0, f90 = _fila(sec, "α = 0°").valores, _fila(sec, "α = 90°").valores
    assert f0["tabla"] == 0.7 and f0["formula"] == pytest.approx(0.85)       # discrepancia documentada
    assert f90["tabla"] == pytest.approx(cr.cp_pared_aislada(90, 1.5))
    assert f90["p"] == pytest.approx(r.qh * f90["tabla"])
    assert len(sec.filas) == 13
    assert any("NO coinciden" in a for a in r.avisos)


def test_cr_pared_agrupada_por_caso():
    a = calcular_silo(_args(s=11.0, caso_pared="A"))
    b = calcular_silo(_args(s=11.0, caso_pared="B"))
    za = {f.etiqueta for f in _sec(a, "C&R — paredes (agrupado)").filas}
    zb = {f.etiqueta for f in _sec(b, "C&R — paredes (agrupado)").filas}
    assert za == {"Zona 5a", "Zona 9", "Zona 8", "Zona 5b"} and zb == {"Zona 5a", "Zona 5b"}
    fila = next(f for f in _sec(a, "C&R — paredes (agrupado)").filas
                if f.etiqueta == "Zona 9" and f.valores["area"] == 10.0)
    assert fila.valores["gcp"] == pytest.approx(-2.5)


def test_cr_cubierta_zonas_segun_theta():
    bajas = {f.etiqueta for f in _sec(calcular_silo(_args(theta=5.0)), "C&R — cubierta").filas}
    altas = {f.etiqueta for f in _sec(calcular_silo(_args(theta=20.0)), "C&R — cubierta").filas}
    assert "Zona 4" not in bajas and "Zona 4" in altas
    f = next(f for f in _sec(calcular_silo(_args(theta=5.0)), "C&R — cubierta").filas
             if f.etiqueta == "Zona 3" and f.valores["area"] == 10.0)
    assert (f.valores["pos"], f.valores["neg"]) == (0.30, -1.20)          # línea A (θ < 10°), Fig. 5.10-2


def test_cr_cubierta_agrupada_zonas_3a_3b():
    r = calcular_silo(_args(s=11.0, theta=20.0))
    zonas = {f.etiqueta for f in _sec(r, "C&R — cubierta (agrupado)").filas}
    assert zonas == {"Zona 1", "Zona 2", "Zona 3a", "Zona 3b", "Zona 4"}


def test_abierto_arriba_usa_gcpi_y_no_tiene_techo():
    r = calcular_silo(_args(abierto=True))
    assert r.gcpi == pytest.approx(-0.9 - 0.35 * math.log10(1.5))
    titulos = [s.titulo for s in r.secciones]
    assert not any("techo" in t or "cubierta" in t for t in titulos)
    f0 = _fila(_sec(r, "C&R — paredes (aislado)"), "α = 0°").valores
    assert f0["p"] == pytest.approx(r.qh * (0.7 - r.gcpi))
    assert any("Abierto arriba" in a for a in r.avisos)


def test_empuje_total():
    r = calcular_silo(_args())
    assert _sec(r, "Fuerza total").filas[0].valores["fe"] == pytest.approx(0.63 * r.qh * 10 * 15 / 1000)


def test_g_forzado():
    r = calcular_silo(_args(g=1.0))
    assert r.g == 1.0 and _fila(_sec(r, "SPRFV — fuerza"), "Aislado").valores["f"] == pytest.approx(
        r.qz_pared * 1.0 * 0.63 * 150 / 1000)


@pytest.mark.parametrize("cambio,mensaje", [
    (dict(D=0.0), "mayores que cero"),
    (dict(D=45.0, H=60.0, h=61.0), "alcance"),
    (dict(h=41.0), "alcance"),
    (dict(H=2.0, h=3.0), "H/D"),                                  # 0,2
    (dict(H=45.0, h=46.0), "alcance"),                            # h > 40
    (dict(H=39.0, h=39.5, D=9.0), "H/D"),                         # 4,33
    (dict(h=14.0), r"C \+ H"),
    (dict(theta=35.0), "0°–30°"),
    (dict(s=0.0), "espaciamiento"),
    (dict(g=0.0), "ráfaga"),
    (dict(exposicion="Z"), "exposición"),
    (dict(areas=[]), "área"),
])
def test_datos_invalidos(cambio, mensaje):
    with pytest.raises(ErrorEntrada, match=mensaje):
        calcular_silo(_args(**cambio))


def test_theta_no_se_valida_si_es_abierto():
    assert calcular_silo(_args(abierto=True, theta=60.0)).regimen == "aislado"


def test_reporte():
    texto = generar_reporte_silo(calcular_silo(_args(s=15.0, C=2.0, h=18.0)))
    for esperado in ("MEMORIA DE CÁLCULO", "Ec. 5.10-7", "Fig. 5.10-1", "Fig. 5.10-4", "Intermedio",
                     "Art. 5.10.5", "Avisos", "NO coinciden"):
        assert esperado in texto
