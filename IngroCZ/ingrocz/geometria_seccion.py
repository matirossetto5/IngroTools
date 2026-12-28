"""
Geometría y propiedades de la sección BRUTA de perfiles C y Z, simples o armados de a dos.

Referencias:
  - CIRSOC 303-2009, art. B.1.1: definición de ANCHO PLANO (ancho del elemento
    excluyendo los radios de esquina).
  - CIRSOC 303-2009, art. C.1: propiedades de las secciones.
  - Método LINEAL (línea media): estándar de perfiles conformados en frío. El
    material se idealiza concentrado en la línea media de cada pared, con
    espesor t. Las esquinas se modelan como arcos de circunferencia de radio
    de línea media rm = R + t/2. Se desprecia el término local t³/12 (pared
    delgada), consistente con AISI.

CÓMO SE AUDITA ESTE ARCHIVO (para un no-programador):
  1. `anchos_planos` calcula los anchos planos b según B.1.1.
  2. `polilineas_seccion` arma las coordenadas (x, y) de la línea media de cada
     perfil de la sección, recorriéndolo como con un lápiz (tramos rectos +
     arcos en las esquinas). Una sección armada son dos perfiles: el segundo es
     el primero reflejado.
  3. `propiedades_brutas` integra sobre esa línea media, sumando la
     contribución de cada pequeño segmento recto, para obtener A, baricentro,
     Ix, Iy, Ixy, etc. Las fórmulas de cada segmento son exactas y están
     documentadas en `_aporte_segmento`.
"""

from __future__ import annotations
import math
from collections.abc import Callable
from dataclasses import dataclass

from .dominio import ConfiguracionArmado, PerfilCZ, PropiedadesBrutas, TipoArmado

Punto = tuple[float, float]
Segmento = tuple[Punto, Punto]


# Cantidad de subdivisiones por cada esquina de 90°. Un valor alto hace que
# el arco se aproxime con muchos segmentos rectos cortos (más preciso). 48 es
# más que suficiente (las esquinas aportan muy poco a la sección total).
_SUBDIVISIONES_ESQUINA = 48


# ---------------------------------------------------------------------------
#  1) ANCHOS PLANOS (CIRSOC 303 art. B.1.1)
# ---------------------------------------------------------------------------
def anchos_planos(perfil: PerfilCZ) -> dict[str, float]:
    """
    Anchos planos de alma, ala(s) y labio, según CIRSOC 303-2009 art. B.1.1
    (ancho medido en el plano del elemento, excluyendo los pliegues/esquinas).

    Regla geométrica:
      - Elemento con DOS esquinas (alma, ala):  b = dim_exterior - 2(R + t)
      - Elemento con UNA esquina (labio):        b = dim_exterior - (R + t)

    `ala` es el ancho plano del ala 1/superior (B); `ala2` el del ala
    2/inferior (B2). Coinciden salvo en perfiles Z ANIDABLES (B2 ≠ B).

    Lanza `ValueError` si algún ancho plano resulta <= 0 (geometría
    inconsistente: R/t demasiado grandes para las dimensiones exteriores
    dadas — el elemento "plano" que exige B.1.1 no existe).
    """
    R, t = perfil.R, perfil.t
    anchos = {
        "alma":  perfil.H - 2.0 * (R + t),   # dos esquinas
        "ala":   perfil.B - 2.0 * (R + t),   # dos esquinas (alma y labio)
        "ala2":  perfil.B2 - 2.0 * (R + t),  # ídem, ala 2/inferior
        "labio": perfil.D - 1.0 * (R + t),   # una esquina (borde libre en la punta)
    }
    for nombre, b in anchos.items():
        if not (b > 0):
            raise ValueError(
                f"Ancho plano '{nombre}' no positivo (b={b:.4f} cm) para "
                f"H={perfil.H}, B={perfil.B}, B2={perfil.B2}, D={perfil.D}, "
                f"R={R}, t={t} (cm): geometría inconsistente, revisar R/t "
                "frente a las dimensiones exteriores del perfil."
            )
    return anchos


