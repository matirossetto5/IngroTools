"""Tests de ``ejecutar_edificio_sprfv.py`` (capa de runner/CLI, fuera
del núcleo ``viento102/`` -- ver ESTADO_PROYECTO.md secc. 7).

Cubre específicamente el bug encontrado en el análisis de la sesión:
``calcular_resultados`` dejaba escapar un ``ValueError`` crudo (en vez
de ``ErrorEntrada``) cuando ``h`` o la altura de abertura quedaban
fuera del rango válido de ``calcular_kz`` ([0, 1000] m, Art. 1.13.1) --
eso rompía tanto la CLI (traceback sin formatear) como el redibujado
en vivo de la GUI (excepción no capturada en el callback de Qt).
"""

from __future__ import annotations

import argparse
import math

import pytest

from gui.ejecutar_edificio_sprfv import ErrorEntrada, calcular_resultados, generar_reporte, validar_datos_viento


def _args(**overrides) -> argparse.Namespace:
    base = dict(
        cumbrera=40.0,
        normal_cumbrera=20.0,
        altura=8.0,
        theta=15.0,
        v=45.0,
        exposicion="C",
        clasificacion="cerrado",
        kzt=1.0,
        altitud=0.0,
        altura_abertura=None,
        g=None,
    )
    base.update(overrides)
    return argparse.Namespace(**base)


def test_calcular_resultados_valores_por_defecto_no_falla():
    r = calcular_resultados(_args())
    assert r.qh > 0


def test_altura_excesiva_levanta_error_entrada_no_value_error():
    """h > 1000 m excede la validez del perfil de Kz (Art. 1.13.1) --
    debe informarse como ErrorEntrada, no como ValueError crudo."""
    with pytest.raises(ErrorEntrada):
        calcular_resultados(_args(altura=1500.0))


def test_altura_abertura_negativa_levanta_error_entrada():
    with pytest.raises(ErrorEntrada):
        calcular_resultados(_args(clasificacion="parcialmente_cerrado", altura_abertura=-5.0))


def test_altura_abertura_excesiva_levanta_error_entrada():
    with pytest.raises(ErrorEntrada):
        calcular_resultados(_args(clasificacion="parcialmente_cerrado", altura_abertura=1500.0))


def test_theta_excesivo_levanta_error_entrada():
    """theta >= 90° ahora se rechaza en PlantaEdificio (ver
    viento102/tests/test_tipos.py) -- acá se verifica que el error
    llegue envuelto en ErrorEntrada hasta la capa de reporte."""
    with pytest.raises(ErrorEntrada):
        generar_reporte(_args(theta=150.0))


def test_exposicion_invalida_levanta_error_entrada_no_value_error():
    """``CategoriaExposicion(args.exposicion)`` con un valor fuera de
    B/C/D levantaba un ValueError crudo (p. ej. si args viene de un
    lugar que no pasó por el ``choices`` de argparse, como la GUI) --
    debe informarse como ErrorEntrada."""
    try:
        calcular_resultados(_args(exposicion="Z"))
        pytest.fail("Se esperaba ErrorEntrada")
    except ErrorEntrada:
        pass
    except ValueError:
        pytest.fail("ValueError sin envolver escapó de calcular_resultados (bug no corregido)")


def test_clasificacion_invalida_levanta_error_entrada_no_key_error():
    """``_NOMBRES_CLASIFICACION[args.clasificacion]`` con una clave
    inexistente levantaba un KeyError crudo -- debe informarse como
    ErrorEntrada."""
    try:
        calcular_resultados(_args(clasificacion="no_existe"))
        pytest.fail("Se esperaba ErrorEntrada")
    except ErrorEntrada:
        pass
    except KeyError:
        pytest.fail("KeyError sin envolver escapó de calcular_resultados (bug no corregido)")


def test_generar_reporte_altura_excesiva_no_escapa_value_error_crudo():
    """Reproduce el bug tal como lo dispararía la CLI/GUI: llamar
    generar_reporte (lo que usan ejecutar() y la pestaña de ui/)
    con un dato fuera de rango debe dar ErrorEntrada, nunca un
    ValueError sin envolver."""
    try:
        generar_reporte(_args(altura=1500.0))
    except ErrorEntrada:
        pass
    except ValueError:
        pytest.fail("ValueError sin envolver escapó de generar_reporte (bug no corregido)")


