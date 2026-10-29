"""
Cargas y combinaciones — IngroCZ.

Referencia normativa: CIRSOC 101-2025 (combinaciones A.4.3, permanentes y
sobrecargas), CIRSOC 102-2025 (viento), INPRES-CIRSOC 103 (sismo, si aplica).

Este módulo hace DOS cosas, en dos pasos bien separados:

  PASO 1 — `carga_correa_local()`: toma UNA hipótesis (como la ingresa el
  usuario, igual que en Ingroma Fundar: Tipo + Nombre + valor) y la convierte
  en una `SolicitacionCorrea` (q_fuerte, q_debil) en kN/m, aplicando:
    (a) ancho tributario:  q_línea = valor × separación_entre_correas
        `valor` es por m² de SUPERFICIE de cubierta (medida sobre el faldón,
        igual que la separación entre correas): no se aplica ningún cos θ
        de proyección. Para una acción dada por m² de PROYECCIÓN HORIZONTAL
        (típicamente Lr o nieve) esto sobrestima la carga en 1/cos θ (≈1,5 %
        a 10°), del lado seguro; para cargarla exacta, ingresar valor·cos θ.
    (b) descomposición biaxial según la pendiente de cubierta:
          - acciones GRAVITATORIAS (D, L, Lr, S, R): verticales (la carga
            de línea de (a) es vertical), se descomponen
                q_fuerte = q_línea · cos(pendiente)
                q_debil  = q_línea · sen(pendiente)
          - viento (W) y el resto (E, H, F, T): se ingresan YA perpendiculares
            al plano de cubierta -> van directo al eje fuerte, q_debil = 0.

  PASO 2 — `generar_ultimas()` / `generar_servicio()` / `generar_todas()`:
  arman las combinaciones lineales de esas `SolicitacionCorrea`, con la MISMA
  lógica que `fundar/calculo/combinaciones.py` (CIRSOC 101 A.4.3-1 a -7 para
  mayoradas; Serv-1 a -8 ASD para servicio). Como la combinación es una
  operación LINEAL, es indiferente combinar antes o después de descomponer;
  se combina DESPUÉS de descomponer porque D y W se descomponen distinto.

Principio rector (no negociable, ver ARQUITECTURA_FASE0.md): las
combinaciones SERVICIO y ÚLTIMA nunca se mezclan. `generar_servicio()`
alimenta la verificación de flecha; `generar_ultimas()` alimenta TODAS las
verificaciones de resistencia.
"""

from __future__ import annotations
import math
from dataclasses import replace

from .dominio import (
    TipoAccion, SolicitacionCorrea, CERO_CORREA, HipotesisDeCarga,
    OpcionesCombinacion, TipoCombinacion, Combinacion, TerminoCombinacion,
    GeometriaPortico, PasoCalculo,
)


# ---------------------------------------------------------------------------
#  PASO 1 — de hipótesis "de tabla" a SolicitacionCorrea en ejes locales
# ---------------------------------------------------------------------------
def carga_correa_local(hip: HipotesisDeCarga, geo: GeometriaPortico) -> SolicitacionCorrea:
    """
    Convierte una HipotesisDeCarga en la carga distribuida sobre la correa,
    en ejes locales del perfil (q_fuerte, q_debil), en kN/m.

    Mapeo confirmado con el usuario: carga_línea = valor × separación_correas
    (salvo que `hip.es_valor_lineal=True`, en cuyo caso `valor` ya es kN/m).
    """
    q_linea = hip.valor if hip.es_valor_lineal else hip.valor * geo.separacion_correas

    if hip.tipo.es_gravitatoria and not geo.correa_lateral:
        theta = math.radians(geo.pendiente_grados)
        return SolicitacionCorrea(
            q_fuerte=q_linea * math.cos(theta),
            q_debil=q_linea * math.sin(theta),
        )
    # Correa LATERAL: la proyección por pendiente de cubierta no aplica a un
    # paramento vertical — las gravitatorias van íntegras al eje fuerte,
    # igual que el viento (ver `GeometriaPortico.correa_lateral`).
    # Viento y el resto: ya perpendiculares al plano de cubierta/paramento.
    return SolicitacionCorrea(q_fuerte=q_linea, q_debil=0.0)


