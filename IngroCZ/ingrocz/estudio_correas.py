"""
Estudio paramétrico de correas — IngroCZ.

Para cada combinación de ubicación (cubierta, lateral, ... — una correa de
REFERENCIA por ubicación, de donde salen las cargas, el acero, la
pendiente, etc.), tipo de perfil (C/Z), luz entre pórticos y separación
entre correas, busca la solución MÁS LIVIANA por m² (correa + tillas):

  - prueba 0..`max_tillas` tillas;
  - para cada cantidad, recorre la lista de perfiles de STOCK ordenada por
    peso y toma el primero que VERIFICA (todas las verificaciones
    normativas de la herramienta, `verifica_global`);
  - se queda con la combinación (perfil, tillas) de menor kg/m² total.

No inventa reglas nuevas: cada caso se arma como un caso normal de la
interfaz (`entrada.construir_entrada`), así que valen los mismos criterios
fijos (LTB, combinaciones CIRSOC 101, Z siempre continua con empalme) y
el mismo cálculo (`calcular_correa`, o con empalme
`calcular_correa_verificacion_empalmes`, que verifica los dos tramos).

Peso de sección = desarrollo exterior × t × densidad (mismo criterio que
la planilla "Análisis de correas" que esto reemplaza). Largo de pieza Z =
L·(1 + fracción de empalme total, 20%): un solape por pieza.
"""

from __future__ import annotations

import copy
import logging
import re
from dataclasses import dataclass, field
from typing import Callable

from .dominio import Acero, PerfilCZ
from .materiales import F_24
from .entrada import construir_entrada, FRACCION_EMPALME_Z_POR_LADO
from .geometria_seccion import propiedades_brutas, peso_lineal_kg_m
from .main import calcular_correa, calcular_correa_verificacion_empalmes

logger = logging.getLogger(__name__)

FRACCION_EMPALME_Z_TOTAL = 2.0 * FRACCION_EMPALME_Z_POR_LADO
N_LUCES_Z_POR_DEFECTO = 4   # si la correa de referencia es de un solo tramo


# ===========================================================================
#  Perfiles de stock
# ===========================================================================
@dataclass(frozen=True)
class PerfilStock:
    """Perfil de la lista de stock, por sus medidas exteriores [mm].
    C: b1 = b2. Z: b1 = ala superior, b2 = ala inferior."""
    tipo: str
    h: float
    b1: float
    b2: float
    c: float
    t: float

    @property
    def nombre(self) -> str:
        def n(v):
            return f"{v:g}"
        t = f"{self.t:.2f}".replace(".", ",")
        if self.tipo == "C":
            return f"C{n(self.h)}x{n(self.b1)}x{n(self.c)}x{t}"
        return f"Z{n(self.h)}x{n(self.b1)}x{n(self.b2)}x{n(self.c)}x{t}"

    @property
    def desarrollo_mm(self) -> float:
        return self.h + self.b1 + self.b2 + 2 * self.c

    def peso_kg_m(self, densidad_kg_m3: float) -> float:
        return peso_lineal_kg_m(self.a_perfil_cz(F_24), densidad_kg_m3)   # el acero no influye

    def a_perfil_cz(self, acero: Acero) -> PerfilCZ:
        """Mismo criterio que el catálogo (`catalogo.py`): R interior = t."""
        return PerfilCZ(
            tipo=self.tipo, H=self.h / 10.0, B=self.b1 / 10.0,
            B2=(self.b2 / 10.0 if self.tipo == "Z" else None),
            D=self.c / 10.0, t=self.t / 10.0, R=self.t / 10.0, acero=acero,
        )


_RE_NUM = r"(\d+(?:[.,]\d+)?)"


