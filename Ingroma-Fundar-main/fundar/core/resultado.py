"""
Objetos de resultado con trazabilidad.

`Verificacion` es la unidad atómica del sistema: representa un chequeo con su
valor calculado, su límite admisible, el estado y la referencia normativa que
lo respalda. `ResultadoCalculo` agrupa varias verificaciones (p. ej. todas las
de una zapata) y resuelve si el conjunto verifica.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum

from .normativa import Referencia


class Estado(str, Enum):
    VERIFICA = "VERIFICA"
    NO_VERIFICA = "NO VERIFICA"
    NO_APLICA = "NO APLICA"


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
        """demanda / capacidad. >1 significa que NO verifica."""
        if self.capacidad == 0:
            return float("inf")
        return self.demanda / self.capacidad

    @property
    def estado(self) -> Estado:
        return Estado.VERIFICA if self.demanda <= self.capacidad else Estado.NO_VERIFICA

    def resumen(self) -> str:
        return (
            f"[{self.estado.value}] {self.nombre}: "
            f"demanda={self.demanda:.4g} {self.unidad} <= "
            f"capacidad={self.capacidad:.4g} {self.unidad} "
            f"(uso {self.aprovechamiento*100:.1f}%)\n"
            f"    Fundamento: {self.referencia.cita()}"
        )


@dataclass
class ResultadoCalculo:
    """Conjunto de verificaciones de un elemento (p. ej. una zapata)."""

    titulo: str
    verificaciones: list[Verificacion] = field(default_factory=list)
    datos: dict = field(default_factory=dict)     # entradas y geometría resultante

    def agregar(self, v: Verificacion) -> Verificacion:
        self.verificaciones.append(v)
        return v

    @property
    def verifica(self) -> bool:
        return all(v.estado is Estado.VERIFICA for v in self.verificaciones)

    def resumen(self) -> str:
        estado = "VERIFICA" if self.verifica else "NO VERIFICA"
        lineas = [f"=== {self.titulo} — {estado} ==="]
        lineas += [v.resumen() for v in self.verificaciones]
        return "\n".join(lineas)
