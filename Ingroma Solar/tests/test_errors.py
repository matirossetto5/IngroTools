"""Los mensajes de validación llegan al usuario en español y con el nombre del campo en pantalla."""

import pytest

from engine.consumption.bills import FIELD_LABELS, ElectricBill
from engine.errors import describe_error


def _message(**changes) -> str:
    data = {"period_start": "2025-01-01", "period_end": "2025-01-31", "kwh": 300, **changes}
    with pytest.raises(ValueError) as info:
        ElectricBill(**data)
    return describe_error(info.value, FIELD_LABELS)


def test_messages_are_in_spanish():
    assert _message(kwh=-5) == "kWh: tiene que ser mayor o igual que 0"
    assert _message(amount="mucho") == "Importe: el valor no es válido"
    assert _message(period_end="2024-12-01") == "La fecha 'hasta' no puede ser anterior a 'desde'"
    assert _message(kwh=-5, injected_kwh=-1).splitlines() == [
        "kWh: tiene que ser mayor o igual que 0", "Energía inyectada: tiene que ser mayor o igual que 0"]


def test_other_errors_keep_their_text():
    assert describe_error(ValueError("El panel necesita un nombre.")) == "El panel necesita un nombre."