def altura_plana_alma(perfil: PerfilCZ) -> float:
    """h [cm]: altura de la parte plana del alma (B.1.1, excluye esquinas)."""
    return anchos_planos(perfil)["alma"]


# ---------------------------------------------------------------------------
#  LÍMITES DE APLICABILIDAD DEL CAPÍTULO B (art. B.1.1/B.1.2)
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class LimitesCapituloB:
    """
    Límites de esbeltez de aplicabilidad del Capítulo B (ancho efectivo),
    verificables a partir de la geometría del perfil solamente. Fuera de
    estos límites, el reglamento no garantiza que las fórmulas de B.2/B.4
    (ancho efectivo) sigan siendo válidas — es una condición de APLICABILIDAD
    del método, no una verificación de resistencia: no bloquea el cálculo
    (el mismo criterio que `verif_ltb.LimitesR`/`verif_aplastamiento.LimitesAplastamiento`),
    solo advierte que el resultado está fuera del rango validado.

        ala/t  <= 60   (art. B.1.1, elemento rigidizado con un borde -
                         ala con labio rigidizador)
        alma/t <= 500  (art. B.1.1, elemento rigidizado con ambos bordes)
        alma/t <= 200  (art. B.1.2, límite adicional de esbeltez del alma)
    """
    esbeltez_ala_ok: bool     # ala/t <= 60 (y ala2/t, ver `ala2_ok`)
    ala2_ok: bool             # ala2/t <= 60 (perfiles Z anidables, B2 != B)
    esbeltez_alma_b11_ok: bool   # alma/t <= 500 (B.1.1)
    esbeltez_alma_b12_ok: bool   # alma/t <= 200 (B.1.2)

    @property
    def todas_ok(self) -> bool:
        return (self.esbeltez_ala_ok and self.ala2_ok
                and self.esbeltez_alma_b11_ok and self.esbeltez_alma_b12_ok)


def verificar_limites_capitulo_b(perfil: PerfilCZ) -> LimitesCapituloB:
    b = anchos_planos(perfil)
    t = perfil.t
    return LimitesCapituloB(
        esbeltez_ala_ok=(b["ala"] / t) <= 60.0,
        ala2_ok=(b["ala2"] / t) <= 60.0,
        esbeltez_alma_b11_ok=(b["alma"] / t) <= 500.0,
        esbeltez_alma_b12_ok=(b["alma"] / t) <= 200.0,
    )


