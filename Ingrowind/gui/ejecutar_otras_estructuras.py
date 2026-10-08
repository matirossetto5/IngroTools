#!/usr/bin/env python3
"""Runner de ACCESORIOS y OTRAS ESTRUCTURAS sobre edificios, CIRSOC 102-25 (sin UI; lo usa Qt). Cuatro
modalidades, cada una con su parte SPRFV (Cap. 2/4) y su parte C&R (Cap. 5) cuando existen:

- ``equipos``   — equipos y estructuras sobre techo: Fh = qh·(GCr)·Af y Fv = qh·(GCr)·Ar (Art. 4.5.1,
  Ecs. 4.5-2/4.5-3); presiones de C&R = fuerza / área (Art. 5.8); aviso de carga mínima (Art. 4.8).
- ``parapetos`` — SPRFV pp = qp·(GCpn) (Art. 2.4.5 / 4.6, Ec. 2.4-4); C&R p = qp·[(GCp) − (GCpi)] por cara
  y caso A/B (Art. 5.6, Ec. 5.6-1, h ≤ 20 m).
- ``voladizos`` — C&R (GCp) = (GCp)sup − (GCp)pared+, p = qh·[(GCp) − (GCpi)] (Art. 5.7, Ec. 5.7-1, h ≤ 20 m);
  SPRFV opcional p = qh·G·(Cp sup − 0,8) si se informa Cp sup de la Fig. 2.4-1 (Art. 2.4.4, ver FLAG).
- ``aleros``    — aleros adosados a paredes, p = qh·(GCp) sin GCpi (Art. 5.9, Ec. 5.9-1): por superficie y neto.

El área efectiva y la zona del elemento las define quien calcula (no se deriva geometría).
"""

from __future__ import annotations

from dataclasses import dataclass, field

from gui.ejecutar_edificio_cr import FORMAS_CUBIERTA, H_MAXIMA_PARTE_1_M, zonas_cubierta
from gui.ejecutar_edificio_sprfv import ErrorEntrada
from gui.tablas_resultado import Fila, Seccion, texto_secciones
from viento102.edificio_cr import parte4_accesorios as acc
from viento102.edificio_cr import parte4_aleros as al
from viento102.edificio_cr.coeficientes_presion_cr import ZonaPared, gcp_pared
from viento102.edificio_sprfv import parapetos_voladizos as pv
from viento102.edificio_sprfv.altitud import calcular_ke
from viento102.edificio_sprfv.direccionalidad import obtener_kd_edificio
from viento102.edificio_sprfv.factor_rafaga import calcular_g_rigido
from viento102.edificio_sprfv.presion_dinamica import calcular_kz, calcular_qh, calcular_qz
from viento102.edificio_sprfv.presion_interna import obtener_gcpi
from viento102.edificio_sprfv.tipos import CategoriaExposicion, ClasificacionCerramiento
from viento102.otras_estructuras import carga_minima_oe as cm
from viento102.otras_estructuras import equipos_techo as eq

MODOS = {
    "equipos": "Equipos y estructuras sobre techo (Art. 4.5.1 / 5.8)",
    "parapetos": "Parapetos (Art. 2.4.5 / 5.6)",
    "voladizos": "Voladizos de cubierta (Art. 2.4.4 / 5.7)",
    "aleros": "Aleros adosados a paredes (Art. 5.9)",
}
CLASIFICACIONES = {
    "abierto": ClasificacionCerramiento.ABIERTO,
    "parcialmente_abierto": ClasificacionCerramiento.PARCIALMENTE_ABIERTO,
    "parcialmente_cerrado": ClasificacionCerramiento.PARCIALMENTE_CERRADO,
    "cerrado": ClasificacionCerramiento.CERRADO,
}


@dataclass(frozen=True)
class ResultadoOtras:
    modo: str
    args: object
    exposicion: CategoriaExposicion
    kd: float
    ke: float
    kh: float
    qh: float
    parametros: tuple[str, ...]
    secciones: tuple[Seccion, ...]
    avisos: tuple[str, ...] = field(default_factory=tuple)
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
        raise ErrorEntrada("Indicá al menos un área efectiva de viento [m²].")
    return sorted(set(areas))


def _base(args, z_qh: float | None = None):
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


