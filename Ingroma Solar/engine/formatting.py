"""Formato de números para mostrar en pantalla y en los reportes, con la
convención argentina: punto de miles y coma decimal (1.234,5)."""

from __future__ import annotations


def num(value: float, decimals: int = 0) -> str:
    """`num(6119000)` → '6.119.000'; `num(2.48, 2)` → '2,48'; `num(-0.6, 1)` → '-0,6'."""
    text = f"{value:,.{decimals}f}"
    return text.replace(",", "\x00").replace(".", ",").replace("\x00", ".")