# ---------------------------------------------------------------------------
#  2) CONSTRUCCIÓN DE LA LÍNEA MEDIA
# ---------------------------------------------------------------------------
def tramos_perfil(perfil: PerfilCZ) -> dict[str, list[tuple[float, float]]]:
    """
    Devuelve los TRAMOS de la línea media del perfil como polilíneas
    independientes, en el orden en que se recorren: labio_sup, arco1,
    ala_sup, arco2, alma, arco3, ala_inf, arco4, labio_inf. Los tramos
    rectos (labios, alas, alma) tienen solo 2 puntos (inicio, fin); los
    arcos de esquina (radio rm = R+t/2) tienen varios puntos.

    Se dibuja con un "lápiz" (turtle): avanza recto una longitud, o gira 90°
    describiendo un arco. La diferencia entre C y Z es el SENTIDO de los giros:
      - C ("[")  : los cuatro giros son hacia el mismo lado (labios enfrentados).
      - Z        : los giros alternan (labios hacia lados opuestos) -> Ixy ≠ 0.

    Convención de EXTREMOS de cada tramo recto (importante para la sección
    efectiva, que necesita saber qué extremo de cada elemento está "apoyado" en un
    borde rigidizado y cuál en un borde libre):
      - labio_sup: [punta libre -> esquina con ala_sup]
      - ala_sup:   [esquina con labio_sup -> esquina con alma]
      - alma:      [esquina con ala_sup (arriba) -> esquina con ala_inf (abajo)]
      - ala_inf:   [esquina con alma -> esquina con labio_inf]
      - labio_inf: [esquina con ala_inf -> punta libre]

    La sección BRUTA concatena estos tramos tal cual (`polilineas_seccion`). La
    EFECTIVA los usa por separado para reemplazar cada tramo recto por su
    porción efectiva, sin tocar los arcos (B.1.1: el ancho plano b excluye las
    esquinas, que nunca se reducen).
    """
    b = anchos_planos(perfil)
    rm = perfil.R + perfil.t / 2.0
    bl, bf, bf2, bw = b["labio"], b["ala"], b["ala2"], b["alma"]

    # Estado del lápiz.
    pos = (0.0, 0.0)
    heading = math.pi / 2.0   # empieza apuntando hacia arriba (+y)

    def avanzar(longitud: float) -> list[tuple[float, float]]:
        nonlocal pos
        inicio = pos
        x = pos[0] + longitud * math.cos(heading)
        y = pos[1] + longitud * math.sin(heading)
        pos = (x, y)
        return [inicio, pos]

    def arco(delta: float) -> list[tuple[float, float]]:
        """Gira 'delta' radianes (±π/2) describiendo un arco de radio rm."""
        nonlocal pos, heading
        signo = 1.0 if delta > 0 else -1.0
        # Centro del arco: perpendicular al heading, del lado del giro.
        nx, ny = -math.sin(heading), math.cos(heading)   # normal "a la izquierda"
        cx = pos[0] + rm * signo * nx
        cy = pos[1] + rm * signo * ny
        v0x, v0y = pos[0] - cx, pos[1] - cy               # radio inicial
        n = _SUBDIVISIONES_ESQUINA
        puntos = []
        for k in range(1, n + 1):
            s = delta * k / n                              # ángulo barrido
            cos_s, sin_s = math.cos(s), math.sin(s)
            rx = cos_s * v0x - sin_s * v0y                 # rotación del radio
            ry = sin_s * v0x + cos_s * v0y
            puntos.append((cx + rx, cy + ry))
        pos = puntos[-1]
        heading += delta
        return puntos

    if perfil.tipo == "C":
        # Todos los giros hacia el mismo lado (suman 360°): las dos alas quedan
        # del MISMO lado del alma (perfil "[") y cada labio se pliega hacia
        # ADENTRO del perfil (hacia el área encerrada), como rigidizador de borde.
        giros = (+1, +1, +1, +1)
    else:  # "Z"
        # Perfil con simetría PUNTUAL (no convexo): los giros suman 0°, no 360°.
        # Las dos alas quedan a lados OPUESTOS del alma (ala superior hacia +x,
        # ala inferior hacia -x) -> Ixy ≠ 0. Cada labio se pliega hacia ADENTRO
        # de su propia ala (mismo sentido de giro relativo que en la C), nunca
        # hacia afuera: labio superior gira igual que ala superior (+1,+1), y
        # luego el alma y el ala inferior giran al otro lado (-1,-1) para que
        # la ala inferior quede del lado opuesto a la superior.
        giros = (+1, +1, -1, -1)

    # Secuencia: labio - ala - alma - ala - labio, con esquinas entre medio.
    # ala superior usa bf (B); ala inferior usa bf2 (B2) — coinciden salvo en
    # perfiles Z anidables (B2 ≠ B).
    return {
        "labio_sup": avanzar(bl),
        "arco1": arco(giros[0] * math.pi / 2),
        "ala_sup": avanzar(bf),
        "arco2": arco(giros[1] * math.pi / 2),
        "alma": avanzar(bw),
        "arco3": arco(giros[2] * math.pi / 2),
        "ala_inf": avanzar(bf2),
        "arco4": arco(giros[3] * math.pi / 2),
        "labio_inf": avanzar(bl),
    }


