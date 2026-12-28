"""Lectura de números escritos por el usuario (con coma o punto decimal), común a la consola, el escritorio y la web."""

from __future__ import annotations

import math


def a_numero(texto: str) -> float | None:
    """El número escrito, o ``None`` si no lo es. «nan» e «inf» los acepta ``float``, pero no son un dato."""
    try:
        numero = float(texto.strip().replace(",", "."))
    except ValueError:
        return None
    return numero if math.isfinite(numero) else None
