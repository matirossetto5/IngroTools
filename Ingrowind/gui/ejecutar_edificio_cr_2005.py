#!/usr/bin/env python3
"""Runner de Componentes y Revestimientos (C&R) de Edificio según CIRSOC 102-2005 y comparación con la 2025.

Misma interfaz que ``gui.ejecutar_edificio_cr`` (mismo ``Namespace`` y mismos ``FilaCR`` / ``ResultadoCR``), más:
``v_2005`` (V de la edición 2005; vacío = ``v``), ``categoria_riesgo`` (→ factor de importancia I, Tabla 1) y la exposición A.

Alcance: cubiertas planas / a dos aguas / a cuatro aguas (θ ≤ 45°, Fig. 5B) y paredes (Fig. 5A) con h ≤ 20 m; h > 20 m con la
Fig. 8 (θ ≤ 10°; otras pendientes con la Fig. 5B y qh, Nota 6). ``voladizo=True`` agrega las filas de alero (Fig. 5B).
"""

from __future__ import annotations

import argparse
import math

from gui.ejecutar_edificio_cr import (
    AREAS_TABLA_M2,
    H_MAXIMA_PARTE_1_M,
    FilaCR,
    ResultadoCR,
)
from gui.ejecutar_edificio_sprfv import KZT_MAXIMO, _NOMBRES_CLASIFICACION, ErrorEntrada
from gui.ejecutar_edificio_sprfv_2005 import _importancia, v_2005
from gui.ejecutar_edificio_sprfv import _titulo, _subtitulo
from viento102.edificio_cr import parte2_h_mayor_20m as p2
from viento102.edificio_cr.coeficientes_presion_cr import CasosCpCR, ZonaCubierta, ZonaPared
from viento102.edificio_cr_2005 import coeficientes as c05
from viento102.edificio_cr_2005 import otras_formas as of
from viento102.edificio_cr_2005.comparador import comparar_cr
from viento102.edificio_cr_2005.otras_formas import FORMAS_ADICIONALES_2005
from viento102.edificio_sprfv.presion_interna import GCpi
from viento102.edificio_sprfv.tipos import ClasificacionCerramiento, PlantaEdificio
from viento102.edificio_sprfv_2005.constantes import KD_EDIFICIOS_2005, TABLA_4, ExposicionA05, gcpi_2005
from viento102.edificio_sprfv_2005.presion_dinamica import calcular_qz_2005

FORMAS_2005 = ("dos_aguas", "cuatro_aguas") + FORMAS_ADICIONALES_2005
ZONAS_CUBIERTA = (ZonaCubierta.ZONA_1, ZonaCubierta.ZONA_2, ZonaCubierta.ZONA_3)


def _fila(elemento: str, zona: str, area: float, gcp: CasosCpCR, q: float, gcpi: GCpi, ref: str) -> FilaCR:
    # Máxima presión positiva: GCp(+) con −GCpi; máxima succión: GCp(−) con +GCpi (Art. 5.12.4.1, Ec. 18).
    p_pos = q * (gcp.positivo - gcpi.negativo)
    p_neg = q * (gcp.negativo - gcpi.positivo)
    return FilaCR(elemento, zona, area, gcp.positivo, gcp.negativo, p_pos, p_neg,
                  c05.aplicar_presion_minima_2005(p_pos), c05.aplicar_presion_minima_2005(p_neg), ref)


def _evaluar_parte_1(area: float, a: argparse.Namespace, qh: float, gcpi: GCpi) -> list[FilaCR]:
    filas = [_fila("Pared", f"Zona {z.value}", area, c05.gcp_pared_2005(z, area, a.theta), qh, gcpi, "Fig. 5A")
             for z in (ZonaPared.ZONA_4, ZonaPared.ZONA_5)]
    if a.forma in FORMAS_ADICIONALES_2005:
        return filas + _cubierta_otras_formas(area, a, qh, gcpi)
    fig = c05.figura_cubierta(a.theta)
    for z in ZONAS_CUBIERTA:
        zona = c05.zona_con_parapeto_2005(z, getattr(a, "parapeto", 0.0) or 0.0, a.theta)
        filas.append(_fila("Cubierta", f"Zona {z.value}", area, c05.gcp_cubierta_2005(a.theta, zona, area), qh, gcpi, fig))
    if getattr(a, "voladizo", False):
        for z in c05.zonas_alero(a.theta):
            zona = c05.zona_con_parapeto_2005(z, getattr(a, "parapeto", 0.0) or 0.0, a.theta)
            filas.append(_fila("Alero", f"Zona {z.value}", area, c05.gcp_alero_2005(a.theta, zona, area), qh, gcpi,
                               c05.figura_cubierta(a.theta, alero=True)))
    return filas


