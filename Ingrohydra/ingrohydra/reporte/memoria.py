"""
Memoria de calculo del modulo de canales.

Documenta, para cada magnitud, el **desarrollo completo**: la formula, la
sustitucion de valores y el resultado, con una breve justificacion de su
origen fisico. La memoria se arma como una lista de segmentos etiquetados
(`memoria_segmentos`), de modo que:

  - `memoria_canal(...)`      -> texto plano (para exportar a .txt).
  - `memoria_segmentos(...)`  -> lista (etiqueta, texto) para render con estilo
                                 en la interfaz.

Las lineas de ecuacion (etiquetas 'formula', 'calculo', 'resultado') se
escriben con el marcado matematico de `mathmarkup` (fracciones, superindices,
subindices), que la GUI dibuja como notacion matematica real y el exportador
convierte a texto plano.

Los valores numericos se muestran con **hasta 3 decimales** (`num`).
"""

from __future__ import annotations

import math

from ..core.lluvia import AportePluvial
from ..core.cubierta import Cubierta
from ..datos import intensidad_lluvia as datos_lluvia
from ..procedimientos import canales
from ..procedimientos.canales import ResultadoCanal
from . import mathmarkup as mk


_TITULOS = {
    "rectangular": "CANAL RECTANGULAR",
    "trapezoidal": "CANAL TRAPEZOIDAL",
    "circular": "CANAL CIRCULAR",
}

ANCHO = 70

# Etiquetas cuyo texto es marcado matematico (ver mathmarkup).
MATH_TAGS = {"formula", "calculo", "resultado"}

# Unidades como marcado matematico (fracciones / superindices).
U_M2 = mk.sup("m", "2")
U_M3 = mk.sup("m", "3")
U_INT = mk.frac("lts", "min·" + U_M2)          # lts/(min·m2)
U_LMIN = mk.frac("lts", "min")
U_LS = mk.frac("lts", "s")
U_M3S = mk.frac(U_M3, "s")
U_MS = mk.frac("m", "s")
U_MM = mk.frac("m", "m")


def num(x: float, dec: int = 3) -> str:
    """Formatea con hasta `dec` decimales, sin ceros ni punto sobrantes."""
    s = f"{x:.{dec}f}"
    if "." in s:
        s = s.rstrip("0").rstrip(".")
    return s or "0"


def texto_eficiencia(ef: float) -> str:
    """Eficiencia (capacidad / caudal) con 2 decimales; "N/D" si no hay caudal que evacuar (eficiencia infinita).
    La usan las tablas, los esquemas y las memorias, para que las tres digan lo mismo."""
    return "N/D" if ef == float("inf") else f"{ef:.2f}"


# ----------------------------------------------------------------- API publica
def memoria_canal(res: ResultadoCanal,
                  aporte: AportePluvial | None = None,
                  n_tramos: int = 1,
                  cubierta: Cubierta | None = None,
                  identificacion: dict | None = None,
                  localidad: str | None = None) -> str:
    """Memoria de calculo en texto plano (para exportar)."""
    lineas = []
    for tag, texto in memoria_segmentos(res, aporte, n_tramos, cubierta,
                                        identificacion, localidad):
        lineas.append(mk.to_plain(texto) if tag in MATH_TAGS else texto)
    return "\n".join(lineas)


def memoria_segmentos(res: ResultadoCanal,
                      aporte: AportePluvial | None = None,
                      n_tramos: int = 1,
                      cubierta: Cubierta | None = None,
                      identificacion: dict | None = None,
                      localidad: str | None = None
                      ) -> list[tuple[str, str]]:
    """Memoria como lista de segmentos (etiqueta, texto).

    Etiquetas: 'bar', 'titulo', 'secbar', 'seccion', 'sep', 'dato', 'sub',
    'formula', 'calculo', 'resultado', 'nota', 'ok', 'nok'. Las de MATH_TAGS
    llevan marcado matematico.
    """
    seg: list[tuple[str, str]] = []
    add = lambda tag, txt="": seg.append((tag, txt))

    def seccion(nombre: str) -> None:
        add("sep")
        add("secbar", "-" * ANCHO)
        add("seccion", " " + nombre)
        add("secbar", "-" * ANCHO)

    titulo = (f"INGROHYDRA  -  MEMORIA DE CALCULO  -  "
              f"{_TITULOS.get(res.tipo, res.tipo.upper())}")
    add("bar", "=" * ANCHO)
    add("titulo", titulo.center(ANCHO))
    add("bar", "=" * ANCHO)

    if identificacion:
        add("sep")
        for etiqueta, valor in identificacion.items():
            if valor:
                add("dato", f"  {etiqueta:.<22}: {valor}")

    caudal_evacuar_tramo = _bloque_aporte(add, seccion, aporte, n_tramos,
                                          cubierta, localidad)
    _bloque_geometria(add, seccion, res)
    _bloque_hidraulica(add, seccion, res)
    _bloque_verificacion(add, seccion, res, caudal_evacuar_tramo, n_tramos)

    add("sep")
    add("bar", "=" * ANCHO)
    return seg


