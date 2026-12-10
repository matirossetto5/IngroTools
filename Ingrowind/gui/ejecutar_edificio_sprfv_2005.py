#!/usr/bin/env python3
"""Runner del SPRFV de Edificio según CIRSOC 102-2005 y comparación con la edición 2025.

Usa el mismo ``argparse.Namespace`` que ``gui.ejecutar_edificio_sprfv`` (misma interfaz, mismos nombres), más
dos datos opcionales propios de la 2005:

- ``v_2005``: velocidad básica de la edición 2005 (Fig. 1B / mapa 1A). Si no viene, se usa ``v`` (la de 2025): las
  dos ediciones tienen mapas distintos, así que para comparar hay que cargar cada una.
- ``exposicion`` puede ser ``A`` (solo existe en la 2005).

``categoria_riesgo`` (I-IV) fija el factor de importancia I de la Tabla 1 (en la 2025 solo elige el mapa de V).
No se usan ``altitud`` (Ke es de la 2025) ni los factores dinámicos Gf (no implementado para la 2005).

    python -m gui.ejecutar_edificio_sprfv_2005 --comparar
"""

from __future__ import annotations

import argparse
import math
import sys

from gui.ejecutar_edificio_sprfv import (
    KZT_MAXIMO,
    _ANCHO,
    _NOMBRES_CLASIFICACION,
    _NOMBRES_DIRECCION,
    ErrorEntrada,
    ResultadoCalculo,
    _subtitulo,
    _tabla_resumen,
    _titulo,
    avisos_rigidez,
    calcular_carga_minima,
    calcular_resultados,
    kzt_abertura_por_direccion,
    kzt_por_direccion,
)
from viento102.edificio_sprfv.tipos import (
    CategoriaRiesgo,
    ClasificacionCerramiento,
    DireccionViento,
    PlantaEdificio,
    geometria_para_direccion,
)
from viento102.edificio_sprfv_2005.comparador import comparar, envolventes
from viento102.edificio_sprfv_2005.constantes import (
    FACTOR_IMPORTANCIA_2005,
    KD_EDIFICIOS_2005,
    PRESION_MINIMA_KN_M2,
    TABLA_4,
    ExposicionA05,
)
from viento102.edificio_sprfv_2005.ensamblado import ensamblar_edificio_2005
from viento102.edificio_sprfv_2005.presion_dinamica import (
    G_RIGIDO_POR_DEFECTO_2005,
    calcular_g_rigido_2005,
    calcular_kz_2005,
    calcular_qz_2005,
)

try:
    sys.stdout.reconfigure(encoding="utf-8")
except AttributeError:
    pass

NORMA_2005 = "CIRSOC 102-2005"
NORMA_2025 = "CIRSOC 102-25"
V_2005_MAX_AVISO = 70.0


def _pct(v: float, nd: int = 0) -> str:
    """Variación porcentual con signo; el redondeo a cero no muestra «-0»."""
    texto = f"{v:+.{nd}f}"
    return f"{0:.{nd}f}" if float(texto) == 0 else texto


def v_2005(args: argparse.Namespace) -> float:
    valor = getattr(args, "v_2005", None)
    return args.v if valor is None else valor


def _validar_2005(args: argparse.Namespace) -> list[str]:
    avisos: list[str] = []
    v = v_2005(args)
    if not math.isfinite(v) or v <= 0:
        raise ErrorEntrada(f"V (2005) = {v} no es válida: debe ser un número positivo.")
    if v > V_2005_MAX_AVISO:
        avisos.append(f"V (2005) = {v:g} m/s supera el máximo de la Fig. 1B ({67.5:g} m/s, Comodoro Rivadavia): verificar el dato.")
    for n, etiqueta in (("kzt", "Kzt"), ("kzt_paralela", "Kzt (viento paralelo)"), ("kzt_abertura", "Kzt a la abertura"),
                        ("kzt_abertura_paralela", "Kzt a la abertura (paralelo)")):
        k = getattr(args, n, None)
        if k is not None and not (1.0 <= k <= KZT_MAXIMO):
            raise ErrorEntrada(f"{etiqueta} = {k:g} fuera de [1, {KZT_MAXIMO:g}]: Kzt = (1 + K1·K2·K3)² (Art. 5.7.2, Ec. 1).")
    g = getattr(args, "g", None)
    if g is not None and not (0.0 < g <= 3.0):
        raise ErrorEntrada(f"G = {g:g} fuera del rango admitido (0, 3].")
    if (getattr(args, "metodo_g", None) or "fijo_085") == "flexible" and g is None:
        raise ErrorEntrada("Gf (estructuras flexibles, Art. 5.8.2) no está implementado para la edición 2005.",
                           "Usá G = 0,85 o G calculado (edificio rígido), o forzá un valor de Gf con «Forzar G».")
    return avisos


