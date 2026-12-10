#!/usr/bin/env python3
"""Cartel libre lleno / pared libre llena según CIRSOC 102-2005, Art. 5.13: F = qz·G·Cf·Af (Ec. 20), Cf de la Tabla 11.

Diferencias con la 2025 (Art. 4.4.1): qz se evalúa a la altura del **baricentro** del área (no a h), Cf sale de la
Tabla 11 (sin Casos C ni reducciones por porosidad o dos caras) y rigen I (Tabla 1) y Kd = 0,85 (Tabla 6)."""

from __future__ import annotations

import argparse
import math
from dataclasses import dataclass, field

from gui.ejecutar_cartel import ResultadoCartel, calcular_resultados_cartel
from gui.ejecutar_edificio_sprfv import ErrorEntrada
from gui.ejecutar_edificio_sprfv_2005 import _importancia, _validar_2005, v_2005
from viento102.cartel_2005 import coeficientes as c
from viento102.edificio_sprfv_2005.constantes import ExposicionA05
from viento102.edificio_sprfv_2005.presion_dinamica import G_RIGIDO_POR_DEFECTO_2005, calcular_qz_2005

KD_CARTELES_LLENOS_2005 = 0.85         # Tabla 6
TIPOS_2005 = {"lleno": "Cartel / pared libre llena (Tabla 11)", "abierto": "Cartel abierto / reticulado (Tabla 12)",
              "torre_cuadrada": "Torre reticulada cuadrada (Tabla 13)", "torre_triangular": "Torre reticulada triangular (Tabla 13)"}


@dataclass
class ResultadoCartel2005:
    args: argparse.Namespace
    exposicion: ExposicionA05
    kd: float
    importancia: float
    v: float
    z_baricentro: float
    qz: float
    g: float
    area_m2: float
    cf: float
    condicion: str
    relacion: float
    fuerza_n: float
    excentricidad_m: float
    avisos: list[str] = field(default_factory=list)
    norma: str = "2005"
    tipo: str = "lleno"
    epsilon: float | None = None
    tabla: str = "Tabla 11"

    # Nombres de ``ResultadoCartel`` (2025) que usan la escena 3D, las tarjetas y el esquema.
    caso_c: list = field(default_factory=list)
    caso_c_nota: str = ""

    @property
    def qh(self) -> float:
        return self.qz

    @property
    def cf_diseno(self) -> float:
        return self.cf

    @property
    def fuerza_ab_n(self) -> float:
        return self.fuerza_n

    @property
    def b_s(self) -> float:
        return self.args.ancho / self.args.alto


