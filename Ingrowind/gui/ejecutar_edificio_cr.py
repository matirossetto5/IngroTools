#!/usr/bin/env python3
"""Runner de Componentes y Revestimientos (C&R) de Edificio (CIRSOC 102-25, Cap. 5, Partes 1 y 2).

Pipeline puro, sin UI (la pestaña PySide6, los runners de paneles y de otras estructuras y los tests lo reusan).

  · Parte 1 (h ≤ 20 m): p = qh·[(GCp) − (GCpi)]  [Ec. 5.3-1] con el piso de 0,80 kN/m² del Art. 5.2.2.
    Paredes (Fig. 5.3-1) y cubiertas: plana / 2 aguas / 4 aguas (5.3-2A a G), escalonada (5.3-3), 2 aguas múltiple
    (5.3-4), vertiente única (5.3-5A/B), diente de sierra (5.3-6), cúpula (5.3-7) y abovedada (5.3-8); y la superficie
    inferior de edificios elevados (5.3-1A).
  · Parte 2 (h > 20 m): p = q·(GCp) − qi·(GCpi)  [Ec. 5.4-1], Fig. 5.4-1 para paredes y cubiertas con θ ≤ 7° y las
    figuras de 5.3-2 para 2 y 4 aguas con θ > 7°. q = qz (pared a barlovento, positivo) o qh; qi = qh o qz de la
    abertura (GCpi positivo en parcialmente cerrados/abiertos).
No se deriva la geometría de zonas: el usuario ubica cada elemento. Ver estado/01-bloque-2.md y 02-bloque-2b.md.
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass, field

from gui.ejecutar_edificio_sprfv import _NOMBRES_CLASIFICACION, ErrorEntrada, validar_datos_viento
from viento102.edificio_cr import coeficientes_presion_cr as c5
from viento102.edificio_cr import parte2_h_mayor_20m as p2
from viento102.edificio_cr.coeficientes_presion_cr import (
    CasosCpCR,
    ModuloDienteSierra,
    ZonaCubierta,
    ZonaCubiertaVertienteUnica,
    ZonaPared,
    gcp_cubierta_baja_pendiente,
    gcp_cubierta_cuatro_aguas_inclinada,
    gcp_cubierta_dos_aguas_inclinada,
    gcp_pared,
)
from viento102.edificio_cr.ensamblado_cr import PRESION_MINIMA_CR_N_M2, aplicar_presion_minima, calcular_presion_cr
from viento102.edificio_cr.zonificacion import (
    calcular_a,
    calcular_a_b,
    calcular_a_diente_sierra,
    calcular_a_dos_aguas_multiple,
)
from viento102.edificio_sprfv.altitud import calcular_ke
from viento102.edificio_sprfv.direccionalidad import obtener_kd_edificio
from viento102.edificio_sprfv.presion_dinamica import calcular_qh, calcular_qz
from viento102.edificio_sprfv.presion_interna import GCpi, obtener_gcpi
from viento102.edificio_sprfv.tipos import CategoriaExposicion, PlantaEdificio

H_MAXIMA_PARTE_1_M = 20.0
THETA_BAJA_PENDIENTE = 7.0
FORMAS_CUBIERTA = ("dos_aguas", "cuatro_aguas", "escalonada", "dos_aguas_multiple", "vertiente_unica",
                   "diente_sierra", "cupula", "abovedada")
FORMAS_PARTE_2 = ("dos_aguas", "cuatro_aguas")
AREAS_TABLA_M2 = (1.0, 2.0, 5.0, 10.0, 20.0, 50.0, 100.0)
HB_MINIMA_ELEVADO_M = 0.60


@dataclass(frozen=True)
class FilaCR:
    """Una zona evaluada para un área tributaria dada. Presiones en N/m²; `p_*` es el valor de la ecuación y `p_*_dis`
    el valor de diseño (con el piso del Art. 5.2.2 en la Parte 1; igual a `p_*` en la Parte 2, que no lo trae)."""

    elemento: str                 # "Pared" | "Cubierta" | "Inferior"
    zona: str
    area_m2: float
    gcp_positivo: float
    gcp_negativo: float
    p_positiva: float
    p_negativa: float
    p_positiva_dis: float
    p_negativa_dis: float
    articulo_ref: str
    q: float | None = None        # presión dinámica usada si no es qh (cúpula, pared a barlovento en la Parte 2)


@dataclass
class ResultadoCR:
    args: argparse.Namespace
    planta: PlantaEdificio
    exposicion: CategoriaExposicion
    kd: float
    ke: float
    qh: float
    gcpi: GCpi
    a: float
    figura_cubierta: str
    filas: list[FilaCR]
    tabla_areas: list[FilaCR]     # mismas zonas para AREAS_TABLA_M2 (vacía en la cúpula, que no depende del área)
    parte: int = 1
    q_extra: dict[str, float] = field(default_factory=dict)
    avisos: list[str] = field(default_factory=list)
    inferior: list[FilaCR] = field(default_factory=list)
    a_b: float | None = None
    norma: str = "2025"           # edición con la que se calculó; en «2005» rige ``importancia`` (Tabla 1) y ke = 1
    importancia: float | None = None


# ----------------------------------------------------------------------------- cubiertas
def _zonas_cubierta(theta: float, incluir_zona_1_prima: bool) -> list[ZonaCubierta]:
    if theta <= THETA_BAJA_PENDIENTE:
        zonas = [ZonaCubierta.ZONA_1, ZonaCubierta.ZONA_2, ZonaCubierta.ZONA_3]
        return ([ZonaCubierta.ZONA_1_PRIMA] if incluir_zona_1_prima else []) + zonas
    return [ZonaCubierta.ZONA_1, ZonaCubierta.ZONA_2, ZonaCubierta.ZONA_3]


def _figura_cubierta(forma: str, theta: float) -> str:
    if theta <= THETA_BAJA_PENDIENTE:
        return "Fig. 5.3-2A (cubierta plana / baja pendiente)"
    if forma == "dos_aguas":
        return ("Fig. 5.3-2B (7°<θ≤20°)" if theta <= 20 else
                "Fig. 5.3-2C (20°<θ≤27°)" if theta <= 27 else "Fig. 5.3-2D (27°<θ≤45°)")
    return ("Fig. 5.3-2E (7°<θ≤20°)" if theta <= 20 else
            "Fig. 5.3-2F (20°<θ≤27°)" if theta <= 27 else "Fig. 5.3-2F/2G (27°<θ≤45°, interpolada)")


def _gcp_cubierta(forma: str, theta: float, zona: ZonaCubierta, area: float, con_voladizo: bool) -> CasosCpCR:
    """(GCp) de las cubiertas planas / 2 aguas / 4 aguas. Lo usan también los runners de paneles y de otras estructuras."""
    if theta <= THETA_BAJA_PENDIENTE:
        return gcp_cubierta_baja_pendiente(zona, area, con_voladizo)
    if forma == "dos_aguas":
        return gcp_cubierta_dos_aguas_inclinada(theta, zona, area)
    return gcp_cubierta_cuatro_aguas_inclinada(theta, zona, area)


_ZONAS_VU = {"1": ZonaCubiertaVertienteUnica.ZONA_1, "2": ZonaCubiertaVertienteUnica.ZONA_2,
             "2'": ZonaCubiertaVertienteUnica.ZONA_2_PRIMA, "3": ZonaCubiertaVertienteUnica.ZONA_3,
             "3'": ZonaCubiertaVertienteUnica.ZONA_3_PRIMA}


def zonas_y_gcp_cubierta(a: argparse.Namespace, area: float) -> tuple[list[tuple[str, CasosCpCR]], str]:
    """[(rótulo de zona, GCp)] de la cubierta elegida para `area`, y la figura de origen."""
    forma, theta = a.forma, a.theta
    voladizo, prima = getattr(a, "voladizo", False), getattr(a, "zona_1_prima", False)
    if forma in ("dos_aguas", "cuatro_aguas"):
        return ([(f"Zona {z.value}", _gcp_cubierta(forma, theta, z, area, voladizo))
                 for z in _zonas_cubierta(theta, prima)], _figura_cubierta(forma, theta))
    if forma == "escalonada":
        if theta > THETA_BAJA_PENDIENTE:
            raise ErrorEntrada("La cubierta escalonada (Fig. 5.3-3) vale para θ ≤ 7°.")
        return ([(f"Zona {z.value}", c5.gcp_cubierta_escalonada(z, area, voladizo))
                 for z in _zonas_cubierta(theta, prima)],
                "Fig. 5.3-3 (valores de la Fig. 5.3-2A)")
    if forma == "dos_aguas_multiple":
        figura = "Fig. 5.3-4" + (" (θ ≤ 10°: valores de la Fig. 5.3-2A)" if theta <= 10 else
                                 " (10°<θ≤30°)" if theta <= 30 else " (30°<θ≤45°)")
        return ([(f"Zona {z.value}", c5.gcp_cubierta_dos_aguas_multiple(theta, z, area))
                 for z in _zonas_cubierta(10.5 if theta > 10 else theta, False)], figura)
    if forma == "vertiente_unica":
        if theta <= 3.0:
            return ([(f"Zona {z.value}", gcp_cubierta_baja_pendiente(z, area, False))
                     for z in _zonas_cubierta(theta, False)], "Fig. 5.3-5A, Nota 5 (θ ≤ 3°: valores de la Fig. 5.3-2A)")
        claves = ["1", "2", "2'", "3", "3'"] if theta <= 10.0 else ["1", "2", "3"]
        return ([(f"Zona {k}", c5.gcp_cubierta_vertiente_unica(theta, _ZONAS_VU[k], area)) for k in claves],
                "Fig. 5.3-5A (3°<θ≤10°)" if theta <= 10 else "Fig. 5.3-5B (10°<θ≤30°)")
    if forma == "diente_sierra":
        modulo = ModuloDienteSierra.A if getattr(a, "modulo_sierra", "A") == "A" else ModuloDienteSierra.B_C_D
        figura = "Fig. 5.3-6" + (" (θ ≤ 10°: valores de la Fig. 5.3-2A)" if theta <= 10 else
                                 f" (módulo {'A' if modulo is ModuloDienteSierra.A else 'B, C, D'})")
        return ([(f"Zona {z.value}", c5.gcp_cubierta_diente_sierra(theta, z, area, modulo))
                 for z in _zonas_cubierta(10.5 if theta > 10 else theta, False)], figura)
    if forma == "abovedada":
        r = a.r_flecha
        zonas = ([ZonaCubierta.ZONA_1, ZonaCubierta.ZONA_2, ZonaCubierta.ZONA_3] if r <= 0.1
                 else [ZonaCubierta.ZONA_1, ZonaCubierta.ZONA_2])
        return ([(f"Zona {z.value}", c5.gcp_cubierta_abovedada(r, z, area)) for z in zonas],
                "Fig. 5.3-8" + (" (r ≤ 0,1: valores de la Fig. 5.3-2A)" if r <= 0.1 else f" (r = {r:g})"))
    raise ErrorEntrada(f"Forma de cubierta inválida: {forma!r}")


# ----------------------------------------------------------------------------- filas
def _fila(elemento: str, zona: str, area: float, gcp: CasosCpCR, q: float, gcpi: GCpi, ref: str,
          q_marcado: bool = False) -> FilaCR:
    # Máxima presión positiva: GCp(+) con la presión interna de succión (−GCpi); máxima succión: GCp(−) con +GCpi.
    p_pos = calcular_presion_cr(q, gcp.positivo, gcpi.negativo)
    p_neg = calcular_presion_cr(q, gcp.negativo, gcpi.positivo)
    return FilaCR(elemento, zona, area, gcp.positivo, gcp.negativo, p_pos, p_neg,
                  aplicar_presion_minima(p_pos), aplicar_presion_minima(p_neg), ref, q if q_marcado else None)


def _evaluar_parte_1(area: float, a: argparse.Namespace, qh: float, gcpi: GCpi, q_cupula: float | None) -> list[FilaCR]:
    filas = [_fila("Pared", f"Zona {z.value}", area, gcp_pared(z, area, a.theta), qh, gcpi, "Fig. 5.3-1")
             for z in (ZonaPared.ZONA_4, ZonaPared.ZONA_5)]
    if a.forma == "cupula":
        c = c5.gcp_cubierta_cupula(a.theta)
        filas.append(_fila("Cubierta", f"Cúpula, θ = {a.theta:g}°", area, c, q_cupula, gcpi,
                           "Fig. 5.3-7 (con q a hD+f)", q_marcado=True))
        return filas
    zonas, figura = zonas_y_gcp_cubierta(a, area)
    filas += [_fila("Cubierta", z, area, c, qh, gcpi, figura) for z, c in zonas]
    return filas


def _evaluar_parte_2(area: float, a: argparse.Namespace, ctx: dict) -> list[FilaCR]:
    """Ec. 5.4-1 (`p2.calcular_presion_h_mayor_20`) con la combinación envolvente: positivo = GCp(+) con GCpi(−) y
    qi = qh; negativo = GCp(−) con GCpi(+) y qi = qz de la abertura (o qh)."""
    qh, qz_pared, qi_pos, gcpi = ctx["qh"], ctx["qz_pared"], ctx["qi_positivo"], ctx["gcpi"]

    def p(q_pos, q_neg, gcp):
        # Nota 4: GCp(+) con qz (pared a barlovento), GCp(−) con qh
        pp = p2.calcular_presion_h_mayor_20(p2.PresionesDinamicasH20(q=q_pos, qi_negativo=qh, qi_positivo=qi_pos),
                                            gcp, gcpi.positivo, gcpi.negativo).positivo
        pn = p2.calcular_presion_h_mayor_20(p2.PresionesDinamicasH20(q=q_neg, qi_negativo=qh, qi_positivo=qi_pos),
                                            gcp, gcpi.positivo, gcpi.negativo).negativo
        return pp, pn

    filas = []
    for z in (ZonaPared.ZONA_4, ZonaPared.ZONA_5):
        gcp = p2.gcp_pared_h_mayor_20(z, area)
        pp, pn = p(qz_pared, qh, gcp)                       # Nota 4: GCp(+) con qz, GCp(−) con qh
        filas.append(FilaCR("Pared", f"Zona {z.value}", area, gcp.positivo, gcp.negativo, pp, pn, pp, pn,
                            "Fig. 5.4-1, Ec. 5.4-1", qz_pared))
    if a.theta <= THETA_BAJA_PENDIENTE:
        zonas = [(f"Zona {z.value}", p2.gcp_cubierta_pared_h_mayor_20(
            p2.zona_techo_con_parapeto(z, getattr(a, "parapeto", 0.0) or 0.0, a.theta), area))
            for z in (ZonaCubierta.ZONA_1, ZonaCubierta.ZONA_2, ZonaCubierta.ZONA_3)]
        figura = "Fig. 5.4-1, Ec. 5.4-1"
    else:
        zonas, figura = zonas_y_gcp_cubierta(a, area)
        figura += ", Ec. 5.4-1"
    for nombre, gcp in zonas:
        pp, pn = p(qh, qh, gcp)
        filas.append(FilaCR("Cubierta", nombre, area, gcp.positivo, gcp.negativo, pp, pn, pp, pn, figura))
    return filas


def _inferior_elevado(a: argparse.Namespace, qh: float, gcpi: GCpi) -> tuple[list[FilaCR], float]:
    """Superficie horizontal inferior de un edificio elevado (Fig. 5.3-1A): Fig. 5.3-2A con h = hB, más la zona 4+."""
    if a.hb < HB_MINIMA_ELEVADO_M:
        raise ErrorEntrada(f"hB = {a.hb:g} m < {HB_MINIMA_ELEVADO_M:g} m: la Fig. 5.3-1A no aplica.")
    a_b = calcular_a_b(a.hb, a.ancho_pared)
    filas = []
    for z in (ZonaCubierta.ZONA_1_PRIMA, ZonaCubierta.ZONA_1, ZonaCubierta.ZONA_2, ZonaCubierta.ZONA_3):
        filas.append(_fila("Inferior", f"Zona {z.value}", a.area, c5.gcp_superficie_inferior_elevado(z, a.area), qh,
                           gcpi, "Fig. 5.3-1A / 5.3-2A (h = hB)"))
    positivo = c5.gcp_superficie_inferior_elevado_zona_4_mas(a.area, a.theta)
    filas.append(_fila("Inferior", "Zona 4+", a.area, CasosCpCR(positivo=positivo, negativo=0.0), qh, gcpi,
                       "Fig. 5.3-1A, Nota 8 de la Fig. 5.3-2A (curva positiva de la zona 4)"))
    return filas, a_b


# ----------------------------------------------------------------------------- cálculo
def calcular_resultados_cr(args: argparse.Namespace) -> ResultadoCR:
    """Corre el pipeline de C&R. Levanta `ErrorEntrada` ante datos inválidos o fuera de alcance."""
    a = args
    a.forma = getattr(a, "forma", "dos_aguas")
    try:
        planta = PlantaEdificio(a.cumbrera, a.normal_cumbrera, a.altura, a.theta if a.forma != "cupula" else 0.0)
    except ValueError as exc:
        raise ErrorEntrada(f"Error en la geometría de planta: {exc}") from exc
    if a.forma not in FORMAS_CUBIERTA:
        raise ErrorEntrada(f"Forma de cubierta inválida: {a.forma!r}")
    if a.area <= 0:
        raise ErrorEntrada("El área tributaria efectiva debe ser mayor que cero.")
    parte = 1 if planta.h <= H_MAXIMA_PARTE_1_M else 2
    if parte == 2 and a.forma not in FORMAS_PARTE_2:
        raise ErrorEntrada(f"Con h = {planta.h:g} m (Parte 2, Art. 5.4) solo están la cubierta a dos y a cuatro aguas.",
                           "Para las otras formas el Art. 5.4.2 remite a las figuras de la Parte 1; todavía sin interfaz.")
    if a.forma == "cupula":
        if not (0.0 <= a.theta <= 90.0):
            raise ErrorEntrada("En la cúpula θ (posición sobre el domo) debe estar entre 0° y 90°.")
        if getattr(a, "z_domo", None) is None or a.z_domo <= 0:
            raise ErrorEntrada("La cúpula necesita la altura total del domo hD+f para evaluar q (Fig. 5.3-7, Nota 1).")
    elif a.theta > 45.0 and a.forma != "vertiente_unica":
        raise ErrorEntrada("θ > 45° está fuera del rango de las Figs. 5.3-2B a 5.3-2G.")
    if a.forma == "vertiente_unica" and a.theta > 30.0:
        raise ErrorEntrada("La cubierta de vertiente única vale para θ ≤ 30° (Figs. 5.3-5A/5.3-5B).")
    if a.forma == "abovedada" and not (0.0 < getattr(a, "r_flecha", 0.0) <= 0.5):
        raise ErrorEntrada("En la cubierta abovedada r (flecha/luz) debe estar en (0; 0,5].")
    try:
        exposicion = CategoriaExposicion(a.exposicion)
        clasificacion = _NOMBRES_CLASIFICACION[a.clasificacion]
    except (ValueError, KeyError) as exc:
        raise ErrorEntrada(f"Exposición o clasificación de cerramiento inválida: {exc}") from exc
    avisos_viento = validar_datos_viento(a)
    try:
        kd, ke = obtener_kd_edificio(), calcular_ke(a.altitud)
        qh = calcular_qh(a.altura, a.v, a.kzt, kd, ke, exposicion)
        menor = min(a.cumbrera, a.normal_cumbrera)
        if parte == 2:
            a_borde = p2.calcular_a_h_mayor_20(menor)
        elif a.forma == "dos_aguas_multiple":
            a_borde = calcular_a_dos_aguas_multiple(getattr(a, "modulo_menor_dim", None) or menor, a.altura)
        elif a.forma == "diente_sierra":
            a_borde = calcular_a_diente_sierra(getattr(a, "modulo_menor_dim", None) or menor, a.altura)
        else:
            a_borde = calcular_a(planta)
    except ValueError as exc:
        raise ErrorEntrada(f"Error: {exc}") from exc

    gcpi = obtener_gcpi(clasificacion)
    r = ResultadoCR(a, planta, exposicion, kd, ke, qh, gcpi, a_borde, "", [], [], parte, avisos=avisos_viento)
    try:
        if parte == 1:
            q_cupula = None
            if a.forma == "cupula":
                q_cupula = calcular_qz(a.z_domo, a.v, a.kzt, kd, ke, exposicion)
                r.q_extra["q(hD+f)"] = q_cupula
            r.filas = _evaluar_parte_1(a.area, a, qh, gcpi, q_cupula)
            if a.forma != "cupula":
                r.tabla_areas = [f for area in AREAS_TABLA_M2 for f in _evaluar_parte_1(area, a, qh, gcpi, None)]
            r.figura_cubierta = ("Fig. 5.3-7 (cúpula)" if a.forma == "cupula" else zonas_y_gcp_cubierta(a, a.area)[1])
            if getattr(a, "hb", None) is not None:
                r.inferior, r.a_b = _inferior_elevado(a, qh, gcpi)
        else:
            z_pared = getattr(a, "z_punto", None) or a.altura
            qz_pared = calcular_qz(z_pared, a.v, a.kzt, kd, ke, exposicion)
            qi_pos, nota = qh, ("qi positivo = qh (conservador): no se indicó la altura de la abertura más alta."
                                if getattr(a, "altura_abertura", None) is None else "")
            if getattr(a, "altura_abertura", None) is not None:
                qi_pos = calcular_qz(a.altura_abertura, a.v, a.kzt, kd, ke, exposicion)
            ctx = {"qh": qh, "qz_pared": qz_pared, "qi_positivo": qi_pos, "gcpi": gcpi}
            r.q_extra.update({"qz(pared a barlovento)": qz_pared, "qi (GCpi +)": qi_pos})
            if nota and clasificacion.value in ("parcialmente_abierto", "parcialmente_cerrado"):
                r.avisos.append(nota)
            r.filas = _evaluar_parte_2(a.area, a, ctx)
            r.tabla_areas = [f for area in AREAS_TABLA_M2 for f in _evaluar_parte_2(area, a, ctx)]
            r.figura_cubierta = ("Fig. 5.4-1" if a.theta <= THETA_BAJA_PENDIENTE else zonas_y_gcp_cubierta(a, a.area)[1])
    except ValueError as exc:
        raise ErrorEntrada(f"Error: {exc}") from exc
    if parte == 2:
        r.avisos.append("Parte 2 (h > 20 m): sin presión mínima del Art. 5.2.2 en estas filas (verificar); GCp(+) de pared "
                        "con qz a la altura indicada, GCp(−) con qh.")
    if a.forma == "cupula":
        r.avisos.append("Cúpula: GCp sin dependencia del área; q evaluada a la altura total del domo hD+f (Nota 1).")
    return r


# ----------------------------------------------------------------------------- reporte
_ANCHO = 100


def _linea(f: FilaCR) -> str:
    return (f"  {f.elemento:<8} {f.zona:<18} {f.area_m2:>7.1f} {f.gcp_positivo:>+8.2f} {f.gcp_negativo:>+8.2f} "
            f"{f.p_positiva_dis:>+11.0f} {f.p_negativa_dis:>+11.0f}   {f.articulo_ref}")


_CABECERA = (f"  {'Elemento':<8} {'Zona':<18} {'A [m²]':>7} {'GCp (+)':>8} {'GCp (−)':>8} "
             f"{'p (+) N/m²':>11} {'p (−) N/m²':>11}   Fuente")


def generar_reporte_cr(args: argparse.Namespace) -> str:
    r = calcular_resultados_cr(args)
    t, a = r.planta, r.args
    forma = a.forma.replace("_", " ")
    piso = (f"Con el piso de {PRESION_MINIMA_CR_N_M2:.0f} N/m² (0,80 kN/m²) del Art. 5.2.2. " if r.parte == 1 else "")
    ecuacion = "p = qh·[(GCp) − (GCpi)]  [Ec. 5.3-1]" if r.parte == 1 else "p = q·(GCp) − qi·(GCpi)  [Ec. 5.4-1]"
    L = ["═" * _ANCHO, f"MEMORIA DE CÁLCULO — C&R de EDIFICIO (CIRSOC 102-25, Cap. 5, Parte {r.parte})", "═" * _ANCHO, "",
         "1. Datos",
         f"  Planta {t.dimension_cumbrera:g} × {t.dimension_normal_cumbrera:g} m, h = {t.h:g} m, "
         + (f"cúpula (θ = {a.theta:g}°)" if a.forma == "cupula" else f"θ = {a.theta:g}°, cubierta {forma}"),
         f"  V = {a.v:g} m/s, exposición {a.exposicion}, cerramiento {a.clasificacion.replace('_', ' ')}, "
         f"Kzt = {a.kzt:g}, altitud {a.altitud:g} m",
         f"  Área tributaria efectiva del elemento: {a.area:g} m²",
         "", "2. Coeficientes generales",
         f"  Kd = {r.kd:g} [Tabla 1.6-1]    Ke = {r.ke:.3f} [Art. 1.12]",
         f"  qh = {r.qh:.1f} N/m² (presión dinámica a h = {t.h:g} m) [Art. 1.13.2]"]
    L += [f"  {k} = {v:.1f} N/m²" for k, v in r.q_extra.items()]
    L += [f"  GCpi = +{r.gcpi.positivo:g} / {r.gcpi.negativo:g} [Tabla 1.11-1]",
          f"  Distancia de borde a = {r.a:.2f} m (ancho de zonas de esquina/borde) "
          + ("[Fig. 5.4-1, Notación]" if r.parte == 2 else "[Fig. 5.3-1, Notación]"),
          f"  Figura de cubierta: {r.figura_cubierta}", "",
          f"3. Presiones de diseño para el área indicada  —  {ecuacion}",
          f"  {piso}(+) = hacia la superficie, (−) = succión.", _CABECERA, "  " + "─" * (_ANCHO - 2)]
    L += [_linea(f) for f in r.filas]
    n = 3
    if r.inferior:
        n += 1
        L += ["", f"{n}. Superficie horizontal inferior de edificio elevado (hB = {a.hb:g} m)  [Fig. 5.3-1A]",
              f"  aB = {r.a_b:.2f} m (franja de presión positiva incrementada junto a paredes) [Art. 5.3.2.1]",
              _CABECERA, "  " + "─" * (_ANCHO - 2)] + [_linea(f) for f in r.inferior]
    if r.tabla_areas:
        n += 1
        L += ["", f"{n}. Sensibilidad al área tributaria  [GCp decrece con el área efectiva]", _CABECERA, "  " + "─" * (_ANCHO - 2)]
        previo = None
        for f in r.tabla_areas:
            if previo is not None and f.area_m2 != previo:
                L.append("")
            previo = f.area_m2
            L.append(_linea(f))
    L += ["", f"{n + 1}. Observaciones"] + [f"  · {x}" for x in r.avisos]
    L += ["  · Cada componente se diseña para la presión positiva y la negativa máximas (Nota 4, Figs. 5.3-1/5.3-2).",
          "  · No se deriva la geometría de zonas: ubicar cada elemento en la zona que le corresponda según las figuras.",
          "  · Valores sin verificación técnica externa (ver ESTADO_PROYECTO.md, sección 8)."]
    return "\n".join(L)
