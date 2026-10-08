"""Runner de otras estructuras (equipos sobre techo, parapetos, voladizos, aleros adosados). Valores
esperados recalculados a mano con las ecuaciones del reglamento y las tablas del núcleo."""

from __future__ import annotations

import argparse

import pytest

from gui.ejecutar_edificio_sprfv import ErrorEntrada
from gui.ejecutar_otras_estructuras import (
    calcular_otras,
    generar_reporte_otras,
    parsear_areas,
)
from gui.tablas_resultado import Fila, Seccion, formatear, texto_secciones


def _args(modo, **kw) -> argparse.Namespace:
    base = dict(modo=modo, h=10.0, v=45.0, exposicion="C", kzt=1.0, altitud=0.0, areas=[1.0, 10.0],
                B=30.0, L=40.0, Af=4.0, Ar=6.0, A_pared=8.0, hp=1.0, clasificacion="abierto",
                forma_cubierta="dos_aguas", theta_techo=3.0, zona_pared="4", con_voladizo=True,
                volumen_interno=False, cp_superior_sprfv=None, hc_he=0.6, interpolar=False)
    base.update(kw)
    return argparse.Namespace(**base)


def _sec(r, prefijo):
    return next(s for s in r.secciones if s.titulo.startswith(prefijo))


def _fila(sec, etiqueta, area=None):
    return next(f for f in sec.filas if f.etiqueta == etiqueta
                and (area is None or f.valores.get("area") == area))


def test_tablas_resultado():
    assert formatear(float("nan"), "{:.2f}") == "—" and formatear(1.234, "{:.2f}") == "1.23"
    sec = Seccion("T", "Art. X", (("a", "A", "{:.1f}"),), (Fila("fila", {"a": 2.0}),), ("nota",))
    texto = "\n".join(texto_secciones([sec]))
    assert "▸ T   [Art. X]" in texto and "fila" in texto and "2.0" in texto and "(nota)" in texto


def test_parsear_areas():
    assert parsear_areas("10, 1; 5 5") == [1.0, 5.0, 10.0]
    for malo in ("", "a", "0"):
        with pytest.raises(ErrorEntrada):
            parsear_areas(malo)


# ------------------------------------------------------------------ equipos
def test_equipos_fuerzas_a_mano():
    r = calcular_otras(_args("equipos"))
    sec = _sec(r, "SPRFV")
    # Af = 4 < 0,1·B·h = 30 -> GCr = 1,9;  Ar = 6 < 0,1·B·L = 120 -> GCr = 1,5.
    fh, fv = sec.filas[0].valores, sec.filas[1].valores
    assert fh["gcr"] == pytest.approx(1.9) and fv["gcr"] == pytest.approx(1.5)
    assert fh["f"] == pytest.approx(r.qh * 1.9 * 4 / 1000)
    assert fv["f"] == pytest.approx(r.qh * 1.5 * 6 / 1000)


def test_equipos_gcr_baja_linealmente_con_el_area():
    chico = calcular_otras(_args("equipos", Af=4.0))
    grande = calcular_otras(_args("equipos", Af=200.0))               # entre 0,1·B·h = 30 y B·h = 300
    g1, g2 = (_sec(x, "SPRFV").filas[0].valores["gcr"] for x in (chico, grande))
    assert g1 == pytest.approx(1.9) and 1.0 < g2 < 1.9
    assert g2 == pytest.approx(1.9 + (200 - 30) / (300 - 30) * (1.0 - 1.9))


def test_equipos_cr_es_fuerza_sobre_area():
    r = calcular_otras(_args("equipos"))
    fh, fv = (f.valores["f"] for f in _sec(r, "SPRFV").filas)
    cr = {f.etiqueta: f.valores for f in _sec(r, "C&R").filas}
    assert cr["Pared del equipo (hacia dentro y hacia fuera)"]["p"] == pytest.approx(fh * 1000 / 8.0)
    assert cr["Cubierta del equipo (hacia arriba)"]["p"] == pytest.approx(fv * 1000 / 6.0)


def test_equipos_con_area_igual_o_mayor_que_el_edificio_gcr_es_1():
    r = calcular_otras(_args("equipos", Af=400.0))                    # > B·h = 300
    assert _sec(r, "SPRFV").filas[0].valores["gcr"] == pytest.approx(1.0)


