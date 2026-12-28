"""
Validación del módulo de cargas/combinaciones de IngroCZ.

Las combinaciones son las de CIRSOC 101-2025 art. 2.3.2, las mismas que usa
Ingroma Fundar: con pendiente 0° y valores ya lineales (es_valor_lineal=True),
`q_fuerte` tiene que dar, número a número, la suma escrita al lado de cada caso.

Además se prueba lo propio de una correa: la descomposición biaxial por la
pendiente de la cubierta y el ancho tributario (separación entre correas).
"""

import math

import pytest

from ingrocz.dominio import (
    TipoAccion, HipotesisDeCarga, OpcionesCombinacion, TipoCombinacion,
    GeometriaPortico,
)
from ingrocz.cargas import (
    generar_ultimas, generar_servicio, generar_todas, carga_correa_local,
    pasos_hipotesis, pasos_de_combinacion,
)
from ingrocz.unidades import TON_A_KN, ton_a_kN


GEO0 = GeometriaPortico(separacion_porticos=6.0, separacion_correas=1.5, pendiente_grados=0.0)


def _hip(nombre, tipo, valor):
    # es_valor_lineal=True: sin pasar por el ancho tributario (eso se prueba aparte).
    return HipotesisDeCarga(nombre, tipo, valor, es_valor_lineal=True)


def _base():
    return [
        _hip("PP", TipoAccion.D, 100.0),
        _hip("Sob", TipoAccion.L, 50.0),
        _hip("Cub", TipoAccion.Lr, 20.0),
        _hip("V180", TipoAccion.W, -30.0),
    ]


def _find_qf(combos, qf, tol=1e-6):
    for c in combos:
        if math.isclose(c.q_fuerte, qf, abs_tol=tol):
            return c
    return None


# --- Combinaciones del 2.3.2 ------------------------------------------------
def test_1_solo_permanente():
    combos = generar_ultimas([_hip("PP", TipoAccion.D, 100.0)], GEO0)
    c = _find_qf(combos, 140.0)          # 1.4·100
    assert c is not None
    assert c.tipo is TipoCombinacion.ULTIMA
    assert "2.3.2-1" in c.nombre


def test_2_con_f1_default():
    combos = generar_ultimas(_base(), GEO0)
    # 1.2·100 + 1.6·50 + 0.5·20 = 210
    c = _find_qf(combos, 210.0)
    assert c is not None
    assert "2.3.2-2" in c.nombre and "0.5·Lr" in c.nombre


def test_4_viento_mayorado():
    combos = generar_ultimas(_base(), GEO0)
    # 1.2·100 + 1.6·(-30) + 0.5·50 + 0.5·20 = 107
    assert _find_qf(combos, 107.0) is not None


def test_6_levantamiento():
    combos = generar_ultimas(_base(), GEO0)
    # 0.9·100 + 1.6·(-30) = 42
    c = _find_qf(combos, 42.0)
    assert c is not None
    assert "2.3.2-6" in c.nombre


def test_factor_viento_configurable():
    combos = generar_ultimas(_base(), GEO0, OpcionesCombinacion(factor_viento=1.5))
    assert _find_qf(combos, 45.0) is not None    # 0.9·100 + 1.5·(-30)


def test_W_acompanante_de_la_3_es_la_mitad_del_factor_de_viento():
    """2.3.2-3: 0,8·W con viento de servicio (fw=1,6) y 0,5·W con viento ya a
    nivel último (fw=1,0)."""
    # 1.2·100 + 1.6·20 + 0.8·(-30) = 128
    c = _find_qf(generar_ultimas(_base(), GEO0), 128.0)
    assert c is not None and "2.3.2-3" in c.nombre and "0.8·W" in c.nombre
    # 1.2·100 + 1.6·20 + 0.5·(-30) = 137
    c = _find_qf(generar_ultimas(_base(), GEO0, OpcionesCombinacion(factor_viento=1.0)), 137.0)
    assert c is not None and "2.3.2-3" in c.nombre and "0.5·W" in c.nombre


def test_f1_igual_1():
    # f1 solo debe afectar el término L de 2.3.2-3/2.3.2-4 (nunca Lr, que
    # usa siempre el factor fijo 0.5 en 2.3.2-2/2.3.2-4 — CIRSOC 101-2025 art. 2.3.2).
    combos = generar_ultimas(_base(), GEO0, OpcionesCombinacion(f1=1.0))
    c = _find_qf(combos, 202.0)   # 2.3.2-3: 1.2·100 + 1.6·20 + 1.0·50
    assert c is not None
    assert "2.3.2-3" in c.nombre
    # 2.3.2-2 no debe cambiar con f1: Lr sigue con factor fijo 0.5.
    assert _find_qf(combos, 210.0) is not None   # 1.2·100 + 1.6·50 + 0.5·20


