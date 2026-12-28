"""Coeficientes de fuerza, Cf, de paredes libres llenas y carteles
libres llenos.

Fuente normativa: CIRSOC 102-25, Cap. 4, Art. 4.4.1, Figura 4.4-1
"Coeficientes de fuerza (Cf) - Paredes libres llenas y carteles libres
llenos" (págs. Cap.4-121/122 del PDF, verificada renderizando ambas
páginas como imagen a 250 dpi).

La figura define dos familias de casos de carga (Nota 2):
- **Casos A y B** (s/h < 1 o s/h = 1): una única fuerza resultante,
  aplicada en el centro geométrico (Caso A) o excéntrica 0,2*B hacia
  barlovento (Caso B). Ambos casos usan la MISMA tabla de Cf (2D: s/h x
  B/s).
- **Caso C** (obligatorio además de A/B cuando B/s >= 2): fuerzas
  regionales, una por franja de ancho 's' medida desde el borde de
  barlovento, más una franja final "Resto". Tabla separada por franja
  (región) y B/s.

FLAG de modelado (no resuelto por el reglamento): la tabla de Caso C
tiene dos sub-tablas con estructura de bandas DISTINTA a cada lado de
un hueco sin datos:
- B/s en [2, 10]: bandas {0-s, s-2s, 2s-3s, 3s-10s}.
- B/s en {13, >=45}: bandas más finas {0-s, s-2s, 2s-3s, 3s-4s, 4s-5s,
  5s-10s, >10s}.
La Nota 4 permite "interpolación lineal para valores de B/s... distintos
de los mostrados", pero no hay una interpolación razonable entre 10 y 13
porque las bandas no coinciden (p. ej. la banda "3s-10s" de un lado no
tiene equivalente directo del otro). Este módulo expone dos funciones
separadas (``cf_caso_c_banda_baja`` para B/s en [2,10],
``cf_caso_c_banda_alta`` para B/s en [13,+inf)) y levanta ValueError
para 10 < B/s < 13 en vez de inventar una interpolación cruzada.

Las reducciones opcionales (porosidad, esquina de retorno, caras
cerradas, excentricidad alternativa) se exponen como funciones
independientes, NO aplicadas automáticamente dentro de las funciones de
Cf -- mismo criterio que ``factor_reduccion_area`` del Bloque 1e
(edificio_sprfv.coeficientes_presion): queda a cargo de quien ensambla
el cálculo decidir cuándo corresponde aplicarlas.
"""

from __future__ import annotations

from enum import Enum

# --- Casos A y B: tabla 2D de Cf (Nota 2, coeficientes de fuerza) ---------

_S_H_FILAS: list[float] = [0.16, 0.2, 0.3, 0.5, 0.7, 0.9, 1.0]
"""Filas de la tabla Caso A/B, de menor a mayor s/h (el reglamento las
lista de mayor a menor; se invierten acá para interpolar en orden
creciente)."""

_B_S_COLUMNAS_AB: list[float] = [0.05, 0.1, 0.2, 0.5, 1.0, 2.0, 4.0, 5.0, 10.0, 20.0, 30.0, 45.0]

_TABLA_CASO_AB: list[list[float]] = [
    # s/h=0.16 (<=0.16)
    [1.95, 1.90, 1.85, 1.85, 1.80, 1.80, 1.85, 1.85, 1.85, 1.90, 1.90, 1.95],
    # s/h=0.2
    [1.95, 1.90, 1.85, 1.80, 1.80, 1.80, 1.80, 1.80, 1.85, 1.90, 1.90, 1.95],
    # s/h=0.3
    [1.95, 1.90, 1.85, 1.80, 1.80, 1.80, 1.80, 1.80, 1.80, 1.85, 1.85, 1.85],
    # s/h=0.5
    [1.95, 1.85, 1.80, 1.75, 1.75, 1.70, 1.70, 1.70, 1.70, 1.70, 1.70, 1.75],
    # s/h=0.7
    [1.90, 1.85, 1.75, 1.70, 1.65, 1.60, 1.60, 1.55, 1.55, 1.55, 1.55, 1.55],
    # s/h=0.9
    [1.85, 1.75, 1.70, 1.60, 1.55, 1.50, 1.45, 1.45, 1.40, 1.40, 1.40, 1.40],
    # s/h=1.0
    [1.80, 1.70, 1.65, 1.55, 1.45, 1.40, 1.35, 1.35, 1.30, 1.30, 1.30, 1.30],
]


