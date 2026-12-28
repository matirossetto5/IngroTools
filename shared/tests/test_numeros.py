"""Los campos numéricos leen lo mismo con Windows en español o en inglés."""

import pytest
from ingro_brand.numeros import CampoDecimal, leer_decimal
from PySide6.QtCore import QLocale, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication([])


@pytest.fixture(params=[QLocale(QLocale.Spanish, QLocale.Argentina), QLocale(QLocale.English, QLocale.UnitedStates),
                        QLocale.c()], ids=["es_AR", "en_US", "C"])
def campo(request, qapp):
    def crear(decimales=3, minimo=0.0, maximo=1e6, valor=1.0, sufijo=" m", miles=False) -> CampoDecimal:
        c = CampoDecimal()
        c.setLocale(request.param)
        c.setRange(minimo, maximo)
        c.setDecimals(decimales)
        c.setGroupSeparatorShown(miles)
        c.setSuffix(sufijo)
        c.setValue(valor)
        return c
    return crear


def _escribir(c: CampoDecimal, texto: str) -> float:
    c.lineEdit().selectAll()
    QTest.keyClicks(c.lineEdit(), texto)
    QTest.keyClick(c, Qt.Key_Return)
    return c.value()


@pytest.mark.parametrize("texto,valor", [("2.5", 2.5), ("2,5", 2.5), (",5", 0.5), ("0.125", 0.125), ("0,125", 0.125),
                                         ("1.250", 1.25), ("1.234,5", 1234.5), ("1,234.5", 1234.5),
                                         ("1.250.000", 1_250_000), ("48", 48)])
def test_con_tres_decimales(campo, texto, valor):
    assert _escribir(campo(maximo=1e7), texto) == pytest.approx(valor)


@pytest.mark.parametrize("texto,valor", [("6.200", 6200), ("6200", 6200), ("12,5", 12.5), ("12.5", 12.5), ("0.12", 0.12),
                                         ("1.250.000", 1_250_000), ("1.234,56", 1234.56)])
@pytest.mark.parametrize("miles", [True, False])
def test_con_dos_decimales_el_punto_es_de_miles(campo, texto, valor, miles):
    assert _escribir(campo(decimales=2, maximo=1e7, miles=miles), texto) == pytest.approx(valor)


def test_sin_decimales(campo):
    assert _escribir(campo(decimales=0), "6.200") == 6200
    assert _escribir(campo(decimales=0, maximo=100), "12,4") == 12


def test_si_con_miles_no_entra_es_decimal(campo):
    assert _escribir(campo(decimales=2, maximo=100), "9.125") == pytest.approx(9.12, abs=0.011)


def test_lo_que_no_es_un_numero_no_entra(campo):
    c = campo(minimo=0.5, maximo=10, valor=2)
    assert _escribir(c, "abc") == 2
    assert _escribir(c, "-3") == 3  # el signo se rechaza
    assert _escribir(c, "0.1") == 3  # menor que el mínimo: vuelve al anterior
    assert _escribir(c, "85") == 8  # la segunda cifra se pasa del máximo


def test_mostrar_y_releer_no_cambia_el_valor(campo):
    for decimales, valor in ((0, 4500), (2, 4500.25), (3, 1.25), (4, 0.0055)):
        for miles in (True, False):
            c = campo(decimales=decimales, valor=valor, miles=miles)
            c.interpretText()
            assert c.value() == pytest.approx(valor)


def test_texto_especial(campo):
    c = campo(valor=0)
    c.setSpecialValueText("Automático")
    c.interpretText()
    assert c.value() == 0 and c.text() == "Automático"
    assert _escribir(c, "2,5") == 2.5


@pytest.mark.parametrize("texto", ["", "-", "1.2.3", "1,2,3", "1.2,3,4", "12 m", "nan", "1e5"])
def test_leer_decimal_rechaza(texto):
    assert leer_decimal(texto) is None