def test_suma_dentro_de_tipo():
    hip = [_hip("PP", TipoAccion.D, 60.0), _hip("Losa", TipoAccion.D, 40.0)]
    combos = generar_ultimas(hip, GEO0)
    assert _find_qf(combos, 140.0) is not None   # 1.4·(60+40)


def test_servicio_incluye_D_y_combinadas():
    combos = generar_servicio(_base(), GEO0)
    assert all(c.tipo is TipoCombinacion.SERVICIO for c in combos)
    assert _find_qf(combos, 100.0) is not None   # Serv-1: D
    assert _find_qf(combos, 150.0) is not None   # Serv-2: D+L


def test_generar_todas_mezcla_tipos():
    combos = generar_todas(_base(), GEO0)
    tipos = {c.tipo for c in combos}
    assert TipoCombinacion.SERVICIO in tipos
    assert TipoCombinacion.ULTIMA in tipos


# --- Parte NUEVA de IngroCZ: ancho tributario + descomposición biaxial -----
def test_ancho_tributario():
    geo = GeometriaPortico(separacion_porticos=6.0, separacion_correas=1.5, pendiente_grados=0.0)
    h = HipotesisDeCarga("PP", TipoAccion.D, valor=2.0)   # kN/m²
    s = carga_correa_local(h, geo)
    assert math.isclose(s.q_fuerte, 2.0 * 1.5)            # 3.0 kN/m
    assert math.isclose(s.q_debil, 0.0, abs_tol=1e-9)


def test_descomposicion_biaxial_gravitatoria():
    geo = GeometriaPortico(separacion_porticos=6.0, separacion_correas=1.0, pendiente_grados=30.0)
    h = HipotesisDeCarga("PP", TipoAccion.D, valor=10.0, es_valor_lineal=True)
    s = carga_correa_local(h, geo)
    theta = math.radians(30.0)
    assert math.isclose(s.q_fuerte, 10.0 * math.cos(theta))
    assert math.isclose(s.q_debil, 10.0 * math.sin(theta))
    # Pitágoras: la resultante debe conservar el módulo de la carga vertical.
    assert math.isclose(math.hypot(s.q_fuerte, s.q_debil), 10.0)


def test_viento_no_se_descompone_por_pendiente():
    geo = GeometriaPortico(separacion_porticos=6.0, separacion_correas=1.0, pendiente_grados=30.0)
    h = HipotesisDeCarga("Succion", TipoAccion.W, valor=-15.0, es_valor_lineal=True)
    s = carga_correa_local(h, geo)
    assert math.isclose(s.q_fuerte, -15.0)   # va directo, sin proyectar
    assert math.isclose(s.q_debil, 0.0, abs_tol=1e-9)


# --- Correa LATERAL: las gravitatorias, enteras al eje débil ---------------
def test_correa_lateral_lleva_el_peso_al_eje_debil():
    geo = GeometriaPortico(separacion_porticos=6.0, separacion_correas=1.0,
                            pendiente_grados=30.0, correa_lateral=True)
    h = HipotesisDeCarga("PP", TipoAccion.D, valor=10.0, es_valor_lineal=True)
    s = carga_correa_local(h, geo)
    # Con el alma perpendicular a la pared, el peso flexiona el perfil de costado:
    # va íntegro al eje débil, sin importar la pendiente que traiga la geometría.
    assert math.isclose(s.q_fuerte, 0.0, abs_tol=1e-9)
    assert math.isclose(s.q_debil, 10.0)


def test_correa_lateral_viento_igual_que_cubierta():
    geo_cubierta = GeometriaPortico(separacion_porticos=6.0, separacion_correas=1.0, pendiente_grados=30.0)
    geo_lateral = GeometriaPortico(separacion_porticos=6.0, separacion_correas=1.0,
                                    pendiente_grados=30.0, correa_lateral=True)
    h = HipotesisDeCarga("Succion", TipoAccion.W, valor=-15.0, es_valor_lineal=True)
    s_cubierta = carga_correa_local(h, geo_cubierta)
    s_lateral = carga_correa_local(h, geo_lateral)
    assert s_cubierta == s_lateral


# --- Ingreso de cargas en TONELADAS ----------------------------------------
def test_ton_a_kN_factor():
    # 1 Ton (tonf) = 9.80665 kN
    assert math.isclose(TON_A_KN, 9.80665)
    assert math.isclose(ton_a_kN(1.0), 9.80665)