def _importancia(args: argparse.Namespace) -> float:
    nombre = getattr(args, "categoria_riesgo", None) or "II"
    try:
        return FACTOR_IMPORTANCIA_2005[CategoriaRiesgo[nombre]]
    except KeyError as exc:
        raise ErrorEntrada(f"Categoría inválida: {nombre!r}.", "Debe ser I, II, III o IV (Tabla 1 / Tabla A-1).") from exc


def _resolver_g_2005(args, planta: PlantaEdificio, exposicion: ExposicionA05) -> tuple[float, list[str], list[str]]:
    if args.g is not None:
        return args.g, ["      Forzado manualmente por el usuario (no calculado por Art. 5.8).", f"      G = {args.g:.3f}"], []
    if (getattr(args, "metodo_g", None) or "fijo_085") == "fijo_085":
        return G_RIGIDO_POR_DEFECTO_2005, [
            "      Fuente: Art. 5.8.1 (estructura rígida: «se debe adoptar igual a 0,85»; no se verificó la rigidez).",
            f"      G = {G_RIGIDO_POR_DEFECTO_2005:.3f}"], avisos_rigidez(args.altura, min(args.cumbrera, args.normal_cumbrera))
    lineas = ["      Fuente: Art. 5.8.1, Ecs. 2 a 5: G = 0,925·(1 + 1,7·gQ·Iz̄·Q)/(1 + 1,7·gv·Iz̄), gQ = gv = 3,4."]
    valores = {}
    for d in DireccionViento:
        geo = geometria_para_direccion(planta, d)
        valores[d] = calcular_g_rigido_2005(geo, exposicion)
        lineas.append(f"      {_NOMBRES_DIRECCION[d]}: B = {geo.B:.2f} m, L = {geo.L:.2f} m → G = {valores[d]:.3f}")
    g = max(valores.values())
    lineas.append(f"      Se adopta la envolvente de ambas direcciones: G = {g:.3f}")
    return g, lineas, avisos_rigidez(args.altura, min(args.cumbrera, args.normal_cumbrera))


def calcular_resultados_2005(args: argparse.Namespace) -> ResultadoCalculo:
    """Pipeline completo de la edición 2005 (mismo ``ResultadoCalculo`` que el 2025, con ``norma = "2005"``)."""

    try:
        planta = PlantaEdificio(args.cumbrera, args.normal_cumbrera, args.altura, args.theta)
    except ValueError as exc:
        raise ErrorEntrada(f"Error en la geometría de planta: {exc}") from exc
    try:
        exposicion = ExposicionA05(args.exposicion)
    except ValueError as exc:
        raise ErrorEntrada(f"Categoría de exposición inválida: {args.exposicion!r}") from exc
    try:
        clasificacion = _NOMBRES_CLASIFICACION[args.clasificacion]
    except KeyError as exc:
        raise ErrorEntrada(f"Clasificación de cerramiento inválida: {args.clasificacion!r}") from exc

    avisos = _validar_2005(args)
    i = _importancia(args)
    g, detalle_g, avisos_g = _resolver_g_2005(args, planta, exposicion)
    avisos += avisos_g
    if clasificacion == ClasificacionCerramiento.PARCIALMENTE_ABIERTO:
        avisos.append("La edición 2005 no tiene la clasificación «parcialmente abierto» (la agrega la 2025): se la trató "
                      "como parcialmente cerrado (GCpi = ±0,55, Tabla 7).")
    if args.altura > TABLA_4[exposicion].zg:
        avisos.append(f"h = {args.altura:g} m supera zg = {TABLA_4[exposicion].zg:g} m: Kz se toma = 2,01 (Tabla 5).")
    if args.altitud:
        avisos.append("La altitud (Ke, Art. 1.12) es de la edición 2025: no interviene en el cálculo 2005.")
    v = v_2005(args)
    kzt_dir = kzt_por_direccion(args)
    kzt_ab = kzt_abertura_por_direccion(args)
    resultados = ensamblar_edificio_2005(planta, v, kzt_dir, KD_EDIFICIOS_2005, i, exposicion, clasificacion, g,
                                         z_abertura=args.altura_abertura, kzt_abertura=kzt_ab)
    qh_dir = {d: calcular_qz_2005(args.altura, v, kzt_dir[d], KD_EDIFICIOS_2005, i, exposicion) for d in DireccionViento}
    qz_ab = {d: (None if args.altura_abertura is None else
                 calcular_qz_2005(args.altura_abertura, v, kzt_ab[d], KD_EDIFICIOS_2005, i, exposicion))
             for d in DireccionViento}
    return ResultadoCalculo(
        args=args, planta=planta, exposicion=exposicion, clasificacion=clasificacion, kd=KD_EDIFICIOS_2005, ke=1.0,
        kh=calcular_kz_2005(args.altura, exposicion), qh=qh_dir[DireccionViento.NORMAL_A_CUMBRERA], g=g,
        qz_abertura=qz_ab[DireccionViento.NORMAL_A_CUMBRERA], resultados=resultados, avisos=avisos,
        detalle_g=detalle_g, kzt_por_direccion=kzt_dir, qh_por_direccion=qh_dir, qz_abertura_por_direccion=qz_ab,
        norma="2005", importancia=i)


