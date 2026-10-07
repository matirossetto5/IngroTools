import time
from pathlib import Path

import pytest

from ingro_shell.launcher import DependenciasFaltantes, faltantes, launch, read_log_tail
from ingro_shell.modules import MODULES, ModuleInfo


def _modulo(command, requires=(), id="modulo_de_prueba"):
    return ModuleInfo(id=id, name="Prueba", description="", cwd=Path.cwd(),
                      command=command, ready=True, requires=requires)


def test_faltantes_detecta_solo_lo_que_no_esta():
    m = _modulo(["python", "-c", "pass"], requires=(
        ("sys", "sys"), ("modulo_inexistente_a", "paquete-a"),
        ("os", "os"), ("modulo_inexistente_b", "paquete-b")))
    assert faltantes(m, "python") == [("modulo_inexistente_a", "paquete-a"),
                                      ("modulo_inexistente_b", "paquete-b")]


def test_faltantes_sin_requisitos_o_con_todo_instalado():
    assert faltantes(_modulo(["python"]), "python") == []
    assert faltantes(_modulo(["python"], requires=(("sys", "sys"),)), "python") == []


def test_launch_con_dependencias_faltantes_explica_que_instalar():
    m = _modulo(["python", "-c", "pass"], requires=(("modulo_inexistente", "paquete-x"),))
    with pytest.raises(DependenciasFaltantes) as exc:
        launch(m)
    assert "paquete-x" in str(exc.value) and "pip install" in str(exc.value)


def test_launch_guarda_el_error_del_modulo_en_su_log():
    m = _modulo(["python", "-c", "import modulo_que_no_existe"], id="prueba_log_falla")
    process = launch(m)
    process.wait(timeout=20)
    assert process.returncode != 0
    assert "modulo_que_no_existe" in read_log_tail(process.log_path)


def test_todos_los_modulos_declaran_requisitos_validos():
    ids = [m.id for m in MODULES]
    assert len(ids) == len(set(ids))
    for m in MODULES:
        assert m.requires, f"{m.id} no declara dependencias"
        assert all(len(par) == 2 for par in m.requires)
        assert len(m.requires) <= 7  # el chequeo usa una máscara de 7 bits
