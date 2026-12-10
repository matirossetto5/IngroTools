"""Comparación de C&R entre CIRSOC 102-2005 y 102-25: empareja filas por (elemento, zona) y mide la variación de la
presión de diseño positiva y negativa (sobre la magnitud: «+» = más carga en la 2025)."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class FilaComparacionCR:
    elemento: str
    zona: str
    gcp_pos_2005: float | None
    gcp_neg_2005: float | None
    gcp_pos_2025: float | None
    gcp_neg_2025: float | None
    p_pos_2005: float | None  # presión de diseño [N/m²] (con la presión mínima de cada edición)
    p_neg_2005: float | None
    p_pos_2025: float | None
    p_neg_2025: float | None

    @staticmethod
    def _variacion(a: float | None, b: float | None) -> float | None:
        if a is None or b is None or abs(a) < 1e-9:
            return None
        return (abs(b) - abs(a)) / abs(a) * 100.0 if a * b > 0 else (b - a) / abs(a) * 100.0

    @property
    def variacion_pos_pct(self) -> float | None:
        return self._variacion(self.p_pos_2005, self.p_pos_2025)

    @property
    def variacion_neg_pct(self) -> float | None:
        return self._variacion(self.p_neg_2005, self.p_neg_2025)


def comparar_cr(filas_2005, filas_2025) -> list[FilaComparacionCR]:
    """``filas_*``: listas de ``FilaCR`` (cualquier objeto con ``elemento``, ``zona``, ``gcp_*`` y ``p_*_dis``). Primero
    las zonas de la 2025 (en su orden) y al final las exclusivas de la 2005 (p. ej. alero)."""
    a = {(f.elemento, f.zona): f for f in filas_2005}
    b = {(f.elemento, f.zona): f for f in filas_2025}
    out = []
    for clave in list(b) + [k for k in a if k not in b]:
        x, y = a.get(clave), b.get(clave)
        out.append(FilaComparacionCR(
            clave[0], clave[1],
            x and x.gcp_positivo, x and x.gcp_negativo, y and y.gcp_positivo, y and y.gcp_negativo,
            x and x.p_positiva_dis, x and x.p_negativa_dis, y and y.p_positiva_dis, y and y.p_negativa_dis))
    return out
