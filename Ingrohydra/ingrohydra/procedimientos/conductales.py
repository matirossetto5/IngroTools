"""
Calculo de una red de conductales pluviales por tramos (metodo racional).

Replica la hoja "Conductuales" de la planilla `PC - Pluvial.xlsx`: la red se
recorre tramo a tramo, acumulando la superficie de evacuacion aguas abajo, y en
cada tramo se compara la capacidad del cano (Manning a seccion llena, ver
`core.conductal`) con el caudal a evacuar acumulado (metodo racional).

Por tramo:

    Sti  = ancho_influencia * largo_influencia        superficie del tramo [m2]
    Sta  = suma de Sti hasta el tramo (acumulada)      [m2]
    Qbi  = Sta * I / (1000 * 3600)                     caudal a evacuar [m3/s]
    A    = pi*d^2/4      P = pi*d      R = d/4          seccion llena
    V    = (1/n)*R^(2/3)*S^(1/2)                        [m/s]
    Qc   = cantidad * V * A                            capacidad [m3/s]
    Ef   = Qc / Qbi                                    eficiencia (>=1 verifica)

Cotas del cano (para la tapada):

    Cf   = Ci - pendiente * longitud                   cota final (invert) [m]
    ds   = Cp - Ci                                     desnivel al inicio [m]
    t    = Cp - Ci - d                                 tapada al inicio [m]

donde `Cp` es la cota de proyecto (terreno) al inicio del tramo y `Ci` la cota
inferior (invert) del cano al inicio. Si un tramo no trae `cota_inicial`, se
encadena con la cota final del tramo anterior (la red baja de forma continua).

NOTA sobre `t`: la planilla origen rotula esta fila como "t = Cp - Cf"
(usando la cota FINAL), pero se confirmo contra los valores de la planilla
que el resultado realmente reproducido usa la cota INICIAL menos el
diametro (`t = Cp - Ci - d`, la formula de arriba): es una decision
consciente de este puerto, no un error de tipeo (ver tambien CLAUDE.md).

La pendiente se maneja internamente como fraccion (m/m), igual que la `S` de
Manning.
"""

from __future__ import annotations
from dataclasses import dataclass, field, replace

from ..core import conductal as _conductal
from ..datos import conductales as _datos

# Criterios habituales de colectores pluviales (orientativos; ajustar al proyecto):
VELOCIDAD_MIN_MS = 0.6    # por debajo se depositan sedimentos (autolimpieza)
VELOCIDAD_MAX_MS = 5.0    # por encima hay erosion/abrasion del cano
TAPADA_MIN_M = 0.60       # recubrimiento minimo sobre el cano (sin transito pesado)


@dataclass
class TramoConductal:
    """Datos de entrada de un tramo de la red."""
    nombre: str
    longitud: float                       # Li: longitud del tramo [m]
    ancho_influencia: float               # ai: ancho de influencia [m]
    largo_influencia: float               # Li_infl: largo de influencia [m]
    diametro_mm: float | None = None      # D [mm]; None => se elige automatico
    pendiente: float = 0.01               # i: pendiente del cano [m/m]
    n: float = 0.009                      # coef. de Manning
    cantidad: int = 1                     # conductales en paralelo
    cota_proyecto: float = 0.0            # Cp: cota de terreno al inicio [m]
    cota_inicial: float | None = None     # Ci: invert al inicio [m] (o encadena)


@dataclass
class ResultadoTramo:
    """Resultado hidraulico y de verificacion de un tramo."""
    nombre: str
    longitud: float
    superficie_tramo: float               # Sti [m2]
    superficie_acumulada: float           # Sta [m2]
    diametro_mm: float                    # D adoptado [mm]
    cantidad: int
    pendiente: float                      # S [m/m]
    n: float
    area: float                           # A [m2]
    perimetro: float                      # P [m]
    radio_hidraulico: float               # R [m]
    velocidad: float                      # V [m/s]
    caudal_evacuar: float                 # Qbi [m3/s]
    capacidad: float                      # Qc [m3/s]
    eficiencia: float                     # Ef = Qc/Qbi
    verifica: bool
    cota_inicial: float                   # Ci [m]
    cota_final: float                     # Cf [m]
    desnivel: float                       # ds = Cp - Ci [m]
    tapada: float                         # t = Cp - Ci - d [m]
    detalle: dict = field(default_factory=dict)
    avisos: list = field(default_factory=list)   # observaciones (velocidad, tapada); no cambian `verifica`