def pasos_hipotesis(hip: HipotesisDeCarga, geo: GeometriaPortico) -> list[PasoCalculo]:
    """
    Memoria de cálculo COMPLETA de `carga_correa_local` para UNA hipótesis:
    todos los términos intermedios (valor de entrada, ancho tributario,
    pendiente, descomposición biaxial) que hoy `carga_correa_local` calcula
    pero no deja trazados — nada queda reducido al resultado final.
    """
    pasos: list[PasoCalculo] = []
    unidad_valor = "kN/m" if hip.es_valor_lineal else "kN/m²"
    pasos.append(PasoCalculo(
        "valor", f"Valor de entrada de la hipótesis \"{hip.nombre}\" ({hip.tipo.etiqueta})",
        hip.valor, unidad_valor, origen="dato de usuario",
    ))
    if hip.es_valor_lineal:
        q_linea = hip.valor
        pasos.append(PasoCalculo(
            "q_línea", "Carga lineal (ya ingresada como kN/m, sin ancho tributario)",
            q_linea, "kN/m", origen="hip.es_valor_lineal=True",
        ))
    else:
        pasos.append(PasoCalculo(
            "separación", "Separación entre correas (ancho tributario)",
            geo.separacion_correas, "m", origen="GeometriaPortico.separacion_correas",
        ))
        q_linea = hip.valor * geo.separacion_correas
        pasos.append(PasoCalculo(
            "q_línea", f"Ancho tributario: {hip.valor:g} kN/m² × {geo.separacion_correas:g} m",
            q_linea, "kN/m", origen="",
        ))

    if hip.tipo.es_gravitatoria and not geo.correa_lateral:
        theta = math.radians(geo.pendiente_grados)
        pasos.append(PasoCalculo(
            "θ", "Pendiente de cubierta", geo.pendiente_grados, "grados",
            origen="GeometriaPortico.pendiente_grados",
        ))
        pasos.append(PasoCalculo(
            "cos θ", "Coseno de la pendiente (proyección al eje fuerte)",
            math.cos(theta), "", origen="",
        ))
        pasos.append(PasoCalculo(
            "sen θ", "Seno de la pendiente (proyección al eje débil)",
            math.sin(theta), "", origen="",
        ))
        q_fuerte = q_linea * math.cos(theta)
        q_debil = q_linea * math.sin(theta)
        pasos.append(PasoCalculo(
            "q_fuerte", f"Acción gravitatoria descompuesta: {q_linea:.4f} × cos θ",
            q_fuerte, "kN/m", origen="",
        ))
        pasos.append(PasoCalculo(
            "q_débil", f"Acción gravitatoria descompuesta: {q_linea:.4f} × sen θ",
            q_debil, "kN/m", origen="",
        ))
    elif hip.tipo.es_gravitatoria and geo.correa_lateral:
        pasos.append(PasoCalculo(
            "q_fuerte", "Correa LATERAL: la proyección por pendiente de cubierta no aplica "
                        "a un paramento vertical — acción gravitatoria íntegra al eje fuerte",
            q_linea, "kN/m", origen="GeometriaPortico.correa_lateral=True",
        ))
        pasos.append(PasoCalculo(
            "q_débil", "Correa LATERAL: componente débil nula (sin proyección por pendiente)",
            0.0, "kN/m", origen="GeometriaPortico.correa_lateral=True",
        ))
    else:
        pasos.append(PasoCalculo(
            "q_fuerte", "Acción ya perpendicular al plano de cubierta (viento u otra): "
                        "va directa al eje fuerte, sin descomponer",
            q_linea, "kN/m", origen="",
        ))
        pasos.append(PasoCalculo(
            "q_débil", "Acción ya perpendicular al plano de cubierta: componente débil nula",
            0.0, "kN/m", origen="",
        ))
    return pasos


# ---------------------------------------------------------------------------
#  Helpers de combinación — PORTADOS de fundar/calculo/combinaciones.py
#  (misma lógica; adaptados a SolicitacionCorrea de 2 componentes).
# ---------------------------------------------------------------------------
class _Term:
    """Un término factor·acción con su etiqueta para el nombre de la combinación."""
    __slots__ = ("factor", "etiqueta", "solic")

    def __init__(self, factor: float, etiqueta: str, solic: SolicitacionCorrea):
        self.factor = factor
        self.etiqueta = etiqueta
        self.solic = solic

    @property
    def presente(self) -> bool:
        return not self.solic.es_nula()

    def aporte(self) -> SolicitacionCorrea:
        return self.solic.escalar(self.factor)

    def nombre(self) -> str:
        f = self.factor
        pref = "" if abs(f - 1.0) < 1e-9 else f"{f:g}·"
        return f"{pref}{self.etiqueta}"


