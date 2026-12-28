"""
Validacion del modulo de conductales contra los valores resueltos en la
planilla de origen (PC - Pluvial.xlsx, hoja "Conductuales").

Datos de la planilla (comunes a todos los tramos):
    I = 100 mm/h,  n = 0.009,  pendiente = 0.01 (1%),  longitud = 7.5 m,
    ancho de influencia ai = 15 m,  largo de influencia = 12.948 m,
    cantidad = 1,  cota inicial del tramo 1 = -0.20 m,  Cp por tramo.
Los primeros cuatro tramos usan D = 160 mm; del quinto en adelante D = 200 mm.
"""

import pytest

from ingrohydra.core import conductal
from ingrohydra.procedimientos import conductales as proc


I = 100.0
N = 0.009
S = 0.01
AI = 15.0
LI_INFL = 12.948
LONG = 7.5


def _tramo(nombre, d_mm, cp, ci=None):
    return proc.TramoConductal(
        nombre=nombre, longitud=LONG, ancho_influencia=AI,
        largo_influencia=LI_INFL, diametro_mm=d_mm, pendiente=S, n=N,
        cantidad=1, cota_proyecto=cp, cota_inicial=ci)


def test_conductal_seccion_llena():
    s = conductal.seccion_llena(0.160)
    assert s.area == pytest.approx(0.0201062, rel=1e-5)
    assert s.perimetro == pytest.approx(0.5026548, rel=1e-5)
    assert s.radio_hidraulico == pytest.approx(0.04, rel=1e-6)


def test_caudal_racional():
    # Sta = 194.22 m2, I = 100 mm/h -> Qbi = 194.22*100/(1000*3600)
    assert conductal.caudal_racional(194.22, 100) == pytest.approx(
        0.005395, rel=1e-4)


def test_tramo_1d_planilla():
    r = proc.calcular_tramo(_tramo("1d", 160, cp=0.0, ci=-0.20), 0.0, I)
    assert r.superficie_tramo == pytest.approx(194.22, rel=1e-5)
    assert r.superficie_acumulada == pytest.approx(194.22, rel=1e-5)
    assert r.caudal_evacuar == pytest.approx(0.005395, rel=1e-4)
    assert r.velocidad == pytest.approx(1.2995634, rel=1e-4)
    assert r.capacidad == pytest.approx(0.0261293, rel=1e-4)
    assert r.eficiencia == pytest.approx(4.843239, rel=1e-4)
    assert r.cota_final == pytest.approx(-0.275, rel=1e-6)
    assert r.desnivel == pytest.approx(0.20, rel=1e-6)      # Cp - Ci
    assert r.tapada == pytest.approx(0.04, rel=1e-4)        # Cp - Ci - d
    assert r.verifica is True


def test_tramo_5d_planilla_diametro_200():
    # 5o tramo: Sta acumulada = 5*194.22 = 971.10, D = 200 mm
    r = proc.calcular_tramo(_tramo("5d", 200, cp=-0.425, ci=-0.50), 4 * 194.22, I)
    assert r.superficie_acumulada == pytest.approx(971.10, rel=1e-5)
    assert r.caudal_evacuar == pytest.approx(0.026975, rel=1e-4)
    assert r.area == pytest.approx(0.0314159, rel=1e-5)
    assert r.radio_hidraulico == pytest.approx(0.05, rel=1e-6)
    assert r.velocidad == pytest.approx(1.5080098, rel=1e-4)
    assert r.capacidad == pytest.approx(0.0473755, rel=1e-4)
    assert r.eficiencia == pytest.approx(1.756275, rel=1e-4)


def test_red_acumula_superficie_y_encadena_cotas():
    tramos = [
        _tramo("1d", 160, cp=0.0, ci=-0.20),
        _tramo("2d", 160, cp=-0.20),      # sin cota: encadena con Cf del 1d
        _tramo("3d", 160, cp=-0.275),
    ]
    res = proc.calcular_red(tramos, I)
    assert res[0].superficie_acumulada == pytest.approx(194.22, rel=1e-5)
    assert res[1].superficie_acumulada == pytest.approx(388.44, rel=1e-5)
    assert res[2].superficie_acumulada == pytest.approx(582.66, rel=1e-5)
    # El 2o tramo hereda la cota final del 1o como cota inicial (-0.275).
    assert res[1].cota_inicial == pytest.approx(-0.275, rel=1e-6)
    assert res[1].cota_final == pytest.approx(-0.350, rel=1e-6)
    # Qbi acumulado del 2o tramo (Sta=388.44).
    assert res[1].caudal_evacuar == pytest.approx(0.010790, rel=1e-4)


def test_seleccion_automatica_de_diametro():
    # Con Sta chica alcanza el menor diametro que verifica.
    d = proc.seleccionar_diametro(0.005, S, N, 1)
    assert d == 110
    # Un caudal muy grande fuerza el mayor diametro disponible.
    d = proc.seleccionar_diametro(10.0, S, N, 1)
    assert d == 400