def _interpolar_1d(x: float, xs: list[float], ys: list[float]) -> float:
    if x <= xs[0]:
        return ys[0]
    if x >= xs[-1]:
        return ys[-1]
    for x0, x1, y0, y1 in zip(xs, xs[1:], ys, ys[1:]):
        if x0 <= x <= x1:
            t = (x - x0) / (x1 - x0)
            return y0 + t * (y1 - y0)
    raise AssertionError("x fuera de rango no contemplado")  # pragma: no cover


def cf_caso_ab(s_h: float, b_s: float) -> float:
    """Cf para Casos A y B (Fig. 4.4-1), por interpolación bilineal en
    s/h y B/s (Nota 4). Fuera del rango tabulado, se usa el valor del
    extremo (sin extrapolar).
    """

    if s_h <= 0 or b_s <= 0:
        raise ValueError("s_h y b_s deben ser positivos.")

    filas_interpoladas = [
        _interpolar_1d(b_s, _B_S_COLUMNAS_AB, fila) for fila in _TABLA_CASO_AB
    ]
    return _interpolar_1d(s_h, _S_H_FILAS, filas_interpoladas)


# --- Caso C: fuerzas regionales cerca del borde de barlovento ------------


class RegionCasoC(Enum):
    """Franja (banda de distancia horizontal desde el borde de
    barlovento, en múltiplos de s) del Caso C, Fig. 4.4-1."""

    DE_0_A_S = "0-s"
    DE_S_A_2S = "s-2s"
    DE_2S_A_3S = "2s-3s"
    DE_3S_A_10S = "3s-10s"
    """Solo válida para B/s en [2, 10] (``cf_caso_c_banda_baja``)."""
    DE_3S_A_4S = "3s-4s"
    DE_4S_A_5S = "4s-5s"
    DE_5S_A_10S = "5s-10s"
    MAYOR_A_10S = ">10s"
    """Estas últimas 4 bandas finas solo son válidas para B/s en
    {13, >=45} (``cf_caso_c_banda_alta``)."""


_B_S_COLUMNAS_C_BAJA: list[float] = [2.0, 3.0, 4.0, 5.0, 6.0, 7.0, 8.0, 9.0, 10.0]

_TABLA_CASO_C_BAJA: dict[RegionCasoC, list[float | None]] = {
    RegionCasoC.DE_0_A_S: [2.25, 2.60, 2.90, 3.10, 3.30, 3.40, 3.55, 3.65, 3.75],
    RegionCasoC.DE_S_A_2S: [1.50, 1.70, 1.90, 2.00, 2.15, 2.25, 2.30, 2.35, 2.45],
    RegionCasoC.DE_2S_A_3S: [None, 1.15, 1.30, 1.45, 1.55, 1.65, 1.70, 1.75, 1.85],
    RegionCasoC.DE_3S_A_10S: [None, None, 1.10, 1.05, 1.05, 1.05, 1.05, 1.00, 0.95],
}
"""Celdas ``None``: la banda no existe para ese B/s (el cartel no llega
a esa distancia). Ver Fig. 4.4-1, CASO C -- celdas sombreadas."""

_B_S_DESDE_REDUCCION_ESQUINA = 5.0
"""B/s a partir del cual la banda '0 a s' está marcada con '*' en las dos
tablas del Caso C (ver ``factor_esquina_de_retorno``)."""


