#!/usr/bin/env python3
"""Runner de CARTELES LIBRES LLENOS y paredes libres llenas (SPRFV), CIRSOC 102-25, Art. 4.4.1.

Pipeline puro, sin UI: F = qh·G·Cf·As (Ec. 4.4-1) con el Cf de la Fig. 4.4-1.
  · Casos A y B (siempre): una resultante sobre el área total, centrada (A) o excéntrica
    e = 0,2·B hacia barlovento (B).
  · Caso C (obligatorio además de A/B si B/s ≥ 2): una fuerza por franja de ancho s desde el
    borde de barlovento.
Reducciones que se aplican si el usuario las pide (Nota 1: porosidad; Nota 2: dos caras cerradas; celdas «*»:
esquina de retorno) o que son obligatorias (Nota 3: Caso C con 0,8 < s/h ≤ 1).

Fuera de alcance (ver estado/06-bloque-cartel-1.md): carteles adosados a pared (Art. 4.4.2, se
resuelven con las paredes del Cap. 5 con GCpi = 0) y 10 < B/s < 13 en el Caso C (el reglamento no define ese tramo).
"""

from __future__ import annotations

import argparse
import math
from dataclasses import dataclass, field

from gui.ejecutar_edificio_sprfv import ErrorEntrada, validar_datos_viento
from viento102.cartel.coeficientes_fuerza_cartel import (
    RegionCasoC,
    cf_caso_ab,
    cf_caso_c_banda_alta,
    cf_caso_c_banda_baja,
    excentricidad_caso_b_dos_caras_cerradas,
    excentricidad_caso_b_estandar,
    factor_esquina_de_retorno,
    factor_reduccion_caras_cerradas,
    factor_reduccion_caso_c_s_h_mayor_08,
    factor_reduccion_porosidad,
    lleva_reduccion_por_esquina,
    requiere_caso_c,
)
from viento102.cartel.ensamblado_cartel import calcular_fuerza_cartel
from viento102.edificio_sprfv.altitud import calcular_ke
from viento102.edificio_sprfv.direccionalidad import obtener_kd_edificio
from viento102.edificio_sprfv.factor_rafaga import calcular_g_rigido
from viento102.edificio_sprfv.presion_dinamica import calcular_qh
from viento102.edificio_sprfv.tipos import CategoriaExposicion

POROSIDAD_MINIMA_SOLIDEZ = 0.70      # Nota 1: aberturas < 30% del área bruta siguen siendo «lleno»

# (región, límite inferior en múltiplos de s, límite superior en múltiplos de s | None = hasta B)
_BANDAS_BAJA = [
    (RegionCasoC.DE_0_A_S, 0, 1), (RegionCasoC.DE_S_A_2S, 1, 2),
    (RegionCasoC.DE_2S_A_3S, 2, 3), (RegionCasoC.DE_3S_A_10S, 3, 10),
]
_BANDAS_ALTA = [
    (RegionCasoC.DE_0_A_S, 0, 1), (RegionCasoC.DE_S_A_2S, 1, 2), (RegionCasoC.DE_2S_A_3S, 2, 3),
    (RegionCasoC.DE_3S_A_4S, 3, 4), (RegionCasoC.DE_4S_A_5S, 4, 5),
    (RegionCasoC.DE_5S_A_10S, 5, 10), (RegionCasoC.MAYOR_A_10S, 10, None),
]


@dataclass(frozen=True)
class FranjaCasoC:
    region: str
    x_desde_m: float
    x_hasta_m: float
    area_m2: float
    cf: float
    fuerza_n: float


@dataclass
class ResultadoCartel:
    args: argparse.Namespace
    exposicion: CategoriaExposicion
    kd: float
    ke: float
    qh: float
    g: float
    area_m2: float
    s_h: float
    b_s: float
    cf_tabla: float
    factor_porosidad: float
    factor_caras: float
    cf_diseno: float
    fuerza_ab_n: float
    excentricidad_m: float
    excentricidad_alternativa: bool
    caso_c: list[FranjaCasoC] = field(default_factory=list)
    caso_c_obligatorio: bool = False
    caso_c_nota: str = ""
    factor_nota_3: float = 1.0
    factor_esquina: float = 1.0
    altura_resultante_m: float = 0.0       # sobre el terreno (Nota 2)
    avisos: list[str] = field(default_factory=list)

    @property
    def momento_base_nm(self) -> float:
        """Momento de vuelco en el terreno de la fuerza de los Casos A y B."""
        return self.fuerza_ab_n * self.altura_resultante_m

    @property
    def momento_torsor_nm(self) -> float:
        """Momento torsor respecto del eje vertical central (Caso B)."""
        return self.fuerza_ab_n * self.excentricidad_m


