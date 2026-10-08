"""Lectura del formulario de Silos y tanques (sin Qt): textos -> argumentos de
``gui.ejecutar_silos_tanques.calcular_silo``."""

from __future__ import annotations

import argparse

from gui.ejecutar_silos_tanques import parsear_areas

from .modelo_edificio import VIENTO_POR_DEFECTO, leer_float, leer_float_opcional

VALORES_POR_DEFECTO = {
    "D": "10", "H": "15", "h": "16", "C": "0", "theta": "5", "s": "", "caso_pared": "A",
    "areas": "1, 10, 50", "g": "",
    **{k: v for k, v in VIENTO_POR_DEFECTO.items() if k != "clasificacion"},
}


def armar_args_silo(valores: dict, abierto: bool = False) -> argparse.Namespace:
    return argparse.Namespace(
        D=leer_float(valores, "D", "Diámetro D"),
        H=leer_float(valores, "H", "Altura de la pared H"),
        h=leer_float(valores, "h", "Altura total h"),
        C=leer_float(valores, "C", "Separación del fondo al suelo C"),
        theta=0.0 if abierto else leer_float(valores, "theta", "Ángulo de la cubierta θ"),
        abierto=abierto,
        s=leer_float_opcional(valores, "s", "Espaciamiento s"),
        caso_pared=valores.get("caso_pared", "A"),
        v=leer_float(valores, "v", "Velocidad básica del viento"),
        exposicion=valores.get("exposicion", ""),
        kzt=leer_float(valores, "kzt", "Factor topográfico Kzt"),
        altitud=leer_float(valores, "altitud", "Altitud"),
        g=leer_float_opcional(valores, "g", "Factor de ráfaga G"),
        areas=parsear_areas(valores.get("areas", "")),
    )
