"""
Generación automática de combinaciones de carga a partir de las hipótesis
por tipo de acción.

- ÚLTIMAS (estados límite últimos): CIRSOC 101-2025, art. 2.3.2 (igual a la Tabla
  5.3.1 de CIRSOC 201-2025). Se nombran con el número de ese artículo.
- SERVICIO (tensiones admisibles): combinaciones ASD de ASCE 7, que CIRSOC 101 no
  trae; las usan las verificaciones geotécnicas (Bloque A).

Reglas de agrupamiento:
- D, L, Lr, S, R, H, F, T: se SUMAN dentro de cada tipo (actúan simultáneas).
- W y E: cada hipótesis se evalúa POR SEPARADO (envolvente direccional).
- F (fluidos) lleva el factor de D en todas las últimas salvo 0.9D + W.
- H (empuje de suelo) entra en todas las últimas con dos variantes: 1.6·H, si se
  suma al efecto principal, y 0.9·H, si se opone.

Los grupos "ó" (p. ej. `Lr ó S ó R`) se expanden en una combinación por cada
alternativa realmente presente (con carga no nula). Los términos nulos no
aparecen en el nombre de la combinación. Al final se eliminan duplicados.

El generador trabaja con las solicitaciones de N columnas a la vez: una acción está
presente si lo está en ALGUNA columna, y dos combinaciones son iguales solo si lo
son en TODAS. Así la base combinada recibe siempre los mismos nombres, en el mismo
orden, para cada columna. La zapata aislada es el caso de una columna.

Factores f1, f2 y de viento: ver `OpcionesCombinacion`.
"""

from __future__ import annotations

from ..core.acciones import (
    TipoAccion as TA, Solicitacion, HipotesisCarga, OpcionesCombinacion, CERO,
)
from ..core.solicitaciones import Combinacion, TipoCombinacion

_Solicitaciones = tuple[Solicitacion, ...]     # una por columna


class _Term:
    """Un término factor·acción con su etiqueta para el nombre de la combinación."""

    __slots__ = ("factor", "etiqueta", "solics")

    def __init__(self, factor: float, etiqueta: str, solics: _Solicitaciones):
        self.factor = factor
        self.etiqueta = etiqueta
        self.solics = solics

    @property
    def presente(self) -> bool:
        return self.factor != 0.0 and not all(s.es_nula() for s in self.solics)

    def nombre(self) -> str:
        f = self.factor
        pref = "" if abs(f - 1.0) < 1e-9 else f"{f:g}·"
        return f"{pref}{self.etiqueta}"


class _Cargas:
    """Hipótesis de N columnas agrupadas por tipo de acción."""

    def __init__(self, hipotesis_por_columna: list[list[HipotesisCarga]]):
        filas = list(zip(*hipotesis_por_columna, strict=True))
        for fila in filas:
            if len({(h.tipo, h.nombre) for h in fila}) != 1:
                raise ValueError(
                    "Las columnas de la base deben tener las mismas hipótesis de carga (tipo y nombre), "
                    f"cada una con sus valores; se recibió {[(h.tipo.value, h.nombre) for h in fila]}.")
        self.n = len(hipotesis_por_columna)
        self._suma: dict[TA, _Solicitaciones] = {t: (CERO,) * self.n for t in TA}
        self._listas: dict[TA, list[tuple[str, _Solicitaciones]]] = {t: [] for t in TA}
        for fila in filas:
            solics = tuple(h.solic for h in fila)
            tipo = fila[0].tipo
            self._suma[tipo] = tuple(a + b for a, b in zip(self._suma[tipo], solics))
            self._listas[tipo].append((fila[0].nombre, solics))

    def t(self, factor: float, tipo: TA) -> _Term:
        """Suma de todas las hipótesis de un tipo."""
        return _Term(factor, tipo.value, self._suma[tipo])

    def cada(self, factor: float, tipo: TA) -> list[_Term]:
        """Una por hipótesis (viento y sismo: de a una dirección)."""
        return [_Term(factor, f"{tipo.value}:{nombre}", s) for nombre, s in self._listas[tipo]]

    def cubierta(self, lr: float, s: float, r: float) -> list[_Term]:
        """Alternativas (Lr ó S ó R)."""
        return [self.t(lr, TA.Lr), self.t(s, TA.S), self.t(r, TA.R)]


