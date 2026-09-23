"""Coeficientes de presión externa, Cp, de paredes y cubierta.

Fuente normativa: CIRSOC 102-25, Figura 2.4-1 "Coeficientes de presión
externa, (Cp)", para "Sistema principal resistente a la fuerza del
viento - Parte 1" (edificios cerrados, parcialmente cerrados o
parcialmente abiertos, para todo h) -- Cap. 2, pág. 86-88.

Verificado renderizando las páginas 86-88 del PDF como imagen (la
tabla de Cp de cubierta, con celdas de dos valores por casillero, se
distorsiona en la extracción de texto plano igual que la Fig. 1.8-1).

--------------------------------------------------------------------
CORRECCIÓN al prompt de arranque (requisito 1: verificar, no asumir):
el prompt de arranque menciona "casos límite de ángulo de cubierta
donde cambia la figura de referencia (7°, 20°, 27°, 45°)". Verificado
contra el PDF: para el SPRFV (Fig. 2.4-1, que es lo que cubre este
bloque), el quiebre real de tabla está en **theta = 10°** (no 7°): la
Fig. 2.4-1 usa una tabla con Cp de barlovento/sotavento por ángulo para
"Normal a la cumbrera para theta >= 10°", y una tabla distinta por
zonas de distancia al borde para "Normal a la cumbrera para theta < 10°
y paralela a la cumbrera para todo theta". Los 20°, 30°, 35°, 45° sí
aparecen como columnas dentro de la primera tabla (breakpoints de
interpolación, no cambios de tabla). El valor "7°" no aparece en la
Fig. 2.4-1 en absoluto -- corresponde al campo de validez del Método
SIMPLIFICADO del Art. 2.5.2 (Parte 2 del Capítulo 2, fuera de alcance
de este núcleo, que implementa el Procedimiento Direccional de la
Parte 1) y "27°" no aparece en ninguna tabla de SPRFV verificada hasta
ahora. Aviso este cambio explícitamente en vez de programar 7°/27° sin
verificar.
--------------------------------------------------------------------

FLAG de alcance (Notas 2 y 3 de la Fig. 2.4-1, interpretación de este
núcleo): la Figura 2.4-1 da, para varias celdas, DOS valores de Cp
("donde se listan dos valores... la pendiente de la cubierta a
barlovento está sujeta a presiones positivas o negativas y la
estructura de la cubierta se debe calcular para AMBAS condiciones") y
permite interpolación lineal en L/B, h/L y theta, pero "solo... entre
valores del mismo signo. Donde no se dan valores del mismo signo, se
toma 0,0 a los fines de la interpolación" (Nota 2). El reglamento no
da un algoritmo formal para esto; este módulo lo implementa así:

- Cada celda con dos valores se modela como dos "ramas" independientes
  en posición fija (rama de succión / rama de presión), tal como están
  impresas en la tabla.
- Cada rama se interpola por separado a lo largo de theta y de h/L.
- Donde una rama no tiene valor en una celda vecina, se sustituye por
  0,0 antes de interpolar (Nota 2, literal).
- Fuera del rango tabulado, se usa el valor del extremo (sin
  extrapolar).

Esta es una interpretación razonable y documentada, pero es una
decisión de modelado del equipo, no una fórmula explícita del
reglamento -- si en algún caso de proyecto real el resultado
interpolado resulta antiintuitivo, revisar manualmente contra la
Figura 2.4-1 original.

FLAG adicional: el factor de reducción por área de la Nota ** (para el
valor Cp=-1,3 en la esquina theta=10°, h/L>=1 de la tabla de barlovento,
y en la zona [0, h/2) de la tabla de baja pendiente/paralela con
h/L>=1) se expone como función independiente (``factor_reduccion_area``)
y NO se aplica automáticamente dentro de las funciones de Cp, porque
una vez interpolado el valor deja de ser literalmente "-1,3" y la nota
original solo define la reducción para ese valor puntual. Queda a
cargo de quien ensambla el cálculo (Bloque 1f) decidir cuándo
corresponde aplicarla.
--------------------------------------------------------------------
"""

from __future__ import annotations

import math
from dataclasses import dataclass

