"""Mensajes de error para el usuario: pydantic los escribe en inglés y con el nombre interno del campo."""

from __future__ import annotations

from collections.abc import Mapping

from pydantic import ValidationError

from engine.formatting import num_trim

_LIMITS = {"greater_than": ("mayor que", "gt"), "greater_than_equal": ("mayor o igual que", "ge"),
           "less_than": ("menor que", "lt"), "less_than_equal": ("menor o igual que", "le")}


def describe_error(exc: Exception, labels: Mapping[str, str] | None = None) -> str:
    """Qué corregir, un problema por renglón. `labels` traduce el nombre interno de cada campo al de la pantalla."""
    if not isinstance(exc, ValidationError):
        return str(exc)
    lines = []
    for error in exc.errors():
        field = str(error["loc"][-1]) if error["loc"] else ""
        kind, context = error["type"], error.get("ctx", {})
        if kind in _LIMITS:
            text, key = _LIMITS[kind]
            message = f"tiene que ser {text} {num_trim(float(context[key]), 3)}"
        elif kind == "value_error":  # lo escribió el modelo, ya en español
            message = str(context.get("error") or error["msg"]).removeprefix("Value error, ")
        elif kind in ("string_too_short", "missing"):
            message = "falta completarlo"
        else:
            message = "el valor no es válido"
        label = (labels or {}).get(field, field)
        lines.append(f"{label}: {message}" if label else message)
    return "\n".join(dict.fromkeys(lines))
