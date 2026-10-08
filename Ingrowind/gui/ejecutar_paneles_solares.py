#!/usr/bin/env python3
"""Runner de PANELES SOLARES, CIRSOC 102-25, Cap. 4 (sin UI; lo usa la interfaz Qt).
Orquesta ``viento102.paneles_solares`` en tres modalidades:

- ``techo_inclinado`` — bajo perfil sobre techos planos o con θ ≤ 7° (Art. 4.5.3, Ecs. 4.5-5/4.5-6,
  Fig. 4.5-7; el Art. 5.11 remite acá):  p = qh·(GCrn),  (GCrn) = γp·γc·γE·(GCrn)nom.
- ``techo_paralelo`` — paralelos al techo, ω ≤ 2°, h2 ≤ 0,25 m (Art. 4.5.4, Ec. 4.5-7, Fig. 4.5-8):
  p = qh·(GCp)·E·γa, con (GCp) de las figuras de C&R del Cap. 5 (Parte 1, h ≤ 20 m).
- ``terreno`` — inclinación fija sobre el terreno (Art. 4.5.5, Ecs. 4.5-8/4.5-9, Fig. 4.5-10):
  Fn = qh·(GCgn)·A y Mc = qh·(GCgm)·A·Lc usando SOLO el término ESTÁTICO. La parte dinámica
  (Fig. 4.5-11) no está implementada: Fn y Mc quedan SUBESTIMADOS; se avisa en cada resultado.

El área, la zona y la ubicación del panel dentro del conjunto las define quien calcula (el núcleo no
deriva geometría). Para el factor de borde γE/E se pide además el criterio de 1,5·Lp (Art. 4.5.3).
"""

from __future__ import annotations

from dataclasses import dataclass, field

from gui.ejecutar_edificio_cr import H_MAXIMA_PARTE_1_M, FORMAS_CUBIERTA, zonas_cubierta
from gui.ejecutar_edificio_sprfv import ErrorEntrada
from viento102.edificio_cr.coeficientes_presion_cr import CasosCpCR
from viento102.edificio_sprfv.altitud import calcular_ke
from viento102.edificio_sprfv.direccionalidad import obtener_kd_edificio
from viento102.edificio_sprfv.presion_dinamica import calcular_kz, calcular_qh
from viento102.edificio_sprfv.tipos import CategoriaExposicion
from viento102.paneles_solares import techo_bajo_perfil as tb
from viento102.paneles_solares import techo_paralelo as tp
from viento102.paneles_solares import terreno_inclinacion_fija as tf

MODOS = {
    "techo_inclinado": "Sobre techo, inclinados (Art. 4.5.3 / 5.11)",
    "techo_paralelo": "Paralelos al techo (Art. 4.5.4)",
    "terreno": "Sobre el terreno, inclinación fija (Art. 4.5.5)",
}
AVISO_ESTATICO = ("Solo se incluye el término ESTÁTICO de las Ecs. 4.5-10/4.5-11: la parte dinámica "
                  "(Fig. 4.5-11, depende de la frecuencia natural del sistema) no está implementada, "
                  "así que Fn y Mc quedan SUBESTIMADOS respecto del valor completo del Art. 4.5.5.")


@dataclass(frozen=True)
class FilaPanel:
    grupo: str                         # zona / elemento
    area_m2: float
    valores: dict = field(default_factory=dict)
    fuente: str = ""


@dataclass(frozen=True)
class ResultadoPaneles:
    modo: str
    args: object
    exposicion: CategoriaExposicion
    kd: float
    ke: float
    kh: float
    qh: float
    parametros: tuple[tuple[str, str], ...]          # (texto, cita)
    columnas: tuple[tuple[str, str, str], ...]       # (clave, título, formato)
    filas: tuple[FilaPanel, ...]
    condiciones: tuple[tuple[str, bool], ...] = ()
    avisos: tuple[str, ...] = ()
    articulo: str = ""


def parsear_areas(texto: str) -> list[float]:
    areas: list[float] = []
    for token in texto.replace(";", " ").replace(",", " ").split():
        try:
            valor = float(token)
        except ValueError:
            raise ErrorEntrada(f"«Áreas»: {token!r} no es un número válido.") from None
        if valor <= 0:
            raise ErrorEntrada("«Áreas»: deben ser mayores que cero.")
        areas.append(valor)
    if not areas:
        raise ErrorEntrada("Indicá al menos un área de viento [m²].")
    return sorted(set(areas))


