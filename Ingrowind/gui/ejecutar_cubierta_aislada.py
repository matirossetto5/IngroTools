#!/usr/bin/env python3
"""Runner de CUBIERTA AISLADA (edificio abierto) de vertiente única, a dos aguas o a dos aguas con
diedro negativo, CIRSOC 102-25. Orquesta ``viento102.cubierta_aislada`` (sin UI; lo usa Qt):

- SPRFV (Cap. 2, Art. 2.4.3, Ec. 2.4-3, Figs. 2.4-4/5/6/7):  p = qh · G · CN, casos de carga A y B,
  con CNW/CNL para viento normal a la cumbrera/generatriz y un CN por franja de distancia
  (x ≤ h, h < x ≤ 2h, x > 2h) para viento paralelo.
- C&R (Cap. 5, Art. 5.5, Ec. 5.5-1, Figs. 5.5-1/2/3):  p = qh · G · CN por zona (1, 2, 3) y banda de
  área efectiva (≤ a², a²–4a², > 4a²; se selecciona, no se interpola).

Aplicabilidad (Art. 5.5.1 / 2.4.3): 0,25 ≤ h/L ≤ 1,0 y θ ≤ 45°. Convención adoptada: L = dimensión
horizontal NORMAL a la cumbrera/generatriz (la que recorre el viento normal); B = dimensión
paralela a ella; h = altura media de la cubierta. Fuera de alcance (Art. 2.4.3.1): carga horizontal
de cenefas/parapetos y fuerza de fricción (Tabla 2.4-1), para θ ≤ 5°.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from gui.ejecutar_edificio_sprfv import ErrorEntrada
from viento102.cubierta_aislada import coeficientes_presion_ca as ca
from viento102.cubierta_aislada import coeficientes_presion_sprfv_ca as sp
from viento102.cubierta_aislada.ensamblado_ca import es_aplicable
from viento102.cubierta_aislada.zonificacion_ca import calcular_a_cubierta_aislada
from viento102.edificio_sprfv.altitud import calcular_ke
from viento102.edificio_sprfv.direccionalidad import obtener_kd_edificio
from viento102.edificio_sprfv.factor_rafaga import calcular_g_rigido
from viento102.edificio_sprfv.presion_dinamica import calcular_kz, calcular_qh
from viento102.edificio_sprfv.tipos import CategoriaExposicion

FORMAS = {
    "vertiente_unica": "Vertiente única",
    "dos_aguas": "Dos aguas",
    "dos_aguas_diedro_negativo": "Dos aguas, diedro negativo",
}
_FIG_SPRFV = {"vertiente_unica": "Fig. 2.4-4", "dos_aguas": "Fig. 2.4-5",
              "dos_aguas_diedro_negativo": "Fig. 2.4-6"}
_FIG_CR = {"vertiente_unica": "Fig. 5.5-1", "dos_aguas": "Fig. 5.5-2",
           "dos_aguas_diedro_negativo": "Fig. 5.5-3"}


@dataclass(frozen=True)
class FilaSPRFV:
    direccion: str            # «γ = 0°», «γ = 90°/270° (paralelo)», …
    caso: str                 # «A» / «B»
    componente: str           # «CNW», «CNL» o «CN» (paralelo)
    detalle: str              # «mitad de barlovento», «x ≤ h»…
    cn: float
    p_n_m2: float


@dataclass(frozen=True)
class FilaCR:
    zona: str
    banda: str                # «A ≤ a²», «a² < A ≤ 4a²», «A > 4a²»
    area_m2: float
    cn_pos: float
    cn_neg: float
    p_pos_n_m2: float
    p_neg_n_m2: float


@dataclass(frozen=True)
class ResultadoCubiertaAislada:
    args: object
    exposicion: CategoriaExposicion
    kd: float
    ke: float
    kh: float
    qh: float
    g: float
    a: float
    h_l: float
    fuente_sprfv: str
    fuente_cr: str
    sprfv: tuple[FilaSPRFV, ...] = field(default_factory=tuple)
    cr: tuple[FilaCR, ...] = field(default_factory=tuple)
    avisos: tuple[str, ...] = field(default_factory=tuple)


def parsear_areas(texto: str) -> list[float]:
    areas: list[float] = []
    for token in texto.replace(";", " ").replace(",", " ").split():
        try:
            valor = float(token)
        except ValueError:
            raise ErrorEntrada(f"«Áreas efectivas»: {token!r} no es un número válido.") from None
        if valor <= 0:
            raise ErrorEntrada("«Áreas efectivas»: deben ser mayores que cero.")
        areas.append(valor)
    if not areas:
        raise ErrorEntrada("Indicá al menos un área efectiva de viento [m²].")
    return sorted(set(areas))


def _banda_texto(area: float, a: float) -> str:
    if area <= a * a:
        return "A ≤ a²"
    return "a² < A ≤ 4a²" if area <= 4 * a * a else "A > 4a²"


def calcular_cubierta_aislada(args) -> ResultadoCubiertaAislada:
    """``args``: L, B, h, theta, forma, bloqueo (bool), v, exposicion, kzt, altitud, g (None=0,85),
    areas (m²). ``ErrorEntrada`` ante datos inválidos o fuera del alcance del Art. 5.5.1."""
    if args.forma not in FORMAS:
        raise ErrorEntrada(f"Forma de cubierta inválida: {args.forma!r}")
    if min(args.L, args.B, args.h) <= 0:
        raise ErrorEntrada("L, B y h deben ser mayores que cero.")
    if not 0.0 <= args.theta <= 45.0:
        raise ErrorEntrada(f"θ = {args.theta:g}° fuera del rango 0°–45° (Art. 5.5.1).")
    if not es_aplicable(args.h, args.L, args.theta):
        raise ErrorEntrada(
            f"h/L = {args.h / args.L:.2f} está fuera de 0,25 – 1,0 (Art. 5.5.1 / 2.4.3): el "
            "procedimiento no aplica; consultar ensayo en túnel de viento u otro método.")
    try:
        exposicion = CategoriaExposicion(args.exposicion)
    except ValueError:
        raise ErrorEntrada(f"Categoría de exposición inválida: {args.exposicion!r}") from None
    if args.g is not None and args.g <= 0:
        raise ErrorEntrada("El factor de ráfaga G debe ser mayor que cero.")
    areas = tuple(args.areas)
    if not areas or any(x <= 0 for x in areas):
        raise ErrorEntrada("Indicá áreas efectivas mayores que cero.")

    kd, ke = obtener_kd_edificio(), calcular_ke(args.altitud)
    try:
        kh = calcular_kz(args.h, exposicion)
        qh = calcular_qh(args.h, args.v, args.kzt, kd, ke, exposicion)
        a = calcular_a_cubierta_aislada(min(args.L, args.B), args.h)
    except ValueError as exc:
        raise ErrorEntrada(f"Error: {exc}") from exc
    g = args.g if args.g is not None else calcular_g_rigido()
    bl = bool(args.bloqueo)

    # --- SPRFV (Art. 2.4.3) ---
    def p(cn: float) -> float:
        return sp.presion_de_cn(qh, g, cn)

    sprfv: list[FilaSPRFV] = []

    def normal(etiqueta: str, casos: sp.CasosCargaSPRFV) -> None:
        for caso, par in (("A", casos.caso_a), ("B", casos.caso_b)):
            sprfv.append(FilaSPRFV(etiqueta, caso, "CNW", "mitad de barlovento", par.cnw, p(par.cnw)))
            sprfv.append(FilaSPRFV(etiqueta, caso, "CNL", "mitad de sotavento", par.cnl, p(par.cnl)))

    if args.forma == "vertiente_unica":
        normal("γ = 0°", sp.cn_vertiente_unica(args.theta, sp.DireccionGamma.GAMMA_0, bl))
        normal("γ = 180°", sp.cn_vertiente_unica(args.theta, sp.DireccionGamma.GAMMA_180, bl))
    elif args.forma == "dos_aguas":
        normal("γ = 0° / 180°", sp.cn_dos_aguas(args.theta, bl))
    else:
        normal("γ = 0° / 180°", sp.cn_dos_aguas_diedro_negativo(args.theta, bl))
    # Viento paralelo (Fig. 2.4-7): franjas de distancia desde el borde de barlovento, a lo largo de B.
    bandas = [b for b, i0 in ((sp.BandaDistanciaParalelo.X_MENOR_IGUAL_H, 0),
                              (sp.BandaDistanciaParalelo.H_A_2H, 1),
                              (sp.BandaDistanciaParalelo.MAYOR_2H, 2)) if i0 * args.h < args.B]
    for caso in ("A", "B"):
        for banda in bandas:
            par = sp.cn_paralelo_generatriz(banda, bl)
            cn = par.caso_a if caso == "A" else par.caso_b
            sprfv.append(FilaSPRFV("γ = 90° / 270° (paralelo)", caso, "CN", banda.value, cn, p(cn)))

    # --- C&R (Art. 5.5) ---
    cn_fun = {"vertiente_unica": ca.cn_vertiente_unica, "dos_aguas": ca.cn_dos_aguas,
              "dos_aguas_diedro_negativo": ca.cn_dos_aguas_diedro_negativo}[args.forma]
    cr: list[FilaCR] = []
    for zona in (ca.ZonaCubiertaAislada.ZONA_1, ca.ZonaCubiertaAislada.ZONA_2,
                 ca.ZonaCubiertaAislada.ZONA_3):
        for area in areas:
            try:
                cn = cn_fun(args.theta, area, a, zona, bl)
            except ValueError as exc:
                raise ErrorEntrada(f"Zona {zona.value}, A = {area:g} m²: {exc}") from exc
            cr.append(FilaCR(zona.value, _banda_texto(area, a), area, cn.positivo, cn.negativo,
                             qh * g * cn.positivo, qh * g * cn.negativo))

    avisos: list[str] = []
    if args.theta <= 5.0:
        avisos.append("θ ≤ 5°: el Art. 2.4.3.1 exige además la carga horizontal de cenefas/parapetos y "
                      "la fuerza de fricción (Tabla 2.4-1); no están incluidas en este cálculo.")
    if 0.0 < args.theta < 7.5 and args.forma != "vertiente_unica":
        avisos.append("θ < 7,5°: se usan los coeficientes de 0° de la Fig. 2.4-4 (Nota 3).")
    return ResultadoCubiertaAislada(
        args=args, exposicion=exposicion, kd=kd, ke=ke, kh=kh, qh=qh, g=g, a=a,
        h_l=args.h / args.L, fuente_sprfv=_FIG_SPRFV[args.forma] + " y Fig. 2.4-7",
        fuente_cr=_FIG_CR[args.forma], sprfv=tuple(sprfv), cr=tuple(cr), avisos=tuple(avisos))


_ANCHO = 82


def generar_reporte_cubierta_aislada(r: ResultadoCubiertaAislada) -> str:
    a = r.args
    L = ["═" * _ANCHO,
         "MEMORIA DE CÁLCULO — CUBIERTA AISLADA (CIRSOC 102-25, Art. 2.4.3 y Art. 5.5)",
         "═" * _ANCHO, "", "1. Datos de entrada", "─" * _ANCHO,
         f"  Forma: {FORMAS[a.forma]}{' (con bloqueo)' if a.bloqueo else ' (sin bloqueo)'};  "
         f"θ = {a.theta:g}°;  h = {a.h:g} m;  L = {a.L:g} m (normal a la cumbrera);  "
         f"B = {a.B:g} m (paralela)",
         f"  V = {a.v:g} m/s;  exposición {r.exposicion.value};  Kzt = {a.kzt:g};  "
         f"altitud = {a.altitud:g} m",
         "", "2. Parámetros generales", "─" * _ANCHO,
         f"  Kd = {r.kd:.3f}   Ke = {r.ke:.4f}   Kh = {r.kh:.4f}   [Arts. 1.6, 1.12, 1.13]",
         f"  qh = 0,613 · Kh · Kzt · Kd · Ke · V² = {r.qh:.1f} N/m²   [Art. 1.13.2, Ec. 1.13-1]",
         f"  G = {r.g:.3f}   [Art. 1.9.1]" + ("" if a.g is None else "  (forzado por el usuario)"),
         f"  h/L = {r.h_l:.2f}  (válido 0,25 – 1,0)   [Art. 5.5.1];  a = {r.a:.2f} m   [Figs. 5.5-1/2/3]",
         "", f"3. SPRFV — p = qh · G · CN   [Art. 2.4.3, Ec. 2.4-3; {r.fuente_sprfv}]", "─" * _ANCHO,
         "  Se verifican todos los casos de carga mostrados (A y B)."]
    actual = None
    for f in r.sprfv:
        clave = (f.direccion, f.caso)
        if clave != actual:
            actual = clave
            L.append(f"  · {f.direccion} — Caso {f.caso}")
        L.append(f"      {f.componente:<4} ({f.detalle}):  CN = {f.cn:+.2f}   p = {f.p_n_m2:+.0f} N/m²")
    L += ["", f"4. C&R — p = qh · G · CN   [Art. 5.5.2, Ec. 5.5-1; {r.fuente_cr}]", "─" * _ANCHO,
          "  CN ya es neto (ambas superficies): no se resta presión interna. El área efectiva",
          "  solo selecciona la banda (≤ a², a²–4a², > 4a²); no se interpola.", ""]
    actual = None
    for f in r.cr:
        if f.zona != actual:
            actual = f.zona
            L += [f"  · Zona {f.zona}", "      A [m²]  banda          CN(+)   CN(−)   p(+) [N/m²]  p(−) [N/m²]"]
        L.append(f"      {f.area_m2:6.2f}  {f.banda:<13} {f.cn_pos:+6.2f}  {f.cn_neg:+6.2f}"
                 f"   {f.p_pos_n_m2:11.0f}  {f.p_neg_n_m2:11.0f}")
    if r.avisos:
        L += ["", "  Avisos:"] + [f"  ! {x}" for x in r.avisos]
    L += ["", "5. Alcance y limitaciones", "─" * _ANCHO,
          "  · Cubierta aislada (edificio abierto) con 0,25 ≤ h/L ≤ 1,0 y θ ≤ 45°.",
          "  · No incluye el Art. 2.4.3.1 (cenefas/parapetos y fricción para θ ≤ 5°).",
          "  · Convención L (normal a la cumbrera) y B (paralela) según Arts. 5.5.1 y 2.4.3; la",
          "    orientación de γ y el significado de «con/sin bloqueo» deben leerse en las figuras.",
          "  · Kd = 0,85: el núcleo usa el mismo valor que para edificios; verificar en Tabla 1.6-1.", ""]
    return "\n".join(L)
