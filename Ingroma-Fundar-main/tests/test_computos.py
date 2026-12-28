"""
Tests del cómputo de materiales y trabajos (`fundar.calculo.computos`).

Verifica los rubros (movimiento de suelos, hormigón, encofrado, acero), la
coherencia de los volúmenes de suelo (relleno = excavación − ocupaciones), la
superficie de encofrado, los subtotales y la cuantía de acero.
"""

import math

import pytest

from fundar.core.geometria import Base, Columna, Tronco
from fundar.core.materiales import Hormigon, Acero
from fundar.core.suelo import Suelo
from fundar.core.solicitaciones import Combinacion, TipoCombinacion
from fundar.calculo.pipeline import calcular_zapata
from fundar.calculo.computos import (
    ParametrosComputo, computar_materiales,
    RUBRO_SUELOS, RUBRO_HORMIGON, RUBRO_ENCOFRADO, RUBRO_ACERO,
)


def _rz(con_tronco: bool = True):
    base = Base(L=2.4, B=2.4, h=0.50, Df=1.20, recubrimiento=0.075)
    columna = Columna(bx=0.40, by=0.40)
    suelo = Suelo(q_adm=250.0, peso_especifico=18.0, delta=25.0)
    horm = Hormigon(fc=25.0)
    acero = Acero(fy=420.0)
    tronco = Tronco(
        altura=0.70, n_barras_long=8, d_barras_long=0.016,
        d_estribos=0.008, sep_estribos=0.15, recubrimiento=0.04,
        gancho_espera=True) if con_tronco else None
    combos = [
        Combinacion("D+L", TipoCombinacion.SERVICIO, N=900.0, Mx=60.0, My=40.0,
                    Vx=20.0, Vy=15.0),
        Combinacion("U", TipoCombinacion.ULTIMA, N=1350.0, Mx=90.0, My=60.0,
                    Vx=30.0, Vy=22.0),
    ]
    return calcular_zapata(base, columna, suelo, horm, acero, combos, tronco=tronco)


def _por_nombre(items, nombre):
    return next(it for it in items if it.nombre == nombre)


def test_rubros_presentes():
    items = computar_materiales(_rz())
    rubros = {it.rubro for it in items}
    assert rubros == {RUBRO_SUELOS, RUBRO_HORMIGON, RUBRO_ENCOFRADO, RUBRO_ACERO}


def test_excavacion_con_sobreancho_y_limpieza():
    p = ParametrosComputo(espesor_limpieza=0.05, sobreancho_excavacion=0.10)
    items = computar_materiales(_rz(), p)
    exc = _por_nombre(items, "Excavación")
    # (2.4+0.2)×(2.4+0.2)×(1.20+0.05)
    assert math.isclose(exc.cantidad, round(2.6 * 2.6 * 1.25, 3), abs_tol=1e-3)
    assert exc.unidad == "m³"


def test_relleno_es_excavacion_menos_ocupaciones():
    items = computar_materiales(_rz())
    exc = _por_nombre(items, "Excavación").cantidad
    relleno = _por_nombre(items, "Relleno y compactación").cantidad
    limp = _por_nombre(items, "Hormigón de limpieza (H° pobre)").cantidad
    base = _por_nombre(items, "Hormigón de la base").cantidad
    # Tronco enterrado: sección 0.16 m² × (Df−h)=0.70 m = 0.112 m³.
    tronco_ent = 0.40 * 0.40 * 0.70
    assert math.isclose(relleno, exc - limp - base - tronco_ent, abs_tol=2e-3)


def test_encofrado_lateral():
    items = computar_materiales(_rz())
    enc_base = _por_nombre(items, "Encofrado lateral de la base")
    assert enc_base.unidad == "m²"
    assert math.isclose(enc_base.cantidad, 2 * (2.4 + 2.4) * 0.50, abs_tol=1e-2)
    enc_tronco = _por_nombre(items, "Encofrado lateral del tronco")
    assert math.isclose(enc_tronco.cantidad, 2 * (0.40 + 0.40) * 0.70, abs_tol=1e-2)


