"""
Smoke tests de los esquemas gráficos (`fundar/reporte/esquemas.py`) y de la
generación del PDF con formato de memoria de cálculo (`fundar/reporte/memoria.py`).

Solo se verifica que las figuras/documentos se generan sin excepción — no se
inspecciona el contenido visual (eso se revisa a ojo en el PDF exportado).
"""

from __future__ import annotations

import os

import pytest

from fundar.calculo.combinada import calcular_base_combinada
from fundar.calculo.pipeline import calcular_zapata
from fundar.core.geometria import Base, Columna, Tronco, columna_excentrica
from fundar.core.materiales import Acero, Hormigon
from fundar.core.proyecto import Fundacion, Proyecto
from fundar.core.solicitaciones import Combinacion, TipoCombinacion
from fundar.core.suelo import Suelo
from fundar.reporte import esquemas
from fundar.reporte.memoria import (
    memoria_pdf, memoria_pdf_combinada, memoria_pdf_proyecto, memoria_texto_combinada,
)

pymupdf = pytest.importorskip("pymupdf")


def _resultado(excentrica: bool = False):
    base = Base(L=2.6, B=2.6, h=0.55, Df=1.2, recubrimiento=0.075)
    if excentrica:
        columna = columna_excentrica(0.4, 0.4, base, {"+x", "+y"}, distancia_borde=0.05)
    else:
        columna = Columna(bx=0.4, by=0.4)
    suelo = Suelo(q_adm=250.0, peso_especifico=18.0, delta=25.0)
    horm, acero = Hormigon(fc=25.0), Acero(fy=420.0)
    combos = [
        Combinacion("D+L", TipoCombinacion.SERVICIO, N=900.0, Mx=60.0, My=40.0),
        Combinacion("1.2D+1.6L", TipoCombinacion.ULTIMA, N=1350.0, Mx=90.0, My=60.0),
    ]
    return calcular_zapata(base, columna, suelo, horm, acero, combos, db=0.016)


@pytest.mark.parametrize("excentrica", [False, True])
def test_figuras_se_generan_sin_excepcion(excentrica):
    rz = _resultado(excentrica)
    assert esquemas.fig_planta(rz) is not None
    assert esquemas.fig_corte(rz, "x") is not None
    assert esquemas.fig_corte(rz, "y") is not None
    assert esquemas.fig_3d(rz) is not None
    assert esquemas.fig_cargas(rz) is not None


def test_figuras_con_patilla_tronco_y_base_se_generan():
    """Corte con patilla de base (inf/sup) adoptada y elevación del tronco con
    patilla de longitud y dirección elegidas por el usuario."""
    base = Base(L=2.6, B=2.6, h=0.55, Df=1.2, recubrimiento=0.075)
    columna = Columna(bx=0.4, by=0.4)
    suelo = Suelo(q_adm=250.0, peso_especifico=18.0, delta=25.0)
    horm, acero = Hormigon(fc=25.0), Acero(fy=420.0)
    tronco = Tronco(altura=0.6, n_esquina=4, d_esquina=0.016,
                    d_estribos=0.006, sep_estribos=0.15, gancho_espera=True,
                    patilla_long=0.25, direccion_patilla="+x")
    # Combinación con tracción neta para forzar armadura superior (B.9).
    combos = [
        Combinacion("D+L", TipoCombinacion.SERVICIO, N=900.0, Mx=60.0, My=40.0),
        Combinacion("0.9D-W", TipoCombinacion.ULTIMA, N=-50.0, Mx=90.0, My=60.0),
    ]
    rz = calcular_zapata(base, columna, suelo, horm, acero, combos, db=0.016,
                         tronco=tronco, patilla_inferior=0.30, patilla_superior=0.20)
    assert esquemas.fig_corte(rz, "x") is not None
    assert esquemas.fig_corte(rz, "y") is not None
    assert esquemas.fig_tronco_elevacion(rz, "x") is not None
    assert esquemas.fig_tronco_elevacion(rz, "y") is not None


def test_memoria_pdf_genera_archivo(tmp_path):
    rz = _resultado()
    ruta = str(tmp_path / "memoria.pdf")
    meta = {"proyecto": "Obra Demo", "cliente": "Cliente SA", "obra": "Edificio Demo",
            "fundacion": "ZP-01", "ingeniero": "Ing. Pérez", "matricula": "MP 1234"}
    memoria_pdf(rz, ruta, meta)
    assert os.path.isfile(ruta)
    assert os.path.getsize(ruta) > 1000