def calcular_resultados_cartel_2005(args: argparse.Namespace) -> ResultadoCartel2005:
    B, s, h = args.ancho, args.alto, args.altura
    if min(B, s, h) <= 0:
        raise ErrorEntrada("El ancho B, la dimensión vertical s y la altura h deben ser positivos.")
    if s > h + 1e-9:
        raise ErrorEntrada(f"s = {s:g} m es mayor que h = {h:g} m: h es la altura del borde superior sobre el terreno.")
    try:
        exposicion = ExposicionA05(args.exposicion)
    except ValueError as exc:
        raise ErrorEntrada(f"Categoría de exposición inválida: {args.exposicion!r}") from exc
    avisos = _validar_2005(args)
    v, i = v_2005(args), _importancia(args)
    tipo = getattr(args, "tipo", None) or "lleno"
    if tipo not in TIPOS_2005:
        raise ErrorEntrada(f"Tipo de estructura inválido: {tipo!r}")
    solidez = getattr(args, "solidez", None)
    if tipo == "lleno" and solidez is not None:
        if not (c.POROSIDAD_MINIMA_SOLIDEZ <= solidez <= 1.0):
            raise ErrorEntrada("La solidez ε debe estar entre 0,70 y 1,00 para un cartel lleno.",
                               "Con aberturas de 30 % o más del área total el cartel es «abierto» (Nota 2, Tabla 11): elegí el tipo «Cartel abierto / reticulado» (Tabla 12).")
        avisos.append("Aberturas < 30 %: se trata como cartel lleno, sin reducción de Cf (Nota 2, Tabla 11).")
    if tipo != "lleno" and solidez is None:
        raise ErrorEntrada("Indicá la solidez ε (área sólida / área total de una cara).")
    if getattr(args, "espesor", None) is not None:
        avisos.append("La edición 2005 no tiene reducción por cartel de dos caras cerradas: se ignoró el espesor.")
    z = h - s / 2.0
    qz = calcular_qz_2005(z, v, args.kzt, KD_CARTELES_LLENOS_2005, i, exposicion, caso=2)
    g = args.g if args.g is not None else G_RIGIDO_POR_DEFECTO_2005
    area = B * s
    tabla, eps = "Tabla 11", None
    if tipo == "lleno":
        cf, condicion, rel = c.cf_cartel_2005(B, s, h)
        if rel > (40.0 if condicion.startswith("a nivel") else 80.0):
            avisos.append("Relación fuera de la Tabla 11: se mantiene el último valor (Cf = 2,0), sin extrapolar.")
    else:
        eps, rel = solidez, solidez
        circ = (getattr(args, "elementos", None) or "planos") == "circulares"
        try:
            if tipo == "abierto":
                tabla = "Tabla 12"
                d = getattr(args, "diametro", None)
                if circ and (d is None or d <= 0):
                    raise ErrorEntrada("Indicá el diámetro D de los elementos circulares [m].")
                d_raiz = (d or 0.0) * math.sqrt(qz)
                cf = c.cf_abierto_2005(eps, circ, d_raiz)
                condicion = ("elementos circulares, D√qz = %.2f %s 5,3" % (d_raiz, "≤" if d_raiz <= 5.3 else ">")) if circ \
                    else "elementos de caras planas"
                area *= eps                                # Nota 3: área sólida proyectada
                avisos.append(f"Af = ε·B·s = {area:.2f} m² (área sólida proyectada, Tabla 12 Nota 3).")
            else:
                tabla = "Tabla 13"
                diag = bool(getattr(args, "diagonal", False))
                seccion = "cuadrada" if tipo == "torre_cuadrada" else "triangular"
                cf = c.cf_torre_2005(eps, seccion, diag, circ)
                condicion = f"torre {seccion}" + (", viento en la diagonal (Nota 4)" if diag else "") \
                    + (", elementos circulares (Nota 3)" if circ else "")
                area *= eps                                # Nota 1: área sólida de una cara
                avisos.append(f"Af = ε·B·s = {area:.2f} m² (área sólida de una cara, Tabla 13 Nota 1).")
        except ValueError as exc:
            raise ErrorEntrada(str(exc)) from exc
    if z < 5.0:
        avisos.append(f"Baricentro a z = {z:g} m < 5 m: Kz se evalúa en 5 m (Tabla 5, Caso 2).")
    kd = KD_CARTELES_LLENOS_2005       # Tabla 6: carteles llenos, abiertos y torres triangulares / cuadradas: 0,85
    return ResultadoCartel2005(args, exposicion, kd, i, v, z, qz, g, area, cf, condicion, rel,
                               qz * g * cf * area, c.EXCENTRICIDAD_RELATIVA * B if tipo == "lleno" else 0.0, avisos,
                               tipo=tipo, epsilon=eps, tabla=tabla,
                               caso_c_nota="La edición 2005 no tiene Caso C (solo Casos I y II de la Nota 4).")


_ANCHO = 88


