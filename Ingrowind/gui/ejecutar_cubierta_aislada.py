#!/usr/bin/env python3
"""Runner de CUBIERTA AISLADA (edificios abiertos): SPRFV (Cap. 2, Art. 2.4.3) y C&R (Cap. 5, Art. 5.5).

Pipeline puro, sin UI: p = qh·G·CN (Ecs. 2.4-3 y 5.5-1; CN ya es neto, sin GCpi).
  · SPRFV viento normal a la cumbrera/generatriz (Figs. 2.4-4/5/6): CNW y CNL, casos de carga A y B.
  · SPRFV viento paralelo (Fig. 2.4-7): un CN por franja de distancia x desde el borde de barlovento.
  · C&R (Figs. 5.5-1/2/3): CN positivo y negativo por zona 1/2/3 y banda de área efectiva.
Aplicabilidad (Art. 5.5.1 / 2.4.3): 0,25 ≤ h/L ≤ 1,0 y θ ≤ 45°.

Fuera de alcance: Art. 2.4.3.1 (carga horizontal de cenefas/parapetos para θ ≤ 5°) y la fuerza de
fricción (Tabla 2.4-1). «Con bloqueo» = columna «con bloqueo» de las figuras (flujo obstruido bajo
la cubierta); el núcleo no documenta la definición exacta: ver la figura.
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass, field

from gui.ejecutar_edificio_sprfv import ErrorEntrada, validar_datos_viento
from viento102.cubierta_aislada import coeficientes_presion_ca as ca
from viento102.cubierta_aislada import coeficientes_presion_sprfv_ca as sp
from viento102.cubierta_aislada.ensamblado_ca import es_aplicable
from viento102.cubierta_aislada.zonificacion_ca import calcular_a_cubierta_aislada
from viento102.edificio_sprfv.altitud import calcular_ke
from viento102.edificio_sprfv.direccionalidad import obtener_kd_edificio
from viento102.edificio_sprfv.factor_rafaga import calcular_g_rigido
from viento102.edificio_sprfv.presion_dinamica import calcular_qh
from viento102.edificio_sprfv.tipos import CategoriaExposicion

FORMAS = {
    "vertiente_unica": "Vertiente única",
    "dos_aguas": "Dos aguas (diedro positivo)",
    "dos_aguas_diedro_negativo": "Dos aguas con diedro negativo",
}
_FIG_SPRFV = {"vertiente_unica": "Fig. 2.4-4", "dos_aguas": "Fig. 2.4-5", "dos_aguas_diedro_negativo": "Fig. 2.4-6"}
_FIG_CR = {"vertiente_unica": "Fig. 5.5-1", "dos_aguas": "Fig. 5.5-2", "dos_aguas_diedro_negativo": "Fig. 5.5-3"}
BANDAS_AREA = ("A ≤ a²", "a² < A ≤ 4a²", "A > 4a²")


@dataclass(frozen=True)
class FilaNormal:
    """SPRFV, viento normal: presiones (N/m²) de las mitades de barlovento (W) y sotavento (L)."""
    direccion: str            # "γ = 0°", "γ = 180°" o "γ = 0° y 180°"
    caso: str                 # "A" | "B"
    cnw: float
    cnl: float
    pw: float
    pl: float


@dataclass(frozen=True)
class FilaParalelo:
    banda: str                # "x ≤ h" ...
    x_desde_m: float
    x_hasta_m: float | None
    caso: str
    cn: float
    p: float


@dataclass(frozen=True)
class FilaCR:
    zona: str
    banda_area: str
    area_m2_ref: str
    cn_positivo: float
    cn_negativo: float
    p_positiva: float
    p_negativa: float


@dataclass
class ResultadoCA:
    args: argparse.Namespace
    qh: float
    g: float
    kd: float
    ke: float
    a: float
    h_l: float
    banda_area: int
    normal: list[FilaNormal]
    paralelo: list[FilaParalelo]
    cr: list[FilaCR]              # zonas 1-3 para la banda del área efectiva pedida
    cr_bandas: list[FilaCR]       # zonas 1-3 para las tres bandas
    figura_sprfv: str
    figura_cr: str
    avisos: list[str] = field(default_factory=list)


def _normal(forma: str, theta: float, bloqueo: bool, qh: float, g: float) -> list[FilaNormal]:
    if forma == "vertiente_unica":
        casos = [("γ = 0°", sp.cn_vertiente_unica(theta, sp.DireccionGamma.GAMMA_0, bloqueo)),
                 ("γ = 180°", sp.cn_vertiente_unica(theta, sp.DireccionGamma.GAMMA_180, bloqueo))]
    elif forma == "dos_aguas":
        casos = [("γ = 0° y 180°", sp.cn_dos_aguas(theta, bloqueo))]
    else:
        casos = [("γ = 0° y 180°", sp.cn_dos_aguas_diedro_negativo(theta, bloqueo))]
    filas = []
    for direccion, c in casos:
        for nombre, par in (("A", c.caso_a), ("B", c.caso_b)):
            filas.append(FilaNormal(direccion, nombre, par.cnw, par.cnl,
                                    sp.presion_de_cn(qh, g, par.cnw), sp.presion_de_cn(qh, g, par.cnl)))
    return filas


def _paralelo(h: float, bloqueo: bool, qh: float, g: float) -> list[FilaParalelo]:
    limites = {sp.BandaDistanciaParalelo.X_MENOR_IGUAL_H: (0.0, h),
               sp.BandaDistanciaParalelo.H_A_2H: (h, 2 * h),
               sp.BandaDistanciaParalelo.MAYOR_2H: (2 * h, None)}
    filas = []
    for banda, (x0, x1) in limites.items():
        c = sp.cn_paralelo_generatriz(banda, bloqueo)
        for nombre, cn in (("A", c.caso_a), ("B", c.caso_b)):
            filas.append(FilaParalelo(banda.value, x0, x1, nombre, cn, sp.presion_de_cn(qh, g, cn)))
    return filas


def _cr(forma: str, theta: float, area: float, a: float, bloqueo: bool, qh: float, g: float) -> list[FilaCR]:
    f = {"vertiente_unica": ca.cn_vertiente_unica, "dos_aguas": ca.cn_dos_aguas,
         "dos_aguas_diedro_negativo": ca.cn_dos_aguas_diedro_negativo}[forma]
    banda = ca._banda_area(area, a)
    ref = (f"≤ {a ** 2:.1f}", f"{a ** 2:.1f}–{4 * a ** 2:.1f}", f"> {4 * a ** 2:.1f}")[banda]
    filas = []
    for z in (ca.ZonaCubiertaAislada.ZONA_1, ca.ZonaCubiertaAislada.ZONA_2, ca.ZonaCubiertaAislada.ZONA_3):
        cn = f(theta, area, a, z, bloqueo)
        filas.append(FilaCR(f"Zona {z.value}", BANDAS_AREA[banda], ref, cn.positivo, cn.negativo,
                            qh * g * cn.positivo, qh * g * cn.negativo))
    return filas


def calcular_resultados_ca(args: argparse.Namespace) -> ResultadoCA:
    """Levanta `ErrorEntrada` ante datos inválidos o fuera del rango de validez de las figuras."""
    if args.forma not in FORMAS:
        raise ErrorEntrada(f"Forma de cubierta inválida: {args.forma!r}")
    if min(args.largo, args.ancho, args.altura) <= 0 or args.area <= 0:
        raise ErrorEntrada("L, B, h y el área efectiva deben ser positivos.")
    if not (0.0 <= args.theta <= 45.0):
        raise ErrorEntrada("θ debe estar entre 0° y 45° (Art. 5.5.1).")
    h_l = args.altura / args.largo
    avisos = validar_datos_viento(args)
    if not es_aplicable(args.altura, args.largo, args.theta):
        raise ErrorEntrada(
            f"h/L = {h_l:.2f} está fuera del rango 0,25 ≤ h/L ≤ 1,0 de las figuras (Art. 5.5.1).",
            "Revisá h y L: L es la dimensión horizontal de la cubierta en la dirección del viento.")
    try:
        exposicion = CategoriaExposicion(args.exposicion)
        kd, ke = obtener_kd_edificio(), calcular_ke(args.altitud)
        g = args.g if args.g is not None else calcular_g_rigido()
        qh = calcular_qh(args.altura, args.v, args.kzt, kd, ke, exposicion)
        a = calcular_a_cubierta_aislada(min(args.largo, args.ancho), args.altura)
        normal = _normal(args.forma, args.theta, args.bloqueo, qh, g)
        paralelo = _paralelo(args.altura, args.bloqueo, qh, g)
        cr = _cr(args.forma, args.theta, args.area, a, args.bloqueo, qh, g)
        cr_bandas = [fila for area in (a ** 2 * 0.5, a ** 2 * 2.0, a ** 2 * 8.0)
                     for fila in _cr(args.forma, args.theta, area, a, args.bloqueo, qh, g)]
    except ValueError as exc:
        raise ErrorEntrada(f"Error: {exc}") from exc
    return ResultadoCA(args, qh, g, kd, ke, a, h_l, ca._banda_area(args.area, a), normal, paralelo, cr, cr_bandas,
                       _FIG_SPRFV[args.forma], _FIG_CR[args.forma], avisos)


# ----------------------------------------------------------------------------- reporte
_ANCHO = 90


def generar_reporte_ca(args: argparse.Namespace) -> str:
    r = calcular_resultados_ca(args)
    a = r.args
    L = ["═" * _ANCHO, "MEMORIA DE CÁLCULO — CUBIERTA AISLADA (CIRSOC 102-25, Arts. 2.4.3 y 5.5)", "═" * _ANCHO, "",
         "1. Datos",
         f"  {FORMAS[a.forma]}, θ = {a.theta:g}°, L = {a.largo:g} m (en la dirección del viento), B = {a.ancho:g} m, "
         f"h = {a.altura:g} m  →  h/L = {r.h_l:.2f} (válido 0,25 a 1,0)",
         f"  {'Con' if a.bloqueo else 'Sin'} bloqueo del flujo bajo la cubierta",
         f"  V = {a.v:g} m/s, exposición {a.exposicion}, Kzt = {a.kzt:g}, altitud {a.altitud:g} m", "",
         "2. Coeficientes generales",
         f"  Kd = {r.kd:g} [Tabla 1.6-1]    Ke = {r.ke:.3f} [Art. 1.12]    G = {r.g:g} [Art. 1.9]",
         f"  qh = {r.qh:.1f} N/m² (a h = {a.altura:g} m) [Art. 1.13.2]",
         f"  Distancia de borde a = {r.a:.2f} m [Figs. 5.5-1/2/3, Notación]", "",
         f"3. SPRFV, viento NORMAL a la cumbrera/generatriz  —  p = qh·G·CN  [Ec. 2.4-3, {r.figura_sprfv}]",
         "  Se verifican todos los casos de carga (Nota 5). W = mitad a barlovento, L = mitad a sotavento.",
         f"  {'Dirección':<14} {'Caso':<5} {'CNW':>7} {'CNL':>7} {'pW [N/m²]':>11} {'pL [N/m²]':>11}",
         "  " + "─" * 62]
    L += [f"  {f.direccion:<14} {f.caso:<5} {f.cnw:>+7.2f} {f.cnl:>+7.2f} {f.pw:>+11.0f} {f.pl:>+11.0f}" for f in r.normal]
    L += ["", "4. SPRFV, viento PARALELO a la cumbrera/generatriz  [Fig. 2.4-7, las tres formas]",
          f"  {'Franja':<10} {'x [m]':>14} {'Caso':<5} {'CN':>7} {'p [N/m²]':>10}", "  " + "─" * 52]
    for f in r.paralelo:
        x = f"{f.x_desde_m:g}–{f.x_hasta_m:g}" if f.x_hasta_m is not None else f"> {f.x_desde_m:g}"
        L.append(f"  {f.banda:<10} {x:>14} {f.caso:<5} {f.cn:>+7.2f} {f.p:>+10.0f}")
    L += ["", f"5. C&R  —  p = qh·G·CN  [Ec. 5.5-1, {r.figura_cr}]",
          f"  Área efectiva A = {a.area:g} m²  → banda «{BANDAS_AREA[r.banda_area]}» (a² = {r.a ** 2:.1f} m²; "
          "la banda se selecciona, no se interpola)",
          f"  {'Zona':<8} {'CN (+)':>8} {'CN (−)':>8} {'p (+) N/m²':>12} {'p (−) N/m²':>12}", "  " + "─" * 52]
    L += [f"  {f.zona:<8} {f.cn_positivo:>+8.2f} {f.cn_negativo:>+8.2f} {f.p_positiva:>+12.0f} {f.p_negativa:>+12.0f}"
          for f in r.cr]
    L += ["", "  Las tres bandas de área:",
          f"  {'Banda':<14} {'Zona':<8} {'CN (+)':>8} {'CN (−)':>8} {'p (+) N/m²':>12} {'p (−) N/m²':>12}", "  " + "─" * 66]
    L += [f"  {f.banda_area:<14} {f.zona:<8} {f.cn_positivo:>+8.2f} {f.cn_negativo:>+8.2f} {f.p_positiva:>+12.0f} "
          f"{f.p_negativa:>+12.0f}" for f in r.cr_bandas]
    L += ["", "6. Observaciones"] + [f"  · {x}" for x in r.avisos]
    L += ["  · CN es presión neta (ambas superficies de la cubierta): no se resta GCpi. Signos: + hacia la superficie superior.",
          "  · No se aplica la presión mínima de C&R del Art. 5.2.2 (0,80 kN/m²): verificar si corresponde en este caso.",
          "  · No incluye el Art. 2.4.3.1 (cenefas/parapetos, θ ≤ 5°) ni la fuerza de fricción (Tabla 2.4-1).",
          "  · Valores sin verificación técnica externa (ver ESTADO_PROYECTO.md, sección 8)."]
    return "\n".join(L)
