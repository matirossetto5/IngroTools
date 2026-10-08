"""Lectura del formulario de Edificio SPRFV (sin Qt): convierte los textos que escribió el
usuario en el ``argparse.Namespace`` que consume el pipeline de ``gui.ejecutar_edificio_sprfv``.

Es la parte de ``gui/gui_edificio.py`` (Tkinter) que no depende de widgets, para poder
probarla sin interfaz. Levanta ``ErrorEntrada`` ante cualquier dato faltante o inválido."""

from __future__ import annotations

import argparse

from gui.ejecutar_edificio_sprfv import ErrorEntrada

CLASIFICACIONES_CON_ABERTURA = {"parcialmente_abierto", "parcialmente_cerrado"}
CAMPOS_GEOMETRICOS = ("cumbrera", "normal_cumbrera", "altura", "theta")

VIENTO_POR_DEFECTO = {
    "v": "45", "exposicion": "C", "clasificacion": "cerrado", "kzt": "1.0", "altitud": "0",
    "ciudad": "(Personalizado)", "categoria_riesgo": "II",
}

VALORES_POR_DEFECTO = {
    "cumbrera": "40", "normal_cumbrera": "20", "altura": "8", "theta": "15", "v": "45",
    "exposicion": "C", "clasificacion": "cerrado", "kzt": "1.0", "altitud": "0",
    "altura_abertura": "", "g": "", "ciudad": "(Personalizado)", "categoria_riesgo": "II",
}


def a_float_o_none(texto: str) -> float | None:
    try:
        return float(texto.strip().replace(",", "."))
    except ValueError:
        return None


def leer_float(valores: dict, clave: str, etiqueta: str) -> float:
    texto = str(valores.get(clave, "")).strip().replace(",", ".")
    try:
        return float(texto)
    except ValueError:
        raise ErrorEntrada(f"«{etiqueta}» no es un número válido: {texto!r}") from None


def leer_float_opcional(valores: dict, clave: str, etiqueta: str) -> float | None:
    texto = str(valores.get(clave, "")).strip().replace(",", ".")
    if texto == "":
        return None
    try:
        return float(texto)
    except ValueError:
        raise ErrorEntrada(f"«{etiqueta}» no es un número válido: {texto!r}") from None


def armar_args(valores: dict) -> argparse.Namespace:
    """Arma los argumentos del pipeline desde los textos del formulario."""
    clasificacion = valores.get("clasificacion", "")
    altura_abertura = None
    if clasificacion in CLASIFICACIONES_CON_ABERTURA:
        altura_abertura = leer_float_opcional(
            valores, "altura_abertura", "Altura de la abertura más alta")
        if altura_abertura is None:
            raise ErrorEntrada(
                "Esta clasificación necesita la altura de la abertura más alta (Art. 2.4.1).")
    return argparse.Namespace(
        cumbrera=leer_float(valores, "cumbrera", "Dimensión paralela a la cumbrera"),
        normal_cumbrera=leer_float(valores, "normal_cumbrera", "Dimensión normal a la cumbrera"),
        altura=leer_float(valores, "altura", "Altura media de cubierta"),
        theta=leer_float(valores, "theta", "Ángulo de cubierta"),
        v=leer_float(valores, "v", "Velocidad básica del viento"),
        exposicion=valores.get("exposicion", ""),
        clasificacion=clasificacion,
        kzt=leer_float(valores, "kzt", "Factor topográfico Kzt"),
        altitud=leer_float(valores, "altitud", "Altitud"),
        altura_abertura=altura_abertura,
        g=leer_float_opcional(valores, "g", "Factor de ráfaga G"),
    )


def mensaje_de_error(exc: ErrorEntrada) -> str:
    return str(exc) + (("\n\n" + exc.sugerencia) if getattr(exc, "sugerencia", None) else "")
