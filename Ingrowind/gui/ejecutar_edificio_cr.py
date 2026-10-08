#!/usr/bin/env python3
"""Runner de Componentes y Revestimientos (C&R) de Edificio, Parte 1 (h <= 20 m),
CIRSOC 102-25, Cap. 5: orquesta el núcleo ``viento102.edificio_cr`` igual que
``ejecutar_edificio_sprfv`` lo hace con el SPRFV (sin UI; lo usa la interfaz Qt).

Pipeline: qh (Art. 1.13) -> distancia ``a`` (Fig. 5.3-1) -> GCp por zona y área tributaria
(Figs. 5.3-1 y 5.3-2A..2G, 5.3-5A/B) -> GCpi (Tabla 1.11-1) -> p = qh·[(GCp) − (GCpi)]
(Ec. 5.3-1), con el piso de 0,80 kN/m² del Art. 5.2.2.

Alcance de este runner (lo demás tiene núcleo pero todavía no interfaz):
- h <= 20 m (Parte 1). Para h > 20 m rige la Parte 2 (Ec. 5.4-1): se rechaza con un aviso.
- Cubierta a dos aguas, a cuatro aguas o de vertiente única; para theta <= 7° (<= 3° en
  vertiente única) se usa la Fig. 5.3-2A, que incluye la cubierta plana.
- Cubiertas escalonada, 2 aguas múltiple, diente de sierra, cúpula y abovedada: sin interfaz.
- El área tributaria es dato del usuario (el núcleo no deriva áreas de la geometría).
"""

from __future__ import annotations

from dataclasses import dataclass

from gui.ejecutar_edificio_sprfv import ErrorEntrada
from viento102.edificio_cr.coeficientes_presion_cr import (
    CasosCpCR,
    ZonaCubierta,
    ZonaCubiertaVertienteUnica,
    ZonaPared,
    gcp_cubierta_baja_pendiente,
    gcp_cubierta_cuatro_aguas_inclinada,
    gcp_cubierta_dos_aguas_inclinada,
    gcp_cubierta_vertiente_unica,
    gcp_pared,
)
from viento102.edificio_cr.ensamblado_cr import (
    PRESION_MINIMA_CR_N_M2,
    aplicar_presion_minima,
    calcular_presion_cr,
)
from viento102.edificio_cr.zonificacion import calcular_a
from viento102.edificio_sprfv.altitud import calcular_ke
from viento102.edificio_sprfv.direccionalidad import obtener_kd_edificio
from viento102.edificio_sprfv.presion_dinamica import calcular_kz, calcular_qz
from viento102.edificio_sprfv.presion_interna import GCpi, obtener_gcpi
from viento102.edificio_sprfv.tipos import (
    CategoriaExposicion,
    ClasificacionCerramiento,
    PlantaEdificio,
)

H_MAXIMA_PARTE_1_M = 20.0
FORMAS_CUBIERTA = {
    "dos_aguas": "Dos aguas (o plana)",
    "cuatro_aguas": "Cuatro aguas",
    "vertiente_unica": "Vertiente única",
}
CLASIFICACIONES = {
    "abierto": ClasificacionCerramiento.ABIERTO,
    "parcialmente_abierto": ClasificacionCerramiento.PARCIALMENTE_ABIERTO,
    "parcialmente_cerrado": ClasificacionCerramiento.PARCIALMENTE_CERRADO,
    "cerrado": ClasificacionCerramiento.CERRADO,
}


@dataclass(frozen=True)
class FilaCR:
    """Un elemento (zona de pared o cubierta) a un área tributaria dada."""

    elemento: str                 # «Pared — zona 4», «Cubierta — zona 2», …
    area_m2: float
    gcp: CasosCpCR
    p_positiva_n_m2: float        # máxima presión hacia la superficie (con piso del Art. 5.2.2)
    p_negativa_n_m2: float        # máxima succión (con piso del Art. 5.2.2)
    fuente: str                   # figura de la que sale el GCp
    nota: str = ""


