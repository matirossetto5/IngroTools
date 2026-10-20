"""
Tests de `ingrocz/io_excel.py` (roadmap punto 6, última pieza).

Valida el roundtrip completo: crear_plantilla -> completar celdas con el
mismo caso numérico de `demo.py` (C 180x100x30x2,5, F-24, luz 6m) ->
leer_entrada -> calcular_correa -> escribir_resultado, y que la hoja
"Resultado" tenga los mismos ratios/verificaciones que produce
`main.calcular_correa()` llamado directo (sin pasar por Excel).
"""

from __future__ import annotations

import openpyxl
import pytest

from ingrocz.dominio import GeometriaPortico, HipotesisDeCarga, TipoAccion, OpcionesCombinacion
from ingrocz.catalogo import CATALOGO_C
from ingrocz.materiales import F_24
from ingrocz.main import ConfigApoyo, ConfiguracionCorrea, calcular_correa
from ingrocz.entrada import config_ltb_gravedad_fija, config_ltb_succion_fija
from ingrocz.unidades import ton_a_kN
from ingrocz import io_excel


PERFIL_CATALOGO = CATALOGO_C[92]   # C 180x100x30x2,5 -- mismo índice que demo.py
PERFIL = PERFIL_CATALOGO.a_perfil_cz(F_24)
GEO = GeometriaPortico(separacion_porticos=6.0, separacion_correas=1.50,
                        n_tillas=1, condicion_apoyo="simple", pendiente_grados=10.0)
HIPOTESIS = [
    HipotesisDeCarga.desde_ton("Peso propio + cubierta", TipoAccion.D, 0.0150),
    HipotesisDeCarga.desde_ton("Sobrecarga de cubierta", TipoAccion.Lr, 0.0400),
    HipotesisDeCarga.desde_ton("Viento succión", TipoAccion.W, -0.0900),
]
OPCIONES = OpcionesCombinacion()
CONFIG = ConfiguracionCorrea(
    ltb_gravedad=config_ltb_gravedad_fija(),
    ltb_succion=config_ltb_succion_fija(),
    apoyo=ConfigApoyo(N_cm=10.0, union_apoyo="sin_unir", caso_carga="un_ala", posicion="interior"),
)


def _llenar_libro_caso_demo(ruta: str) -> None:
    """Genera la plantilla y sobrescribe las celdas con el caso de `demo.py`
    + un ConfigApoyo (para ejercitar también aplastamiento/C.3.5)."""
    io_excel.crear_plantilla(ruta)
    wb = openpyxl.load_workbook(ruta)

    ws = wb["Perfil"]
    for fila in ws.iter_rows(min_col=1, max_col=2):
        if fila[0].value == "modo":
            fila[1].value = "catalogo"
        elif fila[0].value == "nombre_catalogo":
            fila[1].value = PERFIL_CATALOGO.nombre
        elif fila[0].value == "acero":
            fila[1].value = "F-24"

    ws = wb["Geometria"]
    valores = {
        "separacion_porticos_m": GEO.separacion_porticos,
        "separacion_correas_m": GEO.separacion_correas,
        "n_tillas": GEO.n_tillas,
        "condicion_apoyo": GEO.condicion_apoyo,
        "n_luces": GEO.n_luces,
        "pendiente_grados": GEO.pendiente_grados,
    }
    for fila in ws.iter_rows(min_col=1, max_col=2):
        if fila[0].value in valores:
            fila[1].value = valores[fila[0].value]

    ws = wb["Hipotesis"]
    fila_encabezado = next(f[0].row for f in ws.iter_rows(min_col=1, max_col=1) if f[0].value == "Tipo")
    # limpiar filas de ejemplo
    for fila in ws.iter_rows(min_row=fila_encabezado + 1, max_row=fila_encabezado + 5, min_col=1, max_col=4):
        for c in fila:
            c.value = None
    # HIPOTESIS ya fue construida con desde_ton() -> h.valor está en kN; para
    # reconstruir el Ton original (lo que el usuario tipearía) se invierte
    # ton_a_kN, que es lineal (factor constante = ton_a_kN(1.0)).
    factor_ton_a_kN = ton_a_kN(1.0)
    for i, h in enumerate(HIPOTESIS, start=fila_encabezado + 1):
        ws.cell(row=i, column=1, value=h.tipo.value)
        ws.cell(row=i, column=2, value=h.nombre)
        ws.cell(row=i, column=3, value=h.valor / factor_ton_a_kN)
        ws.cell(row=i, column=4, value="no")

    ws = wb["Configuracion"]
    valores_cfg = {
        "apoyo_N_cm": 10.0,
        "apoyo_union_apoyo": "sin_unir",
        "apoyo_caso_carga": "un_ala",
        "apoyo_posicion": "interior",
    }
    for fila in ws.iter_rows(min_col=1, max_col=2):
        if fila[0].value in valores_cfg:
            fila[1].value = valores_cfg[fila[0].value]

    wb.save(ruta)


