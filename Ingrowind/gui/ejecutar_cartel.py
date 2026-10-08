#!/usr/bin/env python3
"""Runner de CARTELES libres llenos / paredes libres llenas (SPRFV), CIRSOC 102-25, Cap. 4,
Art. 4.4.1, Fig. 4.4-1, Ec. (4.4-1):  F = qh · G · Cf · As.

Orquesta ``viento102.cartel`` (sin UI; lo usa la interfaz Qt). Convención geométrica adoptada
(la habitual de la Fig. 4.4-1; el PDF del reglamento no está en el repo y no se re-verificó):
  B = ancho horizontal del cartel;  s = altura (dimensión vertical) del cartel;
  h = altura del borde SUPERIOR del cartel sobre el terreno (h >= s);  As = B·s;
  qh = presión dinámica evaluada a z = h (Art. 1.13.2).

Casos de carga: A (F en el centro del cartel) y B (F excéntrica: e = 0,2·B, o la alternativa de la
Nota 2 si el cartel es de dos caras cerradas) comparten Cf = f(s/h, B/s); Caso C (obligatorio
si B/s >= 2): una fuerza por franja de ancho s desde el borde de barlovento.

Reducciones aplicadas: Nota 1 (porosidad, aberturas < 30 %) a todos los casos; Nota 2 (dos caras
cerradas) solo a los casos A y B; Nota 3 (s/h > 0,8) al caso C. NO se aplica la reducción por
esquina de retorno (marca «*» del caso C). Art. 4.4.2 (cartel adosado a una pared) no es este
runner: remite a las paredes del Cap. 5 con GCpi = 0 (ver C&R de Edificio).
"""

from __future__ import annotations

from dataclasses import dataclass, field

from gui.ejecutar_edificio_sprfv import ErrorEntrada
from viento102.cartel.coeficientes_fuerza_cartel import (
    RegionCasoC,
    cf_caso_ab,
    cf_caso_c_banda_alta,
    cf_caso_c_banda_baja,
    excentricidad_caso_b_dos_caras_cerradas,
    excentricidad_caso_b_estandar,
    factor_reduccion_caras_cerradas,
    factor_reduccion_caso_c_s_h_mayor_08,
    factor_reduccion_porosidad,
    requiere_caso_c,
)
from viento102.cartel.ensamblado_cartel import calcular_fuerza_cartel
from viento102.edificio_sprfv.altitud import calcular_ke
from viento102.edificio_sprfv.direccionalidad import obtener_kd_edificio
from viento102.edificio_sprfv.factor_rafaga import calcular_g_rigido
from viento102.edificio_sprfv.presion_dinamica import calcular_kz, calcular_qh
from viento102.edificio_sprfv.tipos import CategoriaExposicion

EPSILON_MINIMO = 0.7
"""Nota 1: con aberturas < 30 % del área bruta el cartel sigue siendo «lleno»."""

# Bandas del caso C: (región, inicio/s, fin/s) -- fin None = hasta el final del cartel.
_BANDAS_BAJA = [(RegionCasoC.DE_0_A_S, 0, 1), (RegionCasoC.DE_S_A_2S, 1, 2),
                (RegionCasoC.DE_2S_A_3S, 2, 3), (RegionCasoC.DE_3S_A_10S, 3, 10)]
_BANDAS_ALTA = [(RegionCasoC.DE_0_A_S, 0, 1), (RegionCasoC.DE_S_A_2S, 1, 2),
                (RegionCasoC.DE_2S_A_3S, 2, 3), (RegionCasoC.DE_3S_A_4S, 3, 4),
                (RegionCasoC.DE_4S_A_5S, 4, 5), (RegionCasoC.DE_5S_A_10S, 5, 10),
                (RegionCasoC.MAYOR_A_10S, 10, None)]


@dataclass(frozen=True)
class FilaFuerza:
    caso: str                       # «A», «B», «C»
    region: str                     # «—» o «0 a s», «s a 2s»…
    cf: float | None                # None = el reglamento no da valor para esa banda / B/s
    area_m2: float
    fuerza_kn: float | None
    ubicacion: str
    x0_m: float | None = None       # extensión horizontal (desde barlovento), para el esquema
    x1_m: float | None = None
    nota: str = ""


@dataclass(frozen=True)
class ResultadoCartel:
    args: object
    exposicion: CategoriaExposicion
    kd: float
    ke: float
    kh: float
    qh: float
    g: float
    s_h: float
    b_s: float
    area_m2: float
    z_resultante_m: float
    factor_porosidad: float
    factor_caras_cerradas: float
    excentricidad_m: float
    caso_c_requerido: bool
    filas: tuple[FilaFuerza, ...] = field(default_factory=tuple)
    avisos: tuple[str, ...] = field(default_factory=tuple)