def _base(args):
    try:
        exposicion = CategoriaExposicion(args.exposicion)
    except ValueError:
        raise ErrorEntrada(f"Categoría de exposición inválida: {args.exposicion!r}") from None
    kd, ke = obtener_kd_edificio(), calcular_ke(args.altitud)
    try:
        kh = calcular_kz(args.h, exposicion)
        qh = calcular_qh(args.h, args.v, args.kzt, kd, ke, exposicion)
    except ValueError as exc:
        raise ErrorEntrada(f"Error: {exc}") from exc
    return exposicion, kd, ke, kh, qh


def _expuesto(args, h2: float, umbral_techo: bool) -> tuple[bool, str]:
    """Criterio d0/d1/d2 (+ 1,5·Lp en el 4.5.3). Devuelve (expuesto, descripción)."""
    if args.d0 is None:
        raise ErrorEntrada("Indicá la distancia d0 del panel al borde del techo (para el factor de borde).")
    if umbral_techo:
        criterio = tb.panel_expuesto(args.d0, args.h, h2, args.d1, args.d2)
    else:
        criterio = tp.panel_expuesto_paralelo(args.d0, args.h, args.d1, args.d2)
    if hasattr(args, "dentro_1_5_lp") and umbral_techo:
        criterio = criterio and bool(args.dentro_1_5_lp)
    return criterio, ("expuesto" if criterio else "no expuesto")


def calcular_paneles(args) -> ResultadoPaneles:
    if args.modo not in MODOS:
        raise ErrorEntrada(f"Modalidad inválida: {args.modo!r}")
    if args.h <= 0:
        raise ErrorEntrada("La altura h debe ser mayor que cero.")
    areas = tuple(args.areas)
    if not areas:
        raise ErrorEntrada("Indicá al menos un área de viento [m²].")
    return {"techo_inclinado": _techo_inclinado, "techo_paralelo": _techo_paralelo,
            "terreno": _terreno}[args.modo](args, areas)


# ------------------------------------------------------------------ Art. 4.5.3
def _techo_inclinado(args, areas) -> ResultadoPaneles:
    if min(args.WL, args.WS, args.Lp) <= 0 or args.hpt < 0 or args.h2 < 0:
        raise ErrorEntrada("WL, WS y Lp deben ser > 0; hpt y h2 no pueden ser negativos.")
    if not 0.0 <= args.omega <= 35.0:
        raise ErrorEntrada(f"ω = {args.omega:g}° fuera de 0°–35° (Art. 4.5.3, Fig. 4.5-7).")
    if args.theta_techo > 7.0:
        raise ErrorEntrada("El Art. 4.5.3 / 5.11 aplica a techos planos o con θ ≤ 7°.")
    exposicion, kd, ke, kh, qh = _base(args)
    expuesto, texto_exp = _expuesto(args, args.h2, umbral_techo=True)
    avisos = []
    if args.Lp > 2.10:
        avisos.append(f"Lp = {args.Lp:g} m supera 2,10 m: fuera del campo de aplicación del Art. 4.5.3.")
    if args.h2 > 1.25:
        avisos.append(f"h2 = {args.h2:g} m supera 1,25 m: fuera del campo de aplicación del Art. 4.5.3.")
    gp, gc = tb.factor_altura_parapeto(args.hpt, args.h), tb.factor_longitud_cuerda(args.Lp)
    filas = []
    for zona in (tb.ZonaPanelTecho.ZONA_1, tb.ZonaPanelTecho.ZONA_2, tb.ZonaPanelTecho.ZONA_3):
        for area in areas:
            an = tb.area_viento_normalizada(area, args.h, args.WL, args.WS)
            nom = tb.gcrn_nom(zona, an, args.omega)
            c = tb.calcular_gcrn(zona, an, args.omega, args.hpt, args.h, args.Lp, expuesto)
            filas.append(FilaPanel(f"Zona {zona.value}", area, {
                "an": an, "nom": nom, "gcrn_pos": c.positivo, "gcrn_neg": c.negativo,
                "p_pos": tb.calcular_presion_panel(qh, c.positivo),
                "p_neg": tb.calcular_presion_panel(qh, c.negativo)}, "Fig. 4.5-7"))
    return ResultadoPaneles(
        "techo_inclinado", args, exposicion, kd, ke, kh, qh,
        parametros=((f"γp = mín(1,2; 0,9 + hpt/h) = {gp:.3f}", "Ec. 4.5-6"),
                    (f"γc = máx(0,6 + 0,06·Lp; 0,8) = {gc:.3f}", "Ec. 4.5-6"),
                    (f"γE = 1,5 en levantamiento si el panel está expuesto: panel {texto_exp}",
                     "Art. 4.5.3"),
                    (f"Lb = mín(0,4·√(h·WL); h; WS), mín. 4,5 m;  An = A·1000/Lb²", "Fig. 4.5-7, Nota 3"),
                    ("p = qh·(GCrn)", "Ec. 4.5-5")),
        columnas=(("an", "An", "{:.1f}"), ("nom", "(GCrn)nom", "{:.3f}"),
                  ("gcrn_pos", "GCrn (+)", "{:+.3f}"), ("gcrn_neg", "GCrn (−)", "{:+.3f}"),
                  ("p_pos", "p (+) [N/m²]", "{:+.0f}"), ("p_neg", "p (−) [N/m²]", "{:+.0f}")),
        filas=tuple(filas), avisos=tuple(avisos), articulo="Art. 4.5.3 (y Art. 5.11)")