def _agrupar(hipotesis: list[HipotesisDeCarga], geo: GeometriaPortico):
    """Devuelve (suma_por_tipo, listas_por_tipo) ya en ejes locales de correa."""
    suma = {t: CERO_CORREA for t in TipoAccion}
    listas: dict[TipoAccion, list[tuple[HipotesisDeCarga, SolicitacionCorrea]]] = {t: [] for t in TipoAccion}
    for h in hipotesis:
        s = carga_correa_local(h, geo)
        suma[h.tipo] = suma[h.tipo] + s
        listas[h.tipo].append((h, s))
    return suma, listas


def _combinar(nombre_eq: str, tipo: TipoCombinacion,
              fijos: list[_Term], grupos_alt: list[list[_Term]]) -> list[Combinacion]:
    """Construye combinaciones: términos fijos + producto de una alternativa
    presente por cada grupo. Los grupos sin alternativas presentes se omiten.
    (Idéntico a Fundar, ver ese archivo para el detalle del algoritmo.)
    """
    base = CERO_CORREA
    partes_fijas = []
    terminos_fijos: list[TerminoCombinacion] = []
    for t in fijos:
        if t.presente:
            base = base + t.aporte()
            partes_fijas.append(t.nombre())
            terminos_fijos.append(TerminoCombinacion(
                t.etiqueta, t.factor, t.solic.q_fuerte, t.solic.q_debil))

    grupos = [[t for t in g if t.presente] for g in grupos_alt]
    grupos = [g for g in grupos if g]

    combos: list[Combinacion] = []

    def _rec(i: int, acum: SolicitacionCorrea, partes: list[str],
             terminos: list[TerminoCombinacion]):
        if i == len(grupos):
            nombre = f"{nombre_eq}: " + " + ".join(partes) if partes else nombre_eq
            combos.append(Combinacion(
                nombre=nombre, tipo=tipo,
                q_fuerte=acum.q_fuerte, q_debil=acum.q_debil,
                terminos=tuple(terminos)))
            return
        for t in grupos[i]:
            terminos.append(TerminoCombinacion(
                t.etiqueta, t.factor, t.solic.q_fuerte, t.solic.q_debil))
            _rec(i + 1, acum + t.aporte(), partes + [t.nombre()], terminos)
            terminos.pop()

    _rec(0, base, list(partes_fijas), list(terminos_fijos))
    return combos


def _dedupe(combos: list[Combinacion]) -> list[Combinacion]:
    vistos: dict[tuple, bool] = {}
    out = []
    for c in combos:
        clave = (round(c.q_fuerte, 6), round(c.q_debil, 6))
        if clave not in vistos:
            vistos[clave] = True
            out.append(c)
    return out


# ---------------------------------------------------------------------------
#  Sobrecarga alternada (sobrecarga de uso L en correas continuas)
# ---------------------------------------------------------------------------
def patrones_alternados(n_luces: int) -> list[tuple[int, ...]]:
    """Luces cargadas (0-based) de cada patrón de sobrecarga alternada de
    una viga continua de `n_luces` (ASCE 7 4.3.3, "partial loading"):
      - luces impares y luces pares (máximo momento positivo en cada vano);
      - por cada apoyo interior j, las dos luces que concurren a él y luego
        alternadas hacia afuera (máximo momento negativo en ese apoyo).
    Sin el patrón "todas cargadas" (es la combinación original)."""
    patrones: list[tuple[int, ...]] = [tuple(range(0, n_luces, 2)), tuple(range(1, n_luces, 2))]
    for j in range(1, n_luces):
        izq = range(j - 1, -1, -2)          # j-1, j-3, ...
        der = range(j, n_luces, 2)          # j, j+2, ...
        patrones.append(tuple(sorted({*izq, *der})))
    todas = tuple(range(n_luces))
    vistos, salida = set(), []
    for p in patrones:
        if p and p != todas and p not in vistos:
            vistos.add(p)
            salida.append(p)
    return salida