# ------------------------------------------------------------ bloques de calculo
def _cita_localidad(add, localidad):
    """Cita la localidad y la fuente de la intensidad de diseno adoptada."""
    if not localidad:
        return
    try:
        d = datos_lluvia.datos(localidad)
    except KeyError:
        return
    dur = datos_lluvia.DURACION_DISENO
    imin, imax = d.rango(dur)
    add("nota", f"      Localidad: {d.localidad}  "
                f"(prov. {d.provincia} - region {d.region})")
    add("nota", f"      Fuente: curva IDF, T = {datos_lluvia.RETORNO_ANOS} anos, "
                f"duracion {dur} min")
    add("nota", f"      Rango: {num(imin, 0)}-{num(imax, 0)} mm/h; "
                f"se adopta el extremo superior (conservador).")
    if d.estimado:
        add("nota", "      Valor ESTIMADO por analogia climatica regional (no es")
        add("nota", "      dato oficial): verificar con la curva IDF de la estacion")
        add("nota", "      mas proxima (INA / DNV / SMN) antes del proyecto ejecutivo.")
    else:
        add("nota", "      Dato representativo INA / DNV / SMN; para proyecto "
                    "ejecutivo usar")
        add("nota", "      la curva IDF de la estacion mas proxima.")


def _bloque_aporte(add, seccion, aporte, n_tramos, cubierta, localidad=None):
    if aporte is None:
        return None
    seccion("APORTE PLUVIAL A EVACUAR")
    add("nota", "  Metodo racional: el agua caida sobre el area de influencia")
    add("nota", "  se convierte en caudal.")
    add("sep")

    add("sub", "  Intensidad de diseno")
    add("nota", f"      I = {num(aporte.intensidad_mmh, 1)} mm/h "
                f"(intensidad de lluvia de diseno)")
    _cita_localidad(add, localidad)
    add("formula", "      i = " + mk.frac("I", "60"))
    add("calculo", "      i = " + mk.frac(num(aporte.intensidad_mmh, 1), "60")
        + f" = {num(aporte.intensidad_lmin_m2)} " + U_INT)
    add("sep")

    add("sub", "  Area de influencia")
    if cubierta is not None:
        add("formula", "      A = largo · ancho")
        add("calculo",
            f"      A = {num(cubierta.largo_faldon)} · "
            f"{num(cubierta.ancho_faldon)} = {num(aporte.area_m2)} " + U_M2)
    else:
        add("dato", f"      A = {num(aporte.area_m2)} m²   (ingresada directamente)")
    if aporte.coef_escurrimiento != 1.0:
        add("dato", f"      C = {num(aporte.coef_escurrimiento, 2)}"
                    f"   (coef. de escurrimiento)")
    else:
        add("nota", "      C = 1   (superficie impermeable, cubierta)")
    add("sep")

    add("sub", "  Caudal recolectado total")
    add("formula", "      Q = i · A · C")
    c_txt = "" if aporte.coef_escurrimiento == 1.0 \
        else f" · {num(aporte.coef_escurrimiento, 2)}"
    add("calculo",
        f"      Q = {num(aporte.intensidad_lmin_m2)} · {num(aporte.area_m2)}"
        f"{c_txt} = {num(aporte.caudal_lmin, 2)} " + U_LMIN)
    add("resultado", "      Q = " + mk.frac(num(aporte.caudal_lmin, 2), "60000")
        + f" = {num(aporte.caudal_m3s)} " + U_M3S)

    if n_tramos > 1:
        q_tramo = aporte.caudal_m3s / n_tramos
        add("sep")
        add("sub", "  Caudal por tramo (bajada)")
        add("nota", f"      El area se reparte en {n_tramos} tramos "
                    f"(una bajada por tramo).")
        add("formula", "      " + mk.sub("Q", "tramo") + " = "
            + mk.frac("Q", mk.sub("n", "tramos")))
        add("resultado", "      " + mk.sub("Q", "tramo") + " = "
            + mk.frac(num(aporte.caudal_m3s), str(n_tramos))
            + f" = {num(q_tramo)} " + U_M3S)
        return q_tramo
    return aporte.caudal_m3s