def test_hipotesis_desde_ton_equivale_a_kN():
    geo = GeometriaPortico(separacion_porticos=6.0, separacion_correas=1.5, pendiente_grados=0.0)
    h_ton = HipotesisDeCarga.desde_ton("PP", TipoAccion.D, 2.0, es_valor_lineal=True)
    h_kn = HipotesisDeCarga("PP", TipoAccion.D, 2.0 * TON_A_KN, es_valor_lineal=True)
    assert math.isclose(h_ton.valor, h_kn.valor)
    s = carga_correa_local(h_ton, geo)
    assert math.isclose(s.q_fuerte, 2.0 * TON_A_KN)


# --- Memoria de cálculo del análisis de cargas: nada reducido al resultado ---
def test_pasos_hipotesis_no_lineal_gravitatoria_reproduce_el_resultado():
    geo = GeometriaPortico(separacion_porticos=6.0, separacion_correas=1.5, pendiente_grados=10.0)
    h = HipotesisDeCarga("Peso propio", TipoAccion.D, valor=0.15, es_valor_lineal=False)
    s = carga_correa_local(h, geo)
    pasos = pasos_hipotesis(h, geo)

    variables = {p.variable: p.valor for p in pasos}
    assert math.isclose(variables["valor"], 0.15)
    assert math.isclose(variables["s"], 1.5)
    assert math.isclose(variables["q"], 0.15 * 1.5)
    assert math.isclose(variables["θ"], 10.0)
    assert math.isclose(variables["q_fuerte"], s.q_fuerte)
    assert math.isclose(variables["q_débil"], s.q_debil)


def test_pasos_hipotesis_viento_no_descompone():
    geo = GeometriaPortico(separacion_porticos=6.0, separacion_correas=1.0, pendiente_grados=30.0)
    h = HipotesisDeCarga("Succion", TipoAccion.W, valor=-15.0, es_valor_lineal=True)
    pasos = pasos_hipotesis(h, geo)
    variables = {p.variable: p.valor for p in pasos}
    assert "θ" not in variables   # el viento no se descompone por pendiente
    assert math.isclose(variables["q"], -15.0)
    assert math.isclose(variables["q_fuerte"], -15.0)
    assert math.isclose(variables["q_débil"], 0.0, abs_tol=1e-9)


def test_pasos_de_combinacion_reproduce_el_resultado_termino_a_termino():
    geo = GeometriaPortico(separacion_porticos=6.0, separacion_correas=1.0, pendiente_grados=0.0)
    hip = [
        HipotesisDeCarga("PP", TipoAccion.D, 1.0, es_valor_lineal=True),
        HipotesisDeCarga("Uso", TipoAccion.L, 2.0, es_valor_lineal=True),
    ]
    combos = {c.nombre: c for c in generar_ultimas(hip, geo)}
    c = combos["2.3.2-2: 1.2·D + 1.6·L"]
    assert c.terminos   # se capturó la traza de términos
    pasos = pasos_de_combinacion(c)

    aportes_fuerte = {p.variable: p.valor for p in pasos if p.variable.endswith("→ q_fuerte")}
    assert math.isclose(aportes_fuerte["D → q_fuerte"], 1.2 * 1.0)
    assert math.isclose(aportes_fuerte["L → q_fuerte"], 1.6 * 2.0)

    totales = {p.variable: p.valor for p in pasos}
    assert math.isclose(totales["q_fuerte total"], c.q_fuerte)
    assert math.isclose(totales["q_débil total"], c.q_debil)
    # Suma de aportes == total (nada se pierde en el redondeo de la traza)
    assert math.isclose(sum(t.aporte_fuerte for t in c.terminos), c.q_fuerte)


def test_pasos_de_combinacion_vacia_sin_terminos():
    from ingrocz.dominio import Combinacion
    c = Combinacion(nombre="a mano", tipo=TipoCombinacion.ULTIMA, q_fuerte=5.0, q_debil=0.0)
    assert pasos_de_combinacion(c) == []


# --- Sismo (2.3.2-5 y 2.3.2-7) e industrial (adicional, opcional) ----------
def _por_ecuacion(combos, ecuacion):
    return [c for c in combos if ecuacion in c.nombre]