def reflejo_segundo_perfil(perfil: PerfilCZ, armado: ConfiguracionArmado) -> Callable[[Punto], Punto]:
    """
    Transformación punto -> punto que ubica el segundo perfil de una sección
    ARMADA a partir del primero (`tramos_perfil(perfil)`): una reflexión respecto
    de una recta vertical.

      - Espalda con espalda: la recta pasa por el alma y el segundo perfil queda del
        lado opuesto a las alas del primero, con las almas en contacto o a
        `separacion_almas` si hay separador. Forman una I.
      - Tubo: la recta pasa por la esquina ala-labio. Las alas quedan enfrentadas y
        cierran una celda rectangular; cada labio queda dentro del ala del otro perfil.

    La misma transformación sirve para la sección bruta, la efectiva y el dibujo.

    `ValueError` en un perfil Z: con un ala para cada lado, espalda con espalda un ala
    de cada perfil atravesaría el alma del otro, y enfrentados no cierran ninguna celda.
    """
    if not armado.es_armada:
        raise ValueError("La sección simple tiene un solo perfil: no hay nada que reflejar.")
    if perfil.tipo != "C":
        raise ValueError("Las secciones armadas (espalda con espalda o tubo) solo se pueden formar con perfiles C.")
    tramos = tramos_perfil(perfil)
    if armado.tipo is TipoArmado.TUBO:
        x_eje, separacion = tramos["ala_sup"][0][0], 0.0
    else:
        x_eje, separacion = tramos["alma"][0][0], armado.separacion_almas
    # Las alas de la C salen hacia +x del alma: el segundo perfil se aleja hacia -x.
    return lambda p: (2.0 * x_eje - p[0] - separacion, p[1])


def concatenar_tramos(tramos: dict[str, list[Punto]]) -> list[Punto]:
    """
    Une los tramos de UN perfil (en orden de recorrido) en una polilínea
    continua. Los arcos de `tramos_perfil` no incluyen su punto de partida (es el
    último del tramo anterior), por eso hay que concatenar arrastrando el último
    nodo y no alcanza con tomar tramo por tramo.
    """
    nodos: list[Punto] = []
    for pts in tramos.values():
        nodos.extend(pts[1:] if nodos and nodos[-1] == pts[0] else pts)
    return nodos


def polilineas_seccion(perfil: PerfilCZ, armado: ConfiguracionArmado = ConfiguracionArmado()) -> list[list[Punto]]:
    """Línea media de cada perfil de la sección: una polilínea en la sección
    simple, dos en la armada. Es la geometría que se integra y la que se dibuja."""
    nodos = concatenar_tramos(tramos_perfil(perfil))
    if not armado.es_armada:
        return [nodos]
    reflejar = reflejo_segundo_perfil(perfil, armado)
    return [nodos, [reflejar(p) for p in nodos]]


def segmentos_de(polilineas: list[list[Punto]]) -> list[Segmento]:
    """Segmentos rectos de un conjunto de polilíneas (sin unir una con otra)."""
    return [seg for nodos in polilineas for seg in zip(nodos[:-1], nodos[1:])]


def _celda_bredt_tubo(perfil: PerfilCZ) -> tuple[float, float]:
    """
    Área encerrada `Am` [cm²] y perímetro `p` [cm] de la celda IDEALIZADA del tubo
    para la fórmula de Bredt (`J = 4·Am²·t / p`, espesor uniforme t): el rectángulo
    entre las líneas medias de las dos almas y las dos alas, sin los labios.

    Los labios quedan dentro del ancho del ala opuesta, en paralelo con el
    perímetro que cierra el flujo de corte: ignorarlos es la aproximación usual de
    pared delgada y subestima J levemente (lado seguro). En A/Ix/Iy sí se cuentan.
    """
    tramos = tramos_perfil(perfil)
    ancho = 2.0 * abs(tramos["ala_sup"][0][0] - tramos["alma"][0][0])
    alto = abs(tramos["ala_sup"][0][1] - tramos["ala_inf"][0][1])
    return ancho * alto, 2.0 * (ancho + alto)


