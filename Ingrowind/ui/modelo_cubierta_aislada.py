"""Lectura del formulario de Cubierta aislada (sin Qt): textos -> argumentos de
``gui.ejecutar_cubierta_aislada.calcular_cubierta_aislada``."""

from __future__ import annotations

import argparse

from gui.ejecutar_cubierta_aislada import FORMAS, parsear_areas
from gui.ejecutar_edificio_sprfv import ErrorEntrada

from .modelo_edificio import VIENTO_POR_DEFECTO, leer_float, leer_float_opcional

VALORES_POR_DEFECTO = {
    "L": "12", "B": "20", "h": "5", "theta": "15", "forma": "dos_aguas",
    "areas": "1, 5, 10, 50", "g": "",
    **{k: v for k, v in VIENTO_POR_DEFECTO.items() if k != "clasificacion"},
}


def armar_args_cubierta_aislada(valores: dict, bloqueo: bool = False) -> argparse.Namespace:
    forma = valores.get("forma", "")
    if forma not in FORMAS:
        raise ErrorEntrada(f"Forma de cubierta inválida: {forma!r}")
    return argparse.Namespace(
        L=leer_float(valores, "L", "Dimensión normal a la cumbrera L"),
        B=leer_float(valores, "B", "Dimensión paralela a la cumbrera B"),
        h=leer_float(valores, "h", "Altura media h"),
        theta=leer_float(valores, "theta", "Ángulo de cubierta"),
        forma=forma, bloqueo=bloqueo,
        v=leer_float(valores, "v", "Velocidad básica del viento"),
        exposicion=valores.get("exposicion", ""),
        kzt=leer_float(valores, "kzt", "Factor topográfico Kzt"),
        altitud=leer_float(valores, "altitud", "Altitud"),
        g=leer_float_opcional(valores, "g", "Factor de ráfaga G"),
        areas=parsear_areas(valores.get("areas", "")),
    )
