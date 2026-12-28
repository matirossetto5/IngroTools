"""
Tests del Bloque C (cálculo estructural del tronco de columna): cuantía,
cantidad de barras, separación de armadura longitudinal, estribos, empalme
espera-tronco, flexocompresión biaxial, esbeltez y pedestal de hormigón
simple (tronco sin armar).
"""

import math

from fundar.core.geometria import Base, Columna, Tronco
from fundar.core.materiales import Hormigon, Acero
from fundar.core.resultado import Estado
from fundar.core.solicitaciones import Combinacion, TipoCombinacion
from fundar.core.suelo import Suelo
from fundar.calculo import estructural as est
from fundar.calculo.pipeline import calcular_zapata
from fundar.calculo.combinada import calcular_base_combinada

HORM = Hormigon(fc=25.0)
ACERO = Acero(fy=420.0)


def _columna():
    return Columna(bx=0.40, by=0.40)


def _tronco_armado(**kwargs):
    base = dict(
        altura=1.0, n_barras_long=8, d_barras_long=0.016,
        d_estribos=0.006, sep_estribos=0.20, recubrimiento=0.040,
    )
    base.update(kwargs)
    return Tronco(**base)


# --- C.1 Recubrimiento ----------------------------------------------------
def test_recubrimiento_tronco_verifica_e_falla():
    tronco = _tronco_armado(recubrimiento=0.040)
    v = est.verif_recubrimiento_tronco(tronco)
    assert v.estado is Estado.VERIFICA

    tronco_insuf = _tronco_armado(recubrimiento=0.020)
    v2 = est.verif_recubrimiento_tronco(tronco_insuf)
    assert v2.estado is Estado.NO_VERIFICA


# --- C.2 Cuantía ------------------------------------------------------------
def test_cuantia_minima_tronco():
    col = _columna()
    # Ast = 8 * area(16mm) ~ 1608.5 mm² ; Ag = 400*400 = 160000 mm² -> rho ~0.01005
    tronco = _tronco_armado(n_barras_long=8, d_barras_long=0.016)
    v_min = est.verif_cuantia_minima_tronco(tronco, col)
    assert v_min.estado is Estado.VERIFICA

    # Muy poca armadura -> no llega al 1%.
    tronco_pobre = _tronco_armado(n_barras_long=4, d_barras_long=0.010)
    v_min2 = est.verif_cuantia_minima_tronco(tronco_pobre, col)
    assert v_min2.estado is Estado.NO_VERIFICA


def test_cuantia_maxima_tronco():
    col = _columna()
    # Cuantía exagerada (muchas barras gruesas) -> supera el 8%.
    tronco_exceso = _tronco_armado(n_barras_long=28, d_barras_long=0.025)
    v_max = est.verif_cuantia_maxima_tronco(tronco_exceso, col)
    assert v_max.estado is Estado.NO_VERIFICA

    tronco_ok = _tronco_armado()
    assert est.verif_cuantia_maxima_tronco(tronco_ok, col).estado is Estado.VERIFICA


# --- C.2 (alternativa) Pedestal de hormigón simple -------------------------
def test_pedestal_simple_esbeltez():
    col = _columna()
    tronco_corto = Tronco(altura=0.6, n_barras_long=0, recubrimiento=0.04)
    assert est.verif_esbeltez_pedestal_simple(tronco_corto, col).estado is Estado.VERIFICA

    tronco_muy_alto = Tronco(altura=2.0, n_barras_long=0, recubrimiento=0.04)
    assert est.verif_esbeltez_pedestal_simple(tronco_muy_alto, col).estado is Estado.NO_VERIFICA


def test_pedestal_simple_compresion_dentro_y_fuera_del_nucleo():
    col = _columna()
    tronco = Tronco(altura=0.6, n_barras_long=0, recubrimiento=0.04)
    combo_centrado = Combinacion(nombre="c", tipo=TipoCombinacion.ULTIMA,
                                  N=500, Vx=0, Vy=0, Mx=0, My=0)
    v = est.verif_compresion_pedestal_simple(combo_centrado, tronco, col, HORM)
    assert v.estado is Estado.VERIFICA

    # Excentricidad grande (My grande) -> fuera del núcleo -> no verifica.
    combo_exc = Combinacion(nombre="c2", tipo=TipoCombinacion.ULTIMA,
                             N=500, Vx=0, Vy=0, Mx=0, My=200)
    v2 = est.verif_compresion_pedestal_simple(combo_exc, tronco, col, HORM)
    assert v2.estado is Estado.NO_VERIFICA


