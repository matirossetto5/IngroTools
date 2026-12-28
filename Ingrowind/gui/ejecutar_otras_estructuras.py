#!/usr/bin/env python3
"""Runner de OTRAS ESTRUCTURAS y accesorios de edificio (CIRSOC 102-25, Cap. 4 y Cap. 5 Parte 4).

Pipeline puro, sin UI. Cuatro elementos:
  · «equipo»: estructuras y equipamientos sobre techos. SPRFV: Fh y Fv (Ecs. 4.5-2/4.5-3, Art. 4.5.1); C&R: presión
    por división de fuerza / área (Art. 5.8); y el control de la carga mínima del Art. 4.8 (0,8 kN/m²·Af).
  · «parapeto»: SPRFV (Art. 2.4.5 / 4.6, Ec. 2.4-4: pp = qp·(GCpn)) y C&R (Art. 5.6, Ec. 5.6-1, casos A y B).
  · «voladizo»: SPRFV (Art. 2.4.4 / 4.7) y C&R (Art. 5.7, Ec. 5.7-1: GCp = GCp superior − GCp pared adyacente).
  · «alero»: aleros adosados a paredes (Art. 5.9, Ec. 5.9-1: p = qh·(GCp), sin GCpi).

Los (GCp) de pared y cubierta salen de las figuras del Cap. 5 ya cargadas (Parte 1, h ≤ 20 m); la zona donde cae el
elemento la declara el usuario. Fuera de alcance: chimeneas, tanques, carteles abiertos/entramados y torres (Figs.
4.5-1 a 4.5-3 no implementadas) y edificios con h > 20 m en parapeto y voladizo.
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass, field

from gui.ejecutar_edificio_cr import _NOMBRES_CLASIFICACION
from gui.ejecutar_edificio_sprfv import ErrorEntrada, validar_datos_viento
from viento102.edificio_cr import parte4_accesorios as p4
from viento102.edificio_cr import parte4_aleros as al
from viento102.edificio_cr.coeficientes_presion_cr import ZonaCubierta, ZonaPared, gcp_pared
from viento102.edificio_sprfv import coeficientes_presion as cp
from viento102.edificio_sprfv import parapetos_voladizos as pv
from viento102.edificio_sprfv.altitud import calcular_ke
from viento102.edificio_sprfv.direccionalidad import obtener_kd_edificio
from viento102.edificio_sprfv.factor_rafaga import calcular_g_rigido
from viento102.edificio_sprfv.presion_dinamica import calcular_qh, calcular_qz
from viento102.edificio_sprfv.presion_interna import obtener_gcpi
from viento102.edificio_sprfv.tipos import CategoriaExposicion
from viento102.otras_estructuras import equipos_techo as eq
from viento102.otras_estructuras.carga_minima_oe import PRESION_MINIMA_OTRAS_ESTRUCTURAS_KN_M2, verificar_carga_minima_oe

from gui.ejecutar_edificio_cr import _gcp_cubierta

MODOS = {
    "equipo": "Equipo o estructura sobre techo (Arts. 4.5.1, 5.8, 4.8)",
    "parapeto": "Parapeto (Arts. 2.4.5 y 5.6)",
    "voladizo": "Voladizo de cubierta (Arts. 2.4.4 y 5.7)",
    "alero": "Alero adosado a pared (Art. 5.9)",
}
ZONAS_PARED = {"4": ZonaPared.ZONA_4, "5": ZonaPared.ZONA_5}
ZONAS_CUBIERTA = {"1": ZonaCubierta.ZONA_1, "2": ZonaCubierta.ZONA_2, "3": ZonaCubierta.ZONA_3}
H_MAX_M = 20.0


@dataclass(frozen=True)
class FilaOE:
    seccion: str       # "SPRFV" | "C&R" | "Control"
    concepto: str
    coef: float | None
    valor: float
    unidad: str        # "N", "N/m²", "kN"
    ref: str


@dataclass
class ResultadoOE:
    args: argparse.Namespace
    qh: float
    kd: float
    ke: float
    g: float
    q_extra: tuple[str, float] | None = None       # ("qp", valor) cuando el elemento usa otra altura
    filas: list[FilaOE] = field(default_factory=list)
    avisos: list[str] = field(default_factory=list)


def _requiere_cr_parte_1(a: argparse.Namespace) -> None:
    if a.altura > H_MAX_M:
        raise ErrorEntrada(f"h = {a.altura:g} m supera 20 m: los (GCp) de pared y cubierta salen de la Parte 2 del "
                           "Cap. 5, todavía sin interfaz.")


def calcular_resultados_oe(args: argparse.Namespace) -> ResultadoOE:
    """Levanta `ErrorEntrada` ante datos inválidos o fuera de alcance."""
    a = args
    if a.modo not in MODOS:
        raise ErrorEntrada(f"Elemento inválido: {a.modo!r}")
    if a.altura <= 0:
        raise ErrorEntrada("La altura del edificio h debe ser positiva.")
    avisos = validar_datos_viento(a)
    try:
        exposicion = CategoriaExposicion(a.exposicion)
        clasificacion = _NOMBRES_CLASIFICACION[a.clasificacion]
        kd, ke = obtener_kd_edificio(), calcular_ke(a.altitud)
        g = a.g if a.g is not None else calcular_g_rigido()
        qh = calcular_qh(a.altura, a.v, a.kzt, kd, ke, exposicion)
    except (ValueError, KeyError) as exc:
        raise ErrorEntrada(f"Error: {exc}") from exc
    r = ResultadoOE(a, qh, kd, ke, g, avisos=avisos)
    try:
        {"equipo": _equipo, "parapeto": _parapeto, "voladizo": _voladizo, "alero": _alero}[a.modo](
            r, exposicion, clasificacion)
    except ValueError as exc:
        raise ErrorEntrada(f"Error: {exc}") from exc
    return r


# ----------------------------------------------------------------------------- equipo
def _equipo(r: ResultadoOE, exposicion, clasificacion) -> None:
    a = r.args
    if min(a.b, a.l, a.af, a.ar, a.area_pared_equipo) <= 0:
        raise ErrorEntrada("B, L, Af, Ar y el área de pared del equipo deben ser positivos.")
    gcr_h, gcr_v = eq.gcr_lateral(a.af, a.b, a.altura), eq.gcr_vertical(a.ar, a.b, a.l)
    fh, fv = eq.calcular_fuerza_lateral(r.qh, gcr_h, a.af), eq.calcular_fuerza_vertical(r.qh, gcr_v, a.ar)
    r.filas += [
        FilaOE("SPRFV", f"Fuerza lateral Fh = qh·(GCr)·Af,  (GCr) = {gcr_h:.3f}", gcr_h, fh, "N", "Ec. 4.5-2, Art. 4.5.1"),
        FilaOE("SPRFV", f"Fuerza vertical de levantamiento Fv = qh·(GCr)·Ar,  (GCr) = {gcr_v:.3f}", gcr_v, fv, "N",
               "Ec. 4.5-3, Art. 4.5.1"),
        FilaOE("C&R", "Presión sobre cada pared del equipo (hacia adentro y hacia afuera)", None,
               p4.calcular_presion_pared_equipo_sobre_techo(fh, a.area_pared_equipo), "N/m²", "Art. 5.8"),
        FilaOE("C&R", "Presión sobre la cubierta del equipo (hacia arriba)", None,
               p4.calcular_presion_cubierta_equipo_sobre_techo(fv, a.ar), "N/m²", "Art. 5.8"),
    ]
    minimo_kn = PRESION_MINIMA_OTRAS_ESTRUCTURAS_KN_M2 * a.af
    r.filas.append(FilaOE("Control", "Carga mínima horizontal 0,8 kN/m²·Af", None, minimo_kn, "kN", "Art. 4.8"))
    r.avisos += [adv.mensaje for adv in verificar_carga_minima_oe(fh / 1000.0, a.af)]
    r.avisos.append("Fh actúa a una altura sobre el techo ≥ la del centroide de Af (Art. 4.5.1); el punto de "
                    "aplicación no se deriva.")


# ----------------------------------------------------------------------------- parapeto
def _parapeto(r: ResultadoOE, exposicion, clasificacion) -> None:
    a = r.args
    if a.altura_parapeto <= 0 or a.area <= 0:
        raise ErrorEntrada("La altura del parapeto y el área efectiva deben ser positivas.")
    _requiere_cr_parte_1(a)
    qp = calcular_qz(a.altura + a.altura_parapeto, a.v, a.kzt, r.kd, r.ke, exposicion)
    r.q_extra = ("qp", qp)
    r.filas += [
        FilaOE("SPRFV", "Parapeto a barlovento, pp = qp·(GCpn)", pv.GCPN_PARAPETO_BARLOVENTO,
               pv.calcular_presion_parapeto_sprfv(qp, pv.GCPN_PARAPETO_BARLOVENTO), "N/m²", "Ec. 2.4-4, Art. 2.4.5"),
        FilaOE("SPRFV", "Parapeto a sotavento, pp = qp·(GCpn)", pv.GCPN_PARAPETO_SOTAVENTO,
               pv.calcular_presion_parapeto_sprfv(qp, pv.GCPN_PARAPETO_SOTAVENTO), "N/m²", "Ec. 2.4-4, Art. 2.4.5"),
    ]
    zp, zc = ZONAS_PARED[a.zona_pared], ZONAS_CUBIERTA[a.zona_cubierta]
    pared = gcp_pared(zp, a.area, a.theta)
    techo = _gcp_cubierta(a.forma, a.theta, zc, a.area, False)
    gcpi = obtener_gcpi(clasificacion)
    for caso, sot, etiqueta in ((p4.CasoCargaParapeto.A_PARAPETO_A_BARLOVENTO, techo.negativo, f"cubierta zona {zc.value}"),
                                (p4.CasoCargaParapeto.B_PARAPETO_A_SOTAVENTO, pared.negativo, f"pared zona {zp.value}")):
        for nombre, gi in (("+GCpi", gcpi.positivo), ("−GCpi", gcpi.negativo)):
            pr = p4.calcular_presion_parapeto(qp, pared.positivo, sot, gi)
            r.filas += [
                FilaOE("C&R", f"Caso {caso.value.upper()}, cara a barlovento (pared zona {zp.value}), {nombre}",
                       pared.positivo, pr.barlovento, "N/m²", "Ec. 5.6-1, Art. 5.6"),
                FilaOE("C&R", f"Caso {caso.value.upper()}, cara a sotavento ({etiqueta}), {nombre}", sot, pr.sotavento,
                       "N/m²", "Ec. 5.6-1, Art. 5.6"),
            ]
    r.avisos.append("GCpi del parapeto = el de la «clasificación de cerramiento» indicada (Tabla 1.11-1): usar la del "
                    "propio parapeto, no necesariamente la del edificio.")


# ----------------------------------------------------------------------------- voladizo
def _voladizo(r: ResultadoOE, exposicion, clasificacion) -> None:
    a = r.args
    if a.area <= 0 or a.normal_cumbrera <= 0:
        raise ErrorEntrada("El área efectiva y la dimensión paralela al viento deben ser positivas.")
    _requiere_cr_parte_1(a)
    # SPRFV, Art. 2.4.4: viento normal a la cumbrera, voladizo en el alero de barlovento.
    if a.theta >= 10.0:
        cp_sup = cp.cp_cubierta_normal_cumbrera_barlovento(a.theta, a.altura, a.normal_cumbrera).succion
    else:
        cp_sup = cp.cp_cubierta_zona_baja_pendiente(a.altura, a.normal_cumbrera, 0.0).succion
    r.filas.append(FilaOE("SPRFV", f"Voladizo a barlovento, p = qh·G·(Cp sup {cp_sup:+.2f} − 0,8)", cp_sup,
                          pv.calcular_presion_voladizo_sprfv(r.qh, r.g, cp_sup), "N/m²",
                          "Art. 2.4.4 (Cp inferior +0,8; combinación por analogía con el Art. 5.7)"))
    zp, zc = ZONAS_PARED[a.zona_pared], ZONAS_CUBIERTA[a.zona_cubierta]
    techo = _gcp_cubierta(a.forma, a.theta, zc, a.area, False)
    pared = gcp_pared(zp, a.area, a.theta)
    total = p4.calcular_gcp_voladizo(techo.negativo, pared.positivo)
    gcpi = 0.0
    r.filas.append(FilaOE("C&R", f"Voladizo: (GCp) = cubierta zona {zc.value} {techo.negativo:+.2f} − pared zona "
                                 f"{zp.value} {pared.positivo:+.2f}", total,
                          p4.calcular_presion_voladizo(r.qh, total, gcpi), "N/m²", "Ec. 5.7-1, Art. 5.7"))
    r.avisos.append("C&R: GCpi = 0 (el voladizo no encierra un volumen interno, Art. 5.7).")
    r.avisos.append("SPRFV: el artículo 2.4.4 no da la fórmula de combinación; se resta Cp inferior por analogía con el "
                    "ejemplo resuelto del Art. 5.7 (verificar). Se supone viento normal a la cumbrera sobre el alero de barlovento.")


# ----------------------------------------------------------------------------- alero
def _alero(r: ResultadoOE, exposicion, clasificacion) -> None:
    a = r.args
    if a.area <= 0 or not (0.0 < a.hc_he <= 1.0):
        raise ErrorEntrada("El área efectiva debe ser positiva y hc/he debe estar en (0; 1].")
    alto = a.altura > H_MAX_M
    por_sup = al.gcp_alero_adosado_por_superficie_h_mayor_20 if alto else al.gcp_alero_adosado_por_superficie_h20
    neto = al.gcp_alero_adosado_neto_h_mayor_20 if alto else al.gcp_alero_adosado_neto_h20
    ref = "Figs. 5.9-2A/B (h > 20 m)" if alto else "Figs. 5.9-1A/B (h ≤ 20 m)"
    for sup in al.SuperficieAlero:
        c = por_sup(sup, a.area)
        p = al.calcular_presion_alero_adosado(r.qh, c)
        r.filas.append(FilaOE("C&R", f"Superficie {sup.value}, (GCp) negativo", c.negativo, p.negativo, "N/m²",
                              f"Ec. 5.9-1, {ref} (fijaciones de cada superficie)"))
        r.filas.append(FilaOE("C&R", f"Superficie {sup.value}, (GCp) positivo", c.positivo, p.positivo, "N/m²",
                              f"Ec. 5.9-1, {ref}"))
    c = neto(a.hc_he, a.area)
    p = al.calcular_presion_alero_adosado(r.qh, c)
    r.filas += [FilaOE("C&R", f"Neto, hc/he = {a.hc_he:g}: (GCpn) negativo", c.negativo, p.negativo, "N/m²",
                       f"Ec. 5.9-1, {ref} (estructura del alero)"),
                FilaOE("C&R", f"Neto, hc/he = {a.hc_he:g}: (GCpn) positivo", c.positivo, p.positivo, "N/m²",
                       f"Ec. 5.9-1, {ref}")]
    if H_MAX_M < a.altura < 30.0:
        i = al.gcp_alero_adosado_neto_interpolado(a.altura, a.hc_he, a.area)
        pi = al.calcular_presion_alero_adosado(r.qh, i)
        r.avisos.append(f"Entre 20 m y 30 m el Art. 5.9 (excepciones 1 y 2) permite interpolar en h: el neto daría (GCpn) = "
                        f"{i.negativo:+.2f} / {i.positivo:+.2f}, es decir {pi.negativo:+.0f} / {pi.positivo:+.0f} N/m². "
                        "La tabla no lo aplica: usa la figura de h > 20 m.")
    r.avisos.append("p = qh·(GCp) sin GCpi: el (GCp) ya es neto. qh es el del edificio, no el del alero.")


# ----------------------------------------------------------------------------- reporte
_ANCHO = 100


def _linea(f: FilaOE) -> str:
    coef = f"{f.coef:+.2f}" if f.coef is not None else "—"
    valor = f"{f.valor:+.0f} {f.unidad}" if f.unidad != "kN" else f"{f.valor:.2f} kN"
    return f"  {f.concepto:<72} {coef:>6} {valor:>13}   {f.ref}"


def generar_reporte_oe(args: argparse.Namespace) -> str:
    r = calcular_resultados_oe(args)
    a = r.args
    L = ["═" * _ANCHO, f"MEMORIA DE CÁLCULO — {MODOS[a.modo].upper()}", "═" * _ANCHO, "", "1. Datos",
         f"  Edificio: h = {a.altura:g} m, θ = {a.theta:g}°;  V = {a.v:g} m/s, exposición {a.exposicion}, "
         f"Kzt = {a.kzt:g}, altitud {a.altitud:g} m", "", "2. Coeficientes generales",
         f"  Kd = {r.kd:g}   Ke = {r.ke:.3f}   G = {r.g:g}   qh = {r.qh:.1f} N/m² (a h = {a.altura:g} m)"]
    if r.q_extra:
        L.append(f"  {r.q_extra[0]} = {r.q_extra[1]:.1f} N/m² (a h + altura del parapeto)")
    n = 2
    for seccion in ("SPRFV", "C&R", "Control"):
        filas = [f for f in r.filas if f.seccion == seccion]
        if filas:
            n += 1
            L += ["", f"{n}. {seccion}", "  " + "─" * (_ANCHO - 2)] + [_linea(f) for f in filas]
    L += ["", f"{n + 1}. Observaciones"] + [f"  · {x}" for x in r.avisos]
    L += ["  · La zona donde cae el elemento la declara el usuario; no se deriva de la planta.",
          "  · Valores sin verificación técnica externa (ver ESTADO_PROYECTO.md, sección 8)."]
    return "\n".join(L)
