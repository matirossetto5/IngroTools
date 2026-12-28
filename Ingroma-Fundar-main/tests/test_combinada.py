"""
Tests del motor de bases combinadas (`fundar.calculo.combinada`).

Cubre: traslado a resultante combinada (equilibrio), reutilización del
Bloque A geotécnico, diagramas longitudinales (equilibrio V/M), reparto
tributario transversal, ruteo servicio/última, caso de tracción global y
validaciones de geometría (número de columnas, columnas no alineadas).
"""

from __future__ import annotations


import pytest

from fundar.core.geometria import Base, Columna
from fundar.core.materiales import Hormigon, Acero
from fundar.core.resultado import Estado
from fundar.core.suelo import Suelo
from fundar.core.solicitaciones import Combinacion, TipoCombinacion as TC
from fundar.calculo.combinada import (
    calcular_base_combinada,
    trasladar_combinada,
    campo_presion_mayorada_combinada,
    diagrama_longitudinal,
    longitudes_tributarias,
    limites_tributarios,
    validar_columnas_combinada,
    grupos_punzonado,
    verif_punzonado_combinado,
    corte_longitudinal_Vu,
    esfuerzos_viga,
    momentos_longitudinales_criticos,
    MAX_COLUMNAS,
)
from fundar.calculo.pipeline import calcular_zapata


def _geometria():
    base = Base(L=4.8, B=2.0, h=0.50, Df=1.2, recubrimiento=0.075)
    col1 = Columna(bx=0.40, by=0.40, pos_x=-1.4)
    col2 = Columna(bx=0.40, by=0.40, pos_x=1.4)
    suelo = Suelo(peso_especifico=18.0, q_adm=200.0, delta=25.0)
    horm = Hormigon(fc=25.0)
    acero = Acero(fy=420.0)
    return base, [col1, col2], suelo, horm, acero


def _combos_simetricos():
    """Cargas idénticas y centradas en ambas columnas: caso simétrico, sin
    excentricidad neta -> fácil de razonar a mano."""
    serv1 = Combinacion("D+L (serv)", TC.SERVICIO, N=500.0)
    serv2 = Combinacion("D+L (serv)", TC.SERVICIO, N=500.0)
    ult1 = Combinacion("1.2D+1.6L", TC.ULTIMA, N=700.0)
    ult2 = Combinacion("1.2D+1.6L", TC.ULTIMA, N=700.0)
    return [[serv1, ult1], [serv2, ult2]]


def _combos_asimetricos():
    serv1 = Combinacion("D+L (serv)", TC.SERVICIO, N=500.0, Vx=5.0, My=10.0)
    serv2 = Combinacion("D+L (serv)", TC.SERVICIO, N=450.0, Vx=5.0, My=-8.0)
    ult1 = Combinacion("1.2D+1.6L", TC.ULTIMA, N=700.0, Vx=8.0, My=15.0)
    ult2 = Combinacion("1.2D+1.6L", TC.ULTIMA, N=630.0, Vx=8.0, My=-12.0)
    return [[serv1, ult1], [serv2, ult2]]


# ---------------------------------------------------------------------------
# Validación de geometría
# ---------------------------------------------------------------------------
def test_rechaza_menos_de_dos_columnas():
    base, columnas, *_ = _geometria()
    with pytest.raises(ValueError):
        validar_columnas_combinada(base, [columnas[0]])


def test_acepta_mas_de_dos_columnas():
    base = Base(L=8.0, B=2.0, h=0.55, Df=1.2, recubrimiento=0.075)
    columnas = [
        Columna(bx=0.4, by=0.4, pos_x=-3.0),
        Columna(bx=0.4, by=0.4, pos_x=0.0),
        Columna(bx=0.4, by=0.4, pos_x=3.0),
    ]
    validar_columnas_combinada(base, columnas)  # no debe levantar


def test_rechaza_columnas_no_alineadas_en_x():
    base, columnas, *_ = _geometria()
    col_misma_x = Columna(bx=0.4, by=0.4, pos_x=columnas[0].pos_x)
    with pytest.raises(ValueError):
        validar_columnas_combinada(base, [columnas[0], col_misma_x])


def test_rechaza_columna_fuera_de_la_base():
    base, columnas, *_ = _geometria()
    col_afuera = Columna(bx=0.4, by=0.4, pos_x=10.0)
    with pytest.raises(ValueError):
        validar_columnas_combinada(base, [columnas[0], col_afuera])


