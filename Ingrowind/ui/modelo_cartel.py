"""Lectura del formulario de Cartel (sin Qt): textos -> argumentos de
``gui.ejecutar_cartel.calcular_cartel``. Levanta ``ErrorEntrada`` ante datos inválidos."""

from __future__ import annotations

import argparse

from .modelo_edificio import (
    VIENTO_POR_DEFECTO,
    leer_float,
    leer_float_opcional,
)

VALORES_POR_DEFECTO = {
    "ancho": "10", "altura_cartel": "3", "altura_superior": "8", "epsilon": "1",
    "espesor": "", "g": "",
    **{k: v for k, v in VIENTO_POR_DEFECTO.items() if k != "clasificacion"},
}


def armar_args_cartel(valores: dict, caras_cerradas: bool = False) -> argparse.Namespace:
    return argparse.Namespace(
        ancho=leer_float(valores, "ancho", "Ancho del cartel B"),
        altura_cartel=leer_float(valores, "altura_cartel", "Altura del cartel s"),
        altura_superior=leer_float(valores, "altura_superior", "Altura del borde superior h"),
        v=leer_float(valores, "v", "Velocidad básica del viento"),
        exposicion=valores.get("exposicion", ""),
        kzt=leer_float(valores, "kzt", "Factor topográfico Kzt"),
        altitud=leer_float(valores, "altitud", "Altitud"),
        g=leer_float_opcional(valores, "g", "Factor de ráfaga G"),
        epsilon=leer_float(valores, "epsilon", "Relación de solidez ε"),
        caras_cerradas=caras_cerradas,
        espesor=leer_float_opcional(valores, "espesor", "Espesor t"),
    )
