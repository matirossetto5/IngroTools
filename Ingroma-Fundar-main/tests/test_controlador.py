"""Tests del controlador de la UI (parseo + validación + cálculo, sin display)."""

import pytest

from fundar import controlador as ctrl


def _calcular(campos):
    return ctrl.calcular_desde_hipotesis(campos, ctrl.hipotesis_por_defecto())[0]


def test_calculo_con_defaults_verifica():
    rz = _calcular(ctrl.campos_por_defecto())
    assert rz.verifica is True
    assert rz.armaduras["As_x"] > 0


def test_coma_decimal_se_acepta():
    campos = ctrl.campos_por_defecto()
    campos["L"] = "2,4"   # coma decimal
    rz = _calcular(campos)
    assert rz.entrada["base"].L == 2.4


def test_campo_vacio_lanza_error_claro():
    campos = ctrl.campos_por_defecto()
    campos["fc"] = ""
    with pytest.raises(ctrl.EntradaInvalida) as exc:
        _calcular(campos)
    assert "f'c" in str(exc.value)


def test_numero_invalido():
    campos = ctrl.campos_por_defecto()
    campos["B"] = "abc"
    with pytest.raises(ctrl.EntradaInvalida):
        _calcular(campos)


def test_sin_hipotesis_o_sin_carga_permanente():
    with pytest.raises(ctrl.EntradaInvalida, match="al menos una hipótesis"):
        ctrl.calcular_desde_hipotesis(ctrl.campos_por_defecto(), [])
    with pytest.raises(ctrl.EntradaInvalida, match="permanente"):
        ctrl.calcular_desde_hipotesis(ctrl.campos_por_defecto(), [{"tipo": "L", "nombre": "x", "Rz": "-10"}])


def test_tipo_de_accion_invalido():
    with pytest.raises(ctrl.EntradaInvalida, match="tipo de acción"):
        ctrl.calcular_desde_hipotesis(ctrl.campos_por_defecto(), [{"tipo": "raro", "Rz": "-10"}])


@pytest.mark.parametrize("texto", ["nan", "inf", "-inf", "1e999", "NaN"])
def test_numeros_no_finitos_se_rechazan(texto):
    """float() los acepta y el cálculo seguía con ellos, sin avisar."""
    campos = ctrl.campos_por_defecto() | {"B": texto}
    with pytest.raises(ctrl.EntradaInvalida, match="B base"):
        _calcular(campos)
    with pytest.raises(ctrl.EntradaInvalida, match="Rz"):
        ctrl.calcular_desde_hipotesis(ctrl.campos_por_defecto(), [{"tipo": "D", "nombre": "PP", "Rz": texto}])


def test_un_cero_escrito_en_los_factores_se_respeta():
    """Antes un 0 se reemplazaba en silencio por el valor por defecto."""
    op = ctrl.opciones_combinacion({"f1": "0", "f2": "0", "factor_viento": ""})
    assert (op.f1, op.f2, op.factor_viento) == (0.0, 0.0, 1.6)
    with pytest.raises(ctrl.EntradaInvalida, match="viento"):
        ctrl.opciones_combinacion({"factor_viento": "0"})


def test_cantidad_de_barras_con_decimales_se_rechaza():
    with pytest.raises(ctrl.EntradaInvalida, match="entero"):
        _calcular(ctrl.campos_por_defecto() | {"tronco_n_cara_x": "1.5"})


def test_tronco_con_altura_total_nula_avisa_el_motivo():
    campos = ctrl.campos_por_defecto() | {"tronco_h": "-0.65"}     # Df − h = 0.65
    with pytest.raises(ctrl.EntradaInvalida, match="altura total"):
        _calcular(campos)


def test_columna_centrada_por_defecto():
    campos = ctrl.campos_por_defecto()
    rz = _calcular(campos)
    assert not rz.entrada["columna"].excentrica