# --- C.3 Cantidad mínima de barras -----------------------------------------
def test_n_barras_minimo():
    assert est.verif_n_barras_tronco(_tronco_armado(n_barras_long=8)).estado is Estado.VERIFICA
    assert est.verif_n_barras_tronco(_tronco_armado(n_barras_long=2)).estado is Estado.NO_VERIFICA


# --- C.4 Separación de armadura longitudinal -------------------------------
def test_separacion_barras_tronco_verifica():
    col = _columna()
    tronco = _tronco_armado(n_barras_long=8, d_barras_long=0.016)
    v = est.verif_separacion_barras_tronco(tronco, col)
    assert v.estado is Estado.VERIFICA


def test_separacion_barras_tronco_falla_con_muchas_barras():
    col = _columna()
    # Demasiadas barras en una sección chica -> separación libre insuficiente.
    tronco = _tronco_armado(n_barras_long=40, d_barras_long=0.016)
    v = est.verif_separacion_barras_tronco(tronco, col)
    assert v.estado is Estado.NO_VERIFICA


def test_posiciones_barras_perimetro_dentro_del_nucleo():
    col = _columna()
    tronco = _tronco_armado(n_barras_long=8, d_barras_long=0.016)
    pts = [(x, y) for x, y, _d in est._posiciones_y_diametros_barras_tronco(tronco, col)]
    d_prima = est._d_prima_tronco(tronco)
    cx, cy = col.bx / 2 - d_prima, col.by / 2 - d_prima
    assert len(pts) == 8
    for x, y in pts:
        assert -cx - 1e-9 <= x <= cx + 1e-9
        assert -cy - 1e-9 <= y <= cy + 1e-9


# --- Armadura por esquina + cara X + cara Y ---------------------------------
def test_n_barras_long_se_deriva_de_esquina_y_caras():
    tronco = _tronco_armado(n_barras_long=0, n_esquina=4, n_cara_x=1, n_cara_y=2)
    assert tronco.n_barras_long == 4 + 2 * 1 + 2 * 2


def test_n_esquina_invalido_lanza_error():
    import pytest
    with pytest.raises(ValueError):
        _tronco_armado(n_esquina=3)


def test_posiciones_barras_por_esquina_y_cara_ubica_esquinas_exactas():
    col = _columna()
    tronco = _tronco_armado(n_barras_long=0, n_esquina=4, n_cara_x=1, n_cara_y=1)
    pts = [(x, y) for x, y, _d in est._posiciones_y_diametros_barras_tronco(tronco, col)]
    d_prima = est._d_prima_tronco(tronco)
    cx, cy = col.bx / 2 - d_prima, col.by / 2 - d_prima
    assert len(pts) == 8
    esquinas_esperadas = {(cx, -cy), (cx, cy), (-cx, cy), (-cx, -cy)}
    esquinas_obtenidas = {p for p in pts if abs(abs(p[0]) - cx) < 1e-9 and abs(abs(p[1]) - cy) < 1e-9}
    assert esquinas_obtenidas == esquinas_esperadas


# --- C.5 Estribos -----------------------------------------------------------
def test_estribos_tronco_verifica_y_falla():
    col = _columna()
    tronco_ok = _tronco_armado(d_barras_long=0.016, d_estribos=0.006, sep_estribos=0.20)
    assert est.verif_estribos_tronco(tronco_ok, col).estado is Estado.VERIFICA

    tronco_mal = _tronco_armado(d_barras_long=0.016, d_estribos=0.006, sep_estribos=0.50)
    assert est.verif_estribos_tronco(tronco_mal, col).estado is Estado.NO_VERIFICA


def test_estribos_tronco_sin_cargar_no_verifica():
    col = _columna()
    tronco = _tronco_armado(d_estribos=0.0, sep_estribos=0.0)
    v = est.verif_estribos_tronco(tronco, col)
    assert v.estado is Estado.NO_VERIFICA