def test_crear_plantilla_tiene_las_5_hojas(tmp_path):
    ruta = str(tmp_path / "plantilla.xlsx")
    io_excel.crear_plantilla(ruta)
    wb = openpyxl.load_workbook(ruta)
    assert set(wb.sheetnames) == {"Perfil", "Geometria", "Hipotesis", "Opciones", "Configuracion"}


def test_leer_entrada_reproduce_el_caso_de_demo(tmp_path):
    ruta = str(tmp_path / "correa.xlsx")
    _llenar_libro_caso_demo(ruta)

    perfil, geo, hipotesis, opciones, config = io_excel.leer_entrada(ruta)

    assert perfil.tipo == "C"
    assert perfil.H == pytest.approx(PERFIL.H)
    assert perfil.B == pytest.approx(PERFIL.B)
    assert perfil.t == pytest.approx(PERFIL.t)
    assert perfil.acero.Fy == pytest.approx(F_24.Fy)

    assert geo.separacion_porticos == pytest.approx(GEO.separacion_porticos)
    assert geo.n_tillas == GEO.n_tillas
    assert geo.condicion_apoyo == GEO.condicion_apoyo

    assert len(hipotesis) == 3
    assert {h.tipo for h in hipotesis} == {TipoAccion.D, TipoAccion.Lr, TipoAccion.W}
    for h_leida, h_original in zip(hipotesis, HIPOTESIS):
        assert h_leida.valor == pytest.approx(h_original.valor, rel=1e-6)

    assert opciones.f1 == pytest.approx(OPCIONES.f1)

    assert config.ltb_gravedad.metodo == "abulonada"
    assert config.ltb_gravedad.separacion_tornillos_cm == pytest.approx(30.0)
    assert config.apoyo is not None
    assert config.apoyo.N_cm == pytest.approx(10.0)


def test_calcular_desde_excel_da_los_mismos_resultados_que_calcular_correa(tmp_path):
    ruta = str(tmp_path / "correa.xlsx")
    _llenar_libro_caso_demo(ruta)

    reporte_excel = io_excel.calcular_desde_excel(ruta)
    reporte_directo = calcular_correa(PERFIL, GEO, HIPOTESIS, OPCIONES, CONFIG)

    assert reporte_excel.ratio_max_global == pytest.approx(reporte_directo.ratio_max_global, rel=1e-6)
    assert reporte_excel.verifica_global == reporte_directo.verifica_global
    assert reporte_excel.gobernante.nombre == reporte_directo.gobernante.nombre
    assert len(reporte_excel.verificaciones_normativas) == len(reporte_directo.verificaciones_normativas)

    wb = openpyxl.load_workbook(ruta)
    assert "Resultado" in wb.sheetnames
    ws = wb["Resultado"]
    valores_col_a = [c[0].value for c in ws.iter_rows(min_col=1, max_col=1)]
    assert "Ratio máximo" in valores_col_a
    assert "Verifica" in valores_col_a