def calcular_otras(args) -> ResultadoOtras:
    if args.modo not in MODOS:
        raise ErrorEntrada(f"Modalidad inválida: {args.modo!r}")
    if args.h <= 0:
        raise ErrorEntrada("La altura h debe ser mayor que cero.")
    return {"equipos": _equipos, "parapetos": _parapetos, "voladizos": _voladizos,
            "aleros": _aleros}[args.modo](args)


def _exigir_parte_1(args, que: str) -> None:
    if args.h > H_MAXIMA_PARTE_1_M:
        raise ErrorEntrada(f"{que}: con h > 20 m el GCp sale de la Parte 2 del Cap. 5 (Fig. 5.4-1), que "
                           "todavía no tiene interfaz.")


def _areas(args) -> tuple[float, ...]:
    areas = tuple(args.areas)
    if not areas or any(a <= 0 for a in areas):
        raise ErrorEntrada("Indicá áreas efectivas mayores que cero.")
    return areas


# ------------------------------------------------------------- Art. 4.5.1 y 5.8
def _equipos(args) -> ResultadoOtras:
    if min(args.B, args.L, args.Af, args.Ar) <= 0:
        raise ErrorEntrada("B, L, Af y Ar deben ser mayores que cero.")
    if args.A_pared is not None and args.A_pared <= 0:
        raise ErrorEntrada("El área de la pared del equipo debe ser mayor que cero.")
    exposicion, kd, ke, kh, qh = _base(args)
    try:
        gcr_h, gcr_v = eq.gcr_lateral(args.Af, args.B, args.h), eq.gcr_vertical(args.Ar, args.B, args.L)
    except ValueError as exc:
        raise ErrorEntrada(str(exc)) from exc
    fh = eq.calcular_fuerza_lateral(qh, gcr_h, args.Af) / 1000.0
    fv = eq.calcular_fuerza_vertical(qh, gcr_v, args.Ar) / 1000.0
    secciones = [Seccion(
        "SPRFV — fuerzas sobre el equipo", "Art. 4.5.1, Ecs. 4.5-2 y 4.5-3",
        (("area", "Área [m²]", "{:.2f}"), ("gcr", "(GCr)", "{:.3f}"), ("f", "F [kN]", "{:.2f}")),
        (Fila("Fh lateral (Af)", {"area": args.Af, "gcr": gcr_h, "f": fh}),
         Fila("Fv de levantamiento (Ar)", {"area": args.Ar, "gcr": gcr_v, "f": fv})),
        ("(GCr) = 1,9 / 1,5 para áreas < 0,1·B·h / 0,1·B·L, y baja linealmente a 1,0 hasta B·h / B·L. "
         "Fh se aplica a una altura ≥ la del centroide de Af.",))]
    filas = [Fila("Cubierta del equipo (hacia arriba)", {"area": args.Ar, "p": fv * 1000.0 / args.Ar})]
    if args.A_pared is not None:
        filas.insert(0, Fila("Pared del equipo (hacia dentro y hacia fuera)",
                             {"area": args.A_pared, "p": fh * 1000.0 / args.A_pared}))
    secciones.append(Seccion(
        "C&R — presión sobre el equipo", "Art. 5.8",
        (("area", "Área [m²]", "{:.2f}"), ("p", "p [N/m²]", "{:+.0f}")), tuple(filas),
        ("Presión = fuerza (Art. 4.5.1) / área de la superficie respectiva.",)))
    avisos = [f"Art. 4.8: {w.mensaje}" for w in cm.verificar_carga_minima_oe(fh, args.Af)]
    return ResultadoOtras(
        "equipos", args, exposicion, kd, ke, kh, qh,
        ("qh a la altura media del edificio h; B y L = dimensiones del edificio, Af / Ar = áreas "
         "proyectadas vertical / horizontal del equipo.",),
        tuple(secciones), tuple(avisos), "Art. 4.5.1 / 5.8")