def test_equipos_sin_pared_omite_esa_fila_y_avisa_carga_minima():
    r = calcular_otras(_args("equipos", A_pared=None, Af=0.3, v=15.0))     # Fh muy chica < 0,8·Af
    assert [f.etiqueta for f in _sec(r, "C&R").filas] == ["Cubierta del equipo (hacia arriba)"]
    assert any("Art. 4.8" in a for a in r.avisos)
    assert calcular_otras(_args("equipos")).avisos == ()


@pytest.mark.parametrize("cambio,mensaje", [
    (dict(Af=0.0), "mayores que cero"), (dict(A_pared=-1.0), "pared"),
    (dict(exposicion="Z"), "exposición"),
    (dict(h=0.0), "altura"),
])
def test_equipos_errores(cambio, mensaje):
    with pytest.raises(ErrorEntrada, match=mensaje):
        calcular_otras(_args("equipos", **cambio))


# ---------------------------------------------------------------- parapetos
def test_parapeto_sprfv_a_mano():
    r = calcular_otras(_args("parapetos"))
    qp = _sec(r, "SPRFV").filas[0].valores["p"] / 1.5
    b, s = (f.valores["p"] for f in _sec(r, "SPRFV").filas)
    assert b == pytest.approx(1.5 * qp) and s == pytest.approx(-1.0 * qp)
    assert qp > r.qh                                                    # z = h + hp > h


def test_parapeto_cr_casos_a_y_b():
    r = calcular_otras(_args("parapetos", areas=[1.0], clasificacion="cerrado"))
    sec = _sec(r, "C&R")
    qp = _sec(r, "SPRFV").filas[0].valores["p"] / 1.5
    a = _fila(sec, "Caso A — sotavento: Cubierta — zona 3").valores     # θ = 3° -> Fig. 5.3-2A
    assert a["gb"] == pytest.approx(0.9)                                # pared +1,0 reducido 10 % (θ ≤ 10°)
    assert a["gs"] == pytest.approx(-3.2)
    assert a["pb"] == pytest.approx(qp * (0.9 + 0.18)) and a["ps"] == pytest.approx(qp * (-3.2 - 0.18))
    assert a["neta"] == pytest.approx(a["pb"] - a["ps"])
    b = _fila(sec, "Caso B — sotavento: pared zona 5").valores
    assert b["gs"] == pytest.approx(-1.4 * 0.9)


def test_parapeto_abierto_no_suma_gcpi():
    r = calcular_otras(_args("parapetos", areas=[1.0], clasificacion="abierto"))
    qp = _sec(r, "SPRFV").filas[0].valores["p"] / 1.5
    a = _fila(_sec(r, "C&R"), "Caso A — sotavento: Cubierta — zona 1").valores
    assert a["pb"] == pytest.approx(qp * a["gb"])


def test_parapeto_h_mayor_20_solo_sprfv():
    r = calcular_otras(_args("parapetos", h=30.0))
    assert [s.titulo for s in r.secciones] == ["SPRFV — parapeto"] and any("Parte 2" in a for a in r.avisos)


@pytest.mark.parametrize("cambio,mensaje", [
    (dict(hp=0.0), "hp"), (dict(clasificacion="x"), "Clasificación"),
    (dict(forma_cubierta="x"), "cubierta"), (dict(areas=[]), "área"),
])
def test_parapeto_errores(cambio, mensaje):
    with pytest.raises(ErrorEntrada, match=mensaje):
        calcular_otras(_args("parapetos", **cambio))


# --------------------------------------------------------------- voladizos
def test_voladizo_cr_resta_la_presion_positiva_de_la_pared():
    r = calcular_otras(_args("voladizos", areas=[1.0]))
    f = _fila(_sec(r, "C&R"), "Cubierta — zona 3").valores
    assert f["sup"] == pytest.approx(-3.2) or f["sup"] < -2.0
    assert f["inf"] == pytest.approx(0.9)                               # pared zona 4, +1,0·0,9
    assert f["total"] == pytest.approx(f["sup"] - f["inf"])
    assert f["p"] == pytest.approx(r.qh * f["total"])                   # GCpi = 0


def test_voladizo_con_volumen_interno_aplica_gcpi():
    sin = calcular_otras(_args("voladizos", areas=[1.0]))
    con = calcular_otras(_args("voladizos", areas=[1.0], volumen_interno=True, clasificacion="cerrado"))
    a, b = (_fila(_sec(x, "C&R"), "Cubierta — zona 2").valores for x in (sin, con))
    assert b["p"] == pytest.approx(sin.qh * (a["total"] - 0.18))