@dataclass(frozen=True)
class ResultadoCR:
    args: object
    planta: PlantaEdificio
    exposicion: CategoriaExposicion
    clasificacion: ClasificacionCerramiento
    kd: float
    ke: float
    kh: float
    qh: float
    a: float
    gcpi: GCpi
    areas_m2: tuple[float, ...]
    forma_texto: str
    fuente_cubierta: str
    filas: tuple[FilaCR, ...]


def parsear_areas(texto: str) -> list[float]:
    """«1, 5; 10 50» -> [1.0, 5.0, 10.0, 50.0]. Ignora vacíos; un token inválido o <= 0 es error."""
    areas: list[float] = []
    for token in texto.replace(";", " ").replace(",", " ").split():
        try:
            valor = float(token)
        except ValueError:
            raise ErrorEntrada(f"«Áreas tributarias»: {token!r} no es un número válido.") from None
        if valor <= 0:
            raise ErrorEntrada("«Áreas tributarias»: deben ser mayores que cero.")
        areas.append(valor)
    if not areas:
        raise ErrorEntrada("Indicá al menos un área tributaria efectiva [m²].")
    return sorted(set(areas))


def _zonas_y_funcion_cubierta(forma: str, theta: float, con_voladizo: bool):
    """Devuelve (fuente, [(rótulo, función(area)->CasosCpCR, nota)]) para la cubierta."""
    Z = ZonaCubierta
    if forma == "vertiente_unica":
        if theta > 30.0:
            raise ErrorEntrada(
                "Vertiente única: θ > 30° queda fuera de las Figs. 5.3-5A/5.3-5B (Art. 5.3.2).")
        if theta > 3.0:
            fuente = "Fig. 5.3-5A (3° < θ ≤ 10°)" if theta <= 10.0 else "Fig. 5.3-5B (10° < θ ≤ 30°)"
            zonas = [Z_.value for Z_ in ZonaCubiertaVertienteUnica
                     if theta <= 10.0 or not Z_.value.endswith("'")]
            return fuente, [
                (f"Cubierta — zona {nombre}",
                 (lambda area, n=nombre: gcp_cubierta_vertiente_unica(
                     theta, ZonaCubiertaVertienteUnica(n), area)), "")
                for nombre in zonas]
    elif theta > 45.0:
        raise ErrorEntrada("θ > 45°: fuera del rango de las Figs. 5.3-2B a 5.3-2G (Art. 5.3.2).")

    if theta <= (3.0 if forma == "vertiente_unica" else 7.0):
        fuente = "Fig. 5.3-2A" + (" (con voladizo, Nota 7)" if con_voladizo else "")
        notas = {Z.ZONA_1_PRIMA: "solo en edificios grandes (franja central del techo)"}
        return fuente, [
            (f"Cubierta — zona {z.value}",
             (lambda area, z=z: gcp_cubierta_baja_pendiente(z, area, con_voladizo)),
             notas.get(z, ""))
            for z in (Z.ZONA_1_PRIMA, Z.ZONA_1, Z.ZONA_2, Z.ZONA_3)]

    if forma == "dos_aguas":
        funcion, fuente = gcp_cubierta_dos_aguas_inclinada, (
            "Fig. 5.3-2B (7° < θ ≤ 20°)" if theta <= 20.0 else
            "Fig. 5.3-2C (20° < θ ≤ 27°)" if theta <= 27.0 else "Fig. 5.3-2D (27° < θ ≤ 45°)")
    else:
        funcion = gcp_cubierta_cuatro_aguas_inclinada
        fuente = ("Fig. 5.3-2E (7° < θ ≤ 20°)" if theta <= 20.0 else
                  "Fig. 5.3-2F (20° < θ ≤ 27°)" if theta <= 27.0 else
                  "Figs. 5.3-2F/2G, interpolado en θ (27° < θ < 45°, C 5.3)" if theta < 45.0
                  else "Fig. 5.3-2G (θ = 45°)")
    return fuente, [
        (f"Cubierta — zona {z.value}", (lambda area, z=z: funcion(theta, z, area)), "")
        for z in (Z.ZONA_1, Z.ZONA_2, Z.ZONA_3)]