def seleccionar_diametro(caudal_evacuar_m3s: float, pendiente: float, n: float,
                         cantidad: int = 1,
                         diametros_mm: list[float] | None = None
                         ) -> float:
    """Menor diametro comercial [mm] cuya capacidad cubre el caudal a evacuar.

    Si ninguno alcanza, devuelve el mayor disponible (queda a la vista que no
    verifica y hay que revisar pendiente, cantidad o desdoblar la red).
    """
    if diametros_mm is None:
        diametros_mm = _datos.diametros_comerciales()
    if not diametros_mm:
        raise ValueError("La lista de diámetros comerciales está vacía.")
    for d in sorted(diametros_mm):
        _, qc = _conductal.capacidad(d / 1000.0, pendiente, n, cantidad)
        if qc >= caudal_evacuar_m3s:
            return d
    return max(diametros_mm)


def _capacidad_interno(d_mm: float, tramo: TramoConductal) -> float:
    """Capacidad [m3/s] de un cano tomando su diametro interno en vez del nominal."""
    return _conductal.capacidad(_datos.interno_mm(d_mm) / 1000.0, tramo.pendiente, tramo.n)[1]


def calcular_tramo(tramo: TramoConductal, superficie_acumulada_m2: float,
                   intensidad_mmh: float,
                   diametros_mm: list[float] | None = None) -> ResultadoTramo:
    """Resuelve un tramo dado el area acumulada aguas arriba y la intensidad.

    `superficie_acumulada_m2` es la superficie que ya aportaba antes de este
    tramo; se le suma la superficie propia del tramo para obtener `Sta`.
    """
    sti = tramo.ancho_influencia * tramo.largo_influencia
    sta = superficie_acumulada_m2 + sti
    qbi = _conductal.caudal_racional(sta, intensidad_mmh)

    if tramo.diametro_mm is None:
        d_mm = seleccionar_diametro(qbi, tramo.pendiente, tramo.n,
                                    tramo.cantidad, diametros_mm)
    else:
        d_mm = tramo.diametro_mm

    sec = _conductal.seccion_llena(d_mm / 1000.0)
    v, qc = _conductal.capacidad(d_mm / 1000.0, tramo.pendiente, tramo.n,
                                 tramo.cantidad)
    ef = qc / qbi if qbi > 0 else float("inf")

    if tramo.cota_inicial is None:
        raise ValueError(
            "El primer tramo requiere una cota inicial definida "
            f"(tramo '{tramo.nombre}' no trae cota_inicial ni la hereda de "
            "un tramo anterior).")
    ci = tramo.cota_inicial
    cf = ci - tramo.pendiente * tramo.longitud
    ds = tramo.cota_proyecto - ci
    d_m = d_mm / 1000.0
    tapada = tramo.cota_proyecto - ci - d_m

    avisos = []
    if v < VELOCIDAD_MIN_MS:
        avisos.append(f"Velocidad {v:.2f} m/s menor que {VELOCIDAD_MIN_MS:g} m/s: riesgo de sedimentación "
                      "(aumentar la pendiente o reducir el diámetro).")
    if v > VELOCIDAD_MAX_MS:
        avisos.append(f"Velocidad {v:.2f} m/s mayor que {VELOCIDAD_MAX_MS:g} m/s: riesgo de erosión "
                      "(reducir la pendiente o prever disipación).")
    if qc >= qbi and tramo.cantidad * _capacidad_interno(d_mm, tramo) < qbi:
        avisos.append(f"Verifica con el diámetro nominal, pero no con el interno del caño (~{_datos.interno_mm(d_mm):.0f} "
                      "mm): está justo, conviene el diámetro siguiente.")
    if tapada < 0:
        avisos.append(f"Tapada negativa ({tapada:.2f} m): el caño queda por encima del terreno; revisar cotas.")
    elif tapada < TAPADA_MIN_M:
        avisos.append(f"Tapada {tapada:.2f} m menor que {TAPADA_MIN_M:g} m: recubrimiento insuficiente "
                      "(verificar cargas sobre el caño).")

    return ResultadoTramo(
        nombre=tramo.nombre,
        longitud=tramo.longitud,
        superficie_tramo=sti,
        superficie_acumulada=sta,
        diametro_mm=d_mm,
        cantidad=tramo.cantidad,
        pendiente=tramo.pendiente,
        n=tramo.n,
        area=sec.area,
        perimetro=sec.perimetro,
        radio_hidraulico=sec.radio_hidraulico,
        velocidad=v,
        caudal_evacuar=qbi,
        capacidad=qc,
        eficiencia=ef,
        verifica=qc >= qbi,
        cota_inicial=ci,
        cota_final=cf,
        desnivel=ds,
        tapada=tapada,
        detalle={"ancho_influencia": tramo.ancho_influencia,
                 "largo_influencia": tramo.largo_influencia,
                 "intensidad_mmh": intensidad_mmh,
                 "auto_diametro": tramo.diametro_mm is None},
        avisos=avisos)


