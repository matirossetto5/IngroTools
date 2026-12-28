"""
Cargas y combinaciones de la correa.

PASO 1 — `carga_correa_local()`: convierte una hipótesis (tipo, nombre y valor) en carga
distribuida sobre la correa, en ejes locales del perfil (q_fuerte, q_debil) [kN/m]:

  (a) ancho tributario: q = valor × separación entre correas. `valor` es por m² de
      SUPERFICIE (medida sobre el faldón, igual que la separación). Una acción dada por m²
      de PROYECCIÓN HORIZONTAL (sobrecarga de cubierta, nieve) cargada así queda del lado
      seguro en 1/cos θ (≈ 1,5 % a 10°); para cargarla exacta, ingresar valor·cos θ.
  (b) descomposición en los ejes del perfil:
        - acciones verticales (D, L, Lr, S, R) en CUBIERTA: q·cos θ al eje fuerte y
          q·sen θ al débil;
        - las mismas en una correa LATERAL (pared): íntegras al eje débil. El perfil va
          con el alma horizontal para tomar el viento con el eje fuerte;
        - viento y el resto (E, H, F, T): se ingresan ya perpendiculares al paramento y
          van directo al eje fuerte.

PASO 2 — combinaciones:

  - ÚLTIMAS: CIRSOC 101-2025, art. 2.3.2, con su numeración. Alimentan todas las
    verificaciones de resistencia.
  - SERVICIO: combinaciones ASD de ASCE 7, que CIRSOC 101 no trae. Alimentan la flecha.

  Es el mismo criterio que Ingroma Fundar (`fundar/calculo/combinaciones.py`):
  D, L, Lr, S, R, H, F y T se suman dentro de cada tipo; cada hipótesis de W y de E se
  evalúa por separado; los grupos «ó» se abren en una combinación por alternativa
  presente; F lleva el factor de D salvo en 0,9D + W; y H entra en todas las últimas con
  1,6·H (si suma) y 0,9·H (si se opone).

  Se combina después de descomponer porque el peso y el viento se descomponen distinto;
  como todo es lineal, el orden no cambia el resultado.

En una correa continua se agrega además la sobrecarga de uso L alternada por vanos.
"""

from __future__ import annotations

import math
from dataclasses import replace

from .dominio import (
    CERO_CORREA,
    Combinacion,
    GeometriaPortico,
    HipotesisDeCarga,
    OpcionesCombinacion,
    PasoCalculo,
    SolicitacionCorrea,
    TerminoCombinacion,
    TipoCombinacion,
)
from .dominio import TipoAccion as TA


# ---------------------------------------------------------------------------
#  PASO 1 — de la hipótesis a la carga en ejes locales
# ---------------------------------------------------------------------------
def carga_correa_local(hip: HipotesisDeCarga, geo: GeometriaPortico) -> SolicitacionCorrea:
    """Carga de UNA hipótesis sobre la correa, en ejes locales del perfil [kN/m]."""
    q = hip.valor if hip.es_valor_lineal else hip.valor * geo.separacion_correas
    if not hip.tipo.es_gravitatoria:
        return SolicitacionCorrea(q_fuerte=q)
    if geo.correa_lateral:
        return SolicitacionCorrea(q_debil=q)
    theta = math.radians(geo.pendiente_grados)
    return SolicitacionCorrea(q_fuerte=q * math.cos(theta), q_debil=q * math.sin(theta))


def pasos_hipotesis(hip: HipotesisDeCarga, geo: GeometriaPortico) -> list[PasoCalculo]:
    """Memoria de `carga_correa_local`, término a término."""
    pasos = [PasoCalculo("valor", f"Valor de la hipótesis «{hip.nombre}» ({hip.tipo.etiqueta})",
                         hip.valor, "kN/m" if hip.es_valor_lineal else "kN/m²", "dato")]
    if hip.es_valor_lineal:
        q = hip.valor
        pasos.append(PasoCalculo("q", "Carga ya ingresada por metro de correa (sin ancho tributario)", q, "kN/m"))
    else:
        q = hip.valor * geo.separacion_correas
        pasos += [
            PasoCalculo("s", "Separación entre correas (ancho tributario)", geo.separacion_correas, "m", "dato"),
            PasoCalculo("q", f"Carga por metro de correa: {hip.valor:g} kN/m² × {geo.separacion_correas:g} m", q, "kN/m"),
        ]
    local = carga_correa_local(hip, geo)
    if not hip.tipo.es_gravitatoria:
        fuerte = "Acción perpendicular al paramento: va directo al eje fuerte"
        debil = "Sin componente en el plano del paramento"
    elif geo.correa_lateral:
        fuerte = "Correa lateral: una carga vertical no tiene componente perpendicular a la pared"
        debil = "Correa lateral: la carga vertical flexiona el perfil alrededor del eje débil"
    else:
        theta = math.radians(geo.pendiente_grados)
        pasos += [
            PasoCalculo("θ", "Pendiente de la cubierta", geo.pendiente_grados, "°", "dato"),
            PasoCalculo("cos θ", "Proyección al eje fuerte", math.cos(theta), "-"),
            PasoCalculo("sen θ", "Proyección al eje débil", math.sin(theta), "-"),
        ]
        fuerte, debil = f"Carga vertical descompuesta: {q:.4f} × cos θ", f"Carga vertical descompuesta: {q:.4f} × sen θ"
    return [*pasos, PasoCalculo("q_fuerte", fuerte, local.q_fuerte, "kN/m"),
            PasoCalculo("q_débil", debil, local.q_debil, "kN/m")]


