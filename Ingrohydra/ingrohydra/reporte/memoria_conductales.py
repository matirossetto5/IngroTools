"""
Memoria de calculo de la red de conductales pluviales.

Mismo formato que la memoria de canales (`reporte.memoria`): para cada
magnitud, formula -> sustitucion -> resultado, con la justificacion fisica. El
conductal se calcula a seccion llena por Manning y el caudal a evacuar por el
metodo racional sobre la superficie acumulada (ver `core.conductal` y
`procedimientos.conductales`).

  - `memoria_conductales(...)`            -> texto plano (para exportar).
  - `memoria_conductales_segmentos(...)`  -> lista (etiqueta, texto) para la GUI.
"""

from __future__ import annotations

from ..procedimientos.conductales import ResultadoTramo, resumen_costos
from . import mathmarkup as mk
from .memoria import num, ANCHO, MATH_TAGS, U_M2, U_LS, U_M3S, U_MS


def memoria_conductales(resultados: list[ResultadoTramo], intensidad_mmh: float,
                        identificacion: dict | None = None,
                        precios: dict[float, float] | None = None) -> str:
    """Memoria de calculo de la red en texto plano (para exportar)."""
    lineas = []
    for tag, texto in memoria_conductales_segmentos(
            resultados, intensidad_mmh, identificacion, precios):
        lineas.append(mk.to_plain(texto) if tag in MATH_TAGS else texto)
    return "\n".join(lineas)


def memoria_conductales_segmentos(resultados: list[ResultadoTramo],
                                  intensidad_mmh: float,
                                  identificacion: dict | None = None,
                                  precios: dict[float, float] | None = None
                                  ) -> list[tuple[str, str]]:
    """Memoria como lista de segmentos (etiqueta, texto)."""
    seg: list[tuple[str, str]] = []
    add = lambda tag, txt="": seg.append((tag, txt))

    def seccion(nombre: str) -> None:
        add("sep")
        add("secbar", "-" * ANCHO)
        add("seccion", " " + nombre)
        add("secbar", "-" * ANCHO)

    add("bar", "=" * ANCHO)
    add("titulo", ("INGROHYDRA  -  MEMORIA DE CALCULO  -  "
                   "RED DE CONDUCTALES").center(ANCHO))
    add("bar", "=" * ANCHO)

    if identificacion:
        add("sep")
        for etiqueta, valor in identificacion.items():
            if valor:
                add("dato", f"  {etiqueta:.<22}: {valor}")

    _bloque_metodo(add, seccion, intensidad_mmh)
    for i, r in enumerate(resultados, start=1):
        _bloque_tramo(add, seccion, r, i, intensidad_mmh)
    _bloque_resumen(add, seccion, resultados)
    _bloque_costos(add, seccion, resultados, precios)

    add("sep")
    add("bar", "=" * ANCHO)
    return seg


# ---------------------------------------------------------------- bloques
def _bloque_metodo(add, seccion, intensidad_mmh):
    seccion("METODO: RACIONAL + MANNING A SECCION LLENA")
    add("nota", "      La red se recorre tramo a tramo acumulando la superficie")
    add("nota", "      de evacuacion aguas abajo. En cada tramo se compara la")
    add("nota", "      capacidad del cano lleno (Manning) con el caudal a evacuar")
    add("nota", "      acumulado (metodo racional).")
    add("sep")
    add("sub", "  Intensidad de diseno")
    add("dato", f"      I = {num(intensidad_mmh, 1)} mm/h")
    add("sep")
    add("sub", "  Caudal a evacuar (metodo racional)")
    add("formula", "      " + mk.sub("Q", "bi") + " = "
        + mk.frac(mk.sub("S", "ta") + " · I", "1000 · 3600") + "   " + U_M3S)
    add("nota", "      Sta = superficie de evacuacion acumulada [m2].")
    add("sep")
    add("sub", "  Capacidad del conductal (Manning, seccion llena)")
    add("formula", "      A = " + mk.frac("π · " + mk.sup("d", "2"), "4")
        + "     P = π · d     R = " + mk.frac("d", "4"))
    add("formula", "      V = " + mk.frac("1", "n") + " · "
        + mk.sup("R", mk.frac("2", "3")) + " · " + mk.sup("S", mk.frac("1", "2")))
    add("formula", "      " + mk.sub("Q", "c") + " = cantidad · V · A")


