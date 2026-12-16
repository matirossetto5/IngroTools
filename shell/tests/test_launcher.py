from pathlib import Path

import pytest

from ingro_shell import launcher
from ingro_shell.launcher import DependenciasFaltantes, _module_python, faltantes, launch, read_log_tail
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


def test_faltantes_con_mas_de_siete_dependencias_las_ve_todas():
    # el resultado viaja en 7 bits del código de salida: con más hay que chequear por bloques
    presentes = [(m, m) for m in ("sys", "os", "re", "json", "math", "time", "string", "types")]
    ausentes = [("inexistente_9", "paquete-9"), ("inexistente_10", "paquete-10")]
    m = _modulo(["python"], requires=tuple(presentes[:4] + ausentes[:1] + presentes[4:] + ausentes[1:]))
    assert faltantes(m, "python") == ausentes


def test_dependencia_con_alternativas_alcanza_con_una():
    m = _modulo(["python"], requires=(("modulo_inexistente|sys", "paquete"),))
    assert faltantes(m, "python") == []
    m = _modulo(["python"], requires=(("inexistente_a|inexistente_b", "paquete"),))
    assert faltantes(m, "python") == [("inexistente_a|inexistente_b", "paquete")]


def test_ingrowind_acepta_pymupdf_o_fitz():
    wind = next(m for m in MODULES if m.id == "ingrowind")
    assert ("pymupdf|fitz", "PyMuPDF") in wind.requires


def test_sin_python_en_el_path_usa_el_interprete_del_shell(tmp_path, monkeypatch):
    monkeypatch.setattr(launcher.shutil, "which", lambda nombre: None)
    assert _module_python("m", tmp_path) == str(Path(launcher.sys.executable))


def test_con_python_en_el_path_se_sigue_usando_el_del_path(tmp_path, monkeypatch):
    monkeypatch.setattr(launcher.shutil, "which", lambda nombre: "/usr/bin/" + nombre)
    esperado = "pythonw" if launcher.sys.platform == "win32" else "python"
    assert _module_python("m", tmp_path) == esperado


def test_relanzar_conserva_el_log_de_la_corrida_anterior():
    m = _modulo(["python", "-c", "import primer_error_inexistente"], id="prueba_log_previo")
    primero = launch(m)
    primero.wait(timeout=20)
    m2 = _modulo(["python", "-c", "print('segunda corrida')"], id="prueba_log_previo")
    segundo = launch(m2)
    segundo.wait(timeout=20)
    previo = segundo.log_path.with_suffix(".prev.log")
    assert "primer_error_inexistente" in read_log_tail(previo)
    assert "segunda corrida" in read_log_tail(segundo.log_path)


def test_launch_desde_una_obra_le_pasa_la_obra_a_la_herramienta(monkeypatch):
    from ingro_brand import obras
    obra = obras.crear({"Obra": "Nave Pérez", "Comitente": "Pérez SA"})
    codigo = ("import os, sys; sys.stdout.write(os.environ.get('INGRO_OBRA', '-') + '|' "
              "+ os.environ.get('INGRO_HERRAMIENTA', '-'))")
    con = launch(_modulo(["python", "-c", codigo], id="prueba_obra"), obra)
    con.wait(timeout=20)
    assert read_log_tail(con.log_path) == f"{obra.carpeta}|Prueba"

    # sin obra no se pasa ninguna (aunque el tablero mismo las tenga en su entorno)
    monkeypatch.setenv("INGRO_OBRA", str(obra.carpeta))
    sin = launch(_modulo(["python", "-c", codigo], id="prueba_sin_obra"))
    sin.wait(timeout=20)
    assert read_log_tail(sin.log_path) == "-|-"