# ---------------------------------------------------------------------------
#  Armado de combinaciones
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
        return self.factor != 0.0 and not self.solic.es_nula()

    def nombre(self) -> str:
        return self.etiqueta if abs(self.factor - 1.0) < 1e-9 else f"{self.factor:g}·{self.etiqueta}"

    def traza(self) -> TerminoCombinacion:
        return TerminoCombinacion(self.etiqueta, self.factor, self.solic.q_fuerte, self.solic.q_debil)


class _Cargas:
    """Hipótesis en ejes locales, agrupadas por tipo de acción."""

    def __init__(self, hipotesis: list[HipotesisDeCarga], geo: GeometriaPortico):
        self._suma = {t: CERO_CORREA for t in TA}
        self._listas: dict[TA, list[tuple[str, SolicitacionCorrea]]] = {t: [] for t in TA}
        for h in hipotesis:
            s = carga_correa_local(h, geo)
            self._suma[h.tipo] = self._suma[h.tipo] + s
            self._listas[h.tipo].append((h.nombre, s))

    def t(self, factor: float, tipo: TA) -> _Term:
        """Suma de todas las hipótesis de un tipo."""
        return _Term(factor, tipo.value, self._suma[tipo])

    def cada(self, factor: float, tipo: TA) -> list[_Term]:
        """Una por hipótesis (viento y sismo: de a una dirección)."""
        return [_Term(factor, f"{tipo.value}:{nombre}", s) for nombre, s in self._listas[tipo]]

    def cubierta(self, lr: float, s: float, r: float) -> list[_Term]:
        """Alternativas (Lr ó S ó R)."""
        return [self.t(lr, TA.Lr), self.t(s, TA.S), self.t(r, TA.R)]


def _combinar(numero: str, tipo: TipoCombinacion, fijos: list[_Term],
              grupos_alt: list[list[_Term]]) -> list[Combinacion]:
    """Términos fijos + una alternativa presente por cada grupo (los grupos sin
    alternativas presentes se omiten)."""
    elecciones = [[t for t in fijos if t.presente]]
    for grupo in grupos_alt:
        presentes = [t for t in grupo if t.presente]
        if presentes:
            elecciones = [e + [t] for e in elecciones for t in presentes]
    combinaciones = []
    for terminos in elecciones:
        total = sum((t.solic.escalar(t.factor) for t in terminos), CERO_CORREA)
        combinaciones.append(Combinacion(
            nombre=f"{numero}: " + " + ".join(t.nombre() for t in terminos) if terminos else numero,
            tipo=tipo, q_fuerte=total.q_fuerte, q_debil=total.q_debil,
            terminos=tuple(t.traza() for t in terminos)))
    return combinaciones


def _completar(combos: list[Combinacion], geo: GeometriaPortico, op: OpcionesCombinacion) -> list[Combinacion]:
    """Quita las que quedaron sin ninguna acción (salvo que no haya otra) y las repetidas, y
    agrega la sobrecarga alternada en las continuas. Con alternancia, dos combinaciones de
    igual total pero distinto aporte de L no son repetidas: dan patrones distintos."""
    alternada = op.sobrecarga_alternada and geo.n_luces > 1
    vistas, salida = set(), []
    for c in [c for c in combos if c.terminos] or combos[:1]:
        clave = [c.q_fuerte, c.q_debil]
        if alternada:
            clave += [sum(t.aporte_fuerte for t in c.terminos if t.etiqueta == "L"),
                      sum(t.aporte_debil for t in c.terminos if t.etiqueta == "L")]
        clave = tuple(round(v, 6) for v in clave)
        if clave not in vistas:
            vistas.add(clave)
            salida.append(c)
    return con_sobrecarga_alternada(salida, geo.n_luces) if alternada else salida