def _bloque_geometria(add, seccion, res):
    seccion("GEOMETRIA DE LA SECCION")
    d = res.detalle
    if res.tipo == "rectangular":
        _geom_rectangular(add, res, d)
    elif res.tipo == "trapezoidal":
        _geom_trapezoidal(add, res, d)
    elif res.tipo == "circular":
        _geom_circular(add, res, d)


def _geom_rectangular(add, res, d):
    add("sub", "  Medidas de la canaleta")
    add("dato", f"      Base b .................: {num(d['base'])} m")
    add("dato", f"      Altura pared izquierda .: {num(d['altura_izq'])} m")
    add("dato", f"      Altura pared derecha ...: {num(d['altura_der'])} m")
    if d.get("pestana_izq") or d.get("pestana_der"):
        add("dato",
            f"      Pestanas de fijacion ...: {num(d['pestana_izq'])} (izq) + "
            f"{num(d['pestana_der'])} (der) m")
    add("sep")

    fc = d.get("factor_capacidad")
    if fc is not None:
        hmin = min(d["altura_izq"], d["altura_der"])
        fs = 1.0 / fc if fc else float("inf")
        add("sub", "  Tirante de diseno")
        add("nota", "      La canaleta no trabaja llena: el factor de capacidad")
        add("nota", "      fija que fraccion de la pared mas baja ocupa el agua.")
        add("formula", "      y = factor · min(" + mk.sub("altura", "izq")
            + ", " + mk.sub("altura", "der") + ")")
        add("calculo",
            f"      y = {num(fc, 2)} · {num(hmin)} = {num(d['tirante'])} m")
        add("nota", f"      factor de capacidad = {fc * 100:.0f}%  "
                    f"(factor de seguridad {fs:.2f})")
        add("dato", f"      Revancha (borde libre) = {num(hmin)} - "
                    f"{num(d['tirante'])} = "
                    f"{num(d.get('revancha', hmin - d['tirante']))} m")
    else:
        add("dato", f"      Tirante y ..............: {num(d['tirante'])} m")
    add("sep")

    add("sub", "  Area hidraulica y perimetro mojado")
    add("formula", "      A = b · y")
    add("calculo",
        f"      A = {num(d['base'])} · {num(d['tirante'])} = "
        f"{num(res.area, 4)} " + U_M2)
    add("formula", "      P = b + 2 · y")
    add("calculo",
        f"      P = {num(d['base'])} + 2 · {num(d['tirante'])} = "
        f"{num(res.perimetro)} m")
    add("sep")

    add("sub", "  Desarrollo de chapa a plegar")
    add("nota", "      Longitud total de chapa desplegada (paredes + base +")
    add("nota", "      pestanas), para el corte y plegado.")
    add("formula", "      D = " + mk.sub("pestana", "izq") + " + "
        + mk.sub("altura", "izq") + " + b + " + mk.sub("altura", "der")
        + " + " + mk.sub("pestana", "der"))
    add("calculo",
        f"      D = {num(d['pestana_izq'])} + {num(d['altura_izq'])} + "
        f"{num(d['base'])} + {num(d['altura_der'])} + {num(d['pestana_der'])}")
    add("resultado", f"      D = {num(res.desarrollo)} m")
    _aprovechamiento_chapa(add, res.desarrollo)