CP_PARED_BARLOVENTO: float = 0.8
"""Fig. 2.4-1, tabla de paredes: pared a barlovento, todos los L/B,
usar con qz."""

CP_PARED_LATERAL: float = -0.7
"""Fig. 2.4-1, tabla de paredes: paredes laterales, todos los L/B,
usar con qh."""


def cp_pared_barlovento() -> float:
    """Cp de la pared a barlovento. Fuente: Figura 2.4-1."""

    return CP_PARED_BARLOVENTO


def cp_pared_lateral() -> float:
    """Cp de las paredes laterales. Fuente: Figura 2.4-1."""

    return CP_PARED_LATERAL


def _interpolar_lineal(x: float, x0: float, y0: float, x1: float, y1: float) -> float:
    if x1 == x0:
        return y0
    t = (x - x0) / (x1 - x0)
    return y0 + t * (y1 - y0)


def cp_pared_sotavento(L: float, B: float) -> float:
    """Cp de la pared a sotavento, en función de L/B. Usar con qh.

    Fuente: CIRSOC 102-25, Figura 2.4-1, tabla de paredes:
    L/B en [0,1] -> Cp=-0,5; L/B=2 -> Cp=-0,3; L/B>=4 -> Cp=-0,2;
    interpolación lineal entre 1-2 y 2-4 (Nota 2).
    """

    razon = L / B
    if razon <= 1.0:
        return -0.5
    if razon <= 2.0:
        return _interpolar_lineal(razon, 1.0, -0.5, 2.0, -0.3)
    if razon <= 4.0:
        return _interpolar_lineal(razon, 2.0, -0.3, 4.0, -0.2)
    return -0.2


# --- Cp de cubierta: "Normal a la cumbrera para theta >= 10°" --------------
#
# Estructura de cada celda: (cp_succion, cp_presion) -- posición fija tal
# como aparecen impresos en la Figura 2.4-1 (izquierda/derecha). None
# donde la tabla no imprime un segundo valor para esa celda.

_BARLOVENTO_POR_H_L: dict[float, dict[float, tuple[float | None, float | None]]] = {
    0.25: {
        10: (-0.7, -0.18),
        15: (-0.5, 0.0),
        20: (-0.3, 0.2),
        25: (-0.2, 0.3),
        30: (-0.2, 0.3),
        35: (0.0, 0.4),
        45: (None, 0.4),
    },
    0.5: {
        10: (-0.9, -0.18),
        15: (-0.7, -0.18),
        20: (-0.4, 0.0),
        25: (-0.3, 0.2),
        30: (-0.2, 0.2),
        35: (-0.2, 0.3),
        45: (0.0, 0.4),
    },
    1.0: {
        10: (-1.3, -0.18),  # Nota **: reducible por área, ver factor_reduccion_area
        15: (-1.0, -0.18),
        20: (-0.7, -0.18),
        25: (-0.5, 0.0),
        30: (-0.3, 0.2),
        35: (-0.2, 0.2),
        45: (0.0, 0.3),
    },
}

_SOTAVENTO_POR_H_L: dict[float, dict[float, float]] = {
    0.25: {10: -0.3, 15: -0.5, 20: -0.6},
    0.5: {10: -0.5, 15: -0.5, 20: -0.6},
    1.0: {10: -0.7, 15: -0.6, 20: -0.6},
}

_THETA_FORMULA_MINIMO = 60.0
"""A partir de theta=60°, Cp de barlovento = 0,01*theta (col '>=60#' de
la Fig. 2.4-1), acotado a 0,8 para theta>80° (nota al pie '#')."""


def _valor_o_cero(v: float | None) -> float:
    return 0.0 if v is None else v


def _cp_formula_alta_pendiente(theta: float) -> float:
    """Cp = 0,01*theta para theta>=60°, acotado a 0,8 para theta>80°
    (Fig. 2.4-1, columna '>=60#' y nota al pie #). Verificado:
    0,01*80 = 0,8, consistente con el tope."""

    return min(0.01 * theta, 0.8)