def test_rechaza_columnas_superpuestas_en_planta():
    base, columnas, *_ = _geometria()
    col_superpuesta = Columna(bx=0.4, by=0.4, pos_x=columnas[0].pos_x + 0.1)
    with pytest.raises(ValueError):
        validar_columnas_combinada(base, [columnas[0], col_superpuesta])


# ---------------------------------------------------------------------------
# Traslado a resultante (equilibrio de cargas)
# ---------------------------------------------------------------------------
def test_traslado_combinada_simetrico_sin_excentricidad():
    base, columnas, suelo, horm, acero = _geometria()
    combos = [_combos_simetricos()[0][0], _combos_simetricos()[1][0]]
    esf = trasladar_combinada(combos, base, columnas, suelo, hormigon=horm)
    # Cargas iguales, columnas simétricas respecto del centro -> e_x = e_y = 0.
    assert esf.e_x == pytest.approx(0.0, abs=1e-9)
    assert esf.e_y == pytest.approx(0.0, abs=1e-9)
    peso_base = base.volumen * horm.peso_especifico
    assert esf.N_total > combos[0].N + combos[1].N  # incluye peso propio + relleno
    assert esf.N_total == pytest.approx(
        combos[0].N + combos[1].N + peso_base
        + (base.area - sum(c.area for c in columnas)) * base.suelo_sobre_base * suelo.peso_especifico
    )


def test_traslado_combinada_excentricidad_no_nula():
    base, columnas, suelo, horm, acero = _geometria()
    combos = [_combos_asimetricos()[0][0], _combos_asimetricos()[1][0]]
    esf = trasladar_combinada(combos, base, columnas, suelo, hormigon=horm)
    assert esf.e_x != 0.0


def test_traslado_combinada_tracc_global_levanta_valueerror():
    base, columnas, suelo, horm, acero = _geometria()
    combos = [
        Combinacion("Tracción", TC.SERVICIO, N=-1000.0),
        Combinacion("Tracción", TC.SERVICIO, N=-1000.0),
    ]
    with pytest.raises(ValueError):
        trasladar_combinada(combos, base, columnas, suelo, hormigon=horm)


# ---------------------------------------------------------------------------
# Campo de presión mayorada y diagrama longitudinal: consistencia estática
# ---------------------------------------------------------------------------
def test_diagrama_longitudinal_cierra_en_los_bordes():
    """V(x) y M(x) deben volver a ~0 en el extremo derecho: el perfil de
    reacción del suelo w(x) equilibra exactamente las cargas puntuales de
    columna (mismo N_total), también cuando la base se despega."""
    base, columnas, suelo, horm, acero = _geometria()
    ult1, ult2 = _combos_asimetricos()[0][1], _combos_asimetricos()[1][1]
    q = campo_presion_mayorada_combinada([ult1, ult2], base, columnas, suelo, horm)
    diag = diagrama_longitudinal(q, base, columnas, [ult1, ult2])
    assert diag.V[-1] == pytest.approx(0.0, abs=1e-6)   # kN
    assert diag.M[-1] == pytest.approx(0.0, abs=1e-6)   # kN·m
    con_momento = [Combinacion("U", TC.ULTIMA, N=300.0, My=700.0), Combinacion("U", TC.ULTIMA, N=300.0, My=700.0)]
    q = campo_presion_mayorada_combinada(con_momento, base, columnas, suelo, horm)
    assert q.hay_despegue
    diag = diagrama_longitudinal(q, base, columnas, con_momento)
    assert diag.V[-1] == pytest.approx(0.0, abs=1e-5)
    assert diag.M[-1] == pytest.approx(0.0, abs=1e-5)


def test_diagrama_longitudinal_simetrico_hoggea_entre_columnas():
    base, columnas, suelo, horm, acero = _geometria()
    ult1, ult2 = _combos_simetricos()[0][1], _combos_simetricos()[1][1]
    q = campo_presion_mayorada_combinada([ult1, ult2], base, columnas, suelo, horm)
    diag = diagrama_longitudinal(q, base, columnas, [ult1, ult2])
    # Caso simétrico (dos columnas iguales, cerca de los extremos, presión
    # ~uniforme): V(x) es antisimétrico respecto del centro, y el momento
    # entre columnas debe ser negativo (hogging, traccion la cara superior).
    assert diag.V[0] == pytest.approx(-diag.V[-1], abs=2.0)
    centro = len(diag.xs) // 2
    assert diag.M[centro] < 0


def test_longitudes_tributarias_suman_L():
    base, columnas, *_ = _geometria()
    trib = longitudes_tributarias(base, columnas)
    assert sum(trib) == pytest.approx(base.L)
    assert all(t > 0 for t in trib)