def _aprovechamiento_chapa(add, desarrollo):
    if desarrollo <= 0:
        return
    ok, ideal, piezas = canales.aprovecha_chapa(desarrollo)
    ancho = canales.ANCHO_CHAPA_COMERCIAL
    if ok:
        add("nota", f"      Aprovecha la chapa comercial de {num(ancho, 2)} m: "
                    f"{piezas} pieza(s) por chapa.")
    else:
        add("nok", f"      AVISO: D no modula la chapa comercial de "
                   f"{num(ancho, 2)} m.")
        add("nota", f"      Ancho sugerido mas proximo: {num(ideal)} m "
                    f"({piezas} piezas por chapa).")


def _geom_trapezoidal(add, res, d):
    add("sub", "  Medidas de la seccion")
    add("dato", f"      Base b .................: {num(d['base'])} m")
    add("dato", f"      Ancho superior T .......: {num(d['ancho_superior'])} m")
    altura = d.get("altura")
    if altura is not None:
        add("dato", f"      Altura del canal .......: {num(altura)} m")
    add("sep")

    fc = d.get("factor_capacidad")
    if fc is not None and altura is not None:
        fs = 1.0 / fc if fc else float("inf")
        add("sub", "  Talud derivado de la geometria")
        add("nota", "      El talud sale del contorno total del canal (no del")
        add("nota", "      tirante), midiendo el ancho superior a la altura plena.")
        add("formula", "      Z = " + mk.frac("T - b", "2 · altura"))
        add("calculo", "      Z = "
            + mk.frac(f"{num(d['ancho_superior'])} - {num(d['base'])}",
                      f"2 · {num(altura)}")
            + f" = {num(d['talud'])}")
        add("sep")
        add("sub", "  Tirante de diseno")
        add("formula", "      y = factor · altura")
        add("calculo",
            f"      y = {num(fc, 2)} · {num(altura)} = {num(d['tirante'])} m")
        add("nota", f"      factor de capacidad = {fc * 100:.0f}%  "
                    f"(factor de seguridad {fs:.2f})")
        add("dato", f"      Revancha (borde libre) = {num(altura)} - "
                    f"{num(d['tirante'])} = {num(altura - d['tirante'])} m")
        if d.get("ancho_a_agua") is not None:
            add("dato", f"      Ancho a nivel de agua (b + 2·Z·y) = "
                        f"{num(d['ancho_a_agua'])} m")
    else:
        add("dato", f"      Talud Z ................: {num(d['talud'])}")
        add("dato", f"      Tirante y ..............: {num(d['tirante'])} m")
    add("sep")

    add("sub", "  Area hidraulica y perimetro mojado")
    add("formula", "      A = (b + Z · y) · y")
    add("calculo",
        f"      A = ({num(d['base'])} + {num(d['talud'])} · {num(d['tirante'])})"
        f" · {num(d['tirante'])} = {num(res.area, 4)} " + U_M2)
    add("formula", "      P = b + 2 · y · " + mk.sqrt("1 + " + mk.sup("Z", "2")))
    add("calculo",
        f"      P = {num(d['base'])} + 2 · {num(d['tirante'])} · "
        + mk.sqrt("1 + " + mk.sup(num(d['talud']), "2"))
        + f" = {num(res.perimetro)} m")


def _geom_circular(add, res, d):
    theta_g = d["theta_grados"]
    theta_r = math.radians(theta_g)
    sen = math.sin(theta_r)
    sen_txt = f"({num(sen)})" if sen < 0 else num(sen)
    add("sub", "  Medidas de la seccion")
    add("dato", f"      Diametro D .............: {num(d['diametro'])} m")
    add("dato", f"      Grado de llenado y/D ...: {num(d['grado_llenado'], 2)}")
    add("dato", f"      Tirante y (= y/D · D) ..: {num(d['tirante'])} m")
    add("sep")

    add("sub", "  Angulo mojado")
    add("nota", "      Se deriva del grado de llenado para garantizar")
    add("nota", "      consistencia fisica entre tirante y arco mojado.")
    add("formula", "      θ = 2 · arccos(1 - 2 · " + mk.frac("y", "D") + ")")
    add("calculo",
        f"      θ = 2 · arccos(1 - 2 · {num(d['grado_llenado'], 2)}) = "
        f"{num(theta_g, 1)}°  ({num(theta_r)} rad)")
    add("sep")

    add("sub", "  Area hidraulica y perimetro mojado")
    add("formula", "      A = " + mk.frac("(θ - sen θ) · " + mk.sup("D", "2"), "8"))
    add("calculo", "      A = "
        + mk.frac(f"({num(theta_r)} - {sen_txt}) · " + mk.sup(num(d['diametro']), "2"),
                  "8")
        + f" = {num(res.area, 4)} " + U_M2)
    add("formula", "      P = " + mk.frac("θ · D", "2"))
    add("calculo", "      P = "
        + mk.frac(f"{num(theta_r)} · {num(d['diametro'])}", "2")
        + f" = {num(res.perimetro)} m")


