"""Lectura del formulario de C&R de Edificio (sin Qt): textos -> argumentos de
``gui.ejecutar_edificio_cr.calcular_cr``. Levanta ``ErrorEntrada`` ante datos inválidos."""

from __future__ import annotations

import argparse

from gui.ejecutar_edificio_cr import FORMAS_CUBIERTA, parsear_areas
from gui.ejecutar_edificio_sprfv import ErrorEntrada

from .modelo_edificio import VIENTO_POR_DEFECTO, leer_float

VALORES_POR_DEFECTO = {
    "cumbrera": "40", "normal_cumbrera": "20", "altura": "8", "theta": "15",
    "forma_cubierta": "dos_aguas", "areas": "1, 5, 10, 50",
    **VIENTO_POR_DEFECTO,
}


def armar_args_cr(valores: dict, con_voladizo: bool = False) -> argparse.Namespace:
    forma = valores.get("forma_cubierta", "")
    if forma not in FORMAS_CUBIERTA:
        raise ErrorEntrada(f"Forma de cubierta inválida: {forma!r}")
    return argparse.Namespace(
        cumbrera=leer_float(valores, "cumbrera", "Dimensión paralela a la cumbrera"),
        normal_cumbrera=leer_float(valores, "normal_cumbrera", "Dimensión normal a la cumbrera"),
        altura=leer_float(valores, "altura", "Altura media de cubierta"),
        theta=leer_float(valores, "theta", "Ángulo de cubierta"),
        v=leer_float(valores, "v", "Velocidad básica del viento"),
        exposicion=valores.get("exposicion", ""),
        clasificacion=valores.get("clasificacion", ""),
        kzt=leer_float(valores, "kzt", "Factor topográfico Kzt"),
        altitud=leer_float(valores, "altitud", "Altitud"),
        forma_cubierta=forma,
        con_voladizo=con_voladizo,
        areas=parsear_areas(valores.get("areas", "")),
    )