def test_longitudes_tributarias_n_columnas():
    """Con 3 columnas equiespaciadas, la del medio reparte con sus dos
    vecinas y las extremas llegan hasta el borde de la base."""
    base = Base(L=9.0, B=2.0, h=0.55, Df=1.2, recubrimiento=0.075)
    columnas = [
        Columna(bx=0.4, by=0.4, pos_x=-3.0),
        Columna(bx=0.4, by=0.4, pos_x=0.0),
        Columna(bx=0.4, by=0.4, pos_x=3.0),
    ]
    trib = longitudes_tributarias(base, columnas)
    assert sum(trib) == pytest.approx(base.L)
    assert all(t > 0 for t in trib)
    # Simetría: extremas iguales entre sí, y la del medio == resto/2 partido dos veces.
    assert trib[0] == pytest.approx(trib[2])
    limites = limites_tributarios(base, columnas)
    assert limites[0][0] == pytest.approx(-base.L / 2.0)
    assert limites[2][1] == pytest.approx(base.L / 2.0)
    assert limites[0][1] == pytest.approx(limites[1][0])
    assert limites[1][1] == pytest.approx(limites[2][0])


# ---------------------------------------------------------------------------
# Punzonado combinado (columnas próximas)
# ---------------------------------------------------------------------------
def test_grupos_punzonado_columnas_lejanas_quedan_separadas():
    base, columnas, *_ = _geometria()  # separación de 2.8 m entre columnas
    grupos = grupos_punzonado(base, columnas, d=0.45)
    assert grupos == [[0], [1]]


def test_grupos_punzonado_columnas_proximas_se_agrupan():
    base = Base(L=4.0, B=2.0, h=0.55, Df=1.2, recubrimiento=0.075)
    columnas = [
        Columna(bx=0.4, by=0.4, pos_x=-0.5),
        Columna(bx=0.4, by=0.4, pos_x=0.5),
    ]
    # distancia libre entre caras = 1.0 - 0.4 = 0.6 m < d -> mismo grupo.
    grupos = grupos_punzonado(base, columnas, d=0.7)
    assert grupos == [[0, 1]]


def test_calcular_base_combinada_columnas_proximas_usa_punzonado_combinado():
    base = Base(L=4.0, B=2.0, h=0.55, Df=1.2, recubrimiento=0.075)
    columnas = [
        Columna(bx=0.4, by=0.4, pos_x=-0.35),
        Columna(bx=0.4, by=0.4, pos_x=0.35),
    ]
    suelo = Suelo(peso_especifico=18.0, q_adm=200.0, delta=25.0)
    horm = Hormigon(fc=25.0)
    acero = Acero(fy=420.0)
    rc = calcular_base_combinada(base, columnas, _combos_simetricos(), suelo, horm, acero)
    assert any("Punzonado combinado" in v.nombre for v in rc.verif_ultima)
    assert not any(
        "B.3 Punzonado biaxial" in v.nombre and "columna" in v.nombre
        for v in rc.verif_ultima
    )


# ---------------------------------------------------------------------------
# N columnas (más de dos) de punta a punta
# ---------------------------------------------------------------------------
def test_calcular_base_combinada_tres_columnas():
    base = Base(L=9.0, B=2.2, h=0.55, Df=1.2, recubrimiento=0.075)
    columnas = [
        Columna(bx=0.4, by=0.4, pos_x=-3.0),
        Columna(bx=0.4, by=0.4, pos_x=0.0),
        Columna(bx=0.4, by=0.4, pos_x=3.0),
    ]
    suelo = Suelo(peso_especifico=18.0, q_adm=200.0, delta=25.0)
    horm = Hormigon(fc=25.0)
    acero = Acero(fy=420.0)
    serv = [Combinacion("D+L (serv)", TC.SERVICIO, N=500.0) for _ in columnas]
    ult = [Combinacion("1.2D+1.6L", TC.ULTIMA, N=700.0) for _ in columnas]
    combos = [[s, u] for s, u in zip(serv, ult)]
    rc = calcular_base_combinada(base, columnas, combos, suelo, horm, acero,
                                 tipos_columna=["esquina", "interior", "esquina"])
    assert rc.verif_servicio and rc.verif_ultima
    assert len(rc.armaduras["As_y"]) == 3
    # Punzonado individual (columnas separadas 3 m, muy por encima de d): una vez por columna.
    assert sum("B.3 Punzonado biaxial" in v.nombre for v in rc.verif_ultima) == 3
    assert rc.gobernante is not None