def _bandas_caso_c(b_s: float, B: float, s: float, factor: float, factor_esquina: float, qh: float, g: float,
                   avisos: list[str]) -> list[FranjaCasoC]:
    baja = b_s <= 10.0
    tabla, f = (_BANDAS_BAJA, cf_caso_c_banda_baja) if baja else (_BANDAS_ALTA, cf_caso_c_banda_alta)
    franjas = []
    for region, lo, hi in tabla:
        x0 = lo * s
        if x0 >= B - 1e-9:
            continue
        x1 = B if hi is None else min(hi * s, B)
        try:
            cf = f(b_s, region)
        except ValueError:
            # La franja existe (el cartel llega a x0) pero B/s cae entre una columna sombreada y la siguiente
            # (p. ej. «2s-3s» con 2 < B/s < 3): no se puede interpolar contra una celda vacía. Se usa el Cf de
            # la primera columna tabulada donde la banda existe (B/s entero inmediato superior) para no dejar
            # ese tramo del cartel sin carga.
            b_s_ref = float(math.ceil(b_s))
            cf = f(b_s_ref, region)
            avisos.append(f"Caso C, franja {region.value}: B/s = {b_s:.2f} cae en una celda sombreada de la "
                          f"Fig. 4.4-1; se adopta el Cf de B/s = {b_s_ref:g} ({cf:.2f}) para el tramo "
                          f"{x0:.2f}–{x1:.2f} m.")
        cf *= factor * (factor_esquina if lleva_reduccion_por_esquina(b_s, region) else 1.0)
        area = (x1 - x0) * s
        franjas.append(FranjaCasoC(region.value, x0, x1, area, cf, calcular_fuerza_cartel(qh, g, cf, area)))
    return franjas