def test_corte_con_tronco_enterrado_muestra_ntn_y_suelo():
    """Con el tronco enterrado (nivel sobre NTN negativo) el corte tiene que
    seguir dibujando: el terreno natural (z=0) entra en la vista y el relleno
    de suelo llega hasta el NTN (sin hueco entre el tronco y el terreno)."""
    from matplotlib.patches import Rectangle

    base = Base(L=2.6, B=2.6, h=0.55, Df=1.2, recubrimiento=0.075)
    columna = Columna(bx=0.4, by=0.4)
    suelo = Suelo(q_adm=250.0, peso_especifico=18.0, delta=25.0)
    horm, acero = Hormigon(fc=25.0), Acero(fy=420.0)
    # altura total < Df − h ⇒ el tope del tronco queda por debajo del NTN.
    tronco = Tronco(altura=0.5, n_esquina=4, d_esquina=0.016,
                    d_estribos=0.006, sep_estribos=0.15, gancho_espera=True)
    combos = [
        Combinacion("D+L", TipoCombinacion.SERVICIO, N=900.0, Mx=60.0, My=40.0),
        Combinacion("1.2D+1.6L", TipoCombinacion.ULTIMA, N=1350.0, Mx=90.0, My=60.0),
    ]
    rz = calcular_zapata(base, columna, suelo, horm, acero, combos, db=0.016,
                         tronco=tronco)
    z_sup_base = -base.Df + base.h
    z_tope = z_sup_base + tronco.altura
    assert z_tope < 0.0   # el tronco realmente queda enterrado

    fig = esquemas.fig_corte(rz, "x")
    ax = fig.axes[0]
    y0, y1 = ax.get_ylim()
    assert y0 <= 0.0 <= y1   # el NTN (z=0) está dentro de la vista
    # El relleno de suelo (rectángulo color C_SUELO) llega hasta el NTN.
    from matplotlib.colors import to_rgb
    objetivo = to_rgb(esquemas.C_SUELO)
    suelos = [
        p for p in ax.patches
        if isinstance(p, Rectangle)
        and max(abs(a - b) for a, b in zip(p.get_facecolor()[:3], objetivo)) < 1e-3
    ]
    assert suelos
    tope_suelo = max(p.get_y() + p.get_height() for p in suelos)
    assert abs(tope_suelo - 0.0) < 1e-6


def test_memoria_pdf_sin_meta_no_falla(tmp_path):
    rz = _resultado()
    ruta = str(tmp_path / "memoria_sin_meta.pdf")
    memoria_pdf(rz, ruta)
    assert os.path.isfile(ruta)


def test_memoria_pdf_proyecto_combina_varias_fundaciones(tmp_path):
    proyecto = Proyecto(nombre="Obra Demo", cliente="Cliente SA",
                        fundaciones=[Fundacion(nombre="ZP-01"), Fundacion(nombre="ZP-02")])
    resultados = {"ZP-01": _resultado(), "ZP-02": _resultado(excentrica=True)}
    ruta = str(tmp_path / "memoria_proyecto.pdf")
    memoria_pdf_proyecto(proyecto, resultados, ruta)
    assert os.path.isfile(ruta)
    assert os.path.getsize(ruta) > 2000


# ===========================================================================
# Base combinada (N columnas) — mismos smoke tests que arriba.
# ===========================================================================
def _resultado_combinada(n_columnas: int = 2, proximas: bool = False, con_tronco: bool = False):
    paso = 0.7 if proximas else 3.0
    L = paso * n_columnas + 1.6
    base = Base(L=L, B=2.2, h=0.55, Df=1.2, recubrimiento=0.075)
    columnas = [
        Columna(bx=0.4, by=0.4, pos_x=-((n_columnas - 1) / 2.0 - i) * paso)
        for i in range(n_columnas)
    ]
    suelo = Suelo(q_adm=200.0, peso_especifico=18.0, delta=25.0)
    horm, acero = Hormigon(fc=25.0), Acero(fy=420.0)
    serv = [Combinacion("D+L (serv)", TipoCombinacion.SERVICIO, N=500.0) for _ in columnas]
    ult = [Combinacion("1.2D+1.6L", TipoCombinacion.ULTIMA, N=700.0) for _ in columnas]
    combos = [[s, u] for s, u in zip(serv, ult)]
    troncos = None
    if con_tronco:
        troncos = [Tronco(altura=0.6, n_barras_long=8, d_barras_long=0.012,
                          d_estribos=0.006, sep_estribos=0.15, gancho_espera=True)
                  for _ in columnas]
    return calcular_base_combinada(base, columnas, combos, suelo, horm, acero, troncos=troncos)