# ------------------------------------------------------------------ Art. 4.5.4
def _techo_paralelo(args, areas) -> ResultadoPaneles:
    if args.h > H_MAXIMA_PARTE_1_M:
        raise ErrorEntrada("Con h > 20 m el GCp sale de la Parte 2 del Cap. 5 (Fig. 5.4-1), que "
                           "todavía no tiene interfaz.")
    if args.h2 < 0 or args.h2 > 0.25:
        raise ErrorEntrada(f"h2 = {args.h2:g} m: el Art. 4.5.4 exige 0 ≤ h2 ≤ 0,25 m.")
    if not 0.0 <= args.omega <= 2.0:
        raise ErrorEntrada(f"ω = {args.omega:g}° > 2°: el panel no es «paralelo» al techo (Art. 4.5.4).")
    if not 0.0 <= args.theta_techo <= 45.0:
        raise ErrorEntrada("θ del techo fuera de 0°–45° (Figs. 5.3-2).")
    exposicion, kd, ke, kh, qh = _base(args)
    expuesto, texto_exp = _expuesto(args, args.h2, umbral_techo=False)
    if args.forma_cubierta not in FORMAS_CUBIERTA:
        raise ErrorEntrada(f"Forma de cubierta inválida: {args.forma_cubierta!r}")
    fuente, zonas = zonas_cubierta(args.forma_cubierta, args.theta_techo, args.con_voladizo)
    filas = []
    for rotulo, fun, nota in zonas:
        for area in areas:
            try:
                gcp: CasosCpCR = fun(area)
            except ValueError as exc:
                raise ErrorEntrada(f"{rotulo}, A = {area:g} m²: {exc}") from exc
            ga = tp.factor_ecualizacion_presion(area)
            e_pos = tp.factor_borde_conjunto_paralelo(gcp.positivo, expuesto)
            e_neg = tp.factor_borde_conjunto_paralelo(gcp.negativo, expuesto)
            filas.append(FilaPanel(rotulo, area, {
                "gcp_pos": gcp.positivo, "gcp_neg": gcp.negativo, "ga": ga, "e_neg": e_neg,
                "p_pos": tp.calcular_presion_panel_paralelo(qh, gcp.positivo, e_pos, ga),
                "p_neg": tp.calcular_presion_panel_paralelo(qh, gcp.negativo, e_neg, ga)}, fuente))
    return ResultadoPaneles(
        "techo_paralelo", args, exposicion, kd, ke, kh, qh,
        parametros=((f"(GCp) de la cubierta: {fuente}", "Cap. 5, Parte 1"),
                    (f"E = 1,5 en levantamiento si el panel está expuesto: panel {texto_exp}",
                     "Art. 4.5.4"),
                    ("γa = ecualización de presión según el área (0,8 hasta 1 m², 0,4 desde 10 m²)",
                     "Fig. 4.5-8"),
                    ("p = qh·(GCp)·E·γa", "Ec. 4.5-7")),
        columnas=(("gcp_pos", "GCp (+)", "{:+.2f}"), ("gcp_neg", "GCp (−)", "{:+.2f}"),
                  ("ga", "γa", "{:.2f}"), ("e_neg", "E (−)", "{:.1f}"),
                  ("p_pos", "p (+) [N/m²]", "{:+.0f}"), ("p_neg", "p (−) [N/m²]", "{:+.0f}")),
        filas=tuple(filas), articulo="Art. 4.5.4")


