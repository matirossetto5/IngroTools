"""Tests del controlador de la UI (parseo + validación + cálculo, sin display)."""

import pytest

from fundar.ui import controlador as ctrl
from fundar.core.resultado import Estado


def test_calculo_con_defaults_verifica():
    # `tronco_h` default ("-0.15") arma un pedestal de hormigón simple; con
    # las excentricidades de las combinaciones de ejemplo, ese pedestal sin
    # armar no verifica (requeriría armadura longitudinal) — comportamiento
    # correcto, no relacionado con lo que este test cubre (la base sola).
    campos = ctrl.campos_por_defecto()
    campos["tronco_h"] = ""
    rz = ctrl.calcular_desde_campos(campos, ctrl.combos_por_defecto())
    assert rz.verifica is True
    assert rz.armaduras["As_x"] > 0


def test_coma_decimal_se_acepta():
    campos = ctrl.campos_por_defecto()
    campos["L"] = "2,4"   # coma decimal
    rz = ctrl.calcular_desde_campos(campos, ctrl.combos_por_defecto())
    assert rz.entrada["base"].L == 2.4


def test_campo_vacio_lanza_error_claro():
    campos = ctrl.campos_por_defecto()
    campos["fc"] = ""
    with pytest.raises(ctrl.EntradaInvalida) as exc:
        ctrl.calcular_desde_campos(campos, ctrl.combos_por_defecto())
    assert "f'c" in str(exc.value)


def test_numero_invalido():
    campos = ctrl.campos_por_defecto()
    campos["B"] = "abc"
    with pytest.raises(ctrl.EntradaInvalida):
        ctrl.calcular_desde_campos(campos, ctrl.combos_por_defecto())


def test_falta_combinacion_ultima():
    combos = [{"nombre": "serv", "tipo": "servicio", "N": "900"}]
    with pytest.raises(ctrl.EntradaInvalida) as exc:
        ctrl.calcular_desde_campos(ctrl.campos_por_defecto(), combos)
    assert "ÚLTIMA" in str(exc.value)


def test_sin_combinaciones():
    with pytest.raises(ctrl.EntradaInvalida):
        ctrl.calcular_desde_campos(ctrl.campos_por_defecto(), [])


def test_tipo_combinacion_invalido():
    combos = [{"nombre": "x", "tipo": "raro", "N": "1000"}]
    with pytest.raises(ctrl.EntradaInvalida):
        ctrl.calcular_desde_campos(ctrl.campos_por_defecto(), combos)


def test_columna_centrada_por_defecto():
    campos = ctrl.campos_por_defecto()
    rz = ctrl.calcular_desde_campos(campos, ctrl.combos_por_defecto())
    assert not rz.entrada["columna"].excentrica


def test_columna_excentrica_por_lado():
    campos = ctrl.campos_por_defecto()
    campos["ecc_lado"] = "+x"
    campos["ecc_dist"] = "0.05"
    rz = ctrl.calcular_desde_campos(campos, ctrl.combos_por_defecto())
    col = rz.entrada["columna"]
    assert col.excentrica
    assert col.pos_y == 0.0
    base = rz.entrada["base"]
    assert base.L / 2.0 - col.cara_x_pos == pytest.approx(0.05)


def test_columna_excentrica_por_esquina():
    campos = ctrl.campos_por_defecto()
    campos["ecc_lado"] = "+x/-y"
    campos["ecc_dist"] = "0.05"
    rz = ctrl.calcular_desde_campos(campos, ctrl.combos_por_defecto())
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
    rz = ctrl.calcular_desde_campos(campos, ctrl.combos_por_defecto())
    assert rz.entrada["suelo"].phi == 30.0


def test_tronco_altura_suma_tramo_enterrado():
    """altura_tronco = h_tronco (sobre NTN) + Df − h (tramo enterrado)."""
    campos = ctrl.campos_por_defecto()
    campos["tronco_h"] = "0.3"
    rz = ctrl.calcular_desde_campos(campos, ctrl.combos_por_defecto())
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
    rz = ctrl.calcular_desde_campos(campos, ctrl.combos_por_defecto())
    assert rz.entrada["tronco"] is not None
    assert not any(v.nombre.startswith("C.") for v in rz.verif_ultima)

    # Tildada (default): el Bloque C vuelve a correr.
    campos["tronco_verificar"] = True
    rz2 = ctrl.calcular_desde_campos(campos, ctrl.combos_por_defecto())
    assert any(v.nombre.startswith("C.") for v in rz2.verif_ultima)


def test_tronco_armadura_por_esquina_y_cara():
    campos = ctrl.campos_por_defecto()
    campos.update({
        "tronco_h": "0.3", "tronco_n_esquina": "4",
        "tronco_n_cara_x": "1", "tronco_n_cara_y": "2",
        "tronco_dl": "12", "tronco_de": "6", "tronco_se": "0.15",
    })
    rz = ctrl.calcular_desde_campos(campos, ctrl.combos_por_defecto())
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
    rz = ctrl.calcular_desde_campos(campos, ctrl.combos_por_defecto())
    tronco = rz.entrada["tronco"]
    assert tronco.diametro_esquina == pytest.approx(0.020)
    assert tronco.diametro_cara_x == pytest.approx(0.016)
    # tronco_de_cy no se cargó -> cae a d_barras_long (tronco_dl = 12 mm).
    assert tronco.diametro_cara_y == pytest.approx(0.012)