# ---------------------------------------------------------------------------
#  Sobrecarga alternada (sobrecarga de uso L en correas continuas)
# ---------------------------------------------------------------------------
def patrones_alternados(n_luces: int) -> list[tuple[int, ...]]:
    """Luces cargadas (0-based) de cada patrón de sobrecarga alternada de una viga
    continua de `n_luces` (ASCE 7 4.3.3, «partial loading»):
      - luces impares y luces pares (máximo momento positivo en cada vano);
      - por cada apoyo interior, las dos luces que concurren a él y luego alternadas
        hacia afuera (máximo momento negativo en ese apoyo).
    Sin el patrón «todas cargadas», que es la combinación original."""
    patrones: list[tuple[int, ...]] = [tuple(range(0, n_luces, 2)), tuple(range(1, n_luces, 2))]
    for j in range(1, n_luces):
        patrones.append(tuple(sorted({*range(j - 1, -1, -2), *range(j, n_luces, 2)})))
    todas = tuple(range(n_luces))
    return [p for p in dict.fromkeys(patrones) if p and p != todas]


def con_sobrecarga_alternada(combos: list[Combinacion], n_luces: int) -> list[Combinacion]:
    """Agrega, por cada combinación con sobrecarga de uso L, una variante por patrón de
    `patrones_alternados` (L solo en esas luces, ver `Combinacion.luces_con_L`)."""
    salida = list(combos)
    for c in combos:
        if any(t.etiqueta == "L" for t in c.terminos):
            for patron in patrones_alternados(n_luces):
                vanos = ",".join(str(i + 1) for i in patron)
                salida.append(replace(c, nombre=f"{c.nombre} [L en vanos {vanos}]", luces_con_L=patron))
    return salida


# ---------------------------------------------------------------------------
#  PASO 2 — combinaciones
# ---------------------------------------------------------------------------
def generar_ultimas(hipotesis: list[HipotesisDeCarga], geo: GeometriaPortico,
                     op: OpcionesCombinacion | None = None) -> list[Combinacion]:
    """Combinaciones últimas, CIRSOC 101-2025 art. 2.3.2."""
    op = op or OpcionesCombinacion()
    cargas = _Cargas(hipotesis, geo)
    t, cada, cub = cargas.t, cargas.cada, cargas.cubierta
    fw, fw_acomp, f1, f2 = op.factor_viento, op.factor_viento_acompanante, op.f1, op.f2
    H = [t(1.6, TA.H), t(0.9, TA.H)]
    combos: list[Combinacion] = []

    def agregar(numero: str, fijos: list[_Term], *grupos: list[_Term]) -> None:
        combos.extend(_combinar(numero, TipoCombinacion.ULTIMA, fijos, [*grupos, H]))

    # -1: 1,4(D + F)
    agregar("2.3.2-1", [t(1.4, TA.D), t(1.4, TA.F)])
    # -2: 1,2(D + F + T) + 1,6L + 0,5·(Lr ó S ó R)
    agregar("2.3.2-2", [t(1.2, TA.D), t(1.2, TA.F), t(1.2, TA.T), t(1.6, TA.L)], cub(0.5, 0.5, 0.5))
    # -3: 1,2(D + F) + 1,6(Lr ó S ó R) + (f1·L ó W de acompañamiento)
    agregar("2.3.2-3", [t(1.2, TA.D), t(1.2, TA.F)], cub(1.6, 1.6, 1.6), [t(f1, TA.L), *cada(fw_acomp, TA.W)])
    # -4: 1,2(D + F) + fw·W + f1·L + 0,5·(Lr ó S ó R)
    for W in cada(fw, TA.W):
        agregar("2.3.2-4", [t(1.2, TA.D), t(1.2, TA.F), W, t(f1, TA.L)], cub(0.5, 0.5, 0.5))
    # -5: 1,2(D + F) + 1,0E + f1·L + f2·S
    for E in cada(1.0, TA.E):
        agregar("2.3.2-5", [t(1.2, TA.D), t(1.2, TA.F), E, t(f1, TA.L), t(f2, TA.S)])
    # -6: 0,9D + fw·W
    for W in cada(fw, TA.W):
        agregar("2.3.2-6", [t(0.9, TA.D), W])
    # -7: 0,9(D + F) + 1,0E
    for E in cada(1.0, TA.E):
        agregar("2.3.2-7", [t(0.9, TA.D), t(0.9, TA.F), E])
    # Adicional (industrial, opcional; no está en el 2.3.2):
    # 1,2(D + F) + 1,6L + (f1·Lr ó 0,5·S ó 0,5·R) + W de acompañamiento
    if op.incluir_industrial:
        for W in cada(fw_acomp, TA.W):
            agregar("Industrial", [t(1.2, TA.D), t(1.2, TA.F), t(1.6, TA.L), W], cub(f1, 0.5, 0.5))
    return _completar(combos, geo, op)


