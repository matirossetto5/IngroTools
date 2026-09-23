"""
Anchos efectivos — Bloque 2 (CIRSOC 303-2009 Cap. B).

Implementa:
  - B.2.1: elementos RIGIDIZADOS uniformemente comprimidos (p.ej. el alma
    trabajando a compresión pura, o un ala comprimida apoyada en dos almas).
  - B.3.1: elementos NO RIGIDIZADOS uniformemente comprimidos (mismo B.2.1
    con k=0,43 — p.ej. un ala sin labio).
  - B.2.3: almas (u otros elementos rigidizados) con tensión linealmente
    VARIABLE — el caso típico de flexión, donde el alma tiene una parte
    comprimida y otra traccionada.
  - B.3.2: elementos no rigidizados y rigidizadores de borde con tensión
    variable (usado acá solo como paso intermedio del labio, d's).
  - B.4.2: elementos uniformemente comprimidos con UN RIGIDIZADOR DE
    BORDE (el labio de la C/Z — el artículo más importante del proyecto,
    ver ARQUITECTURA_FASE0.md: es el único control indirecto de pandeo
    distorsional ala-labio que tiene CIRSOC 303).

NO incluye B.4.1 (rigidizador intermedio): decisión de usuario, las
secciones de este proyecto son de labio simple, sin rigidizador intermedio
en el alma o el ala.

Nota geométrica (perfiles C vs Z, confirmado por el usuario): en la C los
dos labios se pliegan hacia el MISMO lado ("hacia adentro"); en la Z están
"espejados" (simetría puntual). B.4.2 se aplica IGUAL en ambos casos —a
cada ala con su propio labio— porque la fórmula solo depende de b, d, D, t
y f de ESE elemento; el signo/lado del pliegue ya lo resuelve la geometría
de línea media (`geometria_seccion.py`), no este módulo.

Convención de unidades: la misma del resto del proyecto — longitudes en cm,
tensiones en kN/cm² (coherente con `Acero.E`, `Acero.Fy` de dominio.py).
"""

from __future__ import annotations
from dataclasses import dataclass
import math


# ---------------------------------------------------------------------------
#  B.2.1 — Elementos rigidizados uniformemente comprimidos
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class ResultadoAnchoEfectivo:
    """Resultado de aplicar B.2.1(a) (o B.3.1(a), que es un caso particular)."""
    b: float      # ancho plano real del elemento
    be: float     # ancho efectivo
    lam: float    # esbeltez λ, expresión (B.2.1-4)
    rho: float    # factor de reducción ρ (=1 si el elemento es 100% efectivo)
    k: float      # coeficiente de abolladura de placas usado
    fcr: float    # tensión crítica de abolladura, expresión (B.2.1-5)


def tension_critica_abolladura(b: float, t: float, k: float, E: float, mu: float) -> float:
    """
    Fcr — tensión crítica de abolladura elástica de una placa.
    CIRSOC 303-2009 art. B.2.1(a), expresión (B.2.1-5):
        Fcr = k·π²·E / [12·(1-μ²)·(b/t)²]
    """
    if t <= 0:
        raise ValueError(f"El espesor t debe ser positivo (t={t}).")
    return (k * math.pi ** 2 * E) / (12.0 * (1.0 - mu ** 2) * (b / t) ** 2)