def _interpolar_rama_theta(
    fila: dict[float, tuple[float | None, float | None]], theta: float, indice_rama: int
) -> float:
    """Interpola una rama (succión=0, presión=1) de la tabla de
    BARLOVENTO a lo largo de theta, dentro de una fila h/L fija,
    incluyendo el tramo 45°-60° hacia el valor de fórmula en 60°
    (ver _THETA_FORMULA_MINIMO) y sustituyendo None por 0,0 (Nota 2).
    """

    def extraer(theta_key: float) -> float:
        return _valor_o_cero(fila[theta_key][indice_rama])

    thetas = sorted(fila.keys())
    theta_min, theta_max = thetas[0], thetas[-1]

    if theta <= theta_min:
        return extraer(theta_min)

    if theta >= _THETA_FORMULA_MINIMO:
        if indice_rama == 1:
            return _cp_formula_alta_pendiente(theta)
        return 0.0  # rama de succión: se anula a partir de 60° (ver docstring de módulo)

    if theta > theta_max:
        # Tramo entre el último punto tabulado (45°) y el inicio del
        # régimen de fórmula (60°): interpolación lineal hacia
        # (60°, valor de fórmula en 60° para la rama de presión; 0,0
        # para la rama de succión, que ya se extingue en la tabla).
        valor_60 = _cp_formula_alta_pendiente(_THETA_FORMULA_MINIMO) if indice_rama == 1 else 0.0
        return _interpolar_lineal(theta, theta_max, extraer(theta_max), _THETA_FORMULA_MINIMO, valor_60)

    for t0, t1 in zip(thetas, thetas[1:]):
        if t0 <= theta <= t1:
            return _interpolar_lineal(theta, t0, extraer(t0), t1, extraer(t1))

    raise AssertionError("theta fuera de rango no contemplado")  # pragma: no cover


def _interpolar_valor_unico_theta(fila: dict[float, float], theta: float) -> float:
    """Interpola un único valor (tabla de SOTAVENTO, sin fórmula de
    alta pendiente) a lo largo de theta, dentro de una fila h/L fija.
    Fuera del rango tabulado, satura en el extremo (Nota 2: sin
    extrapolar; p. ej. sotavento es constante para theta >= 20°)."""

    thetas = sorted(fila.keys())
    theta_min, theta_max = thetas[0], thetas[-1]

    if theta <= theta_min:
        return fila[theta_min]
    if theta >= theta_max:
        return fila[theta_max]

    for t0, t1 in zip(thetas, thetas[1:]):
        if t0 <= theta <= t1:
            return _interpolar_lineal(theta, t0, fila[t0], t1, fila[t1])

    raise AssertionError("theta fuera de rango no contemplado")  # pragma: no cover


def _interpolar_rama_h_l_barlovento(
    tabla_h_l: dict[float, dict], theta: float, h_sobre_l: float, indice_rama: int
) -> float:
    h_l_keys = sorted(tabla_h_l.keys())
    h_l_min, h_l_max = h_l_keys[0], h_l_keys[-1]
    h_l_evaluado = min(max(h_sobre_l, h_l_min), h_l_max)  # clamp, sin extrapolar (Nota 2)

    valores_por_h_l = {
        h_l: _interpolar_rama_theta(tabla_h_l[h_l], theta, indice_rama) for h_l in h_l_keys
    }

    for h0, h1 in zip(h_l_keys, h_l_keys[1:]):
        if h0 <= h_l_evaluado <= h1:
            return _interpolar_lineal(h_l_evaluado, h0, valores_por_h_l[h0], h1, valores_por_h_l[h1])
    return valores_por_h_l[h_l_evaluado]  # único punto (rango degenerado)


def _interpolar_h_l_sotavento(tabla_h_l: dict[float, dict[float, float]], theta: float, h_sobre_l: float) -> float:
    h_l_keys = sorted(tabla_h_l.keys())
    h_l_min, h_l_max = h_l_keys[0], h_l_keys[-1]
    h_l_evaluado = min(max(h_sobre_l, h_l_min), h_l_max)

    valores_por_h_l = {h_l: _interpolar_valor_unico_theta(tabla_h_l[h_l], theta) for h_l in h_l_keys}

    for h0, h1 in zip(h_l_keys, h_l_keys[1:]):
        if h0 <= h_l_evaluado <= h1:
            return _interpolar_lineal(h_l_evaluado, h0, valores_por_h_l[h0], h1, valores_por_h_l[h1])
    return valores_por_h_l[h_l_evaluado]


