"""
Modelo de dominio (estructuras de datos) — IngroCZ.

Acá viven las "cajas" donde se guardan los datos del problema: el acero,
la geometría del perfil, las cargas y los resultados. El cálculo vive en los
módulos específicos (geometria_seccion.py, ancho_efectivo.py, etc.).

Convención de UNIDADES (una sola vez, para todo el proyecto):
  - Longitudes de sección (h, b, d, t, R): en CENTÍMETROS (cm).
  - Todas las longitudes de un mismo perfil deben estar en la MISMA unidad.
    Si se ingresa en cm, el área sale en cm², la inercia en cm⁴, etc.
  - Cargas y solicitaciones: en kN y kN·m, como las fórmulas del reglamento.
    Las hipótesis se pueden ingresar en Ton (`HipotesisDeCarga.desde_ton`).

Convención de EJES LOCALES del perfil:
  - Eje 'x' del perfil = eje HORIZONTAL baricéntrico (perpendicular al alma).
    La flexión de la correa por cargas de cubierta actúa alrededor de este eje.
    => es el EJE FUERTE. Le corresponden Ix, Sx, Mx.
  - Eje 'y' del perfil = eje VERTICAL baricéntrico (paralelo al alma).
    => es el EJE DÉBIL. Le corresponden Iy, Sy, My.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from enum import Enum


def _exigir_positivo(nombre: str, valor: float, *, cero: bool = False) -> None:
    """Rechaza un dato no numérico, infinito o de signo inválido con un mensaje claro."""
    if not (math.isfinite(valor) and (valor > 0 or (cero and valor == 0))):
        raise ValueError(f"{nombre} debe ser {'>=' if cero else '>'} 0, se recibió {valor!r}")


# ---------------------------------------------------------------------------
#  ACERO
# ---------------------------------------------------------------------------
@dataclass
class Acero:
    """
    Propiedades mecánicas del acero del perfil.

    Referencia: CIRSOC 303-2009, Cap. A (Materiales) y valores usuales de
    aceros para conformado en frío.

    Atributos (unidades sugeridas: kN/cm²):
        Fy : tensión de fluencia de cálculo.
        Fu : tensión de rotura.
        E  : módulo de elasticidad longitudinal (acero ≈ 20000 kN/cm²).
        G  : módulo de elasticidad transversal (acero ≈ 7700 kN/cm²).
        nu : coeficiente de Poisson (acero ≈ 0.3).
    """
    Fy: float
    Fu: float
    E: float = 20000.0   # kN/cm² (≈ 200000 MPa)
    G: float = 7700.0    # kN/cm² (≈ 77000 MPa)
    nu: float = 0.3

    def __post_init__(self):
        for nombre in ("Fy", "Fu", "E", "G"):
            _exigir_positivo(f"Acero.{nombre}", getattr(self, nombre))


# ---------------------------------------------------------------------------
#  PERFIL C / Z
# ---------------------------------------------------------------------------
@dataclass
class PerfilCZ:
    """
    Geometría de un perfil C o Z conformado en frío, de labio simple.

    Todas las dimensiones son EXTERIORES (out-to-out), es decir, medidas de
    borde a borde del perfil, en la misma unidad de longitud (cm sugerido).
    Los anchos planos (excluyendo esquinas) se derivan internamente según
    CIRSOC 303-2009 art. B.1.1.

    Atributos:
        tipo   : 'C' o 'Z'.
        H      : altura total del alma (exterior).
        B      : ancho total del ala 1 / superior (exterior).
        D      : longitud total del labio rigidizador (exterior).
        t      : espesor de la chapa (espesor de diseño).
        R      : radio interior de doblado.
        acero  : instancia de Acero.
        angulo_labio : ángulo del labio respecto del ala, en grados
                       (90° = labio perpendicular al ala; valor por defecto).
        B2     : ancho total del ala 2 / inferior (exterior). Opcional: si no
                 se indica, vale igual que B (perfil de alas simétricas — el
                 caso normal de C y de Z "standard"). Existen perfiles Z
                 ANIDABLES (para que un perfil calce dentro de otro) con
                 B2 ≠ B, p.ej. catálogo PENTA-KA (Bi/Bj de sus tablas).

    Nota sobre tipo 'C' vs 'Z':
        - En la C, los dos labios apuntan hacia el MISMO lado (hacia adentro).
        - En la Z, los labios apuntan hacia lados OPUESTOS. Esto hace que la
          Z tenga producto de inercia Ixy ≠ 0 (ejes principales rotados),
          dato clave para el pandeo lateral-torsional.
    """
    tipo: str
    H: float
    B: float
    D: float
    t: float
    R: float
    acero: Acero
    angulo_labio: float = 90.0
    B2: float | None = None

    def __post_init__(self):
        self.tipo = self.tipo.upper().strip()
        if self.tipo not in ("C", "Z"):
            raise ValueError(f"tipo de perfil debe ser 'C' o 'Z', se recibió {self.tipo!r}")
        if self.angulo_labio != 90.0:
            raise NotImplementedError("Solo se calculan labios a 90°.")
        if self.B2 is None:
            self.B2 = self.B
        for nombre in ("H", "B", "B2", "D", "t"):
            _exigir_positivo(f"PerfilCZ.{nombre}", getattr(self, nombre))
        _exigir_positivo("PerfilCZ.R", self.R, cero=True)


# ---------------------------------------------------------------------------
#  CONFIGURACIÓN DE ARMADO (secciones compuestas por dos perfiles C/Z)
# ---------------------------------------------------------------------------
class TipoArmado(str, Enum):
    """
    Configuración de armado de la sección de correa.

    SIMPLE: un solo perfil.

    ESPALDA_ESPALDA: sección ABIERTA, dos perfiles C o Z idénticos unidos alma con
    alma, formando una I.

    TUBO: sección CERRADA, dos perfiles C idénticos enfrentados por las alas,
    formando una celda hueca rectangular (en un Z los labios no quedan del mismo
    lado y no se cierra). J sale de la fórmula de Bredt y Cw ≈ 0.

    La geometría está en `geometria_seccion.reflejo_segundo_perfil` y las
    salvedades normativas (CIRSOC 303 no trata secciones armadas) en
    `verif_ltb.ADVERTENCIAS_ARMADO`.
    """
    SIMPLE = "simple"
    ESPALDA_ESPALDA = "espalda_espalda"
    TUBO = "tubo"


@dataclass(frozen=True)
class ConfiguracionArmado:
    """
    Cómo está armada la sección de la correa.

    Atributos:
        tipo             : ver `TipoArmado`.
        separacion_almas : solo ESPALDA_ESPALDA: espesor del separador o planchuela
                            entre las dos almas [cm]; 0 = almas en contacto. Las
                            líneas medias se toman a esa distancia, sin sumar el
                            espesor de la chapa (Iy algo menor: lado seguro).
    """
    tipo: TipoArmado = TipoArmado.SIMPLE
    separacion_almas: float = 0.0

    def __post_init__(self):
        _exigir_positivo("La separación entre almas", self.separacion_almas, cero=True)

    @property
    def es_armada(self) -> bool:
        return self.tipo is not TipoArmado.SIMPLE


# ---------------------------------------------------------------------------
#  CARGAS
#
#  La solicitación de una correa es una carga DISTRIBUIDA a lo largo de la luz,
#  con dos componentes locales al perfil: la que flexiona alrededor del eje
#  FUERTE (perpendicular al paramento) y la que flexiona alrededor del eje DÉBIL
#  (en el plano del paramento).
# ---------------------------------------------------------------------------
class TipoAccion(str, Enum):
    """Tipos de acción de CIRSOC 101 (los mismos que en Ingroma Fundar)."""
    D = "D"     # carga permanente
    L = "L"     # sobrecarga de uso
    Lr = "Lr"   # sobrecarga de cubierta
    W = "W"     # viento
    E = "E"     # sismo
    S = "S"     # nieve y hielo
    R = "R"     # lluvia
    H = "H"     # empuje lateral de suelo o agua
    F = "F"     # presión de fluidos
    T = "T"     # deformaciones impuestas (temperatura, retracción, asent.)

    @property
    def etiqueta(self) -> str:
        return {
            "D": "Carga permanente", "L": "Sobrecarga de uso",
            "Lr": "Sobrecarga de cubierta", "W": "Viento", "E": "Sismo",
            "S": "Nieve y hielo", "R": "Lluvia",
            "H": "Empuje lateral (suelo/agua)", "F": "Presión de fluidos",
            "T": "Deformaciones impuestas",
        }[self.value]

    @property
    def es_gravitatoria(self) -> bool:
        """
        True para las acciones VERTICALES (D, L, Lr, S, R), que se descomponen
        en los dos ejes del perfil según cómo esté montada la correa (ver
        `cargas.carga_correa_local`). False para las que se ingresan ya
        perpendiculares al paramento (W: presión o succión de CIRSOC 102) y van
        directo al eje fuerte; H, F, T y E se tratan igual (infrecuentes en
        correas).
        """
        return self in (TipoAccion.D, TipoAccion.L, TipoAccion.Lr,
                        TipoAccion.S, TipoAccion.R)


@dataclass(frozen=True)
class SolicitacionCorrea:
    """
    Carga distribuida sobre la correa, en EJES LOCALES DEL PERFIL [kN/m]:
        q_fuerte : flexiona alrededor del eje fuerte (⊥ al paramento).
        q_debil  : flexiona alrededor del eje débil (en el plano del paramento).
    """
    q_fuerte: float = 0.0
    q_debil: float = 0.0

    def __add__(self, o: "SolicitacionCorrea") -> "SolicitacionCorrea":
        return SolicitacionCorrea(self.q_fuerte + o.q_fuerte, self.q_debil + o.q_debil)

    def escalar(self, f: float) -> "SolicitacionCorrea":
        return SolicitacionCorrea(self.q_fuerte * f, self.q_debil * f)

    def es_nula(self, tol: float = 1e-9) -> bool:
        return abs(self.q_fuerte) <= tol and abs(self.q_debil) <= tol


CERO_CORREA = SolicitacionCorrea()


@dataclass(frozen=True)
class HipotesisDeCarga:
    """
    Una hipótesis de carga tal como la ingresa el usuario: Tipo, Nombre, valor.

    `valor` es la carga por unidad de ÁREA de cubierta [kN/m²] (o ya lineal,
    ver `es_valor_lineal`), en la convención de signos:
        valor > 0 : actúa HACIA la cubierta (mismo sentido que la gravedad
                    proyectada / presión de viento).
        valor < 0 : actúa ALEJÁNDOSE de la cubierta (succión / levantamiento).
    En una correa de pared "hacia la cubierta" es hacia la pared para el viento y
    hacia abajo para las cargas verticales.
    """
    nombre: str
    tipo: TipoAccion
    valor: float                    # kN/m² (por defecto) o kN/m
    es_valor_lineal: bool = False   # True si `valor` ya es carga lineal [kN/m]

    def __post_init__(self):
        if not math.isfinite(self.valor):
            raise ValueError(f"La hipótesis {self.nombre!r} no tiene un valor numérico válido.")

    @classmethod
    def desde_ton(cls, nombre: str, tipo: "TipoAccion", valor_ton: float,
                  es_valor_lineal: bool = False) -> "HipotesisDeCarga":
        """
        Construye la hipótesis a partir del valor en Ton/m² (o Ton/m si
        `es_valor_lineal=True`), convirtiéndolo a kN (`unidades.ton_a_kN`).
        """
        from .unidades import ton_a_kN
        return cls(nombre, tipo, ton_a_kN(valor_ton), es_valor_lineal)


@dataclass(frozen=True)
class OpcionesCombinacion:
    """Opciones de las combinaciones de `cargas.py` (CIRSOC 101-2025, art. 2.3.2)."""
    # Factor de L cuando no es la acción variable principal: 0,5, o 1,0 en cocheras,
    # lugares de reunión pública y donde la sobrecarga supere 4,8 kN/m² (excepción 1).
    f1: float = 0.5
    # Factor de S en la combinación sísmica.
    f2: float = 0.2
    # Factor de carga de W en las combinaciones ÚLTIMAS, según el NIVEL con que el
    # usuario cargó la carga de viento:
    #   1,6 (o 1,5): W a nivel de SERVICIO (CIRSOC 102-2005);
    #   1,0: W a nivel ÚLTIMO (CIRSOC 102-25 con las combinaciones del Apéndice B,
    #        que es lo que entrega Ingrowind).
    factor_viento: float = 1.6
    incluir_industrial: bool = False
    # Sobrecarga de uso L alternada por luces en correas continuas (CIRSOC
    # 101 / ASCE 7 4.3.3): ver `cargas.con_sobrecarga_alternada`.
    sobrecarga_alternada: bool = True

    @property
    def factor_viento_servicio(self) -> float:
        """Factor de W en las combinaciones de SERVICIO (ASD): 1,0 si W se cargó a
        nivel de servicio (factor de carga > 1), 0,6 si W es de nivel último."""
        return 1.0 if self.factor_viento > 1.0 else 0.6

    @property
    def factor_viento_acompanante(self) -> float:
        """Factor de W cuando acompaña a otra acción variable principal
        (2.3.2-3 y la industrial): la mitad del factor de carga (0,5 con W de nivel
        último; 0,8 con W de servicio)."""
        return self.factor_viento / 2.0


class TipoCombinacion(str, Enum):
    SERVICIO = "servicio"   # sin mayorar -> verificación de flecha
    ULTIMA = "ultima"       # mayorada    -> verificaciones de resistencia


@dataclass(frozen=True)
class TerminoCombinacion:
    """
    Un término (factor·acción) que efectivamente entró en una `Combinacion`,
    para poder reconstruir su desarrollo numérico completo (memoria de
    cálculo del análisis de cargas) sin volver a correr `cargas.py`.

    `q_fuerte_base`/`q_debil_base` son la carga YA convertida a ejes locales
    de correa (ver `SolicitacionCorrea`) de la acción representada por
    `etiqueta`, ANTES de aplicar `factor` — para D/L/Lr/S/R/H/F/T es la suma
    de TODAS las hipótesis de ese tipo cargadas por el usuario; para W/E es
    la de UNA hipótesis puntual (cada hipótesis de viento/sismo genera su
    propia combinación, ver `cargas.py`).
    """
    etiqueta: str            # p.ej. "D", "W:Viento frontal"
    factor: float
    q_fuerte_base: float      # kN/m, antes de aplicar `factor`
    q_debil_base: float       # kN/m, antes de aplicar `factor`

    @property
    def aporte_fuerte(self) -> float:
        return self.factor * self.q_fuerte_base

    @property
    def aporte_debil(self) -> float:
        return self.factor * self.q_debil_base


@dataclass(frozen=True)
class Combinacion:
    """Una combinación de carga ya resuelta, en ejes locales del perfil [kN/m]."""
    nombre: str
    tipo: TipoCombinacion
    q_fuerte: float
    q_debil: float = 0.0
    # Traza de cada término (factor·acción) que compone `q_fuerte`/`q_debil`.
    terminos: tuple[TerminoCombinacion, ...] = ()
    # Sobrecarga alternada (`cargas.con_sobrecarga_alternada`): índices
    # (0-based) de las luces donde actúa el término "L"; en las demás luces
    # la carga es la de la combinación SIN ese término. `None` = carga
    # uniforme en toda la correa (`q_fuerte`/`q_debil` en todas las luces).
    luces_con_L: tuple[int, ...] | None = None

    @property
    def es_servicio(self) -> bool:
        return self.tipo is TipoCombinacion.SERVICIO

    def q_por_luz(self, plano: str, n_luces: int) -> list[float] | None:
        """Carga [kN/m] de cada luz en el `plano` ('fuerte'/'debil'), o
        `None` si es uniforme (ver `luces_con_L`)."""
        if self.luces_con_L is None:
            return None
        fuerte = plano == "fuerte"
        q = self.q_fuerte if fuerte else self.q_debil
        q_L = sum(t.aporte_fuerte if fuerte else t.aporte_debil for t in self.terminos if t.etiqueta == "L")
        return [q if i in self.luces_con_L else q - q_L for i in range(n_luces)]

    @property
    def es_ultima(self) -> bool:
        return self.tipo is TipoCombinacion.ULTIMA


# ---------------------------------------------------------------------------
#  GEOMETRÍA DEL SISTEMA (pórtico / correa)
# ---------------------------------------------------------------------------
@dataclass
class Solape:
    """
    Solape en un apoyo de una correa Z continua: en esa zona hay dos perfiles
    superpuestos que trabajan juntos (más rigidez y más resistencia).

    Atributos:
        apoyo_id : identificador del apoyo (0..n).
        longitud : longitud total del solape en ese apoyo [m]
                   (puede ser distinta en cada apoyo).
    """
    apoyo_id: int
    longitud: float

    def __post_init__(self):
        _exigir_positivo(f"La longitud del solape del apoyo {self.apoyo_id + 1}", self.longitud, cero=True)


# Topes de entrada: no son límites del cálculo sino del sentido común, para que un
# error de tipeo no arme una viga de miles de nodos.
MAX_TILLAS = 20
MAX_LUCES = 30


@dataclass
class GeometriaPortico:
    """
    Geometría del sistema de correas.

    Atributos:
        separacion_porticos : luz de cálculo de la correa (entre pórticos) [m].
        separacion_correas  : separación entre correas = ancho tributario [m].
        n_tillas            : cantidad de tillas (arriostramientos laterales)
                              por luz, equiespaciadas. Definen la longitud
                              no arriostrada Lu = luz / (n_tillas + 1) y son
                              apoyo de la correa en el plano DÉBIL (ver
                              `viga_continua.construir_malla_correa`).
        condicion_apoyo     : 'simple' (simplemente apoyada) o
                              'continua' (corrida sobre pórticos).
        n_luces             : cantidad de luces (tramos entre pórticos) que
                              cubre la correa corrida. Con 'simple' es
                              siempre 1 (un solo tramo, dos apoyos). Con
                              'continua' debe ser >= 2. Se asume que todas
                              las luces miden `separacion_porticos` (pórticos
                              equiespaciados) — caso estándar de nave
                              industrial.
        pendiente_grados    : ángulo de pendiente del techo [grados].
                              Usado para descomponer las cargas gravitatorias
                              en las componentes de eje fuerte y débil.
        solapes             : lista de Solape (solo Z continua). `apoyo_id`
                              va de 0 (primer apoyo) a `n_luces` (último),
                              recorriendo los n_luces+1 apoyos de la correa.
        correa_lateral      : True si la correa es de cerramiento lateral
                              (pared). El perfil se monta con el alma
                              horizontal para tomar el viento con el eje
                              fuerte, así que el peso (D, L, Lr, S, R) actúa
                              íntegro sobre el eje DÉBIL y no se proyecta con
                              `pendiente_grados`. Ver `cargas.carga_correa_local`.
    """
    separacion_porticos: float
    separacion_correas: float
    n_tillas: int = 0
    condicion_apoyo: str = "simple"
    n_luces: int = 1
    pendiente_grados: float = 0.0
    solapes: list = field(default_factory=list)
    correa_lateral: bool = False

    def __post_init__(self):
        self.condicion_apoyo = self.condicion_apoyo.lower().strip()
        if self.condicion_apoyo not in ("simple", "continua"):
            raise ValueError(
                f"condicion_apoyo debe ser 'simple' o 'continua', se recibió {self.condicion_apoyo!r}")
        if self.condicion_apoyo == "simple" and self.n_luces != 1:
            raise ValueError("condicion_apoyo='simple' implica n_luces=1 (un único tramo)")
        if self.condicion_apoyo == "continua" and self.n_luces < 2:
            raise ValueError("condicion_apoyo='continua' requiere n_luces >= 2")
        if self.n_luces > MAX_LUCES:
            raise ValueError(f"Hasta {MAX_LUCES} luces por correa (se pidieron {self.n_luces}): los esfuerzos ya no "
                             "cambian con más tramos.")
        _exigir_positivo("separacion_porticos", self.separacion_porticos)
        _exigir_positivo("separacion_correas", self.separacion_correas)
        if not 0 <= self.n_tillas <= MAX_TILLAS:
            raise ValueError(f"n_tillas debe ser de 0 a {MAX_TILLAS} por luz, se recibió {self.n_tillas!r}")
        if not 0.0 <= self.pendiente_grados < 90.0:
            raise ValueError(f"La pendiente debe estar entre 0° y 90°, se recibió {self.pendiente_grados!r}")
        for s in self.solapes:
            if not (0 <= s.apoyo_id <= self.n_luces):
                raise ValueError(
                    f"Solape.apoyo_id={s.apoyo_id} fuera de rango [0,{self.n_luces}]")

    @property
    def n_apoyos(self) -> int:
        """Cantidad de apoyos de la correa = n_luces + 1."""
        return self.n_luces + 1

    @property
    def longitud_no_arriostrada(self) -> float:
        """Lu = luz / (n_tillas + 1) [m]."""
        return self.separacion_porticos / (self.n_tillas + 1)


# ---------------------------------------------------------------------------
#  PROPIEDADES DE SECCIÓN
# ---------------------------------------------------------------------------
@dataclass
class PropiedadesBrutas:
    """
    Propiedades geométricas de la sección BRUTA (total, sin reducir).

    Referencia: CIRSOC 303-2009 art. C.1 (Propiedades de las secciones).
    Se calculan por el MÉTODO LINEAL (línea media), estándar para perfiles
    conformados en frío: el material se concentra en la línea media de cada
    pared y se desprecia el término local t³/12 (pared delgada).

    Ejes: baricéntricos.
      - Ix : inercia respecto del eje x (horizontal, EJE FUERTE).
      - Iy : inercia respecto del eje y (vertical, eje débil).
      - Ixy: producto de inercia (≠ 0 en perfiles Z).
    """
    area: float                 # A  — área de la sección [long²]
    xg: float                   # coordenada x del baricentro [long]
    yg: float                   # coordenada y del baricentro [long]
    Ix: float                   # inercia respecto eje x baricéntrico [long⁴]
    Iy: float                   # inercia respecto eje y baricéntrico [long⁴]
    Ixy: float                  # producto de inercia baricéntrico [long⁴]
    Sx_sup: float               # módulo resistente al borde superior [long³]
    Sx_inf: float               # módulo resistente al borde inferior [long³]
    Sy_izq: float               # módulo resistente al borde izquierdo [long³]
    Sy_der: float               # módulo resistente al borde derecho [long³]
    rx: float                   # radio de giro respecto x [long]
    ry: float                   # radio de giro respecto y [long]
    J: float                    # constante de torsión de St. Venant [long⁴]
    # Ejes principales (relevantes en Z):
    I_max: float                # inercia principal máxima [long⁴]
    I_min: float                # inercia principal mínima [long⁴]
    theta_p: float              # ángulo de los ejes principales [grados]
    # Envolvente (para módulos resistentes y reportes):
    y_sup: float                # distancia del baricentro al borde superior [long]
    y_inf: float                # distancia del baricentro al borde inferior [long]
    x_izq: float                # distancia del baricentro al borde izquierdo [long]
    x_der: float                # distancia del baricentro al borde derecho [long]
    longitud_linea_media: float  # longitud total de la línea media [long]


def valor_con_unidad(valor: float, unidad: str) -> str:
    """Un valor de la memoria como se muestra: sin ceros de más ni guion si es adimensional, y los metros de una
    flecha en milímetros."""
    if unidad == "m" and abs(valor) < 0.2:
        valor, unidad = valor * 1000.0, "mm"
    if not math.isfinite(valor):
        texto = "∞"
    elif valor != 0.0 and (abs(valor) < 1e-3 or abs(valor) >= 1e5):
        texto = f"{valor:.4g}"
    else:
        texto = f"{valor:.4f}".rstrip("0").rstrip(".")
    return texto if unidad in ("", "-") else f"{texto} {unidad}"


@dataclass
class PasoCalculo:
    """
    Un término intermedio de la memoria de cálculo de una `ResultadoVerificacion`
    (un coeficiente o una variable numérica que interviene en la fórmula del
    artículo, con su origen normativo cuando corresponde).
    """
    variable: str                # p.ej. "Fe"
    descripcion: str             # p.ej. "Tensión crítica de pandeo elástico lateral-torsional"
    valor: float
    unidad: str
    origen: str = ""             # p.ej. "CIRSOC 303 C.3.1.2.1-5"; "" = mismo artículo que la verificación
    simbolo_tex: str = ""        # mathtext SIN delimitadores $, p.ej. "F_e", r"\phi_b", r"\frac{h}{t}"

    @property
    def valor_texto(self) -> str:
        return valor_con_unidad(self.valor, self.unidad)


@dataclass
class ResultadoVerificacion:
    """Resultado de UNA verificación (un artículo del reglamento)."""
    nombre: str                 # p.ej. "Flexión — sección arriostrada"
    articulo: str               # p.ej. "CIRSOC 303 C.3.1.1"
    plano: str                  # "SERVICIO" | "MAYORADA"
    demanda: float              # solicitación requerida
    capacidad: float            # resistencia de cálculo
    ratio: float                # demanda / capacidad
    verifica: bool              # ratio <= 1
    notas: str = ""
    formula: str = ""                                    # p.ej. "Mu ≤ φb·Mn"
    pasos: list[PasoCalculo] = field(default_factory=list)  # memoria de cálculo estructurada
    formula_tex: str = ""        # mathtext SIN delimitadores $, p.ej. r"M_u \leq \phi_b M_n"
    unidad: str = "-"            # de `demanda` y `capacidad`; "-" = adimensional (interacciones)

    @property
    def demanda_texto(self) -> str:
        return valor_con_unidad(self.demanda, self.unidad)

    @property
    def capacidad_texto(self) -> str:
        return valor_con_unidad(self.capacidad, self.unidad)

    @classmethod
    def comparar(cls, nombre: str, articulo: str, plano: str, demanda: float, capacidad: float,
                 **detalle) -> "ResultadoVerificacion":
        """Arma el resultado de |demanda| <= capacidad. Una capacidad nula o negativa
        (la fórmula salió de su rango) no verifica nunca."""
        demanda = abs(demanda)
        ratio = demanda / capacidad if capacidad > 0 else math.inf
        return cls(nombre=nombre, articulo=articulo, plano=plano, demanda=demanda, capacidad=capacidad,
                   ratio=ratio, verifica=ratio <= 1.0, **detalle)
