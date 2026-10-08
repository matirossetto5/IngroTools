"""Lectura del formulario de Otras estructuras (sin Qt): textos -> argumentos de
``gui.ejecutar_otras_estructuras.calcular_otras``. Solo se leen los campos de la modalidad elegida."""

from __future__ import annotations

import argparse

from gui.ejecutar_edificio_sprfv import ErrorEntrada
from gui.ejecutar_otras_estructuras import MODOS, parsear_areas

from .modelo_edificio import VIENTO_POR_DEFECTO, leer_float, leer_float_opcional

VALORES_POR_DEFECTO = {
    "modo": "equipos", "h": "10", "areas": "1, 5, 10",
    "B": "30", "L": "40", "Af": "4", "Ar": "6", "A_pared": "8",                       # equipos
    "hp": "1", "forma_cubierta": "dos_aguas", "theta_techo": "3",                     # parapetos / voladizos
    "zona_pared": "4", "cp_superior_sprfv": "",                                       # voladizos
    "hc_he": "0.6",                                                                   # aleros
    **{**VIENTO_POR_DEFECTO, "clasificacion": "abierto"},
}

POR_DEFECTO_DE_MODO = {"equipos": {}, "parapetos": {"clasificacion": "abierto"},
                       "voladizos": {"clasificacion": "cerrado"}, "aleros": {}}

CAMPOS_DE_MODO = {
    "equipos": ("B", "L", "Af", "Ar", "A_pared"),
    "parapetos": ("hp", "clasificacion", "forma_cubierta", "theta_techo", "areas"),
    "voladizos": ("forma_cubierta", "theta_techo", "zona_pared", "clasificacion",
                  "cp_superior_sprfv", "areas"),
    "aleros": ("hc_he", "areas"),
}
CHECKS_DE_MODO = {"voladizos": ("con_voladizo", "volumen_interno"), "aleros": ("interpolar",)}


def armar_args_otras(valores: dict, checks: dict | None = None) -> argparse.Namespace:
    checks = checks or {}
    modo = valores.get("modo", "")
    if modo not in MODOS:
        raise ErrorEntrada(f"Modalidad inválida: {modo!r}")
    usa = CAMPOS_DE_MODO[modo]

    def num(clave, etiqueta, defecto=1.0):
        return leer_float(valores, clave, etiqueta) if clave in usa else defecto

    return argparse.Namespace(
        modo=modo,
        h=leer_float(valores, "h", "Altura h"),
        v=leer_float(valores, "v", "Velocidad básica del viento"),
        exposicion=valores.get("exposicion", ""),
        kzt=leer_float(valores, "kzt", "Factor topográfico Kzt"),
        altitud=leer_float(valores, "altitud", "Altitud"),
        areas=parsear_areas(valores.get("areas", "")) if "areas" in usa else [1.0],
        B=num("B", "Ancho del edificio B"), L=num("L", "Largo del edificio L"),
        Af=num("Af", "Área Af"), Ar=num("Ar", "Área Ar"),
        A_pared=leer_float_opcional(valores, "A_pared", "Área de la pared del equipo")
        if "A_pared" in usa else None,
        hp=num("hp", "Altura del parapeto hp"),
        clasificacion=valores.get("clasificacion", "abierto"),
        forma_cubierta=valores.get("forma_cubierta", "dos_aguas"),
        theta_techo=num("theta_techo", "Ángulo del techo θ", 0.0),
        zona_pared=valores.get("zona_pared", "4"),
        con_voladizo=bool(checks.get("con_voladizo", True)),
        volumen_interno=bool(checks.get("volumen_interno", False)),
        cp_superior_sprfv=leer_float_opcional(valores, "cp_superior_sprfv", "Cp superior")
        if "cp_superior_sprfv" in usa else None,
        hc_he=num("hc_he", "Relación hc/he", 0.0),
        interpolar=bool(checks.get("interpolar", False)),
    )