@dataclass(frozen=True)
class CasosCp:
    """Los (hasta) dos casos de Cp que la Fig. 2.4-1 exige verificar
    para una misma zona de cubierta (Nota 3: "la estructura de la
    cubierta se debe calcular para ambas condiciones")."""

    succion: float
    """Caso de succión (Cp más negativo / de levantamiento)."""

    presion: float
    """Caso de presión (Cp menos negativo o positivo). Puede ser 0,0
    si la tabla no da un segundo caso real en ese punto (Nota 2)."""


def cp_cubierta_normal_cumbrera_barlovento(theta: float, h: float, L: float) -> CasosCp:
    """Cp de la superficie de cubierta a barlovento, viento normal a la
    cumbrera, para theta >= 10°. Usar con qh (salvo la franja a
    barlovento más cercana al alero, que usa qz según la Figura 2.4-1
    -- ver notación de la figura, gestionado en el módulo de
    ensamblado, no acá).

    Fuente: CIRSOC 102-25, Figura 2.4-1, tabla "Coeficientes de presión
    para cubiertas, Cp, para usar con qh", columna "Barlovento".

    Requiere theta >= 10°; para theta < 10° corresponde la tabla de
    zonas por distancia (``cp_cubierta_zona_baja_pendiente``).
    """

    if theta < 10:
        raise ValueError(
            "Para theta < 10° con viento normal a la cumbrera corresponde "
            "cp_cubierta_zona_baja_pendiente, no esta función (Fig. 2.4-1)."
        )
    h_sobre_l = h / L
    succion = _interpolar_rama_h_l_barlovento(_BARLOVENTO_POR_H_L, theta, h_sobre_l, indice_rama=0)
    presion = _interpolar_rama_h_l_barlovento(_BARLOVENTO_POR_H_L, theta, h_sobre_l, indice_rama=1)
    return CasosCp(succion=succion, presion=presion)


def cp_cubierta_normal_cumbrera_sotavento(theta: float, h: float, L: float) -> float:
    """Cp de la superficie de cubierta a sotavento, viento normal a la
    cumbrera, para theta >= 10°. Usar con qh.

    Fuente: CIRSOC 102-25, Figura 2.4-1, columna "Sotavento" (un único
    valor de Cp, sin caso de presión alternativo).
    """

    if theta < 10:
        raise ValueError(
            "Para theta < 10° con viento normal a la cumbrera corresponde "
            "cp_cubierta_zona_baja_pendiente, no esta función (Fig. 2.4-1)."
        )
    h_sobre_l = h / L
    return _interpolar_h_l_sotavento(_SOTAVENTO_POR_H_L, theta, h_sobre_l)


# --- Cp de cubierta: "Normal a la cumbrera theta<10°, paralela a la --------
# --- cumbrera para todo theta" (tabla por zonas de distancia al borde) ----


@dataclass(frozen=True)
class _ZonaBajaPendiente:
    distancia_desde: float
    """Múltiplo de h: inicio de la zona (0, 0.5, 1.0 o 2.0)."""

    distancia_hasta: float
    """Múltiplo de h: fin de la zona (math.inf si es abierta)."""

    succion: float
    presion: float
    reducible_por_area: bool


_ZONAS_BAJA_PENDIENTE_POR_H_L: dict[float, list[_ZonaBajaPendiente]] = {
    0.5: [
        _ZonaBajaPendiente(0.0, 0.5, -0.9, -0.18, False),
        _ZonaBajaPendiente(0.5, 1.0, -0.9, -0.18, False),
        _ZonaBajaPendiente(1.0, 2.0, -0.5, -0.18, False),
        _ZonaBajaPendiente(2.0, math.inf, -0.3, -0.18, False),
    ],
    1.0: [
        _ZonaBajaPendiente(0.0, 0.5, -1.3, -0.18, True),  # Nota **
        _ZonaBajaPendiente(0.5, math.inf, -0.7, -0.18, False),
    ],
}