def _region_texto(region: RegionCasoC) -> str:
    return region.value.replace("-", " a ")


def calcular_cartel(args) -> ResultadoCartel:
    """``args``: ancho, altura_cartel, altura_superior, v, exposicion, kzt, altitud, g (None =
    0,85), epsilon (1 = lleno), caras_cerradas (bool), espesor (m, o None). ``ErrorEntrada``
    ante datos inválidos."""
    B, s, h = args.ancho, args.altura_cartel, args.altura_superior
    if B <= 0 or s <= 0 or h <= 0:
        raise ErrorEntrada("El ancho B, la altura del cartel s y la altura h deben ser mayores que cero.")
    if s > h:
        raise ErrorEntrada(
            f"La altura del cartel s = {s:g} m no puede superar la altura de su borde superior "
            f"h = {h:g} m (s/h ≤ 1, Fig. 4.4-1). Para una pared libre apoyada en el suelo, s = h.")
    if not (EPSILON_MINIMO <= args.epsilon <= 1.0):
        raise ErrorEntrada(
            f"La relación de solidez ε debe estar entre {EPSILON_MINIMO:g} y 1: con aberturas de "
            "30 % o más el cartel deja de ser «lleno» (Nota 1) y no lo cubre este cálculo.")
    try:
        exposicion = CategoriaExposicion(args.exposicion)
    except ValueError:
        raise ErrorEntrada(f"Categoría de exposición inválida: {args.exposicion!r}") from None
    if args.g is not None and args.g <= 0:
        raise ErrorEntrada("El factor de ráfaga G debe ser mayor que cero.")
    if args.caras_cerradas and not (args.espesor and args.espesor > 0):
        raise ErrorEntrada("Para un cartel de dos caras cerrado indicá el espesor t [m] (Nota 2).")

    kd, ke = obtener_kd_edificio(), calcular_ke(args.altitud)
    try:
        kh = calcular_kz(h, exposicion)
        qh = calcular_qh(h, args.v, args.kzt, kd, ke, exposicion)
    except ValueError as exc:
        raise ErrorEntrada(f"Error: {exc}") from exc
    g = args.g if args.g is not None else calcular_g_rigido()
    area, s_h, b_s = B * s, s / h, B / s
    avisos: list[str] = []

    f_por = factor_reduccion_porosidad(args.epsilon)
    f_cc, e_b = 1.0, excentricidad_caso_b_estandar(B)
    if args.caras_cerradas:
        r_min = args.espesor / min(B, s)
        r_max = args.espesor / max(B, s)
        if r_min <= 0.75:
            f_cc = factor_reduccion_caras_cerradas(r_min)
        else:
            avisos.append(f"Rmin = {r_min:.2f} > 0,75: no se aplica la reducción de la Nota 2.")
        if r_max <= 0.4:
            e_b = excentricidad_caso_b_dos_caras_cerradas(B, r_max)
        else:
            avisos.append(f"Rmax = {r_max:.2f} > 0,4: se mantiene e = 0,2·B (Nota 2).")

    z_res = h - s / 2
    filas: list[FilaFuerza] = []
    cf_ab = cf_caso_ab(s_h, b_s) * f_por * f_cc
    f_ab = calcular_fuerza_cartel(qh, g, cf_ab, area) / 1000.0
    filas.append(FilaFuerza("A", "—", cf_ab, area, f_ab, f"centro del cartel (z = {z_res:g} m)",
                            0.0, B))
    filas.append(FilaFuerza("B", "—", cf_ab, area, f_ab,
                            f"excéntrica e = {e_b:.2f} m hacia barlovento del centro (z = {z_res:g} m)",
                            0.0, B))

    caso_c = requiere_caso_c(b_s)
    if caso_c:
        if 10.0 < b_s < 13.0:
            avisos.append("Caso C: el reglamento no da valores para 10 < B/s < 13 (las tablas "
                          "tienen franjas distintas a cada lado). Resolver con criterio propio.")
        else:
            baja = b_s <= 10.0
            f_s_h = factor_reduccion_caso_c_s_h_mayor_08(s_h) if s_h > 0.8 else 1.0
            if s_h > 0.8:
                avisos.append(f"Caso C: s/h = {s_h:.2f} > 0,8 → Cf × (1,8 − s/h) = × {f_s_h:.3f} (Nota 3).")
            for region, i0, i1 in (_BANDAS_BAJA if baja else _BANDAS_ALTA):
                if i0 >= b_s:
                    continue
                fin = b_s if i1 is None else min(i1, b_s)
                x0, x1 = i0 * s, fin * s
                area_banda = (x1 - x0) * s
                try:
                    cf_tabla = (cf_caso_c_banda_baja if baja else cf_caso_c_banda_alta)(b_s, region)
                except ValueError:
                    filas.append(FilaFuerza(
                        "C", _region_texto(region), None, area_banda, None,
                        f"franja de {x0:g} a {x1:g} m desde barlovento", x0, x1,
                        "sin valor en la Fig. 4.4-1 para este B/s"))
                    continue
                cf = cf_tabla * f_s_h * f_por
                filas.append(FilaFuerza(
                    "C", _region_texto(region), cf, area_banda,
                    calcular_fuerza_cartel(qh, g, cf, area_banda) / 1000.0,
                    f"franja de {x0:g} a {x1:g} m desde barlovento (z = {z_res:g} m)", x0, x1))
    return ResultadoCartel(
        args=args, exposicion=exposicion, kd=kd, ke=ke, kh=kh, qh=qh, g=g, s_h=s_h, b_s=b_s,
        area_m2=area, z_resultante_m=z_res, factor_porosidad=f_por, factor_caras_cerradas=f_cc,
        excentricidad_m=e_b, caso_c_requerido=caso_c, filas=tuple(filas), avisos=tuple(avisos))