def _cubierta_otras_formas(area: float, a: argparse.Namespace, qh: float, gcpi: GCpi) -> list[FilaCR]:
    """Cubierta de las Figs. 5C, 6, 7A y 7B (h ≤ 20 m)."""
    claves, fig = of.zonas_forma(a.forma, a.theta)
    modulo_a = (getattr(a, "modulo_sierra", None) or "A") == "A"
    filas = [_fila("Cubierta", f"Zona {k}", area, of.gcp_forma_2005(a.forma, a.theta, k, area, modulo_a), qh, gcpi, fig)
             for k in claves]
    if a.forma == "escalonada":
        for k in ("2", "3"):       # Fig. 5C, Nota 1: intersección con el muro superior
            gcp = of.gcp_escalonada_interseccion_2005(k, area, a.theta)
            filas.append(_fila("Cubierta", f"Zona {k} (junto al muro)", area, gcp, qh, gcpi,
                               "Fig. 5C, Nota 1 (zona 3 como 2, zona 2 como 1; GCp(+) de la Fig. 5A)"))
    return filas


def _evaluar_parte_2(area: float, a: argparse.Namespace, ctx: dict) -> list[FilaCR]:
    """Art. 5.12.4.2, Ec. 19: p = q·(GCp) − qi·(GCpi); GCp positivo con qz (pared a barlovento), negativo con qh."""
    qh, qz_pared, qi_pos, gcpi = ctx["qh"], ctx["qz_pared"], ctx["qi_positivo"], ctx["gcpi"]

    def presiones(q_pos: float, gcp: CasosCpCR) -> tuple[float, float]:
        pp = p2.calcular_presion_h_mayor_20(p2.PresionesDinamicasH20(q=q_pos, qi_negativo=qh, qi_positivo=qi_pos),
                                            gcp, gcpi.positivo, gcpi.negativo).positivo
        pn = p2.calcular_presion_h_mayor_20(p2.PresionesDinamicasH20(q=qh, qi_negativo=qh, qi_positivo=qi_pos),
                                            gcp, gcpi.positivo, gcpi.negativo).negativo
        return pp, pn

    filas = []
    for z in (ZonaPared.ZONA_4, ZonaPared.ZONA_5):
        gcp = c05.gcp_pared_h20_2005(z, area)
        pp, pn = presiones(qz_pared, gcp)
        filas.append(FilaCR("Pared", f"Zona {z.value}", area, gcp.positivo, gcp.negativo, pp, pn, pp, pn, "Fig. 8, Ec. 19", qz_pared))
    for z in ZONAS_CUBIERTA:
        if a.theta <= c05.THETA_BAJA:
            zona = c05.zona_con_parapeto_2005(z, getattr(a, "parapeto", 0.0) or 0.0, a.theta)
            gcp, fig = c05.gcp_cubierta_h20_2005(zona, area), "Fig. 8, Ec. 19"
            pp, pn = presiones(qh, gcp)
        else:  # Fig. 8, Nota 6: otras pendientes → Fig. 5B con qh (Ec. 18)
            gcp, fig = c05.gcp_cubierta_2005(a.theta, z, area), f"{c05.figura_cubierta(a.theta)} con qh (Fig. 8, Nota 6)"
            pp, pn = qh * (gcp.positivo - gcpi.negativo), qh * (gcp.negativo - gcpi.positivo)
        filas.append(FilaCR("Cubierta", f"Zona {z.value}", area, gcp.positivo, gcp.negativo, pp, pn, pp, pn, fig))
    return filas


