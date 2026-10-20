"""
Solicitaciones de diseño de la correa — conecta `cargas.py` (combinaciones,
en ejes locales del perfil) con `viga_continua.py` (motor matricial).

Por cada `Combinacion` (servicio o última) resuelve la viga continua con
`q = combinacion.q_fuerte` y extrae los máximos de interés (M, V, flecha).
Con la lista completa de combinaciones arma una ENVOLVENTE que separa,
respetando el principio rector del proyecto (ver ARQUITECTURA_FASE0.md):
  - SERVICIO (sin mayorar) → gobierna la flecha máxima.
  - ÚLTIMA (mayorada)      → gobierna momento y corte de diseño.
Nunca se mezclan: `EnvolventeCorrea` filtra por `combinacion.tipo` antes de
buscar el máximo, así que una combinación de servicio jamás puede terminar
gobernando la resistencia (ni viceversa).

Cubre AMBOS planos: `plano='fuerte'` (default, `q_fuerte` — la componente
dominante, perpendicular a la cubierta) y `plano='debil'` (`q_debil`, para
la interacción biaxial C.5.2, ver `main.py`/`verif_interacciones.py`). El
motor (`viga_continua`) es el mismo en los dos casos, solo cambia qué
componente de `Combinacion` se usa como `q`, si las tillas son apoyo (solo
en el plano débil, ver `construir_malla_correa`) y con qué `EI` se resuelve
(EI_normal/EI_solape del eje correspondiente, Ix o Iy, los pasa quien
orquesta — este módulo no sabe de propiedades de sección).

Trazabilidad: cada resultado conserva la `Combinacion` de origen (nombre y
tipo), así el reporte final puede mostrar CUÁL combinación gobierna cada
verificación — requisito de auditabilidad del proyecto.
"""

from __future__ import annotations
from dataclasses import dataclass

import numpy as np

from .dominio import Combinacion, GeometriaPortico, TipoCombinacion
from .viga_continua import ResultadoVigaContinua, construir_malla_correa, resolver_viga_continua


@dataclass
class ResultadoCombinacionCorrea:
    """
    Resultado de resolver la viga continua bajo UNA combinación de carga.

    Atributos:
        combinacion : la `Combinacion` de origen (nombre, tipo, q_fuerte/q_debil)
                      — se conserva para trazabilidad del reporte.
        resultado   : salida completa del motor (`ResultadoVigaContinua`):
                      diagramas x,M,V y desplazamientos, por si se necesita
                      graficar o inspeccionar el detalle.
        M_max_abs   : máximo |M| a lo largo de toda la correa [kN·m].
        V_max_abs   : máximo |V| a lo largo de toda la correa [kN].
        flecha_max  : máximo |v_diag| a lo largo de TODA la correa [m] (no
                      solo en los nodos — ver convención de signo de `v`/
                      `v_diag` en `viga_continua.py`; acá ya se toma abs()).
    """
    combinacion: Combinacion
    resultado: ResultadoVigaContinua
    M_max_abs: float
    V_max_abs: float
    flecha_max: float


def resolver_combinacion_correa(combinacion: Combinacion, geo: GeometriaPortico,
                                 EI_normal: float, EI_solape: float,
                                 plano: str = "fuerte",
                                 EI_intermedio: float | None = None) -> ResultadoCombinacionCorrea:
    """
    Arma la malla de la correa (`construir_malla_correa`) con
    `q = combinacion.q_fuerte` (`plano='fuerte'`, default) o
    `combinacion.q_debil` (`plano='debil'`) y resuelve. `EI_normal`/
    `EI_solape` [kN·m²] deben calcularse aparte (propiedades de sección ×
    E, en las unidades del motor — Ix para el plano fuerte, Iy para el
    débil) — este bloque no hace esa conversión, solo orquesta. `EI_normal`
    es la rigidez de los vanos EXTREMOS; `EI_intermedio` (opcional) la de
    los vanos intermedios (`None` = una sola sección en toda la correa).
    """
    if plano not in ("fuerte", "debil"):
        raise ValueError(f"plano inválido: {plano!r} (usar 'fuerte'/'debil')")
    q = combinacion.q_fuerte if plano == "fuerte" else combinacion.q_debil
    malla = construir_malla_correa(geo, EI_normal, EI_solape, q=q, EI_intermedio=EI_intermedio,
                                    apoyos_en_tillas=(plano == "debil"),
                                    q_por_luz=combinacion.q_por_luz(plano, geo.n_luces))
    r = resolver_viga_continua(malla)
    return ResultadoCombinacionCorrea(
        combinacion=combinacion,
        resultado=r,
        M_max_abs=float(np.max(np.abs(r.M))),
        V_max_abs=float(np.max(np.abs(r.V))),
        flecha_max=float(np.max(np.abs(r.v_diag))),
    )


@dataclass
class EnvolventeCorrea:
    """
    Envolvente de solicitaciones sobre TODAS las combinaciones resueltas
    (típicamente la salida de `cargas.generar_todas`, mezcla de servicio y
    última — esta clase es la que separa ambos planos al buscar el máximo).
    """
    resultados: list[ResultadoCombinacionCorrea]

    def _de_tipo(self, tipo: TipoCombinacion) -> list[ResultadoCombinacionCorrea]:
        return [r for r in self.resultados if r.combinacion.tipo is tipo]

    def _gobernante(self, tipo: TipoCombinacion, clave) -> ResultadoCombinacionCorrea | None:
        candidatos = self._de_tipo(tipo)
        if not candidatos:
            return None
        return max(candidatos, key=clave)

    @property
    def gobernante_momento(self) -> ResultadoCombinacionCorrea | None:
        """Combinación ÚLTIMA con mayor |M|. None si no hay combinaciones últimas."""
        return self._gobernante(TipoCombinacion.ULTIMA, lambda r: r.M_max_abs)

    @property
    def gobernante_corte(self) -> ResultadoCombinacionCorrea | None:
        """Combinación ÚLTIMA con mayor |V|. None si no hay combinaciones últimas."""
        return self._gobernante(TipoCombinacion.ULTIMA, lambda r: r.V_max_abs)

    @property
    def gobernante_flecha(self) -> ResultadoCombinacionCorrea | None:
        """Combinación de SERVICIO con mayor flecha. None si no hay combinaciones de servicio."""
        return self._gobernante(TipoCombinacion.SERVICIO, lambda r: r.flecha_max)


def envolvente_correa(combinaciones: list[Combinacion], geo: GeometriaPortico,
                       EI_normal: float, EI_solape: float,
                       plano: str = "fuerte",
                       EI_intermedio: float | None = None) -> EnvolventeCorrea:
    """Resuelve la viga continua para cada combinación y arma la envolvente
    (`plano='fuerte'|'debil'`, ver `resolver_combinacion_correa`)."""
    resultados = [resolver_combinacion_correa(c, geo, EI_normal, EI_solape, plano=plano,
                                               EI_intermedio=EI_intermedio)
                  for c in combinaciones]
    return EnvolventeCorrea(resultados)