@pytest.mark.parametrize("kw", [dict(v=0.0), dict(v=-45.0), dict(kzt=0.9), dict(kzt=-1.0)])
def test_v_o_kzt_sin_sentido_fisico_levantan_error_entrada(kw):
    # Antes, V = -45 y Kzt = -1 daban qh = -1006 N/m² e invertían el signo de todas las presiones.
    with pytest.raises(ErrorEntrada):
        calcular_resultados(_args(**kw))


def test_v_fuera_del_rango_habitual_avisa_sin_bloquear():
    r = calcular_resultados(_args(v=162.0))         # 162 km/h cargados como m/s
    assert r.avisos and "km/h" in r.avisos[0]
    assert "ADVERTENCIAS" in generar_reporte(_args(v=162.0))
    assert calcular_resultados(_args()).avisos == []


def test_avisos_rigidez_solo_para_edificios_altos_o_esbeltos():
    from gui.ejecutar_edificio_sprfv import avisos_rigidez

    assert avisos_rigidez(15.0, 20.0) == []
    assert "flexible" in avisos_rigidez(150.0, 50.0)[0]
    assert "flexible" in avisos_rigidez(30.0, 6.0)[0]


# --- Métodos de factor de ráfaga (agregados al contrastar con la calculadora web, estado/13) --------

def _args_g(**extra):
    import argparse
    base = dict(cumbrera=40.0, normal_cumbrera=20.0, altura=8.0, theta=15.0, v=45.0, exposicion="C",
                clasificacion="cerrado", kzt=1.0, altitud=0.0, altura_abertura=None, g=None)
    base.update(extra)
    return argparse.Namespace(**base)


def test_g_por_defecto_sigue_siendo_0_85_sin_los_argumentos_nuevos():
    from gui.ejecutar_edificio_sprfv import calcular_resultados
    assert calcular_resultados(_args_g()).g == 0.85


def test_g_rigido_calculado_es_la_envolvente_de_las_dos_direcciones():
    from gui.ejecutar_edificio_sprfv import calcular_resultados
    from viento102.edificio_sprfv.factor_rafaga import calcular_g_rigido_completo
    from viento102.edificio_sprfv.tipos import (CategoriaExposicion, DireccionViento, PlantaEdificio,
                                                geometria_para_direccion)
    r = calcular_resultados(_args_g(metodo_g="rigido_calculado"))
    planta = PlantaEdificio(dimension_cumbrera=40.0, dimension_normal_cumbrera=20.0, h=8.0, theta=15.0)
    esperado = max(calcular_g_rigido_completo(geometria_para_direccion(planta, d), 45.0, CategoriaExposicion.C)
                   for d in DireccionViento)
    assert r.g == pytest.approx(esperado)
    assert any("Ec. 1.9-6" in linea for linea in r.detalle_g)


def test_gf_flexible_con_n1_dato_y_con_n1_estimada():
    from gui.ejecutar_edificio_sprfv import ErrorEntrada, calcular_resultados
    r = calcular_resultados(_args_g(altura=40.0, theta=5.0, metodo_g="flexible", n1=0.4, beta=0.01))
    assert r.g > 0.85
    estimada = calcular_resultados(_args_g(altura=40.0, theta=5.0, metodo_g="flexible",
                                           n1=None, sistema_n1="portico_acero", beta=0.01))
    assert any("Ec. 1.9-2" in linea for linea in estimada.detalle_g)
    assert any("< 1 Hz" in aviso for aviso in estimada.avisos)
    with pytest.raises(ErrorEntrada):
        calcular_resultados(_args_g(metodo_g="flexible", n1=None, sistema_n1=None, beta=0.01))
    with pytest.raises(ErrorEntrada):
        calcular_resultados(_args_g(metodo_g="flexible", n1=0.5, beta=0.0))