# --- C.6 Empalme espera-tronco ----------------------------------------------
def test_empalme_compresion_tronco():
    tronco_alto = _tronco_armado(altura=1.0, d_barras_long=0.016)
    v = est.verif_empalme_compresion_tronco(tronco_alto, 0.016, HORM, ACERO)
    assert v.estado is Estado.VERIFICA

    tronco_bajo = _tronco_armado(altura=0.10, d_barras_long=0.016)
    v2 = est.verif_empalme_compresion_tronco(tronco_bajo, 0.016, HORM, ACERO)
    assert v2.estado is Estado.NO_VERIFICA


def test_empalme_traccion_tronco_clase_b_mas_exigente_que_compresion():
    tronco = _tronco_armado(altura=1.0, d_barras_long=0.016)
    v_compresion = est.verif_empalme_compresion_tronco(tronco, 0.016, HORM, ACERO)
    v_traccion = est.verif_empalme_traccion_tronco(tronco, 0.016, HORM, ACERO)
    assert v_traccion.demanda > v_compresion.demanda  # 1.3·ld > ldc, mismo diámetro


# --- C.7 Flexocompresión -----------------------------------------------------
def test_flexocompresion_compresion_centrada_verifica():
    col = _columna()
    tronco = _tronco_armado()
    combo = Combinacion(nombre="centrada", tipo=TipoCombinacion.ULTIMA,
                         N=800, Vx=0, Vy=0, Mx=0, My=0)
    v = est.verif_flexocompresion_tronco(combo, col, tronco, HORM, ACERO)
    assert v.estado is Estado.VERIFICA
    assert v.unidad == "kN"


def test_flexocompresion_momento_excesivo_no_verifica():
    col = _columna()
    tronco = _tronco_armado()
    combo = Combinacion(nombre="momento_grande", tipo=TipoCombinacion.ULTIMA,
                         N=1350, Vx=30, Vy=22, Mx=90, My=60)
    v = est.verif_flexocompresion_tronco(combo, col, tronco, HORM, ACERO)
    assert v.estado is Estado.NO_VERIFICA


def test_flexocompresion_bajo_axial_usa_interaccion_lineal():
    col = _columna()
    tronco = _tronco_armado()
    combo = Combinacion(nombre="bajo_axial", tipo=TipoCombinacion.ULTIMA,
                         N=10, Vx=0, Vy=0, Mx=5, My=5)
    v = est.verif_flexocompresion_tronco(combo, col, tronco, HORM, ACERO)
    assert v.unidad == "(razón)"
    assert v.capacidad == 1.0


def test_flexocompresion_traccion_neta():
    col = _columna()
    tronco = _tronco_armado()
    combo = Combinacion(nombre="tracc", tipo=TipoCombinacion.ULTIMA,
                         N=-20, Vx=0, Vy=0, Mx=5, My=5)
    v = est.verif_flexocompresion_tronco(combo, col, tronco, HORM, ACERO)
    assert v.unidad == "(razón)"
    assert math.isfinite(v.demanda)


def test_po_mayor_que_pnt():
    col = _columna()
    tronco = _tronco_armado()
    Po = est._po_tronco(col, tronco, HORM, ACERO)
    Pnt = est._pnt_tronco(tronco, ACERO)
    assert Po > Pnt > 0


# --- C.8 Esbeltez ------------------------------------------------------------
def test_esbeltez_tronco_corto_verifica():
    col = _columna()
    tronco = Tronco(altura=1.0, n_barras_long=8, d_barras_long=0.016,
                     d_estribos=0.006, sep_estribos=0.2, recubrimiento=0.04)
    v = est.verif_esbeltez_tronco(col, tronco)
    assert v.estado is Estado.VERIFICA


def test_esbeltez_tronco_alto_no_verifica():
    col = _columna()
    tronco = Tronco(altura=6.0, n_barras_long=8, d_barras_long=0.016,
                     d_estribos=0.006, sep_estribos=0.2, recubrimiento=0.04)
    v = est.verif_esbeltez_tronco(col, tronco)
    assert v.estado is Estado.NO_VERIFICA