def calcular_resultados_cr_2005(args: argparse.Namespace) -> ResultadoCR:
    a = args
    a.forma = getattr(a, "forma", "dos_aguas")
    if a.forma not in FORMAS_2005:
        raise ErrorEntrada(f"La forma de cubierta {a.forma!r} no está disponible en la edición 2005.",
                           "La 2005 da GCp de C&R solo para cubiertas a dos / cuatro aguas, escalonadas, a dos aguas múltiples, "
                           "de vertiente única y en diente de sierra (Figs. 5 a 7); no tiene cúpulas ni bóvedas.")
    try:
        planta = PlantaEdificio(a.cumbrera, a.normal_cumbrera, a.altura, a.theta)
    except ValueError as exc:
        raise ErrorEntrada(f"Error en la geometría de planta: {exc}") from exc
    if a.area <= 0:
        raise ErrorEntrada("El área tributaria efectiva debe ser mayor que cero.")
    if a.theta > c05.THETA_MAXIMO_2005:
        raise ErrorEntrada("θ > 45° está fuera del rango de la Figura 5B (2005).")
    if a.forma in FORMAS_ADICIONALES_2005 and a.theta > of.THETA_MAX[a.forma]:
        raise ErrorEntrada(f"θ = {a.theta:g}° fuera del rango de la cubierta {a.forma.replace('_', ' ')} (0° a {of.THETA_MAX[a.forma]:g}°).")
    if a.forma == "cuatro_aguas" and a.theta > 30.0:
        raise ErrorEntrada("La Fig. 5B (2005) cubre la cubierta a cuatro aguas solo hasta θ = 30°.")
    try:
        exposicion = ExposicionA05(a.exposicion)
        clasificacion = _NOMBRES_CLASIFICACION[a.clasificacion]
    except (ValueError, KeyError) as exc:
        raise ErrorEntrada(f"Exposición o clasificación de cerramiento inválida: {exc}") from exc
    v = v_2005(a)
    if not math.isfinite(v) or v <= 0:
        raise ErrorEntrada(f"V (2005) = {v} no es válida: debe ser un número positivo.")
    if not (1.0 <= a.kzt <= KZT_MAXIMO):
        raise ErrorEntrada(f"Kzt = {a.kzt:g} fuera de [1, {KZT_MAXIMO:g}] (Art. 5.7.2, Ec. 1).")
    i = _importancia(a)
    avisos: list[str] = []
    if clasificacion == ClasificacionCerramiento.PARCIALMENTE_ABIERTO:
        avisos.append("La edición 2005 no tiene «parcialmente abierto»: se lo trató como parcialmente cerrado (GCpi = ±0,55).")
    if getattr(a, "altitud", 0):
        avisos.append("La altitud (Ke, Art. 1.12) es de la edición 2025: no interviene en el cálculo 2005.")
    parte = 1 if planta.h <= H_MAXIMA_PARTE_1_M else 2
    alternativo = bool(getattr(a, "proc_alternativo", False))
    if alternativo:
        if parte != 2 or planta.h >= 30.0:
            raise ErrorEntrada("El procedimiento alternativo del Art. 5.12.4.3 es solo para 20 m < h < 30 m.")
        if planta.h / min(a.cumbrera, a.normal_cumbrera) > 1.0:
            raise ErrorEntrada(f"Art. 5.12.4.3: la relación altura/ancho debe ser ≤ 1 (h/B = {planta.h / min(a.cumbrera, a.normal_cumbrera):.2f}).",
                               "Con h/B > 1 usá la Fig. 8 (desmarcá el procedimiento alternativo).")
        parte = 1          # Figs. 5 a 7 con la Ec. 18
    if parte == 2 and a.forma in FORMAS_ADICIONALES_2005:
        raise ErrorEntrada(f"Con h > 20 m la 2005 (Fig. 8) solo cubre cubiertas a dos / cuatro aguas o planas, no {a.forma.replace('_', ' ')}.",
                           "Las Figs. 5C, 6 y 7 valen para h ≤ 20 m (el procedimiento alternativo 20 < h < 30 m no está implementado).")
    pos, neg = gcpi_2005(clasificacion)
    gcpi = GCpi(pos, neg)
    kd = KD_EDIFICIOS_2005
    # C&R: Caso 1 de la Tabla 5 (Nota 1.a), también con h > 20 m.
    qh = calcular_qz_2005(a.altura, v, a.kzt, kd, i, exposicion, caso=1)
    if a.altura > TABLA_4[exposicion].zg:
        avisos.append(f"h = {a.altura:g} m supera zg = {TABLA_4[exposicion].zg:g} m: Kz = 2,01 (Tabla 5).")
    menor = min(a.cumbrera, a.normal_cumbrera)
    if a.forma in ("dos_aguas_multiple", "diente_sierra") and getattr(a, "modulo_menor_dim", None):
        menor = a.modulo_menor_dim          # Figs. 6 y 7B: «a» sale de la menor dimensión horizontal del módulo
    h1 = getattr(a, "escalon_h1", None)
    if a.forma == "escalonada" and h1 is not None:
        try:
            b = of.ancho_franja_b(h1)
        except ValueError as exc:
            raise ErrorEntrada(str(exc)) from exc
        avisos.append(f"Fig. 5C: franja de ancho b = min(1,5·h1, 30 m) = {b:g} m junto al muro del nivel superior (h1 = {h1:g} m).")
    r = ResultadoCR(a, planta, exposicion, kd, 1.0, qh, gcpi, c05.distancia_a_2005(menor, a.altura, parte), "", [], [], parte,
                    avisos=avisos, norma="2005", importancia=i)
    try:
        if parte == 1:
            r.filas = _evaluar_parte_1(a.area, a, qh, gcpi)
            r.tabla_areas = [f for ar in AREAS_TABLA_M2 for f in _evaluar_parte_1(ar, a, qh, gcpi)]
            r.figura_cubierta = c05.figura_cubierta(a.theta)
        else:
            qz_pared = calcular_qz_2005(getattr(a, "z_punto", None) or a.altura, v, a.kzt, kd, i, exposicion, caso=1)
            qi_pos, h_ab = qh, getattr(a, "altura_abertura", None)
            if h_ab is not None:
                qi_pos = calcular_qz_2005(h_ab, v, a.kzt, kd, i, exposicion, caso=1)
            elif clasificacion in (ClasificacionCerramiento.PARCIALMENTE_CERRADO, ClasificacionCerramiento.PARCIALMENTE_ABIERTO):
                r.avisos.append("qi positivo = qh (conservador): no se indicó la altura de la abertura más alta.")
            ctx = {"qh": qh, "qz_pared": qz_pared, "qi_positivo": qi_pos, "gcpi": gcpi}
            r.q_extra.update({"qz(pared a barlovento)": qz_pared, "qi (GCpi +)": qi_pos})
            r.filas = _evaluar_parte_2(a.area, a, ctx)
            r.tabla_areas = [f for ar in AREAS_TABLA_M2 for f in _evaluar_parte_2(ar, a, ctx)]
            r.figura_cubierta = "Fig. 8" if a.theta <= c05.THETA_BAJA else f"{c05.figura_cubierta(a.theta)} (Fig. 8, Nota 6)"
            r.avisos.append("h > 20 m: sin el procedimiento alternativo del Art. 5.12.4.3 (20 m < h < 30 m con las Figs. 5 a 7).")
    except ValueError as exc:
        raise ErrorEntrada(f"Error: {exc}") from exc
    if alternativo:
        r.avisos.append("Art. 5.12.4.3 (20 m < h < 30 m, h/B ≤ 1): se usaron las Figs. 5 a 7 con la Ec. 18 en lugar de la Fig. 8.")
    r.avisos.append("Presión mínima del Art. 1.4.2: 0,50 kN/m² (2005) en las columnas de diseño.")
    return r


