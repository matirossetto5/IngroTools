#!/usr/bin/env python3
"""Runner de CUBIERTAS CURVAS del SPRFV de edificios (CIRSOC 102-25, Art. 2.4.1): abovedadas (Fig. 2.4-3) y
cúpulas de planta circular (Fig. 2.4-2).

Pipeline puro, sin UI: p = q·G·Cp − qi·(GCpi) (Ec. 2.4-1) con el Cp de cada zona y los dos GCpi de la Tabla 1.11-1.

  · Abovedada: q = qh con h = altura de arranque + flecha/2 (altura media de cubierta, Art. 1.2). Viento normal y
    paralelo a la cumbrera.
  · Cúpula: q = q(hD + f), la altura de la parte superior del domo (nota 2 de la Fig. 2.4-2). Casos de carga A y B
    sobre arcos paralelos al viento.

Fuera de alcance: cúpulas con f/D < 0,05 (la figura remite a la Fig. 2.4-1), y las cargas de C&R (Cap. 5).
"""

from __future__ import annotations

import argparse
import math
from dataclasses import dataclass, field

from gui.ejecutar_edificio_sprfv import _NOMBRES_CLASIFICACION, ErrorEntrada, validar_datos_viento
from viento102.edificio_sprfv.altitud import calcular_ke
from viento102.edificio_sprfv.direccionalidad import obtener_kd_edificio
from viento102.edificio_sprfv.ensamblado import calcular_presion_neta, calcular_qi
from viento102.edificio_sprfv.factor_rafaga import calcular_g_rigido
from viento102.edificio_sprfv.presion_dinamica import calcular_qz
from viento102.edificio_sprfv.presion_interna import obtener_gcpi
from viento102.edificio_sprfv.tipos import CategoriaExposicion, ClasificacionCerramiento
from viento102.edificio_sprfv.cubiertas_curvas import (
    cp_abovedada_normal,
    cp_abovedada_paralelo,
    cp_cupula_en_arco,
    cp_cupula_puntos,
)

MODOS = {"abovedada": "Cubierta abovedada (Fig. 2.4-3)", "cupula": "Cúpula de planta circular (Fig. 2.4-2)"}
THETAS_CUPULA = (0.0, 15.0, 25.0, 45.0, 60.0, 75.0, 90.0)


@dataclass(frozen=True)
class FilaCurva:
    grupo: str          # p. ej. «Viento normal a la cumbrera» o «Caso A — barlovento»
    zona: str
    cp: float
    p_gcpi_pos: float   # presión neta con GCpi positivo [N/m²]
    p_gcpi_neg: float
    ref: str
    x_desde_m: float | None = None   # franjas de viento paralelo: distancia desde el borde de barlovento
    x_hasta_m: float | None = None


@dataclass
class ResultadoCurvas:
    args: argparse.Namespace
    modo: str
    exposicion: CategoriaExposicion
    clasificacion: ClasificacionCerramiento
    kd: float
    ke: float
    g: float
    h_q: float              # altura a la que se evalúa q [m]
    q: float                # presión dinámica [N/m²]
    gcpi_pos: float
    gcpi_neg: float
    relacion: float         # r = f/L (abovedada) o f/D (cúpula)
    hd_d: float | None
    filas: list[FilaCurva] = field(default_factory=list)
    avisos: list[str] = field(default_factory=list)