def test_subtotal_hormigon_estructural_excluye_limpieza():
    items = computar_materiales(_rz())
    sub = _por_nombre(items, "Subtotal hormigón estructural")
    base = _por_nombre(items, "Hormigón de la base").cantidad
    tronco = _por_nombre(items, "Hormigón del tronco").cantidad
    assert sub.destacado is True
    assert math.isclose(sub.cantidad, round(base + tronco, 3), abs_tol=1e-3)


def test_cuantia_acero():
    items = computar_materiales(_rz())
    sub_ac = _por_nombre(items, "Subtotal acero").cantidad
    sub_h = _por_nombre(items, "Subtotal hormigón estructural").cantidad
    cuantia = _por_nombre(items, "Cuantía de acero")
    assert cuantia.unidad == "kg/m³"
    assert math.isclose(cuantia.cantidad, round(sub_ac / sub_h, 1), abs_tol=0.1)


def test_sin_tronco_no_hay_items_de_tronco():
    items = computar_materiales(_rz(con_tronco=False))
    nombres = [it.nombre for it in items]
    assert "Hormigón del tronco" not in nombres
    assert "Encofrado lateral del tronco" not in nombres
    # Igual debe haber excavación, base, encofrado de base y acero de base.
    assert "Excavación" in nombres
    assert "Encofrado lateral de la base" in nombres
    assert _por_nombre(items, "Subtotal acero").cantidad > 0


def test_sin_limpieza():
    p = ParametrosComputo(incluir_limpieza=False, sobreancho_excavacion=0.0)
    items = computar_materiales(_rz(), p)
    nombres = [it.nombre for it in items]
    assert "Hormigón de limpieza (H° pobre)" not in nombres
    exc = _por_nombre(items, "Excavación").cantidad
    # Sin sobreancho ni limpieza: 2.4×2.4×1.20.
    assert math.isclose(exc, round(2.4 * 2.4 * 1.20, 3), abs_tol=1e-3)


def test_acero_del_tronco_incluye_el_tramo_embebido_en_la_base():
    """Las barras bajan hasta la parrilla: altura del tronco + h − recubrimiento + patilla (12·db)."""
    items = computar_materiales(_rz())
    largo = 0.70 + 0.50 - 0.075 + 12 * 0.016
    peso = 8 * largo * math.pi * 0.016 ** 2 / 4 * 7850
    assert _por_nombre(items, "Armadura long. tronco").cantidad == pytest.approx(peso, abs=0.1)


def test_acero_incluye_la_armadura_superior():
    """Con levantamiento hay malla superior: tiene que estar en el cómputo."""
    base = Base(L=2.4, B=2.4, h=0.40, Df=1.5, recubrimiento=0.075)
    combos = [Combinacion("S", TipoCombinacion.SERVICIO, N=-60.0),
              Combinacion("U", TipoCombinacion.ULTIMA, N=-260.0)]
    rz = calcular_zapata(base, Columna(bx=0.4, by=0.4), Suelo(q_adm=250.0, peso_especifico=18.0, delta=25.0),
                         Hormigon(fc=25.0), Acero(fy=420.0), combos)
    a = rz.armaduras
    assert a["n_barras_x_top"] > 0
    arriba = _por_nombre(computar_materiales(rz), "Armadura superior de la base, dirección x")
    peso = a["n_barras_x_top"] * (2.4 - 0.15) * math.pi * a["db_top"] ** 2 / 4 * 7850
    assert arriba.cantidad == pytest.approx(peso, abs=0.1)


def _rc():
    from fundar import controlador as ctrl
    campos = ctrl.campos_por_defecto_combinada(2)
    return ctrl.calcular_desde_hipotesis_combinada(campos, ctrl.hipotesis_por_defecto_combinada(2))[0]


