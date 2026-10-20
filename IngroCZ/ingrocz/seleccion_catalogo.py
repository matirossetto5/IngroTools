"""
Selección automática de perfil de catálogo — IngroCZ.

Módulo de PROPUESTA, no de verificación nueva: reutiliza `main.calcular_correa()`
tal cual, corriéndolo para TODO el catálogo (C o Z, según lo pida el llamador)
con la misma geometría/cargas/configuración que un usuario pasaría para
verificar un perfil elegido a mano. No inventa ninguna regla normativa nueva.

Mismo camino de cálculo que el botón "Calcular" de la interfaz: con solapes
(`geo.solapes`, siempre en las Z) cada perfil se verifica con
`calcular_correa_verificacion_empalmes` (tramo con y sin empalme, se guarda
el reporte del tramo más exigido); sin solapes, `calcular_correa` con el
`armado` pedido. Así la propuesta no puede decir VERIFICA para un perfil
que después, al calcularlo, no verifica.

Alcance: UNA sola sección en toda la correa (no `calcular_correa_dos_secciones`)
— barrer el catálogo para DOS secciones
sería cuadrático en el tamaño del catálogo (combinaciones extremo x
intermedio) y no fue pedido. Si la correa usa dos secciones, se puede
proponer acá el perfil del vano extremo (el más solicitado) y, aparte,
verificar a mano un perfil más liviano para el intermedio.

Criterio de propuesta (decisión del usuario, 2026-08-06): entre los
perfiles que VERIFICAN, la propuesta es el de MENOR ÁREA de la sección
bruta (`PropiedadesBrutas.area`) — proxy directo de peso (mismo acero =
misma densidad, a igual longitud de correa el área manda). No es "menor
ratio de aprovechamiento" ni "listar sin elegir": se devuelve la lista
completa ordenada igual, pero además se expone `propuesta` como la
ganadora según este criterio.
"""

from __future__ import annotations
import logging
from dataclasses import dataclass
from typing import Callable

from .dominio import (
    GeometriaPortico, HipotesisDeCarga, OpcionesCombinacion, Acero,
    ConfiguracionArmado, TipoArmado,
)
from .catalogo import CATALOGO_C, CATALOGO_Z
from .geometria_seccion import propiedades_brutas, peso_lineal_kg_m
from .main import (
    calcular_correa, calcular_correa_verificacion_empalmes, ConfiguracionCorrea, ReporteCorrea,
)
from .entrada import validar_entrada

logger = logging.getLogger(__name__)


@dataclass
class CandidatoCatalogo:
    """Un perfil del catálogo evaluado contra la correa pedida."""
    nombre: str
    area: float                 # cm² — sección bruta (de TODA la sección armada), proxy de peso
    reporte: ReporteCorrea | None   # con empalme: el del tramo más exigido
    error: str | None           # str(excepción) si el cálculo falló para este perfil
    peso_kg_m: float = 0.0      # kg/m de TODA la sección (ver `geometria_seccion.peso_lineal_kg_m`)

    @property
    def verifica(self) -> bool:
        return self.reporte is not None and self.reporte.verifica_global


@dataclass
class ResultadoSeleccionCatalogo:
    """Resultado de `proponer_perfil_catalogo`: TODOS los candidatos
    evaluados, ordenados de menor a mayor área (proxy de peso)."""
    tipo: str  # 'C' | 'Z'
    candidatos: list[CandidatoCatalogo]

    @property
    def propuesta(self) -> CandidatoCatalogo | None:
        """El de menor área que verifica, o `None` si ninguno verifica."""
        for c in self.candidatos:
            if c.verifica:
                return c
        return None


def proponer_perfil_catalogo(
    tipo: str,
    geo: GeometriaPortico,
    hipotesis: list[HipotesisDeCarga],
    opciones: OpcionesCombinacion,
    config: ConfiguracionCorrea,
    acero: Acero,
    armado: ConfiguracionArmado = ConfiguracionArmado(),
    progreso: Callable[[int, int, str], None] | None = None,
) -> ResultadoSeleccionCatalogo:
    """
    Recorre TODO el catálogo del `tipo` pedido ('C'/'Z') y corre
    `calcular_correa` para cada perfil con la MISMA geometría, hipótesis de
    carga, combinaciones y configuración de detalle constructivo (LTB,
    apoyo, flecha) que se usarían para verificar un perfil elegido a mano.

    Un perfil que hace fallar `calcular_correa` (p.ej. no cumple un rango
    geométrico que alguna verificación exige a rajatabla) NO se descarta
    silenciosamente: queda en la lista con `error` seteado y `verifica`
    en `False`, trazable en vez de desaparecer de la lista.

    `progreso(hechos, total, nombre)` (opcional) se llama antes de evaluar
    cada perfil — lo usa la interfaz para mostrar el avance.
    """
    if tipo == "C":
        entradas = CATALOGO_C
    elif tipo == "Z":
        entradas = CATALOGO_Z
    else:
        raise ValueError(f"tipo inválido: {tipo!r} (usar 'C'/'Z')")
    con_empalme = bool(geo.solapes)
    validar_entrada(armado, con_empalme, None)
    factor_area = 1.0 if armado.tipo == TipoArmado.SIMPLE else 2.0   # dos perfiles

    candidatos: list[CandidatoCatalogo] = []
    for i, entrada in enumerate(entradas):
        if progreso:
            progreso(i, len(entradas), entrada.nombre)
        perfil = entrada.a_perfil_cz(acero)
        area = factor_area * propiedades_brutas(perfil).area
        try:
            if con_empalme:
                emp = calcular_correa_verificacion_empalmes(perfil, geo, hipotesis, opciones, config)
                reporte = max((emp.con_empalme, emp.sin_empalme), key=lambda r: r.ratio_max_global)
            else:
                reporte = calcular_correa(perfil, geo, hipotesis, opciones, config, armado=armado)
            error = None
        except (ValueError, ArithmeticError) as exc:
            # Falla esperada de ese perfil (dato inválido, sección fuera de rango,
            # matriz singular): se muestra junto al candidato.
            reporte = None
            error = str(exc)
        except Exception as exc:  # noqa: BLE001 -- un bug no debe tumbar toda la propuesta
            logger.exception("Error interno evaluando el perfil %s", entrada.nombre)
            reporte = None
            error = f"Error interno ({type(exc).__name__}): {exc}"
        candidatos.append(CandidatoCatalogo(
            nombre=entrada.nombre, area=area, reporte=reporte, error=error,
            peso_kg_m=factor_area * peso_lineal_kg_m(perfil),
        ))

    if progreso:
        progreso(len(entradas), len(entradas), "")
    candidatos.sort(key=lambda c: c.area)
    return ResultadoSeleccionCatalogo(tipo=tipo, candidatos=candidatos)