def con_sobrecarga_alternada(combos: list[Combinacion], n_luces: int) -> list[Combinacion]:
    """Agrega, por cada combinación que incluye la sobrecarga de uso L, una
    variante por cada patrón de `patrones_alternados` (L solo en esas luces,
    ver `Combinacion.luces_con_L`). Las originales (L en todas las luces)
    se conservan. Sin cambios con una sola luz."""
    if n_luces < 2:
        return combos
    salida = list(combos)
    for c in combos:
        if not any(t.etiqueta == "L" and (t.aporte_fuerte or t.aporte_debil) for t in c.terminos):
            continue
        for patron in patrones_alternados(n_luces):
            vanos = ",".join(str(i + 1) for i in patron)
            salida.append(replace(c, nombre=f"{c.nombre} [L en vanos {vanos}]", luces_con_L=patron))
    return salida


# ---------------------------------------------------------------------------
#  PASO 2 — Combinaciones ÚLTIMAS (CIRSOC 101 art. A.4.3)
# ---------------------------------------------------------------------------
def generar_ultimas(hipotesis: list[HipotesisDeCarga], geo: GeometriaPortico,
                     op: OpcionesCombinacion | None = None) -> list[Combinacion]:
    op = op or OpcionesCombinacion()
    R, listas = _agrupar(hipotesis, geo)
    U = TipoCombinacion.ULTIMA
    fw = op.factor_viento
    # Factor de W cuando acompaña a otra acción variable principal (A.4.3-3 y
    # A.4.3-7): la MITAD de `fw` — 0,8·W con viento de servicio (fw=1,6,
    # CIRSOC 101-2005), 0,5·W con viento ya a nivel último (fw=1,0, criterio
    # ASCE 7-10 en adelante; es el nivel de CIRSOC 102-25 / Ingrowind). El
    # usuario elige el nivel con que cargó W: `OpcionesCombinacion.factor_viento`.
    fw_acomp = op.factor_viento_acompanante
    f1, f2 = op.f1, op.f2
    W_list, E_list = listas[TipoAccion.W], listas[TipoAccion.E]
    combos: list[Combinacion] = []

    # A.4.3-1: 1.4(D + F)
    combos += _combinar("A.4.3-1", U,
                        [_Term(1.4, "D", R[TipoAccion.D]), _Term(1.4, "F", R[TipoAccion.F])],
                        [])

    # A.4.3-2: 1.2(D+F+T) + 1.6(L+H) + 0.5·(Lr ó S ó R)
    # (el factor 0.5 es fijo para todo el grupo (Lr,S,R) en esta combinación;
    # f1 solo se aplica al término L, no a Lr — CIRSOC 101/ASCE 7 art. A.4.3-2)
    combos += _combinar("A.4.3-2", U,
        [_Term(1.2, "D", R[TipoAccion.D]), _Term(1.2, "F", R[TipoAccion.F]),
         _Term(1.2, "T", R[TipoAccion.T]),
         _Term(1.6, "L", R[TipoAccion.L]), _Term(1.6, "H", R[TipoAccion.H])],
        [[_Term(0.5, "Lr", R[TipoAccion.Lr]), _Term(0.5, "S", R[TipoAccion.S]),
          _Term(0.5, "R", R[TipoAccion.R])]])

    # A.4.3-3: 1.2D + 1.6(Lr ó S ó R) + (f1·L ó 0.8·W)   [0.8 = fw/2]
    grupo_w = [_Term(f1, "L", R[TipoAccion.L])] + \
              [_Term(fw_acomp, f"W:{h.nombre}", s) for h, s in W_list]
    combos += _combinar("A.4.3-3", U,
        [_Term(1.2, "D", R[TipoAccion.D])],
        [[_Term(1.6, "Lr", R[TipoAccion.Lr]), _Term(1.6, "S", R[TipoAccion.S]),
          _Term(1.6, "R", R[TipoAccion.R])],
         grupo_w])

    # A.4.3-4: 1.2D + fw·W + f1·L + 0.5·(Lr ó S ó R)   [una por hipótesis W]
    # (mismo criterio que A.4.3-2: 0.5 fijo para el grupo (Lr,S,R), f1 solo en L)
    for h, s in W_list:
        combos += _combinar("A.4.3-4", U,
            [_Term(1.2, "D", R[TipoAccion.D]),
             _Term(fw, f"W:{h.nombre}", s),
             _Term(f1, "L", R[TipoAccion.L])],
            [[_Term(0.5, "Lr", R[TipoAccion.Lr]), _Term(0.5, "S", R[TipoAccion.S]),
              _Term(0.5, "R", R[TipoAccion.R])]])

    # A.4.3-5: 1.2D + 1.0E + f1·(L+Lr) + f2·S   [una por hipótesis E]
    for h, s in E_list:
        combos += _combinar("A.4.3-5", U,
            [_Term(1.2, "D", R[TipoAccion.D]),
             _Term(1.0, f"E:{h.nombre}", s),
             _Term(f1, "L", R[TipoAccion.L]), _Term(f1, "Lr", R[TipoAccion.Lr]),
             _Term(f2, "S", R[TipoAccion.S])],
            [])

    # A.4.3-6: 0.9D + (fw·W ó 1.0E) + 1.6H   [una por hipótesis W y por hipótesis E]
    for h, s in W_list:
        combos += _combinar("A.4.3-6", U,
            [_Term(0.9, "D", R[TipoAccion.D]), _Term(fw, f"W:{h.nombre}", s),
             _Term(1.6, "H", R[TipoAccion.H])], [])
    for h, s in E_list:
        combos += _combinar("A.4.3-6", U,
            [_Term(0.9, "D", R[TipoAccion.D]), _Term(1.0, f"E:{h.nombre}", s),
             _Term(1.6, "H", R[TipoAccion.H])], [])

    # A.4.3-7 (industrial, opcional): 1.2D + 1.6L + (f1·Lr ó 0.5·S ó 0.5·R) + 0.8W   [0.8 = fw/2]
    if op.incluir_industrial:
        for h, s in W_list:
            combos += _combinar("A.4.3-7", U,
                [_Term(1.2, "D", R[TipoAccion.D]), _Term(1.6, "L", R[TipoAccion.L]),
                 _Term(fw_acomp, f"W:{h.nombre}", s)],
                [[_Term(f1, "Lr", R[TipoAccion.Lr]), _Term(0.5, "S", R[TipoAccion.S]),
                  _Term(0.5, "R", R[TipoAccion.R])]])

    combos = _dedupe(combos)
    return con_sobrecarga_alternada(combos, geo.n_luces) if op.sobrecarga_alternada else combos