def test_g_forzado_tiene_prioridad_sobre_el_metodo():
    from gui.ejecutar_edificio_sprfv import calcular_resultados
    assert calcular_resultados(_args_g(g=0.9, metodo_g="flexible")).g == 0.9


def test_aviso_de_altura_gradiente_en_el_reporte():
    from gui.ejecutar_edificio_sprfv import calcular_resultados
    r = calcular_resultados(_args_g(altura=620.0, theta=5.0, cumbrera=700.0, normal_cumbrera=700.0, exposicion="D"))
    assert any("C 1.13.1" in aviso for aviso in r.avisos)


@pytest.mark.parametrize(
    "kw",
    [
        dict(v=float("nan")), dict(v=float("inf")), dict(kzt=float("nan")), dict(kzt=float("inf")),
        dict(kzt=6.0), dict(altitud=-1e5), dict(altitud=1e5), dict(altitud=float("nan")),
        dict(g=0.0), dict(g=-1.0), dict(g=float("nan")), dict(g=10.0),
        dict(categoria_riesgo="X"),
        dict(clasificacion="parcialmente_cerrado", altura_abertura=float("nan")),
    ],
)
def test_entradas_no_finitas_o_fuera_de_rango_levantan_error_entrada(kw):
    # Antes pasaban en silencio y daban qh/p = nan, inf, 1,5e8 N/m² o 0.
    with pytest.raises(ErrorEntrada):
        calcular_resultados(_args(**kw))


def test_abertura_mas_alta_que_la_cubierta_avisa_sin_bloquear():
    r = calcular_resultados(_args(clasificacion="parcialmente_cerrado", altura_abertura=50.0))
    assert any("abertura" in a for a in r.avisos)


def test_valores_razonables_en_los_limites_siguen_aceptados():
    calcular_resultados(_args(kzt=2.5, altitud=3500.0, g=0.85, categoria_riesgo="IV"))


def test_carga_minima_areas_y_comparacion():
    from gui.ejecutar_edificio_sprfv import calcular_carga_minima
    r = calcular_resultados(_args())              # 40 x 20 x h=8, θ=15°, exposición C, cerrado
    normal, paralela = calcular_carga_minima(r)
    elevacion = 20.0 / 2 * math.tan(math.radians(15.0))
    alero = 8.0 - elevacion / 2
    assert normal.area_pared == pytest.approx(40.0 * alero)
    assert normal.area_cubierta == pytest.approx(40.0 * elevacion)
    assert paralela.area_cubierta == pytest.approx(20.0 * elevacion * 0.5)   # solo el hastial triangular
    assert normal.minimo_pared_kn == pytest.approx(0.75 * normal.area_pared)
    assert normal.minimo_cubierta_kn == pytest.approx(0.40 * normal.area_cubierta)
    assert normal.gobierna_pared is False           # qh ~ 1 kN/m² >> 0,75
    assert "CARGA MÍNIMA DE VIENTO" in generar_reporte(_args())


def test_carga_minima_gobierna_con_viento_muy_bajo():
    r = calcular_resultados(_args(v=10.0))
    assert any(c.gobierna_pared for c in calcular_carga_minima_de(r))
    assert any("Art. 2.1.5" in a for a in _avisos_reporte(_args(v=10.0)))


def test_carga_minima_edificio_abierto_usa_area_frontal():
    from gui.ejecutar_edificio_sprfv import calcular_carga_minima
    r = calcular_resultados(_args(clasificacion="abierto"))
    for c in calcular_carga_minima(r):
        assert c.gobierna_pared is None and c.area_cubierta == 0.0
        assert c.minimo_pared_kn == pytest.approx(0.75 * c.area_pared)


def calcular_carga_minima_de(r):
    from gui.ejecutar_edificio_sprfv import calcular_carga_minima
    return calcular_carga_minima(r)


def _avisos_reporte(args):
    return generar_reporte(args).splitlines()


