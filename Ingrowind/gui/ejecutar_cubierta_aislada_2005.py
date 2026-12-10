#!/usr/bin/env python3
"""Cubierta aislada según CIRSOC 102-2005, Anexo I: p = qh·G·Cpn (G = 0,85), Cpn de las Tablas I.1 y I.2.

Coeficientes globales (elementos que soportan la cubierta) y locales por zona (Fig. I.1), con la relación de bloqueo ζ.
Fuera de alcance: cubiertas múltiples (Tabla I.3), fuerzas de fricción (Tabla I.4) y cubiertas curvas."""

from __future__ import annotations

import argparse
import math
from dataclasses import dataclass, field

from gui.ejecutar_cubierta_aislada import calcular_resultados_ca
from gui.ejecutar_edificio_sprfv import ErrorEntrada
from gui.ejecutar_edificio_sprfv_2005 import _importancia, _validar_2005, v_2005
from viento102.cubierta_aislada_2005 import coeficientes as c
from viento102.edificio_sprfv_2005.constantes import KD_EDIFICIOS_2005, ExposicionA05
from viento102.edificio_sprfv_2005.presion_dinamica import calcular_qz_2005

FORMAS_2005 = {c.VERTIENTE_UNICA: "Vertiente única", c.DOS_AGUAS: "Dos aguas (θ < 0: diedro negativo)"}


@dataclass(frozen=True)
class FilaCA2005:
    zona: str                 # «Global» o «Zona A»…
    cpn_max: float
    cpn_min: float
    p_max: float
    p_min: float
    detalle: str = ""


@dataclass
class ResultadoCA2005:
    args: argparse.Namespace
    exposicion: ExposicionA05
    kd: float
    importancia: float
    v: float
    qh_global: float
    qh_local: float
    g: float
    fuente: str
    global_: FilaCA2005
    locales: list[FilaCA2005]
    resultantes: list[str]
    cenefas: list[str]
    avisos: list[str] = field(default_factory=list)
    norma: str = "2005"

    @property
    def qh(self) -> float:
        return self.qh_global


def calcular_resultados_ca_2005(args: argparse.Namespace) -> ResultadoCA2005:
    if args.forma not in FORMAS_2005:
        raise ErrorEntrada(f"Forma de cubierta inválida: {args.forma!r}")
    W, L, h = args.ancho_w, args.largo_l, args.altura
    if min(W, L, h) <= 0:
        raise ErrorEntrada("W, L y h deben ser positivos.")
    lo, hi = c.RANGO_THETA[args.forma]
    if not (lo <= args.theta <= hi):
        raise ErrorEntrada(f"θ = {args.theta:g}° fuera de la {c.FUENTE[args.forma]} ({lo:g}° a {hi:g}°).")
    zeta = getattr(args, "zeta", 0.0) or 0.0
    if not (0.0 <= zeta <= 1.0):
        raise ErrorEntrada("La relación de bloqueo ζ debe estar entre 0 y 1 (Anexo I.2).")
    try:
        exposicion = ExposicionA05(args.exposicion)
    except ValueError as exc:
        raise ErrorEntrada(f"Categoría de exposición inválida: {args.exposicion!r}") from exc
    avisos = _validar_2005(args)
    v, i = v_2005(args), _importancia(args)
    alero_alto = bool(getattr(args, "alero_alto", False))
    try:
        qh_g = calcular_qz_2005(h, v, args.kzt, KD_EDIFICIOS_2005, i, exposicion, caso=2)
        qh_l = calcular_qz_2005(h, v, args.kzt, KD_EDIFICIOS_2005, i, exposicion, caso=1)
        g = c.G_CUBIERTA_AISLADA if args.g is None else args.g
        fila = lambda zona, etiqueta, qh, det="": _fila(args.forma, args.theta, zona, etiqueta, zeta, alero_alto, qh, g, det)  # noqa: E731
        glob = fila("global", "Global", qh_g)
        desc = c.zonas_locales(args.forma, W, L)
        locales = [fila(z, f"Zona {z}", qh_l, desc[z]) for z in c.ZONAS[args.forma]]
    except ValueError as exc:
        raise ErrorEntrada(f"Error: {exc}") from exc
    res = _resultantes(args, glob, W, L)
    cenefas = []
    hc = getattr(args, "cenefa", None)
    if hc is not None:
        if hc <= 0:
            raise ErrorEntrada("La altura de la cenefa debe ser positiva.")
        for nombre, cp in (("barlovento", c.CPN_CENEFA_BARLOVENTO), ("sotavento", c.CPN_CENEFA_SOTAVENTO)):
            p = qh_g * g * cp
            cenefas.append(f"Cenefa / tímpano a {nombre}: p = qh·G·Cpn = {qh_g:.1f}·{g:g}·{cp:g} = {p:.0f} N/m² "
                           f"→ {p * hc:.0f} N por metro de longitud (h cenefa = {hc:g} m) [Anexo I.5]")
    if zeta > 0 and args.forma == c.VERTIENTE_UNICA:
        avisos.append(f"ζ = {zeta:g}: bloqueo hacia el alero {'más alto' if alero_alto else 'más bajo'} a sotavento (Nota 2, Tabla I.1).")
    if qh_l != qh_g:
        avisos.append(f"qh global (Caso 2) = {qh_g:.1f} N/m²; qh de las zonas locales (C&R, Caso 1) = {qh_l:.1f} N/m² (Tabla 5).")
    if getattr(args, "altitud", 0):
        avisos.append("La altitud (Ke, Art. 1.12) es de la edición 2025: no interviene en el cálculo 2005.")
    return ResultadoCA2005(args, exposicion, KD_EDIFICIOS_2005, i, v, qh_g, qh_l, g, c.FUENTE[args.forma], glob, locales,
                           res, cenefas, avisos)


