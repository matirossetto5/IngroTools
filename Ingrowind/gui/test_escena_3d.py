"""Tests de la escena 3D (sin Qt): cámara, encuadre, flechas y colores."""

import argparse
import math

import pytest

from gui.ejecutar_edificio_sprfv import calcular_resultados
from reportes.escena_3d import Camara, color_presion, encuadre, escena_nave, escena_presiones
from reportes.visual_edificio import geometria_valida
from viento102.edificio_sprfv.tipos import DireccionViento


def _resultado():
    args = argparse.Namespace(cumbrera=40, normal_cumbrera=20, altura=8, theta=15, v=45, exposicion="C",
                              clasificacion="cerrado", kzt=1.0, altitud=0, altura_abertura=None, g=None)
    return geometria_valida(40, 20, 8, 15), calcular_resultados(args)


def test_camara_base_ortonormal():
    der, arr, hacia = Camara(giro=-37, inclinacion=28).base()
    for a, b in ((der, arr), (der, hacia), (arr, hacia)):
        assert sum(x * y for x, y in zip(a, b)) == pytest.approx(0, abs=1e-12)
    assert math.hypot(*arr) == pytest.approx(1)


def test_planta_ve_el_techo_y_no_las_paredes():
    cam = Camara(giro=-90, inclinacion=90)
    assert cam.ve((0, 0, 1))
    assert not cam.ve((0, -1, 0))


def test_encuadre_entra_en_la_ventana():
    esc = escena_nave(geometria_valida(40, 20, 8, 15))
    proy = encuadre(esc, Camara(), 800, 600)
    xs, ys = zip(*(proy(p) for p in esc.puntos()))
    assert 0 <= min(xs) and max(xs) <= 800 and 0 <= min(ys) and max(ys) <= 600


def test_presiones_flechas_y_signo():
    geo, r = _resultado()
    d = DireccionViento.NORMAL_A_CUMBRERA
    esc = escena_presiones(geo, r.resultados[d], d, True, True)
    assert esc.leyenda.p_max_kn > 0 and esc.viento is not None
    # Pared a barlovento (y = 0, presión): las flechas llegan a la cara desde afuera (y < 0 -> y = 0).
    barlovento = [f for f in esc.flechas if f.normal_cara == pytest.approx((0, -1, 0)) and f.rotulo.startswith("+")]
    assert barlovento and barlovento[0].desde[1] < 0 and barlovento[0].hasta[1] == pytest.approx(0)
    # Cada cara con dato tiene el detalle para el cartel al pasar el mouse.
    assert all("p neta" in c.detalle for c in esc.caras if c.titulo and "Sin dato" not in c.detalle)


def test_sin_datos_deja_aviso():
    d = DireccionViento.NORMAL_A_CUMBRERA
    assert escena_presiones(None, None, d, True, True).aviso
    assert escena_nave(None).aviso


def test_paleta_neutra_en_cero_y_simetrica():
    assert color_presion(0, 1) == (245, 247, 250)
    assert color_presion(1, 1) == (178, 44, 68)
    assert color_presion(-1, 1) == (95, 61, 157)


# ------------------------------------------------------------------ escenas por tipología
def test_escenas_de_tipologias_sin_resultado_son_vacias():
    from reportes import escenas_tipologias as et
    for escena in (et.escena_cartel(None), et.escena_cubierta_aislada(None), et.escena_cr(None),
                   et.escena_silo(None), et.escena_otras(None), et.escena_paneles(None)):
        assert not escena.caras and escena.aviso


def test_vertiente_unica_gamma_0_llega_por_el_borde_alto():
    """Fig. 2.4-4 (Cap. 2-90, verificada renderizando la página): con γ = 0° el viento llega por el borde ALTO del
    faldón y CNW es la mitad alta; con γ = 180° llega por el borde bajo y CNW es la mitad baja."""
    import argparse

    from gui.ejecutar_cubierta_aislada import calcular_resultados_ca
    from reportes import escenas_tipologias as et
    args = argparse.Namespace(forma="vertiente_unica", theta=15.0, largo=10.0, ancho=8.0, altura=5.0, bloqueo=False,
                              area=3.0, g=None, v=45.0, exposicion="C", kzt=1.0, altitud=0.0)
    r = calcular_resultados_ca(args)

    def z_media(escena, titulo):
        zs = [p[2] for c in escena.caras if c.titulo == titulo for p in c.poligono]
        return sum(zs) / len(zs)

    for caso in et.casos_cubierta_aislada(r):
        if not caso.startswith("Normal"):
            continue
        escena = et.escena_cubierta_aislada(r, caso)
        barlovento, sotavento = z_media(escena, "Mitad a barlovento"), z_media(escena, "Mitad a sotavento")
        viento = escena.viento
        if "180" in caso:
            assert barlovento < sotavento and viento.desde[0] > viento.hasta[0]     # desde +x, por el borde bajo
        else:
            assert barlovento > sotavento and viento.desde[0] < viento.hasta[0]     # desde −x, por el borde alto