def calcular_resultados_norma(args: argparse.Namespace, norma: str) -> ResultadoCalculo:
    """Despacha según la edición: ``"2005"`` o ``"2025"``."""
    if norma == "2005":
        return calcular_resultados_2005(args)
    if args.exposicion == "A":
        raise ErrorEntrada("La exposición A no existe en CIRSOC 102-25 (Art. 1.7.3: solo B, C y D).",
                           "Elegí B, C o D, o calculá con la norma CIRSOC 102-2005.")
    return calcular_resultados(args)


# ---------------------------------------------------------------- memoria 2005
def _tabla_pa_kn(zonas) -> list[str]:
    return _tabla_resumen(zonas)


def generar_reporte_2005(args: argparse.Namespace) -> str:
    r = calcular_resultados_2005(args)
    c = TABLA_4[r.exposicion]
    v = v_2005(args)
    L = _titulo("MEMORIA DE CÁLCULO — SPRFV DE EDIFICIO")
    L += [f"{NORMA_2005} (Reglamento Argentino de Acción del Viento sobre las Construcciones, ed. julio 2005)",
          "Capítulo 5, Método 2 (procedimiento analítico) — edificios rígidos cerrados / parcialmente cerrados"]
    L += _subtitulo("1. DATOS DE ENTRADA")
    L += ["", f"  Planta                      : {args.cumbrera:.2f} m (cumbrera) × {args.normal_cumbrera:.2f} m (normal a cumbrera)",
          f"  Altura media de cubierta h  : {args.altura:.2f} m", f"  Ángulo de cubierta θ        : {args.theta:.1f}°",
          f"  Velocidad básica V (2005)   : {v:.1f} m/s", f"  Categoría de exposición     : {r.exposicion.value}",
          f"  Categoría del edificio      : {getattr(args, 'categoria_riesgo', None) or 'II'}  →  I = {r.importancia:.2f} (Tabla 1)",
          f"  Clasificación de cerramiento: {r.clasificacion.value}",
          f"  Factor topográfico Kzt      : {args.kzt:.3f}"]
    L += _subtitulo("2. COEFICIENTES GENERALES (Cap. 5)")
    ze = max(args.altura, 5.0)
    L += ["", "  2.1 Kd — Factor de direccionalidad", "      Fuente: Art. 5.4.4, Tabla 6 (edificios, SPRFV).", f"      Kd = {r.kd:.2f}", "",
          "  2.2 I — Factor de importancia", "      Fuente: Art. 5.5, Tabla 1.", f"      I = {r.importancia:.2f}", "",
          "  2.3 Kh — Coeficiente de exposición a z = h",
          "      Fuente: Art. 5.6.4 y Tabla 5 (Caso 2: SPRFV con la Figura 3), Nota 2.",
          f"      Kh = 2,01 · (z/zg)^(2/α),  α = {c.alpha:g},  zg = {c.zg:g} m (Exposición {r.exposicion.value}, Tabla 4)",
          f"      Kh = 2,01 · ({ze:.2f} / {c.zg:g})^(2/{c.alpha:g}) = {r.kh:.4f}", "",
          "  2.4 qh — Presión dinámica a la altura media de cubierta", "      Fuente: Art. 5.10, Ec. 13.",
          "      qh = 0,613 · Kh · Kzt · Kd · V² · I",
          f"      qh = 0,613 · {r.kh:.4f} · {args.kzt:.3f} · {r.kd:.2f} · {v:.1f}² · {r.importancia:.2f} = {r.qh:.1f} N/m²"]
    if r.kzt_variable:
        L.append("      Kzt varía con la dirección y/o la altura; qh por dirección:")
        for d in DireccionViento:
            L.append(f"        {_NOMBRES_DIRECCION[d]:<34}: Kzt(h) = {r.kzt_por_direccion[d]:.3f} → qh = {r.qh_por_direccion[d]:.1f} N/m²")
    L += ["", "  2.5 G — Factor de efecto de ráfaga"] + r.detalle_g
    if r.qz_abertura is not None:
        L += ["", "  2.6 qz en la abertura más alta — presión interna positiva (Art. 5.12.2.1)",
              f"      qz(z={args.altura_abertura:.2f} m) = {r.qz_abertura:.1f} N/m²  (edificio parcialmente cerrado)"]
    for n, d in enumerate(DireccionViento, start=3):
        L += _subtitulo(f"{n}. PRESIONES DE DISEÑO — {_NOMBRES_DIRECCION[d].upper()}")
        L += ["   Fuente: Art. 5.12.2.1, Ec. 15 (p = q·G·Cp − qi·(GCpi)), Figura 3 y Tabla 7.", "", "   Resumen:"]
        L += _tabla_resumen(r.resultados[d])
        L += ["", f"  Demostración — {_NOMBRES_DIRECCION[d]} (p = q·G·Cp − qi·(GCpi)):"]
        for z in r.resultados[d]:
            L.append(f"    · {z.nombre}  [{z.articulo_ref}]")
            L.append(f"        p = {z.q_utilizado:.1f} · {r.g:.3f} · ({z.cp:.2f}) − {z.qi_utilizado:.1f} · ({z.gcpi_utilizado:.2f}) "
                     f"= {z.p_neta:.1f} N/m² = {z.p_neta / 1000.0:.3f} kN/m²")
    L += _subtitulo(f"{2 + len(list(DireccionViento)) + 1}. CARGA MÍNIMA DE VIENTO (Art. 1.4.1)")
    L += ["", f"  {PRESION_MINIMA_KN_M2:.2f} kN/m² × área proyectada sobre un plano vertical normal al viento (caso de carga separado;",
          "  no recorta las presiones de arriba). La fuerza horizontal de la cubierta no se integra."]
    for cm in calcular_carga_minima(r):
        a = cm.area_pared + cm.area_cubierta
        L.append(f"  {_NOMBRES_DIRECCION[cm.direccion]}: 0,50 kN/m² · {a:.1f} m² = {PRESION_MINIMA_KN_M2 * a:.1f} kN"
                 + ("" if cm.fuerza_paredes_kn is None else f"  (fuerza horizontal calculada en paredes: {cm.fuerza_paredes_kn:.1f} kN)"))
    avisos = r.avisos + ["Valores de la edición 2005 leídos de la Figura 3 y Tablas 1, 4, 5, 6 y 7 del PDF; la verificación "
                         "externa (Fase 6, punto 6) todavía no se hizo."]
    L += _subtitulo(f"{2 + len(list(DireccionViento)) + 2}. ADVERTENCIAS") + [""] + [f"  · {a}" for a in avisos]
    L += ["", "═" * _ANCHO]
    return "\n".join(L)


