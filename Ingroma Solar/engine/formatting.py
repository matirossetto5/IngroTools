"""Números con la convención argentina, punto de miles y coma decimal (1.234,5):
cómo se muestran en pantalla y en los reportes, y cómo se leen los que escribe el usuario."""

from __future__ import annotations

import math
import re


def num(value: float, decimals: int = 0, plus: bool = False) -> str:
    """`num(6119000)` → '6.119.000'; `num(2.48, 2)` → '2,48'; `num(-0.6, 1)` → '-0,6'.
    Con `plus`, los positivos llevan el signo: `num(3, 1, plus=True)` → '+3,0'."""
    text = f"{value:{'+' if plus else ''},.{decimals}f}"
    if not text.strip("-0.,"):  # -0,04 con un decimal es «0,0», no «-0,0»
        text = text.lstrip("-")
    return text.replace(",", "\x00").replace(".", ",").replace("\x00", ".")


def num_trim(value: float, decimals: int = 1) -> str:
    """Como `num`, sin los decimales que son cero: calibres y secciones (`16`, `2,5`, `0,85`)."""
    text = num(value, decimals)
    return text.rstrip("0").rstrip(",") if "," in text else text


def parse_number(text: str, lone_separator_is_decimal: bool = False) -> float:
    """Acepta `1234.56`, `1.234,56`, `1,234.56` y símbolos de moneda.

    Con un solo separador y tres dígitos detrás (`1.234`) el número es ambiguo: en una
    factura son miles y así se lee; en un registro de potencia o energía por intervalo
    es un decimal, y para eso está `lone_separator_is_decimal`."""
    cleaned = re.sub(r"[^\d,.\-]", "", text)
    if not cleaned or cleaned in {"-", ",", "."}:
        raise ValueError(f"'{text}' no es un número")
    if "," in cleaned and "." in cleaned:
        decimal = "," if cleaned.rfind(",") > cleaned.rfind(".") else "."
        thousands = "." if decimal == "," else ","
        cleaned = cleaned.replace(thousands, "").replace(decimal, ".")
    elif lone_separator_is_decimal and cleaned.count(",") + cleaned.count(".") == 1:
        cleaned = cleaned.replace(",", ".")
    elif "," in cleaned:
        head, _, tail = cleaned.rpartition(",")
        # "1,234" con 3 dígitos tras la coma y parte entera no nula es miles; el resto, decimal.
        thousands = cleaned.count(",") > 1 or (len(tail) == 3 and head.lstrip("-") not in {"", "0"})
        cleaned = head.replace(",", "") + tail if thousands else head + "." + tail
    elif cleaned.count(".") > 1:
        cleaned = cleaned.replace(".", "")
    elif "." in cleaned:
        head, _, tail = cleaned.partition(".")
        # "98.500" (3 dígitos tras el punto, parte entera no nula) es miles en formato es-AR.
        if len(tail) == 3 and head.lstrip("-") not in {"", "0"}:
            cleaned = head + tail
    return float(cleaned)


def read_number(text: str, lone_separator_is_decimal: bool = False) -> float | None:
    """Lo escrito en un campo libre (filtros, celdas), o `None` si está vacío o no es un número."""
    if not re.fullmatch(r"\s*[-+]?[\d.,\s]*\d[\d.,\s]*", text):
        return None
    try:
        value = parse_number(text, lone_separator_is_decimal)
    except ValueError:
        return None
    return value if math.isfinite(value) else None
