"""
Memoria de calculo de las bajantes pluviales verticales.

Documenta el dimensionado de la bajante de cada tramo con el mismo formato que
la memoria de canales (`reporte.memoria`): para cada magnitud, formula ->
sustitucion -> resultado, con la justificacion fisica. La bajante se calcula
por flujo anular (ecuacion de Wyly-Eaton, EN 12056-3); ver `core.bajante`.

  - `memoria_bajantes(...)`      -> texto plano (para exportar a .txt).
  - `memoria_bajantes_segmentos(...)`  -> lista (etiqueta, texto) para la GUI.
"""

from __future__ import annotations

from ..core import bajante as _bajante
from ..procedimientos.bajantes import ResultadoBajante
from . import mathmarkup as mk
from .memoria import num, texto_eficiencia, ANCHO, MATH_TAGS, U_LS, U_M3S


def memoria_bajantes(resultados: list[ResultadoBajante],
                     factor_llenado: float = _bajante.FACTOR_LLENADO_DEFECTO,
                     rugosidad_mm: float = _bajante.RUGOSIDAD_DEFECTO_MM,
                     identificacion: dict | None = None) -> str:
    """Memoria de calculo de las bajantes en texto plano (para exportar)."""
    lineas = []
    for tag, texto in memoria_bajantes_segmentos(resultados, factor_llenado,
                                                 rugosidad_mm, identificacion):
        lineas.append(mk.to_plain(texto) if tag in MATH_TAGS else texto)
    return "\n".join(lineas)


def memoria_bajantes_segmentos(resultados: list[ResultadoBajante],
                               factor_llenado: float = _bajante.FACTOR_LLENADO_DEFECTO,
                               rugosidad_mm: float = _bajante.RUGOSIDAD_DEFECTO_MM,
                               identificacion: dict | None = None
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
                   "BAJANTES PLUVIALES").center(ANCHO))
    add("bar", "=" * ANCHO)

    if identificacion:
        add("sep")
        for etiqueta, valor in identificacion.items():
            if valor:
                add("dato", f"  {etiqueta:.<22}: {valor}")

    _bloque_metodo(add, seccion, factor_llenado, rugosidad_mm)
    for i, r in enumerate(resultados, start=1):
        _bloque_tramo(add, seccion, r, i, factor_llenado, rugosidad_mm)
    _bloque_resumen(add, seccion, resultados)

    add("sep")
    add("bar", "=" * ANCHO)
    return seg


# ---------------------------------------------------------------- bloques
def _bloque_metodo(add, seccion, f, k_b):
    seccion("METODO: FLUJO ANULAR (WYLY-EATON, EN 12056-3)")
    add("nota", "      Una bajante vertical no trabaja a seccion llena: el agua")
    add("nota", "      cae adherida a la pared con un nucleo de aire al centro")
    add("nota", "      (flujo anular). La capacidad se limita a un factor de")
    add("nota", "      llenado f = a/A que deja pasar el aire y evita sifonar.")
    add("sep")
    add("sub", "  Ecuacion de capacidad de la bajante")
    add("formula", "      " + mk.sub("Q", "RWP") + " = 2.5·"
        + mk.sup("10", "-4") + " · " + mk.sup("k", "-1/6") + " · "
        + mk.sup("d", "8/3") + " · " + mk.sup("f", "5/3") + "   " + U_LS)
    add("nota", "      d = diametro interno [mm];  k = rugosidad de pared [mm];")
    add("nota", "      f = factor de llenado a/A [-];  Q en lts/s.")
    add("sep")
    add("sub", "  Datos de partida")
    add("dato", f"      Factor de llenado f ....: {num(f, 2)}")
    for valor, texto in _bajante.FACTORES_RECOMENDADOS:
        marca = "  <-- adoptado" if abs(valor - f) < 1e-9 else ""
        add("nota", f"        f = {num(valor, 2)}: {texto}{marca}")
    add("dato", f"      Rugosidad de pared k ...: {num(k_b, 2)} mm  (PVC, EN 12056-3)")


def _bloque_tramo(add, seccion, r: ResultadoBajante, idx, f, k_b):
    nombre = r.tramo or f"Tramo {idx}"
    seccion(f"BAJANTE - {nombre.upper()}")

    add("sub", "  Caudal a evacuar del tramo")
    add("dato", f"      Q a evacuar = {num(r.aporte_m3s, 4)} m³/s"
                f"  ({num(r.detalle['aporte_ls'], 2)} l/s)")
    add("sep")

    add("sub", "  Diametro interno teorico minimo")
    add("nota", "      Se despeja d de la ecuacion de capacidad:")
    add("formula", "      d = " + mk.sup(
        "( " + mk.frac("Q", "2.5·" + mk.sup("10", "-4") + "·"
                       + mk.sup("k", "-1/6") + "·" + mk.sup("f", "5/3")) + " )",
        "3/8"))
    add("resultado",
        f"      d = {num(r.detalle['diametro_teorico_mm'], 1)} mm")
    add("sep")

    add("sub", "  Diametro comercial adoptado")
    add("nota", "      Se toma el menor diametro comercial de PVC cuyo interno")
    add("nota", "      supera al teorico.")
    add("dato", f"      Nominal Ø{r.nominal}  (interno d = {num(r.diametro_mm, 1)} mm)")
    add("sep")

    add("sub", "  Capacidad de la bajante adoptada")
    add("calculo", "      " + mk.sub("Q", "RWP") + " = 2.5·"
        + mk.sup("10", "-4") + " · " + mk.sup(num(k_b, 2), "-1/6") + " · "
        + mk.sup(num(r.diametro_mm, 1), "8/3") + " · "
        + mk.sup(num(f, 2), "5/3"))
    add("resultado", "      " + mk.sub("Q", "RWP")
        + f" = {num(r.detalle['capacidad_ls'], 2)} " + U_LS
        + f"  ({num(r.capacidad_m3s, 4)} " + U_M3S + ")")
    add("sep")

    add("sub", "  Verificacion")
    ef = r.eficiencia
    add("dato", f"      Eficiencia = capacidad / aporte = "
                f"{num(r.detalle['capacidad_ls'], 2)} / "
                f"{num(r.detalle['aporte_ls'], 2)} = "
                + ("N/D (sin aporte)" if ef == float("inf") else num(ef, 2)))
    if r.verifica:
        add("ok", f"      RESULTADO:  VERIFICA  (Ø{r.nominal} evacua el tramo)")
    else:
        add("nok", "      RESULTADO:  NO VERIFICA  (ningun diametro alcanza:")
        add("nota", "      subdividir el tramo/agregar bajada o revisar f).")


def _bloque_resumen(add, seccion, resultados):
    if not resultados:
        return
    seccion("RESUMEN DE BAJANTES")
    add("dato", "      Tramo         Aporte[l/s]   Bajante   Cap.[l/s]   Ef.   Verif.")
    add("secbar", "      " + "-" * 62)
    for i, r in enumerate(resultados, start=1):
        nombre = (r.tramo or f"Tramo {i}")[:12]
        verif = "OK" if r.verifica else "NO"
        add("dato",
            f"      {nombre:<12}  {r.detalle['aporte_ls']:>9.2f}   "
            f"Ø{r.nominal:<6}  {r.detalle['capacidad_ls']:>8.2f}   "
            f"{texto_eficiencia(r.eficiencia):>4}   {verif}")