def zonas_cubierta(forma: str, theta: float, con_voladizo: bool = False):
    """API pública: (fuente, [(rótulo, función(area)->CasosCpCR, nota)]) de las zonas de cubierta
    de la Parte 1 para esa forma y pendiente (la usa también el Art. 4.5.4, paneles paralelos)."""
    return _zonas_y_funcion_cubierta(forma, theta, con_voladizo)


def calcular_cr(args) -> ResultadoCR:
    """Calcula las presiones de C&R. ``args`` trae: cumbrera, normal_cumbrera, altura, theta, v,
    exposicion, clasificacion, kzt, altitud, forma_cubierta, con_voladizo, areas (lista de m²).
    Ante datos inválidos levanta ``ErrorEntrada``."""
    if args.altura > H_MAXIMA_PARTE_1_M:
        raise ErrorEntrada(
            f"h = {args.altura:g} m supera los {H_MAXIMA_PARTE_1_M:g} m de la Parte 1: para "
            "h > 20 m corresponde la Parte 2 del Cap. 5 (Ec. 5.4-1), que todavía no tiene interfaz.")
    try:
        planta = PlantaEdificio(dimension_cumbrera=args.cumbrera,
                                dimension_normal_cumbrera=args.normal_cumbrera,
                                h=args.altura, theta=args.theta)
    except ValueError as exc:
        raise ErrorEntrada(f"Error en la geometría de planta: {exc}") from exc
    try:
        exposicion = CategoriaExposicion(args.exposicion)
    except ValueError:
        raise ErrorEntrada(f"Categoría de exposición inválida: {args.exposicion!r}") from None
    try:
        clasificacion = CLASIFICACIONES[args.clasificacion]
    except KeyError:
        raise ErrorEntrada(f"Clasificación de cerramiento inválida: {args.clasificacion!r}") from None
    if args.forma_cubierta not in FORMAS_CUBIERTA:
        raise ErrorEntrada(f"Forma de cubierta inválida: {args.forma_cubierta!r}")
    areas = tuple(args.areas)
    if not areas or any(a <= 0 for a in areas):
        raise ErrorEntrada("Indicá áreas tributarias mayores que cero.")

    kd = obtener_kd_edificio()
    ke = calcular_ke(args.altitud)
    try:
        kh = calcular_kz(args.altura, exposicion)
        qh = calcular_qz(args.altura, args.v, args.kzt, kd, ke, exposicion)
        a = calcular_a(planta)
        fuente_cubierta, cubierta = _zonas_y_funcion_cubierta(
            args.forma_cubierta, args.theta, bool(args.con_voladizo))
    except ValueError as exc:
        if isinstance(exc, ErrorEntrada):
            raise
        raise ErrorEntrada(f"Error: {exc}") from exc

    gcpi = obtener_gcpi(clasificacion)
    fuente_pared = "Fig. 5.3-1" + (" (−10 %, Nota 5: θ ≤ 10°)" if args.theta <= 10.0 else "")
    elementos = [(f"Pared — zona {z.value}",
                  (lambda area, z=z: gcp_pared(z, area, args.theta)), fuente_pared, "")
                 for z in (ZonaPared.ZONA_4, ZonaPared.ZONA_5)]
    elementos += [(n, f, fuente_cubierta, nota) for n, f, nota in cubierta]

    filas: list[FilaCR] = []
    for nombre, funcion, fuente, nota in elementos:
        for area in areas:
            try:
                gcp = funcion(area)
            except ValueError as exc:
                raise ErrorEntrada(f"{nombre}, A = {area:g} m²: {exc}") from exc
            # Presión máxima hacia la superficie: GCp(+) con la presión interna que más suma (GCpi
            # negativa); máxima succión: GCp(−) con GCpi positiva (Ec. 5.3-1, Nota 4).
            p_pos = calcular_presion_cr(qh, gcp.positivo, gcpi.negativo)
            p_neg = calcular_presion_cr(qh, gcp.negativo, gcpi.positivo)
            filas.append(FilaCR(
                elemento=nombre, area_m2=area, gcp=gcp,
                p_positiva_n_m2=aplicar_presion_minima(p_pos),
                p_negativa_n_m2=aplicar_presion_minima(p_neg),
                fuente=fuente, nota=nota))
    forma_texto = FORMAS_CUBIERTA[args.forma_cubierta] + f", θ = {args.theta:g}°"
    return ResultadoCR(args=args, planta=planta, exposicion=exposicion, clasificacion=clasificacion,
                       kd=kd, ke=ke, kh=kh, qh=qh, a=a, gcpi=gcpi, areas_m2=areas,
                       forma_texto=forma_texto, fuente_cubierta=fuente_cubierta, filas=tuple(filas))