# ----------------------------------------------------------------- parapetos
def _parapetos(args) -> ResultadoOtras:
    if args.hp <= 0:
        raise ErrorEntrada("La altura del parapeto hp debe ser mayor que cero.")
    if args.clasificacion not in CLASIFICACIONES:
        raise ErrorEntrada(f"Clasificación de cerramiento inválida: {args.clasificacion!r}")
    exposicion, kd, ke, kh, qh = _base(args)
    try:
        qp = calcular_qz(args.h + args.hp, args.v, args.kzt, kd, ke, exposicion)
    except ValueError as exc:
        raise ErrorEntrada(f"Error: {exc}") from exc
    secciones = [Seccion(
        "SPRFV — parapeto", "Art. 2.4.5 y 4.6, Ec. 2.4-4",
        (("gcpn", "(GCpn)", "{:+.1f}"), ("p", "pp [N/m²]", "{:+.0f}")),
        (Fila("Parapeto a barlovento", {"gcpn": pv.GCPN_PARAPETO_BARLOVENTO,
                                        "p": pv.calcular_presion_parapeto_sprfv(qp, pv.GCPN_PARAPETO_BARLOVENTO)}),
         Fila("Parapeto a sotavento", {"gcpn": pv.GCPN_PARAPETO_SOTAVENTO,
                                       "p": pv.calcular_presion_parapeto_sprfv(qp, pv.GCPN_PARAPETO_SOTAVENTO)})),
        (f"qp = {qp:.0f} N/m² a z = h + hp = {args.h + args.hp:g} m; sin factor G aparte.",))]
    avisos: list[str] = []
    if args.h <= H_MAXIMA_PARTE_1_M:
        areas = _areas(args)
        if args.forma_cubierta not in FORMAS_CUBIERTA:
            raise ErrorEntrada(f"Forma de cubierta inválida: {args.forma_cubierta!r}")
        gcpi = abs(obtener_gcpi(CLASIFICACIONES[args.clasificacion]).positivo)
        _, zonas_cub = zonas_cubierta(args.forma_cubierta, args.theta_techo, False)
        filas = []
        for area in areas:
            barlo = gcp_pared(ZonaPared.ZONA_4, area, args.theta_techo).positivo
            pb = qp * (barlo + gcpi)                       # GCpi más desfavorable: de signo opuesto
            for rotulo, fun, _ in zonas_cub:               # Caso A: succión de cubierta a sotavento
                try:
                    so = fun(area).negativo
                except ValueError as exc:
                    raise ErrorEntrada(f"{rotulo}, A = {area:g} m²: {exc}") from exc
                ps = qp * (so - gcpi)
                filas.append(Fila(f"Caso A — sotavento: {rotulo}", {
                    "area": area, "gb": barlo, "gs": so, "pb": pb, "ps": ps, "neta": pb - ps}))
            for zona in (ZonaPared.ZONA_4, ZonaPared.ZONA_5):   # Caso B: succión de pared a sotavento
                so = gcp_pared(zona, area, args.theta_techo).negativo
                ps = qp * (so - gcpi)
                filas.append(Fila(f"Caso B — sotavento: pared zona {zona.value}", {
                    "area": area, "gb": barlo, "gs": so, "pb": pb, "ps": ps, "neta": pb - ps}))
        secciones.append(Seccion(
            "C&R — parapeto", "Art. 5.6, Ec. 5.6-1",
            (("area", "A [m²]", "{:g}"), ("gb", "GCp barlov.", "{:+.2f}"), ("gs", "GCp sotav.", "{:+.2f}"),
             ("pb", "p barlov. [N/m²]", "{:+.0f}"), ("ps", "p sotav. [N/m²]", "{:+.0f}"),
             ("neta", "neta [N/m²]", "{:+.0f}")), tuple(filas),
            (f"GCpi = ±{gcpi:.2f} (cerramiento del propio parapeto), se toma el signo desfavorable en "
             "cada cara. Revestimientos: usar cada cara por separado; «neta» solo para el parapeto "
             "como conjunto.",)))
    else:
        avisos.append("El C&R del parapeto con h > 20 m usa la Parte 2 (Fig. 5.4-1), todavía sin interfaz: "
                      "solo se muestra el SPRFV.")
    return ResultadoOtras(
        "parapetos", args, exposicion, kd, ke, kh, qh,
        (f"qp = qz a la parte superior del parapeto (z = h + hp = {args.h + args.hp:g} m).",),
        tuple(secciones), tuple(avisos), "Art. 2.4.5 / 5.6")


