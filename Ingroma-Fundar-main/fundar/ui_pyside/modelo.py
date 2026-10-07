"""Lectura tolerante de los campos de entrada para los dibujos en vivo.

Mientras el usuario tipea, los campos pueden estar vacíos o a medio escribir: estas
funciones nunca lanzan, devuelven un valor por defecto. Es lo que hacía la Tkinter
(`_val`, `_excentricidad_actual`) para redibujar sin romper."""

from __future__ import annotations

from ..core.geometria import Base
from ..ui import controlador as ctrl


def valor(campos: dict, clave: str, defecto: float) -> float:
    """Campo numérico (acepta coma decimal) o `defecto` si falta o no se entiende."""
    try:
        return float(str(campos.get(clave, "")).replace(",", "."))
    except ValueError:
        return defecto


def excentricidad(campos: dict, L: float, B: float, bx: float, by: float) -> tuple[float, float]:
    """Corrimiento (pos_x, pos_y) de la columna según el selector de lado/esquina;
    misma lógica que `controlador.construir_columna` (única fuente de verdad).
    (0, 0) si los datos todavía son inválidos."""
    try:
        base_tmp = Base(L=L, B=B, h=valor(campos, "h", 0.5) or 0.1,
                        Df=valor(campos, "Df", 1.0) or 0.1, recubrimiento=0.0)
        col = ctrl.construir_columna(
            {"bx": str(bx), "by": str(by),
             "ecc_lado": campos.get("ecc_lado", "centrada"), "ecc_dist": campos.get("ecc_dist", "")},
            base_tmp)
        return col.pos_x, col.pos_y
    except Exception:  # noqa: BLE001 -- dato a medio escribir: no se dibuja corrido
        return 0.0, 0.0