def _fila(forma, theta, zona, etiqueta, zeta, alero_alto, qh, g, detalle) -> FilaCA2005:
    p = c.cpn(forma, theta, zona, zeta, alero_alto)
    return FilaCA2005(etiqueta, p.maximo, p.minimo, qh * g * p.maximo, qh * g * p.minimo, detalle)


def _resultantes(args, glob: FilaCA2005, W: float, L: float) -> list[str]:
    if args.forma == c.VERTIENTE_UNICA:
        area = W * L
        return [f"Fuerza normal total: Fmáx = {glob.p_max * area / 1000:.2f} kN, Fmín = {glob.p_min * area / 1000:.2f} kN "
                f"(área W·L = {area:.1f} m²), con el centro de presión a 0,3·W = {c.POSICION_CENTRO_PRESION_VU * W:.2f} m del borde "
                "a barlovento [Anexo I.4]."]
    area = W * L / 2
    return [f"Cada faldón (área {area:.1f} m²): Fmáx = {glob.p_max * area / 1000:.2f} kN, Fmín = {glob.p_min * area / 1000:.2f} kN, "
            "aplicada en el centro del faldón [Anexo I.4].",
            "Además se debe verificar un faldón con la presión máxima o mínima y el otro descargado [Anexo I.4]."]


_ANCHO = 90


def generar_reporte_ca_2005(args: argparse.Namespace) -> str:
    r = calcular_resultados_ca_2005(args)
    a = r.args
    zeta = getattr(a, "zeta", 0.0) or 0.0
    L = ["═" * _ANCHO, "MEMORIA DE CÁLCULO — CUBIERTA AISLADA (CIRSOC 102-2005, Anexo I)", "═" * _ANCHO, "",
         "1. Datos",
         f"  {FORMAS_2005[a.forma]}, θ = {a.theta:g}°, W = {a.ancho_w:g} m (sentido de la pendiente), L = {a.largo_l:g} m (a lo largo del "
         f"alero/cumbrera), h = {a.altura:g} m",
         f"  Relación de bloqueo ζ = {zeta:g}",
         f"  V = {r.v:g} m/s (2005), exposición {a.exposicion}, Kzt = {a.kzt:g}, I = {r.importancia:g} [Tabla 1]", "",
         "2. Presión dinámica  [Art. 5.10, Ec. 13]",
         f"  Kd = {r.kd:g} [Tabla 6]    G = {r.g:g} [Anexo I.1]",
         f"  qh (global, Caso 2 de la Tabla 5) = {r.qh_global:.1f} N/m²;  qh (zonas locales, Caso 1) = {r.qh_local:.1f} N/m²", "",
         f"3. Elementos que soportan la cubierta  —  p = qh·G·Cpn, coeficientes globales [Anexo I.1 e I.4, {r.fuente}]",
         f"  {'':<9}{'Cpn máx':>9}{'Cpn mín':>9}{'p máx [N/m²]':>14}{'p mín [N/m²]':>14}", "  " + "─" * 56,
         f"  {r.global_.zona:<9}{r.global_.cpn_max:>+9.2f}{r.global_.cpn_min:>+9.2f}{r.global_.p_max:>+14.0f}{r.global_.p_min:>+14.0f}"]
    L += [f"  {x}" for x in r.resultantes]
    L += ["", f"4. Revestimiento y fijaciones  —  coeficientes locales por zona [Anexo I.3, Fig. I.1, {r.fuente}]",
          "  Donde se superponen zonas se toma el mayor de los dos valores.",
          f"  {'Zona':<8}{'Cpn máx':>9}{'Cpn mín':>9}{'p máx [N/m²]':>14}{'p mín [N/m²]':>14}   Ubicación", "  " + "─" * 86]
    L += [f"  {f.zona:<8}{f.cpn_max:>+9.2f}{f.cpn_min:>+9.2f}{f.p_max:>+14.0f}{f.p_min:>+14.0f}   {f.detalle}" for f in r.locales]
    if r.cenefas:
        L += ["", "5. Cenefas y tímpanos (cargas horizontales)"] + [f"  {x}" for x in r.cenefas]
    L += ["", f"{6 if r.cenefas else 5}. Observaciones"] + [f"  · {x}" for x in r.avisos]
    L += ["  · Cpn es presión neta (ambas superficies): no se resta GCpi. Signo +: hacia abajo (Fig. I.1a).",
          "  · Los casos de carga cubren todas las direcciones de viento (Tablas I.1 y I.2, Nota 3).",
          "  · No incluye cubiertas múltiples (Tabla I.3) ni fuerzas de fricción (Tabla I.4).",
          "  · Valores transcritos del Anexo I del PDF; sin revisión técnica externa."]
    return "\n".join(L)