def test_esbeltez_tronco_k_pandeo_mayor_es_mas_exigente():
    col = _columna()
    tronco_fijo = Tronco(altura=2.0, n_barras_long=8, d_barras_long=0.016,
                          d_estribos=0.006, sep_estribos=0.2, recubrimiento=0.04, k_pandeo=1.0)
    tronco_voladizo = Tronco(altura=2.0, n_barras_long=8, d_barras_long=0.016,
                             d_estribos=0.006, sep_estribos=0.2, recubrimiento=0.04, k_pandeo=2.1)
    v1 = est.verif_esbeltez_tronco(col, tronco_fijo)
    v2 = est.verif_esbeltez_tronco(col, tronco_voladizo)
    assert v2.demanda > v1.demanda


# --- Integración en el pipeline (zapata aislada) ---------------------------
def _base():
    return Base(L=2.6, B=2.6, h=0.55, Df=1.2, recubrimiento=0.075)


def _suelo():
    return Suelo(peso_especifico=18.0, q_adm=250.0, delta=25.0)


def test_pipeline_corre_bloque_c_con_tronco_armado():
    base, col, suelo = _base(), _columna(), _suelo()
    tronco = _tronco_armado()
    combos = [
        Combinacion(nombre="serv", tipo=TipoCombinacion.SERVICIO,
                    N=900, Vx=20, Vy=15, Mx=60, My=40),
        Combinacion(nombre="ult", tipo=TipoCombinacion.ULTIMA,
                    N=1000, Vx=10, Vy=8, Mx=20, My=15),
    ]
    rz = calcular_zapata(base, col, suelo, HORM, ACERO, combos, tronco=tronco)
    nombres = {v.nombre for v in rz.verif_ultima}
    assert any(n.startswith("C.1") for n in nombres)
    assert any(n.startswith("C.2 Cuantía mínima") for n in nombres)
    assert any(n.startswith("C.3") for n in nombres)
    assert any(n.startswith("C.4") for n in nombres)
    assert any(n.startswith("C.5") for n in nombres)
    assert any(n.startswith("C.6 Empalme espera-tronco en compresión") for n in nombres)
    assert any(n.startswith("C.7") for n in nombres)
    assert any(n.startswith("C.8") for n in nombres)


def test_pipeline_sin_tronco_no_corre_bloque_c():
    base, col, suelo = _base(), _columna(), _suelo()
    combos = [
        Combinacion(nombre="ult", tipo=TipoCombinacion.ULTIMA,
                    N=1000, Vx=10, Vy=8, Mx=20, My=15),
    ]
    rz = calcular_zapata(base, col, suelo, HORM, ACERO, combos, tronco=None)
    assert not any(v.nombre.startswith("C.") for v in rz.verif_ultima)


def test_pipeline_verificar_tronco_false_saltea_bloque_c():
    """Con verificar_tronco=False no se corre ninguna verificación del Bloque C,
    aunque se pase el tronco; el tronco sigue en la entrada (dibujo/cómputo)."""
    base, col, suelo = _base(), _columna(), _suelo()
    tronco = _tronco_armado()
    combos = [
        Combinacion(nombre="serv", tipo=TipoCombinacion.SERVICIO,
                    N=900, Vx=20, Vy=15, Mx=60, My=40),
        Combinacion(nombre="ult", tipo=TipoCombinacion.ULTIMA,
                    N=1000, Vx=10, Vy=8, Mx=20, My=15),
    ]
    rz = calcular_zapata(base, col, suelo, HORM, ACERO, combos,
                         tronco=tronco, verificar_tronco=False)
    assert not any(v.nombre.startswith("C.") for v in rz.verif_ultima)
    # El tronco se sigue considerando (no se lo descarta).
    assert rz.entrada["tronco"] is tronco
    assert rz.entrada["verificar_tronco"] is False