_ANCHO = 82


def generar_reporte_cr(r: ResultadoCR) -> str:
    """Memoria de cálculo en texto, con el mismo estilo (títulos, citas) que la del SPRFV."""
    a = r.args
    L = ["═" * _ANCHO, "MEMORIA DE CÁLCULO — C&R DE EDIFICIO (CIRSOC 102-25, Cap. 5, Parte 1)",
         "═" * _ANCHO, "", "1. Datos de entrada", "─" * _ANCHO,
         f"  Planta: {a.cumbrera:g} m × {a.normal_cumbrera:g} m;  h = {a.altura:g} m;  "
         f"θ = {a.theta:g}°;  cubierta: {r.forma_texto}",
         f"  V = {a.v:g} m/s;  exposición {r.exposicion.value};  Kzt = {a.kzt:g};  "
         f"altitud = {a.altitud:g} m;  cerramiento: {r.clasificacion.value}",
         "  Áreas tributarias evaluadas [m²]: " + ", ".join(f"{x:g}" for x in r.areas_m2),
         "", "2. Parámetros generales", "─" * _ANCHO,
         f"  Kd = {r.kd:.3f}   Ke = {r.ke:.4f}   Kh = {r.kh:.4f}   [Arts. 1.6, 1.12, 1.13]",
         f"  qh = 0,613 · Kh · Kzt · Kd · Ke · V² = {r.qh:.1f} N/m²   [Art. 1.13.2, Ec. 1.13-1]",
         f"  a = {r.a:.2f} m  (ancho de las zonas de borde y esquina)   [Fig. 5.3-1, Notación]",
         f"  GCpi = ±{abs(r.gcpi.positivo):.2f}   [Tabla 1.11-1]",
         "", "3. Presiones de diseño p = qh·[(GCp) − (GCpi)]   [Art. 5.3.2, Ec. 5.3-1]",
         "─" * _ANCHO,
         f"  Piso del Art. 5.2.2: |p| ≥ {PRESION_MINIMA_CR_N_M2:.0f} N/m².",
         "  p(+) = qh·(GCp⁺ − GCpi⁻) hacia la superficie;  p(−) = qh·(GCp⁻ − GCpi⁺) succión.", ""]
    actual = None
    for f in r.filas:
        if f.elemento != actual:
            actual = f.elemento
            L += [f"  · {f.elemento}   [{f.fuente}]" + (f"  — {f.nota}" if f.nota else "")]
            L += ["      A [m²]     GCp⁺     GCp⁻      p(+) [N/m²]   p(−) [N/m²]"]
        L.append(f"      {f.area_m2:7.2f}   {f.gcp.positivo:+6.2f}   {f.gcp.negativo:+6.2f}"
                 f"   {f.p_positiva_n_m2:12.0f}  {f.p_negativa_n_m2:12.0f}")
    L += ["", "4. Alcance y limitaciones", "─" * _ANCHO,
          "  · Cubre C&R de la Parte 1 (h ≤ 20 m); las áreas tributarias las define quien calcula.",
          "  · Los GCp de zonas con distinto ancho (a, 0,6h) no se asignan automáticamente a la",
          "    geometría: cada elemento debe ubicarse en su zona según la figura.",
          "  · Cubiertas escalonada, 2 aguas múltiple, diente de sierra, cúpula y abovedada, y",
          "    edificios con h > 20 m (Parte 2): núcleo disponible, sin interfaz todavía.", ""]
    return "\n".join(L)
