"""
Tests del pipeline `calcular_zapata` y de la memoria de cálculo.

Verifica el enrutamiento servicio→A / última→B, el conteo de verificaciones,
la gobernante, las armaduras adoptadas y el armado de la memoria.
"""

import pytest

from fundar.core.geometria import Base, Columna, columna_excentrica
from fundar.core.materiales import Hormigon, Acero
from fundar.core.suelo import Suelo
from fundar.core.solicitaciones import Combinacion, TipoCombinacion
from fundar.core.resultado import Estado
from fundar.calculo.pipeline import calcular_zapata
from fundar.reporte.memoria import memoria_texto


def _caso():
    base = Base(L=2.4, B=2.4, h=0.50, Df=1.20, recubrimiento=0.075)
    columna = Columna(bx=0.40, by=0.40)
    suelo = Suelo(q_adm=250.0, peso_especifico=18.0, delta=25.0)
    horm = Hormigon(fc=25.0)
    acero = Acero(fy=420.0)
    combos = [
        Combinacion("D+L", TipoCombinacion.SERVICIO, N=900.0, Mx=60.0, My=40.0,
                    Vx=20.0, Vy=15.0),
        Combinacion("1.2D+1.6L", TipoCombinacion.ULTIMA, N=1350.0, Mx=90.0, My=60.0,
                    Vx=30.0, Vy=22.0),
    ]
    return base, columna, suelo, horm, acero, combos


def test_enrutamiento_y_conteo():
    rz = calcular_zapata(*_caso())
    # Servicio -> 4 verificaciones (A.2, A.3, A.4, A.6).
    assert len(rz.verif_servicio) == 4
    # Última -> B.1(altura+recub)×2, B.2×2, B.4×2, B.3, B.6×2,
    # B.7(aplast+fricción+ancl.compr.)×3, B.8(máx+mín)×2 direcciones = 16.
    assert len(rz.verif_ultima) == 16
    # Todas las de servicio deben citar Bloque A y las últimas Bloque B.
    assert any("A.2" in v.nombre for v in rz.verif_servicio)
    assert any("B.3" in v.nombre for v in rz.verif_ultima)


def test_caso_verifica():
    rz = calcular_zapata(*_caso())
    assert rz.verifica is True
    gob = rz.gobernante
    assert gob is not None
    assert gob.estado is Estado.VERIFICA
    # La gobernante de este caso es la flexión (~99.7%).
    assert "Flexión" in gob.nombre


def test_armaduras_adoptadas():
    rz = calcular_zapata(*_caso())
    assert rz.armaduras["As_x"] > 0
    assert rz.armaduras["As_y"] > 0
    import math
    assert math.isclose(rz.armaduras["espera"], 800.0, rel_tol=1e-9)  # 0.005·0.16 m²
    assert rz.armaduras["d_x"] > rz.armaduras["d_y"]  # capa inferior tiene más d


def test_base_chica_no_verifica():
    base = Base(L=1.2, B=1.2, h=0.30, Df=1.0, recubrimiento=0.075)
    columna = Columna(bx=0.40, by=0.40)
    suelo = Suelo(q_adm=200.0, peso_especifico=18.0, delta=25.0)
    horm, acero = Hormigon(fc=25.0), Acero(fy=420.0)
    combos = [
        Combinacion("D+L", TipoCombinacion.SERVICIO, N=900.0),
        Combinacion("U", TipoCombinacion.ULTIMA, N=1350.0),
    ]
    rz = calcular_zapata(base, columna, suelo, horm, acero, combos)
    # σ = 900/1.44 = 625 kPa > 200 -> geotecnia no verifica.
    assert rz.verifica is False


def test_columna_centrada_pos_cero_reproduce_caso_base():
    """pos_x=pos_y=0.0 explícito debe dar exactamente el mismo resultado que
    Columna(bx, by) sin excentricidad (sin regresión)."""
    base, columna, suelo, horm, acero, combos = _caso()
    columna_explicita = Columna(bx=columna.bx, by=columna.by, pos_x=0.0, pos_y=0.0)
    rz_base = calcular_zapata(base, columna, suelo, horm, acero, combos)
    rz_exp = calcular_zapata(base, columna_explicita, suelo, horm, acero, combos)
    assert [v.capacidad for v in rz_base.verificaciones] == \
        [v.capacidad for v in rz_exp.verificaciones]
    assert [v.demanda for v in rz_base.verificaciones] == \
        [v.demanda for v in rz_exp.verificaciones]


def test_base_excentrica_de_esquina():
    """Medianera en esquina: la columna se corre hacia +x/+y y deja 0.05 m hasta el borde en ambos
    lados, menos que el recubrimiento."""
    base = Base(L=2.4, B=2.4, h=0.50, Df=1.20, recubrimiento=0.075)
    columna = columna_excentrica(0.40, 0.40, base, {"+x", "+y"}, distancia_borde=0.05)
    suelo = Suelo(q_adm=250.0, peso_especifico=18.0, delta=25.0)
    rz = calcular_zapata(base, columna, suelo, Hormigon(fc=25.0), Acero(fy=420.0), _caso()[-1])
    assert len(rz.verif_servicio) == 4
    # Base despegada: a las 16 de siempre se suman el vuelco (B.0) y la cara superior en x e y.
    assert len(rz.verif_ultima) == 16 + 3
    # B.6: en el voladizo de 5 cm no hay momento que anclar (antes pedía ld en −25 mm y no verificaba
    # nunca una medianera). Se ancla la tracción de la cara opuesta: 0.40 + 0.05 − 0.075 = 0.375 m.
    anclajes = [v for v in rz.verif_ultima if v.nombre.startswith("B.6")]
    assert len(anclajes) == 2
    for v in anclajes:
        assert v.capacidad == pytest.approx(0.375) and v.estado is Estado.VERIFICA