def ancho_efectivo_b21(b: float, t: float, f: float, k: float, E: float, mu: float) -> ResultadoAnchoEfectivo:
    """
    Ancho efectivo be de un elemento RIGIDIZADO uniformemente comprimido.
    CIRSOC 303-2009 art. B.2.1(a), expresiones (B.2.1-1) a (B.2.1-5).

    Parámetros:
        b : ancho plano del elemento (excluyendo esquinas, B.1.1).
        t : espesor de la chapa.
        f : tensión de compresión en el elemento — para RESISTENCIA se usa
            Fy o Fn según el procedimiento de C.3.1.1/C.4 que corresponda;
            para DEFORMACIONES (Procedimiento I de B.2.1(b)) se usa fd, la
            tensión de compresión en servicio.
        k : coeficiente de abolladura de placas. k=4 para un elemento
            apoyado en un alma en cada borde longitudinal (caso B.2.1 puro).
            Para elementos NO rigidizados usar `ancho_efectivo_b31` (k=0,43).
        E, mu : módulo de elasticidad y coeficiente de Poisson del acero
                (Acero.E, Acero.nu en dominio.py).
    """
    fcr = tension_critica_abolladura(b, t, k, E, mu)
    if fcr <= 0:
        raise ValueError(f"La tensión crítica de abolladura fcr debe ser positiva (fcr={fcr}).")
    lam = math.sqrt(f / fcr)
    if lam <= 0.673:
        rho = 1.0
        be = b
    else:
        rho = min((1.0 - 0.22 / lam) / lam, 1.0)
        be = rho * b
    return ResultadoAnchoEfectivo(b=b, be=be, lam=lam, rho=rho, k=k, fcr=fcr)


# ---------------------------------------------------------------------------
#  B.3.1 — Elementos NO rigidizados uniformemente comprimidos
# ---------------------------------------------------------------------------
def ancho_efectivo_b31(b: float, t: float, f: float, E: float, mu: float) -> ResultadoAnchoEfectivo:
    """
    Ancho efectivo de un elemento NO rigidizado uniformemente comprimido
    (p.ej. un ala sin labio). CIRSOC 303-2009 art. B.3.1(a): idéntico a
    B.2.1(a) pero con k=0,43 fijo (Figura B.3-1).
    """
    return ancho_efectivo_b21(b, t, f, k=0.43, E=E, mu=mu)


# ---------------------------------------------------------------------------
#  B.2.3 — Almas y otros elementos rigidizados con tensión linealmente variable
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class ResultadoAlmaVariable:
    """Resultado de aplicar B.2.3(a) (alma en flexión, típicamente)."""
    be1: float   # ancho efectivo junto al borde más comprimido (f1)
    be2: float   # ancho efectivo junto al otro borde
    bee: float   # ancho efectivo intermedio bee (be de B.2.1 con f=f1, k de B.2.3)
    k: float     # coeficiente de abolladura, expresión (B.2.3-2) u (B.2.3-8)
    psi: float   # ψ = |f2/f1|


def anchos_efectivos_alma_b23(
    b_alma: float, t: float, f1: float, f2: float,
    h0: float, b0: float, E: float, mu: float,
    f2_es_traccion: bool = True,
) -> ResultadoAlmaVariable:
    """
    Anchos efectivos be1, be2 de un alma (u otro elemento rigidizado) con
    tensión linealmente variable. CIRSOC 303-2009 art. B.2.3(a).

    Parámetros:
        b_alma : ancho plano del alma (o elemento) que se está reduciendo
                 (el `b` que entra en B.2.1 para calcular bee).
        t      : espesor.
        f1     : tensión en el borde MÁS comprimido (f1 ≥ |f2| si ambas
                 son de compresión). Es el `f` que entra en B.2.1 para bee.
        f2     : tensión en el otro borde.
        h0     : altura total EXTERIOR del alma (Figura B.2-3).
        b0     : ancho total EXTERIOR del ala comprimida (Figura B.2-3) —
                 solo se usa para decidir si h0/b0 ≤ 4 ó > 4.
        f2_es_traccion : True (caso típico de flexión, B.2.3(a)(1)): f1
                 comprime, f2 tracciona -> k = 4+2(1+ψ)³+2(1+ψ).
                 False (B.2.3(a)(2), f1 y f2 ambas de compresión):
                 k = 4+2(1-ψ)³+2(1-ψ).
    """
    psi = abs(f2 / f1)
    if f2_es_traccion:
        k = 4.0 + 2.0 * (1.0 + psi) ** 3 + 2.0 * (1.0 + psi)          # (B.2.3-2)
    else:
        k = 4.0 + 2.0 * (1.0 - psi) ** 3 + 2.0 * (1.0 - psi)          # (B.2.3-8)

    bee = ancho_efectivo_b21(b_alma, t, f1, k=k, E=E, mu=mu).be

    if not f2_es_traccion:
        be1 = bee / (3.0 - psi)                                       # (B.2.3-9)
        be2 = bee - be1                                                # (B.2.3-10)
    elif h0 / b0 <= 4.0:
        be1 = bee / (3.0 + psi)                                        # (B.2.3-3)
        be2 = bee / 2.0 if psi > 0.236 else bee - be1                  # (B.2.3-4/5)
    else:
        be1 = bee / (3.0 + psi)                                        # (B.2.3-6)
        be2 = bee / (1.0 + psi) - be1                                   # (B.2.3-7)

    return ResultadoAlmaVariable(be1=be1, be2=be2, bee=bee, k=k, psi=psi)