# ---------------------------------------------------------------- comparación
def calcular_comparacion(args: argparse.Namespace):
    """(resultado 2005, resultado 2025, filas, envolventes). La exposición ``A`` no existe en la 2025: se compara contra B."""
    r05 = calcular_resultados_2005(args)
    args25 = args if args.exposicion != "A" else argparse.Namespace(**{**vars(args), "exposicion": "B"})
    r25 = calcular_resultados(args25)
    if args.exposicion == "A":
        r25.avisos.append("La 2025 no tiene exposición A (Comentario C 1.7.3): se la comparó contra la exposición B.")
    filas = comparar(r05.resultados, r25.resultados)
    return r05, r25, filas, envolventes(filas)


def _fmt(x: float | None, nd: int = 3) -> str:
    return "—" if x is None else f"{x:.{nd}f}"


def generar_reporte_comparacion(args: argparse.Namespace) -> str:
    r05, r25, filas, env = calcular_comparacion(args)
    L = _titulo("COMPARACIÓN CIRSOC 102-2005 vs CIRSOC 102-25 — SPRFV DE EDIFICIO")
    L += ["", f"  Planta {args.cumbrera:g} × {args.normal_cumbrera:g} m, h = {args.altura:g} m, θ = {args.theta:g}°, "
              f"exposición {r25.exposicion.value}, cerramiento {r05.clasificacion.value}",
          f"  V: {v_2005(args):.1f} m/s (2005)  ·  {args.v:.1f} m/s (2025)"]
    L += _subtitulo("1. PARÁMETROS (qué cambia entre ediciones)")
    L += ["", f"  {'':<26}{'2005':>12}{'2025':>12}",
          f"  {'Kd':<26}{r05.kd:>12.2f}{r25.kd:>12.2f}",
          f"  {'I (2005) / Ke (2025)':<26}{r05.importancia:>12.2f}{r25.ke:>12.4f}",
          f"  {'Kh':<26}{r05.kh:>12.4f}{r25.kh:>12.4f}",
          f"  {'G':<26}{r05.g:>12.3f}{r25.g:>12.3f}",
          f"  {'qh [N/m²]':<26}{r05.qh:>12.1f}{r25.qh:>12.1f}"]
    L += ["", "  Kh: la 2025 recalibró el perfil (tope 2,41 en lugar de 2,01) y cambió α y zg. La 2025 no tiene exposición A,",
          "  usa Ke por altitud en lugar del factor de importancia I y su GCpi agrega «parcialmente abierto»."]
    for n, d in enumerate(DireccionViento, start=2):
        L += _subtitulo(f"{n}. {_NOMBRES_DIRECCION[d].upper()} — presión neta p [kN/m²]")
        L += ["", f"  {'Zona':<52}{'Cp 05':>7}{'Cp 25':>7}{'p 2005':>9}{'p 2025':>9}{'Δ %':>8}", "  " + "-" * 92]
        for f in (x for x in filas if x.direccion == d):
            var = f.variacion_pct
            L.append(f"  {f.zona:<52}{_fmt(f.cp_2005, 2):>7}{_fmt(f.cp_2025, 2):>7}"
                     f"{_fmt(None if f.p_2005 is None else f.p_2005 / 1000):>9}{_fmt(None if f.p_2025 is None else f.p_2025 / 1000):>9}"
                     f"{'—' if var is None else _pct(var):>8}")
    L += _subtitulo(f"{2 + len(list(DireccionViento))}. ENVOLVENTES [kN/m²]")
    L += ["", f"  {'':<52}{'2005':>10}{'2025':>10}{'Δ %':>8}"]
    for e in env:
        for tit, a, b in (("presión máx.", e.presion_2005, e.presion_2025), ("succión máx.", e.succion_2005, e.succion_2025)):
            var = "—" if abs(a) < 1e-9 else _pct((abs(b) - abs(a)) / abs(a) * 100)
            L.append(f"  {_NOMBRES_DIRECCION[e.direccion] + ' — ' + tit:<52}{a / 1000:>10.3f}{b / 1000:>10.3f}{var:>8}")
    L += _subtitulo("ADVERTENCIAS")
    L += [""] + [f"  · {a}" for a in dict.fromkeys(r05.avisos + r25.avisos)]
    L += ["  · Las zonas marcadas «—» existen en una sola edición (p. ej. casos de presión con Cp = −0,18 de la 2025).",
          "  · Las ediciones usan mapas de V distintos: cargá la V de cada una para una comparación honesta.", "", "═" * _ANCHO]
    return "\n".join(L)


