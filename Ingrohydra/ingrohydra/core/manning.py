"""
Ecuacion de Manning para flujo en canales y conductos.

    Q = (1/n) * A * R^(2/3) * S^(1/2)          [m3/s]
    V = (1/n) * R^(2/3) * S^(1/2)              [m/s]

donde:
    A = area hidraulica (seccion transversal del flujo)   [m2]
    P = perimetro mojado                                    [m]
    R = A / P = radio hidraulico                            [m]
    S = pendiente longitudinal (energia)                    [m/m]
    n = coeficiente de rugosidad de Manning                 [-]

Es la formula base de todo el modulo hidraulico: la usan tanto los canales
abiertos (canaletas) como los conductos a seccion llena o parcial.

Referencia: Chow, "Hidraulica de Canales Abiertos". Sistema metrico
(coeficiente 1.0; en sistema ingles seria 1.486).
"""

from __future__ import annotations


def velocidad(radio_hidraulico: float, pendiente: float, n: float) -> float:
    """Velocidad media de Manning [m/s].

    V = (1/n) * R^(2/3) * S^(1/2)
    """
    _validar(radio_hidraulico, pendiente, n)
    return (1.0 / n) * (radio_hidraulico ** (2.0 / 3.0)) * (pendiente ** 0.5)


def caudal(area: float, radio_hidraulico: float, pendiente: float, n: float,
           factor: float = 1.0) -> float:
    """Caudal de Manning [m3/s].

    Q = factor * (1/n) * A * R^(2/3) * S^(1/2)

    `factor` es un coeficiente adimensional opcional (por defecto 1.0) para
    aplicar una reduccion de capacidad por seguridad o llenado parcial.
    La planilla original aplicaba 0.5 al canal rectangular; se deja explicito
    para no ocultarlo dentro del calculo.
    """
    if area < 0:
        raise ValueError("El area hidraulica no puede ser negativa.")
    return factor * area * velocidad(radio_hidraulico, pendiente, n)


def _validar(radio_hidraulico: float, pendiente: float, n: float) -> None:
    if radio_hidraulico <= 0:
        raise ValueError("El radio hidraulico debe ser mayor que cero.")
    if pendiente <= 0:
        raise ValueError("La pendiente S debe ser mayor que cero.")
    if n <= 0:
        raise ValueError("El coeficiente de Manning n debe ser mayor que cero.")
