"""
Tests del motor de composición de fórmulas como texto nativo
(`fundar.reporte.mathtext_flow`).

Verifica que la notación mathtext usada por el informe (`Run.tex`) y por las
referencias normativas (`Referencia.expresion_tex`) se parsea sin excepción,
produce cajas del tipo esperado (fracción, radical, sub/superíndice,
delimitadores) y se puede medir y dibujar sobre un lienzo real.
"""

import pytest

pytest.importorskip("reportlab")

from fundar.reporte import mathtext_flow as mf
from fundar.core.normativa import CATALOGO


def test_fuentes_disponibles():
    # En el entorno de test matplotlib está instalado (trae DejaVu Sans).
    assert mf.render_disponible() is True


def test_parseo_estructural():
    frac = mf._parse(r"\frac{a}{b}")
    assert isinstance(frac, mf.HList) and isinstance(frac.items[0], mf.Frac)
    raiz = mf._parse(r"\sqrt{f'_c}")
    assert isinstance(raiz.items[0], mf.Sqrt)
    scr = mf._parse(r"A_s")
    assert isinstance(scr.items[0], mf.Scripts)
    delim = mf._parse(r"\left(1+x\right)")
    assert isinstance(delim.items[0], mf.Delim)


def test_espaciado_no_deja_literales_de_comando():
    # \quad / \, / \mathrm no deben dejar el nombre del comando como texto.
    box = mf._parse(r"a \quad \mathrm{lado\ largo} \, b")
    textos = _todos_los_textos(box)
    assert "quad" not in "".join(textos)
    assert "mathrm" not in "".join(textos)
    assert "lado largo" in "".join(textos)


def _todos_los_textos(box):
    out = []
    if isinstance(box, mf.Glyph):
        out.append(box.texto)
    for attr in ("items",):
        for hijo in getattr(box, attr, []) or []:
            out += _todos_los_textos(hijo)
    for attr in ("num", "den", "inner", "base", "sup", "sub"):
        hijo = getattr(box, attr, None)
        if isinstance(hijo, mf._Box):
            out += _todos_los_textos(hijo)
    return out


@pytest.mark.parametrize("clave", list(CATALOGO.keys()))
def test_todas_las_expresiones_normativas_se_componen(clave):
    from reportlab.pdfgen import canvas

    ref = CATALOGO[clave]
    if not ref.expresion_tex:
        pytest.skip("sin expresión")
    c = canvas.Canvas("/dev/null")
    for linea in ref.expresion_tex:
        flow = mf.crear_formula(linea, fontsize=10, max_width=150 * 2.83)
        w, h = flow.wrap(150 * 2.83, 1000)
        assert flow.width > 0 and flow.height > 0
        flow.canv = c
        flow.draw()  # no debe lanzar


@pytest.mark.parametrize("tex", [
    r"\sigma_{max} = \frac{N}{A}\,(1 + 6\cdot\frac{e_x}{L} \pm 6\cdot\frac{e_y}{B})",
    r"FS = \frac{W_{base} + W_{relleno}}{|N_u|} \geq 1.5",
    r"d = h - recub - \frac{d_b}{2}",
    r"v_c = \lambda_s \sqrt{f'_c}\, \min\left\{0.33;\ 0.17\right\}",
])
def test_fracciones_de_pasos_se_componen(tex):
    from reportlab.pdfgen import canvas

    flow = mf.crear_formula(tex, fontsize=10, max_width=150 * 2.83)
    w, h = flow.wrap(150 * 2.83, 1000)
    assert w > 0 and h > 0
    flow.canv = canvas.Canvas("/dev/null")
    flow.draw()


def test_reduce_cuerpo_si_excede_ancho():
    tex = r"q_{ult} = c N_c + q N_q + 0.5 \gamma B N_\gamma"
    ancho_libre, _, _ = mf._parse(tex).measure(12.0)
    ancho = ancho_libre * 0.6  # más angosto que el natural → debe achicar
    flow = mf.crear_formula(tex, fontsize=12, max_width=ancho)
    flow.wrap(ancho, 1000)
    assert flow.width <= ancho + 0.5
    assert flow._fs < 12.0