def _avisos_de_red(anterior: ResultadoTramo, r: ResultadoTramo) -> list[str]:
    """Observaciones de un tramo respecto del que le entrega (no cambian `verifica`)."""
    avisos = []
    if r.cota_inicial > anterior.cota_final + 1e-6:
        avisos.append(f"Arranca {r.cota_inicial - anterior.cota_final:.2f} m por encima de la cota final de "
                      f"«{anterior.nombre}» ({anterior.cota_final:.2f} m): el agua no puede pasar por gravedad.")
    if r.diametro_mm * r.cantidad ** 0.5 < anterior.diametro_mm * anterior.cantidad ** 0.5 - 1e-6:
        avisos.append(f"La sección se reduce respecto de «{anterior.nombre}» (Ø{anterior.diametro_mm:g} mm) aguas "
                      "abajo: riesgo de obstrucción; conviene no bajar el diámetro.")
    return avisos


def calcular_red(tramos: list[TramoConductal], intensidad_mmh: float,
                 diametros_mm: list[float] | None = None) -> list[ResultadoTramo]:
    """Resuelve la red completa acumulando superficie y encadenando cotas.

    La superficie de evacuacion se acumula tramo a tramo (aguas abajo recibe lo
    de aguas arriba). Si un tramo no trae `cota_inicial`, se toma la cota final
    del tramo anterior (red continua). Devuelve un `ResultadoTramo` por tramo,
    en el mismo orden.
    """
    resultados: list[ResultadoTramo] = []
    acumulada = 0.0
    cota_previa: float | None = None
    for tramo in tramos:
        if tramo.cota_inicial is None and cota_previa is not None:
            tramo = replace(tramo, cota_inicial=cota_previa)
        r = calcular_tramo(tramo, acumulada, intensidad_mmh, diametros_mm)
        if resultados:
            r.avisos += _avisos_de_red(resultados[-1], r)
        resultados.append(r)
        acumulada = r.superficie_acumulada
        cota_previa = r.cota_final
    return resultados


def resumen_costos(resultados: list[ResultadoTramo],
                   precios: dict[float, float] | None = None) -> dict:
    """Computa los metros de cano y el costo por diametro para la red.

    Los metros son de CANO: un tramo con varios conductales en paralelo suma su
    longitud por cada uno. `precios` [$/m] los carga el usuario; sin precios
    solo se computan los metros.

    Devuelve un dict con:
      - `por_diametro`: {d_mm: {"longitud": m, "precio": $/m, "costo": $}}
      - `longitud_total`: metros de cano de toda la red [m]
      - `costo_total`: costo total [$] (0 para los diametros sin precio)
      - `sin_precio`: lista de diametros usados sin precio cargado
    """
    precios = precios or {}
    por_diametro: dict[float, dict] = {}
    sin_precio: list[float] = []
    for r in resultados:
        d = r.diametro_mm
        entrada = por_diametro.setdefault(
            d, {"longitud": 0.0, "precio": precios.get(d), "costo": 0.0})
        entrada["longitud"] += r.longitud * r.cantidad
    longitud_total = 0.0
    costo_total = 0.0
    for d, e in por_diametro.items():
        longitud_total += e["longitud"]
        if e["precio"] is None:
            if d not in sin_precio:
                sin_precio.append(d)
        else:
            e["costo"] = e["longitud"] * e["precio"]
            costo_total += e["costo"]
    return {"por_diametro": dict(sorted(por_diametro.items())),
            "longitud_total": longitud_total,
            "costo_total": costo_total,
            "sin_precio": sorted(sin_precio)}


def texto_costos(resultados: list[ResultadoTramo], precios: dict[float, float] | None = None) -> str:
    """Resumen de una linea del computo (y del costo, si hay precios) para la pantalla."""
    r = resumen_costos(resultados, precios)
    texto = f"Metros de caño: {r['longitud_total']:.1f} m"
    if r["costo_total"] > 0:
        texto += f" · Costo total: $ {r['costo_total']:,.0f}".replace(",", ".")
        if r["sin_precio"]:
            texto += " · Sin precio cargado: " + ", ".join(f"Ø{d:.0f}" for d in r["sin_precio"]) + " mm"
    return texto