def _args_2025(args: argparse.Namespace) -> argparse.Namespace:
    a = argparse.Namespace(**vars(args))
    a.largo, a.ancho = args.ancho_w, args.largo_l
    a.forma = c.VERTIENTE_UNICA if args.forma == c.VERTIENTE_UNICA else ("dos_aguas" if args.theta >= 0 else "dos_aguas_diedro_negativo")
    a.theta = abs(args.theta)
    a.bloqueo = (getattr(args, "zeta", 0.0) or 0.0) > 0
    a.area = getattr(args, "area", None) or 1.0
    if a.exposicion == "A":
        a.exposicion = "B"
    return a


def generar_reporte_comparacion_ca(args: argparse.Namespace) -> str:
    r = calcular_resultados_ca_2005(args)
    L = ["═" * _ANCHO, "COMPARACIÓN CUBIERTA AISLADA — CIRSOC 102-2005 vs CIRSOC 102-25", "═" * _ANCHO,
         "  Las dos ediciones organizan los coeficientes de distinta forma (2005: global + zonas A-D por Cpn; 2025: CNW/CNL y",
         "  zonas 1-3 por banda de área): se comparan las envolventes de presión sobre la cubierta.", ""]
    try:
        r25 = calcular_resultados_ca(_args_2025(args))
    except (ErrorEntrada, ValueError) as exc:
        L.append(f"  La edición 2025 no es aplicable con estos datos: {str(exc).splitlines()[0]}")
        L += [f"  qh 2005 = {r.qh_global:.1f} N/m²"]
        return "\n".join(L)
    p25_sprfv = [p for f in r25.normal for p in (f.pw, f.pl)]
    p25_cr = [p for f in r25.cr for p in (f.p_positiva, f.p_negativa)]
    loc05 = [p for f in r.locales for p in (f.p_max, f.p_min)]

    def var(a, b):
        if not a:
            return "—"
        v = (abs(b) - abs(a)) / abs(a) * 100
        return f"{(0.0 if abs(v) < 0.05 else v):+.1f} %"

    filas = [("qh [N/m²]", r.qh_global, r25.qh), ("SPRFV p máx [N/m²]", r.global_.p_max, max(p25_sprfv)),
             ("SPRFV p mín [N/m²]", r.global_.p_min, min(p25_sprfv)), ("C&R p máx [N/m²]", max(loc05), max(p25_cr)),
             ("C&R p mín [N/m²]", min(loc05), min(p25_cr))]
    L += [f"  {'':<24}{'2005':>12}{'2025':>12}{'Var.':>10}"]
    L += [f"  {n:<24}{a:>12.0f}{b:>12.0f}{var(a, b):>10}" for n, a, b in filas]
    L += ["", "  Variación sobre la magnitud: «+» = más carga en la 2025. La 2025 usa el área efectiva del formulario",
          "  (1 m² si no se indica) y la 2005 no depende del área. Exposición A: la 2025 se calculó con B."]
    return "\n".join(L)
