"""Tests del resumen y cómputo de materiales del proyecto (`resumen_proyecto.py`)."""
from __future__ import annotations

import copy

import pytest

from ingrocz.catalogo import CATALOGO_Z, buscar_c, buscar_z
from ingrocz.entrada import caso_por_defecto, longitud_empalme_z
from ingrocz.estudio_correas import ParametrosEstudio
from ingrocz.geometria_seccion import peso_lineal_kg_m
from ingrocz.materiales import F_24
from ingrocz.proyecto import Proyecto, CorreaProyecto
from ingrocz.resumen_proyecto import resumir_correa, resumir_proyecto

TILLA = ParametrosEstudio(stock=[]).tilla_peso_kg_m


def _correa(caso, cantidad=1, nombre="C1"):
    return CorreaProyecto(id=1, tipo_correa="cubierta", nombre=nombre, caso=caso, cantidad=cantidad)


def test_c_simple_un_tramo():
    caso = caso_por_defecto()   # C 180x100x30x2.5, L=6 m, 1 tilla, separación 1,5 m
    f = resumir_correa(_correa(caso, cantidad=10))
    q = peso_lineal_kg_m(buscar_c(caso["perfil"]["nombre_catalogo"]).a_perfil_cz(F_24))
    assert f.error == "" and f.verifica is not None
    assert f.seccion == caso["perfil"]["nombre_catalogo"]
    assert f.longitud_linea_m == pytest.approx(6.0)
    assert f.peso_perfil_linea_kg == pytest.approx(6.0 * q)
    assert f.n_tillas_linea == 1
    assert f.peso_tillas_linea_kg == pytest.approx(1.5 * TILLA)
    assert f.peso_total_kg == pytest.approx(10 * (6.0 * q + 1.5 * TILLA))


def test_z_continua_suma_el_acero_de_los_solapes():
    caso = caso_por_defecto()
    caso["perfil"]["nombre_catalogo"] = CATALOGO_Z[20].nombre
    caso["geometria"]["n_luces"] = 4
    f = resumir_correa(_correa(caso))
    q = peso_lineal_kg_m(buscar_z(CATALOGO_Z[20].nombre).a_perfil_cz(F_24))
    solapes = 3 * longitud_empalme_z(6.0)          # un empalme en cada apoyo interno
    assert set(f.seccion.split()) >= {"Z"}
    assert f.peso_perfil_linea_kg == pytest.approx((4 * 6.0 + solapes) * q)
    assert f.n_tillas_linea == 4


def test_vanos_intermedios_con_su_propio_peso():
    caso = caso_por_defecto()
    caso["geometria"].update(condicion_apoyo="continua", n_luces=4, usar_t_intermedio=True,
                             t_intermedio_mm=2.0)
    f = resumir_correa(_correa(caso))
    pe = buscar_c(caso["perfil"]["nombre_catalogo"]).a_perfil_cz(F_24)
    pi = copy.copy(pe)
    pi.t = 0.20
    assert f.peso_perfil_linea_kg == pytest.approx(2 * 6.0 * peso_lineal_kg_m(pe) + 2 * 6.0 * peso_lineal_kg_m(pi))
    assert "vanos intermedios" in f.seccion


def test_armado_cuenta_dos_perfiles():
    caso = caso_por_defecto()
    caso["perfil"]["armado_tipo"] = "espalda_espalda"
    simple = resumir_correa(_correa(caso_por_defecto()))
    armada = resumir_correa(_correa(caso))
    assert armada.peso_perfil_linea_kg == pytest.approx(2 * simple.peso_perfil_linea_kg)
    assert "espalda con espalda" in armada.seccion


def test_correa_invalida_no_aborta_el_resumen():
    proyecto = Proyecto("P", [
        _correa(caso_por_defecto()),
        CorreaProyecto(id=2, tipo_correa="lateral", nombre="rota", caso={"perfil": {}}),
    ])
    avances = []
    filas = resumir_proyecto(proyecto, progreso=lambda h, t, n: avances.append(h))
    assert [f.nombre for f in filas] == ["C1", "rota"]
    assert filas[1].verifica is None and "Dato faltante" in filas[1].error and filas[1].peso_total_kg == 0.0
    from ingrocz.resumen_proyecto import formato_kg
    assert formato_kg(1234.56) == "1.234,6"
    assert avances == [0, 1, 2]


def test_cantidad_se_guarda_y_los_archivos_viejos_valen_1():
    c = _correa(caso_por_defecto(), cantidad=7)
    assert CorreaProyecto.desde_dict(c.a_dict()).cantidad == 7
    viejo = c.a_dict()
    del viejo["cantidad"]
    assert CorreaProyecto.desde_dict(viejo).cantidad == 1


def test_excel_del_resumen(tmp_path):
    import openpyxl
    from ingrocz.resumen_proyecto import escribir_resumen_excel, totales
    filas = [resumir_correa(_correa(caso_por_defecto(), cantidad=3))]
    ruta = tmp_path / "resumen.xlsx"
    escribir_resumen_excel(str(ruta), "Nave", filas)
    ws = openpyxl.load_workbook(ruta)["Resumen"]
    assert ws["A4"].value == "C1" and ws["C4"].value == 3
    assert ws["O4"].value == pytest.approx(filas[0].peso_total_kg, abs=0.1)
    assert ws["O8"].value == pytest.approx(totales(filas)["total_kg"], abs=0.1)