def test_apoyo_vacio_omite_aplastamiento_e_interaccion(tmp_path):
    ruta = str(tmp_path / "correa_sin_apoyo.xlsx")
    _llenar_libro_caso_demo(ruta)
    wb = openpyxl.load_workbook(ruta)
    ws = wb["Configuracion"]
    for fila in ws.iter_rows(min_col=1, max_col=2):
        if fila[0].value == "apoyo_N_cm":
            fila[1].value = None
    wb.save(ruta)

    _, _, _, _, config = io_excel.leer_entrada(ruta)
    assert config.apoyo is None

    reporte = io_excel.calcular_desde_excel(ruta)
    assert reporte.v_aplastamiento is None
    assert reporte.v_interaccion_aplastamiento is None


def _set(ws, etiqueta, valor):
    for fila in ws.iter_rows(min_col=1, max_col=2):
        if fila[0].value == etiqueta:
            fila[1].value = valor
            return
    ws.append([etiqueta, valor])   # etiqueta de libro viejo (ya no está en la plantilla)


def test_opciones_y_ltb_fijas_ignoran_el_libro(tmp_path):
    ruta = str(tmp_path / "correa_editada.xlsx")
    _llenar_libro_caso_demo(ruta)
    wb = openpyxl.load_workbook(ruta)
    _set(wb["Opciones"], "factor_viento", 1.0)
    _set(wb["Opciones"], "incluir_industrial", "si")
    _set(wb["Configuracion"], "ltb_gravedad_metodo", "general")
    _set(wb["Configuracion"], "ltb_succion_metodo", "factor_R")
    wb.save(ruta)

    _, _, _, opciones, config = io_excel.leer_entrada(ruta)
    assert opciones == OpcionesCombinacion()
    assert config.ltb_gravedad == config_ltb_gravedad_fija()
    assert config.ltb_succion == config_ltb_succion_fija()


def test_z_siempre_continua_con_empalme_20_por_ciento(tmp_path):
    ruta = str(tmp_path / "correa_z.xlsx")
    _llenar_libro_caso_demo(ruta)
    wb = openpyxl.load_workbook(ruta)
    _set(wb["Perfil"], "modo", "manual")
    for etq, v in {"tipo": "Z", "H_mm": 200.0, "B_mm": 75.0, "D_mm": 20.0,
                   "t_mm": 2.0, "R_mm": 3.0}.items():
        _set(wb["Perfil"], etq, v)
    _set(wb["Geometria"], "condicion_apoyo", "simple")
    _set(wb["Geometria"], "n_luces", 3)
    wb.save(ruta)

    perfil, geo, *_ = io_excel.leer_entrada(ruta)
    assert perfil.tipo == "Z"
    assert geo.condicion_apoyo == "continua"
    assert [s.apoyo_id for s in geo.solapes] == [1, 2]
    assert all(s.longitud == pytest.approx(0.2 * geo.separacion_porticos) for s in geo.solapes)


def test_z_con_empalme_verifica_los_dos_tramos(tmp_path):
    from ingrocz.main import ReporteCorreaVerificacionEmpalmes
    ruta = str(tmp_path / "correa_z_calc.xlsx")
    _llenar_libro_caso_demo(ruta)
    wb = openpyxl.load_workbook(ruta)
    _set(wb["Perfil"], "modo", "catalogo")
    from ingrocz.catalogo import CATALOGO_Z
    _set(wb["Perfil"], "nombre_catalogo", CATALOGO_Z[len(CATALOGO_Z) // 2].nombre)
    _set(wb["Geometria"], "n_luces", 3)
    wb.save(ruta)

    reporte = io_excel.calcular_desde_excel(ruta)
    assert isinstance(reporte, ReporteCorreaVerificacionEmpalmes)

    ws = openpyxl.load_workbook(ruta)["Resultado"]
    col_a = [c[0].value for c in ws.iter_rows(min_col=1, max_col=1)]
    assert any(v and str(v).startswith("TRAMO CON EMPALME") for v in col_a)
    assert any(v and str(v).startswith("TRAMO SIN EMPALME") for v in col_a)
    assert col_a.count("Ratio máximo") == 2