# ----------------------------------------------------------------- voladizos
def _voladizos(args) -> ResultadoOtras:
    _exigir_parte_1(args, "Voladizo")
    if args.forma_cubierta not in FORMAS_CUBIERTA:
        raise ErrorEntrada(f"Forma de cubierta inválida: {args.forma_cubierta!r}")
    if args.zona_pared not in ("4", "5"):
        raise ErrorEntrada("La zona de pared adyacente debe ser 4 o 5.")
    areas = _areas(args)
    exposicion, kd, ke, kh, qh = _base(args)
    zona_pared = ZonaPared(args.zona_pared)
    fuente, zonas_cub = zonas_cubierta(args.forma_cubierta, args.theta_techo, args.con_voladizo)
    gcpi = abs(obtener_gcpi(CLASIFICACIONES[args.clasificacion]).positivo) if args.volumen_interno else 0.0
    filas = []
    for rotulo, fun, _ in zonas_cub:
        for area in areas:
            try:
                sup = fun(area).negativo
            except ValueError as exc:
                raise ErrorEntrada(f"{rotulo}, A = {area:g} m²: {exc}") from exc
            inf = gcp_pared(zona_pared, area, args.theta_techo).positivo
            total = acc.calcular_gcp_voladizo(sup, inf)
            filas.append(Fila(rotulo, {"area": area, "sup": sup, "inf": inf, "total": total,
                                       "p": acc.calcular_presion_voladizo(qh, total, gcpi)}))
    secciones = [Seccion(
        "C&R — voladizo de cubierta", f"Art. 5.7, Ec. 5.7-1; {fuente}",
        (("area", "A [m²]", "{:g}"), ("sup", "GCp superior", "{:+.2f}"),
         ("inf", f"GCp pared {args.zona_pared} (+)", "{:+.2f}"), ("total", "GCp total", "{:+.2f}"),
         ("p", "p [N/m²]", "{:+.0f}")), tuple(filas),
        ("GCp total = GCp superior − GCp positivo de la pared adyacente (suma de contribuciones en el "
         "mismo sentido de sustentación; verificado con el ejemplo del comentario C 5.3). "
         + ("Con volumen interno: GCpi aplicado." if args.volumen_interno else "GCpi = 0 (sin volumen interno)."),))]
    avisos = []
    if args.cp_superior_sprfv is not None:
        g = calcular_g_rigido()
        p = pv.calcular_presion_voladizo_sprfv(qh, g, args.cp_superior_sprfv)
        secciones.append(Seccion(
            "SPRFV — voladizo a barlovento", "Art. 2.4.4",
            (("cps", "Cp superior", "{:+.2f}"), ("cpi", "Cp inferior", "{:+.2f}"), ("p", "p [N/m²]", "{:+.0f}")),
            (Fila("Voladizo a barlovento", {"cps": args.cp_superior_sprfv,
                                            "cpi": pv.CP_VOLADIZO_INFERIOR_BARLOVENTO, "p": p}),),
            (f"p = qh·G·(Cp sup − Cp inf) con G = {g:.2f}.",)))
        avisos.append("SPRFV del voladizo: el Art. 2.4.4 no da la fórmula de combinación; se adoptó la misma "
                      "resta que en C&R (FLAG del núcleo). Verificar contra el reglamento.")
    return ResultadoOtras(
        "voladizos", args, exposicion, kd, ke, kh, qh,
        (f"(GCp) superior: {fuente}; inferior: pared zona {args.zona_pared} (Fig. 5.3-1), mismo área.",),
        tuple(secciones), tuple(avisos), "Art. 2.4.4 / 5.7")