# ------------------------------------------------------------------ Art. 4.5.5
def condiciones_terreno(l: tf.LimitesAplicabilidadPanelTerreno) -> list[tuple[str, bool]]:
    """Las 9 condiciones geométricas del Art. 4.5.5.1, una por una (misma lógica que
    ``terreno_inclinacion_fija.es_aplicable``)."""
    return [
        (f"1,8 ≤ Lc ≤ 4,4 m  (Lc = {l.lc:g})", 1.8 <= l.lc <= 4.4),
        (f"Wg/Lc ≥ 7  ({l.wg / l.lc:.1f})", l.wg / l.lc >= 7),
        (f"0° ≤ ω ≤ 60°  (ω = {l.omega:g}°)", 0.0 <= l.omega <= 60.0),
        (f"0,50 ≤ h/Lc ≤ 0,80  ({l.h / l.lc:.2f})", 0.50 <= l.h / l.lc <= 0.80),
        (f"0,20 ≤ Lc/S ≤ 0,60  ({l.lc / l.s:.2f})", 0.20 <= l.lc / l.s <= 0.60),
        (f"Sp ≤ 0,014·Lc = {0.014 * l.lc:.3f} m  (Sp = {l.sp:g})", l.sp <= 0.014 * l.lc),
        (f"SL ≤ 0,25·Lc = {0.25 * l.lc:.2f} m  (SL = {l.s_l:g})", l.s_l <= 0.25 * l.lc),
        (f"ST ≤ 2·S = {2 * l.s:g} m  (ST = {l.s_t:g})", l.s_t <= 2.0 * l.s),
        (f"Al menos 3 filas  ({l.numero_filas})", l.numero_filas >= 3),
    ]


def _terreno(args, areas) -> ResultadoPaneles:
    if min(args.Lc, args.Wg, args.S) <= 0 or min(args.Sp, args.SL, args.ST) < 0:
        raise ErrorEntrada("Lc, Wg y S deben ser > 0; Sp, SL y ST no pueden ser negativos.")
    lims = tf.LimitesAplicabilidadPanelTerreno(
        lc=args.Lc, wg=args.Wg, omega=args.omega, h=args.h, s=args.S, sp=args.Sp, s_l=args.SL,
        s_t=args.ST, numero_filas=int(args.filas))
    condiciones = condiciones_terreno(lims)
    fallan = [t for t, ok in condiciones if not ok]
    if fallan:
        raise ErrorEntrada("No se cumplen las condiciones del Art. 4.5.5.1: " + "; ".join(fallan) + ".")
    exposicion, kd, ke, kh, qh = _base(args)
    todo_zona_2 = tf.requiere_zona_2_en_todo_el_conjunto(args.Lc, args.S, args.kzt)
    dp = tf.dimension_dp(args.Lc)
    zonas = (tf.ZonaPanelTerreno.ZONA_2,) if todo_zona_2 else (tf.ZonaPanelTerreno.ZONA_1,
                                                               tf.ZonaPanelTerreno.ZONA_2)
    filas = []
    for zona in zonas:
        for area in areas:
            gn = tf.gcgn_estatico(zona, area, args.omega)
            gm = tf.gcgm_estatico(zona, area, args.omega)
            fn = tf.calcular_fuerza_diseno(qh, gn, area) / 1000.0
            mc = tf.calcular_momento_diseno(qh, gm, area, args.Lc) / 1000.0
            filas.append(FilaPanel(f"Zona {zona.value}", area, {
                "gcgn": gn, "gcgm": gm, "fn": fn, "mc": mc,
                "fh_min": tf.fuerza_horizontal_minima(fn)}, "Fig. 4.5-10"))
    parametros = [
        (f"dp = mín(4·Lc; 9 m) = {dp:.2f} m (ancho de la Zona 2 en el sentido longitudinal)", "Fig. 4.5-9"),
        ("Zona 2 en el perímetro del conjunto (3 hileras en sentido transversal)", "Fig. 4.5-9, Nota 3"),
        ("Fn = qh·(±GCgn)·A;  Mc = qh·(±GCgm)·A·Lc (valores ±, solo término estático)",
         "Ecs. 4.5-8 / 4.5-9"),
        ("Componente horizontal de Fn ≥ 0,1·|Fn vertical|", "Art. 4.5.5.3")]
    if todo_zona_2:
        parametros.insert(0, ("Se usan los coeficientes de la Zona 2 en TODAS las filas "
                              "(0,20 ≤ Lc/S < 0,25 o Kzt > 1)", "Art. 4.5.5.2"))
    return ResultadoPaneles(
        "terreno", args, exposicion, kd, ke, kh, qh, parametros=tuple(parametros),
        columnas=(("gcgn", "GCgn est.", "{:.2f}"), ("gcgm", "GCgm est.", "{:.3f}"),
                  ("fn", "±Fn [kN]", "{:.2f}"), ("mc", "±Mc [kN·m]", "{:.2f}"),
                  ("fh_min", "Fh mín [kN]", "{:.2f}")),
        filas=tuple(filas), condiciones=tuple(condiciones), avisos=(AVISO_ESTATICO,),
        articulo="Art. 4.5.5")


