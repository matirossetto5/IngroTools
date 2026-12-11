"""Moneda del análisis económico: pesos (nominales) o dólares, con devaluación.

Los equipos se cotizan en dólares y la tarifa eléctrica está en pesos. El flujo de caja
se arma en pesos nominales (la tarifa escala por su inflación; los costos dolarizados se
devalúan con el tipo de cambio) y, si el análisis es en dólares, cada año se convierte con
el tipo de cambio de ese año. Así, si la devaluación iguala la escalación de la tarifa, el
ahorro medido en dólares queda constante, que es lo esperable.

Convención de años: igual que la tarifa y el O&M (que escalan con `año − 1`), el año 1
usa el tipo de cambio inicial y el año N, `inicial × (1 + devaluación)^(N−1)`."""

from __future__ import annotations

from dataclasses import dataclass

ARS = "ARS"
USD = "USD"


@dataclass(frozen=True)
class CurrencyModel:
    analysis_currency: str = ARS
    """Moneda en la que se expresan los resultados: "ARS" o "USD"."""
    initial_exchange_rate: float = 1.0
    """Pesos por dólar al momento del proyecto (año 0 y año 1)."""
    annual_devaluation: float = 0.0
    """Devaluación anual estimada del peso (fracción; 0,2 = 20 % por año)."""

    def __post_init__(self) -> None:
        if self.analysis_currency not in (ARS, USD):
            raise ValueError("La moneda del análisis debe ser 'ARS' o 'USD'")
        if self.initial_exchange_rate <= 0:
            raise ValueError("El tipo de cambio inicial debe ser positivo")
        if self.annual_devaluation <= -1:
            raise ValueError("La devaluación anual debe ser mayor a -100 %")

    @property
    def in_usd(self) -> bool:
        return self.analysis_currency == USD

    def exchange_rate(self, year: int) -> float:
        """Pesos por dólar durante el año `year` (0 = hoy)."""
        return self.initial_exchange_rate * (1 + self.annual_devaluation) ** max(year - 1, 0)

    def to_analysis(self, amount_local: float, year: int) -> float:
        """Pasa un importe en pesos del año `year` a la moneda del análisis."""
        return amount_local / self.exchange_rate(year) if self.in_usd else amount_local

    def local_drift(self, year: int) -> float:
        """Factor por el que un costo dolarizado de hoy, ya pasado a pesos al tipo de
        cambio inicial, sube en pesos hasta el año `year`."""
        return (1 + self.annual_devaluation) ** max(year - 1, 0)