_ANCHO = 82


def generar_reporte_cartel(r: ResultadoCartel) -> str:
    a = r.args
    L = ["═" * _ANCHO, "MEMORIA DE CÁLCULO — CARTEL LIBRE LLENO (CIRSOC 102-25, Cap. 4, Art. 4.4.1)",
         "═" * _ANCHO, "", "1. Datos de entrada", "─" * _ANCHO,
         f"  B = {a.ancho:g} m (ancho);  s = {a.altura_cartel:g} m (altura del cartel);  "
         f"h = {a.altura_superior:g} m (borde superior sobre el terreno)",
         f"  V = {a.v:g} m/s;  exposición {r.exposicion.value};  Kzt = {a.kzt:g};  "
         f"altitud = {a.altitud:g} m;  ε = {a.epsilon:g}",
         "", "2. Parámetros generales", "─" * _ANCHO,
         f"  Kd = {r.kd:.3f}   Ke = {r.ke:.4f}   Kh = {r.kh:.4f}   [Arts. 1.6, 1.12, 1.13]",
         f"  qh = 0,613 · Kh · Kzt · Kd · Ke · V² = {r.qh:.1f} N/m²   [Art. 1.13.2, Ec. 1.13-1]  (z = h)",
         f"  G = {r.g:.3f}   [Art. 1.9.1]" + ("" if a.g is None else "  (forzado por el usuario)"),
         f"  s/h = {r.s_h:.3f};  B/s = {r.b_s:.3f};  As = B · s = {r.area_m2:.2f} m²   [Fig. 4.4-1]",
         "", "3. Fuerzas de viento de diseño  F = qh · G · Cf · As   [Art. 4.4.1, Ec. 4.4-1]",
         "─" * _ANCHO]
    if r.factor_porosidad != 1.0:
        L.append(f"  Nota 1 (porosidad): Cf × {r.factor_porosidad:.3f}  (ε = {a.epsilon:g})")
    if r.factor_caras_cerradas != 1.0:
        L.append(f"  Nota 2 (dos caras cerradas), casos A y B: Cf × {r.factor_caras_cerradas:.3f}")
    for f in r.filas:
        titulo = f"  · Caso {f.caso}" + ("" if f.region == "—" else f" — franja {f.region}")
        if f.cf is None:
            L.append(f"{titulo}:  sin valor   ({f.nota})")
            continue
        L.append(f"{titulo}:  Cf = {f.cf:.3f},  A = {f.area_m2:.2f} m²,  F = {f.fuerza_kn:.2f} kN")
        L.append(f"        aplicada: {f.ubicacion}")
    if r.avisos:
        L += ["", "  Avisos:"] + [f"  ! {x}" for x in r.avisos]
    L += ["", "4. Alcance y limitaciones", "─" * _ANCHO,
          "  · Cartel/pared libre llena. Carteles abiertos y entramados, torres: otras estructuras.",
          "  · Cartel adosado a una pared (Art. 4.4.2): usar C&R de pared del Cap. 5 con GCpi = 0.",
          "  · No se aplica la reducción por esquina de retorno (marca «*» del caso C).",
          "  · Convención B, s, h según Fig. 4.4-1 (habitual); verificar contra el reglamento.",
          "  · Kd = 0,85: el núcleo usa el mismo valor que para edificios; verificar en Tabla 1.6-1.", ""]
    return "\n".join(L)