def test_pipeline_verificar_tronco_false_conserva_peso_en_levantamiento():
    """Aunque no se verifique el tronco (Bloque C off), su peso propio sigue
    estabilizando el levantamiento (B.9): el resultado de B.9 con el tronco
    presente pero sin verificar es igual al de verificarlo, y distinto al de
    no tener tronco."""
    base, col, suelo = _base(), _columna(), _suelo()
    tronco = _tronco_armado()
    combos = [
        Combinacion(nombre="ult_tracc", tipo=TipoCombinacion.ULTIMA,
                    N=-30, Vx=2, Vy=2, Mx=10, My=8),
    ]

    def _b9(rz):
        return next(v for v in rz.verif_ultima if v.nombre.startswith("B.9 Levantamiento"))

    b9_verif = _b9(calcular_zapata(base, col, suelo, HORM, ACERO, combos,
                                   tronco=tronco, verificar_tronco=True))
    b9_no_verif = _b9(calcular_zapata(base, col, suelo, HORM, ACERO, combos,
                                      tronco=tronco, verificar_tronco=False))
    b9_sin_tronco = _b9(calcular_zapata(base, col, suelo, HORM, ACERO, combos,
                                        tronco=None))
    assert math.isclose(b9_no_verif.aprovechamiento, b9_verif.aprovechamiento)
    assert not math.isclose(b9_no_verif.aprovechamiento, b9_sin_tronco.aprovechamiento)


def test_pipeline_tronco_sin_armar_corre_pedestal_simple():
    base, col, suelo = _base(), _columna(), _suelo()
    tronco = Tronco(altura=0.5, n_barras_long=0, recubrimiento=0.04)
    combos = [
        Combinacion(nombre="ult", tipo=TipoCombinacion.ULTIMA,
                    N=800, Vx=2, Vy=2, Mx=5, My=5),
    ]
    rz = calcular_zapata(base, col, suelo, HORM, ACERO, combos, tronco=tronco)
    nombres = {v.nombre for v in rz.verif_ultima}
    assert any("pedestal de hormigón simple" in n for n in nombres)
    assert not any(n.startswith("C.3") for n in nombres)   # n_barras no aplica


def test_pipeline_traccion_agrega_empalme_traccion():
    base, col, suelo = _base(), _columna(), _suelo()
    tronco = _tronco_armado()
    combos = [
        Combinacion(nombre="ult_tracc", tipo=TipoCombinacion.ULTIMA,
                    N=-30, Vx=2, Vy=2, Mx=10, My=8),
    ]
    rz = calcular_zapata(base, col, suelo, HORM, ACERO, combos, tronco=tronco)
    nombres = {v.nombre for v in rz.verif_ultima}
    assert any("tracción, Clase B" in n for n in nombres)


# --- Integración en base combinada ------------------------------------------
def test_combinada_corre_bloque_c_por_columna():
    base = Base(L=4.5, B=2.0, h=0.6, Df=1.2, recubrimiento=0.075)
    col1 = Columna(bx=0.40, by=0.40, pos_x=-1.5)
    col2 = Columna(bx=0.40, by=0.40, pos_x=1.5)
    suelo = _suelo()
    tronco1 = _tronco_armado(altura=0.8)
    tronco2 = Tronco(altura=0.8, n_barras_long=0, recubrimiento=0.04)
    combos1 = [Combinacion(nombre="ult", tipo=TipoCombinacion.ULTIMA,
                            N=900, Vx=10, Vy=8, Mx=20, My=15)]
    combos2 = [Combinacion(nombre="ult", tipo=TipoCombinacion.ULTIMA,
                            N=700, Vx=8, Vy=6, Mx=15, My=10)]
    rc = calcular_base_combinada(
        base, [col1, col2], [combos1, combos2], suelo, HORM, ACERO,
        troncos=[tronco1, tronco2],
    )
    nombres = {v.nombre for v in rc.verif_ultima}
    assert any("columna 1" in n and n.startswith("C.7") for n in nombres)
    assert any("columna 2" in n and "pedestal de hormigón simple" in n for n in nombres)


def test_combinada_verificar_tronco_false_saltea_bloque_c():
    base = Base(L=4.5, B=2.0, h=0.6, Df=1.2, recubrimiento=0.075)
    col1 = Columna(bx=0.40, by=0.40, pos_x=-1.5)
    col2 = Columna(bx=0.40, by=0.40, pos_x=1.5)
    suelo = _suelo()
    tronco1 = _tronco_armado(altura=0.8)
    tronco2 = Tronco(altura=0.8, n_barras_long=0, recubrimiento=0.04)
    combos1 = [Combinacion(nombre="ult", tipo=TipoCombinacion.ULTIMA,
                            N=900, Vx=10, Vy=8, Mx=20, My=15)]
    combos2 = [Combinacion(nombre="ult", tipo=TipoCombinacion.ULTIMA,
                            N=700, Vx=8, Vy=6, Mx=15, My=10)]
    rc = calcular_base_combinada(
        base, [col1, col2], [combos1, combos2], suelo, HORM, ACERO,
        troncos=[tronco1, tronco2], verificar_tronco=False,
    )
    assert not any(v.nombre.startswith("C.") for v in rc.verif_ultima)
    assert rc.entrada["verificar_tronco"] is False


