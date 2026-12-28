import sys
from datetime import date

import pytest

from engine.consumption.bill_extract import detect_bill_data

EDENOR = """
EDENOR S.A.
Tarifa: T1-R2
Período de consumo: 01/09/2025 al 31/10/2025
Energía consumida
Consumo total 620 kWh
Subtotal $ 85.000,10
IVA 21% $ 17.850,02
Total a pagar $ 98.500,45
Consumo del mismo período del año anterior 540 kWh
"""

CON_GENERACION = """
Edesur S.A.
Desde el 01/11/2025 hasta el 31/12/2025
Energía activa 450,5 kWh
Energía inyectada 120 kWh
Importe total: $ 64.210,00
"""


def test_detecta_periodo_kwh_importe_distribuidora_y_tarifa():
    d = detect_bill_data(EDENOR)
    assert (d.period_start, d.period_end) == (date(2025, 9, 1), date(2025, 10, 31))
    assert d.kwh == 620
    assert d.amount == pytest.approx(98500.45)
    assert d.distributor == "Edenor" and d.tariff == "T1-R2"
    assert d.confidence["kwh"] == "alta" and not d.needs_review
    bill = d.to_bill()
    assert bill.days == 61 and bill.amount == pytest.approx(98500.45)


def test_separa_energia_inyectada_del_consumo():
    d = detect_bill_data(CON_GENERACION)
    assert d.kwh == pytest.approx(450.5) and d.injected_kwh == 120
    assert d.period_end == date(2025, 12, 31) and d.distributor == "Edesur"


def test_valor_en_la_linea_siguiente_a_la_etiqueta():
    d = detect_bill_data("Período facturado\n01/03/2025 - 30/04/2025\nConsumo total\n540 kWh\nTotal a pagar\n$ 86.200,00")
    assert d.kwh == 540 and d.amount == pytest.approx(86200) and d.period_start == date(2025, 3, 1)


def test_texto_sin_datos_avisa_y_no_arma_factura():
    d = detect_bill_data("Factura de teléfono. Gracias por su compra.")
    assert not d.has_core_data and d.warnings
    with pytest.raises(ValueError, match="No se detectó"):
        d.to_bill()
    assert detect_bill_data("").warnings


def test_kwh_sin_palabra_clave_queda_marcado_como_dudoso():
    d = detect_bill_data("Del 01/01/2025 al 28/02/2025\nLectura 530 kWh")
    assert d.kwh == 530 and d.confidence["kwh"] == "baja" and d.needs_review


def test_periodo_de_duracion_rara_genera_advertencia():
    d = detect_bill_data("Período de consumo: 01/01/2025 al 05/01/2025\nConsumo total 20 kWh")
    assert any("días" in w for w in d.warnings)


def test_lee_un_pdf_digital(tmp_path):
    pymupdf = pytest.importorskip("pymupdf")
    from engine.consumption.bill_extract import detect_bill_in_file

    path = tmp_path / "factura.pdf"
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((50, 80), EDENOR.replace("\n\n", "\n"), fontsize=10)
    doc.save(str(path))
    d = detect_bill_in_file(path)
    assert d.kwh == 620 and d.period_end == date(2025, 10, 31) and d.distributor == "Edenor"


# --- facturas reales leídas por OCR (modelos públicos de argentina.gob.ar/subsidios/facturas) -------------

EDEA_OCR = """\
Edea  CUENTA N°: 73
PERIODO: 03/21 CUOTA 2 de 2
AV.  FECHAVENCIMIENTO:18/08
Domiclio de consumo: AV.  CONSUMOS ENTRE:
Medidor N°102307  22/04/202123/06/2021
Consumos registrados  TOTAL A PAGAR:  $*****1.168,72
Estado anterior al22/04
Consumo: 322 R
Total a Facturar: 322  Tarifas aplicadas
Gasto diaro de electricidad: $**28,561.  FECHA  C.EUO  C.VARIABLE  KWH  DAS
SUBTOTAL IMPUESTOS  283,33
TOTAL FACTURA  1.168,72
"""


def test_ocr_edea_fechas_pegadas_monto_con_asteriscos_y_consumo_sin_unidad() -> None:
    d = detect_bill_data(EDEA_OCR)
    assert (d.period_start, d.period_end) == (date(2021, 4, 22), date(2021, 6, 23))
    assert d.kwh == 322
    assert d.amount == pytest.approx(1168.72)
    assert d.distributor == "EDEA"
    assert d.confidence["kwh"] == "baja"  # sin unidad: se pide revisar


def test_periodo_con_y_entre_fechas() -> None:
    d = detect_bill_data("Período de consumo: 22/04/2021 y 23/06/2021\nConsumo total 322 kWh\nTotal a pagar $ 9.500,00")
    assert (d.period_start, d.period_end) == (date(2021, 4, 22), date(2021, 6, 23))


def test_un_kwh_suelto_no_es_el_consumo() -> None:
    d = detect_bill_data("Precio por 1 kWh $ 45,3\nTotal a pagar $ 8.200,00")
    assert d.kwh is None


def test_un_monto_chico_suelto_no_es_el_total() -> None:
    d = detect_bill_data("Total 8\nTotal a pagar $ 12.345,67")
    assert d.amount == pytest.approx(12345.67)


def test_imagen_sin_motor_de_ocr_avisa(monkeypatch, tmp_path) -> None:
    import engine.consumption.bill_extract as be

    monkeypatch.setattr(be, "_OCR_ENGINE", None)
    monkeypatch.setitem(sys.modules, "rapidocr_onnxruntime", None)
    foto = tmp_path / "factura.png"
    foto.write_bytes(b"x")
    with pytest.raises(be.OcrUnavailableError):
        be.extract_text_from_image(foto)


@pytest.mark.parametrize(
    ("texto", "desde", "hasta"),
    [
        ("Titular del servicio  Periodo: JUN-2022  Hoja 1", date(2022, 6, 1), date(2022, 6, 30)),
        ("Período facturado: diciembre 2021", date(2021, 12, 1), date(2021, 12, 31)),
        ("PERIODO: 02/2024", date(2024, 2, 1), date(2024, 2, 29)),
    ],
)
def test_periodo_que_solo_indica_el_mes(texto: str, desde: date, hasta: date) -> None:
    d = detect_bill_data(f"{texto}\nConsumo total 261 kWh\nTotal a pagar $ 5.789,10")
    assert (d.period_start, d.period_end) == (desde, hasta)
    assert d.confidence["period"] == "baja"
    assert d.needs_review


def test_fechas_completas_ganan_al_mes_suelto() -> None:
    d = detect_bill_data("Periodo: JUN-2022\nConsumo del 07/05/2022 al 07/06/2022\nConsumo total 261 kWh")
    assert (d.period_start, d.period_end) == (date(2022, 5, 7), date(2022, 6, 7))