def parsear_perfil(texto: str) -> PerfilStock:
    """'C180x60x20x1,60' (C h×b×c×t) o 'Z240x80x72x25x2,00' (Z h×b1×b2×c×t).
    Acepta espacios, 'x'/'X'/'×' y coma o punto decimal."""
    s = texto.strip().upper().replace(" ", "").replace("×", "X")
    if not s or s[0] not in "CZ":
        raise ValueError(f"Perfil {texto!r}: debe empezar con C o Z.")
    nums = [float(v.replace(",", ".")) for v in re.findall(_RE_NUM, s[1:])]
    if s[0] == "C":
        if len(nums) != 4:
            raise ValueError(f"Perfil {texto!r}: una C se escribe h x b x c x t (4 medidas).")
        h, b, c, t = nums
        return PerfilStock("C", h, b, b, c, t)
    if len(nums) != 5:
        raise ValueError(f"Perfil {texto!r}: una Z se escribe h x b1 x b2 x c x t (5 medidas).")
    h, b1, b2, c, t = nums
    return PerfilStock("Z", h, b1, b2, c, t)


def parsear_lista_numeros(texto: str) -> list[float]:
    """'5 6 7,5' o '5; 6; 7.5' -> [5.0, 6.0, 7.5]: separados por espacios o
    punto y coma, con coma o punto decimal (sin repetidos, ordenados)."""
    valores = []
    for parte in re.split(r"[;\s]+", texto.strip()):
        if not parte:
            continue
        try:
            v = float(parte.replace(",", "."))
        except ValueError:
            raise ValueError(f"{parte!r} no es un número (separá los valores con espacios o ';').") from None
        if not v > 0:
            raise ValueError(f"{parte!r}: tiene que ser mayor que cero.")
        valores.append(v)
    if not valores:
        raise ValueError("Ingresá al menos un valor.")
    return sorted(set(valores))


def parsear_lista_perfiles(texto: str) -> list[PerfilStock]:
    """Una designación por línea (las vacías y las que empiezan con # se ignoran)."""
    perfiles = []
    for linea in texto.splitlines():
        linea = linea.strip()
        if linea and not linea.startswith("#"):
            perfiles.append(parsear_perfil(linea))
    return perfiles


# Lista de stock inicial: la hoja "Perfiles" de la planilla "Análisis de
# correas" de la empresa. Se puede editar desde el diálogo del estudio.
STOCK_POR_DEFECTO_TEXTO = """\
C180x60x20x1,60
C180x60x20x2,00
C200x60x20x1,60
C200x80x30x1,60
C200x80x30x2,00
C220x80x30x1,60
C220x80x30x2,00
C240x80x30x1,60
C240x80x30x2,00
C280x80x30x2,50
C280x80x30x3,20
C300x80x30x2,00
C300x80x30x2,50
C300x80x30x3,20
C300x90x30x2,50
C300x90x30x3,20
Z140x60x55x20x1,60
Z160x60x55x20x1,60
Z160x60x55x20x2,00
Z180x60x55x25x2,00
Z180x80x72x25x2,00
Z200x60x55x25x2,00
Z200x80x72x25x2,00
Z220x80x72x25x2,00
Z240x80x72x25x2,00
Z260x80x72x25x2,00
Z260x80x72x25x2,50
Z280x80x72x25x2,00
Z280x80x72x25x2,50
Z280x80x72x25x3,20
Z300x80x72x25x2,00
Z300x80x72x25x2,50
Z300x80x72x25x3,20
"""


def stock_por_defecto() -> list[PerfilStock]:
    return parsear_lista_perfiles(STOCK_POR_DEFECTO_TEXTO)


# ===========================================================================
#  Parámetros y resultado
# ===========================================================================
@dataclass
class ParametrosEstudio:
    luces_m: list[float] = field(default_factory=lambda: [5.0, 6.0, 7.0, 8.0, 9.0, 10.0])
    separaciones_m: list[float] = field(default_factory=lambda: [0.9, 1.0, 1.1, 1.2])
    tipos: list[str] = field(default_factory=lambda: ["C", "Z"])
    stock: list[PerfilStock] = field(default_factory=stock_por_defecto)
    max_tillas: int = 6
    # Tilla (ángulo de chapa plegada): peso = desarrollo × espesor × densidad
    tilla_perfil: str = "L30x30x1,6 – chapa galv. cal. 16"
    tilla_desarrollo_mm: float = 60.0
    tilla_espesor_mm: float = 1.6
    tilla_descuento_mm: float = 0.0   # largo de cada tramo = separación − descuento
    densidad_kg_m3: float = 7850.0

    @property
    def tilla_peso_kg_m(self) -> float:
        return self.tilla_desarrollo_mm * self.tilla_espesor_mm * self.densidad_kg_m3 / 1e6


