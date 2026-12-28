"""
Objetos de resultado con trazabilidad.

`Verificacion` es la unidad atómica del sistema: representa un chequeo con su
valor calculado, su límite admisible, el estado y la referencia normativa que
lo respalda.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum

from .normativa import Referencia


class Estado(str, Enum):
    VERIFICA = "VERIFICA"
    NO_VERIFICA = "NO VERIFICA"


def cumple(demanda: float, capacidad: float) -> bool:
    """demanda ≤ capacidad, con una tolerancia relativa de 1e-9."""
    return demanda <= capacidad + 1e-9 * abs(capacidad)


@dataclass
class Verificacion:
    """Resultado de un único chequeo normativo.

    Convención: la verificación se cumple cuando `demanda <= capacidad`
    (ambos en las mismas unidades). Para chequeos donde el criterio es
    "el valor debe ser >= mínimo" (p. ej. cuantía), usar `demanda=minimo`
    y `capacidad=valor_real` para mantener la convención.
    """

    nombre: str
    demanda: float             # solicitación / valor requerido
    capacidad: float           # resistencia / valor admisible
    unidad: str
    referencia: Referencia
    detalle: str = ""          # cómo se obtuvo (memoria breve)
    combinacion: str = ""      # combinación de carga que la origina (si aplica)
    pasos: list[str] = field(default_factory=list)
    # Desarrollo paso a paso del cálculo: cada elemento es un renglón con la
    # fórmula simbólica, la sustitución numérica y el resultado, indicando de
    # dónde proviene cada valor. Se muestra en el informe/memoria como
    # "Cálculo detallado". Si está vacío, el informe cae al `detalle` breve.

    @property
    def aprovechamiento(self) -> float:
        """demanda / capacidad. >1 significa que NO verifica (infinito si no hay capacidad)."""
        if self.capacidad <= 0:
            return float("inf") if self.demanda > 0 else 0.0
        return self.demanda / self.capacidad

    @property
    def estado(self) -> Estado:
        # Tolerancia de redondeo: con la armadura justa, demanda y capacidad son el
        # mismo número salvo el último decimal de la coma flotante.
        return Estado.VERIFICA if cumple(self.demanda, self.capacidad) else Estado.NO_VERIFICA

    def resumen(self) -> str:
        return (
            f"[{self.estado.value}] {self.nombre}: "
            f"demanda={self.demanda:.4g} {self.unidad} <= "
            f"capacidad={self.capacidad:.4g} {self.unidad} "
            f"(uso {self.aprovechamiento*100:.1f}%)\n"
            f"    Fundamento: {self.referencia.cita()}"
        )


def verificacion_gobernante(verificaciones: list[Verificacion]) -> Verificacion | None:
    """La más exigida: primero las que no verifican (también las que no tienen
    capacidad, de aprovechamiento infinito) y, dentro de cada grupo, la de mayor
    aprovechamiento."""
    return max(verificaciones, key=lambda v: (v.estado is Estado.NO_VERIFICA, v.aprovechamiento), default=None)
