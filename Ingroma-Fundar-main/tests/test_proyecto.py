"""
Tests de persistencia de Proyecto/Fundación (`fundar/core/proyecto.py`).

Verifica que guardar/cargar un proyecto conserva la entrada de cada
fundación, y que el resultado recalculado a partir de esa entrada coincide
con el original (el motor es puro: misma entrada -> mismo resultado).
"""

from __future__ import annotations

import json
import os

from fundar.core.proyecto import Fundacion, Proyecto, TipoFundacion, cargar, guardar, listar_proyectos
from fundar.ui import controlador as ctrl


def _fundacion_demo(nombre: str = "ZP-01") -> Fundacion:
    return Fundacion(nombre=nombre, campos=ctrl.campos_por_defecto(),
                     hipotesis=ctrl.hipotesis_por_defecto())


def test_fundacion_por_defecto_es_zapata_aislada():
    assert Fundacion(nombre="X").tipo is TipoFundacion.ZAPATA_AISLADA


def test_carga_json_sin_campo_tipo_asume_zapata_aislada(tmp_path):
    """Proyectos guardados antes de existir `tipo` (todo el historial previo
    a esta versión) no lo traen en el JSON; deben seguir abriendo como
    zapata aislada (única fundación que existía en ese momento)."""
    datos = {
        "nombre": "Obra vieja", "fundaciones": [
            {"nombre": "ZP-01", "campos": ctrl.campos_por_defecto(),
             "hipotesis": ctrl.hipotesis_por_defecto()},
        ],
    }
    ruta = str(tmp_path / "vieja.json")
    with open(ruta, "w", encoding="utf-8") as fh:
        json.dump(datos, fh)
    recargado = cargar(ruta)
    assert recargado.fundaciones[0].tipo is TipoFundacion.ZAPATA_AISLADA


def test_roundtrip_conserva_tipo_base_combinada(tmp_path):
    f = Fundacion(nombre="BC-01", tipo=TipoFundacion.BASE_COMBINADA,
                 campos=ctrl.campos_por_defecto_combinada(),
                 hipotesis=ctrl.hipotesis_por_defecto_combinada())
    proy = Proyecto(nombre="Obra Demo", fundaciones=[f])
    ruta = str(tmp_path / "obra_demo.json")
    guardar(proy, ruta)
    recargado = cargar(ruta)
    assert recargado.fundaciones[0].tipo is TipoFundacion.BASE_COMBINADA
    assert recargado.fundaciones[0].campos == f.campos


def test_guardar_y_cargar_roundtrip(tmp_path):
    proy = Proyecto(nombre="Obra Demo", cliente="Cliente SA", obra="Edificio Demo",
                    ingeniero="Ing. Pérez", matricula="MP 1234",
                    fundaciones=[_fundacion_demo("ZP-01"), _fundacion_demo("ZP-02")])
    ruta = str(tmp_path / "obra_demo.json")
    guardar(proy, ruta)
    assert os.path.isfile(ruta)

    recargado = cargar(ruta)
    assert recargado.nombre == proy.nombre
    assert recargado.cliente == proy.cliente
    assert recargado.obra == proy.obra
    assert [f.nombre for f in recargado.fundaciones] == ["ZP-01", "ZP-02"]
    assert recargado.fundaciones[0].campos == proy.fundaciones[0].campos
    assert recargado.fundaciones[0].hipotesis == proy.fundaciones[0].hipotesis


def test_recalculo_desde_entrada_persistida_es_identico(tmp_path):
    f = _fundacion_demo()
    proy = Proyecto(nombre="Obra Demo", fundaciones=[f])
    ruta = str(tmp_path / "obra_demo.json")
    guardar(proy, ruta)
    recargado = cargar(ruta)

    rz_original, _ = ctrl.calcular_desde_hipotesis(f.campos, f.hipotesis)
    f2 = recargado.fundaciones[0]
    rz_recargado, _ = ctrl.calcular_desde_hipotesis(f2.campos, f2.hipotesis)

    assert rz_original.verifica == rz_recargado.verifica
    assert rz_original.armaduras == rz_recargado.armaduras
    assert [v.demanda for v in rz_original.verificaciones] == \
        [v.demanda for v in rz_recargado.verificaciones]


def test_listar_proyectos(tmp_path):
    guardar(Proyecto(nombre="A"), str(tmp_path / "a.json"))
    guardar(Proyecto(nombre="B"), str(tmp_path / "b.json"))
    rutas = listar_proyectos(str(tmp_path))
    assert len(rutas) == 2
    assert all(r.endswith(".json") for r in rutas)


def test_proyecto_vacio_serializa_lista_fundaciones_vacia(tmp_path):
    ruta = str(tmp_path / "vacio.json")
    guardar(Proyecto(nombre="Vacío"), ruta)
    recargado = cargar(ruta)
    assert recargado.fundaciones == []
