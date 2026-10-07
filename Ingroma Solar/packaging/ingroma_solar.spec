# -*- mode: python ; coding: utf-8 -*-
"""Spec de PyInstaller para empaquetar la app de escritorio (Etapa 12).

Uso (desde la raíz del repo, con el entorno virtual activado e
instalado con el extra `build`):

    pyinstaller packaging\\ingroma_solar.spec --noconfirm --clean

Genera `dist/IngromaSolar/` (modo onedir: más rápido de arrancar que un
único .exe y es el formato que espera `installer.iss`)."""

import os

from PyInstaller.utils.hooks import collect_data_files

APP_NAME = "IngromaSolar"
ROOT = os.path.abspath(os.path.join(SPECPATH, ".."))

# pvlib trae embebidas las bases CEC/Sandia de paneles e inversores
# (Etapa 2) como archivos CSV que PyInstaller no detecta automáticamente.
datas = collect_data_files("pvlib")

# Marca común de la plataforma (shared/ingro_brand): el paquete se importa
# desde `shared/` y sus assets + QSS no los detecta PyInstaller solos.
SHARED = os.path.abspath(os.path.join(ROOT, "..", "shared"))
datas += [
    (os.path.join(SHARED, "ingro_brand", "assets"), os.path.join("ingro_brand", "assets")),
    (os.path.join(SHARED, "ingro_brand", "style.qss"), "ingro_brand"),
]

a = Analysis(
    [os.path.join(ROOT, "ui", "app.py")],
    pathex=[ROOT, SHARED],
    binaries=[],
    datas=datas,
    hiddenimports=[],
    hookspath=[],
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name=APP_NAME,
    debug=False,
    strip=False,
    upx=False,
    console=False,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name=APP_NAME,
)
