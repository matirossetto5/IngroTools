"""
Generación automática de combinaciones de carga a partir de las hipótesis
por tipo de acción.

- ÚLTIMAS (Estados Límites Últimos): CIRSOC 101 — combinaciones A.4.3-1 a -7.
- SERVICIO (tensiones admisibles): combinaciones ASD (base ASCE 7-05, adoptada
  por CIRSOC 101), usadas por las verificaciones geotécnicas (Bloque A).

Reglas de agrupamiento (definidas con el usuario):
- D, L, Lr, S, R, H, F, T: se SUMAN dentro de cada tipo (actúan simultáneas).
- W y E: cada hipótesis se evalúa POR SEPARADO (envolvente direccional).

Los grupos "ó" (p. ej. `Lr ó S ó R`) se expanden en una combinación por cada
alternativa realmente presente (con carga no nula). Los términos nulos no
aparecen en el nombre de la combinación. Al final se eliminan duplicados.

Factores f1, f2 y de viento: ver `OpcionesCombinacion`.
"""

from __future__ import annotations

from ..core.acciones import (
    TipoAccion, Solicitacion, HipotesisCarga, OpcionesCombinacion, CERO,
)
from ..core.solicitaciones import Combinacion, TipoCombinacion


# --- Estructuras auxiliares -------------------------------------------------
class _Term:
    """Un término factor·acción con su etiqueta para el nombre de la combinación."""

    __slots__ = ("factor", "etiqueta", "solic")

    def __init__(self, factor: float, etiqueta: str, solic: Solicitacion):
        self.factor = factor
        self.etiqueta = etiqueta
        self.solic = solic

    @property
    def presente(self) -> bool:
        return not self.solic.es_nula()

    def aporte(self) -> Solicitacion:
        return self.solic.escalar(self.factor)

    def nombre(self) -> str:
        f = self.factor
        pref = "" if abs(f - 1.0) < 1e-9 else f"{f:g}·"
        return f"{pref}{self.etiqueta}"


def _agrupar(hipotesis: list[HipotesisCarga]):
    """Devuelve (suma_por_tipo, listas_por_tipo)."""
    suma = {t: CERO for t in TipoAccion}
    listas = {t: [] for t in TipoAccion}
    for h in hipotesis:
        suma[h.tipo] = suma[h.tipo] + h.solic
        listas[h.tipo].append(h)
    return suma, listas


def _combinar(nombre_eq: str, tipo: TipoCombinacion,
              fijos: list[_Term], grupos_alt: list[list[_Term]]) -> list[Combinacion]:
    """Construye combinaciones: términos fijos + producto de una alternativa
    presente por cada grupo. Los grupos sin alternativas presentes se omiten.
    """
    base = CERO
    partes_fijas = []
    for t in fijos:
        if t.presente:
            base = base + t.aporte()
            partes_fijas.append(t.nombre())

    # Solo alternativas presentes; grupos vacíos se descartan.
    grupos = [[t for t in g if t.presente] for g in grupos_alt]
    grupos = [g for g in grupos if g]

    combos: list[Combinacion] = []

    def _rec(i: int, acum: Solicitacion, partes: list[str]):
        if i == len(grupos):
            nombre = f"{nombre_eq}: " + " + ".join(partes) if partes else nombre_eq
            combos.append(Combinacion(
                nombre=nombre, tipo=tipo,
                N=acum.N, Vx=acum.Vx, Vy=acum.Vy, Mx=acum.Mx, My=acum.My))
            return
        for t in grupos[i]:
            _rec(i + 1, acum + t.aporte(), partes + [t.nombre()])

    _rec(0, base, list(partes_fijas))
    return combos


def _dedupe(combos: list[Combinacion]) -> list[Combinacion]:
    vistos = {}
    out = []
    for c in combos:
        clave = tuple(round(v, 6) for v in (c.N, c.Vx, c.Vy, c.Mx, c.My))
        if clave not in vistos:
            vistos[clave] = True
            out.append(c)
    return out