# ---------------------------------------------------------------------------
#  PASO 2 — Combinaciones de SERVICIO (ASD, base ASCE 7 adoptada por CIRSOC 101)
# ---------------------------------------------------------------------------
def generar_servicio(hipotesis: list[HipotesisDeCarga], geo: GeometriaPortico,
                      op: OpcionesCombinacion | None = None) -> list[Combinacion]:
    op = op or OpcionesCombinacion()
    R, listas = _agrupar(hipotesis, geo)
    SV = TipoCombinacion.SERVICIO
    W_list, E_list = listas[TipoAccion.W], listas[TipoAccion.E]
    combos: list[Combinacion] = []
    D = _Term(1.0, "D", R[TipoAccion.D])
    fws = op.factor_viento_servicio   # 1,0 con W de servicio; 0,6 con W de nivel último

    combos += _combinar("Serv-1", SV, [D], [])
    combos += _combinar("Serv-2", SV, [D, _Term(1.0, "L", R[TipoAccion.L])], [])
    combos += _combinar("Serv-3", SV, [D],
        [[_Term(1.0, "Lr", R[TipoAccion.Lr]), _Term(1.0, "S", R[TipoAccion.S]),
          _Term(1.0, "R", R[TipoAccion.R])]])
    combos += _combinar("Serv-4", SV, [D, _Term(0.75, "L", R[TipoAccion.L])],
        [[_Term(0.75, "Lr", R[TipoAccion.Lr]), _Term(0.75, "S", R[TipoAccion.S]),
          _Term(0.75, "R", R[TipoAccion.R])]])

    grupo_we = [_Term(fws, f"W:{h.nombre}", s) for h, s in W_list] + \
               [_Term(0.7, f"E:{h.nombre}", s) for h, s in E_list]
    if grupo_we:
        combos += _combinar("Serv-5", SV, [D], [grupo_we])

    grupo_we_075 = [_Term(0.75 * fws, f"W:{h.nombre}", s) for h, s in W_list] + \
                   [_Term(0.75 * 0.7, f"E:{h.nombre}", s) for h, s in E_list]
    if grupo_we_075:
        combos += _combinar("Serv-6", SV, [D, _Term(0.75, "L", R[TipoAccion.L])],
            [grupo_we_075,
             [_Term(0.75, "Lr", R[TipoAccion.Lr]), _Term(0.75, "S", R[TipoAccion.S]),
              _Term(0.75, "R", R[TipoAccion.R])]])

    for h, s in W_list:
        combos += _combinar("Serv-7", SV,
            [_Term(0.6, "D", R[TipoAccion.D]), _Term(fws, f"W:{h.nombre}", s)], [])
    for h, s in E_list:
        combos += _combinar("Serv-8", SV,
            [_Term(0.6, "D", R[TipoAccion.D]), _Term(0.7, f"E:{h.nombre}", s)], [])

    combos = _dedupe(combos)
    return con_sobrecarga_alternada(combos, geo.n_luces) if op.sobrecarga_alternada else combos


