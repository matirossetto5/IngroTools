"""Coeficientes de presión externa (GCp) para C&R: paredes y cubiertas
planas / a dos aguas / a cuatro aguas.

Fuente normativa: CIRSOC 102-25, Cap. 5, Parte 1:
- Figura 5.3-1 y Tabla C 5.3-1 (paredes), pág. Cap.5-166 (imagen) y
  Cap.5-142 (tabla de ecuaciones).
- Figuras 5.3-2A a 5.3-2G y Tablas C 5.3-2 a C 5.3-8 (cubiertas planas,
  a dos aguas y a cuatro aguas), pág. Cap.5-142 a 146 (tablas) y
  Cap.5-168 (imagen de la 5.3-2A, verificada).

Todas las tablas de esta figura tienen la misma forma: GCp es constante
por debajo de un área umbral, varía linealmente con log10(area) entre
dos puntos, y vuelve a ser constante por encima de un segundo umbral.
Se verificó (recalculando cada fórmula impresa en sus extremos) que
esto es exactamente equivalente a interpolar linealmente en log10(area)
entre los puntos extremos de cada tramo impreso -- ver
``gcp_multitramo_log``. Por eso las tablas de abajo se transcriben
como listas de puntos (area, valor) en vez de las fórmulas con
pendiente explícita: es una transcripción más directa y con el mismo
resultado numérico (diferencias <0,001 verificadas a mano en los
puntos de quiebre).
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from enum import Enum


class ZonaPared(Enum):
    """Fuente: Figura 5.3-1. Zona 4 = paño de pared; Zona 5 = esquina
    (dentro de la distancia 'a' del borde vertical)."""

    ZONA_4 = "4"
    ZONA_5 = "5"


class ZonaCubierta(Enum):
    """Fuente: Figuras 5.3-2A a 5.3-2G. Zona 1' solo existe en la
    Figura 5.3-2A (edificios grandes, franja central del techo)."""

    ZONA_1_PRIMA = "1'"
    ZONA_1 = "1"
    ZONA_2 = "2"
    ZONA_3 = "3"


class ZonaCubiertaVertienteUnica(Enum):
    """Fuente: Figuras 5.3-5A (3°<theta<=10°, con zonas primadas 2' y 3'
    para la franja más cercana al alero superior) y 5.3-5B
    (10°<theta<=30°, solo zonas 1/2/3). Se usa un enum aparte de
    ``ZonaCubierta`` porque las zonas primadas de esta figura NO son
    las mismas que la Zona 1' de la Fig. 5.3-2A (significado
    geométrico distinto: acá 2'/3' son la franja de mayor succión junto
    al borde superior/alto de la cubierta inclinada, no una franja
    central de edificio grande)."""

    ZONA_1 = "1"
    ZONA_2 = "2"
    ZONA_2_PRIMA = "2'"
    ZONA_3 = "3"
    ZONA_3_PRIMA = "3'"


class FormaCubierta(Enum):
    DOS_AGUAS = "dos_aguas"
    CUATRO_AGUAS = "cuatro_aguas"


class ModuloDienteSierra(Enum):
    """Fuente: Fig. 5.3-6, elevación del edificio (2 o más módulos),
    rotulada A, B, C, D. El comentario C 5.3 aclara que "los
    coeficientes para zonas de esquina sobre el segmento A difieren de
    aquellos coeficientes para zonas de esquina sobre los segmentos B,
    C y D" -- es decir, solo la Zona 3 (esquina) distingue módulo; las
    Zonas 1 y 2 usan el mismo valor sin importar el módulo."""

    A = "a"
    """Primer módulo (a barlovento)."""

    B_C_D = "bcd"
    """Segundo módulo en adelante."""


@dataclass(frozen=True)
class CasosCpCR:
    """Caso positivo y negativo de GCp a verificar para la misma zona
    (Nota 4 de las Figs. 5.3-1/5.3-2: 'cada componente se debe diseñar
    para las presiones máximas positivas y negativas')."""

    positivo: float
    negativo: float


def gcp_multitramo_log(area_m2: float, puntos: list[tuple[float, float]]) -> float:
    if area_m2 <= 0:
        raise ValueError("area_m2 debe ser > 0.")
    if area_m2 <= puntos[0][0]:
        return puntos[0][1]
    if area_m2 >= puntos[-1][0]:
        return puntos[-1][1]
    for (a0, v0), (a1, v1) in zip(puntos, puntos[1:]):
        if a0 <= area_m2 <= a1:
            t = (math.log10(area_m2) - math.log10(a0)) / (math.log10(a1) - math.log10(a0))
            return v0 + t * (v1 - v0)
    raise AssertionError("area_m2 fuera de rango no contemplado")  # pragma: no cover


# --- Paredes: Figura 5.3-1 / Tabla C 5.3-1 ----------------------------------

_PARED_POSITIVO: list[tuple[float, float]] = [(1.0, 1.0), (50.0, 0.7)]
_PARED_NEGATIVO_ZONA_4: list[tuple[float, float]] = [(1.0, -1.1), (50.0, -0.8)]
_PARED_NEGATIVO_ZONA_5: list[tuple[float, float]] = [(1.0, -1.4), (50.0, -0.8)]

_THETA_MAXIMO_REDUCCION_PARED = 10.0
_FACTOR_REDUCCION_PARED = 0.9


def gcp_pared(zona: ZonaPared, area_m2: float, theta: float) -> CasosCpCR:
    """GCp de pared (Fig. 5.3-1 / Tabla C 5.3-1), en función de la zona
    y el área tributaria efectiva.

    Fuente: Fig. 5.3-1, Nota 5: 'Los valores de (GCp) para paredes se
    deben reducir en un 10% cuando theta<=10°' -- aplicado acá
    multiplicando por 0,9 (reduce la magnitud, mismo signo), tanto al
    caso positivo como al negativo.
    """

    positivo = gcp_multitramo_log(area_m2, _PARED_POSITIVO)
    negativo = gcp_multitramo_log(
        area_m2, _PARED_NEGATIVO_ZONA_5 if zona == ZonaPared.ZONA_5 else _PARED_NEGATIVO_ZONA_4
    )
    if theta <= _THETA_MAXIMO_REDUCCION_PARED:
        positivo *= _FACTOR_REDUCCION_PARED
        negativo *= _FACTOR_REDUCCION_PARED
    return CasosCpCR(positivo=positivo, negativo=negativo)


# --- Cubierta plana / dos y cuatro aguas con theta<=7°: Fig. 5.3-2A ---------
# Tabla C 5.3-2. Aplica a cubiertas planas y a dos/cuatro aguas de baja
# pendiente (Art. 5.3, párrafo introductorio: la 5.3-2A cubre "cubiertas
# planas, cubiertas a dos y a cuatro aguas" para theta<=7°).

_2A_POSITIVO: list[tuple[float, float]] = [(1.0, 0.3), (10.0, 0.2)]

_2A_NEGATIVO_SIN_VOLADIZO: dict[ZonaCubierta, list[tuple[float, float]]] = {
    ZonaCubierta.ZONA_1_PRIMA: [(10.0, -0.9), (100.0, -0.4)],
    ZonaCubierta.ZONA_1: [(1.0, -1.7), (50.0, -1.0)],
    ZonaCubierta.ZONA_2: [(1.0, -2.3), (50.0, -1.4)],
    ZonaCubierta.ZONA_3: [(1.0, -3.2), (50.0, -1.4)],
}

_2A_NEGATIVO_CON_VOLADIZO: dict[ZonaCubierta, list[tuple[float, float]]] = {
    # Nota 7 de la Fig. 5.3-2A: con voladizo, las zonas 1 y 1' comparten
    # los mismos valores.
    ZonaCubierta.ZONA_1_PRIMA: [(1.0, -1.7), (10.0, -1.6), (50.0, -1.0)],
    ZonaCubierta.ZONA_1: [(1.0, -1.7), (10.0, -1.6), (50.0, -1.0)],
    ZonaCubierta.ZONA_2: [(1.0, -2.3), (50.0, -1.1)],
    ZonaCubierta.ZONA_3: [(1.0, -3.2), (50.0, -1.1)],
}


def gcp_cubierta_baja_pendiente(zona: ZonaCubierta, area_m2: float, con_voladizo: bool = False) -> CasosCpCR:
    """GCp de cubierta (Fig. 5.3-2A / Tabla C 5.3-2), theta<=7°.

    Aplica a cubiertas planas y a cubiertas a dos o a cuatro aguas con
    theta<=7° (ver Art. 5.3, que remite a esta única figura para ambas
    formas en ese rango de pendiente).
    """

    positivo = gcp_multitramo_log(area_m2, _2A_POSITIVO)
    tabla = _2A_NEGATIVO_CON_VOLADIZO if con_voladizo else _2A_NEGATIVO_SIN_VOLADIZO
    if zona not in tabla:
        raise ValueError(f"Zona {zona} no definida en Fig. 5.3-2A.")
    negativo = gcp_multitramo_log(area_m2, tabla[zona])
    return CasosCpCR(positivo=positivo, negativo=negativo)


# --- Cubierta a dos aguas, theta>7°: Fig. 5.3-2B/C/D ------------------------
# Tablas C 5.3-3 (7°<theta<=20°), C 5.3-4 (20°<theta<=27°), C 5.3-5 (27°<theta<=45°).

_DOS_AGUAS_TABLAS: dict[tuple[float, float], dict[str, dict[ZonaCubierta, list[tuple[float, float]]] | list[tuple[float, float]]]] = {
    (7.0, 20.0): {
        "positivo": [(1.0, 0.6), (20.0, 0.3)],
        "negativo": {
            ZonaCubierta.ZONA_1: [(2.0, -2.0), (30.0, -0.5)],
            ZonaCubierta.ZONA_2: [(1.0, -2.7), (20.0, -1.0)],
            ZonaCubierta.ZONA_3: [(1.0, -3.6), (10.0, -1.8)],
        },
    },
    (20.0, 27.0): {
        "positivo": [(1.0, 0.6), (20.0, 0.3)],
        "negativo": {
            ZonaCubierta.ZONA_1: [(1.0, -1.5), (20.0, -0.8)],
            ZonaCubierta.ZONA_2: [(1.0, -2.5), (10.0, -1.2)],
            ZonaCubierta.ZONA_3: [(1.0, -3.0), (10.0, -1.4)],
        },
    },
    (27.0, 45.0): {
        "positivo": [(1.0, 0.9), (20.0, 0.5)],
        "negativo": {
            ZonaCubierta.ZONA_1: [(1.0, -1.8), (10.0, -0.8)],
            ZonaCubierta.ZONA_2: [(1.0, -2.0), (20.0, -1.0)],
            ZonaCubierta.ZONA_3: [(1.0, -2.5), (20.0, -1.0)],
        },
    },
}

# --- Cubierta a cuatro aguas, theta>7°: Fig. 5.3-2E/F/G ---------------------
# Tablas C 5.3-6 (7°<theta<=20°), C 5.3-7 (20°<theta<=27°), C 5.3-8 (theta=45°
# exacto; C 5.3.2, comentario: para 27°<theta<45° se interpola entre los
# valores en theta=27° -tabla F- y theta=45° -tabla G-, ver
# ``gcp_cubierta_cuatro_aguas_inclinada``).

_CUATRO_AGUAS_TABLA_E: dict[str, object] = {
    "positivo": [(1.0, 0.7), (10.0, 0.3)],
    "negativo": {
        ZonaCubierta.ZONA_1: [(2.0, -1.8), (20.0, -0.8)],
        ZonaCubierta.ZONA_2: [(1.0, -2.4), (20.0, -1.3)],
        ZonaCubierta.ZONA_3: [(1.0, -2.6), (20.0, -1.4)],
    },
}

_CUATRO_AGUAS_TABLA_F: dict[str, object] = {
    "positivo": [(1.0, 0.7), (10.0, 0.3)],
    "negativo": {
        ZonaCubierta.ZONA_1: [(1.0, -1.4), (20.0, -0.8)],
        # Fig. 5.3-2F: "Zonas 2 y 3" comparten el mismo valor.
        ZonaCubierta.ZONA_2: [(1.0, -2.0), (20.0, -1.0)],
        ZonaCubierta.ZONA_3: [(1.0, -2.0), (20.0, -1.0)],
    },
}

_CUATRO_AGUAS_TABLA_G: dict[str, object] = {
    "positivo": [(1.0, 0.7), (10.0, 0.3)],
    "negativo": {
        ZonaCubierta.ZONA_1: [(1.0, -1.5), (20.0, -0.7)],
        ZonaCubierta.ZONA_2: [(1.0, -1.8), (20.0, -0.8)],
        ZonaCubierta.ZONA_3: [(1.0, -2.4), (20.0, -1.0)],
    },
}


def _evaluar_tabla_inclinada(
    tabla: dict[str, object], zona: ZonaCubierta, area_m2: float
) -> CasosCpCR:
    negativos = tabla["negativo"]
    if zona not in negativos:
        raise ValueError(f"Zona {zona} no definida en esta tabla.")
    positivo = gcp_multitramo_log(area_m2, tabla["positivo"])
    negativo = gcp_multitramo_log(area_m2, negativos[zona])
    return CasosCpCR(positivo=positivo, negativo=negativo)


def gcp_cubierta_dos_aguas_inclinada(theta: float, zona: ZonaCubierta, area_m2: float) -> CasosCpCR:
    """GCp de cubierta a dos aguas con theta>7° (Figs. 5.3-2B/C/D).

    Para theta<=7°, corresponde ``gcp_cubierta_baja_pendiente`` (Fig.
    5.3-2A), no esta función.
    """

    if theta <= 7.0:
        raise ValueError(
            "Para theta<=7° corresponde gcp_cubierta_baja_pendiente (Fig. 5.3-2A)."
        )
    if theta > 45.0:
        raise ValueError("theta>45° fuera del rango cubierto por las Figs. 5.3-2B/C/D.")

    for (theta_min, theta_max), tabla in _DOS_AGUAS_TABLAS.items():
        if theta_min < theta <= theta_max:
            return _evaluar_tabla_inclinada(tabla, zona, area_m2)
    raise AssertionError("theta fuera de rango no contemplado")  # pragma: no cover


def gcp_cubierta_cuatro_aguas_inclinada(theta: float, zona: ZonaCubierta, area_m2: float) -> CasosCpCR:
    """GCp de cubierta a cuatro aguas con theta>7° (Figs. 5.3-2E/F/G).

    Para theta<=7°, corresponde ``gcp_cubierta_baja_pendiente`` (Fig.
    5.3-2A). Para 27°<theta<45°, el reglamento no da una tabla directa
    (la Fig. 5.3-2G es solo para theta=45° exacto): el comentario C 5.3
    (pág. Cap.5-146) indica explícitamente interpolar entre los
    coeficientes de la Fig. 5.3-2F (en su límite superior, 27°) y la
    Fig. 5.3-2G (45°). Se implementa como interpolación lineal en theta
    de los valores de GCp ya evaluados (no de las tablas crudas).
    """

    if theta <= 7.0:
        raise ValueError(
            "Para theta<=7° corresponde gcp_cubierta_baja_pendiente (Fig. 5.3-2A)."
        )
    if theta > 45.0:
        raise ValueError("theta>45° fuera del rango cubierto por las Figs. 5.3-2E/F/G.")

    if theta <= 20.0:
        return _evaluar_tabla_inclinada(_CUATRO_AGUAS_TABLA_E, zona, area_m2)
    if theta <= 27.0:
        return _evaluar_tabla_inclinada(_CUATRO_AGUAS_TABLA_F, zona, area_m2)

    caso_27 = _evaluar_tabla_inclinada(_CUATRO_AGUAS_TABLA_F, zona, area_m2)
    caso_45 = _evaluar_tabla_inclinada(_CUATRO_AGUAS_TABLA_G, zona, area_m2)
    t = (theta - 27.0) / (45.0 - 27.0)
    return CasosCpCR(
        positivo=caso_27.positivo + t * (caso_45.positivo - caso_27.positivo),
        negativo=caso_27.negativo + t * (caso_45.negativo - caso_27.negativo),
    )


# --- Cubierta escalonada: Fig. 5.3-3 (theta<=7°) ----------------------------
# La propia figura no define una tabla de GCp propia: "Las designaciones de
# las zonas corresponden a las de la Figura 5.3-2A. De esa figura se deben
# tomar los valores de los coeficientes de carga" (Nota de la Fig. 5.3-3,
# verificada renderizando la pág. 193 del PDF como imagen). Se expone como
# función aparte (no solo un alias documentado) para que el código que arma
# el pipeline por forma de cubierta pueda resolver la Fig. 5.3-3 sin tener
# que saber esta equivalencia de memoria.


def gcp_cubierta_escalonada(zona: ZonaCubierta, area_m2: float, con_voladizo: bool = False) -> CasosCpCR:
    """GCp de cubierta escalonada (Fig. 5.3-3), theta<=7°.

    Fuente: CIRSOC 102-25, Fig. 5.3-3: reutiliza literalmente los
    valores de GCp de la Fig. 5.3-2A (Nota de la figura).

    Nota geométrica (fuera de alcance de este módulo): la Fig. 5.3-3
    define el ancho de zonas con 0,6h en la mayor parte de la cubierta,
    pero con 0,6h2 (la altura del escalón local, no la del edificio)
    cerca de cada escalón. Este núcleo no deriva geometría de zonas
    automáticamente (ver ESTADO_PROYECTO.md, alcance del proyecto), por
    lo que cuál 'h' corresponde en cada punto queda a criterio de quien
    ubique el elemento a diseñar.
    """

    return gcp_cubierta_baja_pendiente(zona, area_m2, con_voladizo)


# --- Cubierta a dos aguas múltiples: Fig. 5.3-4 -----------------------------
# Sin tabla de ecuaciones en el texto del reglamento (a diferencia de las
# Figs. 5.3-2/5.3-2x): los coeficientes solo están dados como gráfico. Se
# transcribieron leyendo los quiebres de la grilla en la imagen de la pág.
# 194 del PDF (Fig. 5.3-4), en dpi alto, confirmando que cada quiebre cae
# exactamente sobre una línea de grilla (o a mitad de camino entre dos,
# para los valores terminados en ,x5/,x7 que el propio reglamento usa en
# otras tablas de esta figura -- p. ej. Tabla C 5.3-1 ya usa -1,4/-0,8).

_DOS_AGUAS_MULTIPLE_10_30: dict[str, object] = {
    "positivo": [(1.0, 0.6), (10.0, 0.4)],
    "negativo": {
        ZonaCubierta.ZONA_1: [(1.0, -1.6), (10.0, -1.4)],
        ZonaCubierta.ZONA_2: [(1.0, -2.2), (10.0, -1.7)],
        ZonaCubierta.ZONA_3: [(1.0, -2.7), (10.0, -1.7)],
    },
}

_DOS_AGUAS_MULTIPLE_30_45: dict[str, object] = {
    "positivo": [(1.0, 1.0), (10.0, 0.8)],
    "negativo": {
        ZonaCubierta.ZONA_1: [(1.0, -2.0), (10.0, -1.1)],
        ZonaCubierta.ZONA_2: [(1.0, -2.5), (10.0, -1.7)],
        ZonaCubierta.ZONA_3: [(1.0, -2.6), (10.0, -1.7)],
    },
}



# --- Cubierta de vertiente única: Fig. 5.3-5A/B -----------------------------
# Sin tabla de ecuaciones en el texto (igual que la Fig. 5.3-4): valores
# transcriptos leyendo los quiebres de grilla en las imágenes de alta
# resolución de las págs. 195 (Fig. 5.3-5A) y 196 (Fig. 5.3-5B) del PDF,
# verificados pixel a pixel.

# PENDIENTE DE VERIFICAR CONTRA EL PDF (2026-12-09): la curva positiva de las dos figuras no coincide con la
# lectura de la calculadora web «CIRSOC Viento» (beta, CIRSOC 102-2025), que da +0,3 -> +0,2 (5.3-5A) y
# +0,4 -> +0,3 (5.3-5B), decrecientes con el área como en el resto de las figuras de C&R. La lectura propia
# anterior era +0,1 -> +0,2 (5.3-5A) y +0,4 -> +0,5 (5.3-5B), crecientes. Mientras no se relea la figura se
# adopta la ENVOLVENTE (la mayor de las dos lecturas en cada figura): en 5.3-5A la de la web (sube el
# positivo en áreas chicas, de 0,1 a 0,3); en 5.3-5B se conserva la propia. Ver
# estado/13-contraste-cirsoc-viento-web.md.
_VERTIENTE_UNICA_3_10: dict[str, object] = {
    "positivo": [(1.0, 0.3), (10.0, 0.2)],
    "negativo": {
        ZonaCubiertaVertienteUnica.ZONA_1: [(1.0, -1.1), (10.0, -1.1)],  # constante
        ZonaCubiertaVertienteUnica.ZONA_2: [(1.0, -1.3), (10.0, -1.2)],
        ZonaCubiertaVertienteUnica.ZONA_2_PRIMA: [(1.0, -1.6), (10.0, -1.5)],
        ZonaCubiertaVertienteUnica.ZONA_3: [(1.0, -1.8), (10.0, -1.2)],
        ZonaCubiertaVertienteUnica.ZONA_3_PRIMA: [(1.0, -2.6), (10.0, -1.6)],
    },
}

_VERTIENTE_UNICA_10_30: dict[str, object] = {
    "positivo": [(1.0, 0.4), (10.0, 0.5)],
    "negativo": {
        ZonaCubiertaVertienteUnica.ZONA_1: [(1.0, -1.3), (10.0, -1.1)],
        ZonaCubiertaVertienteUnica.ZONA_2: [(1.0, -1.6), (10.0, -1.2)],
        ZonaCubiertaVertienteUnica.ZONA_3: [(1.0, -2.9), (10.0, -2.0)],
    },
}


def gcp_cubierta_vertiente_unica(theta: float, zona: ZonaCubiertaVertienteUnica, area_m2: float) -> CasosCpCR:
    """GCp de cubierta de vertiente única (monopitch), Figs. 5.3-5A/5.3-5B.

    Fuente: CIRSOC 102-25:
    - Fig. 5.3-5A, Nota 5: "Para theta<=3°, se deben usar los valores
      de (GCp) de la Figura 5.3-2A" -- delegado a
      ``gcp_cubierta_baja_pendiente`` (sin voladizo; la zona 1' de esa
      figura NO corresponde a ninguna de ``ZonaCubiertaVertienteUnica``,
      así que para theta<=3° debe usarse directamente esa otra función
      con el enum ``ZonaCubierta``, no esta).
    - Fig. 5.3-5A: 3°<theta<=10°, con zonas 1, 2, 2', 3, 3'.
    - Fig. 5.3-5B: 10°<theta<=30°, con zonas 1, 2, 3 únicamente (sin
      primadas). El reglamento no cubre vertiente única para theta>30°
      en la Parte 1 (Art. 5.3.2 solo lista las Figs. 5.3-5A y 5.3-5B).

    Para theta<=3°, lanza ValueError indicando usar
    ``gcp_cubierta_baja_pendiente`` en su lugar (evita silenciosamente
    tratar zonas primadas con significado distinto entre figuras).
    """

    if theta <= 3.0:
        raise ValueError(
            "Para theta<=3° corresponde gcp_cubierta_baja_pendiente (Fig. "
            "5.3-2A) con ZonaCubierta, no esta función (Fig. 5.3-5A, Nota 5)."
        )
    if theta > 30.0:
        raise ValueError("theta>30° fuera del rango cubierto por las Figs. 5.3-5A/5.3-5B.")

    tabla = _VERTIENTE_UNICA_3_10 if theta <= 10.0 else _VERTIENTE_UNICA_10_30
    negativos = tabla["negativo"]
    if zona not in negativos:
        raise ValueError(f"Zona {zona} no definida para theta={theta}° (Fig. 5.3-5B no tiene zonas primadas).")
    positivo = gcp_multitramo_log(area_m2, tabla["positivo"])
    negativo = gcp_multitramo_log(area_m2, negativos[zona])
    return CasosCpCR(positivo=positivo, negativo=negativo)


def gcp_cubierta_dos_aguas_multiple(theta: float, zona: ZonaCubierta, area_m2: float) -> CasosCpCR:
    """GCp de cubierta a dos aguas múltiples (2 o más módulos), Fig. 5.3-4.

    Fuente: CIRSOC 102-25, Fig. 5.3-4 (pág. Cap.5-176), Nota 5: "Para
    theta<=10°, se deben usar los valores de (GCp) de la Figura
    5.3-2A" -- delegado acá a ``gcp_cubierta_baja_pendiente`` (sin
    voladizo; la Fig. 5.3-4 no contempla voladizos). Para
    10°<theta<=30° y 30°<theta<=45°, tablas propias leídas del gráfico
    de la figura (no hay tabla de ecuaciones en el texto del
    reglamento para esta figura).
    """

    if theta < 0:
        raise ValueError("theta debe ser >= 0.")
    if theta <= 10.0:
        return gcp_cubierta_baja_pendiente(zona, area_m2, con_voladizo=False)
    if theta > 45.0:
        raise ValueError("theta>45° fuera del rango cubierto por la Fig. 5.3-4.")

    tabla = _DOS_AGUAS_MULTIPLE_10_30 if theta <= 30.0 else _DOS_AGUAS_MULTIPLE_30_45
    return _evaluar_tabla_inclinada(tabla, zona, area_m2)


# --- Cubierta en forma de cúpula: Fig. 5.3-7 --------------------------------
# Tabla sin dependencia de área tributaria (a diferencia de todas las demás
# figuras de este capítulo): un único valor por tramo de theta. Verificado
# contra la imagen de la pág. Cap.5-180 del PDF (pág. 198 del archivo).

_CUPULA_NEGATIVO = -0.9
_CUPULA_POSITIVO_BAJO = 0.9  # 0°<=theta<=60° (tabla rotula "0°-60°")
_CUPULA_POSITIVO_ALTO = 0.5  # theta>60° (tabla rotula "61°-90°"; ver docstring de gcp_cubierta_cupula)


def gcp_cubierta_cupula(theta: float) -> CasosCpCR:
    """GCp de cubierta en forma de cúpula de base circular (Fig. 5.3-7).

    Fuente: CIRSOC 102-25, Fig. 5.3-7, tabla "Coeficientes para cúpulas
    de base circular": GCp=-0,9 (succión, todo theta, 0°-90°); GCp=+0,9
    o +0,5 (presión) según el tramo de theta. theta=0° en la línea de
    arranque del domo, theta=90° en el punto superior (Nota 5).

    La tabla del reglamento imprime el tramo positivo en 2 bandas
    rotuladas "0°-60°" (GCp=+0,9) y "61°-90°" (GCp=+0,5), sin un valor
    tabulado para el grado intermedio (60°,61°) -- artefacto de
    imprimir una tabla en grados enteros, no un rango físicamente
    indefinido. Este módulo interpreta el quiebre real en 60° (theta
    <= 60° -> +0,9; theta > 60° -> +0,5, incluido todo el tramo
    (60°,61°) -- no levanta ``ValueError`` ahí.

    IMPORTANTE (Nota 1): estos valores se usan con la presión dinámica
    evaluada a la altura total del domo, q(hD+f) -- NO con qh como el
    resto de las figuras de este capítulo. Queda a cargo de quien
    ensambla el cálculo evaluar la presión dinámica a (hD+f) en lugar
    de a la altura media de cubierta.

    Válido para 0<=hD/D<=0,5 y 0,2<=f/D<=0,5 (Nota 4); este módulo no
    valida esos rangos geométricos (hD, D, f no son parámetros de esta
    función).
    """

    if theta < 0 or theta > 90.0:
        raise ValueError("theta debe estar entre 0° y 90° (Fig. 5.3-7, Nota 5).")

    positivo = _CUPULA_POSITIVO_BAJO if theta <= 60.0 else _CUPULA_POSITIVO_ALTO
    return CasosCpCR(positivo=positivo, negativo=_CUPULA_NEGATIVO)


# --- Cubierta abovedada: Fig. 5.3-8 -----------------------------------------
# Tabla de Zona 1 en función de r=flecha/luz (Notación), sin dependencia de
# área. Zona 2 y r<=0,1 remiten a otras figuras ya implementadas (Notas 3 y
# 4). Verificado contra la imagen de la pág. Cap.5-181 del PDF (pág. 199).

_ABOVEDADA_R_A_GCP_ZONA_1: list[tuple[float, float]] = [(0.2, -0.75), (0.3, -1.0), (0.5, -1.5)]
_ABOVEDADA_POSITIVO_TODAS_ZONAS = 0.5
_ABOVEDADA_R_MINIMO_TABLA_PROPIA = 0.1
_ABOVEDADA_R_MAXIMO_VALIDO = 0.5


def _interpolar_lineal_r(r: float, puntos: list[tuple[float, float]]) -> float:
    if r <= puntos[0][0]:
        return puntos[0][1]
    if r >= puntos[-1][0]:
        return puntos[-1][1]
    for (r0, v0), (r1, v1) in zip(puntos, puntos[1:]):
        if r0 <= r <= r1:
            t = (r - r0) / (r1 - r0)
            return v0 + t * (v1 - v0)
    raise AssertionError("r fuera de rango no contemplado")  # pragma: no cover


def gcp_cubierta_abovedada(r: float, zona: ZonaCubierta, area_m2: float) -> CasosCpCR:
    """GCp de cubierta abovedada (Fig. 5.3-8), en función de r=flecha/luz.

    Fuente: CIRSOC 102-25, Fig. 5.3-8:
    - Nota 3: "Las cubiertas con r<=0,1 se asimilarán a cubiertas
      planas y los coeficientes de carga para C&R se adoptarán de la
      Figura 5.3-2A" -- delegado a ``gcp_cubierta_baja_pendiente``.
    - Para r>0,1, Zona 1: valor tabulado en función de r (0,2->-0,75;
      0,3->-1,0; 0,5->-1,5), sin dependencia de área. El reglamento no
      dice cómo interpolar entre 0,1 (delegado a otra figura, no un
      número) y 0,2 (primer valor numérico de esta tabla): FLAG de
      modelado, este módulo satura al valor de r=0,2 para
      0,1<r<0,2 en vez de interpolar hacia un valor que no existe como
      número único (depende del área en ese extremo).
    - Nota 4: para Zona 2, con r>0,1, se asimila a la Zona 2 de las
      Figuras 5.3-2B a 5.3-2D, con theta=arctan(2r) -- delegado a
      ``gcp_cubierta_dos_aguas_inclinada``.
    - "Todas las zonas", presión positiva: GCp=+0,5 constante,
      independiente de r y de zona (para r>0,1; para r<=0,1 se usa el
      valor positivo de la Fig. 5.3-2A en su lugar).
    """

    if r < 0:
        raise ValueError("r debe ser >= 0.")
    if r <= _ABOVEDADA_R_MINIMO_TABLA_PROPIA:
        return gcp_cubierta_baja_pendiente(zona, area_m2, con_voladizo=False)
    if r > _ABOVEDADA_R_MAXIMO_VALIDO:
        raise ValueError("r>0,5 fuera del rango válido de la Fig. 5.3-8 (Nota 4).")
    if zona not in (ZonaCubierta.ZONA_1, ZonaCubierta.ZONA_2):
        raise ValueError("Fig. 5.3-8 solo define Zona 1 y Zona 2 para r>0,1.")

    if zona == ZonaCubierta.ZONA_1:
        negativo = _interpolar_lineal_r(r, _ABOVEDADA_R_A_GCP_ZONA_1)
    else:
        theta_equivalente = math.degrees(math.atan(2.0 * r))
        negativo = gcp_cubierta_dos_aguas_inclinada(theta_equivalente, ZonaCubierta.ZONA_2, area_m2).negativo

    return CasosCpCR(positivo=_ABOVEDADA_POSITIVO_TODAS_ZONAS, negativo=negativo)


# --- Superficie horizontal inferior de edificios elevados: Fig. 5.3-1A -----
# Fuente: CIRSOC 102-25, Art. 5.3.2.1 (texto) y Fig. 5.3-1A (geometría),
# verificada renderizando la imagen de la pág. Cap.5-167 del PDF (pág. 185).
# La figura no define una tabla de GCp propia: el Art. 5.3.2.1 remite
# explícitamente a la Fig. 5.3-2A (con h=hB) para las zonas 1'/1/2/3, y a la
# Nota 8 de la Fig. 5.3-2A ("los valores en la zona 4+ se obtienen de la
# curva positiva para zona 4 de la Figura 5.3-1") para la franja adicional
# sobre espacios parcialmente cerrados.


def gcp_superficie_inferior_elevado(zona: ZonaCubierta, area_m2: float) -> CasosCpCR:
    """GCp de la superficie horizontal inferior de un edificio elevado
    sobre el terreno (Fig. 5.3-1A), zonas 1'/1/2/3.

    Fuente: CIRSOC 102-25, Art. 5.3.2.1, inciso 1: se calcula con la
    Fig. 5.3-2A, usando h=hB (altura sobre el suelo de la superficie
    inferior) para identificar las dimensiones de zona -- delegado acá
    a ``gcp_cubierta_baja_pendiente`` (sin voladizo). Excepción: no
    aplica para hB<0,60 m (a verificar por quien invoque esta función,
    ya que hB no es un parámetro de GCp en sí).

    Convención de signo (Art. 5.3.2.1): carga hacia abajo en la
    superficie inferior corresponde a GCp negativo, y hacia arriba a
    GCp positivo -- ya consistente con el signo que devuelve
    ``gcp_cubierta_baja_pendiente``, no requiere ajuste acá.
    """

    return gcp_cubierta_baja_pendiente(zona, area_m2, con_voladizo=False)


def gcp_superficie_inferior_elevado_zona_4_mas(area_m2: float, theta: float) -> float:
    """GCp positivo de la zona "4+" de la Fig. 5.3-1A: franja sobre
    espacios parcialmente cerrados y franja de ancho aB adyacente a
    paredes, dentro del área parcialmente cerrada bajo el edificio
    elevado.

    Fuente: CIRSOC 102-25, Art. 5.3.2.1, inciso 2, y Nota 8 de la Fig.
    5.3-2A: "Para superficie inferior de edificios separados del
    suelo, según Figura 5.3-1A los valores en la zona 4+ se obtienen de
    la curva positiva para zona 4 de la Figura 5.3-1" -- es decir, el
    caso positivo de ``gcp_pared`` para Zona 4 (Fig. 5.3-1), no un
    valor propio de esta figura. Solo tiene caso positivo (superficie
    empujada hacia arriba); no existe caso negativo para esta zona en
    la fuente.

    ``theta`` es el ángulo de cubierta del edificio elevado (afecta la
    reducción del 10% de la Nota 5 de la Fig. 5.3-1, que ``gcp_pared``
    ya aplica).
    """

    return gcp_pared(ZonaPared.ZONA_4, area_m2, theta).positivo


# --- Cubierta en diente de sierra: Fig. 5.3-6 -------------------------------
# Sin tabla de ecuaciones en el texto (igual que 5.3-4 y 5.3-5): valores
# leídos de la imagen de la pág. 197 del PDF (Fig. 5.3-6), a dpi 600,
# mediante calibración píxel-a-píxel de las grillas (regresión lineal sobre
# las líneas de grilla detectadas) y seguimiento de cada curva por
# continuidad entre columnas (las curvas de Zona 2 y Zona 3-módulos B/C/D
# se cruzan entre A=4 y A=5 m2 -- un ordenamiento ingenuo "de arriba hacia
# abajo" por columna las confunde a partir de ahí; se siguió cada curva
# por la posición más cercana a la columna anterior para no perder la
# identidad en el cruce).
#
# A diferencia de todas las demás figuras de este capítulo, Zona 1 y Zona 2
# son un ÚNICO tramo log-lineal de A=1 a A=50 m2 (sin quiebre intermedio en
# A=10, verificado: el ajuste de un único tramo sobre todo el rango tiene
# desviación estándar <=0,004 en GCp, mientras que forzar dos tramos con
# quiebre en A=10 no mejora el ajuste). Zona 3 sí tiene un quiebre real en
# A=10 para el módulo A (desviación del tramo único ~0,22 en GCp, muy por
# encima del ruido de medición); para los módulos B/C/D, la Zona 3 se
# mantiene EXACTAMENTE plana desde A<=1 hasta A=10 (pendiente medida
# 0,000+-0,0003) y solo entonces empieza a decrecer.

_DIENTE_SIERRA_NEGATIVO_ZONA_1: list[tuple[float, float]] = [(1.0, -2.2), (50.0, -1.05)]
_DIENTE_SIERRA_NEGATIVO_ZONA_2: list[tuple[float, float]] = [(1.0, -3.2), (50.0, -1.55)]
_DIENTE_SIERRA_NEGATIVO_ZONA_3_A: list[tuple[float, float]] = [(1.0, -4.2), (10.0, -3.75), (50.0, -2.05)]
_DIENTE_SIERRA_NEGATIVO_ZONA_3_BCD: list[tuple[float, float]] = [(1.0, -2.6), (10.0, -2.6), (50.0, -1.85)]

_DIENTE_SIERRA_POSITIVO_ZONA_1: list[tuple[float, float]] = [(1.0, 0.45), (50.0, 0.3)]
_DIENTE_SIERRA_POSITIVO_ZONA_2: list[tuple[float, float]] = [(1.0, 0.65), (50.0, 0.5)]
_DIENTE_SIERRA_POSITIVO_ZONA_3: list[tuple[float, float]] = [(1.0, 0.5), (50.0, 0.45)]
"""Presión positiva: sin distinción de módulo (el comentario C 5.3 solo
menciona diferencia de módulo para "zonas de esquina", interpretado como
succión de Zona 3; verificado en el gráfico: solo 3 curvas positivas,
una por zona, ninguna duplicada por módulo)."""


def gcp_cubierta_diente_sierra(
    theta: float, zona: ZonaCubierta, area_m2: float, modulo: ModuloDienteSierra = ModuloDienteSierra.B_C_D
) -> CasosCpCR:
    """GCp de cubierta en diente de sierra, altura media de cubierta
    h<=20 m (Fig. 5.3-6).

    Fuente: CIRSOC 102-25, Fig. 5.3-6, Nota 5: "Para theta<=10°, se
    deben usar los valores de (GCp) de la Figura 5.3-2A" -- delegado a
    ``gcp_cubierta_baja_pendiente`` (sin voladizo; ``modulo`` se
    ignora en ese caso, ya que la Fig. 5.3-2A no distingue módulos).

    Para theta>10°, tablas propias leídas del gráfico (ver nota de
    módulo más arriba). El reglamento no explicita un límite superior
    de theta para esta figura (a diferencia de las Figs. 5.3-2 y 5.3-5,
    que sí acotan su rango superior); este módulo no impone un tope,
    pero esto no está verificado contra un límite explícito del texto
    -- FLAG a revisar si se usa para pendientes muy pronunciadas.

    ``modulo`` solo afecta la Zona 3 (esquina); se ignora para Zona 1 y
    Zona 2, que no distinguen módulo (Nota del comentario C 5.3).
    """

    if theta < 0:
        raise ValueError("theta debe ser >= 0.")
    if theta <= 10.0:
        return gcp_cubierta_baja_pendiente(zona, area_m2, con_voladizo=False)

    if zona == ZonaCubierta.ZONA_1:
        negativo = gcp_multitramo_log(area_m2, _DIENTE_SIERRA_NEGATIVO_ZONA_1)
        positivo = gcp_multitramo_log(area_m2, _DIENTE_SIERRA_POSITIVO_ZONA_1)
    elif zona == ZonaCubierta.ZONA_2:
        negativo = gcp_multitramo_log(area_m2, _DIENTE_SIERRA_NEGATIVO_ZONA_2)
        positivo = gcp_multitramo_log(area_m2, _DIENTE_SIERRA_POSITIVO_ZONA_2)
    elif zona == ZonaCubierta.ZONA_3:
        tabla_negativo = _DIENTE_SIERRA_NEGATIVO_ZONA_3_A if modulo == ModuloDienteSierra.A else _DIENTE_SIERRA_NEGATIVO_ZONA_3_BCD
        negativo = gcp_multitramo_log(area_m2, tabla_negativo)
        positivo = gcp_multitramo_log(area_m2, _DIENTE_SIERRA_POSITIVO_ZONA_3)
    else:
        raise ValueError(f"Fig. 5.3-6 no define la zona {zona} (solo Zonas 1, 2 y 3).")

    return CasosCpCR(positivo=positivo, negativo=negativo)