def _bloque_hidraulica(add, seccion, res):
    seccion("HIDRAULICA (ecuacion de Manning)")
    d = res.detalle
    add("nota", "      Formula de Manning (sistema metrico, coeficiente 1.0;")
    add("nota", "      Chow, Hidraulica de Canales Abiertos):")
    add("formula", "      Q = " + mk.frac("1", "n") + " · A · "
        + mk.sup("R", mk.frac("2", "3")) + " · " + mk.sup("S", mk.frac("1", "2")))
    add("sep")

    add("sub", "  Datos de partida")
    add("dato", f"      Pendiente S ............: {num(d['pendiente'], 4)} m/m")
    add("dato", f"      Coef. de Manning n .....: {num(d['n'], 3)}")
    add("sep")

    add("sub", "  Radio hidraulico")
    add("formula", "      R = " + mk.frac("A", "P"))
    add("calculo", "      R = " + mk.frac(num(res.area, 4), num(res.perimetro))
        + f" = {num(res.radio_hidraulico, 4)} m")
    add("sep")

    add("sub", "  Velocidad media")
    add("formula", "      V = " + mk.frac("1", "n") + " · "
        + mk.sup("R", mk.frac("2", "3")) + " · " + mk.sup("S", mk.frac("1", "2")))
    add("calculo", "      V = " + mk.frac("1", num(d['n'], 3)) + " · "
        + mk.sup(num(res.radio_hidraulico, 4), mk.frac("2", "3")) + " · "
        + mk.sup(num(d['pendiente'], 4), mk.frac("1", "2")))
    add("resultado", f"      V = {num(res.velocidad)} " + U_MS)
    add("sep")

    add("sub", "  Caudal que transporta el canal")
    factor = d.get("factor", 1.0)
    if factor != 1.0:
        fs = 1.0 / factor if factor else float("inf")
        add("nota", f"      Se aplica factor de capacidad {factor * 100:.0f}% "
                    f"(seguridad {fs:.2f}).")
        add("formula", "      Q = factor · V · A")
        add("calculo",
            f"      Q = {num(factor, 2)} · {num(res.velocidad)} · "
            f"{num(res.area, 4)}")
    else:
        add("formula", "      Q = V · A")
        add("calculo",
            f"      Q = {num(res.velocidad)} · {num(res.area, 4)}")
    add("resultado", f"      Q = {num(res.caudal, 4)} " + U_M3S
        + f"   ({num(res.caudal * 1000, 2)} " + U_LS + ")")


def _bloque_verificacion(add, seccion, res, caudal_evacuar_tramo, n_tramos):
    if caudal_evacuar_tramo is None:
        return
    seccion("VERIFICACION")
    ok = res.caudal >= caudal_evacuar_tramo
    ref = "por tramo" if n_tramos > 1 else "total"
    add("nota", "      El canal verifica si su capacidad supera al caudal a")
    add("nota", f"      evacuar ({ref}):  Q_canal >= Q_evacuar.")
    add("sep")
    add("calculo", "      " + mk.sub("Q", "canal")
        + f" = {num(res.caudal, 4)} " + U_M3S)
    add("calculo", "      " + mk.sub("Q", "evacuar")
        + f" = {num(caudal_evacuar_tramo, 4)} " + U_M3S)
    holgura = res.caudal - caudal_evacuar_tramo
    if caudal_evacuar_tramo > 0:
        rel = res.caudal / caudal_evacuar_tramo
        add("dato", f"      Holgura = {holgura:+.4f} m³/s   "
                    f"(capacidad = {rel * 100:.0f}% del caudal a evacuar)")
    add("sep")
    if ok:
        add("ok", "      RESULTADO:  VERIFICA  (ok)")
    else:
        add("nok", "      RESULTADO:  NO VERIFICA")