# --- Combinaciones ÚLTIMAS (A.4.3) -----------------------------------------
def generar_ultimas(hipotesis: list[HipotesisCarga],
                    op: OpcionesCombinacion | None = None) -> list[Combinacion]:
    op = op or OpcionesCombinacion()
    R, listas = _agrupar(hipotesis)
    U = TipoCombinacion.ULTIMA
    fw = op.factor_viento
    fw_acomp = op.factor_viento_acompanante
    f1, f2 = op.f1, op.f2
    W_list, E_list = listas[TipoAccion.W], listas[TipoAccion.E]
    combos: list[Combinacion] = []

    # A.4.3-1: 1.4(D + F)
    combos += _combinar("A.4.3-1", U,
                        [_Term(1.4, "D", R[TipoAccion.D]), _Term(1.4, "F", R[TipoAccion.F])],
                        [])

    # A.4.3-2: 1.2(D+F+T) + 1.6(L+H) + 0.5·(Lr ó S ó R)
    # (el 0.5 es fijo para todo el grupo (Lr,S,R); f1 solo afecta al término L)
    combos += _combinar("A.4.3-2", U,
        [_Term(1.2, "D", R[TipoAccion.D]), _Term(1.2, "F", R[TipoAccion.F]),
         _Term(1.2, "T", R[TipoAccion.T]),
         _Term(1.6, "L", R[TipoAccion.L]), _Term(1.6, "H", R[TipoAccion.H])],
        [[_Term(0.5, "Lr", R[TipoAccion.Lr]), _Term(0.5, "S", R[TipoAccion.S]),
          _Term(0.5, "R", R[TipoAccion.R])]])

    # A.4.3-3: 1.2D + 1.6(Lr ó S ó R) + (f1·L ó 0.8·W)   [0.8 = fw/2; 0.5 con W último]
    grupo_w = [_Term(f1, "L", R[TipoAccion.L])] + \
              [_Term(fw_acomp, f"W:{h.nombre}", h.solic) for h in W_list]
    combos += _combinar("A.4.3-3", U,
        [_Term(1.2, "D", R[TipoAccion.D])],
        [[_Term(1.6, "Lr", R[TipoAccion.Lr]), _Term(1.6, "S", R[TipoAccion.S]),
          _Term(1.6, "R", R[TipoAccion.R])],
         grupo_w])

    # A.4.3-4: 1.2D + fw·W + f1·L + 0.5·(Lr ó S ó R)   [una por hipótesis W]
    for h in W_list:
        combos += _combinar("A.4.3-4", U,
            [_Term(1.2, "D", R[TipoAccion.D]),
             _Term(fw, f"W:{h.nombre}", h.solic),
             _Term(f1, "L", R[TipoAccion.L])],
            [[_Term(0.5, "Lr", R[TipoAccion.Lr]), _Term(0.5, "S", R[TipoAccion.S]),
              _Term(0.5, "R", R[TipoAccion.R])]])

    # A.4.3-5: 1.2D + 1.0E + f1·(L+Lr) + f2·S   [una por hipótesis E]
    for h in E_list:
        combos += _combinar("A.4.3-5", U,
            [_Term(1.2, "D", R[TipoAccion.D]),
             _Term(1.0, f"E:{h.nombre}", h.solic),
             _Term(f1, "L", R[TipoAccion.L]), _Term(f1, "Lr", R[TipoAccion.Lr]),
             _Term(f2, "S", R[TipoAccion.S])],
            [])

    # A.4.3-6: 0.9D + (fw·W ó 1.0E) + 1.6H   [una por hipótesis W y por hipótesis E]
    for h in W_list:
        combos += _combinar("A.4.3-6", U,
            [_Term(0.9, "D", R[TipoAccion.D]), _Term(fw, f"W:{h.nombre}", h.solic),
             _Term(1.6, "H", R[TipoAccion.H])], [])
    for h in E_list:
        combos += _combinar("A.4.3-6", U,
            [_Term(0.9, "D", R[TipoAccion.D]), _Term(1.0, f"E:{h.nombre}", h.solic),
             _Term(1.6, "H", R[TipoAccion.H])], [])

    # A.4.3-7 (industrial, opcional): 1.2D + 1.6L + (f1·Lr ó 0.5·S ó 0.5·R) + 0.8W   [0.8 = fw/2]
    if op.incluir_industrial:
        for h in W_list:
            combos += _combinar("A.4.3-7", U,
                [_Term(1.2, "D", R[TipoAccion.D]), _Term(1.6, "L", R[TipoAccion.L]),
                 _Term(fw_acomp, f"W:{h.nombre}", h.solic)],
                [[_Term(f1, "Lr", R[TipoAccion.Lr]), _Term(0.5, "S", R[TipoAccion.S]),
                  _Term(0.5, "R", R[TipoAccion.R])]])

    return _dedupe(combos)