def generar_reporte_cartel_2005(args: argparse.Namespace) -> str:
    r = calcular_resultados_cartel_2005(args)
    a = r.args
    L = ["═" * _ANCHO, f"MEMORIA DE CÁLCULO — {TIPOS_2005[r.tipo].upper()} (CIRSOC 102-2005, Art. 5.13)", "═" * _ANCHO, "",
         "1. Datos",
         f"  Ancho B = {a.ancho:g} m, alto s = {a.alto:g} m, altura del borde superior h = {a.altura:g} m",
         f"  V = {r.v:g} m/s (2005), exposición {a.exposicion}, Kzt = {a.kzt:g}, I = {r.importancia:g} [Tabla 1]",
         f"  Área bruta B·s = {a.ancho * a.alto:.2f} m²" + (f", ε = {r.epsilon:g}" if r.epsilon is not None else "")
         + f"  →  Af = {r.area_m2:.2f} m²", "",
         "2. Presión dinámica  [Art. 5.10, Ec. 13: qz = 0,613·Kz·Kzt·Kd·V²·I]",
         f"  Kd = {r.kd:g} [Tabla 6]    G = {r.g:g} [Art. 5.8.1]",
         f"  qz a la altura del baricentro z = h − s/2 = {r.z_baricentro:g} m [Art. 5.13] → qz = {r.qz:.1f} N/m²", "",
         f"3. Fuerza  —  F = qz·G·Cf·Af  [Ec. 20, {r.tabla}]",
         f"  Condición: {r.condicion}; relación = {r.relacion:.2f}  →  Cf = {r.cf:.3f}",
         f"  F = {r.qz:.1f} · {r.g:g} · {r.cf:.3f} · {r.area_m2:.2f} = {r.fuerza_n:.0f} N  ({r.fuerza_n / 1000:.2f} kN)",
         ] + ([
         "  · Caso I (Nota 4): resultante normal a la cara, en la vertical por el centro geométrico.",
         f"  · Caso II (Nota 4): misma fuerza a e = 0,2·B = {r.excentricidad_m:.2f} m del eje vertical central."]
         if r.tipo == "lleno" else ["  · Las fuerzas actúan en la dirección del viento (Tabla 12 Nota 2 / Tabla 13)."]) + ["",
         "4. Observaciones"]
    L += [f"  · {x}" for x in r.avisos]
    L += ["  · Carteles adosados a pared: no implementado.", "  · Valores sin revisión técnica externa."]
    return "\n".join(L)


def calcular_comparacion_cartel(args: argparse.Namespace) -> tuple[ResultadoCartel2005, ResultadoCartel]:
    """(2005, 2025) con los mismos datos; la exposición A se compara contra B de la 2025."""
    r05 = calcular_resultados_cartel_2005(args)
    a25 = argparse.Namespace(**vars(args))
    if a25.exposicion == "A":
        a25.exposicion = "B"
    return r05, calcular_resultados_cartel(a25)


def generar_reporte_comparacion_cartel(args: argparse.Namespace) -> str:
    if (getattr(args, "tipo", None) or "lleno") != "lleno":
        return ("COMPARACIÓN CARTEL — CIRSOC 102-2005 vs CIRSOC 102-25\n\n  La comparación está disponible solo para carteles llenos "
                "(la 2025 resuelve abiertos y reticulados en otro capítulo, no implementado aquí).")
    r05, r25 = calcular_comparacion_cartel(args)
    var = (abs(r25.fuerza_ab_n) - abs(r05.fuerza_n)) / abs(r05.fuerza_n) * 100 if r05.fuerza_n else math.nan
    L = ["═" * _ANCHO, "COMPARACIÓN CARTEL — CIRSOC 102-2005 vs CIRSOC 102-25", "═" * _ANCHO,
         f"  {'':<26}{'2005':>14}{'2025':>14}",
         f"  {'V [m/s]':<26}{r05.v:>14.1f}{r25.args.v:>14.1f}",
         f"  {'z de qz [m]':<26}{r05.z_baricentro:>14.2f}{r25.args.altura:>14.2f}   (2005: baricentro; 2025: h)",
         f"  {'qz [N/m²]':<26}{r05.qz:>14.1f}{r25.qh:>14.1f}",
         f"  {'Cf':<26}{r05.cf:>14.3f}{r25.cf_diseno:>14.3f}",
         f"  {'F Caso A/I [kN]':<26}{r05.fuerza_n / 1000:>14.2f}{r25.fuerza_ab_n / 1000:>14.2f}",
         f"  {'e [m]':<26}{r05.excentricidad_m:>14.2f}{r25.excentricidad_m:>14.2f}",
         f"  Variación 2025 vs 2005 en F: {(0.0 if abs(var) < 0.05 else var):+.1f} % (sobre la magnitud; «+» = más carga en la 2025)"]
    if r25.caso_c:
        L.append("  La 2025 exige además el Caso C (franjas, B/s ≥ 2); la 2005 no lo tiene.")
    if r05.args.exposicion == "A":
        L.append("  Exposición A (solo 2005): la 2025 se calculó con B.")
    L += [f"  · {x}" for x in r05.avisos]
    return "\n".join(L)
