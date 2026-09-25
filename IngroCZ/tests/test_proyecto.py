"""Tests de `ingrocz/proyecto.py` — persistencia de Proyecto (.json)."""
from __future__ import annotations

import json
import os

import pytest

from ingrocz.entrada import caso_por_defecto
from ingrocz.proyecto import Proyecto, CorreaProyecto, guardar_proyecto, cargar_proyecto


def _proyecto_de_prueba() -> Proyecto:
    return Proyecto(nombre_proyecto="Proyecto de prueba", correas=[
        CorreaProyecto(id=1, tipo_correa="cubierta", nombre="Correa 1", caso=caso_por_defecto()),
    ])


def test_guardar_y_cargar_roundtrip(tmp_path):
    ruta = tmp_path / "proyecto.json"
    proyecto = _proyecto_de_prueba()
    guardar_proyecto(proyecto, str(ruta))

    cargado = cargar_proyecto(str(ruta))
    assert cargado.nombre_proyecto == proyecto.nombre_proyecto
    assert len(cargado.correas) == 1
    assert cargado.correas[0].nombre == "Correa 1"


def test_guardar_no_deja_archivos_temporales_sueltos(tmp_path):
    """B.4/Fase D: escritura atómica — no debe quedar ningún `.tmp_*` en el
    directorio después de un guardado exitoso."""
    ruta = tmp_path / "proyecto.json"
    guardar_proyecto(_proyecto_de_prueba(), str(ruta))
    restantes = [p for p in os.listdir(tmp_path) if p.startswith(".tmp_")]
    assert restantes == []
    assert ruta.exists()


def test_guardar_no_corrompe_archivo_existente_si_falla(tmp_path, monkeypatch):
    """Si `json.dump` explota a mitad de camino, el archivo original (ya
    guardado antes) debe seguir intacto, no truncado — es justamente lo que
    la escritura NO atómica anterior no garantizaba."""
    ruta = tmp_path / "proyecto.json"
    guardar_proyecto(_proyecto_de_prueba(), str(ruta))
    contenido_original = ruta.read_text(encoding="utf-8")

    import ingrocz.proyecto as proyecto_mod

    def _dump_roto(*args, **kwargs):
        raise RuntimeError("falla simulada a mitad de escritura")

    monkeypatch.setattr(proyecto_mod.json, "dump", _dump_roto)
    with pytest.raises(RuntimeError):
        guardar_proyecto(_proyecto_de_prueba(), str(ruta))

    assert ruta.read_text(encoding="utf-8") == contenido_original
    restantes = [p for p in os.listdir(tmp_path) if p.startswith(".tmp_")]
    assert restantes == []