def _bloque_tramo(add, seccion, r: ResultadoTramo, idx, intensidad_mmh):
    nombre = r.nombre or f"Tramo {idx}"
    seccion(f"CONDUCTAL - {nombre.upper()}")

    add("sub", "  Superficie de evacuacion")
    ai = r.detalle["ancho_influencia"]
    li = r.detalle["largo_influencia"]
    add("formula", "      " + mk.sub("S", "ti") + " = " + mk.sub("a", "i")
        + " · " + mk.sub("L", "i"))
    add("calculo", f"      " + mk.sub("S", "ti") + f" = {num(ai)} · {num(li)}"
        f" = {num(r.superficie_tramo, 2)} " + U_M2)
    add("dato", f"      Superficie acumulada Sta = {num(r.superficie_acumulada, 2)} "
                + "m²")
    add("sep")

    add("sub", "  Caudal a evacuar (racional)")
    add("calculo", "      " + mk.sub("Q", "bi") + " = "
        + mk.frac(f"{num(r.superficie_acumulada, 2)} · {num(intensidad_mmh, 1)}",
                  "1000 · 3600"))
    add("resultado", "      " + mk.sub("Q", "bi")
        + f" = {num(r.caudal_evacuar, 5)} " + U_M3S
        + f"  ({num(r.caudal_evacuar * 1000, 2)} " + U_LS + ")")
    add("sep")

    add("sub", "  Conductal adoptado")
    auto = r.detalle.get("auto_diametro")
    nota_d = "  (menor comercial que verifica)" if auto else ""
    add("dato", f"      Diametro D = {num(r.diametro_mm, 0)} mm{nota_d}")
    if r.cantidad > 1:
        add("dato", f"      Cantidad de conductales = {r.cantidad}")
    add("dato", f"      Pendiente S = {num(r.pendiente, 4)} m/m   "
                f"n = {num(r.n, 3)}")
    add("sep")

    add("sub", "  Geometria y capacidad")
    add("calculo", "      A = " + mk.frac(f"π · {num(r.diametro_mm / 1000, 3)}²", "4")
        + f" = {num(r.area, 5)} " + U_M2 + f"     R = {num(r.radio_hidraulico, 4)} m")
    add("calculo", "      V = " + mk.frac("1", num(r.n, 3)) + " · "
        + mk.sup(num(r.radio_hidraulico, 4), mk.frac("2", "3")) + " · "
        + mk.sup(num(r.pendiente, 4), mk.frac("1", "2"))
        + f" = {num(r.velocidad, 3)} " + U_MS)
    cant = f"{r.cantidad} · " if r.cantidad > 1 else ""
    add("resultado", "      " + mk.sub("Q", "c") + f" = {cant}{num(r.velocidad, 3)}"
        f" · {num(r.area, 5)} = {num(r.capacidad, 5)} " + U_M3S
        + f"  ({num(r.capacidad * 1000, 2)} " + U_LS + ")")
    add("sep")

    add("sub", "  Cotas y tapada")
    add("dato", f"      Cota inicial (invert) Ci = {num(r.cota_inicial, 3)} m")
    add("calculo", "      Cf = Ci - S · L = "
        f"{num(r.cota_inicial, 3)} - {num(r.pendiente, 4)} · {num(r.longitud)}"
        f" = {num(r.cota_final, 3)} m")
    add("dato", f"      Desnivel al inicio (Cp - Ci) = {num(r.desnivel, 3)} m")
    add("dato", f"      Tapada al inicio t = Cp - Ci - d = {num(r.tapada, 3)} m")
    if r.tapada < 0:
        add("nok", "      AVISO: tapada negativa (el cano queda por encima del")
        add("nota", "      terreno): revisar cotas de proyecto o profundizar.")
    add("sep")

    add("sub", "  Verificacion")
    ef_txt = "N/D (sin caudal de base)" if r.eficiencia == float("inf") \
        else num(r.eficiencia, 2)
    add("dato", "      Eficiencia = Qc / Qbi = "
        f"{num(r.capacidad * 1000, 2)} / {num(r.caudal_evacuar * 1000, 2)} = "
        f"{ef_txt}")
    if r.verifica:
        add("ok", f"      RESULTADO:  VERIFICA  (Ø{num(r.diametro_mm, 0)} evacua el tramo)")
    else:
        add("nok", "      RESULTADO:  NO VERIFICA  (subir diametro/pendiente,")
        add("nota", "      agregar conductal en paralelo o desdoblar la red).")
    for aviso in getattr(r, "avisos", []):
        add("nota", f"      OBSERVACION: {aviso}")


def _bloque_resumen(add, seccion, resultados):
    if not resultados:
        return
    seccion("RESUMEN DE LA RED")
    add("dato", "      Tramo    Sta[m2]   D[mm]   Qbi[l/s]   Qc[l/s]    Ef   Verif")
    add("secbar", "      " + "-" * 62)
    for i, r in enumerate(resultados, start=1):
        nombre = (r.nombre or f"T{i}")[:6]
        verif = "OK" if r.verifica else "NO"
        ef_txt = "N/D" if r.eficiencia == float("inf") else f"{r.eficiencia:>5.2f}"
        add("dato",
            f"      {nombre:<6}  {r.superficie_acumulada:>8.1f}  "
            f"{r.diametro_mm:>5.0f}  {r.caudal_evacuar * 1000:>8.2f}  "
            f"{r.capacidad * 1000:>8.2f}  {ef_txt:>5}   {verif}")


def _bloque_costos(add, seccion, resultados, precios):
    if not resultados:
        return
    resumen = resumen_costos(resultados, precios)
    seccion("COMPUTO Y PRESUPUESTO POR DIAMETRO")
    add("nota", "      Precios de referencia (editables); verificar con lista")
    add("nota", "      de precios vigente antes de presupuestar.")
    add("sep")
    add("dato", "      D[mm]    Longitud[m]    $/m         Costo[$]")
    add("secbar", "      " + "-" * 50)
    for d, e in resumen["por_diametro"].items():
        precio = "-" if e["precio"] is None else f"{e['precio']:>9.2f}"
        costo = "-" if e["precio"] is None else f"{e['costo']:>12.2f}"
        add("dato", f"      {d:>5.0f}   {e['longitud']:>10.2f}   {precio}   {costo}")
    add("secbar", "      " + "-" * 50)
    add("resultado", f"      Longitud total = {num(resumen['longitud_total'], 2)} m"
        f"    Costo total = $ {num(resumen['costo_total'], 2)}")
    if resumen["sin_precio"]:
        faltan = ", ".join(f"{d:.0f}" for d in resumen["sin_precio"])
        add("nok", f"      Sin precio cargado (no sumados): Ø{faltan} mm")