def test_computo_de_base_combinada():
    rc = _rc()
    items = computar_materiales(rc)
    base, columnas, troncos = rc.entrada["base"], rc.entrada["columnas"], rc.entrada["troncos"]
    assert _por_nombre(items, "Hormigón de la base").cantidad == pytest.approx(base.volumen, abs=1e-3)
    assert _por_nombre(items, "Hormigón del tronco").cantidad == pytest.approx(
        sum(c.area * t.altura for c, t in zip(columnas, troncos)), abs=1e-3)
    transversal = _por_nombre(items, "Armadura base, transversal inferior")
    assert transversal.detalle.startswith(f"{sum(rc.armaduras['n_barras_y'])} Ø")
    assert _por_nombre(items, "Subtotal acero").cantidad == pytest.approx(
        sum(it.cantidad for it in items if it.rubro == RUBRO_ACERO and not it.destacado), abs=0.1)


def test_memoria_del_proyecto_incluye_las_bases_combinadas():
    """Antes el informe del proyecto las dejaba afuera, también del cómputo total."""
    from fundar.core.proyecto import Fundacion, Proyecto, TipoFundacion
    from fundar.reporte.comun import memoria_proyecto
    proyecto = Proyecto(nombre="Obra", fundaciones=[
        Fundacion(nombre="Z1"), Fundacion(nombre="BC1", tipo=TipoFundacion.BASE_COMBINADA)])
    rz, rc = _rz(), _rc()
    memoria = memoria_proyecto(proyecto, {"Z1": rz, "BC1": rc})
    titulos = [b.texto for b in memoria.bloques if b.tipo == "titulo"]
    assert any(t.startswith("BC1 — Base combinada") for t in titulos)
    total = memoria.bloques[-1]
    fila = next(f for f in total.filas if f[0] == "Hormigón de la base")
    assert float(fila[2]) == pytest.approx(rz.entrada["base"].volumen + rc.entrada["base"].volumen, abs=2e-3)


# ===== Cómputo total del proyecto (varias fundaciones) =====================
def test_computo_proyecto_suma_por_cantidad():
    """El cómputo total suma cada material por la cantidad de veces que la
    fundación aparece en el plano."""
    from fundar.calculo.computos import computar_materiales_proyecto

    r1 = _rz(con_tronco=True)
    r2 = _rz(con_tronco=False)
    resultados = {"Z1": r1, "Z2": r2}
    conteo = {"Z1": 3, "Z2": 2}
    tot = computar_materiales_proyecto(resultados, conteo)

    base1 = _por_nombre(computar_materiales(r1), "Hormigón de la base").cantidad
    base2 = _por_nombre(computar_materiales(r2), "Hormigón de la base").cantidad
    base_tot = _por_nombre(tot, "Hormigón de la base").cantidad
    assert math.isclose(base_tot, round(3 * base1 + 2 * base2, 3), abs_tol=1e-2)


def test_computo_proyecto_ignora_cantidad_cero():
    from fundar.calculo.computos import computar_materiales_proyecto

    r1 = _rz(con_tronco=True)
    tot = computar_materiales_proyecto({"Z1": r1, "Z2": _rz(False)},
                                       {"Z1": 2, "Z2": 0})
    base1 = _por_nombre(computar_materiales(r1), "Hormigón de la base").cantidad
    assert math.isclose(_por_nombre(tot, "Hormigón de la base").cantidad,
                        round(2 * base1, 3), abs_tol=1e-2)