def lleva_reduccion_por_esquina(b_s: float, region: RegionCasoC) -> bool:
    """True si la celda del Caso C lleva '*' en la Fig. 4.4-1."""

    return region is RegionCasoC.DE_0_A_S and b_s >= _B_S_DESDE_REDUCCION_ESQUINA

_B_S_COLUMNAS_C_ALTA: list[float] = [13.0, 45.0]
"""45.0 representa la columna '>=45' (última columna tabulada; para
B/s > 45 se usa el mismo valor, sin extrapolar)."""

_TABLA_CASO_C_ALTA: dict[RegionCasoC, list[float]] = {
    RegionCasoC.DE_0_A_S: [4.00, 4.30],
    RegionCasoC.DE_S_A_2S: [2.60, 2.55],
    RegionCasoC.DE_2S_A_3S: [2.00, 1.95],
    RegionCasoC.DE_3S_A_4S: [1.50, 1.85],
    RegionCasoC.DE_4S_A_5S: [1.35, 1.85],
    RegionCasoC.DE_5S_A_10S: [0.90, 1.10],
    RegionCasoC.MAYOR_A_10S: [0.55, 0.55],
}

def cf_caso_c_banda_baja(b_s: float, region: RegionCasoC) -> float:
    """Cf para Caso C, B/s en [2, 10] (Fig. 4.4-1). Interpolación
    lineal en B/s (Nota 4); la región/banda no se interpola (es una
    franja física discreta, no un punto continuo).

    Levanta ValueError si la banda no existe para el B/s pedido (celda
    sombreada de la tabla, p. ej. banda '2s-3s' con B/s=2) o si
    ``region`` es una de las bandas finas EXCLUSIVAS de
    ``cf_caso_c_banda_alta`` (3s-4s, 4s-5s, 5s-10s, >10s). Las bandas
    0-s/s-2s/2s-3s son comunes a ambas tablas.
    """

    if region not in _TABLA_CASO_C_BAJA:
        raise ValueError(f"{region} solo es válida para B/s en {{13, >=45}} (cf_caso_c_banda_alta).")
    if not (2.0 <= b_s <= 10.0):
        raise ValueError("b_s debe estar en [2, 10] para esta tabla (usar cf_caso_c_banda_alta si b_s>=13).")

    valores = _TABLA_CASO_C_BAJA[region]

    # Coincidencia exacta con una columna tabulada: no requiere que la
    # columna vecina también esté definida.
    for columna, valor in zip(_B_S_COLUMNAS_C_BAJA, valores):
        if b_s == columna:
            if valor is None:
                raise ValueError(
                    f"La banda {region} no está definida para B/s={b_s} "
                    "(el cartel no alcanza esa distancia desde el borde de barlovento)."
                )
            return valor

    # Interpolación: encontrar el tramo de columnas donde ambas celdas
    # están definidas.
    for c0, c1, v0, v1 in zip(_B_S_COLUMNAS_C_BAJA, _B_S_COLUMNAS_C_BAJA[1:], valores, valores[1:]):
        if c0 <= b_s <= c1:
            if v0 is None or v1 is None:
                raise ValueError(
                    f"La banda {region} no está definida para B/s={b_s} "
                    "(el cartel no alcanza esa distancia desde el borde de barlovento)."
                )
            t = (b_s - c0) / (c1 - c0)
            return v0 + t * (v1 - v0)
    raise AssertionError("b_s fuera de rango no contemplado")  # pragma: no cover


def cf_caso_c_banda_alta(b_s: float, region: RegionCasoC) -> float:
    """Cf para Caso C, B/s en [13, +inf) (Fig. 4.4-1, columnas 13 y
    >=45). Interpolación lineal entre 13 y 45; por encima de 45 se usa
    el valor de B/s=45 (sin extrapolar, Nota 4 no cubre ese tramo).
    """

    if region not in _TABLA_CASO_C_ALTA:
        raise ValueError(f"{region} no está definida en la tabla de B/s alto (usar cf_caso_c_banda_baja).")
    if b_s < 13.0:
        raise ValueError(
            "b_s debe ser >= 13 para esta tabla. El reglamento no define el tramo 10 < B/s < 13 "
            "(bandas de región distintas a cada lado, ver FLAG en el docstring del módulo)."
        )

    v13, v45 = _TABLA_CASO_C_ALTA[region]
    return _interpolar_1d(b_s, _B_S_COLUMNAS_C_ALTA, [v13, v45])


