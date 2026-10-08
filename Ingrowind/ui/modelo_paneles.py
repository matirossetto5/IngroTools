"""Lectura del formulario de Paneles solares (sin Qt): textos -> argumentos de
``gui.ejecutar_paneles_solares.calcular_paneles``. Levanta ``ErrorEntrada`` ante datos inválidos."""

from __future__ import annotations

import argparse

from gui.ejecutar_edificio_cr import FORMAS_CUBIERTA
from gui.ejecutar_paneles_solares import MODOS, parsear_areas
from gui.ejecutar_edificio_sprfv import ErrorEntrada

from .modelo_edificio import VIENTO_POR_DEFECTO, leer_float, leer_float_opcional

VALORES_POR_DEFECTO = {
    "modo": "techo_inclinado", "h": "10", "areas": "1, 5, 10, 50",
    # techo
    "theta_techo": "3", "omega": "10", "WL": "40", "WS": "20", "Lp": "2", "hpt": "0.5", "h2": "0.6",
    "d0": "6", "d1": "", "d2": "", "forma_cubierta": "dos_aguas",
    # terreno
    "Lc": "3", "Wg": "30", "S": "7", "Sp": "0.03", "SL": "0.5", "ST": "10", "filas": "4",
    **{k: v for k, v in VIENTO_POR_DEFECTO.items() if k != "clasificacion"},
}

# Valores que cambian al pasar de una modalidad a otra (los demás se conservan).
POR_DEFECTO_DE_MODO = {
    "techo_inclinado": {"h": "10", "omega": "10", "h2": "0.6"},
    "techo_paralelo": {"h": "10", "omega": "1", "h2": "0.2"},
    "terreno": {"h": "1.8", "omega": "10"},
}

CAMPOS_DE_MODO = {
    "techo_inclinado": ("theta_techo", "omega", "WL", "WS", "Lp", "hpt", "h2", "d0", "d1", "d2"),
    "techo_paralelo": ("forma_cubierta", "theta_techo", "omega", "h2", "d0", "d1", "d2"),
    "terreno": ("omega", "Lc", "Wg", "S", "Sp", "SL", "ST", "filas"),
}


def armar_args_paneles(valores: dict, dentro_1_5_lp: bool = True,
                       con_voladizo: bool = False) -> argparse.Namespace:
    modo = valores.get("modo", "")
    if modo not in MODOS:
        raise ErrorEntrada(f"Modalidad inválida: {modo!r}")
    usa = CAMPOS_DE_MODO[modo]

    def num(clave, etiqueta, default=0.0):
        return leer_float(valores, clave, etiqueta) if clave in usa else default

    def opc(clave, etiqueta):
        return leer_float_opcional(valores, clave, etiqueta) if clave in usa else None

    filas = num("filas", "Número de filas", 0.0)
    if filas != int(filas):
        raise ErrorEntrada("«Número de filas» debe ser un entero.")
    forma = valores.get("forma_cubierta", "")
    if modo == "techo_paralelo" and forma not in FORMAS_CUBIERTA:
        raise ErrorEntrada(f"Forma de cubierta inválida: {forma!r}")
    return argparse.Namespace(
        modo=modo,
        h=leer_float(valores, "h", "Altura h"),
        v=leer_float(valores, "v", "Velocidad básica del viento"),
        exposicion=valores.get("exposicion", ""),
        kzt=leer_float(valores, "kzt", "Factor topográfico Kzt"),
        altitud=leer_float(valores, "altitud", "Altitud"),
        areas=parsear_areas(valores.get("areas", "")),
        omega=num("omega", "Ángulo ω del panel"),
        theta_techo=num("theta_techo", "Ángulo θ del techo"),
        WL=num("WL", "Largo del edificio WL", 1.0), WS=num("WS", "Ancho del edificio WS", 1.0),
        Lp=num("Lp", "Cuerda del panel Lp", 1.0), hpt=num("hpt", "Altura del parapeto hpt"),
        h2=num("h2", "Altura h2"),
        d0=opc("d0", "Distancia d0"), d1=opc("d1", "Distancia d1"), d2=opc("d2", "Distancia d2"),
        dentro_1_5_lp=dentro_1_5_lp, forma_cubierta=forma or "dos_aguas", con_voladizo=con_voladizo,
        Lc=num("Lc", "Cuerda Lc", 1.0), Wg=num("Wg", "Ancho del conjunto Wg", 1.0),
        S=num("S", "Separación entre filas S", 1.0), Sp=num("Sp", "Huelgo Sp"),
        SL=num("SL", "SL"), ST=num("ST", "ST"), filas=int(filas),
    )