def test_columna_excentrica_por_lado():
    campos = ctrl.campos_por_defecto()
    campos["ecc_lado"] = "+x"
    campos["ecc_dist"] = "0.05"
    rz = _calcular(campos)
    col = rz.entrada["columna"]
    assert col.excentrica
    assert col.pos_y == 0.0
    base = rz.entrada["base"]
    assert base.L / 2.0 - col.cara_x_pos == pytest.approx(0.05)


def test_columna_excentrica_por_esquina():
    campos = ctrl.campos_por_defecto()
    campos["ecc_lado"] = "+x/-y"
    campos["ecc_dist"] = "0.05"
    rz = _calcular(campos)
    col = rz.entrada["columna"]
    assert col.pos_x > 0 and col.pos_y < 0


def test_parse_lados_excentricidad():
    assert ctrl.parse_lados_excentricidad("centrada") is None
    assert ctrl.parse_lados_excentricidad("") is None
    assert ctrl.parse_lados_excentricidad("+x/+y") == {"+x", "+y"}


def test_modo_suelo_calculo():
    campos = ctrl.campos_por_defecto()
    campos["q_adm"] = ""          # sin q_adm -> modo cálculo
    campos["cohesion"] = "0"
    campos["phi"] = "30"
    rz = _calcular(campos)
    assert rz.entrada["suelo"].phi == 30.0


def test_tronco_altura_suma_tramo_enterrado():
    """altura_tronco = h_tronco (sobre NTN) + Df − h (tramo enterrado)."""
    campos = ctrl.campos_por_defecto()
    campos["tronco_h"] = "0.3"
    rz = _calcular(campos)
    base = rz.entrada["base"]
    tronco = rz.entrada["tronco"]
    assert tronco is not None
    assert tronco.altura == pytest.approx(0.3 + (base.Df - base.h))


def test_tronco_verificar_false_desde_campos_saltea_bloque_c():
    """La casilla `tronco_verificar` de la UI llega al motor: destildada, no
    se corre el Bloque C aunque el tronco esté cargado."""
    campos = ctrl.campos_por_defecto()
    campos["tronco_h"] = "0.3"
    campos["tronco_verificar"] = False
    rz = _calcular(campos)
    assert rz.entrada["tronco"] is not None
    assert not any(v.nombre.startswith("C.") for v in rz.verif_ultima)

    # Tildada (default): el Bloque C vuelve a correr.
    campos["tronco_verificar"] = True
    rz2 = _calcular(campos)
    assert any(v.nombre.startswith("C.") for v in rz2.verif_ultima)


def test_tronco_armadura_por_esquina_y_cara():
    campos = ctrl.campos_por_defecto()
    campos.update({
        "tronco_h": "0.3", "tronco_n_esquina": "4",
        "tronco_n_cara_x": "1", "tronco_n_cara_y": "2",
        "tronco_dl": "12", "tronco_de": "6", "tronco_se": "0.15",
    })
    rz = _calcular(campos)
    tronco = rz.entrada["tronco"]
    assert (tronco.n_esquina, tronco.n_cara_x, tronco.n_cara_y) == (4, 1, 2)
    assert tronco.n_barras_long == 4 + 2 * 1 + 2 * 2


def test_tronco_diametros_por_grupo_desde_campos():
    campos = ctrl.campos_por_defecto()
    campos.update({
        "tronco_h": "0.3", "tronco_n_esquina": "4",
        "tronco_n_cara_x": "1", "tronco_n_cara_y": "1",
        "tronco_dl": "12", "tronco_de_esq": "20", "tronco_de_cx": "16",
        "tronco_de": "6", "tronco_se": "0.15",
    })
    rz = _calcular(campos)
    tronco = rz.entrada["tronco"]
    assert tronco.diametro_esquina == pytest.approx(0.020)
    assert tronco.diametro_cara_x == pytest.approx(0.016)
    # tronco_de_cy no se cargó -> cae a d_barras_long (tronco_dl = 12 mm).
    assert tronco.diametro_cara_y == pytest.approx(0.012)