# --------------------------------------------------------------------- memoria
_ANCHO = 82


def generar_reporte_paneles(r: ResultadoPaneles) -> str:
    a = r.args
    L = ["═" * _ANCHO, f"MEMORIA DE CÁLCULO — PANELES SOLARES, {MODOS[r.modo].upper()}",
         f"(CIRSOC 102-25, {r.articulo})", "═" * _ANCHO, "", "1. Datos de entrada", "─" * _ANCHO,
         f"  h = {a.h:g} m;  V = {a.v:g} m/s;  exposición {r.exposicion.value};  Kzt = {a.kzt:g};  "
         f"altitud = {a.altitud:g} m", "", "2. Parámetros generales", "─" * _ANCHO,
         f"  Kd = {r.kd:.3f}   Ke = {r.ke:.4f}   Kh = {r.kh:.4f}   [Arts. 1.6, 1.12, 1.13]",
         f"  qh = 0,613 · Kh · Kzt · Kd · Ke · V² = {r.qh:.1f} N/m²   [Art. 1.13.2, Ec. 1.13-1]"]
    for texto, cita in r.parametros:
        L.append(f"  {texto}   [{cita}]")
    if r.condiciones:
        L += ["", "  Condiciones geométricas del Art. 4.5.5.1 (todas deben cumplirse):"]
        L += [f"   {'✔' if ok else '✘'} {t}" for t, ok in r.condiciones]
    L += ["", "3. Resultados", "─" * _ANCHO]
    titulos = ["A [m²]"] + [t for _, t, _ in r.columnas]
    actual = None
    for f in r.filas:
        if f.grupo != actual:
            actual = f.grupo
            L += [f"  · {f.grupo}   [{f.fuente}]", "      " + "  ".join(f"{t:>12}" for t in titulos)]
        celdas = [f"{f.area_m2:.2f}"] + [fmt.format(f.valores[k]) for k, _, fmt in r.columnas]
        L.append("      " + "  ".join(f"{c:>12}" for c in celdas))
    if r.avisos:
        L += ["", "  Avisos:"] + [f"  ! {x}" for x in r.avisos]
    L += ["", "4. Alcance y limitaciones", "─" * _ANCHO,
          "  · La zona, el área de viento y la posición del panel en el conjunto las define quien",
          "    calcula; el cálculo no deriva la geometría del conjunto.",
          "  · Los límites de instalación del artículo (Lp, h1, h2, huelgos, distancias al borde) se",
          "    controlan a criterio del proyectista; solo se avisan los principales.",
          "  · Kd = 0,85: el núcleo usa el mismo valor que para edificios; verificar en Tabla 1.6-1.", ""]
    return "\n".join(L)