def test_5_sismo_lleva_L_y_S_pero_no_Lr():
    # 1.2·D + 1.0·E + f1·L + f2·S
    hips = [_hip("PP", TipoAccion.D, 100.0), _hip("Sob", TipoAccion.L, 50.0), _hip("Cub", TipoAccion.Lr, 20.0),
            _hip("Nieve", TipoAccion.S, 10.0), _hip("Sismo", TipoAccion.E, 40.0)]
    c5 = _por_ecuacion(generar_ultimas(hips, GEO0), "2.3.2-5")
    assert len(c5) == 1
    assert c5[0].q_fuerte == pytest.approx(1.2 * 100 + 1.0 * 40 + 0.5 * 50 + 0.2 * 10)   # 187

    c5 = _por_ecuacion(generar_ultimas(hips, GEO0, OpcionesCombinacion(f1=1.0, f2=0.7)), "2.3.2-5")
    assert c5[0].q_fuerte == pytest.approx(120 + 40 + 50 + 7)                            # 217


def test_5_una_combinacion_por_cada_hipotesis_de_sismo():
    hips = [_hip("PP", TipoAccion.D, 100.0), _hip("Sx", TipoAccion.E, 40.0),
            _hip("Sy", TipoAccion.E, -25.0)]
    c5 = _por_ecuacion(generar_ultimas(hips, GEO0), "2.3.2-5")
    assert sorted(round(c.q_fuerte, 6) for c in c5) == [95.0, 160.0]   # 120-25 y 120+40


def test_7_levantamiento_con_sismo():
    hips = [_hip("PP", TipoAccion.D, 100.0), _hip("Sismo", TipoAccion.E, -40.0)]
    c7 = _por_ecuacion(generar_ultimas(hips, GEO0), "2.3.2-7")
    assert [c.q_fuerte for c in c7] == [pytest.approx(0.9 * 100 - 40.0)]      # 50


def test_industrial_es_opcional():
    assert _por_ecuacion(generar_ultimas(_base(), GEO0), "Industrial") == []
    assert _por_ecuacion(generar_ultimas(_base(), GEO0, OpcionesCombinacion(incluir_industrial=True)),
                         "Industrial") != []


def test_industrial_con_lr():
    # 1.2·D + 1.6·L + f1·Lr + 0.8·W = 120 + 80 + 0.5·20 - 24
    op = OpcionesCombinacion(incluir_industrial=True)
    c7 = _por_ecuacion(generar_ultimas(_base(), GEO0, op), "Industrial")
    assert any(c.q_fuerte == pytest.approx(186.0) for c in c7)
    # con f1 = 1.0 solo cambia el término Lr de esta combinación
    op = OpcionesCombinacion(incluir_industrial=True, f1=1.0)
    c7 = _por_ecuacion(generar_ultimas(_base(), GEO0, op), "Industrial")
    assert any(c.q_fuerte == pytest.approx(196.0) for c in c7)


def test_industrial_con_nieve_usa_factor_fijo_05():
    # 1.2·D + 1.6·L + 0.5·S + 0.8·W = 120 + 80 + 0.5·30 - 24 = 191 (f1 no interviene en S)
    hips = [_hip("PP", TipoAccion.D, 100.0), _hip("Sob", TipoAccion.L, 50.0),
            _hip("Nieve", TipoAccion.S, 30.0), _hip("V", TipoAccion.W, -30.0)]
    for f1 in (0.5, 1.0):
        c7 = _por_ecuacion(generar_ultimas(hips, GEO0, OpcionesCombinacion(incluir_industrial=True, f1=f1)),
                           "Industrial")
        assert any(c.q_fuerte == pytest.approx(191.0) for c in c7)


def test_empuje_H_suma_con_16_o_descarga_con_09():
    """El empuje del suelo entra en todas las últimas con 1,6 si suma y con 0,9 si
    descarga: se generan las dos."""
    hips = [_hip("PP", TipoAccion.D, 100.0), _hip("Suelo", TipoAccion.H, 20.0)]
    c1 = _por_ecuacion(generar_ultimas(hips, GEO0), "2.3.2-1")
    assert sorted(c.q_fuerte for c in c1) == pytest.approx([140 + 0.9 * 20, 140 + 1.6 * 20])


def test_ninguna_combinacion_queda_sin_acciones():
    """Solo viento: 1,4·D no tiene nada que combinar y no se informa."""
    combos = generar_todas([_hip("V", TipoAccion.W, -30.0)], GEO0)
    assert combos and all(c.terminos for c in combos)
    # Con todas las cargas en cero queda una de cada tipo, para que la correa igual se calcule.
    nulas = generar_todas([_hip("PP", TipoAccion.D, 0.0)], GEO0)
    assert [c.tipo for c in nulas] == [TipoCombinacion.SERVICIO, TipoCombinacion.ULTIMA]


# --- Sobrecarga alternada (L por luces en correas continuas) ---------------
def test_patrones_alternados():
    from ingrocz.cargas import patrones_alternados
    assert patrones_alternados(1) == []
    assert patrones_alternados(2) == [(0,), (1,)]
    assert patrones_alternados(3) == [(0, 2), (1,), (0, 1), (1, 2)]
    assert patrones_alternados(4) == [(0, 2), (1, 3), (0, 1, 3), (1, 2), (0, 2, 3)]


