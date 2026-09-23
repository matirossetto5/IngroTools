"""
Tests de la entrada de longitud/dirección de patilla de las armaduras:

  - armadura inferior y superior de la base (`calcular_zapata` +
    `ResultadoZapata.armaduras`),
  - armadura longitudinal del tronco (`Tronco.patilla_long` /
    `Tronco.direccion_patilla` y sus helpers).

Cubre el modelo de dominio, el ruteo por el controlador (campos de la UI) y
el reflejo en el cómputo de materiales.
"""

from __future__ import annotations

import pytest

from fundar.calculo.computos import computar_materiales
from fundar.calculo.pipeline import calcular_zapata
from fundar.core.geometria import Base, Columna, Tronco
from fundar.core.materiales import Acero, Hormigon
from fundar.core.solicitaciones import Combinacion, TipoCombinacion
from fundar.core.suelo import Suelo
from fundar.ui import controlador as ctrl


def _combos():
    return [
        Combinacion("D+L", TipoCombinacion.SERVICIO, N=900.0, Mx=60.0, My=40.0),
        Combinacion("1.2D+1.6L", TipoCombinacion.ULTIMA, N=1350.0, Mx=90.0, My=60.0),
    ]


def _base_columna_mat():
    base = Base(L=2.6, B=2.6, h=0.55, Df=1.2, recubrimiento=0.075)
    columna = Columna(bx=0.4, by=0.4)
    suelo = Suelo(q_adm=250.0, peso_especifico=18.0, delta=25.0)
    return base, columna, suelo, Hormigon(fc=25.0), Acero(fy=420.0)


# --------------------------------------------------------------------------
# Modelo de dominio: Tronco
# --------------------------------------------------------------------------
def test_tronco_patilla_defaults():
    t = Tronco(altura=0.6, n_barras_long=8, d_barras_long=0.016)
    assert t.patilla_long == 0.0
    assert t.direccion_patilla == ""
    # patilla_efectiva por defecto = 12·db (art. 25.3.1)
    assert t.patilla_efectiva(0.016) == pytest.approx(12 * 0.016)


def test_tronco_patilla_manual_prevalece():
    t = Tronco(altura=0.6, n_barras_long=8, d_barras_long=0.016, patilla_long=0.25)
    assert t.patilla_efectiva(0.016) == pytest.approx(0.25)


def test_tronco_patilla_negativa_rechazada():
    with pytest.raises(ValueError):
        Tronco(altura=0.6, patilla_long=-0.1)


def test_tronco_direccion_patilla_invalida():
    with pytest.raises(ValueError):
        Tronco(altura=0.6, direccion_patilla="norte")


def test_signo_patilla_automatico_hacia_el_centro():
    t = Tronco(altura=0.6, n_barras_long=8, d_barras_long=0.016)
    # Barra a +x dobla hacia -x (hacia el centro) y viceversa.
    assert t.signo_patilla("x", 0.15) == -1.0
    assert t.signo_patilla("x", -0.15) == 1.0


def test_signo_patilla_automatico_con_extremo_dobla_hacia_afuera():
    """Con `extremo` (la mayor |coord| del corte), las barras de la cara
    del corte doblan hacia afuera y las intermedias siguen hacia adentro —
    mezcla interior/exterior, no siempre hacia el centro."""
    t = Tronco(altura=0.6, n_barras_long=8, d_barras_long=0.016)
    assert t.signo_patilla("x", 0.15, extremo=0.15) == 1.0    # cara +x → afuera
    assert t.signo_patilla("x", -0.15, extremo=0.15) == -1.0  # cara -x → afuera
    assert t.signo_patilla("x", 0.05, extremo=0.15) == -1.0   # intermedia → adentro


def test_segmentos_tronco_3d_dibuja_patillas_en_parrilla_inferior():
    """La armadura 3D del tronco con gancho remata en una patilla horizontal
    a la altura de la parrilla inferior (`z_bottom`): una por barra
    longitudinal, además del tramo vertical."""
    from fundar.reporte.dibujo3d import _segmentos_armadura_tronco

    tronco = Tronco(altura=1.2, n_esquina=4, n_cara_x=1, n_cara_y=1,
                    d_barras_long=0.016, d_estribos=0.006, sep_estribos=0.15,
                    recubrimiento=0.05, gancho_espera=True)
    z_bottom, z_top = -1.45, 0.6
    lon, _est = _segmentos_armadura_tronco(
        tronco, 0.5, 0.5, 0.0, 0.0, z_bottom, -1.1, z_top, 0.05)
    verticales = [s for s in lon if s[0][:2] == s[1][:2]]
    patillas = [s for s in lon if s[0][:2] != s[1][:2]]
    assert len(verticales) == tronco.n_barras_long          # 8 barras
    assert len(patillas) == tronco.n_barras_long            # una patilla c/u
    # Toda patilla es horizontal, a la cota de la parrilla inferior.
    assert all(s[0][2] == pytest.approx(z_bottom) and s[1][2] == pytest.approx(z_bottom)
               for s in patillas)


