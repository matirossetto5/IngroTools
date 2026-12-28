"""
Solicitaciones de la correa: resuelve la viga continua (`viga_continua.py`) para cada
combinación de carga (`cargas.py`) y arma la envolvente.

Las combinaciones de SERVICIO (sin mayorar) dan la flecha y las ÚLTIMAS (mayoradas) los
momentos y cortes de diseño. `EnvolventeCorrea` filtra por tipo antes de buscar cada
máximo: nunca se mezclan. Cada resultado conserva su `Combinacion`, para poder informar
cuál gobierna.

Se resuelven los dos planos: 'fuerte' (`q_fuerte`, perpendicular al paramento) y 'debil'
(`q_debil`, en el plano del paramento, donde las tillas son apoyo).
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .dominio import Combinacion, GeometriaPortico, TipoCombinacion
from .viga_continua import ResultadoVigaContinua, construir_malla_correa, resolver_casos


@dataclass
class ResultadoCombinacionCorrea:
    """La viga resuelta para UNA combinación, con los máximos absolutos en toda la correa."""
    combinacion: Combinacion
    resultado: ResultadoVigaContinua
    M_max_abs: float        # kN·m
    V_max_abs: float        # kN
    flecha_max: float       # m


@dataclass
class EnvolventeCorrea:
    """Resultados de todas las combinaciones (servicio y últimas) en un plano."""
    resultados: list[ResultadoCombinacionCorrea]

    def de_tipo(self, tipo: TipoCombinacion) -> list[ResultadoCombinacionCorrea]:
        return [r for r in self.resultados if r.combinacion.tipo is tipo]

    @property
    def ultimas(self) -> list[ResultadoCombinacionCorrea]:
        return self.de_tipo(TipoCombinacion.ULTIMA)

    @property
    def servicio(self) -> list[ResultadoCombinacionCorrea]:
        return self.de_tipo(TipoCombinacion.SERVICIO)

    @property
    def gobernante_momento(self) -> ResultadoCombinacionCorrea | None:
        """Combinación ÚLTIMA con mayor |M|. `None` si no hay combinaciones últimas."""
        return max(self.ultimas, key=lambda r: r.M_max_abs, default=None)

    @property
    def gobernante_corte(self) -> ResultadoCombinacionCorrea | None:
        """Combinación ÚLTIMA con mayor |V|. `None` si no hay combinaciones últimas."""
        return max(self.ultimas, key=lambda r: r.V_max_abs, default=None)

    @property
    def gobernante_flecha(self) -> ResultadoCombinacionCorrea | None:
        """Combinación de SERVICIO con mayor flecha. `None` si no hay de servicio."""
        return max(self.servicio, key=lambda r: r.flecha_max, default=None)


def envolvente_correa(combinaciones: list[Combinacion], geo: GeometriaPortico,
                       EI_normal: float, EI_solape: float,
                       plano: str = "fuerte",
                       EI_intermedio: float | None = None) -> EnvolventeCorrea:
    """
    Resuelve la correa para todas las combinaciones en el `plano` 'fuerte' o 'debil'.
    Los EI [kN·m²] son los del eje de ese plano (ver `construir_malla_correa`).
    """
    if plano not in ("fuerte", "debil"):
        raise ValueError(f"plano inválido: {plano!r} (usar 'fuerte'/'debil')")
    if not combinaciones:
        return EnvolventeCorrea([])
    malla = construir_malla_correa(geo, EI_normal, EI_solape, EI_intermedio=EI_intermedio,
                                   apoyos_en_tillas=(plano == "debil"))
    luz_de_elemento = [min(int((malla.x_nodos[e.nodo_i] + malla.x_nodos[e.nodo_j]) / 2.0 // geo.separacion_porticos),
                           geo.n_luces - 1) for e in malla.elementos]
    q_por_luz = np.array([
        c.q_por_luz(plano, geo.n_luces) or [c.q_fuerte if plano == "fuerte" else c.q_debil] * geo.n_luces
        for c in combinaciones])
    resueltas = resolver_casos(malla, q_por_luz[:, luz_de_elemento])
    return EnvolventeCorrea([
        ResultadoCombinacionCorrea(
            combinacion=c, resultado=r,
            M_max_abs=float(np.max(np.abs(r.M))), V_max_abs=float(np.max(np.abs(r.V))),
            flecha_max=float(np.max(np.abs(r.v_diag))))
        for c, r in zip(combinaciones, resueltas)])