# ---------------------------------------------------------------- memoria 2005
_ANCHO = 100
_CABECERA = (f"  {'Elemento':<8} {'Zona':<8} {'A [m²]':>7} {'GCp (+)':>8} {'GCp (−)':>8} "
             f"{'p (+) N/m²':>11} {'p (−) N/m²':>11}   Fuente")


def _linea(f: FilaCR) -> str:
    return (f"  {f.elemento:<8} {f.zona:<8} {f.area_m2:>7.1f} {f.gcp_positivo:>+8.2f} {f.gcp_negativo:>+8.2f} "
            f"{f.p_positiva_dis:>+11.0f} {f.p_negativa_dis:>+11.0f}   {f.articulo_ref}")


def generar_reporte_cr_2005(args: argparse.Namespace) -> str:
    r = calcular_resultados_cr_2005(args)
    t, a = r.planta, r.args
    v = v_2005(a)
    ecuacion = ("p = qh·[(GCp) − (GCpi)]  [Art. 5.12.4.1, Ec. 18]" if r.parte == 1
                else "p = q·(GCp) − qi·(GCpi)  [Art. 5.12.4.2, Ec. 19]")
    L = ["═" * _ANCHO, f"MEMORIA DE CÁLCULO — C&R de EDIFICIO (CIRSOC 102-2005, Cap. 5, h {'≤' if r.parte == 1 else '>'} 20 m)", "═" * _ANCHO, "",
         "1. Datos",
         f"  Planta {t.dimension_cumbrera:g} × {t.dimension_normal_cumbrera:g} m, h = {t.h:g} m, θ = {a.theta:g}°, "
         f"cubierta {a.forma.replace('_', ' ')}",
         f"  V (2005) = {v:g} m/s, exposición {a.exposicion}, categoría {getattr(a, 'categoria_riesgo', None) or 'II'} (I = {r.importancia:.2f}), "
         f"cerramiento {a.clasificacion.replace('_', ' ')}, Kzt = {a.kzt:g}",
         f"  Área efectiva de viento del elemento: {a.area:g} m²", "", "2. Coeficientes generales",
         f"  Kd = {r.kd:g} [Tabla 6]    I = {r.importancia:.2f} [Tabla 1]",
         f"  qh = 0,613·Kh·Kzt·Kd·V²·I = {r.qh:.1f} N/m²  [Art. 5.10, Ec. 13; Kh del Caso 1 de la Tabla 5: C&R, Nota 1.a]"]
    L += [f"  {k} = {x:.1f} N/m²" for k, x in r.q_extra.items()]
    L += [f"  GCpi = +{r.gcpi.positivo:g} / {r.gcpi.negativo:g} [Tabla 7]",
          f"  Distancia de borde a = {r.a:.2f} m [{'Fig. 8' if r.parte == 2 else 'Fig. 5A, Notación'}]",
          f"  Figura de cubierta: {r.figura_cubierta}", "",
          f"3. Presiones de diseño para el área indicada  —  {ecuacion}",
          "  Con la presión mínima de 0,50 kN/m² (Art. 1.4.2). (+) = hacia la superficie, (−) = succión.",
          _CABECERA, "  " + "─" * (_ANCHO - 2)] + [_linea(f) for f in r.filas]
    if r.tabla_areas:
        L += ["", "4. Sensibilidad al área efectiva  [GCp decrece con el área]", _CABECERA, "  " + "─" * (_ANCHO - 2)]
        previo = None
        for f in r.tabla_areas:
            if previo is not None and f.area_m2 != previo:
                L.append("")
            previo = f.area_m2
            L.append(_linea(f))
    L += ["", f"{5 if r.tabla_areas else 4}. Observaciones"] + [f"  · {x}" for x in r.avisos]
    L += ["  · Cada componente se diseña para la presión positiva y la negativa máximas (Nota 4, Figs. 5A/5B).",
          "  · No se deriva la geometría de zonas: ubicar cada elemento en la zona que le corresponda según las figuras.",
          "  · Curvas leídas de las figuras del PDF 2005; sin verificación técnica externa."]
    return "\n".join(L)


