#!/usr/bin/env python3
"""Runner de SILOS, TANQUES y recipientes cilíndricos verticales (CIRSOC 102-25, Arts. 4.5.2 y 5.10).

Pipeline puro, sin UI. Cubre el caso AISLADO (s > 2D), el AGRUPADO (s ≤ 1,25D) y el INTERMEDIO
(interpolación lineal en s, solo donde los coeficientes se corresponden uno a uno: SPRFV).

  · SPRFV (Art. 4.5.2): fuerza de arrastre en pared (Ec. 4.5-1), techo (Ec. 4.5-4, Fig. 4.5-5/4.5-6) y
    fondo separado del suelo (Art. 4.5.2.3).
  · C&R (Art. 5.10): paredes (Fig. 5.10-1 aislado / Fig. 5.10-4 agrupado), cubierta (Fig. 5.10-2 / 5.10-3),
    fondo (Art. 5.10.5), presión interna de silos abiertos (Ec. 5.10-5) y empuje total (Ec. 5.10-7).

Rango de validez: h ≤ 40 m, D ≤ 40 m, 0,25 ≤ H/D ≤ 4, techo con θ < 30°.

Fuera de alcance / supuestos (ver estado/10-bloque-st-1.md): domos con θ ≥ 10° (Fig. 2.4-2), grupos reales
de más de 2 silos, interpolación por espaciamiento en C&R (las zonas aislada y agrupada no se
corresponden: se informan ambas) y la discrepancia fórmula/tabla del Art. 5.10.2.
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass, field

from gui.ejecutar_edificio_sprfv import ErrorEntrada, validar_datos_viento
from viento102.edificio_sprfv.altitud import calcular_ke
from viento102.edificio_sprfv.direccionalidad import obtener_kd_tanque_redondo
from viento102.edificio_sprfv.factor_rafaga import calcular_g_rigido
from viento102.edificio_sprfv.presion_dinamica import calcular_qh, calcular_qz
from viento102.edificio_sprfv.tipos import CategoriaExposicion
from viento102.silos_tanques import cr_silos as cr
from viento102.silos_tanques import sprfv_silos as sp
from viento102.silos_tanques.espaciamiento import interpolar_espaciamiento_intermedio as interpolar

H_MAX_M = 40.0
D_MAX_M = 40.0
ANGULOS_PARED = tuple(float(a) for a in range(0, 181, 15))
CASOS_AGRUPADO = {"A": "A: 0 < S < 0,25D (5 zonas)", "B": "B: S ≤ 0, silos intermedios (2 zonas)"}


@dataclass(frozen=True)
class FilaSilo:
    seccion: str       # "SPRFV" | "C&R paredes" | "C&R cubierta" | "C&R fondo" | "Fuerza total"
    elemento: str
    detalle: str
    coef: float | None
    valor: float       # presión [N/m²] o fuerza [N] según `unidad`
    unidad: str
    ref: str


@dataclass
class ResultadoSilo:
    args: argparse.Namespace
    configuracion: str            # "aislado" | "agrupado" | "intermedio"
    h_d: float
    qh: float
    qz_pared: float
    g: float
    gcpi: float
    gcpi_nota: str
    b_zona1: float | None
    filas: list[FilaSilo] = field(default_factory=list)
    avisos: list[str] = field(default_factory=list)


def _configuracion(s_d: float | None) -> str:
    if s_d is None or s_d >= 2.0:
        return "aislado"
    return "agrupado" if s_d <= 1.25 else "intermedio"


def calcular_resultados_silo(args: argparse.Namespace) -> ResultadoSilo:
    """Levanta `ErrorEntrada` ante datos inválidos o fuera del rango de validez."""
    D, H = args.diametro, args.altura
    if min(D, H) <= 0 or args.area <= 0:
        raise ErrorEntrada("D, H y el área efectiva deben ser positivos.")
    if H > H_MAX_M or D > D_MAX_M:
        raise ErrorEntrada(f"H = {H:g} m y D = {D:g} m: el procedimiento vale para h ≤ 40 m y D ≤ 40 m.")
    h_d = H / D
    if not (0.25 <= h_d <= 4.0):
        raise ErrorEntrada(f"H/D = {h_d:.2f} está fuera del rango 0,25 a 4,0 (Arts. 4.5.2 y 5.10).")
    if not (0.0 <= args.theta < 30.0):
        raise ErrorEntrada("θ del techo debe estar entre 0° y 30° (domos con θ ≥ 10° remiten a la Fig. 2.4-2, "
                           "no disponible).")
    if args.s_d is not None and args.s_d <= 0:
        raise ErrorEntrada("El espaciamiento s/D debe ser positivo (o vacío para un silo aislado).")
    if args.separacion_fondo is not None and args.separacion_fondo < 0:
        raise ErrorEntrada("La separación del fondo al suelo C no puede ser negativa.")
    try:
        exposicion = CategoriaExposicion(args.exposicion)
        # Kd de tanques y estructuras similares redondas (Tabla 1.6-1), no el de edificios: ver
        # direccionalidad.obtener_kd_tanque_redondo (corregido el 2026-12-09, estado/13).
        kd, ke = obtener_kd_tanque_redondo(), calcular_ke(args.altitud)
        g = args.g if args.g is not None else calcular_g_rigido()
        # Con el fondo separado del suelo, el silo arranca a la altura C: qh va en la parte superior (C + H) y qz en
        # el centroide del área proyectada D·H (C + H/2), no a H y H/2 medidos desde el fondo.
        base = args.separacion_fondo or 0.0
        qh = calcular_qh(base + H, args.v, args.kzt, kd, ke, exposicion)
        qz = calcular_qz(base + H / 2.0, args.v, args.kzt, kd, ke, exposicion)
    except ValueError as exc:
        raise ErrorEntrada(f"Error: {exc}") from exc

    config = _configuracion(args.s_d)
    avisos: list[str] = validar_datos_viento(args)
    if args.abierto_arriba:
        gcpi, nota = cr.gcpi_abierto_arriba(h_d), "Ec. 5.10-5 (abierto en la parte superior)"
    else:
        gcpi, nota = args.gcpi, "indicado por el usuario (0 = solo presión externa)"
    if config == "intermedio":
        avisos.append("Espaciamiento intermedio: el SPRFV interpola linealmente entre agrupado (1,25D) y aislado "
                      "(2D) usando qh para la pared; en C&R se informan ambos casos sin interpolar.")
    res = ResultadoSilo(args, config, h_d, qh, qz, g, gcpi, nota, None, [], avisos)
    _sprfv(res, D, H)
    _cr(res, D, H)
    res.filas.append(FilaSilo("Fuerza total", "Empuje total en la pared", "Fe = 0,63·qh·D·H", 0.63,
                              cr.calcular_fuerza_empuje_total(qh, D, H), "N", "Ec. 5.10-7"))
    return res


# ----------------------------------------------------------------------------- SPRFV
def _sprfv(r: ResultadoSilo, D: float, H: float) -> None:
    a, qh, g, h_d, theta = r.args, r.qh, r.g, r.h_d, r.args.theta
    area_proy = D * H
    banda = sp.BandaTheta.MENOR_10 if theta < 10.0 else sp.BandaTheta.ENTRE_10_Y_30
    cf_ais, cf_agr = sp.CF_PARED_AISLADO, sp.cf_pared_agrupado(h_d)

    if r.configuracion == "aislado":
        f = sp.calcular_fuerza_pared_aislada(r.qz_pared, g, area_proy, cf_ais)
        r.filas.append(FilaSilo("SPRFV", "Pared (arrastre)", f"qz(C + H/2)·G·Cf·D·H, Cf = {cf_ais:g}", cf_ais, f,
                                "N", "Ec. 4.5-1, Art. 4.5.2.1"))
    if r.configuracion in ("agrupado", "intermedio"):
        cf = cf_agr if r.configuracion == "agrupado" else interpolar(cf_ais, cf_agr, a.s_d * a.diametro, a.diametro)
        f = qh * g * cf * area_proy
        etiqueta = "agrupado" if r.configuracion == "agrupado" else f"intermedio s/D = {a.s_d:g}"
        r.filas.append(FilaSilo("SPRFV", f"Pared (arrastre), {etiqueta}", f"qh·G·Cf·D·H, Cf = {cf:.3f}", cf, f, "N",
                                "Ec. 4.5-1 con Fig. 4.5-6 (Cf agrupado, qh)"))

    # Techo: Cp por zona; p = qh·(Cp − GCpi)  [Ec. 4.5-4]
    zonas = (sp.ZonaTechoSilo.ZONA_1, sp.ZonaTechoSilo.ZONA_2)
    if theta < 10.0:
        r.b_zona1 = sp.dimension_b_zona1_techo(h_d, H, D)
    for z in zonas:
        cp_ais = sp.CP_TECHO_AISLADO[z]
        cp_agr = sp.cp_techo_agrupado(banda, z, h_d)
        if r.configuracion == "aislado":
            cp, ref = cp_ais, "Fig. 4.5-5"
        elif r.configuracion == "agrupado":
            cp, ref = cp_agr, "Fig. 4.5-6"
        else:
            cp, ref = interpolar(cp_ais, cp_agr, a.s_d * a.diametro, a.diametro), "Figs. 4.5-5/4.5-6, interpolado"
        r.filas.append(FilaSilo("SPRFV", f"Techo, zona {z.value}", "p = qh·(Cp − GCpi)", cp,
                                sp.calcular_presion_techo(qh, cp, r.gcpi), "N/m²", f"Ec. 4.5-4, {ref}"))

    # Fondo separado del suelo (solo aislado en el núcleo)
    if a.separacion_fondo is not None:
        if r.configuracion != "aislado":
            r.avisos.append("Fondo separado del suelo: el núcleo solo cubre unidades aisladas; no se calcula.")
        else:
            for nombre, pleno in (("positivo", sp.CP_FONDO_AISLADO_POSITIVO), ("negativo", sp.CP_FONDO_AISLADO_NEGATIVO)):
                cp = sp.cp_fondo_aislado(a.separacion_fondo, H, pleno)
                r.filas.append(FilaSilo("SPRFV", f"Fondo, caso {nombre}", f"C = {a.separacion_fondo:g} m", cp,
                                        qh * cp, "N/m²", "Art. 4.5.2.3"))


# ----------------------------------------------------------------------------- C&R
def _cr(r: ResultadoSilo, D: float, H: float) -> None:
    a, qh, h_d, theta, area = r.args, r.qh, r.h_d, r.args.theta, r.args.area
    p = lambda gcp: cr.calcular_presion_cr(qh, gcp, r.gcpi)  # noqa: E731
    ais = r.configuracion in ("aislado", "intermedio")
    agr = r.configuracion in ("agrupado", "intermedio")

    if ais:                                             # paredes: Fig. 5.10-1 (tabla) y fórmula cerrada
        for alfa in ANGULOS_PARED:
            gcp = cr.cp_pared_aislada(alfa, h_d)
            r.filas.append(FilaSilo("C&R paredes", f"Pared aislada, α = {alfa:g}°",
                                    f"fórmula 5.10-2/3/4: {cr.cp_pared_aislada_formula(alfa, h_d):+.2f}", gcp, p(gcp),
                                    "N/m²", "Fig. 5.10-1 (tabla)"))
    if agr:                                             # paredes agrupadas: Fig. 5.10-4
        caso = cr.CasoSiloAgrupado(a.caso_agrupado)
        for z in cr.zonas_pared_agrupada(caso):
            gcp = cr.gcp_pared_agrupada(z, area)
            r.filas.append(FilaSilo("C&R paredes", f"Pared agrupada, zona {z.value} (caso {caso.value})",
                                    f"A = {area:g} m²", gcp, p(gcp), "N/m²", "Fig. 5.10-4"))

    for z_cls, fun, zonas, etiqueta, ref in (
        (cr.ZonaCubiertaSiloAislada, cr.gcp_cubierta_aislada, None, "aislada", "Fig. 5.10-2"),
        (cr.ZonaCubiertaSiloAgrupada, cr.gcp_cubierta_agrupada, None, "agrupada", "Fig. 5.10-3"),
    ):
        if (etiqueta == "aislada" and not ais) or (etiqueta == "agrupada" and not agr):
            continue
        for z in z_cls:
            if z.value == "4" and theta <= 15.0:
                continue                                # zona 4 solo con θ > 15° (Arts. 5.10.4 / Nota 7)
            c = fun(z, area, theta)
            for signo, gcp in (("+", c.positivo), ("−", c.negativo)):
                r.filas.append(FilaSilo("C&R cubierta", f"Cubierta {etiqueta}, zona {z.value} ({signo})",
                                        f"A = {area:g} m²", gcp, p(gcp), "N/m²", ref))

    if a.separacion_fondo is not None:
        for nombre, gcp in (("zona 3 (+)", cr.GCP_FONDO_ZONA_3[0]), ("zona 3 (−)", cr.GCP_FONDO_ZONA_3[1]),
                            ("zonas 1-2 (+)", cr.GCP_FONDO_ZONAS_1_2[0]), ("zonas 1-2 (otro caso)", cr.GCP_FONDO_ZONAS_1_2[1])):
            r.filas.append(FilaSilo("C&R fondo", f"Fondo, {nombre}", "separado del suelo", gcp, p(gcp), "N/m²",
                                    "Art. 5.10.5"))


# ----------------------------------------------------------------------------- reporte
_ANCHO = 96


def _fila(f: FilaSilo) -> str:
    coef = f"{f.coef:+.2f}" if f.coef is not None else "—"
    valor = f"{f.valor:+.0f} {f.unidad}"
    extra = f"   ({f.detalle})" if f.detalle.startswith("fórmula") else ""
    return f"  {f.elemento:<42} {coef:>7} {valor:>16}   {f.ref}{extra}"


def generar_reporte_silo(args: argparse.Namespace) -> str:
    r = calcular_resultados_silo(args)
    a = r.args
    base = a.separacion_fondo or 0.0
    L = ["═" * _ANCHO, "MEMORIA DE CÁLCULO — SILOS, TANQUES y recipientes cilíndricos (CIRSOC 102-25, Arts. 4.5.2 y 5.10)",
         "═" * _ANCHO, "", "1. Datos",
         f"  D = {a.diametro:g} m, H = {a.altura:g} m  → H/D = {r.h_d:.2f};  techo θ = {a.theta:g}°",
         f"  Configuración: {r.configuracion}" + (f" (s/D = {a.s_d:g})" if a.s_d is not None else " (sin vecinos a menos de 2D)"),
         f"  V = {a.v:g} m/s, exposición {a.exposicion}, Kzt = {a.kzt:g}, altitud {a.altitud:g} m",
         f"  Área efectiva de viento (C&R): {a.area:g} m²",
         f"  GCpi = {r.gcpi:+.2f}  — {r.gcpi_nota}", "",
         "2. Coeficientes generales",
         "  Kd = 1,00 (Tabla 1.6-1, tanques y estructuras similares redondas; a verificar contra el PDF)",
         f"  qh = {r.qh:.1f} N/m² (a C + H = {base + a.altura:g} m)    qz(C + H/2) = {r.qz_pared:.1f} N/m² "
         f"(centroide de D·H)    G = {r.g:g}"]
    if r.b_zona1 is not None:
        L.append(f"  Ancho de la zona 1 del techo b = {r.b_zona1:.2f} m (desde el borde de barlovento) [Fig. 4.5-5 / 5.10-2]")
    cabecera = f"  {'Elemento':<42} {'Coef.':>7} {'Valor':>16}   Fuente"
    n = 2
    for seccion in ("SPRFV", "C&R paredes", "C&R cubierta", "C&R fondo", "Fuerza total"):
        filas = [f for f in r.filas if f.seccion == seccion]
        if not filas:
            continue
        n += 1
        L += ["", f"{n}. {seccion}", cabecera, "  " + "─" * (_ANCHO - 2)] + [_fila(f) for f in filas]
    L += ["", f"{n + 1}. Observaciones"]
    L += [f"  · {x}" for x in r.avisos]
    L += ["  · Paredes C&R aisladas: la tabla de la Fig. 5.10-1 y la fórmula del Art. 5.10.2 NO coinciden (hasta 0,2); "
          "se usa la tabla y se muestra la fórmula al lado.",
          "    Revisar contra otra edición o AS/NZS 1170.2 antes de usar en un proyecto real.",
          "  · Con presión interna GCpi: p = qh·(GCp − GCpi). Para recipientes cerrados cargá el GCpi que corresponda.",
          "  · Valores sin verificación técnica externa (ver ESTADO_PROYECTO.md, sección 8)."]
    return "\n".join(L)
