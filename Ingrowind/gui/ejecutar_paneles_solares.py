#!/usr/bin/env python3
"""Runner de PANELES SOLARES (CIRSOC 102-25, Arts. 4.5.3, 4.5.4, 4.5.5 y 5.11).

Pipeline puro, sin UI. Tres instalaciones:
  · «techo_inclinado»: paneles de bajo perfil sobre techos con θ ≤ 7° (Art. 4.5.3, Fig. 4.5-7; el Art. 5.11 de
    C&R remite a este). p = qh·(GCrn), (GCrn) = γp·γc·γE·(GCrn)nom  [Ecs. 4.5-5/4.5-6].
  · «techo_paralelo»: paneles paralelos al techo, ω ≤ 2° (Art. 4.5.4, Fig. 4.5-8). (GCp) sale de las figuras de
    C&R del Cap. 5 (aquí: cubierta plana / 2 aguas / 4 aguas, Parte 1); p = qh·(GCp)·E·γa  [Ec. 4.5-7].
  · «terreno»: paneles de inclinación fija sobre el terreno (Art. 4.5.5, Figs. 4.5-9/4.5-10): Fn y Mc con SOLO el
    término estático (la parte dinámica, Fig. 4.5-11, no está implementada: subestima Fn y Mc).

La ubicación de cada panel en su zona (y su posición dentro de la fila) no se deriva de la planta: el usuario la
declara. Ver estado/11-bloque-ps-1.md y 12-bloque-ps-2.md.
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass, field

from gui.ejecutar_edificio_cr import _gcp_cubierta, _zonas_cubierta
from gui.ejecutar_edificio_sprfv import ErrorEntrada, validar_datos_viento
from viento102.edificio_sprfv.altitud import calcular_ke
from viento102.edificio_sprfv.direccionalidad import obtener_kd_edificio
from viento102.edificio_sprfv.presion_dinamica import calcular_qh
from viento102.edificio_sprfv.tipos import CategoriaExposicion
from viento102.paneles_solares import techo_bajo_perfil as tb
from viento102.paneles_solares import techo_paralelo as tp
from viento102.paneles_solares import terreno_inclinacion_fija as tf

MODOS = {
    "techo_inclinado": "Sobre techo, bajo perfil (Art. 4.5.3 / 5.11)",
    "techo_paralelo": "Paralelo al techo (Art. 4.5.4)",
    "terreno": "Sobre el terreno, inclinación fija (Art. 4.5.5)",
}


@dataclass(frozen=True)
class FilaPanel:
    """Una zona (o caso) de un panel sobre techo."""
    zona: str
    detalle: str
    coef_positivo: float
    coef_negativo: float
    p_positiva: float
    p_negativa: float


@dataclass(frozen=True)
class FilaTerreno:
    zona: str
    gcgn: float
    gcgm: float
    fn_n: float            # fuerza normal al panel, valor absoluto [N] (+/−)
    mc_nm: float           # momento, valor absoluto [N·m] (+/−)
    fh_min_n: float        # piso de la componente horizontal (Art. 4.5.5.3) [N]


@dataclass
class ResultadoPaneles:
    args: argparse.Namespace
    qh: float
    kd: float
    ke: float
    factores: dict[str, float] = field(default_factory=dict)
    filas: list[FilaPanel] = field(default_factory=list)
    filas_terreno: list[FilaTerreno] = field(default_factory=list)
    avisos: list[str] = field(default_factory=list)
    expuesto: bool | None = None
    dp: float | None = None
    zona_2_en_todo: bool | None = None
    ns: float | None = None


def _qh(args, z: float) -> tuple[float, float, float]:
    try:
        exposicion = CategoriaExposicion(args.exposicion)
        kd, ke = obtener_kd_edificio(), calcular_ke(args.altitud)
        return calcular_qh(z, args.v, args.kzt, kd, ke, exposicion), kd, ke
    except ValueError as exc:
        raise ErrorEntrada(f"Error: {exc}") from exc


# ----------------------------------------------------------------------------- Art. 4.5.3
def _techo_inclinado(r: ResultadoPaneles) -> None:
    a = r.args
    if a.theta_techo > 7.0:
        raise ErrorEntrada("El Art. 4.5.3 vale para techos con inclinación θ ≤ 7°.")
    if a.altura_panel_h2 > 1.25 or a.cuerda > 2.10 or a.omega > 35.0:
        raise ErrorEntrada("Fuera del campo de aplicación del Art. 4.5.3: h2 ≤ 1,25 m, Lp ≤ 2,10 m y ω ≤ 35°.")
    if a.h1 is not None and a.h1 > 0.65:
        raise ErrorEntrada("Fuera del campo de aplicación del Art. 4.5.3: h1 ≤ 0,65 m.")
    if a.wl < a.ws:
        raise ErrorEntrada("WL (mayor dimensión horizontal del edificio) no puede ser menor que WS.")
    primero = tb.panel_expuesto(a.d0, a.altura, a.altura_panel_h2, a.d1, a.d2)
    # Art. 4.5.3: γE = 1,5 exige además estar a ≤ 1,5·Lp del borde expuesto de la fila (geometría que el usuario declara).
    expuesto = primero and a.cerca_del_borde
    an = tb.area_viento_normalizada(a.area, a.altura, a.wl, a.ws)
    gp, gc = tb.factor_altura_parapeto(a.parapeto, a.altura), tb.factor_longitud_cuerda(a.cuerda)
    r.expuesto = expuesto
    r.factores.update({"An": an, "γp": gp, "γc": gc, "γE (levantamiento)": 1.5 if expuesto else 1.0})
    borde_minimo = max(2 * (a.altura_panel_h2 - a.parapeto), 1.25)
    if a.d0 < borde_minimo:
        r.avisos.append(f"El Art. 4.5.3 exige que los paneles queden a no menos de máx(2·(h2 − hpt); 1,25 m) = "
                        f"{borde_minimo:.2f} m del borde del techo, y d0 = {a.d0:g} m: estas presiones no son aplicables a ese panel.")
    if primero and not a.cerca_del_borde:
        r.avisos.append("El panel cumple d0/d1/d2 pero no está a ≤ 1,5·Lp del borde expuesto: γE = 1,0.")
    gc_pies = tb.factor_longitud_cuerda_en_pies(a.cuerda)
    if gc_pies > gc + 1e-9:
        r.avisos.append(
            f"γc se calculó como está impreso en la Ec. 4.5-6, máx(0,6 + 0,06·Lp; 0,8) con Lp en metros: da {gc:.2f}. "
            f"En ASCE 7 (Sec. 29.4.3), de donde sale el artículo, ese 0,06 va con Lp en pies; convertido daría "
            f"γc = {gc_pies:.2f}, o sea presiones un {100 * (gc_pies / gc - 1):.0f} % mayores. Puede ser una errata de "
            "conversión: conviene mayorar por ese factor o consultarlo.")
    for zona in tb.ZonaPanelTecho:
        try:
            c = tb.calcular_gcrn(zona, an, a.omega, a.parapeto, a.altura, a.cuerda, expuesto)
        except ValueError as exc:
            raise ErrorEntrada(f"Error: {exc}") from exc
        r.filas.append(FilaPanel(f"Zona {zona.value}", f"(GCrn)nom = {tb.gcrn_nom(zona, an, a.omega):.3f}",
                                 c.positivo, c.negativo, tb.calcular_presion_panel(r.qh, c.positivo),
                                 tb.calcular_presion_panel(r.qh, c.negativo)))


# ----------------------------------------------------------------------------- Art. 4.5.4
def _techo_paralelo(r: ResultadoPaneles) -> None:
    a = r.args
    if a.omega > 2.0:
        raise ErrorEntrada("El Art. 4.5.4 vale para paneles paralelos al techo (ω ≤ 2°).")
    if a.altura_panel_h2 > 0.25:
        raise ErrorEntrada("Fuera del campo de aplicación del Art. 4.5.4: h2 ≤ 0,25 m.")
    if a.altura > 20.0:
        raise ErrorEntrada("Con h > 20 m el (GCp) sale de la Parte 2 del Cap. 5, todavía sin interfaz.")
    if a.theta_techo > 45.0:
        raise ErrorEntrada("θ > 45° está fuera del rango de las Figs. 5.3-2B a 5.3-2G.")
    expuesto = tp.panel_expuesto_paralelo(a.d0, a.altura, a.d1, a.d2)
    gamma_a = tp.factor_ecualizacion_presion(a.area)
    r.expuesto = expuesto
    r.factores.update({"γa": gamma_a})
    try:
        for zona in _zonas_cubierta(a.theta_techo, a.zona_1_prima):
            c = _gcp_cubierta(a.forma, a.theta_techo, zona, a.area, a.voladizo)
            ep = tp.factor_borde_conjunto_paralelo(c.positivo, expuesto)
            en = tp.factor_borde_conjunto_paralelo(c.negativo, expuesto)
            r.filas.append(FilaPanel(
                f"Zona {zona.value}", f"E = {ep:g} / {en:g}", c.positivo, c.negativo,
                tp.calcular_presion_panel_paralelo(r.qh, c.positivo, ep, gamma_a),
                tp.calcular_presion_panel_paralelo(r.qh, c.negativo, en, gamma_a)))
    except ValueError as exc:
        raise ErrorEntrada(f"Error: {exc}") from exc
    if not expuesto:
        r.avisos.append("Panel no expuesto: E = 1,0 en levantamiento.")


# ----------------------------------------------------------------------------- Art. 4.5.5
def condiciones_fallidas(lims: tf.LimitesAplicabilidadPanelTerreno) -> list[str]:
    """Las condiciones de aplicabilidad del Art. 4.5.5.1 que NO se cumplen (vacía = aplicable)."""
    l = lims
    malas = []
    if not (1.8 <= l.lc <= 4.4):
        malas.append(f"1,8 ≤ Lc ≤ 4,4 m (Lc = {l.lc:g})")
    if l.lc <= 0 or l.wg / l.lc < 7:
        malas.append(f"Wg/Lc ≥ 7 (= {l.wg / l.lc:.1f})" if l.lc > 0 else "Lc > 0")
    if not (0.0 <= l.omega <= 60.0):
        malas.append(f"0° ≤ ω ≤ 60° (ω = {l.omega:g})")
    if l.lc > 0 and not (0.50 <= l.h / l.lc <= 0.80):
        malas.append(f"0,50 ≤ h/Lc ≤ 0,80 (= {l.h / l.lc:.2f})")
    if l.s > 0 and not (0.20 <= l.lc / l.s <= 0.60):
        malas.append(f"0,20 ≤ Lc/S ≤ 0,60 (= {l.lc / l.s:.2f})")
    if l.sp > 0.014 * l.lc:
        malas.append(f"Sp ≤ 0,014·Lc (Sp = {l.sp:g}, máx {0.014 * l.lc:.3f} m)")
    if l.s_l > 0.25 * l.lc:
        malas.append(f"SL ≤ 0,25·Lc (SL = {l.s_l:g}, máx {0.25 * l.lc:.2f} m)")
    if l.s_t > 2.0 * l.s:
        malas.append(f"ST ≤ 2·S (ST = {l.s_t:g}, máx {2 * l.s:.2f} m)")
    if l.numero_filas < 3:
        malas.append(f"al menos 3 filas (hay {l.numero_filas})")
    return malas


def _terreno(r: ResultadoPaneles) -> None:
    a = r.args
    lims = tf.LimitesAplicabilidadPanelTerreno(lc=a.lc, wg=a.wg, omega=a.omega, h=a.h_conjunto, s=a.s_filas,
                                               sp=a.sp, s_l=a.s_l, s_t=a.s_t, numero_filas=a.numero_filas)
    malas = condiciones_fallidas(lims)
    if malas or not tf.es_aplicable(lims):
        raise ErrorEntrada("No se cumplen las condiciones geométricas del Art. 4.5.5.1: " + "; ".join(malas) + ".",
                           "Las otras dos condiciones (cuerda igual en todas las filas y área bloqueada ≤ 8%) "
                           "dependen de la instalación y no se verifican.")
    r.dp = tf.dimension_dp(a.lc)
    r.zona_2_en_todo = tf.requiere_zona_2_en_todo_el_conjunto(a.lc, a.s_filas, a.kzt)
    if a.frecuencia is not None:
        r.ns = tf.calcular_frecuencia_reducida(a.frecuencia, a.lc, a.v)
    r.avisos.append("Solo término ESTÁTICO (Ecs. 4.5-10/4.5-11): la parte dinámica (Fig. 4.5-11) no está implementada y "
                    "Fn y Mc quedan subestimados.")
    if r.zona_2_en_todo:
        r.avisos.append("Lc/S en [0,20; 0,25) o Kzt > 1: se usan los coeficientes de la zona 2 en TODAS las filas.")
    for zona in tf.ZonaPanelTerreno:
        gn, gm = tf.gcgn_estatico(zona, a.area, a.omega), tf.gcgm_estatico(zona, a.area, a.omega)
        fn = tf.calcular_fuerza_diseno(r.qh, gn, a.area)
        r.filas_terreno.append(FilaTerreno(f"Zona {zona.value}", gn, gm, fn,
                                           tf.calcular_momento_diseno(r.qh, gm, a.area, a.lc),
                                           tf.fuerza_horizontal_minima(fn)))


def calcular_resultados_paneles(args: argparse.Namespace) -> ResultadoPaneles:
    """Levanta `ErrorEntrada` ante datos inválidos o fuera del campo de aplicación del artículo elegido."""
    if args.modo not in MODOS:
        raise ErrorEntrada(f"Instalación inválida: {args.modo!r}")
    if args.area <= 0:
        raise ErrorEntrada("El área de viento efectiva debe ser positiva.")
    cota = args.h_conjunto if args.modo == "terreno" else args.altura
    if cota is None or cota <= 0:
        raise ErrorEntrada("La altura de referencia h debe ser positiva.")
    avisos = validar_datos_viento(args)
    qh, kd, ke = _qh(args, cota)
    r = ResultadoPaneles(args, qh, kd, ke, avisos=avisos)
    try:
        {"techo_inclinado": _techo_inclinado, "techo_paralelo": _techo_paralelo, "terreno": _terreno}[args.modo](r)
    except ValueError as exc:
        raise ErrorEntrada(f"Error: {exc}") from exc
    return r


# ----------------------------------------------------------------------------- reporte
_ANCHO = 92


def generar_reporte_paneles(args: argparse.Namespace) -> str:
    r = calcular_resultados_paneles(args)
    a = r.args
    L = ["═" * _ANCHO, f"MEMORIA DE CÁLCULO — PANELES SOLARES: {MODOS[a.modo]}", "═" * _ANCHO, "", "1. Datos"]
    if a.modo == "terreno":
        L += [f"  Lc = {a.lc:g} m, Wg = {a.wg:g} m, ω = {a.omega:g}°, h = {a.h_conjunto:g} m, S = {a.s_filas:g} m, "
              f"Sp = {a.sp:g} m, SL = {a.s_l:g} m, ST = {a.s_t:g} m, {a.numero_filas} filas",
              f"  Área de viento efectiva A = {a.area:g} m²"]
    else:
        L += [f"  h = {a.altura:g} m, ω = {a.omega:g}°, techo θ = {a.theta_techo:g}°, h2 = {a.altura_panel_h2:g} m, "
              f"área efectiva A = {a.area:g} m²",
              f"  d0 = {a.d0:g} m, d1 = {'—' if a.d1 is None else f'{a.d1:g} m'}, "
              f"d2 = {'—' if a.d2 is None else f'{a.d2:g} m'}  →  panel {'expuesto' if r.expuesto else 'no expuesto'}"]
    L += [f"  V = {a.v:g} m/s, exposición {a.exposicion}, Kzt = {a.kzt:g}, altitud {a.altitud:g} m", "",
          "2. Coeficientes generales",
          f"  Kd = {r.kd:g}   Ke = {r.ke:.3f}   qh = {r.qh:.1f} N/m² (a h = "
          f"{(a.h_conjunto if a.modo == 'terreno' else a.altura):g} m) [Art. 1.13.2]"]
    for k, v in r.factores.items():
        L.append(f"  {k} = {v:.3f}")
    if r.filas:
        ecuacion = "p = qh·(GCrn)  [Ec. 4.5-5]" if a.modo == "techo_inclinado" else "p = qh·(GCp)·E·γa  [Ec. 4.5-7]"
        L += ["", f"3. Presiones — {ecuacion}",
              f"  {'Zona':<8} {'Coef (+)':>9} {'Coef (−)':>9} {'p (+) N/m²':>12} {'p (−) N/m²':>12}   Detalle", "  " + "─" * 70]
        L += [f"  {f.zona:<8} {f.coef_positivo:>+9.3f} {f.coef_negativo:>+9.3f} {f.p_positiva:>+12.0f} "
              f"{f.p_negativa:>+12.0f}   {f.detalle}" for f in r.filas]
    if r.filas_terreno:
        L += ["", "3. Fuerza y momento de diseño (solo estático)  —  Fn = qh·(GCgn)·A [Ec. 4.5-8],  Mc = qh·(GCgm)·A·Lc [Ec. 4.5-9]",
              f"  dp = {r.dp:.2f} m (ancho de la zona 2 en el sentido longitudinal) [Fig. 4.5-9]",
              f"  {'Zona':<8} {'GCgn':>7} {'GCgm':>7} {'±Fn [N]':>11} {'±Mc [N·m]':>12} {'Fh mín [N]':>11}", "  " + "─" * 62]
        L += [f"  {f.zona:<8} {f.gcgn:>7.3f} {f.gcgm:>7.3f} {f.fn_n:>11.0f} {f.mc_nm:>12.0f} {f.fh_min_n:>11.0f}"
              for f in r.filas_terreno]
        if r.ns is not None:
            L.append(f"  Frecuencia reducida Ns = n·Lc/V = {r.ns:.3f} [Ec. 4.5-12] (insumo de la Fig. 4.5-11, no implementada)")
    L += ["", "4. Observaciones"] + [f"  · {x}" for x in r.avisos]
    L += ["  · La ubicación del panel en su zona y su posición en la fila las declara el usuario; no se derivan de la planta.",
          "  · Valores sin verificación técnica externa (ver ESTADO_PROYECTO.md, sección 8)."]
    return "\n".join(L)