# ---------------------------------------------------------------------------
# Orquestador completo
# ---------------------------------------------------------------------------
def test_calcular_base_combinada_verifica_caso_bien_dimensionado():
    base, columnas, suelo, horm, acero = _geometria()
    rc = calcular_base_combinada(base, columnas, _combos_simetricos(), suelo, horm, acero)
    assert rc.verif_servicio, "debe generar verificaciones de servicio"
    assert rc.verif_ultima, "debe generar verificaciones últimas"
    assert rc.verifica is True
    assert rc.gobernante is not None


def test_calcular_base_combinada_rutea_servicio_y_ultima():
    base, columnas, suelo, horm, acero = _geometria()
    rc = calcular_base_combinada(base, columnas, _combos_asimetricos(), suelo, horm, acero)
    assert any("A.2" in v.nombre for v in rc.verif_servicio)
    assert any("B.3" in v.nombre for v in rc.verif_ultima)
    assert any("longitudinal" in v.nombre for v in rc.verif_ultima)
    assert any("transversal" in v.nombre for v in rc.verif_ultima)
    # Punzonado y aplastamiento deben aparecer una vez por columna.
    assert sum("B.3" in v.nombre for v in rc.verif_ultima) == 2
    assert sum("Aplastamiento" in v.nombre for v in rc.verif_ultima) == 2


def test_calcular_base_combinada_exige_mismas_combinaciones_por_columna():
    base, columnas, suelo, horm, acero = _geometria()
    combos = _combos_simetricos()
    combos[1][0] = Combinacion("Otra (serv)", TC.SERVICIO, N=500.0)
    with pytest.raises(ValueError):
        calcular_base_combinada(base, columnas, combos, suelo, horm, acero)


def test_calcular_base_combinada_armaduras_por_columna():
    base, columnas, suelo, horm, acero = _geometria()
    rc = calcular_base_combinada(base, columnas, _combos_asimetricos(), suelo, horm, acero)
    assert len(rc.armaduras["As_y"]) == 2
    assert all(a > 0 for a in rc.armaduras["As_y"])
    assert rc.armaduras["As_x_top"] > 0
    assert rc.armaduras["As_x_bot"] >= 0


def _traccion(Ns, Nu):
    return [[Combinacion("Serv-tracc", TC.SERVICIO, N=Ns), Combinacion("Ult-tracc", TC.ULTIMA, N=Nu)]] * 2


def test_calcular_base_combinada_tracc_global():
    base, columnas, suelo, horm, acero = _geometria()
    # El tirón supera al peso propio + relleno: la base se levanta. Se informa el levantamiento y no
    # se calcula una flexión que no puede existir (la mínima se adopta igual).
    rc = calcular_base_combinada(base, columnas, _traccion(-200.0, -250.0), suelo, horm, acero)
    assert any("Levantamiento" in v.nombre and v.estado is Estado.NO_VERIFICA for v in rc.verif_servicio)
    assert any("Levantamiento" in v.nombre and v.estado is Estado.NO_VERIFICA for v in rc.verif_ultima)
    assert not any("Flexión longitudinal" in v.nombre for v in rc.verif_ultima)
    assert rc.armaduras["As_x_top"] > 0.0


def test_calcular_base_combinada_traccion_que_el_peso_retiene():
    base, columnas, suelo, horm, acero = _geometria()
    # ΣNu = −60 kN contra 0.9·W ≈ 192 kN: la base sigue apoyada y cuelga de las columnas.
    rc = calcular_base_combinada(base, columnas, _traccion(-20.0, -30.0), suelo, horm, acero)
    sup = next(v for v in rc.verif_ultima if "longitudinal, capa inferior" in v.nombre)
    vano = next(v for v in rc.verif_ultima if "longitudinal, capa superior" in v.nombre)
    w = 60.0 / base.L                                        # carga neta hacia abajo [kN/m]
    assert vano.demanda == pytest.approx(w * 0.8 ** 2 / 2.0)              # voladizos: tracción arriba
    assert sup.demanda == pytest.approx(30.0 * 1.4 - w * 2.4 ** 2 / 2.0)  # vano: tracción abajo


# ---------------------------------------------------------------------------
# Valores de cálculo a mano (presión neta uniforme q = 1400/9.6 kPa)
# ---------------------------------------------------------------------------
def _caso_uniforme():
    base, columnas, suelo, horm, _acero = _geometria()
    fila = [_combos_simetricos()[0][1], _combos_simetricos()[1][1]]
    campo = campo_presion_mayorada_combinada(fila, base, columnas, suelo, horm)
    return base, columnas, horm, fila, campo, 1400.0 / 4.8          # w [kN/m] de la viga


