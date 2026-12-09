"""Ensamblado final: presión de diseño neta por zona y dirección de
viento, SPRFV de edificios.

Fuente normativa: CIRSOC 102-25, Art. 2.4.1 "Edificios rígidos y
flexibles cerrados, parcialmente cerrados y parcialmente abiertos",
Ec. 2.4-1: p = q*G*Cp - qi*(GCpi).

--------------------------------------------------------------------
CORRECCIÓN al pipeline resumido en el prompt de arranque: el prompt
describía el ensamblado final como "p = q · G · Cp − qh · (±GCpi)".
Verificado contra el Art. 2.4.1: el término de presión interna usa
``qi``, que **no siempre es qh**:

- qi = qh: para paredes/cubiertas de edificios CERRADOS, y para la
  presión interna NEGATIVA en edificios parcialmente cerrados o
  parcialmente abiertos.
- qi = qz, evaluada a la altura de la abertura más alta que pueda
  afectar la presión interna: para la presión interna POSITIVA en
  edificios parcialmente cerrados o parcialmente abiertos (el propio
  comentario C 2.4.1 explica que usar qh ahí sería sobreconservador --
  hasta 59% de diferencia en su ejemplo -- y por eso la edición 2025
  cambió a qz).

Este módulo implementa ``calcular_qi`` con esa distinción explícita.
--------------------------------------------------------------------

FLAG de simplificación: la pared a barlovento usa q=qz variable con la
altura (Art. 2.4.1). Esta implementación no estratifica la pared en
franjas de altura -- evalúa una única qz en ``z_barlovento`` (por
defecto, z=h, el valor más conservador/simple). Estratificar por
altura es una extensión razonable para un bloque futuro si se necesita
mayor precisión (p. ej. para columnas de gran altura).
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass

from .coeficientes_presion import (
    cp_cubierta_normal_cumbrera_barlovento,
    cp_cubierta_normal_cumbrera_sotavento,
    cp_cubierta_zona_baja_pendiente,
    cp_pared_barlovento,
    cp_pared_lateral,
    cp_pared_sotavento,
)
from .presion_dinamica import calcular_qh, calcular_qz
from .presion_interna import obtener_gcpi
from .tipos import (
    ClasificacionCerramiento,
    CategoriaExposicion,
    DireccionViento,
    PlantaEdificio,
    geometria_para_direccion,
)


@dataclass(frozen=True)
class ZonaPresion:
    """Presión de diseño neta para una zona, dirección y combinación de
    signos (Cp, GCpi) dada. ``q_utilizado`` es el ``q`` del primer
    término de la Ec. 2.4-1 (multiplica a G*Cp); ``qi_utilizado`` es el
    ``qi`` del segundo término (multiplica a GCpi, ver
    ``calcular_qi``) -- se guardan por separado porque no siempre
    coinciden (pared a barlovento en edificios parcialmente cerrados/
    abiertos, ver docstring del módulo)."""

    nombre: str
    cp: float
    q_utilizado: float
    qi_utilizado: float
    gcpi_utilizado: float
    p_neta: float
    articulo_ref: str


def calcular_qi(
    clasificacion: ClasificacionCerramiento,
    gcpi_es_positivo: bool,
    qh: float,
    qz_abertura: float | None,
) -> float:
    """qi: presión dinámica para la determinación de la presión
    interna (Art. 2.4.1).

    - Edificios CERRADOS (o ABIERTOS, donde GCpi=0 y qi es
      irrelevante): qi = qh siempre.
    - Edificios PARCIALMENTE_CERRADOS o PARCIALMENTE_ABIERTOS:
      qi = qh para GCpi negativo; qi = qz (a la altura de la abertura
      más alta relevante, ``qz_abertura``) para GCpi positivo.
    """

    necesita_qz_abertura = (
        clasificacion
        in (ClasificacionCerramiento.PARCIALMENTE_CERRADO, ClasificacionCerramiento.PARCIALMENTE_ABIERTO)
        and gcpi_es_positivo
    )
    if necesita_qz_abertura:
        if qz_abertura is None:
            raise ValueError(
                "Se requiere qz_abertura (presión dinámica a la altura de la "
                "abertura más alta) para evaluar la presión interna positiva "
                "en edificios parcialmente cerrados/abiertos (Art. 2.4.1)."
            )
        return qz_abertura
    return qh


def calcular_presion_neta(q: float, g: float, cp: float, qi: float, gcpi: float) -> float:
    """p = q*G*Cp - qi*(GCpi). Fuente: CIRSOC 102-25, Art. 2.4.1, Ec. 2.4-1."""

    return q * g * cp - qi * gcpi


def _casos_gcpi(clasificacion: ClasificacionCerramiento) -> list[tuple[str, bool, float]]:
    """Los dos casos de GCpi a verificar (Tabla 1.11-1, Nota 3)."""

    gcpi = obtener_gcpi(clasificacion)
    return [("GCpi+", True, gcpi.positivo), ("GCpi-", False, gcpi.negativo)]


def ensamblar_paredes(
    planta: PlantaEdificio,
    direccion: DireccionViento,
    v: float,
    kzt: float,
    kd: float,
    ke: float,
    categoria_exposicion: CategoriaExposicion,
    clasificacion: ClasificacionCerramiento,
    g: float,
    z_barlovento: float | None = None,
    qz_abertura: float | None = None,
) -> list[ZonaPresion]:
    """Presiones de diseño netas de las 3 superficies de pared
    (barlovento, sotavento, laterales) para una dirección de viento.

    Fuente: CIRSOC 102-25, Art. 2.4.1 + Figura 2.4-1 (tabla de
    paredes).
    """

    geometria = geometria_para_direccion(planta, direccion)
    qh = calcular_qh(geometria.h, v, kzt, kd, ke, categoria_exposicion)
    z_bl = geometria.h if z_barlovento is None else z_barlovento
    qz_bl = calcular_qz(z_bl, v, kzt, kd, ke, categoria_exposicion)

    superficies = [
        ("Pared a barlovento", cp_pared_barlovento(), qz_bl, "Fig. 2.4-1 (paredes) / Art. 2.4.1"),
        (
            "Pared a sotavento",
            cp_pared_sotavento(geometria.L, geometria.B),
            qh,
            "Fig. 2.4-1 (paredes) / Art. 2.4.1",
        ),
        ("Paredes laterales", cp_pared_lateral(), qh, "Fig. 2.4-1 (paredes) / Art. 2.4.1"),
    ]

    resultados: list[ZonaPresion] = []
    for nombre, cp, q, ref in superficies:
        for etiqueta_gcpi, es_positivo, gcpi_val in _casos_gcpi(clasificacion):
            qi = calcular_qi(clasificacion, es_positivo, qh, qz_abertura)
            p = calcular_presion_neta(q, g, cp, qi, gcpi_val)
            resultados.append(
                ZonaPresion(
                    nombre=f"{nombre} ({etiqueta_gcpi})",
                    cp=cp,
                    q_utilizado=q,
                    qi_utilizado=qi,
                    gcpi_utilizado=gcpi_val,
                    p_neta=p,
                    articulo_ref=ref,
                )
            )
    return resultados


_FRANJAS_BAJA_PENDIENTE: list[tuple[str, float, float]] = [
    ("0 a h/2", 0.0, 0.5),
    ("h/2 a h", 0.5, 1.0),
    ("h a 2h", 1.0, 2.0),
    ("> 2h", 2.0, math.inf),
]
"""Franjas de la tabla de baja pendiente (Fig. 2.4-1), en múltiplos de h."""


def _distancias_borde_por_defecto(h: float, L: float) -> list[tuple[str, float]]:
    """Punto representativo (el medio del tramo que existe) de cada
    franja de la tabla de baja pendiente (Fig. 2.4-1) que efectivamente
    cae sobre la cubierta: si la cubierta mide L en la dirección del
    viento, las franjas que empiezan en L o más allá no existen y no se
    informan (p. ej. con L < 2h no hay zona "> 2h")."""

    puntos = []
    for etiqueta, desde, hasta in _FRANJAS_BAJA_PENDIENTE:
        x0, x1 = desde * h, min(hasta * h, L)
        if x0 < L:
            puntos.append((etiqueta, (x0 + x1) / 2.0))
    return puntos


def ensamblar_cubierta(
    planta: PlantaEdificio,
    direccion: DireccionViento,
    v: float,
    kzt: float,
    kd: float,
    ke: float,
    categoria_exposicion: CategoriaExposicion,
    clasificacion: ClasificacionCerramiento,
    g: float,
    qz_abertura: float | None = None,
) -> list[ZonaPresion]:
    """Presiones de diseño netas de las zonas de cubierta para una
    dirección de viento, eligiendo automáticamente la tabla de la
    Figura 2.4-1 aplicable (barlovento/sotavento por ángulo si
    ``direccion`` es normal a la cumbrera y theta>=10°; zonas por
    distancia al borde en caso contrario -- ver Bloque 1e).

    Todas las superficies de cubierta usan q=qh (Art. 2.4.1, Fig. 2.4-1:
    tabla de cubiertas explícitamente "para usar con qh").
    """

    geometria = geometria_para_direccion(planta, direccion)
    qh = calcular_qh(geometria.h, v, kzt, kd, ke, categoria_exposicion)

    zonas_cp: list[tuple[str, float]] = []
    if direccion == DireccionViento.NORMAL_A_CUMBRERA and geometria.theta >= 10:
        casos_bl = cp_cubierta_normal_cumbrera_barlovento(geometria.theta, geometria.h, geometria.L)
        cp_sot = cp_cubierta_normal_cumbrera_sotavento(geometria.theta, geometria.h, geometria.L)
        zonas_cp = [
            ("Cubierta a barlovento - caso succión", casos_bl.succion),
            ("Cubierta a barlovento - caso presión", casos_bl.presion),
            ("Cubierta a sotavento", cp_sot),
        ]
        ref = "Fig. 2.4-1 (cubiertas, normal a cumbrera theta>=10°) / Art. 2.4.1"
    else:
        for etiqueta_zona, distancia in _distancias_borde_por_defecto(geometria.h, geometria.L):
            casos = cp_cubierta_zona_baja_pendiente(geometria.h, geometria.L, distancia)
            zonas_cp.append((f"Cubierta, zona {etiqueta_zona} - caso succión", casos.succion))
            zonas_cp.append((f"Cubierta, zona {etiqueta_zona} - caso presión", casos.presion))
        ref = "Fig. 2.4-1 (cubiertas, theta<10° o paralela a cumbrera) / Art. 2.4.1"

    resultados: list[ZonaPresion] = []
    for nombre, cp in zonas_cp:
        for etiqueta_gcpi, es_positivo, gcpi_val in _casos_gcpi(clasificacion):
            qi = calcular_qi(clasificacion, es_positivo, qh, qz_abertura)
            p = calcular_presion_neta(qh, g, cp, qi, gcpi_val)
            resultados.append(
                ZonaPresion(
                    nombre=f"{nombre} ({etiqueta_gcpi})",
                    cp=cp,
                    q_utilizado=qh,
                    qi_utilizado=qi,
                    gcpi_utilizado=gcpi_val,
                    p_neta=p,
                    articulo_ref=ref,
                )
            )
    return resultados


def _por_direccion(valor, direccion: DireccionViento):
    """``valor`` puede ser un escalar (el mismo para ambas direcciones) o un mapa dirección → valor."""
    if isinstance(valor, Mapping):
        return valor[direccion]
    return valor


def ensamblar_edificio(
    planta: PlantaEdificio,
    v: float,
    kzt: float | Mapping[DireccionViento, float],
    kd: float,
    ke: float,
    categoria_exposicion: CategoriaExposicion,
    clasificacion: ClasificacionCerramiento,
    g: float,
    qz_abertura: float | None | Mapping[DireccionViento, float | None] = None,
) -> dict[DireccionViento, list[ZonaPresion]]:
    """Ensamblado completo: presiones de pared + cubierta, para las 2
    direcciones normales de viento (Art. 2.4.6: el SPRFV se debe
    calcular para viento normal y paralelo a la cumbrera).

    ``kzt`` y ``qz_abertura`` aceptan un valor por dirección (Art. 1.8: el factor topográfico depende de la
    dirección del viento, p. ej. una escarpa que solo afecta al viento de un sentido); un escalar vale para ambas.
    """

    resultado: dict[DireccionViento, list[ZonaPresion]] = {}
    for direccion in DireccionViento:
        kzt_d, qza_d = _por_direccion(kzt, direccion), _por_direccion(qz_abertura, direccion)
        paredes = ensamblar_paredes(
            planta, direccion, v, kzt_d, kd, ke, categoria_exposicion, clasificacion, g, qz_abertura=qza_d
        )
        cubierta = ensamblar_cubierta(
            planta, direccion, v, kzt_d, kd, ke, categoria_exposicion, clasificacion, g, qz_abertura=qza_d
        )
        resultado[direccion] = paredes + cubierta
    return resultado
