"""
Smoke tests de las memorias de calculo: que se generen (texto plano y
segmentos) sin excepciones y que el marcado matematico convierta a texto plano
correctamente para todas las lineas de ecuacion.
"""

from ingrohydra.core import lluvia
from ingrohydra.procedimientos import canales, bajantes, conductales
from ingrohydra.reporte import (memoria, memoria_bajantes, memoria_conductales,
                                mathmarkup as mk)


def _sin_marcado_pendiente(segmentos):
    """Ninguna linea de ecuacion debe dejar llaves de marcado sin resolver."""
    for tag, texto in segmentos:
        if tag in memoria.MATH_TAGS:
            plano = mk.to_plain(texto)
            assert "\\frac" not in plano and "{" not in plano


def test_memoria_canal_rectangular():
    res = canales.rectangular(0.48, 0.07, 0.005, 0.016, factor=0.5)
    ap = lluvia.aporte(200, 304)
    segs = memoria.memoria_segmentos(res, aporte=ap, n_tramos=2,
                                     identificacion={"Obra": "X"})
    texto = memoria.memoria_canal(res, aporte=ap, n_tramos=2)
    assert "MEMORIA DE CALCULO" in texto
    assert "VERIFICA" in texto or "NO VERIFICA" in texto
    _sin_marcado_pendiente(segs)


def test_memoria_bajantes():
    res = bajantes.dimensionar_tramos([("1", 0.01), ("2", 0.02)])
    segs = memoria_bajantes.memoria_bajantes_segmentos(res)
    texto = memoria_bajantes.memoria_bajantes(res)
    assert "BAJANTES" in texto
    _sin_marcado_pendiente(segs)


def test_memoria_conductales():
    tramos = [conductales.TramoConductal("1d", 7.5, 15, 12.948,
                                         diametro_mm=160, pendiente=0.01,
                                         n=0.009, cota_inicial=-0.2)]
    res = conductales.calcular_red(tramos, 100)
    segs = memoria_conductales.memoria_conductales_segmentos(res, 100)
    texto = memoria_conductales.memoria_conductales(res, 100)
    assert "CONDUCTALES" in texto
    assert "COSTO" in texto.upper() or "PRESUPUESTO" in texto.upper()
    _sin_marcado_pendiente(segs)
