"""Cpn de cubiertas aisladas (CIRSOC 102-2005, Anexo I): interpolación por θ y ζ, zonas locales de la Fig. I.1."""

from __future__ import annotations

from dataclasses import dataclass

from ._tablas import TABLA_I1_VERTIENTE_UNICA, TABLA_I2_DOS_AGUAS

VERTIENTE_UNICA = "vertiente_unica"
DOS_AGUAS = "dos_aguas"
G_CUBIERTA_AISLADA = 0.85                # Anexo I.1: «G se tomará igual a 0,85»
CPN_CENEFA_BARLOVENTO = 1.3              # Anexo I.5
CPN_CENEFA_SOTAVENTO = 0.6
FRACCION_BORDE = 0.10                    # Fig. I.1c: bandas de W/10 y L/10
POSICION_CENTRO_PRESION_VU = 0.3         # Anexo I.4: 0,3·W desde el borde a barlovento (vertiente única)
RANGO_THETA = {VERTIENTE_UNICA: (0.0, 30.0), DOS_AGUAS: (-20.0, 30.0)}
ZONAS = {VERTIENTE_UNICA: ("A", "B", "C"), DOS_AGUAS: ("A", "B", "C", "D")}
FUENTE = {VERTIENTE_UNICA: "Tabla I.1", DOS_AGUAS: "Tabla I.2"}


@dataclass(frozen=True)
class CpnPar:
    """Cpn máximo (positivo, hacia abajo) y mínimo (succión) de una zona."""
    maximo: float
    minimo: float


def _tabla(forma: str):
    try:
        return {VERTIENTE_UNICA: TABLA_I1_VERTIENTE_UNICA, DOS_AGUAS: TABLA_I2_DOS_AGUAS}[forma]
    except KeyError as exc:
        raise ValueError(f"Forma de cubierta aislada inválida: {forma!r}") from exc


def _filas_vecinas(tabla, theta: float):
    angulos = sorted(tabla)
    if theta in tabla:
        return theta, theta
    for a, b in zip(angulos, angulos[1:]):
        if a < theta < b:
            if a < 0 < b:
                raise ValueError(
                    f"θ = {theta:g}° cae entre −{b:g}° y +{b:g}°: la Tabla I.2 no tabula inclinaciones menores que 5° "
                    "(Nota 2: se interpola solo entre valores de igual signo).")
            return a, b
    raise ValueError(f"θ = {theta:g}° fuera del rango de la tabla ({angulos[0]:g}° a {angulos[-1]:g}°).")


def cpn(forma: str, theta: float, zona: str, zeta: float = 0.0, alero_alto: bool = False) -> CpnPar:
    """Cpn máximo y mínimo para la zona («global», «A», «B», «C» o «D»), la inclinación θ y la relación de bloqueo ζ.

    θ intermedios y 0 < ζ < 1 se interpolan linealmente (Nota 1). ``alero_alto`` elige, para ζ = 1 en vertiente única, el
    valor entre paréntesis (bloqueo hacia el alero más alto a sotavento, Nota 2)."""
    if not (0.0 <= zeta <= 1.0):
        raise ValueError("La relación de bloqueo ζ debe estar entre 0 y 1.")
    tabla = _tabla(forma)
    if zona not in ("global",) + ZONAS[forma]:
        raise ValueError(f"La zona {zona!r} no existe en {FUENTE[forma]}.")
    a, b = _filas_vecinas(tabla, theta)

    def valores(th):
        mx, m0, m1, m1b = tabla[th][zona]
        if alero_alto and m1b is not None:
            m1 = m1b
        return mx, m0 + (m1 - m0) * zeta

    va, vb = valores(a), valores(b)
    t = 0.0 if a == b else (theta - a) / (b - a)
    return CpnPar(va[0] + (vb[0] - va[0]) * t, va[1] + (vb[1] - va[1]) * t)


def zonas_locales(forma: str, W: float, L: float) -> dict[str, str]:
    """Descripción geométrica de las zonas locales (Fig. I.1c): W = dimensión en el sentido de la pendiente, L = a lo largo
    del alero / de la cumbrera."""
    d = {"A": "resto de la cubierta",
         "B": f"franjas de {FRACCION_BORDE * L:.2f} m (L/10) en los dos extremos de la longitud L",
         "C": f"franjas de {FRACCION_BORDE * W:.2f} m (W/10) en los bordes laterales"}
    if forma == DOS_AGUAS:
        d["C"] = f"franjas de {FRACCION_BORDE * W:.2f} m (W/10) en los dos bordes exteriores"
        d["D"] = f"franjas de {FRACCION_BORDE * W:.2f} m (W/10) a cada lado de la cumbrera"
    return d