def test_momentos_y_corte_longitudinales_a_mano():
    base, columnas, _horm, fila, campo, w = _caso_uniforme()
    # Voladizo: 2.4 − 1.4 − 0.2 = 0.8 m. Vano: columnas en ±1.4.
    Mu_hog, Mu_sag = momentos_longitudinales_criticos(
        diagrama_longitudinal(campo, base, columnas, fila), columnas)
    assert Mu_hog == pytest.approx(700.0 * 1.4 - w * 2.4 ** 2 / 2.0)         # en el centro del vano
    assert Mu_sag == pytest.approx(w * 0.8 ** 2 / 2.0)                        # en la cara exterior
    d = 0.40
    Vu = corte_longitudinal_Vu(campo, base, columnas, fila, d)
    assert Vu == pytest.approx(w * (1.2 - d))                                 # a d de la cara interior
    V, M = esfuerzos_viga(0.0, campo, base, columnas, fila)
    assert V == pytest.approx(0.0, abs=1e-9) and M == pytest.approx(-Mu_hog)


def test_corte_longitudinal_sin_seccion_critica_es_nulo():
    """Con todas las secciones a 'd' dentro de otra columna o fuera de la base, gobierna el punzonado."""
    base, columnas, _horm, fila, campo, _w = _caso_uniforme()
    assert corte_longitudinal_Vu(campo, base, columnas, fila, 1.25) == 0.0


def test_punzonado_combinado_equivale_a_una_columna_que_envuelve_al_grupo():
    base = Base(L=4.0, B=2.0, h=0.55, Df=1.2, recubrimiento=0.075)
    columnas = [Columna(bx=0.4, by=0.4, pos_x=-0.35), Columna(bx=0.4, by=0.4, pos_x=0.35)]
    suelo, horm = Suelo(peso_especifico=18.0, q_adm=200.0), Hormigon(fc=25.0)
    fila = [Combinacion("U", TC.ULTIMA, N=700.0), Combinacion("U", TC.ULTIMA, N=700.0)]
    campo = campo_presion_mayorada_combinada(fila, base, columnas, suelo, horm)
    d = 0.45
    v = verif_punzonado_combinado(fila, base, columnas, [0, 1], d, d, horm, ["interior"] * 2, campo)
    b1, b2 = 1.1 + d, 0.4 + d
    Vu = 1400.0 - 1400.0 / 8.0 * b1 * b2
    assert v.demanda * 1000.0 == pytest.approx(Vu / (2.0 * (b1 + b2) * d))


def test_con_una_carga_nula_la_combinada_da_lo_mismo_que_la_zapata_aislada():
    """Misma base y misma carga: el Bloque A y el punzonado de la columna cargada deben coincidir
    con los del motor de zapata aislada."""
    base, suelo = Base(L=3.0, B=2.4, h=0.55, Df=1.2, recubrimiento=0.075), _geometria()[2]
    horm, acero = Hormigon(fc=25.0), Acero(fy=420.0)
    col, otra = Columna(0.4, 0.4, pos_x=-0.5), Columna(0.4, 0.4, pos_x=1.0)
    combos = [Combinacion("S", TC.SERVICIO, N=600.0, Vx=10.0, My=300.0),
              Combinacion("U", TC.ULTIMA, N=850.0, Vx=15.0, My=420.0)]
    nulas = [Combinacion(c.nombre, c.tipo, N=0.0) for c in combos]
    rz = calcular_zapata(base, col, suelo, horm, acero, combos)
    rc = calcular_base_combinada(base, [col, otra], [combos, nulas], suelo, horm, acero)

    def demanda(r, inicio, sufijo=""):
        return next(v.demanda for v in r.verificaciones if v.nombre.startswith(inicio) and sufijo in v.nombre)
    # el relleno descuenta también la segunda columna: 0.16 m² · 0.65 m · 18 kN/m³
    assert demanda(rc, "A.2") == pytest.approx(demanda(rz, "A.2"), rel=5e-3)
    assert demanda(rc, "B.3", "columna 1") == pytest.approx(demanda(rz, "B.3"), rel=5e-3)


# ---------------------------------------------------------------------------
# Tope máximo de columnas
# ---------------------------------------------------------------------------
def test_rechaza_mas_de_max_columnas():
    base = Base(L=2.0 * (MAX_COLUMNAS + 2), B=2.0, h=0.5, Df=1.0, recubrimiento=0.075)
    columnas = [
        Columna(bx=0.3, by=0.3, pos_x=-1.0 * (MAX_COLUMNAS + 1) + 2.0 * i)
        for i in range(MAX_COLUMNAS + 1)
    ]
    with pytest.raises(ValueError):
        validar_columnas_combinada(base, columnas)