def generar_todas(hipotesis: list[HipotesisDeCarga], geo: GeometriaPortico,
                   op: OpcionesCombinacion | None = None) -> list[Combinacion]:
    """Genera servicio + últimas (el orden es el que verá el usuario)."""
    return generar_servicio(hipotesis, geo, op) + generar_ultimas(hipotesis, geo, op)


# ---------------------------------------------------------------------------
#  Memoria de cálculo del PASO 2 — desarrollo numérico de UNA combinación
# ---------------------------------------------------------------------------
def pasos_de_combinacion(c: Combinacion) -> list[PasoCalculo]:
    """
    Desarrollo término a término de `c.q_fuerte`/`c.q_debil`: para cada
    `TerminoCombinacion` (factor·acción que efectivamente entró en la
    combinación, ver `_combinar`) se muestra el factor, la carga base (ya
    en ejes locales, PASO 1) y el aporte resultante — y al final la suma
    total, igual al valor que ya trae `c.q_fuerte`/`c.q_debil`. Si `c` no
    trae `terminos` (combinación armada a mano, sin pasar por
    `generar_ultimas`/`generar_servicio`), devuelve una lista vacía: no hay
    nada que desarrollar más allá del resultado ya dado.
    """
    if not c.terminos:
        return []
    pasos: list[PasoCalculo] = [
        PasoCalculo(
            "fórmula", f"Combinación {c.nombre.split(':')[0]} "
                       f"({'servicio, ASD' if c.es_servicio else 'última, LRFD'})",
            float(len(c.terminos)), "términos", origen="CIRSOC 101 A.4.3 / Serv-1..8",
        ),
    ]
    if c.luces_con_L is not None:
        pasos.append(PasoCalculo(
            "L alternada", "Sobrecarga alternada: el término L actúa solo en los vanos "
                           + ", ".join(str(i + 1) for i in c.luces_con_L)
                           + "; en los demás la carga es la de la combinación sin L",
            float(len(c.luces_con_L)), "vanos con L", origen="CIRSOC 101 / ASCE 7 4.3.3",
        ))
    for t in c.terminos:
        pasos.append(PasoCalculo(
            f"{t.etiqueta} (base)",
            f"Carga de \"{t.etiqueta}\" en ejes locales (PASO 1, suma de sus hipótesis "
            f"si hay más de una del mismo tipo): q_fuerte={t.q_fuerte_base:.4f}, "
            f"q_débil={t.q_debil_base:.4f}",
            t.factor, "factor", origen="",
        ))
        pasos.append(PasoCalculo(
            f"{t.etiqueta} → q_fuerte",
            f"Aporte a q_fuerte: {t.factor:g} × {t.q_fuerte_base:.4f}",
            t.aporte_fuerte, "kN/m", origen="",
        ))
        pasos.append(PasoCalculo(
            f"{t.etiqueta} → q_débil",
            f"Aporte a q_débil: {t.factor:g} × {t.q_debil_base:.4f}",
            t.aporte_debil, "kN/m", origen="",
        ))
    pasos.append(PasoCalculo(
        "q_fuerte total", "Suma de los aportes de todos los términos de la combinación",
        c.q_fuerte, "kN/m", origen="",
    ))
    pasos.append(PasoCalculo(
        "q_débil total", "Suma de los aportes de todos los términos de la combinación",
        c.q_debil, "kN/m", origen="",
    ))
    return pasos