def test_rumbo_cumbrera_no_finito_se_rechaza_y_el_valido_aparece_en_la_memoria():
    import argparse as _ap
    base = dict(cumbrera=40, normal_cumbrera=20, altura=8, theta=15, v=45, exposicion="C", clasificacion="cerrado",
                kzt=1.0, altitud=0, altura_abertura=None, g=None)
    with pytest.raises(ErrorEntrada):
        validar_datos_viento(_ap.Namespace(**base, rumbo_cumbrera=float("nan")))
    txt = generar_reporte(_ap.Namespace(**base, rumbo_cumbrera=30.0))
    assert "Orientación" in txt and "NNE" in txt
    assert "Orientación" not in generar_reporte(_ap.Namespace(**base))


# ------------------------------------------------------------------ Kzt variable (por dirección y con la altura)
def _args_kzt(**kw):
    base = dict(cumbrera=40, normal_cumbrera=20, altura=8, theta=15, v=45, exposicion="C", clasificacion="cerrado",
                kzt=1.5, altitud=0, altura_abertura=None, g=None)
    base.update(kw)
    return argparse.Namespace(**base)


def test_kzt_sin_variacion_es_identico_al_comportamiento_anterior():
    from viento102.edificio_sprfv.tipos import DireccionViento
    r = calcular_resultados(_args_kzt())
    assert not r.kzt_variable
    assert set(r.kzt_por_direccion.values()) == {1.5}
    assert r.qh_por_direccion[DireccionViento.NORMAL_A_CUMBRERA] == pytest.approx(r.qh)
    assert r.qh_por_direccion[DireccionViento.PARALELA_A_CUMBRERA] == pytest.approx(r.qh)
    assert "Kzt varía" not in generar_reporte(_args_kzt())


def test_kzt_por_direccion_escala_q_y_presiones_de_cada_direccion():
    from viento102.edificio_sprfv.tipos import DireccionViento
    r1 = calcular_resultados(_args_kzt(kzt=1.5))
    r2 = calcular_resultados(_args_kzt(kzt=1.5, kzt_paralela=1.2))
    assert r2.kzt_variable
    normal, paralela = DireccionViento.NORMAL_A_CUMBRERA, DireccionViento.PARALELA_A_CUMBRERA
    assert r2.qh == pytest.approx(r1.qh)                                   # el normal no cambia
    assert r2.qh_por_direccion[paralela] == pytest.approx(r1.qh * 1.2 / 1.5)
    # Las presiones del viento normal no cambian; las del paralelo bajan en proporción a q (cerrado: sin qi propio)
    for z1, z2 in zip(r1.resultados[normal], r2.resultados[normal]):
        assert z2.p_neta == pytest.approx(z1.p_neta)
    z1, z2 = r1.resultados[paralela][0], r2.resultados[paralela][0]
    assert z2.q_utilizado == pytest.approx(z1.q_utilizado * 1.2 / 1.5)
    txt = generar_reporte(_args_kzt(kzt=1.5, kzt_paralela=1.2))
    assert "Kzt varía con la dirección" in txt and "1.200" in txt


def test_kzt_a_la_altura_de_la_abertura_cambia_qz_abertura_y_no_qh():
    from viento102.edificio_sprfv.tipos import DireccionViento
    kw = dict(clasificacion="parcialmente_cerrado", altura_abertura=4.0)
    base = calcular_resultados(_args_kzt(**kw))
    var = calcular_resultados(_args_kzt(kzt_abertura=1.3, **kw))
    assert var.kzt_variable
    assert var.qh == pytest.approx(base.qh)
    assert var.qz_abertura == pytest.approx(base.qz_abertura * 1.3 / 1.5)
    assert var.qz_abertura_por_direccion[DireccionViento.PARALELA_A_CUMBRERA] == pytest.approx(base.qz_abertura)
    assert "qz(abertura)" in generar_reporte(_args_kzt(kzt_abertura=1.3, **kw))


@pytest.mark.parametrize("campo,valor", [("kzt_paralela", 0.9), ("kzt_abertura", 9.0),
                                          ("kzt_abertura_paralela", float("nan"))])
def test_kzt_extra_invalido_se_rechaza(campo, valor):
    with pytest.raises(ErrorEntrada):
        validar_datos_viento(_args_kzt(**{campo: valor}))