def _geo_continua(n):
    return GeometriaPortico(separacion_porticos=6.0, separacion_correas=1.5,
                            condicion_apoyo="continua", n_luces=n)


def test_alternada_solo_en_combinaciones_con_L():
    combos = generar_ultimas(_base(), _geo_continua(3))
    alternadas = [c for c in combos if c.luces_con_L is not None]
    assert alternadas and all("[L en vanos" in c.nombre for c in alternadas)
    assert all(any(t.etiqueta == "L" for t in c.terminos) for c in alternadas)
    sin = generar_ultimas([_hip("PP", TipoAccion.D, 100.0), _hip("Cub", TipoAccion.Lr, 20.0)], _geo_continua(3))
    assert all(c.luces_con_L is None for c in sin)
    simple = generar_ultimas(_base(), GEO0)
    assert all(c.luces_con_L is None for c in simple)
    apagada = generar_ultimas(_base(), _geo_continua(3), OpcionesCombinacion(sobrecarga_alternada=False))
    assert all(c.luces_con_L is None for c in apagada)


def test_q_por_luz_saca_L_de_las_luces_descargadas():
    c = next(c for c in generar_ultimas(_base(), _geo_continua(2)) if c.luces_con_L == (0,)
             and c.nombre.startswith("2.3.2-2"))
    q_L = 1.6 * 50.0
    assert c.q_por_luz("fuerte", 2) == pytest.approx([c.q_fuerte, c.q_fuerte - q_L])


def test_momento_positivo_maximo_con_L_en_un_solo_vano():
    """Dos luces con L solo en una: M+ = 49/512·q·L² (contra 0,0703·q·L²
    con las dos luces cargadas)."""
    from ingrocz.analisis_correa import envolvente_correa
    q = 10.0
    combos = generar_ultimas([_hip("Sob", TipoAccion.L, q)], _geo_continua(2))
    env = envolvente_correa(combos, _geo_continua(2), EI_normal=1000.0, EI_solape=1000.0)
    M_max = max(float(r.resultado.M.max()) for r in env.resultados)
    assert M_max == pytest.approx(49 / 512 * 1.6 * q * 36.0, rel=1e-3)


# --- Nivel del viento (W de servicio vs W último) -----------------------------
def test_viento_de_servicio_y_ultimo_cambian_ultimas_y_servicio():
    """Con W último (fw=1,0): 2.3.2-6 lleva 1,0·W, la W acompañante 0,5·W y el
    servicio 0,6·W. Con W de servicio (fw=1,6): 1,6·W, 0,8·W y 1,0·W."""
    hip = [_hip("PP", TipoAccion.D, 100.0), _hip("Cub", TipoAccion.Lr, 40.0),
           _hip("Succion", TipoAccion.W, -30.0)]
    s16 = generar_todas(hip, GEO0, OpcionesCombinacion(factor_viento=1.6))
    s10 = generar_todas(hip, GEO0, OpcionesCombinacion(factor_viento=1.0))
    # 2.3.2-6: 0.9·100 + fw·(−30)
    assert _find_qf(s16, 42.0) is not None and _find_qf(s10, 60.0) is not None
    # 2.3.2-3 con W: 1.2·100 + 1.6·40 + fw/2·(−30)
    assert "2.3.2-3" in _find_qf(s16, 160.0).nombre
    assert "2.3.2-3" in _find_qf(s10, 169.0).nombre
    # Servicio: Serv-5 = D + fws·W ; Serv-7 = 0.6·D + fws·W
    assert _find_qf(s16, 70.0) is not None and _find_qf(s16, 30.0) is not None
    assert _find_qf(s10, 82.0) is not None and _find_qf(s10, 42.0) is not None
    assert all(c.tipo is TipoCombinacion.SERVICIO for c in s10 if c.nombre.startswith("Serv-"))


def test_factor_viento_servicio_y_acompanante_en_opciones():
    assert OpcionesCombinacion(factor_viento=1.6).factor_viento_servicio == 1.0
    assert OpcionesCombinacion(factor_viento=1.5).factor_viento_servicio == 1.0
    assert OpcionesCombinacion(factor_viento=1.0).factor_viento_servicio == 0.6
    assert math.isclose(OpcionesCombinacion(factor_viento=1.6).factor_viento_acompanante, 0.8)
    assert math.isclose(OpcionesCombinacion(factor_viento=1.0).factor_viento_acompanante, 0.5)
