"""
Validacion de bajantes pluviales verticales (flujo anular, Wyly-Eaton).

Referencia numerica: EN 12056-3, Tabla 8 (via HR Wallingford SR 620). Con
k_B = 0.25 mm y f = 0.33 la ecuacion se reduce a Q = 5.0e-5 * d^(8/3) [l/s].
"""

import pytest

from ingrohydra.core import bajante
from ingrohydra.core import lluvia, cubierta
from ingrohydra.datos import bajantes as datos
from ingrohydra.procedimientos import bajantes as proc


# --- core: ecuacion de Wyly-Eaton ------------------------------------------

def test_capacidad_100mm_coincide_con_tabla_norma():
    # Ø100 mm, f = 0.33, k_B = 0.25 -> ~10.7 l/s (Tabla 8 de EN 12056-3).
    cap = bajante.capacidad(100.0)
    assert cap.caudal_ls == pytest.approx(10.7, abs=0.1)
    assert cap.caudal_m3s == pytest.approx(cap.caudal_ls / 1000.0)


def test_capacidad_reproduce_ecuacion_simplificada_uk():
    # Con los valores por defecto (k_B=0.25, f=0.33) la ec. 10.2 de la guia da
    # Q = 5.0e-5 * d^(8/3). Ese 5.0e-5 es el redondeo de la constante exacta
    # (2.5e-4 * 0.25^(-1/6) * 0.33^(5/3) = 4.965e-5), que es la que usa el core
    # con los exponentes exactos 1/6, 8/3, 5/3; por eso ~1% de diferencia.
    for d in (50.0, 75.0, 110.0, 150.0):
        esperado = 5.0e-5 * d ** (8.0 / 3.0)
        assert bajante.capacidad(d).caudal_ls == pytest.approx(esperado, rel=1e-2)


def test_capacidad_escala_como_diametro_a_la_8_3():
    # Duplicar el diametro multiplica la capacidad por 2^(8/3).
    q1 = bajante.capacidad(75.0).caudal_ls
    q2 = bajante.capacidad(150.0).caudal_ls
    assert q2 / q1 == pytest.approx(2 ** (8.0 / 3.0), rel=1e-9)


def test_mayor_llenado_mas_capacidad():
    q020 = bajante.capacidad(110.0, factor_llenado=0.20).caudal_ls
    q033 = bajante.capacidad(110.0, factor_llenado=0.33).caudal_ls
    assert q033 > q020


def test_mayor_rugosidad_menos_capacidad():
    lisa = bajante.capacidad(110.0, rugosidad_mm=0.10).caudal_ls
    rugosa = bajante.capacidad(110.0, rugosidad_mm=1.00).caudal_ls
    assert rugosa < lisa


def test_diametro_requerido_es_inverso_de_capacidad():
    # Partimos de un diametro, calculamos su capacidad y recuperamos el diametro.
    cap = bajante.capacidad(90.0)
    d = bajante.diametro_requerido(cap.caudal_m3s)
    assert d == pytest.approx(90.0, rel=1e-9)


def test_entradas_invalidas():
    with pytest.raises(ValueError):
        bajante.capacidad(0)
    with pytest.raises(ValueError):
        bajante.capacidad(100, factor_llenado=0)
    with pytest.raises(ValueError):
        bajante.capacidad(100, factor_llenado=1.5)
    with pytest.raises(ValueError):
        bajante.capacidad(100, rugosidad_mm=0)


# --- procedimiento: seleccion por tramo ------------------------------------

def test_seleccion_toma_el_menor_que_cumple():
    # Caudal apenas mayor que la capacidad de la Ø90 -> debe subir a la Ø110.
    cap90 = bajante.capacidad(datos.interno("90")).caudal_m3s
    r = proc.seleccionar(cap90 * 1.01, tramo="1d")
    assert r.nominal == "110"
    assert r.verifica
    assert r.capacidad_m3s >= r.aporte_m3s


def test_seleccion_sin_diametro_suficiente_marca_no_verifica():
    # Un caudal enorme no lo cubre ninguna bajante de la tabla.
    r = proc.seleccionar(1.0, tramo="X")   # 1 m3/s
    assert not r.verifica
    assert r.nominal == "200"              # devuelve el mayor disponible
    assert r.eficiencia < 1


def test_dimensionar_tramos_desde_cubierta_y_lluvia():
    # Faldon repartido en 4 bajadas; cada tramo evacua A_faldon/4 con I=100.
    c = cubierta.cubierta(largo_faldon=20, ancho_faldon=8, n_tramos=4)
    q_tramo = lluvia.aporte(100, c.area_por_tramo).caudal_m3s
    aportes = [(f"{i+1}d", q_tramo) for i in range(c.n_tramos)]
    res = proc.dimensionar_tramos(aportes)
    assert len(res) == 4
    for r in res:
        assert r.verifica
        assert r.capacidad_m3s >= r.aporte_m3s
        # todos los tramos son iguales -> mismo diametro
        assert r.nominal == res[0].nominal


def test_aporte_cero_muestra_nd_y_no_inf():
    """Sin aporte la eficiencia es infinita: tabla, esquema y memoria dicen "N/D", nunca "inf"."""
    from ingrohydra.procedimientos import bajantes as proc
    from ingro_brand.memoria import a_texto
    from ingrohydra.reporte import comun, memoria_bajantes
    from ingrohydra.reporte.memoria import texto_eficiencia
    r = proc.dimensionar_tramos([("Seca", 0.0)])
    assert texto_eficiencia(r[0].eficiencia) == "N/D"
    texto = a_texto(comun.memoria_de("Bajantes", memoria_bajantes.memoria_bajantes_segmentos(r, 0.33, 0.25)))
    assert "inf" not in texto and "N/D" in texto