def _combinar(cargas: _Cargas, numero: str, tipo: TipoCombinacion, factor_D: float,
              fijos: list[_Term], grupos_alt: list[list[_Term]]) -> list[list[Combinacion]]:
    """factor_D·D + términos fijos + una alternativa presente por cada grupo (los
    grupos sin alternativas presentes se omiten). Devuelve una fila por combinación
    con la `Combinacion` de cada columna."""
    elecciones = [[t for t in [cargas.t(factor_D, TA.D), *fijos] if t.presente]]
    for grupo in grupos_alt:
        presentes = [t for t in grupo if t.presente]
        if presentes:
            elecciones = [e + [t] for e in elecciones for t in presentes]

    filas = []
    for terminos in elecciones:
        nombre = f"{numero}: " + " + ".join(t.nombre() for t in terminos) if terminos else numero
        fila = []
        for i in range(cargas.n):
            s = sum((t.solics[i].escalar(t.factor) for t in terminos), CERO)
            fila.append(Combinacion(
                nombre=nombre, tipo=tipo, N=s.N, Vx=s.Vx, Vy=s.Vy, Mx=s.Mx, My=s.My,
                factor_D=factor_D, N_permanente=cargas.t(1.0, TA.D).solics[i].N))
        filas.append(fila)
    return filas


def _sin_repetidas(filas: list[list[Combinacion]]) -> list[list[Combinacion]]:
    """Quita las combinaciones con las mismas solicitaciones en todas las columnas.
    El factor de D cuenta: cambia el peso propio que acompaña a la combinación."""
    vistas, salida = set(), []
    for fila in filas:
        clave = tuple(round(v, 6) for c in fila for v in (c.N, c.Vx, c.Vy, c.Mx, c.My, c.factor_D))
        if clave not in vistas:
            vistas.add(clave)
            salida.append(fila)
    return salida


def _ultimas(cargas: _Cargas, op: OpcionesCombinacion) -> list[list[Combinacion]]:
    t, cada, cub = cargas.t, cargas.cada, cargas.cubierta
    fw, fw_acomp, f1, f2 = op.factor_viento, op.factor_viento_acompanante, op.f1, op.f2
    H = [t(1.6, TA.H), t(0.9, TA.H)]
    filas: list[list[Combinacion]] = []

    def agregar(numero, factor_D, fijos, *grupos):
        filas.extend(_combinar(cargas, numero, TipoCombinacion.ULTIMA, factor_D, fijos, [*grupos, H]))

    # -1: 1.4(D + F)
    agregar("2.3.2-1", 1.4, [t(1.4, TA.F)])
    # -2: 1.2(D + F + T) + 1.6L + 0.5·(Lr ó S ó R)
    agregar("2.3.2-2", 1.2, [t(1.2, TA.F), t(1.2, TA.T), t(1.6, TA.L)], cub(0.5, 0.5, 0.5))
    # -3: 1.2(D + F) + 1.6(Lr ó S ó R) + (f1·L ó W de acompañamiento)
    agregar("2.3.2-3", 1.2, [t(1.2, TA.F)], cub(1.6, 1.6, 1.6),
            [t(f1, TA.L), *cada(fw_acomp, TA.W)])
    # -4: 1.2(D + F) + fw·W + f1·L + 0.5·(Lr ó S ó R)
    for W in cada(fw, TA.W):
        agregar("2.3.2-4", 1.2, [t(1.2, TA.F), W, t(f1, TA.L)], cub(0.5, 0.5, 0.5))
    # -5: 1.2(D + F) + 1.0E + f1·L + f2·S
    for E in cada(1.0, TA.E):
        agregar("2.3.2-5", 1.2, [t(1.2, TA.F), E, t(f1, TA.L), t(f2, TA.S)])
    # -6: 0.9D + fw·W
    for W in cada(fw, TA.W):
        agregar("2.3.2-6", 0.9, [W])
    # -7: 0.9(D + F) + 1.0E
    for E in cada(1.0, TA.E):
        agregar("2.3.2-7", 0.9, [t(0.9, TA.F), E])
    # Adicional (industrial, opcional; no está en el 2.3.2): 1.2(D + F) + 1.6L + (f1·Lr ó 0.5·S ó 0.5·R) + W de acompañamiento
    if op.incluir_industrial:
        for W in cada(fw_acomp, TA.W):
            agregar("Industrial", 1.2, [t(1.2, TA.F), t(1.6, TA.L), W], cub(f1, 0.5, 0.5))
    return _sin_repetidas(filas)