# --- Combinaciones de SERVICIO (tensiones admisibles) ----------------------
def generar_servicio(hipotesis: list[HipotesisCarga],
                     op: OpcionesCombinacion | None = None) -> list[Combinacion]:
    op = op or OpcionesCombinacion()
    R, listas = _agrupar(hipotesis)
    SV = TipoCombinacion.SERVICIO
    W_list, E_list = listas[TipoAccion.W], listas[TipoAccion.E]
    combos: list[Combinacion] = []
    D = _Term(1.0, "D", R[TipoAccion.D])
    fws = op.factor_viento_servicio   # 1.0 con W de servicio, 0.6 con W de nivel último

    # S-1: D
    combos += _combinar("Serv-1", SV, [D], [])
    # S-2: D + L
    combos += _combinar("Serv-2", SV, [D, _Term(1.0, "L", R[TipoAccion.L])], [])
    # S-3: D + (Lr ó S ó R)
    combos += _combinar("Serv-3", SV, [D],
        [[_Term(1.0, "Lr", R[TipoAccion.Lr]), _Term(1.0, "S", R[TipoAccion.S]),
          _Term(1.0, "R", R[TipoAccion.R])]])
    # S-4: D + 0.75L + 0.75(Lr ó S ó R)
    combos += _combinar("Serv-4", SV, [D, _Term(0.75, "L", R[TipoAccion.L])],
        [[_Term(0.75, "Lr", R[TipoAccion.Lr]), _Term(0.75, "S", R[TipoAccion.S]),
          _Term(0.75, "R", R[TipoAccion.R])]])
    # S-5: D + (W ó 0.7E)   [W × fws: 1.0 con W de servicio, 0.6 con W último]
    grupo_we = [_Term(fws, f"W:{h.nombre}", h.solic) for h in W_list] + \
               [_Term(0.7, f"E:{h.nombre}", h.solic) for h in E_list]
    if grupo_we:
        combos += _combinar("Serv-5", SV, [D], [grupo_we])
    # S-6: D + 0.75L + 0.75(W ó 0.7E) + 0.75(Lr ó S ó R)
    grupo_we_075 = [_Term(0.75 * fws, f"W:{h.nombre}", h.solic) for h in W_list] + \
                   [_Term(0.75 * 0.7, f"E:{h.nombre}", h.solic) for h in E_list]
    if grupo_we_075:
        combos += _combinar("Serv-6", SV, [D, _Term(0.75, "L", R[TipoAccion.L])],
            [grupo_we_075,
             [_Term(0.75, "Lr", R[TipoAccion.Lr]), _Term(0.75, "S", R[TipoAccion.S]),
              _Term(0.75, "R", R[TipoAccion.R])]])
    # S-7: 0.6D + W   |   S-8: 0.6D + 0.7E   (control de vuelco/levantamiento)
    for h in W_list:
        combos += _combinar("Serv-7", SV,
            [_Term(0.6, "D", R[TipoAccion.D]), _Term(fws, f"W:{h.nombre}", h.solic)], [])
    for h in E_list:
        combos += _combinar("Serv-8", SV,
            [_Term(0.6, "D", R[TipoAccion.D]), _Term(0.7, f"E:{h.nombre}", h.solic)], [])

    return _dedupe(combos)


def generar_todas(hipotesis: list[HipotesisCarga],
                  op: OpcionesCombinacion | None = None) -> list[Combinacion]:
    """Genera servicio + últimas (el orden es el que verá el usuario)."""
    return generar_servicio(hipotesis, op) + generar_ultimas(hipotesis, op)