def calcular_resultados_cartel(args: argparse.Namespace) -> ResultadoCartel:
    """Levanta `ErrorEntrada` ante datos inválidos o fuera del alcance de la Fig. 4.4-1."""
    B, s, h = args.ancho, args.alto, args.altura
    if min(B, s, h) <= 0:
        raise ErrorEntrada("El ancho B, la dimensión vertical s y la altura h deben ser positivos.")
    if s > h + 1e-9:
        raise ErrorEntrada(
            f"s = {s:g} m es mayor que h = {h:g} m (s/h > 1): la Fig. 4.4-1 tabula s/h ≤ 1.",
            "h es la altura del borde superior del cartel sobre el terreno; no puede ser menor que su alto s.")
    try:
        exposicion = CategoriaExposicion(args.exposicion)
    except ValueError as exc:
        raise ErrorEntrada(f"Categoría de exposición inválida: {args.exposicion!r}") from exc

    s_h, b_s = s / h, B / s
    avisos: list[str] = validar_datos_viento(args)
    try:
        kd, ke = obtener_kd_edificio(), calcular_ke(args.altitud)
        g = args.g if args.g is not None else calcular_g_rigido()
        qh = calcular_qh(h, args.v, args.kzt, kd, ke, exposicion)
        cf_tabla = cf_caso_ab(s_h, b_s)
    except ValueError as exc:
        raise ErrorEntrada(f"Error: {exc}") from exc
    if b_s > 45.0:
        avisos.append("B/s > 45: la figura no tabula más allá; se usa el valor de B/s = 45 (sin extrapolar).")

    f_poro = 1.0
    if args.solidez is not None:
        if not (POROSIDAD_MINIMA_SOLIDEZ <= args.solidez <= 1.0):
            raise ErrorEntrada(
                "La solidez ε (área sólida / área bruta) debe estar entre 0,70 y 1,00.",
                "Con aberturas de 30% o más del área bruta el cartel ya no es «lleno» (Nota 1, Fig. 4.4-1).")
        f_poro = factor_reduccion_porosidad(args.solidez)

    f_caras, e_alt = 1.0, False
    e = excentricidad_caso_b_estandar(B)
    if args.espesor is not None:
        if args.espesor <= 0:
            raise ErrorEntrada("El espesor t del cartel de dos caras debe ser positivo.")
        r_min, r_max = args.espesor / min(B, s), args.espesor / max(B, s)
        if r_min <= 0.75:
            f_caras = factor_reduccion_caras_cerradas(r_min)
        else:
            avisos.append(f"Rmin = {r_min:.2f} > 0,75: no corresponde la reducción de la Nota 2 (dos caras cerradas).")
        if r_max <= 0.4:
            e, e_alt = excentricidad_caso_b_dos_caras_cerradas(B, r_max), True
        else:
            avisos.append(f"Rmax = {r_max:.2f} > 0,4: se mantiene la excentricidad estándar e = 0,2·B.")

    cf = cf_tabla * f_poro * f_caras
    area = B * s
    fuerza = calcular_fuerza_cartel(qh, g, cf, area)

    # Nota 2: con s/h = 1 (cartel o pared apoyados en el suelo) la resultante sube 0,05·h sobre el centro geométrico.
    z = h - s / 2 + (0.05 * h if s_h >= 1.0 - 1e-6 else 0.0)
    lr = getattr(args, "retorno", None)
    if lr is not None and lr <= 0:
        raise ErrorEntrada("La longitud Lr de la esquina de retorno debe ser positiva (vacío = sin esquina).")
    f_esquina = 1.0 if lr is None else factor_esquina_de_retorno(lr / s)
    if lr is not None:
        if f_esquina == 1.0:
            avisos.append(f"Lr/s = {lr / s:.2f} < 0,3: la tabla de la Fig. 4.4-1 no da reducción por esquina de retorno.")
        elif b_s < 5.0:
            avisos.append("La esquina de retorno solo reduce las celdas «*» del Caso C (B/s ≥ 5): no se aplica.")

    obligatorio = requiere_caso_c(b_s)
    caso_c, nota_c, f3 = [], "", 1.0
    if obligatorio:
        if 10.0 < b_s < 13.0:
            nota_c = ("Caso C no definido para 10 < B/s < 13 (bandas distintas a cada lado en la Fig. 4.4-1): "
                      "no se calcula. Verificarlo a mano o ajustar las dimensiones.")
        else:
            if 0.8 < s_h <= 1.0:
                f3 = factor_reduccion_caso_c_s_h_mayor_08(s_h)
            caso_c = _bandas_caso_c(b_s, B, s, f3 * f_poro, f_esquina, qh, g, avisos)
    return ResultadoCartel(args, exposicion, kd, ke, qh, g, area, s_h, b_s, cf_tabla, f_poro, f_caras, cf,
                           fuerza, e, e_alt, caso_c, obligatorio, nota_c, f3, f_esquina, z, avisos)


# ----------------------------------------------------------------------------- reporte
_ANCHO = 88