def test_columna_fuera_de_base_lanza_error():
    base = Base(L=2.0, B=2.0, h=0.40, Df=1.0, recubrimiento=0.075)
    columna = Columna(bx=0.40, by=0.40, pos_x=0.9)   # se sale de la base
    suelo = Suelo(q_adm=250.0, peso_especifico=18.0, delta=25.0)
    horm, acero = Hormigon(fc=25.0), Acero(fy=420.0)
    combos = [Combinacion("D+L", TipoCombinacion.SERVICIO, N=900.0)]
    with pytest.raises(ValueError):
        calcular_zapata(base, columna, suelo, horm, acero, combos)


def test_combinacion_ultima_en_traccion_no_lanza_error():
    """Combinación mayorada con Nu ≤ 0 (viento de succión dominante, p. ej.
    '2.3.2-3: 1.2D + 1.6Lr + 0.8W'): antes lanzaba ValueError desde
    `_campo_presion_mayorada`; ahora el pipeline rutea a B.9 (levantamiento)
    sin interrumpir el cálculo del resto de las combinaciones."""
    base = Base(L=2.4, B=2.4, h=0.50, Df=1.20, recubrimiento=0.075)
    columna = Columna(bx=0.40, by=0.40)
    suelo = Suelo(q_adm=250.0, peso_especifico=18.0, delta=25.0)
    horm = Hormigon(fc=25.0)
    acero = Acero(fy=420.0)
    combos = [
        Combinacion("D+L", TipoCombinacion.SERVICIO, N=900.0, Mx=60.0, My=40.0,
                    Vx=20.0, Vy=15.0),
        Combinacion("2.3.2-3: 1.2D+1.6Lr+0.8W", TipoCombinacion.ULTIMA, N=-34.0,
                    Vx=3.35),
    ]
    rz = calcular_zapata(base, columna, suelo, horm, acero, combos)
    # B.1(recub+altura) + B.6(x,y) + B.8(máx/mín × x,y inferior + x,y superior) + B.9(levantamiento,
    # fricción, tracción y anclaje de la espera, flexión superior x,y) = 2+2+8+6 = 18. Como el tirón
    # (34 kN) no vence al peso, la base sigue apoyada: B.3 + (B.2 + B.4)×2 = 5 más.
    assert len(rz.verif_ultima) == 18 + 5
    assert any("B.9 Levantamiento" in v.nombre for v in rz.verif_ultima)
    assert any("B.9 Anclaje en tracción" in v.nombre for v in rz.verif_ultima)
    assert any("B.9 Flexión armadura superior" in v.nombre for v in rz.verif_ultima)
    assert not any("Aplastamiento" in v.nombre for v in rz.verif_ultima)
    assert rz.armaduras["As_x_top"] > 0.0
    assert rz.armaduras["As_y_top"] > 0.0


def test_combinacion_ultima_vuelco_no_da_aprovechamiento_espurio():
    """Combinación mayorada con axial bajo y momento alto (p. ej.
    '2.3.2-6: 0.9D + 1.6W'): la resultante mayorada cae fuera de la base
    (vuelco). Antes, el solver de despegue biaxial divergía y la flexión daba
    un aprovechamiento de ~144.000.000 %. Ahora el pipeline reporta el vuelco
    (B.0) con un aprovechamiento finito y NO corre las verificaciones por
    presión de contacto (B.2/B.3/B.4) para esa combinación."""
    import math
    base = Base(L=2.4, B=2.4, h=0.50, Df=1.20, recubrimiento=0.075)  # B/2 = 1.2
    columna = Columna(bx=0.40, by=0.40)
    suelo = Suelo(q_adm=250.0, peso_especifico=18.0, delta=25.0)
    horm, acero = Hormigon(fc=25.0), Acero(fy=420.0)
    combos = [
        Combinacion("D+L", TipoCombinacion.SERVICIO, N=900.0),
        # e_y = Mx/N = 1000/400 = 2.5 m > B/2 = 1.2 m -> resultante fuera de la base.
        Combinacion("2.3.2-6: 0.9D+1.6W", TipoCombinacion.ULTIMA, N=400.0, Mx=1000.0),
    ]
    rz = calcular_zapata(base, columna, suelo, horm, acero, combos)   # no debe lanzar

    vuelco = [v for v in rz.verif_ultima if v.nombre.startswith("B.0")]
    assert len(vuelco) == 1
    assert vuelco[0].estado is Estado.NO_VERIFICA
    # No hay flexión/corte/punzonado por presión de contacto para esa combinación.
    assert not any("Flexión" in v.nombre or "B.2" in v.nombre or "B.3" in v.nombre
                   for v in rz.verif_ultima)
    # Ninguna verificación tiene un aprovechamiento astronómico (antes ~1.4e6).
    finitos = [v.aprovechamiento for v in rz.verificaciones
               if math.isfinite(v.aprovechamiento)]
    assert max(finitos) < 100.0   # muy lejos de los millones de % previos


def test_memoria_contiene_secciones():
    rz = calcular_zapata(*_caso())
    texto = memoria_texto(rz)
    assert "INFORME DE CÁLCULO" in texto
    assert "Bloque A" in texto
    assert "Bloque B" in texto
    assert "Armaduras adoptadas" in texto
    assert "Combinaciones críticas" in texto
    assert "CIRSOC 201-2025" in texto
    assert ("VERIFICA" in texto)