# ---------------------------------------------------------------------------
#  B.3.2 — Elementos no rigidizados y rigidizadores de borde con tensión variable
#  (acá se usa solo como paso intermedio de B.4.2: d's, el ancho efectivo del
#  labio ANTES de reducirlo por (RI)).
# ---------------------------------------------------------------------------
def ancho_efectivo_labio_b32(d: float, t: float, f3: float, E: float, mu: float) -> ResultadoAnchoEfectivo:
    """
    d's — ancho efectivo del labio (rigidizador de borde) tratado como
    elemento NO rigidizado con tensión f3. CIRSOC 303 art. B.3.2(a): misma
    fórmula que B.3.1 (k=0,43), pero con la tensión propia del labio, f3
    (Figura B.4-2) — no necesariamente igual a la tensión f del ala.

    d  : ancho plano REAL del labio (dimensión geométrica, no reducida).
    f3 : tensión de compresión en el labio. Para compresión axial pura del
         ala (uniforme, sin gradiente propio a lo largo del labio) f3 = f;
         en general lo calcula quien orquesta el bloque, a partir de la
         distribución de tensiones de la sección efectiva.
    """
    return ancho_efectivo_b21(d, t, f3, k=0.43, E=E, mu=mu)


# ---------------------------------------------------------------------------
#  B.4 / B.4.2 — Elemento uniformemente comprimido con UN RIGIDIZADOR DE BORDE
#  (labio simple, θ=90° — el único caso que soporta hoy PerfilCZ).
# ---------------------------------------------------------------------------
def valor_S(f: float, E: float) -> float:
    """S, expresión (B.4-1): S = 1,28·√(E/f)."""
    return 1.28 * math.sqrt(E / f)


def momento_inercia_rigidizador(d: float, t: float, theta_grados: float = 90.0) -> float:
    """Is del labio real, expresión (B.4-2): Is = d³·t·sen²(θ) / 12."""
    theta = math.radians(theta_grados)
    return (d ** 3 * t * math.sin(theta) ** 2) / 12.0


def coeficiente_k_b42(RI: float, n: float, D: float, b: float) -> float:
    """
    k de la Tabla B.4-1 para labio rigidizador simple (140° ≥ θ ≥ 40°),
    en función de RI=Is/Ia y de la razón D/b.

    Casos límite (verificación física, no solo de fórmula):
      RI=0 (rigidizador sin ningún aporte) -> k=0,43, igual que un elemento
        NO rigidizado (B.3.1) — el labio "no ayuda" y el ala se comporta
        como si no tuviera borde soportado.
      RI=1 y D/b≤0,25 -> k=4,00, igual que un elemento totalmente
        rigidizado (B.2.1, k=4) — el labio es tan efectivo como una
        segunda alma.
    """
    Db = D / b
    if Db <= 0.25:
        k = 3.57 * RI ** n + 0.43
    elif Db <= 0.8:
        k = (4.82 - 5.0 * Db) * RI ** n + 0.43
    else:
        raise ValueError(
            f"D/b={Db:.3f} > 0,8: fuera del rango de la Tabla B.4-1 para "
            "labio rigidizador simple (no soportado)."
        )
    return min(k, 4.0)


