"""
Sección de cálculo: qué perfiles trabajan juntos en un punto de la correa.

Reúne en un solo objeto lo que las verificaciones necesitan de la sección, para que
cada artículo del reglamento se escriba UNA vez y valga igual para:

  - la sección simple (un perfil C o Z);
  - la sección armada (dos perfiles espalda con espalda, o en tubo), con las
    propiedades de los dos perfiles combinados;
  - la zona de empalme de una correa continua (`capas` = 2), donde hay dos
    secciones superpuestas, cada una con SU espesor.

Sobre `capas`: las chapas superpuestas no son una chapa del doble de espesor. La
resistencia al corte y al aplastamiento y los anchos efectivos dependen de h/t, b/t y
R/t de cada chapa, así que la capacidad del empalme es `capas` veces la de una sección
sola. Calcularla con 2t la sobreestima hasta casi 3 veces en corte (almas esbeltas) y
no corresponde a ninguna sección real.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from functools import cached_property
from typing import Union

from .dominio import ConfiguracionArmado, PerfilCZ, PropiedadesBrutas, TipoArmado
from .geometria_seccion import propiedades_brutas, propiedades_desde_segmentos, reflejo_segundo_perfil
from .seccion_efectiva import ResultadoSeccionEfectiva, propiedades_efectivas_flexion
from .seccion_efectiva_debil import ResultadoSeccionEfectivaDebil, propiedades_efectivas_flexion_debil
from .torsion_seccion import PropiedadesTorsion, propiedades_torsion


@dataclass(frozen=True, eq=False)
class SeccionCalculo:
    """
    perfil : perfil base (el que se repite en la armada y en el empalme).
    armado : simple, espalda con espalda o tubo.
    capas  : secciones iguales superpuestas que trabajan juntas (2 en el empalme).

    `bruta`, `torsion`, `efectiva` y `efectiva_debil` son de UNA sección; las
    funciones `verif_*` multiplican la capacidad por `capas`.
    """
    perfil: PerfilCZ
    armado: ConfiguracionArmado = ConfiguracionArmado()
    capas: int = 1

    @classmethod
    def de(cls, seccion: "PerfilCZ | SeccionCalculo") -> "SeccionCalculo":
        """Un perfil suelto es una sección simple: permite llamar a las
        verificaciones con cualquiera de los dos."""
        return seccion if isinstance(seccion, SeccionCalculo) else cls(seccion)

    def superpuesta(self, capas: int) -> "SeccionCalculo":
        """La misma sección con `capas` superpuestas."""
        if capas == self.capas:
            return self
        otra = replace(self, capas=capas)
        for clave in ("bruta", "torsion", "_cache"):     # no dependen de `capas`: no se recalculan
            if clave in self.__dict__:
                otra.__dict__[clave] = self.__dict__[clave]
        return otra

    # --- Propiedades de una sección -------------------------------------------------
    @cached_property
    def bruta(self) -> PropiedadesBrutas:
        return propiedades_brutas(self.perfil, self.armado)

    @cached_property
    def torsion(self) -> PropiedadesTorsion:
        return propiedades_torsion(self.perfil, self.armado, self.bruta)

    @cached_property
    def _cache(self) -> dict:
        return {}

    def efectiva(self, lado_comprimido: str, f_diseno: float | None = None) -> ResultadoSeccionEfectiva:
        """Sección efectiva en flexión del eje FUERTE con el `lado_comprimido`
        ("superior" | "inferior") a la tensión `f_diseno` (por defecto Fy)."""
        clave = (lado_comprimido, f_diseno)
        if clave not in self._cache:
            self._cache[clave] = self._con_segundo_perfil(
                propiedades_efectivas_flexion(self.perfil, lado_comprimido, f_diseno=f_diseno))
        return self._cache[clave]

    def efectiva_debil(self, lado_comprimido: str) -> ResultadoSeccionEfectivaDebil:
        """Sección efectiva en flexión del eje DÉBIL con el `lado_comprimido`
        ("izquierda" | "derecha") a la tensión Fy."""
        if lado_comprimido not in self._cache:
            self._cache[lado_comprimido] = self._con_segundo_perfil(
                propiedades_efectivas_flexion_debil(self.perfil, lado_comprimido))
        return self._cache[lado_comprimido]

    def _con_segundo_perfil(self, parcial: "_Efectiva") -> "_Efectiva":
        """
        Sección efectiva de la armada: los anchos efectivos de cada perfil se
        calculan como si estuviera aislado y el segundo es el reflejo del primero ya
        reducido. En el eje fuerte es exacto (los dos perfiles comparten eje neutro
        y fibra extrema); en el tubo, cada ala se trata como borde libre rigidizado
        por el labio y no como placa entre dos almas, que da menos resistencia que la
        real (lado seguro).
        """
        if not self.armado.es_armada:
            return parcial
        reflejar = reflejo_segundo_perfil(self.perfil, self.armado)
        segmentos = parcial.segmentos + [(reflejar(p1), reflejar(p2)) for p1, p2 in parcial.segmentos]
        return replace(parcial, segmentos=segmentos, propiedades=propiedades_desde_segmentos(segmentos, self.perfil.t))

    # --- Datos para las verificaciones ----------------------------------------------
    @property
    def n_perfiles(self) -> int:
        """Perfiles que resisten en paralelo: los de la armada por los superpuestos."""
        return self.capas * (2 if self.armado.es_armada else 1)

    @property
    def simetria_puntual(self) -> bool:
        """True en los perfiles Z, a los que el reglamento reduce Fe a la mitad."""
        return self.perfil.tipo == "Z"

    @property
    def detalle_perfiles(self) -> str:
        """Aclaración para la memoria cuando resiste más de un perfil ('' si es uno)."""
        partes = []
        if self.armado.tipo is TipoArmado.TUBO:
            partes.append("dos perfiles en tubo")
        elif self.armado.es_armada:
            partes.append("dos perfiles espalda con espalda")
        if self.capas > 1:
            partes.append(f"{self.capas} secciones superpuestas en el empalme")
        return " y ".join(partes)


_Efectiva = Union[ResultadoSeccionEfectiva, ResultadoSeccionEfectivaDebil]