def zona_baja_pendiente_es_reducible_por_area(h: float, L: float, distancia_borde: float) -> bool:
    """True si la zona correspondiente a ``distancia_borde`` está
    marcada con la Nota ** (reducible por área, ver
    ``factor_reduccion_area``). Solo ocurre en la zona [0, h/2) cuando
    h/L >= 1 (valor tabulado -1,3).
    """

    h_sobre_l = h / L
    if h_sobre_l < 1.0:
        return False
    zonas = _ZONAS_BAJA_PENDIENTE_POR_H_L[1.0]
    distancia_en_h = distancia_borde / h
    return any(
        zona.reducible_por_area and zona.distancia_desde <= distancia_en_h < zona.distancia_hasta
        for zona in zonas
    )


def cp_cubierta_zona_baja_pendiente(h: float, L: float, distancia_borde: float) -> CasosCp:
    """Cp de cubierta por zona de distancia horizontal desde el borde a
    barlovento. Aplica para viento normal a la cumbrera con theta<10°,
    y para viento paralelo a la cumbrera con cualquier theta. Usar con
    qh.

    Fuente: CIRSOC 102-25, Figura 2.4-1, tabla "Norma la cumbrera para
    theta<10° y paralela a la cumbrera para todo theta".

    ``distancia_borde`` es la distancia horizontal, en m, desde el
    borde a barlovento hasta el punto de la cubierta considerado.
    Internamente se trabaja en múltiplos de h (0 a h/2, h/2 a h, h a
    2h, >2h) tal como define la tabla.

    Nota **: si ``zona_baja_pendiente_es_reducible_por_area`` da True
    para el mismo punto, el valor de succión devuelto acá (-1,3) es
    reducible multiplicándolo por ``factor_reduccion_area(area)``;
    esta función NO aplica esa reducción (ver flag de alcance al
    inicio del módulo).
    """

    if distancia_borde < 0:
        raise ValueError("distancia_borde debe ser >= 0.")

    h_sobre_l = h / L
    h_l_keys = sorted(_ZONAS_BAJA_PENDIENTE_POR_H_L.keys())
    h_l_min, h_l_max = h_l_keys[0], h_l_keys[-1]
    h_l_evaluado = min(max(h_sobre_l, h_l_min), h_l_max)

    def valores_en(h_l: float) -> tuple[float, float]:
        distancia_en_h = distancia_borde / h
        for zona in _ZONAS_BAJA_PENDIENTE_POR_H_L[h_l]:
            if zona.distancia_desde <= distancia_en_h < zona.distancia_hasta:
                return zona.succion, zona.presion
        ultima = _ZONAS_BAJA_PENDIENTE_POR_H_L[h_l][-1]
        return ultima.succion, ultima.presion

    succion_0, presion_0 = valores_en(h_l_min)
    succion_1, presion_1 = valores_en(h_l_max)
    succion = _interpolar_lineal(h_l_evaluado, h_l_min, succion_0, h_l_max, succion_1)
    presion = _interpolar_lineal(h_l_evaluado, h_l_min, presion_0, h_l_max, presion_1)
    return CasosCp(succion=succion, presion=presion)


_FACTOR_REDUCCION_AREA: dict[float, float] = {10.0: 1.0, 25.0: 0.9, 100.0: 0.8}
"""Fig. 2.4-1, nota **: factor de reducción del valor Cp=-1,3 según el
área tributaria, en m2."""


def factor_reduccion_area(area_m2: float) -> float:
    """Factor de reducción de la Nota ** para el valor Cp=-1,3 de la
    Figura 2.4-1, en función del área tributaria (m2).

    Fuente: CIRSOC 102-25, Figura 2.4-1, Nota **: área <= 10 m2 -> 1,0;
    25 m2 -> 0,9; área >= 100 m2 -> 0,8; interpolación lineal entre
    puntos (implícita, el reglamento no dice explícitamente que sea
    lineal entre 25 y 100, pero es la práctica estándar equivalente en
    ASCE 7 para tablas de reducción por área de C&R; MARCADO como
    supuesto a verificar si se requiere precisión adicional).
    """

    if area_m2 <= 10.0:
        return 1.0
    if area_m2 <= 25.0:
        return _interpolar_lineal(area_m2, 10.0, 1.0, 25.0, 0.9)
    if area_m2 <= 100.0:
        return _interpolar_lineal(area_m2, 25.0, 0.9, 100.0, 0.8)
    return 0.8