def test_voladizo_sprfv_opcional():
    sin = calcular_otras(_args("voladizos"))
    assert not any(s.titulo.startswith("SPRFV") for s in sin.secciones) and sin.avisos == ()
    con = calcular_otras(_args("voladizos", cp_superior_sprfv=-0.9))
    f = _sec(con, "SPRFV").filas[0].valores
    assert f["p"] == pytest.approx(con.qh * 0.85 * (-0.9 - 0.8)) and any("2.4.4" in a for a in con.avisos)


def test_voladizo_zona_de_pared_5():
    a4 = calcular_otras(_args("voladizos", areas=[1.0], zona_pared="4"))
    a5 = calcular_otras(_args("voladizos", areas=[1.0], zona_pared="5"))
    assert _fila(_sec(a5, "C&R"), "Cubierta — zona 1").valores["inf"] == pytest.approx(
        _fila(_sec(a4, "C&R"), "Cubierta — zona 1").valores["inf"])   # el positivo de pared es igual en 4 y 5


@pytest.mark.parametrize("cambio,mensaje", [
    (dict(h=25.0), "Parte 2"), (dict(zona_pared="3"), "4 o 5"), (dict(forma_cubierta="x"), "cubierta"),
    (dict(areas=[]), "área"),
])
def test_voladizo_errores(cambio, mensaje):
    with pytest.raises(ErrorEntrada, match=mensaje):
        calcular_otras(_args("voladizos", **cambio))


# ------------------------------------------------------------------- aleros
def test_alero_h_menor_20_por_superficie_y_neto():
    r = calcular_otras(_args("aleros", areas=[1.0]))
    sup = _fila(_sec(r, "Por superficie"), "Superficie superior").valores
    assert (sup["pos"], sup["neg"]) == (0.8, -1.15)                      # Tabla C 5.9-1
    assert sup["p_neg"] == pytest.approx(r.qh * -1.15)                   # sin GCpi
    neto = _sec(r, "Neto").filas[0].valores
    assert (neto["pos"], neto["neg"]) == (0.9, -0.9)                     # Tabla C 5.9-2, 0,5 < hc/he < 0,9


def test_alero_h_mayor_20_usa_otras_tablas():
    r = calcular_otras(_args("aleros", h=25.0, areas=[1.0], hc_he=1.0))
    assert _fila(_sec(r, "Por superficie"), "Superficie superior").valores["neg"] == pytest.approx(-1.9)
    assert _sec(r, "Neto").filas[0].valores["neg"] == pytest.approx(-2.3)
    assert "5.9-2" in _sec(r, "Neto").cita


def test_alero_interpolado_entre_20_y_30():
    a = calcular_otras(_args("aleros", h=25.0, areas=[1.0], hc_he=1.0, interpolar=True))
    f = _fila(_sec(a, "Por superficie"), "Superficie superior").valores
    assert f["neg"] == pytest.approx((-1.15 + -1.9) / 2)                  # punto medio entre h = 20 y 30
    assert "interpolado" in _sec(a, "Neto").cita


@pytest.mark.parametrize("cambio,mensaje", [
    (dict(interpolar=True, h=15.0), "20 m < h < 30 m"),
    (dict(h=25.0, hc_he=0.05), "hc_he"),
    (dict(hc_he=-1.0), "negativo"), (dict(areas=[]), "área"),
])
def test_alero_errores(cambio, mensaje):
    with pytest.raises(ErrorEntrada, match=mensaje):
        calcular_otras(_args("aleros", **cambio))


def test_modo_invalido():
    with pytest.raises(ErrorEntrada, match="Modalidad"):
        calcular_otras(_args("x"))


@pytest.mark.parametrize("modo,citas", [
    ("equipos", ("Ecs. 4.5-2", "Art. 5.8")), ("parapetos", ("Ec. 2.4-4", "Ec. 5.6-1")),
    ("voladizos", ("Ec. 5.7-1", "Fig. 5.3-2A")), ("aleros", ("Ec. 5.9-1", "Neto")),
])
def test_reportes(modo, citas):
    texto = generar_reporte_otras(calcular_otras(_args(modo)))
    assert "MEMORIA DE CÁLCULO" in texto and "Alcance y limitaciones" in texto
    for c in citas:
        assert c in texto