def calcular_resultados_curvas(args: argparse.Namespace) -> ResultadoCurvas:
    """Levanta `ErrorEntrada` ante datos inválidos o fuera del alcance de las Figs. 2.4-2 / 2.4-3."""
    modo = getattr(args, "modo", None)
    if modo not in MODOS:
        raise ErrorEntrada(f"Modo inválido: {modo!r}.", "Debe ser 'abovedada' o 'cupula'.")
    luz, f, base = args.luz, args.flecha, args.altura_base
    for nombre, valor in (("luz (B o D)", luz), ("flecha f", f)):
        if not math.isfinite(valor) or valor <= 0:
            raise ErrorEntrada(f"La {nombre} debe ser un número positivo.")
    if not math.isfinite(base) or base < 0:
        raise ErrorEntrada("La altura de arranque (o de base del domo) no puede ser negativa.")
    try:
        exposicion = CategoriaExposicion(args.exposicion)
    except ValueError as exc:
        raise ErrorEntrada(f"Categoría de exposición inválida: {args.exposicion!r}") from exc
    try:
        clasificacion = _NOMBRES_CLASIFICACION[args.clasificacion]
    except KeyError as exc:
        raise ErrorEntrada(f"Clasificación de cerramiento inválida: {args.clasificacion!r}") from exc

    avisos = validar_datos_viento(args)
    longitud = getattr(args, "longitud", None)
    if modo == "abovedada" and longitud is not None and (not math.isfinite(longitud) or longitud <= 0):
        raise ErrorEntrada("La longitud de la bóveda (a lo largo de la cumbrera) debe ser positiva.")

    # Altura de evaluación de q.
    h_q = base + f / 2.0 if modo == "abovedada" else base + f
    try:
        kd, ke = obtener_kd_edificio(), calcular_ke(args.altitud)
        g = args.g if args.g is not None else calcular_g_rigido()
        q = calcular_qz(h_q, args.v, args.kzt, kd, ke, exposicion)
        qz_abertura = None
        if getattr(args, "altura_abertura", None) is not None:
            qz_abertura = calcular_qz(args.altura_abertura, args.v, args.kzt, kd, ke, exposicion)
        gcpi = obtener_gcpi(clasificacion)
        qi_pos = calcular_qi(clasificacion, True, q, qz_abertura)
        qi_neg = calcular_qi(clasificacion, False, q, qz_abertura)
    except ValueError as exc:
        sugerencia = None
        if clasificacion in (ClasificacionCerramiento.PARCIALMENTE_ABIERTO, ClasificacionCerramiento.PARCIALMENTE_CERRADO):
            sugerencia = "Indicá la altura de la abertura más alta que pueda afectar la presión interna (Art. 2.4.1)."
        raise ErrorEntrada(f"Error: {exc}", sugerencia) from exc

    def presiones(cp: float) -> tuple[float, float]:
        return (calcular_presion_neta(q, g, cp, qi_pos, gcpi.positivo),
                calcular_presion_neta(q, g, cp, qi_neg, gcpi.negativo))

    filas: list[FilaCurva] = []
    hd_d = None
    try:
        if modo == "abovedada":
            r = f / luz
            relacion = r
            ref = "Fig. 2.4-3"
            n = cp_abovedada_normal(r)
            normal = "Viento normal a la cumbrera"
            for zona, cp in (("I (barlovento) — succión", n.zona1), ("II (central)", n.zona2), ("III (sotavento)", n.zona3),
                             ("I, mitad de barlovento — presión (nota 2)", n.zona1_positivo)):
                filas.append(FilaCurva(normal, zona, cp, *presiones(cp), ref))
            paralelo = "Viento paralelo a la cumbrera"
            for fr in cp_abovedada_paralelo(r, luz, longitud):
                texto = f"{fr.nombre} ({fr.desde_m:.2f}–{fr.hasta_m:.2f} m)" if math.isfinite(fr.hasta_m) else \
                    f"{fr.nombre} (> {fr.desde_m:.2f} m)"
                filas.append(FilaCurva(paralelo, texto, fr.cp, *presiones(fr.cp), ref, fr.desde_m,
                                       fr.hasta_m if math.isfinite(fr.hasta_m) else None))
            if r < 0.05:
                avisos.append(f"r = {r:.3f} < 0,05: la bóveda es muy rebajada; verificar que la Fig. 2.4-3 sea la aplicable.")
        else:
            f_d = f / luz
            relacion = f_d
            hd_d = base / luz
            puntos = cp_cupula_puntos(f_d, hd_d)
            ref = "Fig. 2.4-2"
            for caso in ("A", "B"):
                for barlovento in (True, False):
                    lado = "barlovento" if barlovento else "sotavento"
                    for th in THETAS_CUPULA:
                        if not barlovento and th == 90.0:
                            continue            # la clave (θ = 90°) ya está en el lado de barlovento
                        cp = cp_cupula_en_arco(puntos, th, barlovento, caso)
                        etiqueta = f"θ = {th:g}°" + (" (base A)" if th == 0 and barlovento else
                                                      " (base C)" if th == 0 else " (clave B)" if th == 90 else "")
                        filas.append(FilaCurva(f"Caso {caso} — {lado}", etiqueta, cp, *presiones(cp), ref))
            if f_d >= 0.5:
                avisos.append("f/D = 0,5 es el límite de la Fig. 2.4-2 (semiesfera).")
    except ValueError as exc:
        raise ErrorEntrada(f"Error: {exc}") from exc

    return ResultadoCurvas(args, modo, exposicion, clasificacion, kd, ke, g, h_q, q, gcpi.positivo, gcpi.negativo,
                           relacion, hd_d, filas, avisos)


_ANCHO = 88