# --- Diámetros distintos por grupo (esquina / cara X / cara Y) --------------
def _tronco_diametros_mixtos(**kwargs):
    base = dict(
        altura=1.0, n_barras_long=0, n_esquina=4, n_cara_x=1, n_cara_y=1,
        d_barras_long=0.012, d_esquina=0.020, d_cara_x=0.016, d_cara_y=0.012,
        d_estribos=0.006, sep_estribos=0.20, recubrimiento=0.040,
    )
    base.update(kwargs)
    return Tronco(**base)


def test_diametros_efectivos_por_grupo_con_fallback():
    tronco = _tronco_diametros_mixtos()
    assert tronco.diametro_esquina == 0.020
    assert tronco.diametro_cara_x == 0.016
    assert tronco.diametro_cara_y == 0.012
    # Sin d_cara_y cargado, cae a d_barras_long.
    tronco_sin_cara_y = _tronco_diametros_mixtos(d_cara_y=0.0, d_barras_long=0.014)
    assert tronco_sin_cara_y.diametro_cara_y == 0.014
    assert tronco.diametro_max_long == 0.020
    assert tronco.diametro_min_long == 0.012


def test_area_acero_tronco_suma_por_grupo_con_diametros_distintos():
    tronco = _tronco_diametros_mixtos()
    esperado = (
        4 * est.area_barra(0.020)
        + 2 * 1 * est.area_barra(0.016)
        + 2 * 1 * est.area_barra(0.012)
    )
    assert math.isclose(est.area_acero_tronco(tronco), esperado)


def test_posiciones_barras_usan_diametro_propio_del_grupo():
    col = _columna()
    tronco = _tronco_diametros_mixtos()
    pts = est._posiciones_y_diametros_barras_tronco(tronco, col)
    diametros = {round(d, 4) for _x, _y, d in pts}
    assert diametros == {0.020, 0.016, 0.012}
    # Las 4 esquinas usan el diámetro de esquina.
    esquinas_d020 = [p for p in pts if math.isclose(p[2], 0.020)]
    assert len(esquinas_d020) == 4


def test_estribos_tronco_usa_diametro_minimo_del_grupo_gobernante():
    col = _columna()
    tronco = _tronco_diametros_mixtos(sep_estribos=0.20)
    # 16 * db_min (0.012) = 0.192 m < separación de 0.20 m -> no verifica.
    v = est.verif_estribos_tronco(tronco, col)
    assert v.estado is Estado.NO_VERIFICA
    assert math.isclose(v.capacidad, min(16 * 0.012, 48 * 0.006, col.bx))


def test_recubrimiento_tronco_usa_diametro_maximo_del_grupo_gobernante():
    tronco_mixto = _tronco_diametros_mixtos(recubrimiento=0.040)
    tronco_uniforme = _tronco_armado(
        n_barras_long=0, n_esquina=4, n_cara_x=1, n_cara_y=1,
        d_barras_long=0.020, recubrimiento=0.040,
    )
    v_mixto = est.verif_recubrimiento_tronco(tronco_mixto)
    v_uniforme = est.verif_recubrimiento_tronco(tronco_uniforme)
    # El diámetro gobernante es el de esquina (0.020) en ambos casos.
    assert math.isclose(v_mixto.demanda, v_uniforme.demanda)


def test_empalme_tronco_usa_diametro_maximo_del_grupo() -> None:
    tronco = _tronco_diametros_mixtos(altura=1.0)
    v = est.verif_empalme_compresion_tronco(tronco, 0.010, HORM, ACERO)
    v_referencia = est.verif_empalme_compresion_tronco(
        _tronco_armado(altura=1.0, d_barras_long=0.020), 0.010, HORM, ACERO)
    assert math.isclose(v.demanda, v_referencia.demanda)
