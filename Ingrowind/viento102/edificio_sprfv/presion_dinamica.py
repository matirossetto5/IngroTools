"""Presión dinámica, qz / qh, y coeficiente de exposición Kz.

Fuente normativa: CIRSOC 102-25, Art. 1.13 "Presión dinámica" (Cap. 1,
pág. 59-66): Art. 1.13.1 "Coeficiente de exposición para la presión
dinámica" (Tabla 1.13-1, Notas 1-3) y Art. 1.13.2 "Presión dinámica"
(Ec. 1.13-1).

Kz se implementa por fórmula cerrada (Nota 1 de la Tabla 1.13-1 admite
esto explícitamente: "El coeficiente de exposición para la presión
dinámica se puede determinar mediante la siguiente expresión"), en vez
de interpolar la tabla discreta -- la fórmula es exacta, no una
aproximación de la tabla; se verificó lo opuesto: que la tabla es una
discretización de la fórmula (ver tests/test_bloque_1d.py, coincide con
los valores tabulados hasta z=150 m con desvíos <=0,005).
"""

from __future__ import annotations

from .constantes_terreno import obtener_constantes_exposicion
from .tipos import CategoriaExposicion

KZ_MAXIMO: float = 2.41
"""Tope de Kz a partir de z >= zg (Nota 1, Ec. C 1.13-2b). Recalibrado
en esta edición 2025 -- en CIRSOC 102-2005 el tope era 2,01."""

_Z_MINIMO_PERFIL = 5.0
"""Nota 1, Ec. C 1.13-2a: para z < 5 m se evalúa Kz con z=5 m (perfil
truncado, constante por debajo de esa altura)."""

_Z_MAXIMO_VALIDO = 1000.0
"""Art. 1.13.1 / C 1.13: el perfil de Kz es válido hasta z=1000 m. Por
encima, el propio comentario exige estudios especiales."""


def calcular_kz(z: float, categoria_exposicion: CategoriaExposicion) -> float:
    """Coeficiente de exposición para la presión dinámica, Kz (o Kh si
    z=h).

    Fuente: CIRSOC 102-25, Tabla 1.13-1, Nota 1:
    - Kz = 2,41*(5/zg)^(2/alpha)   para z < 5 m
    - Kz = 2,41*(z/zg)^(2/alpha)   para 5 m <= z <= zg
    - Kz = 2,41                    para zg < z <= 1000 m

    con alpha y zg de la Tabla 1.9-1 según la categoría de exposición.

    Verificado contra varios puntos de la Tabla 1.13-1 (ver
    tests/test_bloque_1d.py): p. ej. z=100 m, Exposición B -> Kz=1,304
    (tabla: 1,30); z=30 m, Exposición C -> Kz=1,250 (tabla: 1,25).
    """

    if z < 0:
        raise ValueError("z debe ser >= 0.")
    if z > _Z_MAXIMO_VALIDO:
        raise ValueError(
            f"z={z} m excede los 1000 m de validez del perfil de Kz "
            "(Art. 1.13.1); se requieren estudios especiales (Tabla 1.13-1, comentario)."
        )

    constantes = obtener_constantes_exposicion(categoria_exposicion)
    z_evaluacion = max(z, _Z_MINIMO_PERFIL)

    if z_evaluacion <= constantes.zg:
        return KZ_MAXIMO * (z_evaluacion / constantes.zg) ** (2.0 / constantes.alpha)
    return KZ_MAXIMO


def calcular_presion_dinamica(kz: float, kzt: float, kd: float, ke: float, v: float) -> float:
    """Presión dinámica, en N/m2.

    Fuente: CIRSOC 102-25, Art. 1.13.2, Ec. 1.13-1:
    q = 0,613 * Kz * Kzt * Kd * Ke * V^2 (V en m/s, q en N/m2).

    La constante 0,613 corresponde a la densidad de aire estándar de
    1,225 kg/m3 (verificado: 0,5*1,225 = 0,6125 ~ 0,613, Art. C 1.13.2).
    """

    return 0.613 * kz * kzt * kd * ke * v**2


def calcular_qz(
    z: float,
    v: float,
    kzt: float,
    kd: float,
    ke: float,
    categoria_exposicion: CategoriaExposicion,
) -> float:
    """qz: presión dinámica evaluada a la altura z sobre el terreno.

    Fuente: CIRSOC 102-25, Art. 1.13.2. Combina ``calcular_kz`` y
    ``calcular_presion_dinamica``.
    """

    kz = calcular_kz(z, categoria_exposicion)
    return calcular_presion_dinamica(kz, kzt, kd, ke, v)


def calcular_qh(
    h: float,
    v: float,
    kzt: float,
    kd: float,
    ke: float,
    categoria_exposicion: CategoriaExposicion,
) -> float:
    """qh: presión dinámica a la altura media de cubierta h.

    Fuente: CIRSOC 102-25, Art. 1.13.2: "La presión dinámica a la
    altura media de cubierta es calculada como qh = qz evaluada con la
    expresión (1.13-1) usando Kz a la altura media de cubierta." Es
    decir, qh = qz(z=h).
    """

    return calcular_qz(h, v, kzt, kd, ke, categoria_exposicion)


def aviso_altura_gradiente(z: float, categoria_exposicion: CategoriaExposicion) -> str | None:
    """Aviso (no bloqueante) si la altura z supera la altura gradiente zg de la exposición.

    Fuente: CIRSOC 102-25, Tabla 1.13-1 (Kz = 2,41 constante para z > zg) y Comentario C 1.13.1: por
    encima de zg el perfil de viento deja de estar representado por la ley potencial y se requieren
    estudios especiales. ``calcular_kz`` sigue devolviendo 2,41 (no se bloquea el cálculo); este aviso lo
    deja asentado en el reporte. Solo puede ocurrir en exposición C (zg = 750 m) o D (zg = 590 m): en B,
    zg = 1000 m coincide con el límite de validez del perfil.

    Incorporado al contrastar con la calculadora web «CIRSOC Viento» (2026-12-09), que corta el cálculo
    en ese punto (ver estado/13-contraste-cirsoc-viento-web.md).
    """

    zg = obtener_constantes_exposicion(categoria_exposicion).zg
    if z > zg:
        return (
            f"La altura z = {z:g} m supera la altura gradiente zg = {zg:g} m de la exposición "
            f"{categoria_exposicion.value}: Kz se toma = {KZ_MAXIMO:g} (Tabla 1.13-1), pero el Comentario "
            "C 1.13.1 pide estudios especiales del perfil de viento para esta estructura."
        )
    return None
