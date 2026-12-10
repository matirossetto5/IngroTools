"""
Memoria de calculo de una conduccion a presion (Darcy-Weisbach / Colebrook-White).

Mismo formato que las demas memorias de Ingrohydra (formula -> sustitucion -> resultado, con la justificacion
fisica); sale en pantalla, PDF, Word y texto por el motor comun de la plataforma (`reporte.comun`).
"""

from __future__ import annotations

from ..core.presion import GRAVEDAD, RE_LAMINAR_MAX, RE_TURBULENTO_MIN, ResultadoPresion
from . import mathmarkup as mk
from .memoria import ANCHO, MATH_TAGS, U_MS, num

U_M3S = mk.frac(mk.sup("m", "3"), "s")


def memoria_presion(res: ResultadoPresion, fluido: str, material: str, rugosidad_mm: float, nu: float,
                    suma_k: float = 0.0, velocidad_max: float | None = None, perdida_max: float | None = None,
                    diametro_automatico: bool = False, identificacion: dict | None = None) -> str:
    """Memoria en texto plano (para exportar)."""
    return "\n".join(mk.to_plain(t) if tag in MATH_TAGS else t for tag, t in memoria_presion_segmentos(
        res, fluido, material, rugosidad_mm, nu, suma_k, velocidad_max, perdida_max, diametro_automatico,
        identificacion))


def memoria_presion_segmentos(res: ResultadoPresion, fluido: str, material: str, rugosidad_mm: float, nu: float,
                              suma_k: float = 0.0, velocidad_max: float | None = None,
                              perdida_max: float | None = None, diametro_automatico: bool = False,
                              identificacion: dict | None = None) -> list[tuple[str, str]]:
    """Memoria como lista de segmentos (etiqueta, texto)."""
    seg: list[tuple[str, str]] = []
    add = lambda tag, txt="": seg.append((tag, txt))  # noqa: E731

    def seccion(nombre: str) -> None:
        add("sep")
        add("secbar", "-" * ANCHO)
        add("seccion", " " + nombre)
        add("secbar", "-" * ANCHO)

    add("bar", "=" * ANCHO)
    add("titulo", "INGROHYDRA  -  MEMORIA DE CALCULO  -  CONDUCCION A PRESION".center(ANCHO))
    add("bar", "=" * ANCHO)
    if identificacion:
        add("sep")
        for etiqueta, valor in identificacion.items():
            if valor:
                add("dato", f"  {etiqueta:.<22}: {valor}")

    d_mm = res.diametro * 1000
    area = 3.141592653589793 * res.diametro ** 2 / 4

    seccion("DATOS")
    add("dato", f"      Fluido ............ {fluido}   (nu = {nu:.3e} m²/s)")
    add("dato", f"      Material .......... {material}   (e = {num(rugosidad_mm, 3)} mm)")
    add("dato", f"      Caudal Q .......... {num(res.caudal * 1000, 3)} l/s")
    add("dato", f"      Longitud L ........ {num(res.longitud, 1)} m")
    add("dato", f"      Suma K ............ {num(suma_k, 2)}")
    add("dato", f"      Diametro interno .. {num(d_mm, 1)} mm"
        + ("  (menor comercial que cumple)" if diametro_automatico else ""))
    if velocidad_max is not None:
        add("dato", f"      Velocidad maxima .. {num(velocidad_max, 2)} m/s")
    if perdida_max:
        add("dato", f"      Perdida maxima .... {num(perdida_max, 2)} m")
    add("nota", "      Si la tabla de rugosidad da un rango, se toma el extremo superior")
    add("nota", "      (mayor perdida, del lado seguro).")

    seccion("VELOCIDAD")
    add("sub", "  Velocidad media")
    add("formula", "      A = " + mk.frac("π · " + mk.sup("D", "2"), "4") + "     V = " + mk.frac("Q", "A"))
    add("calculo", "      A = " + mk.frac(f"π · {num(res.diametro, 4)}²", "4") + f" = {num(area, 5)} m²")
    add("resultado", "      V = " + mk.frac(num(res.caudal, 5), num(area, 5)) + f" = {num(res.velocidad, 3)} "
        + U_MS)

    seccion("REYNOLDS Y FACTOR DE FRICCION")
    add("sub", "  Numero de Reynolds")
    add("formula", "      Re = " + mk.frac("V · D", "ν"))
    add("resultado", "      Re = " + mk.frac(f"{num(res.velocidad, 3)} · {num(res.diametro, 4)}", f"{nu:.3e}")
        + f" = {num(res.reynolds, 0)}   ({res.regimen})")
    add("sub", "  Rugosidad relativa")
    add("calculo", "      e/D = " + mk.frac(num(rugosidad_mm / 1000, 6), num(res.diametro, 4))
        + f" = {num(res.rugosidad_relativa, 6)}")
    add("sub", "  Factor de friccion f")
    if res.regimen == "laminar":
        add("formula", "      f = " + mk.frac("64", "Re") + "      (Hagen-Poiseuille, Re ≤ " + f"{RE_LAMINAR_MAX:.0f})")
    elif res.regimen == "turbulento":
        add("formula", "      " + mk.frac("1", mk.sqrt("f")) + " = −2 · log10( "
            + mk.frac("e/D", "3,7") + " + " + mk.frac("2,51", "Re · " + mk.sqrt("f")) + " )")
        add("nota", f"      Colebrook-White (curva de Moody), Re ≥ {RE_TURBULENTO_MIN:.0f}; se resuelve por")
        add("nota", "      iteracion.")
    else:
        add("nota", f"      Transicion ({RE_LAMINAR_MAX:.0f} < Re < {RE_TURBULENTO_MIN:.0f}): Moody no da curva; se interpola")
        add("nota", "      linealmente entre f laminar (Re = 2000) y f turbulento (Re = 4000).")
        add("nota", "      El resultado es orientativo.")
    add("resultado", f"      f = {num(res.factor_friccion, 5)}")

    seccion("PERDIDAS DE CARGA")
    carga_v = res.velocidad ** 2 / (2 * GRAVEDAD)
    add("sub", "  Friccion (Darcy-Weisbach)")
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
        + f" = {num(res.perdida_total, 3)} m   ({num(res.presion_perdida_kpa(), 2)} kPa)")

    seccion("VERIFICACION")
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
        add("nota", "      Regimen de transicion: resultado orientativo.")

    add("sep")
    add("bar", "=" * ANCHO)
    return seg
