#!/usr/bin/env python3
"""Runner de Componentes y Revestimientos (C&R) de Edificio, Parte 1 (h <= 20 m).

Pipeline puro, sin UI (la pestaña PySide6 y los tests lo reusan): arma la presión de diseño
de cada zona de paredes y cubierta con la Ec. (5.3-1), p = qh·[(GCp) − (GCpi)], para el área
tributaria efectiva pedida, y aplica la presión mínima del Art. 5.2.2 (0,80 kN/m²).

Alcance de esta versión: paredes (Fig. 5.3-1) y cubierta plana / a dos aguas / a cuatro aguas
(Figs. 5.3-2A a 5.3-2G). Las demás formas de cubierta de la Parte 1 (escalonada, vertiente
única, diente de sierra, cúpula, abovedada) y la Parte 2 (h > 20 m) tienen núcleo en
``viento102/edificio_cr/`` pero todavía no están en este runner. Como en el SPRFV, no se deriva
la geometría de zonas: se informan el GCp y la presión de cada zona y la distancia 'a'.
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass

from gui.ejecutar_edificio_sprfv import _NOMBRES_CLASIFICACION, ErrorEntrada
from viento102.edificio_cr.coeficientes_presion_cr import (
    CasosCpCR,
    ZonaCubierta,
    ZonaPared,
    gcp_cubierta_baja_pendiente,
    gcp_cubierta_cuatro_aguas_inclinada,
    gcp_cubierta_dos_aguas_inclinada,
    gcp_pared,
)
from viento102.edificio_cr.ensamblado_cr import (
    PRESION_MINIMA_CR_N_M2,
    aplicar_presion_minima,
    calcular_presion_cr,
)
from viento102.edificio_cr.zonificacion import calcular_a
from viento102.edificio_sprfv.altitud import calcular_ke
from viento102.edificio_sprfv.direccionalidad import obtener_kd_edificio
from viento102.edificio_sprfv.presion_dinamica import calcular_qh
from viento102.edificio_sprfv.presion_interna import GCpi, obtener_gcpi
from viento102.edificio_sprfv.tipos import CategoriaExposicion, PlantaEdificio

H_MAXIMA_PARTE_1_M = 20.0
THETA_BAJA_PENDIENTE = 7.0
FORMAS_CUBIERTA = ("dos_aguas", "cuatro_aguas")
AREAS_TABLA_M2 = (1.0, 2.0, 5.0, 10.0, 20.0, 50.0, 100.0)


@dataclass(frozen=True)
class FilaCR:
    """Una zona (pared o cubierta) evaluada para un área tributaria dada. Las presiones están
    en N/m²; `p_*` es el valor de la Ec. 5.3-1 y `p_*_dis` el mismo valor con el piso del
    Art. 5.2.2 aplicado (el que se usa para diseñar)."""

    elemento: str                 # "Pared" | "Cubierta"
    zona: str
    area_m2: float
    gcp_positivo: float
    gcp_negativo: float
    p_positiva: float
    p_negativa: float
    p_positiva_dis: float
    p_negativa_dis: float
    articulo_ref: str


@dataclass
class ResultadoCR:
    args: argparse.Namespace
    planta: PlantaEdificio
    exposicion: CategoriaExposicion
    kd: float
    ke: float
    qh: float
    gcpi: GCpi
    a: float
    figura_cubierta: str
    filas: list[FilaCR]
    tabla_areas: list[FilaCR]     # mismas zonas para AREAS_TABLA_M2 (sensibilidad al área)


def _zonas_cubierta(theta: float, incluir_zona_1_prima: bool) -> list[ZonaCubierta]:
    if theta <= THETA_BAJA_PENDIENTE:
        zonas = [ZonaCubierta.ZONA_1, ZonaCubierta.ZONA_2, ZonaCubierta.ZONA_3]
        return ([ZonaCubierta.ZONA_1_PRIMA] if incluir_zona_1_prima else []) + zonas
    return [ZonaCubierta.ZONA_1, ZonaCubierta.ZONA_2, ZonaCubierta.ZONA_3]


def _figura_cubierta(forma: str, theta: float) -> str:
    if theta <= THETA_BAJA_PENDIENTE:
        return "Fig. 5.3-2A (cubierta plana / baja pendiente)"
    if forma == "dos_aguas":
        return ("Fig. 5.3-2B (7°<θ≤20°)" if theta <= 20 else
                "Fig. 5.3-2C (20°<θ≤27°)" if theta <= 27 else "Fig. 5.3-2D (27°<θ≤45°)")
    return ("Fig. 5.3-2E (7°<θ≤20°)" if theta <= 20 else
            "Fig. 5.3-2F (20°<θ≤27°)" if theta <= 27 else "Fig. 5.3-2F/2G (27°<θ≤45°, interpolada)")


def _gcp_cubierta(forma: str, theta: float, zona: ZonaCubierta, area: float, con_voladizo: bool) -> CasosCpCR:
    if theta <= THETA_BAJA_PENDIENTE:
        return gcp_cubierta_baja_pendiente(zona, area, con_voladizo)
    if forma == "dos_aguas":
        return gcp_cubierta_dos_aguas_inclinada(theta, zona, area)
    return gcp_cubierta_cuatro_aguas_inclinada(theta, zona, area)


def _fila(elemento: str, zona: str, area: float, gcp: CasosCpCR, qh: float, gcpi: GCpi, ref: str) -> FilaCR:
    # Máxima presión positiva: GCp(+) con la presión interna de succión (−GCpi);
    # máxima succión: GCp(−) con la presión interna positiva (+GCpi). Ec. 5.3-1.
    p_pos = calcular_presion_cr(qh, gcp.positivo, gcpi.negativo)
    p_neg = calcular_presion_cr(qh, gcp.negativo, gcpi.positivo)
    return FilaCR(elemento, zona, area, gcp.positivo, gcp.negativo, p_pos, p_neg,
                  aplicar_presion_minima(p_pos), aplicar_presion_minima(p_neg), ref)


def _evaluar(area: float, forma: str, theta: float, qh: float, gcpi: GCpi, figura: str,
             zonas_cubierta: list[ZonaCubierta], con_voladizo: bool) -> list[FilaCR]:
    filas = [
        _fila("Pared", f"Zona {z.value}", area, gcp_pared(z, area, theta), qh, gcpi, "Fig. 5.3-1")
        for z in (ZonaPared.ZONA_4, ZonaPared.ZONA_5)
    ]
    for z in zonas_cubierta:
        filas.append(_fila("Cubierta", f"Zona {z.value}", area,
                           _gcp_cubierta(forma, theta, z, area, con_voladizo), qh, gcpi, figura))
    return filas


def calcular_resultados_cr(args: argparse.Namespace) -> ResultadoCR:
    """Corre el pipeline de C&R. Levanta `ErrorEntrada` ante datos inválidos o fuera de alcance."""
    try:
        planta = PlantaEdificio(args.cumbrera, args.normal_cumbrera, args.altura, args.theta)
    except ValueError as exc:
        raise ErrorEntrada(f"Error en la geometría de planta: {exc}") from exc
    if planta.h > H_MAXIMA_PARTE_1_M:
        raise ErrorEntrada(
            f"h = {planta.h:g} m supera {H_MAXIMA_PARTE_1_M:g} m: esta pestaña cubre la Parte 1 del Cap. 5 "
            "(edificios de baja altura).",
            "Para h > 20 m corresponde la Parte 2 (Art. 5.4), todavía no disponible en la interfaz.")
    if args.theta > 45.0:
        raise ErrorEntrada("θ > 45° está fuera del rango de las Figs. 5.3-2B a 5.3-2G.")
    if args.forma not in FORMAS_CUBIERTA:
        raise ErrorEntrada(f"Forma de cubierta inválida: {args.forma!r}")
    if args.area <= 0:
        raise ErrorEntrada("El área tributaria efectiva debe ser mayor que cero.")
    try:
        exposicion = CategoriaExposicion(args.exposicion)
        clasificacion = _NOMBRES_CLASIFICACION[args.clasificacion]
    except (ValueError, KeyError) as exc:
        raise ErrorEntrada(f"Exposición o clasificación de cerramiento inválida: {exc}") from exc

    try:
        kd = obtener_kd_edificio()
        ke = calcular_ke(args.altitud)
        qh = calcular_qh(args.altura, args.v, args.kzt, kd, ke, exposicion)
        a = calcular_a(planta)
    except ValueError as exc:
        raise ErrorEntrada(f"Error: {exc}") from exc

    gcpi = obtener_gcpi(clasificacion)
    figura = _figura_cubierta(args.forma, args.theta)
    zonas = _zonas_cubierta(args.theta, args.zona_1_prima)
    try:
        filas = _evaluar(args.area, args.forma, args.theta, qh, gcpi, figura, zonas, args.voladizo)
        tabla = [f for area in AREAS_TABLA_M2
                 for f in _evaluar(area, args.forma, args.theta, qh, gcpi, figura, zonas, args.voladizo)]
    except ValueError as exc:
        raise ErrorEntrada(f"Error: {exc}") from exc
    return ResultadoCR(args, planta, exposicion, kd, ke, qh, gcpi, a, figura, filas, tabla)


# ----------------------------------------------------------------------------- reporte
_ANCHO = 92


def _linea(f: FilaCR) -> str:
    return (f"  {f.elemento:<8} {f.zona:<9} {f.area_m2:>7.1f} {f.gcp_positivo:>+8.2f} {f.gcp_negativo:>+8.2f} "
            f"{f.p_positiva_dis:>+11.0f} {f.p_negativa_dis:>+11.0f}   {f.articulo_ref}")


_CABECERA = (f"  {'Elemento':<8} {'Zona':<9} {'A [m²]':>7} {'GCp (+)':>8} {'GCp (−)':>8} "
             f"{'p (+) N/m²':>11} {'p (−) N/m²':>11}   Fuente")


def generar_reporte_cr(args: argparse.Namespace) -> str:
    r = calcular_resultados_cr(args)
    t = r.planta
    L = ["═" * _ANCHO, "MEMORIA DE CÁLCULO — C&R de EDIFICIO (CIRSOC 102-25, Cap. 5, Parte 1)", "═" * _ANCHO, "",
         "1. Datos",
         f"  Planta {t.dimension_cumbrera:g} × {t.dimension_normal_cumbrera:g} m, h = {t.h:g} m, θ = {t.theta:g}°, "
         f"cubierta {args.forma.replace('_', ' ')}",
         f"  V = {args.v:g} m/s, exposición {args.exposicion}, cerramiento {args.clasificacion.replace('_', ' ')}, "
         f"Kzt = {args.kzt:g}, altitud {args.altitud:g} m",
         f"  Área tributaria efectiva del elemento: {args.area:g} m²",
         "", "2. Coeficientes generales",
         f"  Kd = {r.kd:g} [Tabla 1.6-1]    Ke = {r.ke:.3f} [Art. 1.12]",
         f"  qh = {r.qh:.1f} N/m² (presión dinámica a h = {t.h:g} m) [Art. 1.13.2]",
         f"  GCpi = +{r.gcpi.positivo:g} / {r.gcpi.negativo:g} [Tabla 1.11-1]",
         f"  Distancia de borde a = {r.a:.2f} m (ancho de zonas de esquina/borde) [Fig. 5.3-1, Notación]",
         f"  Figura de cubierta: {r.figura_cubierta}", "",
         "3. Presiones de diseño para el área indicada  —  p = qh·[(GCp) − (GCpi)]  [Ec. 5.3-1]",
         f"  Con el piso de {PRESION_MINIMA_CR_N_M2:.0f} N/m² (0,80 kN/m²) del Art. 5.2.2. "
         "(+) = hacia la superficie, (−) = succión.",
         _CABECERA, "  " + "─" * (_ANCHO - 2)]
    L += [_linea(f) for f in r.filas]
    L += ["", "4. Sensibilidad al área tributaria  [GCp decrece con el área efectiva]", _CABECERA,
          "  " + "─" * (_ANCHO - 2)]
    previo = None
    for f in r.tabla_areas:
        if previo is not None and f.area_m2 != previo:
            L.append("")
        previo = f.area_m2
        L.append(_linea(f))
    L += ["", "5. Observaciones",
          "  · Cada componente se diseña para la presión positiva y la negativa máximas (Nota 4, Figs. 5.3-1/5.3-2).",
          "  · No se deriva la geometría de zonas: ubicar cada elemento en la zona que le corresponda según las figuras.",
          "  · Formas de cubierta escalonada, vertiente única, diente de sierra, cúpula y abovedada, y edificios de",
          "    h > 20 m: ver núcleo en viento102/edificio_cr/ (aún sin interfaz).",
          "  · Valores sin verificación técnica externa (ver ESTADO_PROYECTO.md, sección 8)."]
    return "\n".join(L)
