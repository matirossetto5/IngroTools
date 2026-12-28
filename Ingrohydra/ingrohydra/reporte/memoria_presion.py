"""
Memoria de calculo de una conduccion a presion (Darcy-Weisbach / Colebrook-White).

Mismo formato que las demas memorias de Ingrohydra (formula -> sustitucion -> resultado, con la justificacion
fisica); sale en pantalla, PDF, Word y texto por el motor comun de la plataforma (`reporte.comun`).
"""

from __future__ import annotations

from ..core.presion import GRAVEDAD, RE_LAMINAR_MAX, RE_TURBULENTO_MIN, REGIMENES, ResultadoPresion
from ..datos import viscosidad
from . import mathmarkup as mk
from .memoria import Escritor, U_MS, num

U_M3S = mk.frac(mk.sup("m", "3"), "s")


def memoria_presion_segmentos(res: ResultadoPresion, fluido: str, material: str, rugosidad_mm: float, nu: float,
                              suma_k: float = 0.0, velocidad_max: float | None = None,
                              perdida_max: float | None = None, diametro_automatico: bool = False,
                              carga_disponible: float | None = None) -> list[tuple[str, str]]:
    """Memoria como lista de segmentos (etiqueta, texto)."""
    add = Escritor("Conducción a presión")
    seccion = add.seccion

    d_mm = res.diametro * 1000
    area = 3.141592653589793 * res.diametro ** 2 / 4

    seccion("Datos")
    add("dato", f"      Fluido ............ {fluido}   (nu = {nu:.3e} m²/s)")
    add("dato", f"      Material .......... {material}   (e = {num(rugosidad_mm, 4)} mm)")
    if carga_disponible is not None:
        add("dato", f"      Carga disponible .. {num(carga_disponible, 2)} m")
    add("dato", f"      Caudal Q .......... {num(res.caudal * 1000, 3)} l/s"
        + ("  (el que consume toda la carga)" if carga_disponible is not None else ""))
    add("dato", f"      Longitud L ........ {num(res.longitud, 1)} m")
    add("dato", f"      Suma K ............ {num(suma_k, 2)}")
    add("dato", f"      Diámetro interno .. {num(d_mm, 1)} mm"
        + ("  (menor comercial que cumple)" if diametro_automatico else ""))
    if velocidad_max is not None:
        add("dato", f"      Velocidad máxima .. {num(velocidad_max, 2)} m/s")
    if perdida_max:
        add("dato", f"      Pérdida máxima .... {num(perdida_max, 2)} m")
    if diametro_automatico:
        add("nota", "      Se probaron los diámetros nominales habituales tomados como internos: confirmar")
        add("nota", "      cargando el diámetro interno del catálogo (depende de la clase del caño).")
    add("nota", "      Si la tabla de rugosidad da un rango, se toma el extremo superior")
    add("nota", "      (mayor pérdida, del lado seguro).")

    seccion("Velocidad")
    add("sub", "  Velocidad media")
    add("formula", "      A = " + mk.frac("π · " + mk.sup("D", "2"), "4") + "     V = " + mk.frac("Q", "A"))
    add("calculo", "      A = " + mk.frac(f"π · {num(res.diametro, 4)}²", "4") + f" = {num(area, 5)} m²")
    add("resultado", "      V = " + mk.frac(num(res.caudal, 5), num(area, 5)) + f" = {num(res.velocidad, 3)} "
        + U_MS)

    seccion("Reynolds y factor de fricción")
    add("sub", "  Número de Reynolds")
    add("formula", "      Re = " + mk.frac("V · D", "ν"))
    add("resultado", "      Re = " + mk.frac(f"{num(res.velocidad, 3)} · {num(res.diametro, 4)}", f"{nu:.3e}")
        + f" = {num(res.reynolds, 0)}   ({REGIMENES[res.regimen]})")
    add("sub", "  Rugosidad relativa")
    add("calculo", "      e/D = " + mk.frac(f"{rugosidad_mm / 1000:.2e}", num(res.diametro, 4))
        + f" = {num(res.rugosidad_relativa, 6)}")
    add("sub", "  Factor de fricción f")
    if res.regimen == "laminar":
        add("formula", "      f = " + mk.frac("64", "Re") + "      (Hagen-Poiseuille, Re ≤ " + f"{RE_LAMINAR_MAX:.0f})")
    elif res.regimen == "turbulento":
        add("formula", "      " + mk.frac("1", mk.sqrt("f")) + " = −2 · log10( "
            + mk.frac("e/D", "3,7") + " + " + mk.frac("2,51", "Re · " + mk.sqrt("f")) + " )")
        add("nota", f"      Colebrook-White (curva de Moody), Re ≥ {RE_TURBULENTO_MIN:.0f}; se resuelve por")
        add("nota", "      iteración.")
    else:
        add("nota", f"      Transición ({RE_LAMINAR_MAX:.0f} < Re < {RE_TURBULENTO_MIN:.0f}): Moody no da curva; se interpola")
        add("nota", "      linealmente entre f laminar (Re = 2000) y f turbulento (Re = 4000).")
        add("nota", "      El resultado es orientativo.")
    add("resultado", f"      f = {num(res.factor_friccion, 5)}")

    seccion("Pérdidas de carga")
    carga_v = res.velocidad ** 2 / (2 * GRAVEDAD)
    add("sub", "  Fricción (Darcy-Weisbach)")
    add("formula", "      " + mk.sub("h", "f") + " = f · " + mk.frac("L", "D") + " · "
        + mk.frac(mk.sup("V", "2"), "2 · g"))
    add("calculo", "      " + mk.sub("h", "f") + f" = {num(res.factor_friccion, 5)} · "
        + mk.frac(num(res.longitud, 1), num(res.diametro, 4)) + " · "
        + mk.frac(f"{num(res.velocidad, 3)}²", f"2 · {GRAVEDAD:.5f}"))
    add("resultado", "      " + mk.sub("h", "f") + f" = {num(res.perdida_friccion, 3)} m"
        + f"     J = hf/L = {num(res.gradiente, 5)} m/m")
    add("sub", "  Localizadas")
    add("formula", "      " + mk.sub("h", "m") + " = Σ K · " + mk.frac(mk.sup("V", "2"), "2 · g"))
    add("resultado", "      " + mk.sub("h", "m") + f" = {num(suma_k, 2)} · {num(carga_v, 4)} = "
        f"{num(res.perdida_localizada, 3)} m")
    add("sub", "  Total")
    add("resultado", "      H = " + mk.sub("h", "f") + " + " + mk.sub("h", "m")
        + f" = {num(res.perdida_total, 3)} m   ({num(res.presion_perdida_kpa(viscosidad.densidad(fluido)), 2)} kPa)")

    seccion("Verificación")
    if carga_disponible is not None:
        add("nota", "      El caudal sale por iteración: se busca el que hace H igual a la carga")
        add("nota", "      disponible (la pérdida crece siempre con el caudal: hay uno solo).")
    if velocidad_max is not None:
        cumple_v = res.velocidad <= velocidad_max
        add("ok" if cumple_v else "nok",
            f"      V = {num(res.velocidad, 3)} m/s {'≤' if cumple_v else '>'} {num(velocidad_max, 2)} m/s  ->  "
            + ("CUMPLE" if cumple_v else "NO CUMPLE"))
    if perdida_max:
        cumple_h = res.perdida_total <= perdida_max
        add("ok" if cumple_h else "nok",
            f"      H = {num(res.perdida_total, 3)} m {'≤' if cumple_h else '>'} {num(perdida_max, 2)} m  ->  "
            + ("CUMPLE" if cumple_h else "NO CUMPLE"))
    if res.regimen == "transicion":
        add("nota", "      Régimen de transición: resultado orientativo.")

    return add.segmentos