def requiere_caso_c(b_s: float) -> bool:
    """Nota 2, Fig. 4.4-1: el Caso C es obligatorio (además de A/B)
    cuando B/s >= 2."""

    return b_s >= 2.0


# --- Reducciones opcionales (no aplicadas automáticamente) ---------------


def factor_reduccion_porosidad(epsilon: float) -> float:
    """Nota 1: para carteles llenos con aberturas (<30% del área
    bruta, siguen clasificando como "llenos"), factor de reducción de
    Cf: (1 - (1-epsilon)^1.5), con epsilon = área sólida / área bruta.
    """

    if not (0.0 <= epsilon <= 1.0):
        raise ValueError("epsilon debe estar en [0, 1].")
    return 1.0 - (1.0 - epsilon) ** 1.5


_LR_S_PUNTOS = [0.3, 1.0, 2.0]
_FACTOR_ESQUINA_PUNTOS = [0.9, 0.75, 0.6]


def factor_esquina_de_retorno(lr_s: float) -> float:
    """Nota */Tabla de Lr/s (Fig. 4.4-1): factor de reducción para las
    celdas marcadas con '*' del Caso C, cuando el cartel tiene una
    esquina de retorno. Interpolación lineal en Lr/s (Nota 4). La tabla
    empieza en Lr/s = 0,3: por debajo no se reduce nada (1,0); desde
    Lr/s = 2 vale 0,6.
    """

    if lr_s < 0:
        raise ValueError("lr_s debe ser >= 0.")
    if lr_s < _LR_S_PUNTOS[0]:
        return 1.0
    return _interpolar_1d(lr_s, _LR_S_PUNTOS, _FACTOR_ESQUINA_PUNTOS)


def factor_reduccion_caras_cerradas(r_min: float) -> float:
    """Nota 2: para carteles de dos caras con todos los lados cerrados
    y Rmin <= 0,75, factor de reducción aplicable a los Cf tabulados
    de Casos A y B: (1 - 0,133*Rmin), con Rmin = t / min(B, s).
    """

    if not (0.0 <= r_min <= 0.75):
        raise ValueError("r_min debe estar en [0; 0,75] para que aplique esta reducción (Nota 2).")
    return 1.0 - 0.133 * r_min


def excentricidad_caso_b_estandar(b: float) -> float:
    """Nota 2, Caso B (regla general): e = 0,2*B."""

    if b <= 0:
        raise ValueError("b debe ser positivo.")
    return 0.2 * b


def excentricidad_caso_b_dos_caras_cerradas(b: float, r_max: float) -> float:
    """Nota 2: para carteles de dos caras con todos los lados cerrados
    y Rmax <= 0,4, excentricidad alternativa: e = (0,2 - 0,25*Rmax)*B,
    con Rmax = t / max(B, s).
    """

    if b <= 0:
        raise ValueError("b debe ser positivo.")
    if not (0.0 <= r_max <= 0.4):
        raise ValueError("r_max debe estar en [0; 0,4] para que aplique esta excentricidad alternativa (Nota 2).")
    return (0.2 - 0.25 * r_max) * b


def factor_reduccion_caso_c_s_h_mayor_08(s_h: float) -> float:
    """Nota 3: para el Caso C, cuando s/h > 0,8, los Cf se multiplican
    por (1,8 - s/h). Se puede combinar con la Nota 2 (caras cerradas).
    """

    if not (0.8 < s_h <= 1.0):
        raise ValueError("Esta reducción solo aplica para 0,8 < s/h <= 1,0 (Nota 3).")
    return 1.8 - s_h