def _parsear() -> argparse.Namespace:
    """Mismos argumentos que el runner 2025, más ``--v-2005=<V>``, ``--comparar`` y la exposición ``A`` (solo 2005)."""
    from gui.ejecutar_edificio_sprfv import _parsear_argumentos

    crudo = sys.argv[1:]
    v05 = next((float(a.split("=", 1)[1]) for a in crudo if a.startswith("--v-2005=")), None)
    comparar_ = "--comparar" in crudo
    propios = [a for a in crudo if not a.startswith("--v-2005=") and a != "--comparar"]
    expo_a = False
    for k, a in enumerate(propios):  # el parser del 2025 no admite «A»: se lo pasa como C y se restituye
        if a == "--exposicion=A":
            propios[k], expo_a = "--exposicion=C", True
        elif a == "--exposicion" and k + 1 < len(propios) and propios[k + 1] == "A":
            propios[k + 1], expo_a = "C", True
    sys.argv = sys.argv[:1] + propios
    args = _parsear_argumentos()
    args.categoria_riesgo = None
    args.v_2005, args.comparar = v05, comparar_
    if expo_a:
        args.exposicion = "A"
    return args


def main() -> int:
    args = _parsear()
    try:
        print(generar_reporte_comparacion(args) if args.comparar else generar_reporte_2005(args))
    except ErrorEntrada as exc:
        print(str(exc), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