def _servicio(cargas: _Cargas, op: OpcionesCombinacion) -> list[list[Combinacion]]:
    t, cada, cub = cargas.t, cargas.cada, cargas.cubierta
    fws = op.factor_viento_servicio   # 1.0 con W de servicio, 0.6 con W de nivel último
    F, H = t(1.0, TA.F), t(1.0, TA.H)
    filas: list[list[Combinacion]] = []

    def agregar(numero, factor_D, fijos, *grupos):
        filas.extend(_combinar(cargas, numero, TipoCombinacion.SERVICIO, factor_D, fijos, list(grupos)))

    # -1: D + F
    agregar("Serv-1", 1.0, [F])
    # -2: D + F + H + L + T
    agregar("Serv-2", 1.0, [F, H, t(1.0, TA.L), t(1.0, TA.T)])
    # -3: D + F + H + (Lr ó S ó R)
    agregar("Serv-3", 1.0, [F, H], cub(1.0, 1.0, 1.0))
    # -4: D + F + H + 0.75(L + T) + 0.75(Lr ó S ó R)
    agregar("Serv-4", 1.0, [F, H, t(0.75, TA.L), t(0.75, TA.T)], cub(0.75, 0.75, 0.75))
    viento_o_sismo = cada(fws, TA.W) + cada(0.7, TA.E)
    if viento_o_sismo:
        # -5: D + F + H + (W ó 0.7E)
        agregar("Serv-5", 1.0, [F, H], viento_o_sismo)
        # -6: D + F + H + 0.75L + 0.75(W ó 0.7E) + 0.75(Lr ó S ó R)
        agregar("Serv-6", 1.0, [F, H, t(0.75, TA.L)],
                cada(0.75 * fws, TA.W) + cada(0.75 * 0.7, TA.E), cub(0.75, 0.75, 0.75))
    # -7: 0.6D + W + H   |   -8: 0.6D + 0.7E + H   (vuelco y levantamiento; H con 0.6 si se opone)
    alternativas_H = [t(1.0, TA.H), t(0.6, TA.H)]
    for W in cada(fws, TA.W):
        agregar("Serv-7", 0.6, [W], alternativas_H)
    for E in cada(0.7, TA.E):
        agregar("Serv-8", 0.6, [E], alternativas_H)
    return _sin_repetidas(filas)


def generar_todas_columnas(hipotesis_por_columna: list[list[HipotesisCarga]],
                           op: OpcionesCombinacion | None = None) -> list[list[Combinacion]]:
    """Servicio + últimas para las N columnas de una base combinada. Las listas de
    hipótesis van alineadas: la misma acción (tipo y nombre) en la misma posición de
    cada columna, con los valores de esa columna. Devuelve una lista de combinaciones
    por columna, con los mismos nombres y en el mismo orden."""
    op = op or OpcionesCombinacion()
    cargas = _Cargas(hipotesis_por_columna)
    filas = _servicio(cargas, op) + _ultimas(cargas, op)
    return [list(columna) for columna in zip(*filas)]


def generar_ultimas(hipotesis: list[HipotesisCarga],
                    op: OpcionesCombinacion | None = None) -> list[Combinacion]:
    return [f[0] for f in _ultimas(_Cargas([hipotesis]), op or OpcionesCombinacion())]


def generar_servicio(hipotesis: list[HipotesisCarga],
                     op: OpcionesCombinacion | None = None) -> list[Combinacion]:
    return [f[0] for f in _servicio(_Cargas([hipotesis]), op or OpcionesCombinacion())]


def generar_todas(hipotesis: list[HipotesisCarga],
                  op: OpcionesCombinacion | None = None) -> list[Combinacion]:
    """Genera servicio + últimas (el orden es el que verá el usuario)."""
    return generar_servicio(hipotesis, op) + generar_ultimas(hipotesis, op)
