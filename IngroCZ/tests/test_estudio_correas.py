"""Tests del estudio paramétrico de correas (`estudio_correas.py`),
su exportación a Excel (`excel_estudio.py`) y los proyectos predefinidos
(`predefinidos.py`)."""
from __future__ import annotations

import openpyxl
import pytest

from ingrocz.entrada import caso_por_defecto_para_tipo
from ingrocz.estudio_correas import (
    ParametrosEstudio, parsear_perfil, parsear_lista_perfiles, stock_por_defecto,
    ejecutar_estudio, resolver_caso, evaluar,
)
from ingrocz.excel_estudio import escribir_estudio
from ingrocz.proyecto import Proyecto, CorreaProyecto


def test_parsear_perfiles_c_y_z():
    c = parsear_perfil("C180x60x20x1,60")
    assert (c.tipo, c.h, c.b1, c.b2, c.c, c.t) == ("C", 180, 60, 60, 20, 1.6)
    z = parsear_perfil(" z 240 x 80 x 72 x 25 x 2.00 ")
    assert (z.tipo, z.h, z.b1, z.b2, z.c, z.t) == ("Z", 240, 80, 72, 25, 2.0)
    assert c.nombre == "C180x60x20x1,60"
    assert z.nombre == "Z240x80x72x25x2,00"
    with pytest.raises(ValueError):
        parsear_perfil("C180x60x1,6")
    assert len(parsear_lista_perfiles("# stock\nC180x60x20x1,60\n\nZ140x60x55x20x1,60\n")) == 2


def test_peso_igual_a_la_planilla_de_referencia():
    """Mismo criterio que la planilla "Análisis de correas": desarrollo × t × ρ."""
    stock = {s.nombre: s for s in stock_por_defecto()}
    assert stock["C180x60x20x1,60"].peso_kg_m(7850) == pytest.approx(4.2704)
    assert stock["Z240x80x72x25x2,00"].peso_kg_m(7850) == pytest.approx(6.9394)
    assert ParametrosEstudio().tilla_peso_kg_m == pytest.approx(0.7536)


def _ref(tipo="cubierta"):
    caso = caso_por_defecto_para_tipo(tipo)
    caso["geometria"]["n_luces"] = 3
    return caso


def test_resolver_caso_elige_lo_mas_liviano_que_verifica():
    p = ParametrosEstudio(max_tillas=3)
    f = resolver_caso(_ref(), "Cubierta", "C", 6.0, 1.0, p)
    assert f.tiene_solucion
    assert evaluar(_ref(), f.perfil, 6.0, 1.0, f.n_tillas)[0]
    # Ninguna opción más liviana (perfil, tillas) del stock verifica.
    for n in range(p.max_tillas + 1):
        tillas = n * 1.0 * p.tilla_peso_kg_m / 6.0
        for s in p.stock:
            if s.tipo == "C" and s.peso_kg_m(7850) / 1.0 + tillas < f.total_kg_m2 - 1e-9:
                assert not evaluar(_ref(), s, 6.0, 1.0, n)[0], (s.nombre, n)


def test_z_lleva_solape_20_por_ciento_en_el_largo_de_pieza():
    f = resolver_caso(_ref(), "Cubierta", "Z", 6.0, 1.0, ParametrosEstudio(max_tillas=3))
    assert f.tiene_solucion
    assert f.solape_m == pytest.approx(1.2)
    assert f.largo_pieza_m == pytest.approx(7.2)
    assert f.correas_kg_m2 == pytest.approx(f.peso_kg_m * 7.2 / 6.0)


def test_sin_solucion_queda_marcada():
    p = ParametrosEstudio(max_tillas=0, stock=[parsear_perfil("C180x60x20x1,60")])
    f = resolver_caso(_ref(), "Cubierta", "C", 10.0, 1.2, p)
    assert not f.tiene_solucion
    assert "Ningún perfil" in f.observaciones


def test_estudio_a_excel(tmp_path):
    p = ParametrosEstudio(luces_m=[5.0, 6.0], separaciones_m=[1.0], max_tillas=2)
    refs = [{"ubicacion": "Cubierta", "nombre": "Ref cubierta", "caso": _ref("cubierta")},
            {"ubicacion": "Lateral", "nombre": "Ref lateral", "caso": _ref("lateral")}]
    avances = []
    filas = ejecutar_estudio({r["ubicacion"]: r["caso"] for r in refs}, p,
                             progreso=lambda i, n, t: avances.append((i, n)))
    assert len(filas) == 2 * 2 * 2   # ubicaciones × tipos × luces
    assert avances[-1] == (8, 8)

    ruta = str(tmp_path / "estudio.xlsx")
    escribir_estudio(ruta, filas, p, refs, titulo="Nave de prueba")
    wb = openpyxl.load_workbook(ruta)
    assert wb.sheetnames == ["Resumen", "Estudio", "Perfiles", "Parámetros"]
    ws = wb["Estudio"]
    assert ws["A1"].value == "Separación entre pórticos"
    assert ws.max_row == 2 + len(filas)
    textos = [c.value for fila in wb["Resumen"].iter_rows() for c in fila if isinstance(c.value, str)]
    assert "Cubierta" in textos and "Lateral" in textos
    assert textos.count("Opción más liviana por luz") == 2


def test_predefinidos_guardar_listar_cargar(tmp_path, monkeypatch):
    monkeypatch.setenv("INGROCZ_PREDEFINIDOS", str(tmp_path))
    from ingrocz import predefinidos
    proy = Proyecto("Mi obra", [
        CorreaProyecto(1, "lateral", "Lat", _ref("lateral")),
        CorreaProyecto(2, "cubierta", "Cub", _ref("cubierta")),
        CorreaProyecto(3, "cubierta", "Cub 2", _ref("cubierta")),
    ])
    predefinidos.guardar_como_predefinido(proy, "Nave MdP: cat. 2/exp. C")
    assert predefinidos.listar_predefinidos() == ["Nave MdP: cat. 2/exp. C"]
    cargado = predefinidos.cargar_predefinido("Nave MdP: cat. 2/exp. C")
    assert [c.nombre for c in cargado.correas] == ["Lat", "Cub", "Cub 2"]
    refs = predefinidos.referencias_de_proyecto(cargado)
    assert [(r["ubicacion"], r["nombre"]) for r in refs] == [("Cubierta", "Cub"), ("Lateral", "Lat")]
    assert proy.nombre_proyecto == "Mi obra"   # el original no se toca

    predefinidos.guardar_stock_texto("C180x60x20x1,60\n")
    assert predefinidos.leer_stock_texto() == "C180x60x20x1,60\n"


def test_parsear_lista_numeros_acepta_coma_decimal_y_punto_y_coma():
    from ingrocz.estudio_correas import parsear_lista_numeros
    assert parsear_lista_numeros("5 6 7,5") == [5.0, 6.0, 7.5]
    assert parsear_lista_numeros(" 7.5; 5 ;6;6 ") == [5.0, 6.0, 7.5]
    for malo in ("", "5 x", "0", "-1"):
        with pytest.raises(ValueError):
            parsear_lista_numeros(malo)
