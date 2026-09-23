"""
Tests de la grilla de replanteo de fundaciones: modelo (`fundar.core.proyecto.
Grilla`), dibujo (`fundar.reporte.grilla`) e inclusión en la memoria del
proyecto.
"""

import pytest

from fundar.core.proyecto import (
    Grilla, Proyecto, Fundacion, TipoFundacion, etiqueta_eje_x, etiqueta_eje_y,
)


# ===== Modelo ==============================================================
def test_etiquetas_de_eje():
    assert [etiqueta_eje_x(i) for i in range(5)] == ["A", "B", "C", "D", "E"]
    assert etiqueta_eje_x(25) == "Z"
    assert etiqueta_eje_x(26) == "AA"
    assert etiqueta_eje_x(27) == "AB"
    assert [etiqueta_eje_y(j) for j in range(3)] == ["1", "2", "3"]


def test_ejes_y_posiciones():
    g = Grilla(sep_x=[4.0, 5.0], sep_y=[3.5, 3.5, 3.0])
    assert g.n_ejes_x == 3 and g.n_ejes_y == 4
    assert g.posiciones_x() == [0.0, 4.0, 9.0]
    assert g.posiciones_y() == [0.0, 3.5, 7.0, 10.0]


def test_ejes_sin_separaciones():
    g = Grilla()
    assert g.n_ejes_x == 1 and g.n_ejes_y == 1
    assert g.posiciones_x() == [0.0] and g.posiciones_y() == [0.0]


def test_asignar_quitar_y_conteo():
    g = Grilla(sep_x=[4.0], sep_y=[3.0, 3.0])
    g.asignar(0, 0, "Z1")
    g.asignar(1, 0, "Z1")
    g.asignar(0, 2, "Z2")
    assert g.asignada(0, 0) == "Z1"
    assert g.asignada(1, 1) is None
    assert g.conteo() == {"Z1": 2, "Z2": 1}
    g.asignar(0, 0, None)
    assert g.asignada(0, 0) is None
    assert g.conteo() == {"Z1": 1, "Z2": 1}


def test_conteo_filtra_por_nombres_validos():
    g = Grilla(sep_x=[4.0], sep_y=[3.0])
    g.asignar(0, 0, "Z1")
    g.asignar(1, 1, "Borrada")
    assert g.conteo({"Z1"}) == {"Z1": 1}


def test_renombrar_y_quitar_fundacion():
    g = Grilla(sep_x=[4.0], sep_y=[3.0])
    g.asignar(0, 0, "Z1")
    g.asignar(1, 1, "Z1")
    g.asignar(0, 1, "Z2")
    g.renombrar_fundacion("Z1", "Zapata 1")
    assert g.conteo() == {"Z2": 1, "Zapata 1": 2}
    g.quitar_fundacion("Z2")
    assert g.conteo() == {"Zapata 1": 2}


def test_podar_descarta_nudos_fuera_de_grilla():
    g = Grilla(sep_x=[4.0, 5.0], sep_y=[3.0, 3.0])
    g.asignar(2, 2, "Z1")     # dentro (ejes 0..2 en ambos)
    g.asignar(0, 0, "Z2")
    g.sep_x = [4.0]           # ahora solo ejes 0..1 en X → (2,2) queda afuera
    g.podar()
    assert g.asignada(2, 2) is None
    assert g.asignada(0, 0) == "Z2"


def test_podar_descarta_fundaciones_inexistentes():
    g = Grilla(sep_x=[4.0], sep_y=[3.0])
    g.asignar(0, 0, "Z1")
    g.asignar(1, 1, "Fantasma")
    g.podar({"Z1"})
    assert g.conteo() == {"Z1": 1}


def test_vacia():
    g = Grilla(sep_x=[4.0], sep_y=[3.0])
    assert g.vacia
    g.asignar(0, 0, "Z1")
    assert not g.vacia


def test_roundtrip_json():
    g = Grilla(sep_x=[4.0, 5.0], sep_y=[3.5])
    g.asignar(0, 0, "Z1")
    p = Proyecto(nombre="P", grilla=g)
    p2 = Proyecto.from_dict(p.to_dict())
    assert p2.grilla.sep_x == [4.0, 5.0]
    assert p2.grilla.sep_y == [3.5]
    assert p2.grilla.asignada(0, 0) == "Z1"


def test_proyecto_viejo_sin_grilla():
    # Proyectos guardados antes de existir la grilla no traen la clave.
    p = Proyecto.from_dict({"nombre": "Viejo", "fundaciones": []})
    assert isinstance(p.grilla, Grilla)
    assert p.grilla.vacia


def test_from_dict_ignora_valores_invalidos():
    g = Grilla.from_dict({"sep_x": ["4", "malo", 5], "sep_y": None,
                          "asignaciones": {"0,0": "Z1", "1,1": ""}})
    assert g.sep_x == [4.0, 5.0]
    assert g.sep_y == []
    assert g.asignaciones == {"0,0": "Z1"}   # descarta nombre vacío


# ===== Dibujo ==============================================================
def test_fig_grilla_smoke():
    pytest.importorskip("matplotlib")
    from fundar.reporte.grilla import fig_grilla

    g = Grilla(sep_x=[4.0, 5.0], sep_y=[3.5, 3.0])
    g.asignar(0, 0, "Z1")
    g.asignar(2, 1, "Z2")
    fig = fig_grilla(g, ["Z1", "Z2"])
    assert fig.get_axes()


def test_fig_grilla_vacia_no_falla():
    pytest.importorskip("matplotlib")
    from fundar.reporte.grilla import fig_grilla

    fig = fig_grilla(Grilla(sep_x=[3.0], sep_y=[3.0]), [])
    assert fig.get_axes()


# ===== Inclusión en la memoria =============================================
def _proyecto_con_grilla():
    g = Grilla(sep_x=[4.0], sep_y=[3.0])
    g.asignar(0, 0, "Zapata 1")
    g.asignar(1, 1, "Zapata 1")
    return Proyecto(
        nombre="Proyecto",
        fundaciones=[Fundacion(nombre="Zapata 1", tipo=TipoFundacion.ZAPATA_AISLADA)],
        grilla=g,
    )


def test_bloque_plano_grilla_pdf():
    pytest.importorskip("reportlab")
    from fundar.reporte.memoria import _bloque_plano_grilla, _estilos_parrafo

    story = _bloque_plano_grilla(_proyecto_con_grilla(), _estilos_parrafo())
    assert story                                  # no vacío
    # Sin grilla asignada → sin sección.
    vacio = _bloque_plano_grilla(Proyecto(nombre="P"), _estilos_parrafo())
    assert vacio == []
