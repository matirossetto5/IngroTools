"""
Tests del marcado matematico (`reporte.mathmarkup`): construccion, parseo,
texto plano y tramos para Word.
"""

from ingrohydra.reporte import mathmarkup as mk


def test_constructores():
    assert mk.frac("1", "n") == "\\frac{1}{n}"
    assert mk.sup("R", "2/3") == "R^{2/3}"
    assert mk.sub("Q", "bi") == "Q_{bi}"
    assert mk.sqrt("1 + Z") == "\\sqrt{1 + Z}"


def test_to_plain_fraccion_y_superindice():
    assert mk.to_plain(mk.frac("A", "P")) == "A/P"
    # Numerador/denominador compuestos se parentizan.
    assert mk.to_plain(mk.frac("a + b", "2")) == "(a + b)/2"
    # Superindice numerico usa caracteres Unicode.
    assert mk.to_plain(mk.sup("m", "2")) == "m²"
    # Superindice no numerico cae a ^(...).
    assert mk.to_plain(mk.sup("R", "2/3")) == "R^(2/3)"


def test_to_plain_subindice_y_sqrt():
    assert mk.to_plain(mk.sub("Q", "bi")) == "Q_bi"
    assert mk.to_plain(mk.sqrt("1 + Z")) == "raiz(1 + Z)"


def test_to_runs_marca_super_y_subindices():
    runs = mk.to_runs("V = " + mk.frac("1", "n") + " · " + mk.sup("R", "2/3"))
    # El exponente 2/3 debe quedar como un tramo superindice.
    assert ("2/3", "sup") in runs
    # El resto es texto normal.
    assert any(estilo == "" for _, estilo in runs)


def test_to_runs_subindice():
    runs = mk.to_runs(mk.sub("Q", "bi") + " = 5")
    assert ("bi", "sub") in runs
    # La reconstruccion del texto concatenado conserva el contenido.
    assert "".join(t for t, _ in runs) == "Qbi = 5"


def test_parse_roundtrip_texto_simple():
    # Texto sin marcado vuelve igual.
    assert mk.to_plain("A = b · y") == "A = b · y"
