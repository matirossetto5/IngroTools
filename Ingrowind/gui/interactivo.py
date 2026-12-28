#!/usr/bin/env python3
"""Modo interactivo del runner de SPRFV de Edificio.

Pensado para arrancarse con doble clic (ver ``Calcular_Edificio.bat``
en la raíz del proyecto) en vez de escribir la línea de comandos de
``ejecutar_edificio_sprfv.py`` a mano. Pregunta cada dato con su valor
por defecto entre corchetes -- apretar Enter sin escribir nada acepta
ese valor por defecto.

No agrega ninguna capacidad de cálculo nueva: arma un
``argparse.Namespace`` equivalente al de la CLI y llama a
``ejecutar_edificio_sprfv.ejecutar`` (mismo pipeline, mismo reporte).
"""

from __future__ import annotations

import argparse
import sys

try:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
except AttributeError:
    pass

from gui.ejecutar_edificio_sprfv import _NOMBRES_CLASIFICACION, ejecutar
from gui.numeros import a_numero


def _pedir_float(mensaje: str, por_defecto: float) -> float:
    while True:
        entrada = input(f"{mensaje} [{por_defecto}]: ").strip()
        if entrada == "":
            return por_defecto
        numero = a_numero(entrada)
        if numero is not None:
            return numero
        print("  -> Ingresá un número válido (podés usar coma o punto decimal).")


def _pedir_opcion(mensaje: str, opciones: list[str], por_defecto: str) -> str:
    lista = "/".join(opciones)
    while True:
        entrada = input(f"{mensaje} ({lista}) [{por_defecto}]: ").strip().lower()
        if entrada == "":
            return por_defecto
        if entrada in opciones:
            return entrada
        print(f"  -> Opción inválida, elegí una de: {lista}.")


def _pedir_float_opcional(mensaje: str) -> float | None:
    entrada = input(f"{mensaje} (Enter para omitir): ").strip()
    if entrada == "":
        return None
    numero = a_numero(entrada)
    if numero is None:
        print("  -> Valor inválido, se omite.")
    return numero


def main() -> int:
    print("=" * 78)
    print("SPRFV de Edificio -- CIRSOC 102-25 -- modo interactivo")
    print("=" * 78)
    print("Apretá Enter en cualquier pregunta para aceptar el valor por defecto.\n")

    cumbrera = _pedir_float("Dimensión de planta paralela a la cumbrera, en m", 40.0)
    normal_cumbrera = _pedir_float("Dimensión de planta normal a la cumbrera, en m", 20.0)
    altura = _pedir_float("Altura media de cubierta h, en m", 8.0)
    theta = _pedir_float("Ángulo de cubierta theta, en grados", 15.0)
    v = _pedir_float("Velocidad básica del viento V, en m/s", 45.0)
    exposicion = _pedir_opcion("Categoría de exposición", ["b", "c", "d"], "c").upper()
    clasificacion = _pedir_opcion(
        "Clasificación de cerramiento", sorted(_NOMBRES_CLASIFICACION), "cerrado"
    )
    kzt = _pedir_float("Factor topográfico Kzt (1,0 = sin efectos topográficos)", 1.0)
    altitud = _pedir_float("Altitud del terreno sobre el nivel del mar, en m", 0.0)

    altura_abertura = None
    if clasificacion in ("parcialmente_abierto", "parcialmente_cerrado"):
        print("\nEsta clasificación necesita la altura de la abertura más alta")
        print("que pueda afectar la presión interna (Art. 2.4.1).")
        while altura_abertura is None:
            altura_abertura = _pedir_float_opcional("Altura de la abertura más alta, en m")
            if altura_abertura is None:
                print("  -> Este dato es obligatorio para esta clasificación, intentá de nuevo.")

    g = _pedir_float_opcional("Forzar un valor de G (Enter para usar 0,85, edificio rígido)")

    args = argparse.Namespace(
        cumbrera=cumbrera,
        normal_cumbrera=normal_cumbrera,
        altura=altura,
        theta=theta,
        v=v,
        exposicion=exposicion,
        clasificacion=clasificacion,
        kzt=kzt,
        altitud=altitud,
        altura_abertura=altura_abertura,
        g=g,
    )

    print()
    resultado = ejecutar(args)
    input("\nPresioná Enter para cerrar...")
    return resultado


if __name__ == "__main__":
    raise SystemExit(main())
