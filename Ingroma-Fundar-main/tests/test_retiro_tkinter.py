"""Guardas del retiro de la interfaz Tkinter: nada del programa depende de ella ni de su carpeta."""

import os
import subprocess
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent


def test_el_logo_del_pdf_existe():
    """El PDF toma el isologo de la marca común (`ingro_brand`) y, si falta, sale SIN logo y sin avisar: este test
    evita que una mudanza de carpetas lo pierda en silencio."""
    from fundar.reporte import comun  # noqa: F401 -- agrega shared/ al path
    from ingro_brand.memoria.documento_pdf import _logo
    assert _logo() is not None


def test_la_carpeta_ui_de_tkinter_ya_no_existe_y_nadie_importa_tkinter():
    assert not (RAIZ / "fundar" / "ui").exists()
    usan_tk = [str(p.relative_to(RAIZ)) for p in (RAIZ / "fundar").rglob("*.py")
               if "import tkinter" in p.read_text(encoding="utf-8", errors="ignore")
               or "from tkinter" in p.read_text(encoding="utf-8", errors="ignore")]
    assert usan_tk == []


def test_el_nucleo_y_la_interfaz_funcionan_sin_tkinter():
    pytest.importorskip("PySide6")
    codigo = (
        "import sys; sys.modules['tkinter'] = None; sys.modules['matplotlib.backends.backend_tkagg'] = None\n"
        "sys.path.insert(0, '../shared')\n"
        "from PySide6.QtWidgets import QApplication\n"
        "app = QApplication([])\n"
        "from fundar import controlador\n"
        "from fundar.ui_pyside.inicio import PantallaInicio\n"
        "from fundar.ui_pyside.main_window import MainWindow\n"
        "w = MainWindow(); print('ok', w.tabs.count())\n"
    )
    r = subprocess.run([sys.executable, "-c", codigo], capture_output=True, text=True, timeout=180, cwd=RAIZ,
                       env={**os.environ, "QT_QPA_PLATFORM": "offscreen", "MPLBACKEND": "Agg"})
    assert r.returncode == 0 and "ok 5" in r.stdout, r.stderr[-800:]


def test_run_ui_es_un_alias_del_lanzador_qt():
    import importlib.util
    spec = importlib.util.spec_from_file_location("run_ui_alias", RAIZ / "run_ui.py")
    texto = (RAIZ / "run_ui.py").read_text(encoding="utf-8")
    assert "from run_ui_qt import principal" in texto and "tkinter" not in texto.replace("Tkinter", "")
    assert spec is not None
