#!/usr/bin/env python3
"""Runner de SILOS, TANQUES y RECIPIENTES CILÍNDRICOS VERTICALES, CIRSOC 102-25 (sin UI; lo usa Qt).
Orquesta ``viento102.silos_tanques``:

- SPRFV (Cap. 4, Art. 4.5.2): pared F = qz·G·Cf·Af (aislado, Cf = 0,63, Ec. 4.5-1) o con Cf(H/D) y qh
  (agrupado, Fig. 4.5-6); techo p = qh·(Cp − GCpi) (Fig. 4.5-5 / 4.5-6); fondo si el silo está elevado.
- C&R (Cap. 5, Art. 5.10): paredes (Fig. 5.10-1 aislado, Fig. 5.10-4 agrupado), cubiertas (Figs. 5.10-2/3),
  fondo (Art. 5.10.5), presión interna si es abierto arriba (Ec. 5.10-5) y empuje total (Ec. 5.10-7).

Aplicabilidad: D ≤ 40 m, h ≤ 40 m y 0,25 ≤ H/D ≤ 4, cubierta con θ ≤ 30°. Espaciamiento s entre centros:
s ≥ 2D aislado; s ≤ 1,25D agrupado; intermedio: se informan AMBOS casos (y en el SPRFV de pared y techo
también el valor interpolado linealmente en s; ver FLAG en ``viento102/silos_tanques/espaciamiento.py``).

Decisiones que el reglamento no resuelve y quedan marcadas en los avisos: GCpi = 0 para silos cerrados
(el Art. 5.10.3 solo da GCpi para abiertos arriba); la pared aislada usa la TABLA de la Fig. 5.10-1 (la
fórmula de las Ecs. 5.10-2/3/4 no coincide con ella; se muestra al lado); qz de la pared a z = C + H/2.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

from gui.ejecutar_edificio_sprfv import ErrorEntrada
from viento102.edificio_sprfv.altitud import calcular_ke
from viento102.edificio_sprfv.direccionalidad import obtener_kd_edificio
from viento102.edificio_sprfv.factor_rafaga import calcular_g_rigido
from viento102.edificio_sprfv.presion_dinamica import calcular_kz, calcular_qh, calcular_qz
from viento102.edificio_sprfv.tipos import CategoriaExposicion
from viento102.silos_tanques import cr_silos as cr
from viento102.silos_tanques import sprfv_silos as sp
from viento102.silos_tanques.espaciamiento import interpolar_espaciamiento_intermedio

D_MAX, H_MAX = 40.0, 40.0
ALFAS = tuple(cr._ALPHAS_TABLA)      # ángulos tabulados de la Fig. 5.10-1


@dataclass(frozen=True)
class FilaSilo:
    etiqueta: str
    valores: dict = field(default_factory=dict)


@dataclass(frozen=True)
class Seccion:
    titulo: str
    cita: str
    columnas: tuple[tuple[str, str, str], ...]       # (clave, título, formato)
    filas: tuple[FilaSilo, ...]
    notas: tuple[str, ...] = ()


@dataclass(frozen=True)
class ResultadoSilo:
    args: object
    exposicion: CategoriaExposicion
    kd: float
    ke: float
    kh: float
    qh: float
    qz_pared: float
    z_pared: float
    g: float
    h_d: float
    regimen: str                      # «aislado» / «agrupado» / «intermedio»
    peso_aislado: float | None        # t de la interpolación (1 = aislado) en intermedio
    gcpi: float
    secciones: tuple[Seccion, ...]
    avisos: tuple[str, ...] = ()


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
        raise ErrorEntrada("Indicá al menos un área efectiva de viento [m²].")
    return sorted(set(areas))


def regimen_espaciamiento(s: float | None, d: float) -> tuple[str, float | None]:
    """(«aislado»|«agrupado»|«intermedio», t) con t = peso del caso aislado en la interpolación."""
    if s is None or s >= 2.0 * d:
        return "aislado", 1.0
    if s <= 1.25 * d:
        return "agrupado", 0.0
    return "intermedio", (s - 1.25 * d) / (0.75 * d)


def calcular_silo(args) -> ResultadoSilo:
    """``args``: D, H, h, C, theta, abierto (bool), s (None = aislado), caso_pared ('A'|'B'),
    v, exposicion, kzt, altitud, g (None=0,85), areas. ``ErrorEntrada`` si es inválido o fuera de alcance."""
    if min(args.D, args.H, args.h) <= 0 or args.C < 0:
        raise ErrorEntrada("D, H y h deben ser mayores que cero y C no puede ser negativa.")
    if args.D > D_MAX or args.h > H_MAX:
        raise ErrorEntrada(f"D ≤ {D_MAX:g} m y h ≤ {H_MAX:g} m (Arts. 4.5.2 y 5.10): fuera del alcance.")
    h_d = args.H / args.D
    if not 0.25 <= h_d <= 4.0:
        raise ErrorEntrada(f"H/D = {h_d:.2f} fuera de 0,25 – 4,0 (Arts. 4.5.2 y 5.10.2).")
    if args.h < args.C + args.H:
        raise ErrorEntrada(f"La altura total h = {args.h:g} m no puede ser menor que C + H = "
                           f"{args.C + args.H:g} m.")
    if not args.abierto and not 0.0 <= args.theta <= 30.0:
        raise ErrorEntrada(f"θ = {args.theta:g}° fuera de 0°–30° para la cubierta (Figs. 4.5-5/5.10-2).")
    if args.s is not None and args.s <= 0:
        raise ErrorEntrada("El espaciamiento s entre centros debe ser mayor que cero.")
    if args.g is not None and args.g <= 0:
        raise ErrorEntrada("El factor de ráfaga G debe ser mayor que cero.")
    try:
        exposicion = CategoriaExposicion(args.exposicion)
    except ValueError:
        raise ErrorEntrada(f"Categoría de exposición inválida: {args.exposicion!r}") from None
    areas = tuple(args.areas)
    if not areas or any(a <= 0 for a in areas):
        raise ErrorEntrada("Indicá áreas efectivas mayores que cero.")

    kd, ke = obtener_kd_edificio(), calcular_ke(args.altitud)
    z_pared = args.C + args.H / 2.0
    try:
        kh = calcular_kz(args.h, exposicion)
        qh = calcular_qh(args.h, args.v, args.kzt, kd, ke, exposicion)
        qz = calcular_qz(z_pared, args.v, args.kzt, kd, ke, exposicion)
    except ValueError as exc:
        raise ErrorEntrada(f"Error: {exc}") from exc
    g = args.g if args.g is not None else calcular_g_rigido()
    regimen, t = regimen_espaciamiento(args.s, args.D)
    hay_aislado, hay_agrupado = regimen != "agrupado", regimen != "aislado"
    gcpi = cr.gcpi_abierto_arriba(h_d) if args.abierto else 0.0
    area_pared = args.D * args.H
    elevado = args.C > 0
    avisos: list[str] = []
    secciones: list[Seccion] = []
    theta = args.theta

    # ------------------------------------------------------------- SPRFV
    filas = []
    f_ais = sp.calcular_fuerza_pared_aislada(qz, g, area_pared) / 1000.0 if hay_aislado else None
    f_agr = (qh * g * sp.cf_pared_agrupado(h_d) * area_pared) / 1000.0 if hay_agrupado else None
    if hay_aislado:
        filas.append(FilaSilo("Aislado", {"cf": sp.CF_PARED_AISLADO, "q": qz, "f": f_ais}))
    if hay_agrupado:
        filas.append(FilaSilo("Agrupado", {"cf": sp.cf_pared_agrupado(h_d), "q": qh, "f": f_agr}))
    if regimen == "intermedio":
        fi = interpolar_espaciamiento_intermedio(f_ais, f_agr, args.s, args.D)
        filas.append(FilaSilo("Intermedio (interpolado en s)", {"cf": float("nan"), "q": float("nan"),
                                                                 "f": fi}))
    secciones.append(Seccion(
        "SPRFV — fuerza de arrastre en la pared", "Art. 4.5.2.1 y 4.5.2.4, Ec. 4.5-1",
        (("cf", "Cf", "{:.2f}"), ("q", "q [N/m²]", "{:.0f}"), ("f", "F [kN]", "{:.2f}")), tuple(filas),
        (f"F = q·G·Cf·Af con Af = D·H = {area_pared:.1f} m²; aislado q = qz a z = C + H/2 = "
         f"{z_pared:g} m, agrupado q = qh.",)))

    if not args.abierto:
        filas = []
        b = sp.dimension_b_zona1_techo(h_d, args.h, args.D)
        banda = sp.BandaTheta.MENOR_10 if theta < 10.0 else sp.BandaTheta.ENTRE_10_Y_30
        for zona in (sp.ZonaTechoSilo.ZONA_1, sp.ZonaTechoSilo.ZONA_2):
            cp_a = sp.CP_TECHO_AISLADO[zona] if hay_aislado else None
            cp_g = sp.cp_techo_agrupado(banda, zona, h_d) if hay_agrupado else None
            if hay_aislado:
                filas.append(FilaSilo(f"Zona {zona.value} (aislado)",
                                      {"cp": cp_a, "p": sp.calcular_presion_techo(qh, cp_a, 0.0)}))
            if hay_agrupado:
                filas.append(FilaSilo(f"Zona {zona.value} (agrupado)",
                                      {"cp": cp_g, "p": sp.calcular_presion_techo(qh, cp_g, 0.0)}))
            if regimen == "intermedio":
                ci = interpolar_espaciamiento_intermedio(cp_a, cp_g, args.s, args.D)
                filas.append(FilaSilo(f"Zona {zona.value} (interpolado)",
                                      {"cp": ci, "p": sp.calcular_presion_techo(qh, ci, 0.0)}))
        secciones.append(Seccion(
            "SPRFV — techo", "Art. 4.5.2.2 / 4.5.2.4, Ec. 4.5-4; Figs. 4.5-5 y 4.5-6",
            (("cp", "Cp", "{:+.2f}"), ("p", "p [N/m²]", "{:+.0f}")), tuple(filas),
            (f"Zona 1 de ancho b = {b:.2f} m medido desde el borde de barlovento (techos con θ < 10°); "
             "GCpi = 0 (silo cerrado).",)))
        if elevado:
            filas = []
            for etiqueta, pleno in (("Cp (+)", sp.CP_FONDO_AISLADO_POSITIVO),
                                    ("Cp (−)", sp.CP_FONDO_AISLADO_NEGATIVO)):
                cp = sp.cp_fondo_aislado(args.C, args.h, pleno)
                filas.append(FilaSilo(etiqueta, {"cp": cp, "p": qh * cp}))
            secciones.append(Seccion(
                "SPRFV — fondo (silo elevado)", "Art. 4.5.2.3 (solo aislado)",
                (("cp", "Cp", "{:+.2f}"), ("p", "p [N/m²]", "{:+.0f}")), tuple(filas),
                (f"C = {args.C:g} m; para C ≤ h/3 = {args.h / 3:.2f} m el Cp se interpola desde 0.",)))
            if hay_agrupado:
                avisos.append("El Art. 4.5.2.3 (fondo) solo se da para silos aislados; no hay valor "
                              "agrupado en el reglamento.")

    # --------------------------------------------------------------- C&R
    if hay_aislado:
        filas = [FilaSilo(f"α = {a:g}°", {
            "tabla": cr.cp_pared_aislada(a, h_d), "formula": cr.cp_pared_aislada_formula(a, h_d),
            "p": cr.calcular_presion_cr(qh, cr.cp_pared_aislada(a, h_d), gcpi)}) for a in ALFAS]
        secciones.append(Seccion(
            "C&R — paredes (aislado)", "Art. 5.10.2 y Ec. 5.10-1; Fig. 5.10-1",
            (("tabla", "GCp (Fig. 5.10-1)", "{:+.2f}"), ("formula", "GCp (Ecs. 5.10-2/3/4)", "{:+.2f}"),
             ("p", "p [N/m²]", "{:+.0f}")), tuple(filas),
            ("α = ángulo desde el punto de estancamiento. La presión usa la TABLA; la fórmula impresa no "
             "la reproduce (ver aviso).",)))
        avisos.append("Pared aislada: la tabla de la Fig. 5.10-1 y la fórmula de las Ecs. 5.10-2/3/4 NO "
                      "coinciden (hasta 0,2); se usa la tabla. Revisar contra otra edición antes de un "
                      "proyecto real.")
    if hay_agrupado:
        caso = cr.CasoSiloAgrupado(args.caso_pared)
        filas = []
        for zona in cr.zonas_pared_agrupada(caso):
            for area in areas:
                gcp = cr.gcp_pared_agrupada(zona, area)
                filas.append(FilaSilo(f"Zona {zona.value}", {
                    "area": area, "gcp": gcp, "p": cr.calcular_presion_cr(qh, gcp, gcpi)}))
        secciones.append(Seccion(
            "C&R — paredes (agrupado)", f"Art. 5.10.6, Fig. 5.10-4, Caso {caso.value}",
            (("area", "A [m²]", "{:g}"), ("gcp", "GCp", "{:+.2f}"), ("p", "p [N/m²]", "{:+.0f}")),
            tuple(filas),
            ("Caso A: 0 < S < 0,25D (zonas 5a, 9, 8, 5b). Caso B: silos intermedios con S ≤ 0 "
             "(zonas 5a y 5b). Cada zona trae un solo signo.",)))
    if not args.abierto:
        def cubierta(enum_zonas, fun, titulo, cita, zonas_validas):
            filas = []
            for zona in zonas_validas:
                for area in areas:
                    c = fun(zona, area, theta)
                    filas.append(FilaSilo(f"Zona {zona.value}", {
                        "area": area, "pos": c.positivo, "neg": c.negativo,
                        "p_pos": cr.calcular_presion_cr(qh, c.positivo, gcpi),
                        "p_neg": cr.calcular_presion_cr(qh, c.negativo, gcpi)}))
            secciones.append(Seccion(
                titulo, cita, (("area", "A [m²]", "{:g}"), ("pos", "GCp (+)", "{:+.2f}"),
                               ("neg", "GCp (−)", "{:+.2f}"), ("p_pos", "p (+) [N/m²]", "{:+.0f}"),
                               ("p_neg", "p (−) [N/m²]", "{:+.0f}")), tuple(filas),
                ("Zona 3 solo con θ ≤ 30°; zona 4 solo con θ > 15°; el GCp (+) depende de θ "
                 "(línea A si θ < 10°, B si θ ≥ 10°).",)))
        Za, Zg = cr.ZonaCubiertaSiloAislada, cr.ZonaCubiertaSiloAgrupada
        if hay_aislado:
            zonas = [z for z in (Za.ZONA_1, Za.ZONA_2, Za.ZONA_3, Za.ZONA_4)
                     if not (z is Za.ZONA_4 and theta <= 15.0)]
            cubierta(Za, cr.gcp_cubierta_aislada, "C&R — cubierta (aislado)",
                     "Art. 5.10.4; Fig. 5.10-2", zonas)
        if hay_agrupado:
            zonas = [z for z in (Zg.ZONA_1, Zg.ZONA_2, Zg.ZONA_3A, Zg.ZONA_3B, Zg.ZONA_4)
                     if not (z is Zg.ZONA_4 and theta <= 15.0)]
            cubierta(Zg, cr.gcp_cubierta_agrupada, "C&R — cubierta (agrupado)",
                     "Art. 5.10.6; Fig. 5.10-3", zonas)
    if elevado:
        filas = [FilaSilo("Zona 3", {"a": cr.GCP_FONDO_ZONA_3[0], "b": cr.GCP_FONDO_ZONA_3[1],
                                     "pa": qh * cr.GCP_FONDO_ZONA_3[0], "pb": qh * cr.GCP_FONDO_ZONA_3[1]}),
                 FilaSilo("Zonas 1 y 2", {"a": cr.GCP_FONDO_ZONAS_1_2[0], "b": cr.GCP_FONDO_ZONAS_1_2[1],
                                          "pa": qh * cr.GCP_FONDO_ZONAS_1_2[0],
                                          "pb": qh * cr.GCP_FONDO_ZONAS_1_2[1]})]
        secciones.append(Seccion(
            "C&R — fondo (silo elevado)", "Art. 5.10.5",
            (("a", "GCp caso 1", "{:+.2f}"), ("b", "GCp caso 2", "{:+.2f}"),
             ("pa", "p caso 1 [N/m²]", "{:+.0f}"), ("pb", "p caso 2 [N/m²]", "{:+.0f}")), tuple(filas),
            ("Se verifican ambos casos; el reglamento da las zonas 1 y 2 con dos valores positivos.",)))
    secciones.append(Seccion(
        "Fuerza total de empuje en la pared", "Art. 5.10.7, Ec. 5.10-7",
        (("fe", "Fe [kN]", "{:.2f}"),),
        (FilaSilo("Fe = 0,63·qh·D·H", {"fe": cr.calcular_fuerza_empuje_total(qh, args.D, args.H) / 1000.0}),)))

    if args.abierto:
        avisos.append(f"Abierto arriba: GCpi = −0,9 − 0,35·log10(H/D) = {gcpi:.2f} (Ec. 5.10-5); no se "
                      "calculan techo ni cubierta.")
    else:
        avisos.append("Silo cerrado: GCpi = 0 (el Art. 5.10.3 solo da GCpi para abiertos arriba); "
                      "verificar contra el reglamento.")
    if regimen == "intermedio":
        avisos.append(f"Espaciamiento intermedio (1,25D < s < 2D): se informan el caso aislado y el "
                      f"agrupado; interpolar linealmente en s con peso t = {t:.2f} sobre el aislado. "
                      "Solo en SPRFV de pared y techo se muestra el valor ya interpolado.")
    return ResultadoSilo(args, exposicion, kd, ke, kh, qh, qz, z_pared, g, h_d, regimen, t, gcpi,
                         tuple(secciones), tuple(avisos))


_ANCHO = 82


def generar_reporte_silo(r: ResultadoSilo) -> str:
    a = r.args
    L = ["═" * _ANCHO, "MEMORIA DE CÁLCULO — SILO / TANQUE CILÍNDRICO VERTICAL",
         "(CIRSOC 102-25, Arts. 4.5.2 y 5.10)", "═" * _ANCHO, "", "1. Datos de entrada", "─" * _ANCHO,
         f"  D = {a.D:g} m;  H = {a.H:g} m;  h = {a.h:g} m;  C = {a.C:g} m;  "
         f"{'abierto arriba' if a.abierto else f'cubierta θ = {a.theta:g}°'};  H/D = {r.h_d:.2f}",
         f"  Espaciamiento: {r.regimen}" + ("" if a.s is None else f" (s = {a.s:g} m)"),
         f"  V = {a.v:g} m/s;  exposición {r.exposicion.value};  Kzt = {a.kzt:g};  altitud = {a.altitud:g} m",
         "", "2. Parámetros generales", "─" * _ANCHO,
         f"  Kd = {r.kd:.3f}   Ke = {r.ke:.4f}   Kh = {r.kh:.4f}   [Arts. 1.6, 1.12, 1.13]",
         f"  qh = {r.qh:.1f} N/m² (z = h);  qz = {r.qz_pared:.1f} N/m² (z = {r.z_pared:g} m)   [Art. 1.13]",
         f"  G = {r.g:.3f}   [Art. 1.9.1];   GCpi = {r.gcpi:+.2f}", "", "3. Resultados", "─" * _ANCHO]
    for sec in r.secciones:
        L += [f"  ▸ {sec.titulo}   [{sec.cita}]"]
        L.append("      " + f"{'':<30}" + "".join(f"{t:>24}" for _, t, _ in sec.columnas))
        for f in sec.filas:
            celdas = []
            for k, _, fmt in sec.columnas:
                v = f.valores[k]
                celdas.append("—" if isinstance(v, float) and math.isnan(v) else fmt.format(v))
            L.append("      " + f"{f.etiqueta:<30}" + "".join(f"{c:>24}" for c in celdas))
        for n in sec.notas:
            L.append(f"      ({n})")
        L.append("")
    L += ["  Avisos:"] + [f"  ! {x}" for x in r.avisos]
    L += ["", "4. Alcance y limitaciones", "─" * _ANCHO,
          "  · Silos, tanques y recipientes cilíndricos verticales con h ≤ 40 m, D ≤ 40 m y 0,25 ≤ H/D ≤ 4.",
          "  · No deriva la geometría de un grupo real de silos (posiciones, más de dos unidades).",
          "  · Domos con θ ≥ 10° (Fig. 2.4-2) y la fricción no están implementados.",
          "  · Kd = 0,85: el núcleo usa el mismo valor que para edificios; verificar en Tabla 1.6-1.", ""]
    return "\n".join(L)
