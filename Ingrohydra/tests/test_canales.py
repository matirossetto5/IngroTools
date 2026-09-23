"""
Validacion del modulo de canales contra los tres ejemplos resueltos en la
planilla de origen (PC - Pluvial.xlsx, hoja "Calculo de canaleta").
"""

import math
import pytest

from ingrohydra.procedimientos import canales


def test_rectangular_planilla():
    # b=0.48, y=0.07, S=0.005, n=0.016, factor 0.5 (como en la planilla)
    r = canales.rectangular(0.48, 0.07, 0.005, 0.016, factor=0.5)
    assert r.area == pytest.approx(0.0336, rel=1e-4)
    assert r.perimetro == pytest.approx(0.62, rel=1e-4)
    assert r.radio_hidraulico == pytest.approx(0.054194, rel=1e-4)
    assert r.velocidad == pytest.approx(0.63289, rel=1e-3)
    assert r.caudal == pytest.approx(0.010633, rel=1e-3)
    assert r.desarrollo == pytest.approx(0.68, rel=1e-4)  # 0.48 + 0.14 + 0.06


def test_rectangular_desarrollo_asimetrico_con_pestanas():
    # Paredes de distinta altura + pestanas de fijacion.
    r = canales.rectangular(0.48, 0.07, 0.005, 0.016,
                            altura_izq=0.12, altura_der=0.10,
                            pestana_izq=0.03, pestana_der=0.04)
    # D = 0.03 + 0.12 + 0.48 + 0.10 + 0.04
    assert r.desarrollo == pytest.approx(0.77, rel=1e-9)
    # La hidraulica no cambia (depende de base y tirante).
    assert r.area == pytest.approx(0.0336, rel=1e-4)
    # Revancha = pared mas baja - tirante = 0.10 - 0.07
    assert r.detalle["revancha"] == pytest.approx(0.03, rel=1e-6)


def test_rectangular_pared_menor_que_tirante():
    with pytest.raises(ValueError):
        canales.rectangular(0.48, 0.10, 0.005, 0.016, altura_izq=0.08)


def test_trapezoidal_planilla():
    # b=0.39, y=0.013, Z=2.3077, S=0.02, n=0.035
    r = canales.trapezoidal(0.39, 0.013, 2.307692, 0.02, 0.035)
    assert r.area == pytest.approx(0.00546, rel=1e-4)
    assert r.perimetro == pytest.approx(0.45539, rel=1e-4)
    assert r.radio_hidraulico == pytest.approx(0.011990, rel=1e-3)
    assert r.velocidad == pytest.approx(0.21167, rel=1e-3)
    assert r.caudal == pytest.approx(0.0011557, rel=1e-3)


def test_trapezoidal_por_ancho_superior():
    # T=0.45, b=0.39, y=0.013  ->  Z = ((0.45-0.39)/2)/0.013 = 2.3077
    r = canales.trapezoidal_por_ancho(0.39, 0.45, 0.013, 0.02, 0.035)
    assert r.detalle["talud"] == pytest.approx(2.307692, rel=1e-4)
    assert r.caudal == pytest.approx(0.0011557, rel=1e-3)


def test_circular_planilla():
    # D=0.2, grado de llenado 0.75 (-> theta = 240 deg), S=0.005, n=0.009
    r = canales.circular(0.2, 0.75, 0.005, 0.009)
    assert r.detalle["theta_grados"] == pytest.approx(240.0, rel=1e-4)
    assert r.area == pytest.approx(0.0252741, rel=1e-4)
    assert r.perimetro == pytest.approx(0.418879, rel=1e-4)
    assert r.radio_hidraulico == pytest.approx(0.060337, rel=1e-4)
    assert r.velocidad == pytest.approx(1.20865, rel=1e-3)
    assert r.caudal == pytest.approx(0.030547, rel=1e-3)


def test_circular_lleno():
    # A seccion llena el area debe ser pi*D^2/4
    r = canales.circular(0.2, 1.0, 0.005, 0.009)
    assert r.area == pytest.approx(math.pi * 0.2 ** 2 / 4, rel=1e-6)


def test_verificacion():
    assert canales.verificar(0.03, 0.019) is True
    assert canales.verificar(0.01, 0.019) is False


@pytest.mark.parametrize("fn,args", [
    (canales.rectangular, (0, 0.07, 0.005, 0.016)),
    (canales.rectangular, (0.48, 0.07, 0, 0.016)),
    (canales.circular, (0.2, 1.5, 0.005, 0.009)),
])
def test_entradas_invalidas(fn, args):
    with pytest.raises(ValueError):
        fn(*args)
