"""
CIRSOC 303-2009, art. C.3.1.1 — Resistencia nominal a flexión de la sección
arriostrada (Procedimiento I: inicio de la fluencia en la sección efectiva).

    Mn = Se · Fy                                          (C.3.1.1-1)

Unidades: en el reglamento Fy va en MPa, Se en cm³ y Mn en kN·m con un factor (10)⁻³.
Acá Fy está en kN/cm² (1 kN/cm² = 10 MPa), así que Se·Fy sale en kN·cm y se divide
por 100.

Se es el módulo de la sección efectiva para la fibra extrema COMPRIMIDA (la que está a
f = Fy, que es la hipótesis de partida del cálculo de anchos efectivos), no el menor de
los dos bordes.

φb = 0,95: alas comprimidas rigidizadas o parcialmente rigidizadas, el único caso
posible acá porque `PerfilCZ` siempre tiene labio (B.4.2).

El Procedimiento II (reserva inelástica) no se usa: exige que la barra no esté sujeta a
pandeo lateral-torsional, y una correa siempre lo está en alguno de los dos sentidos.

Esta resistencia no se verifica sola: la de pandeo lateral-torsional (`verif_ltb.py`)
nunca es mayor (Fc ≤ Fy y φb = 0,90). Es la que el reglamento pide para Mnxo en las
interacciones C.3.3 y C.3.5 y para Mny (eje débil) en C.5.2. El eje débil no tiene un
artículo de pandeo lateral-torsional: los de CIRSOC 303 son para el ala comprimida del
eje fuerte.
"""

from __future__ import annotations

from .dominio import PerfilCZ
from .seccion_calculo import SeccionCalculo

PHI_B_ALA_RIGIDIZADA = 0.95


def modulo_efectivo_fuerte(seccion: SeccionCalculo, lado_comprimido: str, f_diseno: float | None = None) -> float:
    """Se [cm³] de UNA sección en la fibra comprimida ("superior" | "inferior")."""
    p = seccion.efectiva(lado_comprimido, f_diseno).propiedades
    return p.Sx_sup if lado_comprimido == "superior" else p.Sx_inf


def modulo_efectivo_debil(seccion: SeccionCalculo, lado_comprimido: str) -> float:
    """Se [cm³] de UNA sección en la fibra comprimida del eje débil ("izquierda" | "derecha")."""
    p = seccion.efectiva_debil(lado_comprimido).propiedades
    return p.Sy_izq if lado_comprimido == "izquierda" else p.Sy_der


def resistencia_nominal_flexion(seccion: PerfilCZ | SeccionCalculo, lado_comprimido: str) -> float:
    """Mnxo [kN·m], art. C.3.1.1-1, de todas las secciones superpuestas."""
    seccion = SeccionCalculo.de(seccion)
    return seccion.capas * modulo_efectivo_fuerte(seccion, lado_comprimido) * seccion.perfil.acero.Fy / 100.0


def resistencia_nominal_flexion_debil(seccion: PerfilCZ | SeccionCalculo, lado_comprimido: str) -> float:
    """Mny [kN·m], art. C.3.1.1-1 aplicado al eje débil (C.5.2), de todas las secciones superpuestas."""
    seccion = SeccionCalculo.de(seccion)
    return seccion.capas * modulo_efectivo_debil(seccion, lado_comprimido) * seccion.perfil.acero.Fy / 100.0