def generar_reporte_curvas(args: argparse.Namespace) -> str:
    r = calcular_resultados_curvas(args)
    a = r.args
    es_ab = r.modo == "abovedada"
    L = ["═" * _ANCHO,
         f"MEMORIA DE CÁLCULO — {MODOS[r.modo].upper()}  (CIRSOC 102-25, Art. 2.4.1, SPRFV)", "═" * _ANCHO, "",
         "1. Datos",
         (f"  Luz B = {a.luz:g} m, flecha f = {a.flecha:g} m, altura de arranque = {a.altura_base:g} m"
          + (f", longitud = {a.longitud:g} m" if getattr(a, "longitud", None) else "")
          + f"  → r = f/B = {r.relacion:.3f}") if es_ab else
         (f"  Diámetro D = {a.luz:g} m, flecha f = {a.flecha:g} m, altura de base hD = {a.altura_base:g} m  "
          f"→ f/D = {r.relacion:.3f}, hD/D = {r.hd_d:.3f}"),
         f"  V = {a.v:g} m/s, exposición {a.exposicion}, Kzt = {a.kzt:g}, altitud {a.altitud:g} m, "
         f"cerramiento: {r.clasificacion.value}", "",
         "2. Coeficientes generales",
         f"  Kd = {r.kd:g} [Tabla 1.6-1, edificios / cubiertas abovedadas 0,85]    Ke = {r.ke:.3f}    G = {r.g:g}",
         (f"  q = qh evaluada en h = arranque + f/2 = {r.h_q:.2f} m (altura media de cubierta)" if es_ab else
          f"  q = q(hD + f) evaluada en {r.h_q:.2f} m, la parte superior del domo (nota 2 de la Fig. 2.4-2)")
         + f" → q = {r.q:.1f} N/m²",
         f"  GCpi = ±{r.gcpi_pos:.2f} [Tabla 1.11-1]", "",
         "3. Presiones de diseño  —  p = q·G·Cp − qi·(GCpi)  [Ec. 2.4-1]   (positivo = empuja contra la superficie)"]
    grupo_actual = None
    for fila in r.filas:
        if fila.grupo != grupo_actual:
            grupo_actual = fila.grupo
            L += ["", f"  {grupo_actual}   [{fila.ref}]",
                  f"    {'Zona':<44} {'Cp':>7} {'p (GCpi+) [N/m²]':>18} {'p (GCpi−) [N/m²]':>18}",
                  "    " + "─" * (_ANCHO - 6)]
        L.append(f"    {fila.zona:<44} {fila.cp:>7.3f} {fila.p_gcpi_pos:>18.1f} {fila.p_gcpi_neg:>18.1f}")
    L += ["", "4. Observaciones"]
    L += [f"  · {x}" for x in r.avisos]
    if es_ab:
        L += ["  · Zonas de viento paralelo medidas desde el borde de barlovento: 0–B/10, B/10–B/2 y > B/2, con B = luz.",
              "  · Bandas de r de la tabla de viento paralelo: ≤ 0,1; (0,1; 0,3]; (0,3; 0,5].",
              "  · La altura media h = arranque + f/2 es el criterio del Art. 1.2 para θ > 10°; verificar con el revisor."]
    else:
        L += ["  · Caso A: Cp lineal sobre arcos paralelos al viento entre A–B y B–C. Caso B: Cp de A constante hasta θ = 25°,",
              "    luego lineal hacia B y de B a C (nota 1). Los dos casos deben verificarse.",
              "  · Cp leídos del gráfico (±0,03). Para f/D < 0,05 corresponde la Fig. 2.4-1 (no incluida acá)."]
    L += ["  · Valores sin verificación técnica externa (ver ESTADO_PROYECTO.md, sección 8)."]
    return "\n".join(L)


def _parsear() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="SPRFV de cubiertas abovedadas y cúpulas (CIRSOC 102-25, Figs. 2.4-2/2.4-3).")
    p.add_argument("--modo", choices=sorted(MODOS), default="abovedada")
    p.add_argument("--luz", type=float, default=20.0, help="Luz B (abovedada) o diámetro D (cúpula), en m.")
    p.add_argument("--flecha", type=float, default=4.0, help="Flecha f, en m.")
    p.add_argument("--altura-base", type=float, default=6.0, dest="altura_base", help="Altura de arranque / de base del domo, en m.")
    p.add_argument("--longitud", type=float, default=None, help="Longitud de la bóveda a lo largo de la cumbrera, en m (opcional).")
    p.add_argument("--v", type=float, default=45.0)
    p.add_argument("--exposicion", choices=["B", "C", "D"], default="C")
    p.add_argument("--clasificacion", choices=sorted(_NOMBRES_CLASIFICACION), default="cerrado")
    p.add_argument("--kzt", type=float, default=1.0)
    p.add_argument("--altitud", type=float, default=0.0)
    p.add_argument("--altura-abertura", type=float, default=None, dest="altura_abertura")
    p.add_argument("--g", type=float, default=None)
    p.add_argument("--categoria-riesgo", default="II", dest="categoria_riesgo")
    return p.parse_args()


def main() -> int:
    args = _parsear()
    try:
        print(generar_reporte_curvas(args))
    except ErrorEntrada as exc:
        print(f"ERROR: {exc}" + (f"\n{exc.sugerencia}" if exc.sugerencia else ""))
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
