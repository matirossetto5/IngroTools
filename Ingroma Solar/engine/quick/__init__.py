from engine.quick.cities import ARGENTINE_CITIES, City, find_city
from engine.quick.quote import (
    MIN_MONTHS_FOR_SEASONALITY,
    BillsConsumption,
    QuickAssumptions,
    QuickOffer,
    QuickQuote,
    annual_kwh_from_bill,
    build_quick_quote,
    consumption_from_bills,
    monthly_production_shares,
)

__all__ = [
    "ARGENTINE_CITIES",
    "MIN_MONTHS_FOR_SEASONALITY",
    "BillsConsumption",
    "City",
    "QuickAssumptions",
    "QuickOffer",
    "QuickQuote",
    "annual_kwh_from_bill",
    "build_quick_quote",
    "consumption_from_bills",
    "find_city",
    "monthly_production_shares",
]