# ---------------------------------------------------------------------------
#  3) INTEGRACIÓN POR MÉTODO LINEAL
# ---------------------------------------------------------------------------
def _aporte_segmento(p1, p2):
    """
    Aportes exactos de un segmento recto de la línea media (de p1 a p2, espesor
    unitario; luego se multiplica por t) a las integrales geométricas:

        L        = ∫ ds                (longitud)
        ∫x ds,  ∫y ds                  (momentos estáticos)
        ∫x² ds, ∫y² ds, ∫xy ds         (momentos e inercias)

    Fórmulas exactas para un segmento recto (integración analítica):
        ∫x² ds = L·(x1² + x1·x2 + x2²)/3
        ∫y² ds = L·(y1² + y1·y2 + y2²)/3
        ∫xy ds = L·(2·x1·y1 + x1·y2 + x2·y1 + 2·x2·y2)/6
    """
    x1, y1 = p1
    x2, y2 = p2
    L = math.hypot(x2 - x1, y2 - y1)
    if L == 0.0:
        return 0.0, 0.0, 0.0, 0.0, 0.0, 0.0
    # Nombres por lo que integran: sx = ∫x ds y sxx = ∫x² ds van al momento
    # estático y a la inercia respecto del eje Y (Qy, Iy), y al revés las de y.
    sx = L * (x1 + x2) / 2.0
    sy = L * (y1 + y2) / 2.0
    sxx = L * (x1 * x1 + x1 * x2 + x2 * x2) / 3.0
    syy = L * (y1 * y1 + y1 * y2 + y2 * y2) / 3.0
    sxy = L * (2 * x1 * y1 + x1 * y2 + x2 * y1 + 2 * x2 * y2) / 6.0
    return L, sx, sy, sxx, syy, sxy


def propiedades_desde_segmentos(segmentos: list[Segmento], t: float, J: float | None = None) -> PropiedadesBrutas:
    """
    Integra las propiedades de sección (A, baricentro, Ix, Iy, Ixy, módulos
    resistentes, radios de giro, J, ejes principales) sobre una lista
    ARBITRARIA de segmentos rectos (p1, p2) de línea media, todos del mismo
    espesor t. Los segmentos NO necesitan formar una polilínea continua
    (pueden tener huecos entre sí) — cada uno aporta de forma independiente.

    La usan `propiedades_brutas` (toda la línea media, sin huecos) y las
    secciones EFECTIVAS (algunos tramos se acortan o se dejan afuera: el material
    que el reglamento considera no efectivo por abolladura local).

    `J` (opcional): si se pasa, se usa tal cual en vez de calcularlo con la
    fórmula de St. Venant de sección ABIERTA (J = (1/3)ΣL·t³). Lo usa el tubo
    (celda cerrada, ver `propiedades_brutas`).
    """
    L = Qx = Qy = Ixx0 = Iyy0 = Ixy0 = 0.0
    xs: list[float] = []
    ys: list[float] = []
    for p1, p2 in segmentos:
        dL, sx, sy, sxx, syy, sxy = _aporte_segmento(p1, p2)
        L += dL
        Qy += sx    # ∫x ds -> Qy (momento estático respecto de y, da x̄)
        Qx += sy    # ∫y ds -> Qx (momento estático respecto de x, da ȳ)
        Iyy0 += sxx  # ∫x² ds -> Iy (inercia respecto del eje Y usa x²)
        Ixx0 += syy  # ∫y² ds -> Ix (inercia respecto del eje X usa y²)
        Ixy0 += sxy
        xs.append(p1[0]); xs.append(p2[0])
        ys.append(p1[1]); ys.append(p2[1])

    area = t * L
    if area <= 0:
        raise ValueError(f"El área de la sección debe ser positiva (area={area}); geometría degenerada.")
    xg = (t * Qy) / area
    yg = (t * Qx) / area

    Ix = t * Ixx0 - area * yg * yg
    Iy = t * Iyy0 - area * xg * xg
    Ixy = t * Ixy0 - area * xg * yg

    y_sup = max(ys) - yg
    y_inf = yg - min(ys)
    x_der = max(xs) - xg
    x_izq = xg - min(xs)

    Sx_sup = Ix / y_sup if y_sup else math.inf
    Sx_inf = Ix / y_inf if y_inf else math.inf
    Sy_der = Iy / x_der if x_der else math.inf
    Sy_izq = Iy / x_izq if x_izq else math.inf

    rx = math.sqrt(Ix / area)
    ry = math.sqrt(Iy / area)

    prom = (Ix + Iy) / 2.0
    radio = math.sqrt(((Ix - Iy) / 2.0) ** 2 + Ixy ** 2)
    I_max = prom + radio
    I_min = prom - radio
    theta_p = 0.5 * math.degrees(math.atan2(-2.0 * Ixy, Ix - Iy)) if radio > 0 else 0.0

    if J is None:
        J = (1.0 / 3.0) * L * t ** 3

    return PropiedadesBrutas(
        area=area, xg=xg, yg=yg,
        Ix=Ix, Iy=Iy, Ixy=Ixy,
        Sx_sup=Sx_sup, Sx_inf=Sx_inf, Sy_izq=Sy_izq, Sy_der=Sy_der,
        rx=rx, ry=ry, J=J,
        I_max=I_max, I_min=I_min, theta_p=theta_p,
        y_sup=y_sup, y_inf=y_inf, x_izq=x_izq, x_der=x_der,
        longitud_linea_media=L,
    )


