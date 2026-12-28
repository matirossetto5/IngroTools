"""
Propuestas automáticas: el perfil de catálogo más liviano que verifica
(`proponer_perfil_catalogo`) y el espesor de los vanos intermedios de una C continua
(`proponer_espesor_intermedio`).

Cada candidato se calcula igual que con el botón Calcular (`entrada.construir_entrada`
con el mismo caso y otro perfil), así que la propuesta no puede decir VERIFICA de un
perfil que después no verifica. Con empalme se guarda el reporte del tramo más exigido.

La propuesta de perfil busca UNA sección para toda la correa: si el caso lleva otro
espesor en los vanos intermedios, lo ignora. Entre los que verifican se elige el de menor área
bruta (a igual acero y largo, el de menor peso).
"""

from __future__ import annotations

import copy
import logging
from dataclasses import dataclass, replace
from typing import Callable

from .catalogo import CATALOGO_C, CATALOGO_Z
from .entrada import construir_entrada
from .geometria_seccion import peso_lineal_kg_m, propiedades_brutas
from .main import ReporteCorrea

logger = logging.getLogger(__name__)

# Espesores normalizados de chapa del catálogo PENTA-KA [mm], de menor a mayor.
ESPESORES_CATALOGO_MM = (0.9, 1.25, 1.6, 2.0, 2.5, 3.2, 4.75)


@dataclass
class CandidatoCatalogo:
    """Un perfil del catálogo, calculado para la correa pedida. `area` [cm²] y `peso_kg_m`
    son de TODA la sección (dos perfiles si es armada). Si el cálculo falló, `reporte` es
    `None` y `error` dice por qué."""
    nombre: str
    area: float
    peso_kg_m: float
    reporte: ReporteCorrea | None = None
    error: str | None = None

    @property
    def verifica(self) -> bool:
        return self.reporte is not None and self.reporte.verifica_global


@dataclass
class ResultadoSeleccionCatalogo:
    """Todos los candidatos, de menor a mayor área."""
    tipo: str  # 'C' | 'Z'
    candidatos: list[CandidatoCatalogo]

    @property
    def propuesta(self) -> CandidatoCatalogo | None:
        """El de menor área que verifica, o `None` si ninguno lo hace."""
        return next((c for c in self.candidatos if c.verifica), None)


def proponer_perfil_catalogo(
    tipo: str,
    caso: dict,
    progreso: Callable[[int, int, str], None] | None = None,
) -> ResultadoSeleccionCatalogo:
    """
    Calcula `caso` con cada perfil del catálogo de ese `tipo` ('C'/'Z'); del caso se usa
    todo menos el perfil. Un perfil que no se puede calcular queda en la lista con su
    `error`. `progreso(hechos, total, nombre)` se llama antes de cada uno.
    """
    if tipo not in ("C", "Z"):
        raise ValueError(f"tipo inválido: {tipo!r} (usar 'C'/'Z')")
    catalogo = CATALOGO_C if tipo == "C" else CATALOGO_Z
    caso = copy.deepcopy(caso)
    caso["perfil"].update(modo="catalogo", nombre_catalogo=catalogo[0].nombre)
    base = replace(construir_entrada(caso), perfil_intermedio=None)
    base.validar()
    acero, n_perfiles = base.perfil.acero, 2 if base.armado.es_armada else 1

    candidatos = []
    for i, del_catalogo in enumerate(catalogo):
        if progreso:
            progreso(i, len(catalogo), del_catalogo.nombre)
        perfil = del_catalogo.a_perfil_cz(acero)
        candidato = CandidatoCatalogo(del_catalogo.nombre, area=n_perfiles * propiedades_brutas(perfil).area,
                                      peso_kg_m=n_perfiles * peso_lineal_kg_m(perfil))
        try:
            reportes = replace(base, perfil=perfil).calcular()
            candidato.reporte = max(reportes.values(), key=lambda r: r.ratio_max_global)
        except (ValueError, ArithmeticError) as exc:       # el perfil no sirve para esta correa
            candidato.error = str(exc)
        except Exception as exc:  # noqa: BLE001 -- un error de programa no debe tumbar toda la propuesta
            logger.exception("Error interno evaluando el perfil %s", del_catalogo.nombre)
            candidato.error = f"Error interno ({type(exc).__name__}): {exc}"
        candidatos.append(candidato)
    if progreso:
        progreso(len(catalogo), len(catalogo), "")
    return ResultadoSeleccionCatalogo(tipo, sorted(candidatos, key=lambda c: c.area))


@dataclass
class PropuestaEspesor:
    """Espesor propuesto para los vanos intermedios (`None` = ninguno más delgado que el de
    los extremos verifica) y si con él verifican también los vanos extremos."""
    t_mm: float | None
    t_extremo_mm: float
    extremos_verifican: bool = False


def proponer_espesor_intermedio(
    caso: dict, progreso: Callable[[int, int, str], None] | None = None,
) -> PropuestaEspesor:
    """El espesor normalizado más delgado con que verifican los vanos intermedios de una
    C continua, dejando en los extremos el del perfil de `caso`."""
    caso = copy.deepcopy(caso)
    caso["geometria"]["usar_t_intermedio"] = False
    base = construir_entrada(caso)
    if base.geo.n_luces <= 2:
        raise ValueError("Con dos luces o menos no hay vanos intermedios: los dos tramos son extremos.")
    replace(base, perfil_intermedio=base.perfil).validar()
    t_extremo = base.perfil.t * 10.0
    espesores = [t for t in ESPESORES_CATALOGO_MM if t < t_extremo - 1e-6]
    for i, t in enumerate(espesores):
        if progreso:
            progreso(i, len(espesores), f"t = {t:g} mm")
        try:
            tramos = replace(base, perfil_intermedio=replace(base.perfil, t=t / 10.0)).calcular()
        except (ValueError, ArithmeticError):      # ese espesor no sirve (p. ej. fuera de límites)
            logger.debug("Vanos intermedios con t=%g mm: no se pudo calcular", t, exc_info=True)
            continue
        if tramos["intermedio"].verifica_global:
            return PropuestaEspesor(t, t_extremo, tramos["extremo"].verifica_global)
    return PropuestaEspesor(None, t_extremo)