def generar_servicio(hipotesis: list[HipotesisDeCarga], geo: GeometriaPortico,
                      op: OpcionesCombinacion | None = None) -> list[Combinacion]:
    """Combinaciones de servicio (ASD de ASCE 7)."""
    op = op or OpcionesCombinacion()
    cargas = _Cargas(hipotesis, geo)
    t, cada, cub = cargas.t, cargas.cada, cargas.cubierta
    fws = op.factor_viento_servicio   # 1,0 con W de servicio; 0,6 con W de nivel último
    D, F, H = t(1.0, TA.D), t(1.0, TA.F), t(1.0, TA.H)
    combos: list[Combinacion] = []

    def agregar(numero: str, fijos: list[_Term], *grupos: list[_Term]) -> None:
        combos.extend(_combinar(numero, TipoCombinacion.SERVICIO, fijos, list(grupos)))

    # -1: D + F
    agregar("Serv-1", [D, F])
    # -2: D + F + H + L + T
    agregar("Serv-2", [D, F, H, t(1.0, TA.L), t(1.0, TA.T)])
    # -3: D + F + H + (Lr ó S ó R)
    agregar("Serv-3", [D, F, H], cub(1.0, 1.0, 1.0))
    # -4: D + F + H + 0,75(L + T) + 0,75(Lr ó S ó R)
    agregar("Serv-4", [D, F, H, t(0.75, TA.L), t(0.75, TA.T)], cub(0.75, 0.75, 0.75))
    viento_o_sismo = cada(fws, TA.W) + cada(0.7, TA.E)
    if viento_o_sismo:
        # -5: D + F + H + (W ó 0,7E)
        agregar("Serv-5", [D, F, H], viento_o_sismo)
        # -6: D + F + H + 0,75L + 0,75(W ó 0,7E) + 0,75(Lr ó S ó R)
        agregar("Serv-6", [D, F, H, t(0.75, TA.L)],
                cada(0.75 * fws, TA.W) + cada(0.75 * 0.7, TA.E), cub(0.75, 0.75, 0.75))
    # -7: 0,6D + W + H   |   -8: 0,6D + 0,7E + H   (levantamiento; H con 0,6 si se opone)
    alternativas_H = [H, t(0.6, TA.H)]
    for W in cada(fws, TA.W):
        agregar("Serv-7", [t(0.6, TA.D), W], alternativas_H)
    for E in cada(0.7, TA.E):
        agregar("Serv-8", [t(0.6, TA.D), E], alternativas_H)
    return _completar(combos, geo, op)


def generar_todas(hipotesis: list[HipotesisDeCarga], geo: GeometriaPortico,
                   op: OpcionesCombinacion | None = None) -> list[Combinacion]:
    """Servicio + últimas (el orden es el que ve el usuario)."""
    return generar_servicio(hipotesis, geo, op) + generar_ultimas(hipotesis, geo, op)


# ---------------------------------------------------------------------------
#  Memoria del PASO 2
# ---------------------------------------------------------------------------
def pasos_de_combinacion(c: Combinacion) -> list[PasoCalculo]:
    """Desarrollo término a término de `c.q_fuerte` y `c.q_debil`. Vacío si la combinación
    se armó a mano, sin términos."""
    if not c.terminos:
        return []
    pasos = []
    if c.luces_con_L is not None:
        pasos.append(PasoCalculo(
            "L alternada", "La sobrecarga L actúa solo en los vanos "
                           + ", ".join(str(i + 1) for i in c.luces_con_L)
                           + "; en los demás la carga es la de la combinación sin L",
            float(len(c.luces_con_L)), "vanos con L", "ASCE 7 4.3.3"))
    for t in c.terminos:
        pasos.append(PasoCalculo(
            f"{t.etiqueta} → q_fuerte", f"Aporte al eje fuerte: {t.factor:g} × {t.q_fuerte_base:.4f}",
            t.aporte_fuerte, "kN/m"))
        pasos.append(PasoCalculo(
            f"{t.etiqueta} → q_débil", f"Aporte al eje débil: {t.factor:g} × {t.q_debil_base:.4f}",
            t.aporte_debil, "kN/m"))
    origen = "ASCE 7, método ASD" if c.es_servicio else "CIRSOC 101-2025 art. 2.3.2"
    if c.nombre.startswith("Industrial"):
        origen = "Combinación adicional (no está en CIRSOC 101)"
    return [*pasos, PasoCalculo("q_fuerte total", "Suma de los aportes", c.q_fuerte, "kN/m", origen),
            PasoCalculo("q_débil total", "Suma de los aportes", c.q_debil, "kN/m", origen)]