@dataclass
class FilaEstudio:
    ubicacion: str
    tipo: str
    luz_m: float
    separacion_m: float
    perfil: PerfilStock | None        # None = ningún perfil del stock verifica
    n_tillas: int = 0
    peso_kg_m: float = 0.0
    solape_m: float = 0.0
    largo_pieza_m: float = 0.0
    peso_pieza_kg: float = 0.0
    correas_kg_m2: float = 0.0
    tillas_kg_m2: float = 0.0
    ratio: float = 0.0
    gobernante: str = ""
    area_cm2: float = 0.0
    Ix_cm4: float = 0.0
    Sx_cm3: float = 0.0
    Iy_cm4: float = 0.0
    observaciones: str = ""

    @property
    def total_kg_m2(self) -> float:
        return self.correas_kg_m2 + self.tillas_kg_m2

    @property
    def lu_m(self) -> float:
        return self.luz_m / (self.n_tillas + 1)

    @property
    def tiene_solucion(self) -> bool:
        return self.perfil is not None


# ===========================================================================
#  Cálculo
# ===========================================================================
def _caso_para(ref: dict, perfil: PerfilStock, luz: float, sep: float, n_tillas: int) -> dict:
    """Caso de la interfaz a partir de la correa de referencia, con el
    perfil de stock (modo manual), la luz, separación y tillas del caso."""
    caso = copy.deepcopy(ref)
    p = caso["perfil"]
    p.update({"modo": "manual", "tipo": perfil.tipo, "H_mm": perfil.h, "B_mm": perfil.b1,
              "B2_mm": (perfil.b2 if perfil.tipo == "Z" else ""), "D_mm": perfil.c,
              "t_mm": perfil.t, "R_mm": perfil.t,
              "armado_tipo": "simple", "armado_separacion_almas_mm": 0.0})
    g = caso["geometria"]
    g.update({"separacion_porticos_m": luz, "separacion_correas_m": sep, "n_tillas": n_tillas,
              "usar_t_intermedio": False})
    g.pop("solapes", None)
    if perfil.tipo == "C":
        # C: simplemente apoyada (sin solape), como en la planilla de referencia.
        g.update({"condicion_apoyo": "simple", "n_luces": 1, "longitud_solape_m": 0.0})
    else:
        # Z: continua (lo fuerza `entrada.geometria_efectiva`), con los
        # pórticos de la correa de referencia.
        if int(g.get("n_luces", 1)) < 2:
            g["n_luces"] = N_LUCES_Z_POR_DEFECTO
    return caso


def evaluar(ref: dict, perfil: PerfilStock, luz: float, sep: float, n_tillas: int):
    """(verifica, ratio, gobernante, error) de un perfil en un caso."""
    try:
        pf, geo, hip, op, cfg, _, verificar_empalme, _ = construir_entrada(
            _caso_para(ref, perfil, luz, sep, n_tillas))
        if verificar_empalme:
            r = calcular_correa_verificacion_empalmes(pf, geo, hip, op, cfg)
            tramos = [r.con_empalme, r.sin_empalme]
            peor = max(tramos, key=lambda t: t.ratio_max_global)
            return r.verifica_global, peor.ratio_max_global, peor.gobernante.nombre, None
        r = calcular_correa(pf, geo, hip, op, cfg)
        return r.verifica_global, r.ratio_max_global, r.gobernante.nombre, None
    except (ValueError, ArithmeticError, KeyError) as exc:
        return False, float("inf"), "", str(exc)
    except Exception as exc:  # noqa: BLE001 -- un perfil con error no tumba el estudio
        logger.exception("Error interno evaluando %s", perfil.nombre)
        return False, float("inf"), "", f"Error interno ({type(exc).__name__}): {exc}"


