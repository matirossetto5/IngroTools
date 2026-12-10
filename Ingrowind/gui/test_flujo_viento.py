"""Animación del viento del visor 3D (ui/widgets/flujo_viento.py): el flujo rodea el obstáculo y respeta los huecos."""

from __future__ import annotations

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from reportes.escena_3d import Cara, Escena, Flecha  # noqa: E402
from ui.widgets.flujo_viento import FlujoViento  # noqa: E402


def _caja(x0, x1, y0, y1, z0, z1):
    return [
        Cara([(x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)], (200, 200, 200), (0, 0, 1)),
        Cara([(x0, y0, z0), (x0, y1, z0), (x1, y1, z0), (x1, y0, z0)], (200, 200, 200), (0, 0, -1)),
        Cara([(x0, y0, z0), (x1, y0, z0), (x1, y0, z1), (x0, y0, z1)], (200, 200, 200), (0, -1, 0)),
    ]


def _escena(z0: float) -> Escena:
    e = Escena(caras=_caja(10, 30, 10, 30, z0, z0 + 8))
    e.viento = Flecha((20, -5, 4), (20, 5, 4), (0, 0, 0))  # sopla hacia +y
    return e


def _simular(flujo: FlujoViento, segundos: float = 6.0) -> list:
    for _ in range(int(segundos / 0.033)):
        flujo.avanzar(0.033)
    return flujo.estelas()


def test_sin_viento_no_hay_flujo():
    assert not FlujoViento(Escena(caras=_caja(0, 1, 0, 1, 0, 1))).valido


def test_el_flujo_avanza_en_la_direccion_del_viento():
    f = FlujoViento(_escena(0.0))
    antes = [e[-1][1] for e in f.estelas()]
    f.avanzar(0.05)
    despues = [e[-1][1] for e in f.estelas()]
    assert sum(b >= a for a, b in zip(antes, despues, strict=True)) > 0.9 * len(antes)
    assert all(abs(e[-1][0] - e[0][0]) < 1.0 for e in f.estelas())  # sin deriva lateral


def test_pasa_por_encima_de_un_cuerpo_apoyado():
    estelas = _simular(FlujoViento(_escena(0.0)))
    sobre = [p for e in estelas for p in e if 11.5 < p[0] < 28.5 and 11.5 < p[1] < 28.5]
    assert sobre and all(p[2] >= 7.5 for p in sobre)  # nunca atraviesa el cuerpo (techo a 8 m)


def test_pasa_por_debajo_de_una_marquesina_alta():
    estelas = _simular(FlujoViento(_escena(6.0)))
    sobre = [p for e in estelas for p in e if 12 < p[0] < 28 and 12 < p[1] < 28]
    assert sobre
    assert any(p[2] < 4.0 for p in sobre)  # hay partículas que circulan bajo la marquesina
    assert all(not (6.0 <= p[2] <= 14.0) or p[2] >= 14.0 - 0.5 or p[2] <= 6.0 for p in sobre)  # y ninguna la cruza


def test_visor_alterna_la_animacion():
    from PySide6.QtWidgets import QApplication

    from ui.widgets.visor_3d import Visor3D

    app = QApplication.instance() or QApplication([])
    visor = Visor3D()
    visor.resize(600, 400)
    visor.mostrar(_escena(0.0))
    assert visor._flujo.valido
    visor.animar_viento(True)
    visor._paso_animacion()
    visor.grab()
    assert visor._animando
    visor.animar_viento(False)
    assert not visor._temporizador.isActive()
    visor.mostrar(Escena(caras=_caja(0, 1, 0, 1, 0, 1)))  # sin viento: el botón se esconde
    assert visor._boton_viento.isHidden()
    app.processEvents()