# ---------------------------------------------------------------- comparación
def calcular_comparacion_cr(args: argparse.Namespace):
    """(resultado 2005, resultado 2025, filas). La exposición A no existe en la 2025: se compara contra B."""
    from gui.ejecutar_edificio_cr import calcular_resultados_cr

    r05 = calcular_resultados_cr_2005(args)
    args25 = argparse.Namespace(**{**vars(args), "exposicion": "B" if args.exposicion == "A" else args.exposicion})
    r25 = calcular_resultados_cr(args25)
    if args.exposicion == "A":
        r25.avisos.append("La 2025 no tiene exposición A (Comentario C 1.7.3): se la comparó contra la exposición B.")
    return r05, r25, comparar_cr(r05.filas, r25.filas)


def _f(x: float | None, nd: int = 0, signo: bool = True, pct: bool = False) -> str:
    if x is None:
        return "—"
    texto = f"{x:+.{nd}f}" if signo else f"{x:.{nd}f}"
    return f"{0:.{nd}f}" if pct and float(texto) == 0 else texto


def generar_reporte_comparacion_cr(args: argparse.Namespace) -> str:
    r05, r25, filas = calcular_comparacion_cr(args)
    t = r05.planta
    L = _titulo("COMPARACIÓN C&R — CIRSOC 102-2005 vs CIRSOC 102-25")
    L += ["", f"  Planta {t.dimension_cumbrera:g} × {t.dimension_normal_cumbrera:g} m, h = {t.h:g} m, θ = {args.theta:g}°, "
              f"exposición {r25.exposicion.value}, cerramiento {args.clasificacion.replace('_', ' ')}, área efectiva {args.area:g} m²",
          f"  V: {v_2005(args):.1f} m/s (2005)  ·  {args.v:.1f} m/s (2025)"]
    L += _subtitulo("1. PARÁMETROS")
    L += ["", f"  {'':<28}{'2005':>12}{'2025':>12}",
          f"  {'qh [N/m²]':<28}{r05.qh:>12.1f}{r25.qh:>12.1f}",
          f"  {'a (distancia de borde) [m]':<28}{r05.a:>12.2f}{r25.a:>12.2f}",
          f"  {'GCpi':<28}{'±' + format(r05.gcpi.positivo, 'g'):>12}{'±' + format(r25.gcpi.positivo, 'g'):>12}",
          f"  {'Presión mínima [N/m²]':<28}{500:>12}{800:>12}",
          f"  Figura de cubierta 2005: {r05.figura_cubierta}", f"  Figura de cubierta 2025: {r25.figura_cubierta}"]
    L += _subtitulo("2. PRESIONES DE DISEÑO [N/m²] (con la presión mínima de cada edición)")
    L += ["", f"  {'Elemento':<9}{'Zona':<7}{'GCp+ 05':>8}{'GCp+ 25':>8}{'GCp− 05':>8}{'GCp− 25':>8}"
              f"{'p+ 05':>8}{'p+ 25':>8}{'Δ%':>6}{'p− 05':>9}{'p− 25':>9}{'Δ%':>6}", "  " + "─" * 94]
    for f in filas:
        L.append(f"  {f.elemento:<9}{f.zona.replace('Zona ', ''):<7}"
                 f"{_f(f.gcp_pos_2005, 2):>8}{_f(f.gcp_pos_2025, 2):>8}{_f(f.gcp_neg_2005, 2):>8}{_f(f.gcp_neg_2025, 2):>8}"
                 f"{_f(f.p_pos_2005):>8}{_f(f.p_pos_2025):>8}{_f(f.variacion_pos_pct, pct=True):>6}"
                 f"{_f(f.p_neg_2005):>9}{_f(f.p_neg_2025):>9}{_f(f.variacion_neg_pct, pct=True):>6}")
    L += _subtitulo("ADVERTENCIAS")
    L += [""] + [f"  · {x}" for x in dict.fromkeys(r05.avisos + r25.avisos)]
    L += ["  · «—»: la zona existe en una sola edición (p. ej. la zona 1' o el alero).",
          "  · Δ % sobre la magnitud: «+» = más carga en la 2025. Cargá la V de cada edición (mapas distintos).", "", "═" * _ANCHO]
    return "\n".join(L)