def _correas_kg_m2(perfil: PerfilStock, luz: float, sep: float, p: ParametrosEstudio) -> float:
    largo = luz * (1 + (FRACCION_EMPALME_Z_TOTAL if perfil.tipo == "Z" else 0.0))
    return perfil.peso_kg_m(p.densidad_kg_m3) * largo / (luz * sep)


def _tillas_kg_m2(n: int, luz: float, sep: float, p: ParametrosEstudio) -> float:
    return n * (sep - p.tilla_descuento_mm / 1000.0) * p.tilla_peso_kg_m / (luz * sep)


def resolver_caso(ref: dict, ubicacion: str, tipo: str, luz: float, sep: float,
                  p: ParametrosEstudio) -> FilaEstudio:
    """La solución más liviana (perfil + tillas) para un caso."""
    stock = sorted((s for s in p.stock if s.tipo == tipo), key=lambda s: s.peso_kg_m(p.densidad_kg_m3))
    mejor = None   # (total, perfil, n, ratio, gobernante)
    for n in range(p.max_tillas + 1):
        tillas = _tillas_kg_m2(n, luz, sep, p)
        if mejor is not None and tillas >= mejor[0]:
            break   # más tillas ya no puede mejorar
        for perfil in stock:
            total = _correas_kg_m2(perfil, luz, sep, p) + tillas
            if mejor is not None and total >= mejor[0]:
                break   # el stock está ordenado por peso: los siguientes son peores
            ok, ratio, gob, _ = evaluar(ref, perfil, luz, sep, n)
            if ok:
                mejor = (total, perfil, n, ratio, gob)
                break

    fila = FilaEstudio(ubicacion=ubicacion, tipo=tipo, luz_m=luz, separacion_m=sep, perfil=None)
    if mejor is None:
        fila.observaciones = (f"Ningún perfil {tipo} del stock verifica con hasta "
                              f"{p.max_tillas} tillas.")
        return fila

    _, perfil, n, ratio, gob = mejor
    bruta = propiedades_brutas(perfil.a_perfil_cz(F_24))   # props. geométricas: el acero no influye
    fila.perfil = perfil
    fila.n_tillas = n
    fila.peso_kg_m = perfil.peso_kg_m(p.densidad_kg_m3)
    fila.solape_m = luz * FRACCION_EMPALME_Z_TOTAL if tipo == "Z" else 0.0
    fila.largo_pieza_m = luz + fila.solape_m
    fila.peso_pieza_kg = fila.peso_kg_m * fila.largo_pieza_m
    fila.correas_kg_m2 = _correas_kg_m2(perfil, luz, sep, p)
    fila.tillas_kg_m2 = _tillas_kg_m2(n, luz, sep, p)
    fila.ratio = ratio
    fila.gobernante = gob
    fila.area_cm2 = bruta.area
    fila.Ix_cm4 = bruta.Ix
    fila.Sx_cm3 = min(bruta.Sx_sup, bruta.Sx_inf)
    fila.Iy_cm4 = bruta.Iy
    return fila


def ejecutar_estudio(
    referencias: dict[str, dict],
    p: ParametrosEstudio,
    progreso: Callable[[int, int, str], None] | None = None,
) -> list[FilaEstudio]:
    """`referencias`: {nombre de ubicación: caso de la correa de referencia}.
    `progreso(hechos, total, texto)` se llama antes de cada caso."""
    casos = [(u, t, L, s) for u in referencias for t in p.tipos
             for s in p.separaciones_m for L in p.luces_m]
    filas = []
    for i, (u, t, L, s) in enumerate(casos):
        if progreso:
            progreso(i, len(casos), f"{u} — {t} — L={L:g} m, s={s:g} m")
        filas.append(resolver_caso(referencias[u], u, t, L, s, p))
    if progreso:
        progreso(len(casos), len(casos), "Listo.")
    return filas