@dataclass(frozen=True)
class ResultadoRigidizadorBorde:
    """Resultado de aplicar B.4.2(a) a un ala con labio simple."""
    be: float                  # ancho efectivo del ala (con aporte del labio)
    be1: float                 # B.4.2-2 o B.4.2-5 (junto al borde libre/labio)
    be2: float                 # B.4.2-2 o B.4.2-6 (junto al alma)
    ds: float                  # ancho efectivo REDUCIDO del labio (B.4.2-3/7)
    Ia: float                  # momento de inercia necesario, (B.4.2-10)
    Is: float                  # momento de inercia real del labio, (B.4-2)
    RI: float                  # Is/Ia ≤ 1
    n: float                   # exponente, (B.4.2-11)
    k: float                   # coeficiente de abolladura usado para be
    S: float                   # (B.4-1)
    requiere_rigidizador: bool  # False si b/t ≤ 0,328·S (Ia=0, be=b directo)


def ancho_efectivo_b42(
    b: float, t: float, d: float, D: float, f: float, f3: float,
    E: float, mu: float, theta_grados: float = 90.0,
) -> ResultadoRigidizadorBorde:
    """
    Ancho efectivo de un ala con RIGIDIZADOR DE BORDE (labio simple, único
    caso soportado: 40°≤θ≤140°, D/b≤0,8). CIRSOC 303-2009 art. B.4.2(a).

    Parámetros:
        b  : ancho plano del ala (el elemento que el labio rigidiza).
        t  : espesor.
        d  : ancho plano REAL del labio (para Is y d's, NO reducido).
        D  : longitud total EXTERIOR del labio (para D/b de la Tabla B.4-1).
        f  : tensión de compresión en el ala (para B.2.1 de be, y para S).
        f3 : tensión de compresión en el labio (para d's, art. B.3.2 — ver
             `ancho_efectivo_labio_b32`). En compresión uniforme del ala,
             sin gradiente propio del labio, f3 = f.
        theta_grados : ángulo del labio respecto del ala (90° por defecto).
    """
    S = valor_S(f, E)
    bt = b / t

    d_prima_s = ancho_efectivo_labio_b32(d, t, f3=f3, E=E, mu=mu).be
    Is = momento_inercia_rigidizador(d, t, theta_grados)

    if bt <= 0.328 * S:
        # (B.4.2-1) a (B.4.2-4): no se requiere rigidizador, be=b directo.
        return ResultadoRigidizadorBorde(
            be=b, be1=b / 2.0, be2=b / 2.0, ds=d_prima_s,
            Ia=0.0, Is=Is, RI=0.0, n=1.0 / 3.0, k=4.0, S=S,
            requiere_rigidizador=False,
        )

    Ia = min(
        399.0 * t ** 4 * ((bt / S) - 0.328) ** 3,       # (B.4.2-10)
        t ** 4 * (115.0 * (bt / S) + 5.0),
    )
    Ia = max(Ia, 1e-12)   # evita división por cero si Ia numérico ~0
    RI = min(Is / Ia, 1.0)                                # (B.4.2-9)
    n = max(0.582 - bt / (4.0 * S), 1.0 / 3.0)            # (B.4.2-11)

    k = coeficiente_k_b42(RI, n, D, b)
    be = ancho_efectivo_b21(b, t, f, k=k, E=E, mu=mu).be   # B.2.1 con este k
    be1 = (be / 2.0) * RI                                  # (B.4.2-5)
    be2 = be - be1                                          # (B.4.2-6)
    ds = d_prima_s * RI                                     # (B.4.2-7)

    return ResultadoRigidizadorBorde(
        be=be, be1=be1, be2=be2, ds=ds, Ia=Ia, Is=Is, RI=RI, n=n, k=k, S=S,
        requiere_rigidizador=True,
    )
