"""
Memoria de calculo de la red de conductales pluviales.

Mismo formato que la memoria de canales (`reporte.memoria`): para cada
magnitud, formula -> sustitucion -> resultado, con la justificacion fisica. El
conductal se calcula a seccion llena por Manning y el caudal a evacuar por el
metodo racional sobre la superficie acumulada (ver `core.conductal` y
`procedimientos.conductales`).

  - `memoria_conductales_segmentos(...)`  -> lista (etiqueta, texto) para la GUI.
"""

from __future__ import annotations

from ..procedimientos.conductales import ResultadoTramo, resumen_costos
from . import mathmarkup as mk
from .memoria import Escritor, num, texto_eficiencia, U_M2, U_LS, U_M3S, U_MS


def memoria_conductales_segmentos(resultados: list[ResultadoTramo],
                                  intensidad_mmh: float,
                                  precios: dict[float, float] | None = None
                                  ) -> list[tuple[str, str]]:
    """Memoria como lista de segmentos (etiqueta, texto)."""
    add = Escritor("Red de conductales")
    seccion = add.seccion

    _bloque_metodo(add, seccion, intensidad_mmh)
    for i, r in enumerate(resultados, start=1):
        _bloque_tramo(add, seccion, r, i, intensidad_mmh)
    _bloque_resumen(add, seccion, resultados)
    _bloque_costos(add, seccion, resultados, precios)

    return add.segmentos


# ---------------------------------------------------------------- bloques
def _bloque_metodo(add, seccion, intensidad_mmh):
    seccion("Método: racional + Manning a sección llena")
    add("nota", "      La red se recorre tramo a tramo acumulando la superficie")
    add("nota", "      de evacuación aguas abajo. En cada tramo se compara la")
    add("nota", "      capacidad del caño lleno (Manning) con el caudal a evacuar")
    add("nota", "      acumulado (método racional).")
    add("sep")
    add("sub", "  Intensidad de diseño")
    add("dato", f"      I = {num(intensidad_mmh, 1)} mm/h")
    add("sep")
    add("sub", "  Caudal a evacuar (método racional)")
    add("formula", "      " + mk.sub("Q", "bi") + " = "
        + mk.frac(mk.sub("S", "ta") + " · I", "1000 · 3600") + "   " + U_M3S)
    add("nota", "      Sta = superficie de evacuación acumulada [m²].")
    add("sep")
    add("sub", "  Capacidad del conductal (Manning, sección llena)")
    add("formula", "      A = " + mk.frac("π · " + mk.sup("d", "2"), "4")
        + "     P = π · d     R = " + mk.frac("d", "4"))
    add("formula", "      V = " + mk.frac("1", "n") + " · "
        + mk.sup("R", mk.frac("2", "3")) + " · " + mk.sup("S", mk.frac("1", "2")))
    add("formula", "      " + mk.sub("Q", "c") + " = cantidad · V · A")


def _bloque_tramo(add, seccion, r: ResultadoTramo, idx, intensidad_mmh):
    nombre = r.nombre or f"Tramo {idx}"
    seccion(f"Conductal - {nombre}")

    add("sub", "  Superficie de evacuación")
    ai = r.detalle["ancho_influencia"]
    li = r.detalle["largo_influencia"]
    add("formula", "      " + mk.sub("S", "ti") + " = " + mk.sub("a", "i")
        + " · " + mk.sub("L", "i"))
    add("calculo", "      " + mk.sub("S", "ti") + f" = {num(ai)} · {num(li)}"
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
    add("dato", f"      Diámetro D = {num(r.diametro_mm, 0)} mm{nota_d}")
    if r.cantidad > 1:
        add("dato", f"      Cantidad de conductales = {r.cantidad}")
    add("dato", f"      Pendiente S = {num(r.pendiente, 4)} m/m   "
                f"n = {num(r.n, 3)}")
    add("sep")

    add("sub", "  Geometría y capacidad")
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
        add("nok", "      AVISO: tapada negativa (el caño queda por encima del")
        add("nota", "      terreno): revisar cotas de proyecto o profundizar.")
    add("sep")

    add("sub", "  Verificación")
    add("dato", "      Eficiencia = Qc / Qbi = "
        f"{num(r.capacidad * 1000, 2)} / {num(r.caudal_evacuar * 1000, 2)} = "
        f"{texto_eficiencia(r.eficiencia)}")
    if r.verifica:
        add("ok", f"      RESULTADO:  VERIFICA  (Ø{num(r.diametro_mm, 0)} evacua el tramo)")
    else:
        add("nok", "      RESULTADO:  NO VERIFICA  (subir diámetro/pendiente,")
        add("nota", "      agregar conductal en paralelo o desdoblar la red).")
    for aviso in getattr(r, "avisos", []):
        add("nota", f"      OBSERVACIÓN: {aviso}")


def _bloque_resumen(add, seccion, resultados):
    if not resultados:
        return
    seccion("Resumen de la red")
    add.tabla([["Tramo", "Sta [m²]", "Ø [mm]", "Qbi [l/s]", "Qc [l/s]", "Eficiencia", "Verifica"]]
              + [[r.nombre or f"Tramo {i}", f"{r.superficie_acumulada:.1f}", f"{r.diametro_mm:.0f}",
                  f"{r.caudal_evacuar * 1000:.2f}", f"{r.capacidad * 1000:.2f}", texto_eficiencia(r.eficiencia),
                  "OK" if r.verifica else "NO"] for i, r in enumerate(resultados, start=1)])


def _bloque_costos(add, seccion, resultados, precios):
    if not resultados:
        return
    resumen = resumen_costos(resultados, precios)
    con_precios = resumen["costo_total"] > 0
    seccion("Cómputo y presupuesto por diámetro" if con_precios else "Cómputo por diámetro")
    if con_precios:
        add("nota", "      Precios cargados por el usuario.")
        filas = [["Ø [mm]", "Metros de caño", "Precio [$/m]", "Costo [$]"]]
        filas += [[f"{d:.0f}", f"{e['longitud']:.2f}"]
                  + (["—", "—"] if e["precio"] is None else [f"{e['precio']:.2f}", f"{e['costo']:.2f}"])
                  for d, e in resumen["por_diametro"].items()]
    else:
        filas = [["Ø [mm]", "Metros de caño"]]
        filas += [[f"{d:.0f}", f"{e['longitud']:.2f}"] for d, e in resumen["por_diametro"].items()]
    add.tabla(filas)
    add("resultado", f"      Longitud total = {num(resumen['longitud_total'], 2)} m"
        + (f"    Costo total = $ {num(resumen['costo_total'], 2)}" if con_precios else ""))
    if con_precios and resumen["sin_precio"]:
        faltan = ", ".join(f"{d:.0f}" for d in resumen["sin_precio"])
        add("nok", f"      Sin precio cargado (no sumados): Ø{faltan} mm")