def test_resumen_costos_planilla():
    # 4 tramos de 160 y 4 de 200, 7.5 m cada uno (como en la planilla).
    tramos = ([_tramo(f"{i}d", 160, cp=0.0, ci=-0.20) for i in range(1, 5)]
              + [_tramo(f"{i}d", 200, cp=0.0, ci=-0.20) for i in range(5, 9)])
    res = proc.calcular_red(tramos, I)
    resumen = proc.resumen_costos(res, {160: 168.0, 200: 307.0})   # $/m de la planilla
    assert resumen["por_diametro"][160]["longitud"] == pytest.approx(30.0)
    assert resumen["por_diametro"][200]["longitud"] == pytest.approx(30.0)
    # 30*168 + 30*307 = 5040 + 9210 = 14250 (total de la planilla).
    assert resumen["por_diametro"][160]["costo"] == pytest.approx(5040.0)
    assert resumen["por_diametro"][200]["costo"] == pytest.approx(9210.0)
    assert resumen["costo_total"] == pytest.approx(14250.0)
    assert resumen["longitud_total"] == pytest.approx(60.0)


def test_el_computo_cuenta_los_canos_en_paralelo_y_no_inventa_precios():
    tramo = proc.TramoConductal("T1", 10, 5, 4, 160, 0.01, 0.009, cantidad=3, cota_inicial=-0.8)
    res = proc.calcular_red([tramo], 100)
    sin_precios = proc.resumen_costos(res)
    assert sin_precios["longitud_total"] == pytest.approx(30.0) and sin_precios["costo_total"] == 0   # 3 caños de 10 m
    assert proc.texto_costos(res) == "Metros de caño: 30.0 m"
    assert proc.resumen_costos(res, {160: 100})["costo_total"] == pytest.approx(3000.0)
    assert "Sin precio cargado: Ø160 mm" not in proc.texto_costos(res, {160: 100})


def test_avisos_entre_tramos_consecutivos():
    base = dict(longitud=10, ancho_influencia=5, largo_influencia=4, pendiente=0.01, n=0.009, cota_proyecto=1.0)
    t1 = proc.TramoConductal("T1", diametro_mm=200, cota_inicial=0.0, **base)
    sube = proc.TramoConductal("T2", diametro_mm=200, cota_inicial=0.5, **base)     # arranca más alto que donde llega T1
    reduce = proc.TramoConductal("T2", diametro_mm=160, **base)
    sigue = proc.TramoConductal("T2", diametro_mm=200, **base)
    assert any("por encima de la cota final" in a for a in proc.calcular_red([t1, sube], 100)[1].avisos)
    assert any("sección se reduce" in a for a in proc.calcular_red([t1, reduce], 100)[1].avisos)
    assert not any("T1" in a for a in proc.calcular_red([t1, sigue], 100)[1].avisos)


def test_avisa_si_verifica_por_el_nominal_pero_no_por_el_interno():
    qc = proc.calcular_tramo(_tramo_de_prueba(diametro_mm=160.0), 0.0, 100.0).capacidad
    justo = proc.TramoConductal("J", 10, 1, qc * 3.6e6 / 100 / 1.02, 160, 0.01, 0.009, cota_inicial=-0.2)   # Ef = 1,02
    r = proc.calcular_red([justo], 100)[0]
    assert r.verifica and any("interno del caño" in a for a in r.avisos)


# --- avisos por tramo (velocidad, tapada) ---------------------------------------
def _tramo_de_prueba(**kw):
    base = dict(nombre="T1", longitud=20.0, ancho_influencia=10.0, largo_influencia=20.0,
                diametro_mm=200.0, pendiente=0.01, n=0.009, cantidad=1,
                cota_proyecto=1.5, cota_inicial=0.0)
    base.update(kw)
    return proc.TramoConductal(**base)


def test_aviso_de_velocidad_baja_y_alta():
    lento = proc.calcular_tramo(_tramo_de_prueba(pendiente=0.0005), 0.0, 100.0)
    rapido = proc.calcular_tramo(_tramo_de_prueba(pendiente=0.2), 0.0, 100.0)
    ok = proc.calcular_tramo(_tramo_de_prueba(pendiente=0.01), 0.0, 100.0)
    assert any("sedimentación" in a for a in lento.avisos)
    assert any("erosión" in a for a in rapido.avisos)
    assert not any("Velocidad" in a for a in ok.avisos)


def test_aviso_de_tapada_negativa_y_minima():
    negativa = proc.calcular_tramo(_tramo_de_prueba(cota_proyecto=0.1), 0.0, 100.0)
    escasa = proc.calcular_tramo(_tramo_de_prueba(cota_proyecto=0.5), 0.0, 100.0)
    buena = proc.calcular_tramo(_tramo_de_prueba(cota_proyecto=1.5), 0.0, 100.0)
    assert any("negativa" in a for a in negativa.avisos)
    assert any("menor que" in a and "Tapada" in a for a in escasa.avisos)
    assert not any("Tapada" in a for a in buena.avisos)
    assert buena.verifica == (buena.eficiencia >= 1.0)          # los avisos no cambian `verifica`