# -------------------------------------------------------------------- aleros
def _aleros(args) -> ResultadoOtras:
    if args.hc_he < 0:
        raise ErrorEntrada("hc/he no puede ser negativo.")
    areas = _areas(args)
    exposicion, kd, ke, kh, qh = _base(args)
    h = args.h
    interpolar = args.interpolar and 20.0 < h < 30.0
    if args.interpolar and not 20.0 < h < 30.0:
        raise ErrorEntrada("La interpolación (Excepciones 1 y 2 del Art. 5.9) solo aplica a 20 m < h < 30 m.")
    if interpolar:
        sup = lambda s, a: al.gcp_alero_adosado_por_superficie_interpolado(h, s, a)
        neto = lambda a: al.gcp_alero_adosado_neto_interpolado(h, args.hc_he, a)
        fuente = "Figs. 5.9-1 y 5.9-2, interpolado en h"
    elif h <= 20.0:
        sup, neto, fuente = al.gcp_alero_adosado_por_superficie_h20, \
            (lambda a: al.gcp_alero_adosado_neto_h20(args.hc_he, a)), "Figs. 5.9-1A / 5.9-1B"
    else:
        sup, neto, fuente = al.gcp_alero_adosado_por_superficie_h_mayor_20, \
            (lambda a: al.gcp_alero_adosado_neto_h_mayor_20(args.hc_he, a)), "Figs. 5.9-2A / 5.9-2B"
    filas_sup, filas_neto = [], []
    try:
        for area in areas:
            for s in (al.SuperficieAlero.SUPERIOR, al.SuperficieAlero.INFERIOR):
                c = sup(s, area)
                p = al.calcular_presion_alero_adosado(qh, c)
                filas_sup.append(Fila(f"Superficie {s.value}", {
                    "area": area, "pos": c.positivo, "neg": c.negativo,
                    "p_pos": p.positivo, "p_neg": p.negativo}))
            c = neto(area)
            p = al.calcular_presion_alero_adosado(qh, c)
            filas_neto.append(Fila(f"Neto, hc/he = {args.hc_he:g}", {
                "area": area, "pos": c.positivo, "neg": c.negativo, "p_pos": p.positivo, "p_neg": p.negativo}))
    except ValueError as exc:
        raise ErrorEntrada(str(exc)) from exc
    cols = (("area", "A [m²]", "{:g}"), ("pos", "GCp (+)", "{:+.2f}"), ("neg", "GCp (−)", "{:+.2f}"),
            ("p_pos", "p (+) [N/m²]", "{:+.0f}"), ("p_neg", "p (−) [N/m²]", "{:+.0f}"))
    secciones = (
        Seccion("Por superficie (fijaciones de cada superficie)", f"Art. 5.9, Ec. 5.9-1; {fuente}",
                cols, tuple(filas_sup), ("p = qh·(GCp), sin GCpi: el coeficiente ya es neto.",)),
        Seccion("Neto (estructura del alero)", f"Art. 5.9, Ec. 5.9-1; {fuente}", cols, tuple(filas_neto),
                ("hc/he = altura del alero en el borde exterior / en el borde adosado a la pared.",)))
    avisos = []
    if args.hc_he > 1.0:
        avisos.append("hc/he > 1: el reglamento tabula hasta 1,0; se usa la banda de hc/he ≥ 0,9.")
    return ResultadoOtras(
        "aleros", args, exposicion, kd, ke, kh, qh,
        ("Alero adosado a una pared con pendiente ≤ 2 %; qh a la altura media del edificio.",),
        secciones, tuple(avisos), "Art. 5.9")


_ANCHO = 82


def generar_reporte_otras(r: ResultadoOtras) -> str:
    a = r.args
    L = ["═" * _ANCHO, f"MEMORIA DE CÁLCULO — {MODOS[r.modo].upper()}", f"(CIRSOC 102-25, {r.articulo})",
         "═" * _ANCHO, "", "1. Datos de entrada", "─" * _ANCHO,
         f"  h = {a.h:g} m;  V = {a.v:g} m/s;  exposición {r.exposicion.value};  Kzt = {a.kzt:g};  "
         f"altitud = {a.altitud:g} m", "", "2. Parámetros generales", "─" * _ANCHO,
         f"  Kd = {r.kd:.3f}   Ke = {r.ke:.4f}   Kh = {r.kh:.4f}   [Arts. 1.6, 1.12, 1.13]",
         f"  qh = 0,613 · Kh · Kzt · Kd · Ke · V² = {r.qh:.1f} N/m²   [Art. 1.13.2, Ec. 1.13-1]"]
    L += [f"  {p}" for p in r.parametros]
    L += ["", "3. Resultados", "─" * _ANCHO] + texto_secciones(r.secciones)
    if r.avisos:
        L += ["  Avisos:"] + [f"  ! {x}" for x in r.avisos] + [""]
    L += ["4. Alcance y limitaciones", "─" * _ANCHO,
          "  · La zona, el área efectiva y la ubicación del elemento las define quien calcula.",
          "  · Los GCp de cubierta y pared salen de la Parte 1 del Cap. 5 (h ≤ 20 m).",
          "  · Chimeneas, tanques, carteles abiertos, entramados y torres (Figs. 4.5-1 a 4.5-3) no están",
          "    implementados; ver Cartel y Silos y tanques para esas tipologías.",
          "  · Kd = 0,85: el núcleo usa el mismo valor que para edificios; verificar en Tabla 1.6-1.", ""]
    return "\n".join(L)