def generar_reporte_cartel(args: argparse.Namespace) -> str:
    r = calcular_resultados_cartel(args)
    a = r.args
    kn = lambda n: f"{n / 1000:.2f} kN"  # noqa: E731
    L = ["═" * _ANCHO, "MEMORIA DE CÁLCULO — CARTEL LIBRE LLENO (CIRSOC 102-25, Cap. 4, Art. 4.4.1)", "═" * _ANCHO, "",
         "1. Datos",
         f"  Ancho B = {a.ancho:g} m, alto s = {a.alto:g} m, altura del borde superior h = {a.altura:g} m  "
         f"→ s/h = {r.s_h:.2f}, B/s = {r.b_s:.2f}",
         f"  V = {a.v:g} m/s, exposición {a.exposicion}, Kzt = {a.kzt:g}, altitud {a.altitud:g} m",
         f"  Área As = B·s = {r.area_m2:.2f} m²", "",
         "2. Coeficientes generales",
         f"  Kd = {r.kd:g} [Tabla 1.6-1]    Ke = {r.ke:.3f} [Art. 1.12]    G = {r.g:g} [Art. 1.9]",
         f"  qh = {r.qh:.1f} N/m² (a h = {a.altura:g} m) [Art. 1.13.2]", "",
         "3. Casos A y B  —  F = qh·G·Cf·As  [Ec. 4.4-1, Fig. 4.4-1]",
         f"  Cf tabulado (interpolación bilineal en s/h y B/s) = {r.cf_tabla:.3f}"]
    if r.factor_porosidad != 1.0:
        L.append(f"  × factor por porosidad (Nota 1, ε = {a.solidez:g}) = {r.factor_porosidad:.3f}")
    if r.factor_caras != 1.0:
        L.append(f"  × factor por dos caras cerradas (Nota 2) = {r.factor_caras:.3f}")
    L += [f"  Cf de diseño = {r.cf_diseno:.3f}",
          f"  F = {r.qh:.1f} · {r.g:g} · {r.cf_diseno:.3f} · {r.area_m2:.2f} = {r.fuerza_ab_n:.0f} N  ({kn(r.fuerza_ab_n)})",
          "  · Caso A: resultante en el centro geométrico del cartel" + (
              f", desplazada 0,05·h hacia arriba por ser s/h = 1 (Nota 2): z = {r.altura_resultante_m:.2f} m."
              if r.s_h >= 1.0 - 1e-6 else f", a z = {r.altura_resultante_m:.2f} m del terreno."),
          f"  · Caso B: misma fuerza con excentricidad e = {r.excentricidad_m:.2f} m hacia barlovento "
          f"({'alternativa, Nota 2' if r.excentricidad_alternativa else '0,2·B'}).",
          f"  Momento de vuelco en el terreno: M = F·z = {r.momento_base_nm / 1000:.2f} kN·m",
          f"  Momento torsor del Caso B: T = F·e = {r.momento_torsor_nm / 1000:.2f} kN·m", ""]
    L.append("4. Caso C  —  fuerzas por franja desde el borde de barlovento")
    if not r.caso_c_obligatorio:
        L.append(f"  No aplica (B/s = {r.b_s:.2f} < 2).")
    elif r.caso_c_nota:
        L.append("  " + r.caso_c_nota)
    else:
        L.append("  Obligatorio además de A/B (B/s ≥ 2)."
                 + (f"  Cf × (1,8 − s/h) = × {r.factor_nota_3:.3f} (Nota 3)." if r.factor_nota_3 != 1.0 else ""))
        if r.factor_esquina != 1.0 and any(lleva_reduccion_por_esquina(r.b_s, RegionCasoC(f.region)) for f in r.caso_c):
            L.append(f"  Franja 0-s con esquina de retorno Lr = {a.retorno:g} m (Lr/s = {a.retorno / a.alto:.2f}): "
                     f"Cf × {r.factor_esquina:.3f} (celdas «*» de la Fig. 4.4-1).")
        L += [f"  {'Franja':<8} {'x [m]':>14} {'A [m²]':>9} {'Cf':>7} {'F [N]':>10} {'F [kN]':>9}",
              "  " + "─" * (_ANCHO - 2)]
        for f in r.caso_c:
            L.append(f"  {f.region:<8} {f.x_desde_m:>6.2f}–{f.x_hasta_m:<6.2f} {f.area_m2:>9.2f} {f.cf:>7.3f} "
                     f"{f.fuerza_n:>10.0f} {f.fuerza_n / 1000:>9.2f}")
        total = sum(f.fuerza_n for f in r.caso_c)
        L += ["  " + "─" * (_ANCHO - 2),
              f"  {'Total':<8} {'':>14} {sum(f.area_m2 for f in r.caso_c):>9.2f} {'':>7} {total:>10.0f} {total / 1000:>9.2f}",
              f"  Cada fuerza actúa en el centro de su franja, a z = {r.altura_resultante_m:.2f} m del terreno: "
              f"M = {total * r.altura_resultante_m / 1000:.2f} kN·m"]
    L += ["", "5. Observaciones"]
    L += [f"  · {x}" for x in r.avisos]
    L += ["  · Carteles adosados a una pared (Art. 4.4.2): se calculan como paredes del Cap. 5 con GCpi = 0.",
          "  · Valores sin verificación técnica externa (ver ESTADO_PROYECTO.md, sección 8)."]
    return "\n".join(L)
