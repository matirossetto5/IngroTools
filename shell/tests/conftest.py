import os
import sys
from pathlib import Path

_SHELL = Path(__file__).resolve().parent.parent
for ruta in (_SHELL, _SHELL.parent / "shared"):
    if str(ruta) not in sys.path:
        sys.path.insert(0, str(ruta))

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest  # noqa: E402


@pytest.fixture(autouse=True)
def _obras_aisladas(tmp_path, monkeypatch):
    """Las obras y la obra elegida del tablero van a una carpeta temporal (no a Documentos ni a la configuración
    real del usuario), y ningún test hereda una obra del entorno."""
    monkeypatch.setenv("INGRO_OBRAS_DIR", str(tmp_path / "obras"))
    monkeypatch.delenv("INGRO_OBRA", raising=False)
    monkeypatch.delenv("INGRO_HERRAMIENTA", raising=False)
    try:
        from PySide6.QtCore import QSettings
    except ImportError:
        return
    QSettings.setDefaultFormat(QSettings.IniFormat)
    QSettings.setPath(QSettings.IniFormat, QSettings.UserScope, str(tmp_path / "config"))