@pytest.mark.parametrize("n_columnas,proximas", [(2, False), (3, False), (2, True)])
def test_figuras_combinada_se_generan_sin_excepcion(n_columnas, proximas):
    rc = _resultado_combinada(n_columnas, proximas=proximas)
    assert esquemas.fig_planta_combinada(rc) is not None
    assert esquemas.fig_corte_combinada(rc, "x") is not None
    assert esquemas.fig_corte_combinada(rc, "y") is not None
    assert esquemas.fig_3d_combinada(rc) is not None
    assert esquemas.fig_diagramas_combinada(rc) is not None


def test_corte_combinada_mantiene_visual_de_aislada():
    """El corte de la base combinada debe mantener la misma visual que el de
    la zapata aislada (`fig_corte`): relleno de suelo hasta el NTN y armadura
    de flexión dibujada en el corte (barras longitudinales/transversales)."""
    from matplotlib.colors import to_rgb
    from matplotlib.lines import Line2D
    from matplotlib.patches import Circle, Rectangle

    rc = _resultado_combinada(2)
    for eje in ("x", "y"):
        fig = esquemas.fig_corte_combinada(rc, eje)
        ax = fig.axes[0]
        # Relleno de suelo (rectángulo color C_SUELO) hasta el NTN (z=0).
        objetivo = to_rgb(esquemas.C_SUELO)
        suelos = [
            p for p in ax.patches
            if isinstance(p, Rectangle)
            and max(abs(a - b) for a, b in zip(p.get_facecolor()[:3], objetivo)) < 1e-3
        ]
        assert suelos, f"corte {eje}: falta el relleno de suelo"
        assert abs(max(p.get_y() + p.get_height() for p in suelos)) < 1e-6
        # Armadura dibujada en el corte: barras de acero (líneas o círculos C_ARM).
        arm_color = to_rgb(esquemas.C_ARM)
        lineas_arm = [
            ln for ln in ax.lines
            if isinstance(ln, Line2D)
            and max(abs(a - b) for a, b in zip(to_rgb(ln.get_color()), arm_color)) < 1e-3
        ]
        circulos_arm = [
            p for p in ax.patches
            if isinstance(p, Circle)
            and max(abs(a - b) for a, b in zip(p.get_facecolor()[:3], arm_color)) < 1e-3
        ]
        assert lineas_arm or circulos_arm, f"corte {eje}: no se dibujó armadura"


def test_memoria_texto_combinada_incluye_todas_las_columnas():
    rc = _resultado_combinada(3)
    texto = memoria_texto_combinada(rc)
    assert "Columna 1" in texto and "Columna 2" in texto and "Columna 3" in texto


def test_memoria_pdf_combinada_genera_archivo(tmp_path):
    rc = _resultado_combinada(3, con_tronco=True)
    ruta = str(tmp_path / "memoria_combinada.pdf")
    meta = {"proyecto": "Obra Demo", "cliente": "Cliente SA", "fundacion": "BC-01"}
    memoria_pdf_combinada(rc, ruta, meta)
    assert os.path.isfile(ruta)
    assert os.path.getsize(ruta) > 1000


def test_memoria_pdf_combinada_sin_meta_no_falla(tmp_path):
    rc = _resultado_combinada(2)
    ruta = str(tmp_path / "memoria_combinada_sin_meta.pdf")
    memoria_pdf_combinada(rc, ruta)
    assert os.path.isfile(ruta)


def test_el_logo_del_pdf_existe():
    """El PDF toma el isologo de la marca común (`ingro_brand`) y, si falta, sale SIN logo y sin avisar: este test
    evita que una mudanza de carpetas lo pierda en silencio."""
    from ingro_brand.memoria.documento_pdf import _logo
    assert _logo(7.0) is not None