def propiedades_brutas(perfil: PerfilCZ, armado: ConfiguracionArmado = ConfiguracionArmado()) -> PropiedadesBrutas:
    """
    Propiedades de la sección BRUTA por el método lineal (CIRSOC 303-2009 art.
    C.1): A, baricentro, Ix, Iy, Ixy, módulos resistentes, radios de giro, J y
    ejes principales. Ejes de salida baricéntricos: x horizontal (eje fuerte), y
    vertical (eje débil), según la convención de `dominio.py`.

    Con `armado`, las de la sección de dos perfiles (`polilineas_seccion`). A y las
    inercias son integrales de línea, válidas para cualquier línea media, y en una
    sección ABIERTA J = Σ(1/3·L·t³) también se suma. El TUBO es una celda CERRADA:
    ahí el flujo de corte da toda la vuelta y J sale de la fórmula de Bredt
    (`_celda_bredt_tubo`), varios órdenes de magnitud mayor.
    """
    J = None
    if armado.tipo is TipoArmado.TUBO:
        Am, perimetro = _celda_bredt_tubo(perfil)
        J = 4.0 * Am ** 2 * perfil.t / perimetro
    return propiedades_desde_segmentos(segmentos_de(polilineas_seccion(perfil, armado)), perfil.t, J=J)


DENSIDAD_ACERO_KG_M3 = 7850.0


def peso_lineal_kg_m(perfil: PerfilCZ, densidad_kg_m3: float = DENSIDAD_ACERO_KG_M3) -> float:
    """Peso por metro [kg/m] de UN perfil = desarrollo EXTERIOR (H + B + B2 +
    2·D) × t × densidad — criterio de la planilla "Análisis de correas" de
    la empresa, el mismo que usa el estudio paramético
    (`estudio_correas.PerfilStock.peso_kg_m`) y la propuesta de catálogo.
    Da entre 2 y 5 % más que el área por línea media (`propiedades_brutas`),
    del lado del cómputo de materiales."""
    B2 = perfil.B2 if perfil.B2 is not None else perfil.B
    desarrollo_cm = perfil.H + perfil.B + B2 + 2.0 * perfil.D
    return desarrollo_cm * perfil.t * densidad_kg_m3 * 1e-4