def test_computo_proyecto_cuantia_es_relacion_no_suma():
    """La cuantía de acero (kg/m³) del total se recalcula como acero/hormigón,
    nunca sumando las cuantías de cada fundación."""
    from fundar.calculo.computos import computar_materiales_proyecto

    tot = computar_materiales_proyecto({"Z1": _rz(True)}, {"Z1": 5})
    acero = _por_nombre(tot, "Subtotal acero").cantidad
    horm = _por_nombre(tot, "Subtotal hormigón estructural").cantidad
    cuantia = _por_nombre(tot, "Cuantía de acero")
    assert cuantia.unidad == "kg/m³"
    assert math.isclose(cuantia.cantidad, round(acero / horm, 1), abs_tol=0.1)
    # Con 5 unidades la cuantía es la misma que con 1 (es una relación).
    uno = computar_materiales_proyecto({"Z1": _rz(True)}, {"Z1": 1})
    assert math.isclose(cuantia.cantidad,
                        _por_nombre(uno, "Cuantía de acero").cantidad, abs_tol=0.1)


def test_computo_proyecto_subtotales_recalculados_con_tipos_mezclados():
    """Con fundaciones con y sin tronco, el subtotal de encofrado del total
    es la suma de todas (no depende de que cada una traiga su subtotal)."""
    from fundar.calculo.computos import (
        computar_materiales_proyecto, RUBRO_ENCOFRADO,
    )

    r1, r2 = _rz(True), _rz(False)
    tot = computar_materiales_proyecto({"Z1": r1, "Z2": r2}, {"Z1": 1, "Z2": 1})
    enc_lineas = [it for it in tot if it.rubro == RUBRO_ENCOFRADO
                  and not it.destacado]
    sub = _por_nombre(tot, "Subtotal encofrado")
    assert math.isclose(sub.cantidad,
                        round(sum(it.cantidad for it in enc_lineas), 2), abs_tol=1e-2)


# ===== Inclusión en la memoria (PDF/Word) ==================================
def _proyecto_dos_zapatas():
    from fundar.core.proyecto import Proyecto, Fundacion, Grilla

    g = Grilla(sep_x=[4.0, 4.0], sep_y=[3.0])
    g.asignar(0, 0, "Z1")
    g.asignar(1, 0, "Z1")
    g.asignar(2, 1, "Z2")
    proy = Proyecto(
        nombre="Obra",
        fundaciones=[Fundacion(nombre="Z1"), Fundacion(nombre="Z2")],
        grilla=g,
    )
    return proy, {"Z1": _rz(True), "Z2": _rz(False)}


def test_bloque_computo_total_obra():
    from fundar.reporte.comun import _computo_total_obra

    proy, resultados = _proyecto_dos_zapatas()
    bloques = _computo_total_obra(proy, resultados)
    assert bloques and bloques[0].texto == "Cómputo total de la obra"
    assert any(b.tipo == "tabla" and len(b.filas) > 3 for b in bloques)


def test_bloque_computo_total_obra_falla_deja_nota_explicita(monkeypatch):
    """Si el cómputo falla, el informe lleva una nota explícita (no omite la sección en silencio)."""
    from fundar.calculo import computos
    from fundar.reporte.comun import _computo_total_obra

    def _falla(*_a, **_k):
        raise RuntimeError("boom")

    monkeypatch.setattr(computos, "computar_materiales_proyecto", _falla)
    proy, resultados = _proyecto_dos_zapatas()
    bloques = _computo_total_obra(proy, resultados)
    assert [b.tipo for b in bloques] == ["seccion", "nota"]
    assert "No se pudo calcular" in bloques[1].texto and "boom" in bloques[1].texto


def test_memoria_pdf_proyecto_incluye_computo(tmp_path):
    from fundar.reporte.memoria import memoria_pdf_proyecto

    proy, resultados = _proyecto_dos_zapatas()
    ruta = tmp_path / "proy.pdf"
    memoria_pdf_proyecto(proy, resultados, str(ruta))
    assert ruta.exists() and ruta.stat().st_size > 0


def test_memoria_docx_proyecto_incluye_computo(tmp_path):
    pytest.importorskip("docx")
    from fundar.reporte.memoria import memoria_docx_proyecto

    proy, resultados = _proyecto_dos_zapatas()
    ruta = tmp_path / "proy.docx"
    memoria_docx_proyecto(proy, resultados, str(ruta))
    assert ruta.exists() and ruta.stat().st_size > 0