def test_segmentos_tronco_3d_sin_gancho_no_dibuja_patillas():
    from fundar.reporte.dibujo3d import _segmentos_armadura_tronco

    tronco = Tronco(altura=1.2, n_esquina=4, d_barras_long=0.016,
                    recubrimiento=0.05, gancho_espera=False)
    lon, _est = _segmentos_armadura_tronco(
        tronco, 0.5, 0.5, 0.0, 0.0, -1.45, -1.1, 0.6, 0.05)
    assert all(s[0][:2] == s[1][:2] for s in lon)   # solo tramos verticales


def test_signo_patilla_direccion_explicita():
    t = Tronco(altura=0.6, n_barras_long=8, d_barras_long=0.016,
               direccion_patilla="+x")
    # Todas las barras doblan hacia +x en el corte X-X.
    assert t.signo_patilla("x", 0.15) == 1.0
    assert t.signo_patilla("x", -0.15) == 1.0
    # En el corte Y-Y la patilla dobla perpendicular al plano → no se ve.
    assert t.signo_patilla("y", 0.15) is None


# --------------------------------------------------------------------------
# Pipeline: patilla de la base
# --------------------------------------------------------------------------
def test_patilla_base_por_defecto_es_12db():
    base, columna, suelo, horm, acero = _base_columna_mat()
    rz = calcular_zapata(base, columna, suelo, horm, acero, _combos(), db=0.016)
    assert rz.armaduras["patilla"] == pytest.approx(12 * 0.016)
    assert rz.armaduras["patilla_top"] is None
    assert rz.armaduras["patilla_inferior_manual"] is False


def test_patilla_base_manual_inferior_y_superior():
    base, columna, suelo, horm, acero = _base_columna_mat()
    rz = calcular_zapata(base, columna, suelo, horm, acero, _combos(), db=0.016,
                         patilla_inferior=0.30, patilla_superior=0.20)
    assert rz.armaduras["patilla"] == pytest.approx(0.30)
    assert rz.armaduras["patilla_top"] == pytest.approx(0.20)
    assert rz.armaduras["patilla_inferior_manual"] is True


def test_patilla_base_suma_al_computo():
    base, columna, suelo, horm, acero = _base_columna_mat()
    rz_def = calcular_zapata(base, columna, suelo, horm, acero, _combos(), db=0.016)
    rz_pat = calcular_zapata(base, columna, suelo, horm, acero, _combos(), db=0.016,
                             patilla_inferior=0.40)
    acero_def = next(i.cantidad for i in computar_materiales(rz_def)
                     if i.nombre == "Subtotal acero")
    acero_pat = next(i.cantidad for i in computar_materiales(rz_pat)
                     if i.nombre == "Subtotal acero")
    # Más patilla → más kg de acero en el cómputo de la base.
    assert acero_pat > acero_def


# --------------------------------------------------------------------------
# Controlador: campos de la UI → objetos del dominio
# --------------------------------------------------------------------------
def test_controlador_patilla_tronco_desde_campos():
    campos = ctrl.campos_por_defecto()
    campos.update({
        "tronco_h": "0.5", "tronco_n_esquina": "4",
        "tronco_de_esq": "16", "tronco_gancho": True,
        "tronco_patilla": "25",
    })
    base = Base(L=2.6, B=2.6, h=0.55, Df=1.2, recubrimiento=0.075)
    tronco = ctrl.construir_tronco(campos, base.recubrimiento, base=base)
    assert tronco is not None
    # 25 cm → 0.25 m
    assert tronco.patilla_long == pytest.approx(0.25)
    # La dirección de la patilla ya no se elige en la UI: siempre automática
    # (dobla hacia el interior, apoyando sobre la armadura inferior).
    assert tronco.direccion_patilla == ""


def test_controlador_patilla_base_desde_campos():
    campos = ctrl.campos_por_defecto()
    campos["patilla_inf"] = "30"   # cm
    campos["patilla_sup"] = "20"   # cm
    inf, sup = ctrl._patillas_base(campos)
    assert inf == pytest.approx(0.30)
    assert sup == pytest.approx(0.20)


def test_controlador_patilla_base_vacia_es_none():
    campos = ctrl.campos_por_defecto()
    inf, sup = ctrl._patillas_base(campos)
    assert inf is None
    assert sup is None


def test_calcular_desde_hipotesis_propaga_patillas():
    campos = ctrl.campos_por_defecto()
    campos["patilla_inf"] = "35"
    resultado, _ = ctrl.calcular_desde_hipotesis(campos, ctrl.hipotesis_por_defecto())
    assert resultado.armaduras["patilla"] == pytest.approx(0.35)
    assert resultado.armaduras["patilla_inferior_manual"] is True
