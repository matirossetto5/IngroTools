"""
Entrada/salida en Excel — IngroCZ (roadmap punto 6, última pieza).

Sin fórmulas vivas (decisión de Fase 0): el Excel es solo un formulario de
datos (hojas de entrada) y un reporte estático (hoja de resultado) — todo el
cálculo lo hace `main.py::calcular_correa()`, nunca una celda de Excel.

Un solo libro por caso de correa: `crear_plantilla()` genera un .xlsx en
blanco con las hojas de entrada (con etiquetas y valores de ejemplo);
el usuario lo completa a mano; `leer_entrada()` lo parsea a los objetos de
`dominio.py`/`main.py`; `calcular_desde_excel()` corre `calcular_correa()`
(o, con empalme, `calcular_correa_verificacion_empalmes()`) y `escribir_resultado()`
agrega/actualiza la hoja "Resultado" en ESE MISMO libro (no toca las hojas
de entrada).

ESTADO (2026-10-07): vía ALTERNATIVA, no es la interfaz principal. La interfaz
de escritorio (`app.py`) la reemplazó a pedido del usuario y NO usa este módulo;
hoy solo lo ejercitan sus tests (`tests/test_io_excel.py`) y `demo.py`. Se
mantiene funcionando como entrada/salida por lotes. Si se decide retirarlo, se
borra junto con sus tests y la plantilla `IngroCZ_correa_demo.xlsx`.

Hojas de entrada: "Perfil", "Geometria", "Hipotesis", "Opciones",
"Configuracion". Hoja de salida: "Resultado" (resumen + verificaciones
normativas — sin la lista completa de combinaciones, ver decisión de
detalle acordada con el usuario).
"""

from __future__ import annotations

import openpyxl
from openpyxl.worksheet.worksheet import Worksheet
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.utils import get_column_letter

from .dominio import (
    Acero, PerfilCZ, GeometriaPortico, Solape, HipotesisDeCarga, TipoAccion,
    OpcionesCombinacion, ResultadoVerificacion,
)
from .materiales import CATALOGO_ACEROS, acero as acero_por_nombre
from .catalogo import buscar_c, buscar_z
from .main import (
    ConfigApoyo, ConfiguracionCorrea,
    ReporteCorrea, calcular_correa,
    ReporteCorreaVerificacionEmpalmes, calcular_correa_verificacion_empalmes,
)
from .unidades import ton_a_kN
from .entrada import (
    config_ltb_gravedad_fija, config_ltb_succion_fija, solapes_automaticos,
    longitud_empalme_z, FRACCION_EMPALME_Z_POR_LADO, SEPARACION_TORNILLOS_CM, CB_FIJO,
)

TITULO_FILL = PatternFill("solid", fgColor="1F4E78")
TITULO_FONT = Font(bold=True, color="FFFFFF")
ETIQUETA_FONT = Font(bold=True)
NOTA_FONT = Font(italic=True, color="808080", size=9)


# ===========================================================================
#  helpers comunes de lectura/escritura de celdas
# ===========================================================================
def _titulo(ws: Worksheet, texto: str) -> None:
    ws["A1"] = texto
    ws["A1"].font = TITULO_FONT
    ws["A1"].fill = TITULO_FILL
    ws.merge_cells("A1:D1")


def _etiqueta_valor(ws: Worksheet, fila: int, etiqueta: str, valor, nota: str = "") -> int:
    ws.cell(row=fila, column=1, value=etiqueta).font = ETIQUETA_FONT
    ws.cell(row=fila, column=2, value=valor)
    if nota:
        ws.cell(row=fila, column=3, value=nota).font = NOTA_FONT
    return fila + 1


def _leer_valor(ws: Worksheet, etiqueta: str):
    """Busca `etiqueta` en la columna A y devuelve el valor de la columna B
    de esa fila. Búsqueda por texto (no por celda fija) para tolerar filas
    agregadas/movidas a mano por el usuario."""
    for fila in ws.iter_rows(min_col=1, max_col=1):
        celda = fila[0]
        if celda.value is not None and str(celda.value).strip() == etiqueta:
            return ws.cell(row=celda.row, column=2).value
    raise ValueError(f"No se encontró la etiqueta {etiqueta!r} en la hoja {ws.title!r}.")


def _leer_valor_opcional(ws: Worksheet, etiqueta: str):
    v = _leer_valor(ws, etiqueta)
    return None if (v is None or str(v).strip() == "") else v


def _leer_float(ws: Worksheet, etiqueta: str) -> float:
    """Como `_leer_valor` + `float(...)`, pero con contexto (hoja, etiqueta,
    valor recibido) en el error si la celda no se puede convertir a número —
    en vez del `ValueError: could not convert string to float` crudo de
    Python, sin ninguna pista de dónde está el dato mal tipeado."""
    valor = _leer_valor(ws, etiqueta)
    try:
        return float(valor)
    except (TypeError, ValueError) as exc:
        raise ValueError(
            f"Valor inválido para {etiqueta!r} en la hoja {ws.title!r}: "
            f"se esperaba un número y se recibió {valor!r}."
        ) from exc


def _bool_desde_celda(v) -> bool:
    if isinstance(v, bool):
        return v
    return str(v).strip().lower() in ("si", "sí", "true", "1", "x")


# ===========================================================================
#  HOJA "Perfil"
# ===========================================================================
def _escribir_hoja_perfil(wb: openpyxl.Workbook) -> None:
    ws = wb.create_sheet("Perfil")
    _titulo(ws, "PERFIL C/Z")
    f = 3
    f = _etiqueta_valor(ws, f, "modo", "catalogo", "'catalogo' o 'manual'")
    f = _etiqueta_valor(ws, f, "nombre_catalogo", "C 180x100x30x2.5",
                         "usado solo si modo='catalogo' (ver catalogo.py, nombres 'C ...' o 'Z ...')")
    f += 1
    ws.cell(row=f, column=1, value="Dimensiones manuales (usadas solo si modo='manual')").font = ETIQUETA_FONT
    f += 1
    f = _etiqueta_valor(ws, f, "tipo", "C", "'C' o 'Z'")
    f = _etiqueta_valor(ws, f, "H_mm", 180.0, "altura total del alma, exterior")
    f = _etiqueta_valor(ws, f, "B_mm", 100.0, "ancho ala superior, exterior")
    f = _etiqueta_valor(ws, f, "B2_mm", "", "ancho ala inferior (dejar vacío si = B — perfil simétrico)")
    f = _etiqueta_valor(ws, f, "D_mm", 30.0, "longitud del labio, exterior")
    f = _etiqueta_valor(ws, f, "t_mm", 2.5, "espesor de diseño")
    f = _etiqueta_valor(ws, f, "R_mm", 2.5, "radio interior de doblado")
    f += 1
    f = _etiqueta_valor(ws, f, "acero", "F-24", f"catálogo: {', '.join(sorted(CATALOGO_ACEROS))}")


def _leer_perfil(ws: Worksheet) -> PerfilCZ:
    ac = acero_por_nombre(str(_leer_valor(ws, "acero")).strip())
    modo = str(_leer_valor(ws, "modo")).strip().lower()
    if modo == "catalogo":
        nombre = str(_leer_valor(ws, "nombre_catalogo")).strip()
        if nombre.upper().startswith("C"):
            return buscar_c(nombre).a_perfil_cz(ac)
        elif nombre.upper().startswith("Z"):
            return buscar_z(nombre).a_perfil_cz(ac)
        raise ValueError(f"nombre_catalogo {nombre!r} no empieza con 'C' ni 'Z'.")
    elif modo == "manual":
        B2_mm = _leer_valor_opcional(ws, "B2_mm")
        return PerfilCZ(
            tipo=str(_leer_valor(ws, "tipo")).strip(),
            H=_leer_float(ws, "H_mm") / 10.0,
            B=_leer_float(ws, "B_mm") / 10.0,
            B2=(float(B2_mm) / 10.0 if B2_mm is not None else None),
            D=_leer_float(ws, "D_mm") / 10.0,
            t=_leer_float(ws, "t_mm") / 10.0,
            R=_leer_float(ws, "R_mm") / 10.0,
            acero=ac,
        )
    raise ValueError(f"Perfil.modo debe ser 'catalogo' o 'manual', se leyó {modo!r}.")


# ===========================================================================
#  HOJA "Geometria"
# ===========================================================================
def _escribir_hoja_geometria(wb: openpyxl.Workbook) -> None:
    ws = wb.create_sheet("Geometria")
    _titulo(ws, "GEOMETRÍA DEL SISTEMA")
    f = 3
    f = _etiqueta_valor(ws, f, "separacion_porticos_m", 6.0, "luz de cálculo de la correa, entre pórticos")
    f = _etiqueta_valor(ws, f, "separacion_correas_m", 1.5, "ancho tributario")
    f = _etiqueta_valor(ws, f, "n_tillas", 0, "cantidad de tillas (arriostramientos laterales)")
    f = _etiqueta_valor(ws, f, "condicion_apoyo", "simple", "'simple' o 'continua'")
    f = _etiqueta_valor(ws, f, "n_luces", 1, "1 si simple; >=2 si continua")
    f = _etiqueta_valor(ws, f, "pendiente_grados", 10.0, "pendiente del techo")
    ws.cell(row=f, column=1,
            value="Correas Z: SIEMPRE continuas (n_luces >= 2), con empalme automático en cada apoyo "
                  f"interno = {FRACCION_EMPALME_Z_POR_LADO:.0%} de la luz a cada lado "
                  f"({2 * FRACCION_EMPALME_Z_POR_LADO:.0%} total) — para Z se ignoran "
                  "condicion_apoyo y la tabla de solapes.").font = NOTA_FONT
    f += 2
    ws.cell(row=f, column=1, value="Solapes (solo C continua — dejar la tabla vacía si no aplica)").font = ETIQUETA_FONT
    f += 1
    ws.cell(row=f, column=1, value="apoyo_id").font = ETIQUETA_FONT
    ws.cell(row=f, column=2, value="longitud_m").font = ETIQUETA_FONT
    _fila_solapes_inicio = f + 1


def _leer_geometria(ws: Worksheet, es_z: bool = False) -> GeometriaPortico:
    """`es_z`: correas Z — SIEMPRE continuas, con empalme fijo en cada apoyo
    interno (mismo criterio que `entrada.geometria_efectiva` en la
    interfaz); se ignoran `condicion_apoyo` y la tabla de solapes."""
    solapes: list[Solape] = []
    encontrado_encabezado = False
    for fila in ws.iter_rows(min_col=1, max_col=2):
        a, b = fila[0].value, fila[1].value
        if not encontrado_encabezado:
            if a == "apoyo_id":
                encontrado_encabezado = True
            continue
        if a is None or str(a).strip() == "":
            continue
        solapes.append(Solape(apoyo_id=int(a), longitud=float(b)))

    separacion_porticos = _leer_float(ws, "separacion_porticos_m")
    n_luces = int(_leer_valor(ws, "n_luces"))
    condicion_apoyo = str(_leer_valor(ws, "condicion_apoyo")).strip()
    if es_z:
        if n_luces < 2:
            raise ValueError("Correas Z: siempre continuas — n_luces debe ser >= 2 (hoja 'Geometria').")
        condicion_apoyo = "continua"
        solapes = solapes_automaticos(n_luces, longitud_empalme_z(separacion_porticos))

    return GeometriaPortico(
        separacion_porticos=separacion_porticos,
        separacion_correas=_leer_float(ws, "separacion_correas_m"),
        n_tillas=int(_leer_valor(ws, "n_tillas")),
        condicion_apoyo=condicion_apoyo,
        n_luces=n_luces,
        pendiente_grados=_leer_float(ws, "pendiente_grados"),
        solapes=solapes,
    )


# ===========================================================================
#  HOJA "Hipotesis"
# ===========================================================================
_HIP_ENCABEZADOS = ["Tipo", "Nombre", "Valor_Ton", "es_valor_lineal"]


def _escribir_hoja_hipotesis(wb: openpyxl.Workbook) -> None:
    ws = wb.create_sheet("Hipotesis")
    _titulo(ws, "HIPÓTESIS DE CARGA (idéntico a Ingroma Fundar)")
    ws.cell(row=2, column=1,
            value="Tipo: D/L/Lr/W/E/S/R/H/F/T. Valor_Ton en Ton/m² (o Ton/m si es_valor_lineal=si). "
                  "Signo: + hacia la cubierta, - succión/levantamiento.").font = NOTA_FONT
    ws.merge_cells("A2:D2")
    f = 4
    for j, enc in enumerate(_HIP_ENCABEZADOS, start=1):
        ws.cell(row=f, column=j, value=enc).font = ETIQUETA_FONT
    ejemplos = [
        ("D", "Peso propio", 0.010, "no"),
        ("Lr", "Sobrecarga cubierta", 0.025, "no"),
        ("W", "Viento succión", -0.045, "no"),
    ]
    for i, (t, n, v, lin) in enumerate(ejemplos, start=f + 1):
        ws.cell(row=i, column=1, value=t)
        ws.cell(row=i, column=2, value=n)
        ws.cell(row=i, column=3, value=v)
        ws.cell(row=i, column=4, value=lin)


def _leer_hipotesis(ws: Worksheet) -> list[HipotesisDeCarga]:
    fila_encabezado = None
    for fila in ws.iter_rows(min_col=1, max_col=4):
        if fila[0].value == "Tipo":
            fila_encabezado = fila[0].row
            break
    if fila_encabezado is None:
        raise ValueError("No se encontró el encabezado 'Tipo' en la hoja 'Hipotesis'.")

    hipotesis: list[HipotesisDeCarga] = []
    for fila in ws.iter_rows(min_row=fila_encabezado + 1, min_col=1, max_col=4):
        tipo_v, nombre_v, valor_v, lineal_v = (c.value for c in fila)
        if tipo_v is None or str(tipo_v).strip() == "":
            continue
        hipotesis.append(HipotesisDeCarga.desde_ton(
            nombre=str(nombre_v).strip(),
            tipo=TipoAccion(str(tipo_v).strip()),
            valor_ton=float(valor_v),
            es_valor_lineal=_bool_desde_celda(lineal_v),
        ))
    return hipotesis


# ===========================================================================
#  HOJA "Opciones"
# ===========================================================================
def _escribir_hoja_opciones(wb: openpyxl.Workbook) -> None:
    ws = wb.create_sheet("Opciones")
    _titulo(ws, "OPCIONES DE COMBINACIÓN (CIRSOC 101) — FIJAS, solo informativo")
    ws.cell(row=2, column=1, value="Estos valores NO se leen: el cálculo usa siempre los de "
                                   "CIRSOC 101 (W se ingresa en ASD).").font = NOTA_FONT
    f = 3
    d = OpcionesCombinacion()
    f = _etiqueta_valor(ws, f, "f1", d.f1, "factor de sobrecarga en combinaciones con W/E")
    f = _etiqueta_valor(ws, f, "f2", d.f2, "factor de sobrecarga de cubierta en combinaciones con W/E")
    f = _etiqueta_valor(ws, f, "factor_viento", d.factor_viento, "factor ASD->LRFD de W")
    f = _etiqueta_valor(ws, f, "incluir_industrial", "no" if not d.incluir_industrial else "si")


# ===========================================================================
#  HOJA "Configuracion"
# ===========================================================================
def _escribir_hoja_configuracion(wb: openpyxl.Workbook) -> None:
    ws = wb.create_sheet("Configuracion")
    _titulo(ws, "CONFIGURACIÓN — detalle constructivo (decisión del proyectista)")
    f = 3
    ws.cell(row=f, column=1, value="LTB (fijo, no se lee de esta hoja):").font = ETIQUETA_FONT
    f += 1
    ws.cell(row=f, column=1, value="Gravedad: ala superior abulonada (C.3.1.4), tornillos cada "
                                   f"{SEPARACION_TORNILLOS_CM:g} cm, Cb = {CB_FIJO:g}.").font = NOTA_FONT
    f += 1
    ws.cell(row=f, column=1, value="Succión: método general (C.3.1.2.1), Ly = Lt = separación "
                                   f"entre tillas, Cb = {CB_FIJO:g}.").font = NOTA_FONT
    f += 2
    f = _etiqueta_valor(ws, f, "tipo_elemento_flecha", "cubierta", "'cubierta' (L/150) o 'entrepiso' (L/300)")
    f += 1
    ws.cell(row=f, column=1, value="Apoyo — aplastamiento C.3.4.1 / interacción C.3.5 "
                                    "(dejar N_cm vacío para omitir estas 2 verificaciones)").font = ETIQUETA_FONT
    f += 1
    f = _etiqueta_valor(ws, f, "apoyo_N_cm", 10.0, "longitud real de apoyo")
    f = _etiqueta_valor(ws, f, "apoyo_union_apoyo", "sin_unir", "'unida' o 'sin_unir'")
    f = _etiqueta_valor(ws, f, "apoyo_caso_carga", "un_ala", "'un_ala' o 'dos_alas'")
    f = _etiqueta_valor(ws, f, "apoyo_posicion", "interior", "'extrema' o 'interior'")
    f = _etiqueta_valor(ws, f, "apoyo_theta_grados", 90.0, "ángulo alma-apoyo")
    f += 1
    f = _etiqueta_valor(ws, f, "EI_solape_kNm2", "", "opcional; vacío = usa el EI normal en todo el tramo")


def _leer_configuracion(ws: Worksheet) -> ConfiguracionCorrea:
    def _f(etq):
        v = _leer_valor_opcional(ws, etq)
        return float(v) if v is not None else None

    # LTB fijo (ver "Parámetros FIJOS" en `entrada.py`): las filas `ltb_*`
    # de libros viejos se ignoran.
    ltb_g = config_ltb_gravedad_fija()
    ltb_s = config_ltb_succion_fija()

    apoyo = None
    N_cm = _f("apoyo_N_cm")
    if N_cm is not None:
        apoyo = ConfigApoyo(
            N_cm=N_cm,
            union_apoyo=str(_leer_valor(ws, "apoyo_union_apoyo")).strip(),
            caso_carga=str(_leer_valor(ws, "apoyo_caso_carga")).strip(),
            posicion=str(_leer_valor(ws, "apoyo_posicion")).strip(),
            theta_grados=_leer_float(ws, "apoyo_theta_grados"),
        )

    return ConfiguracionCorrea(
        ltb_gravedad=ltb_g,
        ltb_succion=ltb_s,
        tipo_elemento_flecha=str(_leer_valor(ws, "tipo_elemento_flecha")).strip(),
        apoyo=apoyo,
        EI_solape=_f("EI_solape_kNm2"),
    )


# ===========================================================================
#  PLANTILLA (entrada en blanco, con valores de ejemplo)
# ===========================================================================
def crear_plantilla(ruta: str) -> None:
    """Genera un .xlsx nuevo con las 5 hojas de entrada, con etiquetas y
    valores de ejemplo para que el usuario los reemplace por su caso."""
    wb = openpyxl.Workbook()
    wb.remove(wb.active)   # la hoja "Sheet" default
    _escribir_hoja_perfil(wb)
    _escribir_hoja_geometria(wb)
    _escribir_hoja_hipotesis(wb)
    _escribir_hoja_opciones(wb)
    _escribir_hoja_configuracion(wb)
    for nombre in wb.sheetnames:
        ws = wb[nombre]
        ws.column_dimensions["A"].width = 40
        ws.column_dimensions["B"].width = 18
        ws.column_dimensions["C"].width = 55
        ws.column_dimensions["D"].width = 18
    wb.save(ruta)


# ===========================================================================
#  LECTURA COMPLETA DE ENTRADA
# ===========================================================================
def leer_entrada(ruta: str):
    """Lee las 5 hojas de entrada de `ruta` y devuelve
    (perfil, geo, hipotesis, opciones, config) — listos para
    `main.calcular_correa()`."""
    wb = openpyxl.load_workbook(ruta, data_only=True)
    perfil = _leer_perfil(wb["Perfil"])
    geo = _leer_geometria(wb["Geometria"], es_z=(perfil.tipo == "Z"))
    hipotesis = _leer_hipotesis(wb["Hipotesis"])
    opciones = OpcionesCombinacion()   # fijas (CIRSOC 101), la hoja "Opciones" es informativa
    config = _leer_configuracion(wb["Configuracion"])
    return perfil, geo, hipotesis, opciones, config


# ===========================================================================
#  ESCRITURA DE RESULTADO (hoja "Resultado" en el mismo libro)
# ===========================================================================
_ENCABEZADOS_VERIF = ["Nombre", "Artículo", "Plano", "Demanda", "Capacidad", "Ratio", "Verifica", "Notas"]


def _escribir_tabla_verificaciones(ws: Worksheet, fila: int, verifs: list[ResultadoVerificacion]) -> int:
    for j, enc in enumerate(_ENCABEZADOS_VERIF, start=1):
        ws.cell(row=fila, column=j, value=enc).font = ETIQUETA_FONT
    fila += 1
    for v in verifs:
        ws.cell(row=fila, column=1, value=v.nombre)
        ws.cell(row=fila, column=2, value=v.articulo)
        ws.cell(row=fila, column=3, value=v.plano)
        ws.cell(row=fila, column=4, value=round(v.demanda, 4))
        ws.cell(row=fila, column=5, value=round(v.capacidad, 4))
        ws.cell(row=fila, column=6, value=round(v.ratio, 4))
        celda_ok = ws.cell(row=fila, column=7, value="OK" if v.verifica else "NO VERIFICA")
        celda_ok.font = Font(bold=True, color="1E7B1E" if v.verifica else "B00020")
        ws.cell(row=fila, column=8, value=v.notas)
        fila += 1
    return fila


def _escribir_bloque_reporte(ws: Worksheet, f: int, reporte: ReporteCorrea, titulo: str) -> int:
    """Resumen + tabla de verificaciones normativas de UN `ReporteCorrea`,
    a partir de la fila `f`. Devuelve la siguiente fila libre."""
    ws.cell(row=f, column=1, value=titulo).font = ETIQUETA_FONT
    f += 1
    f = _etiqueta_valor(ws, f, "Perfil", f"{reporte.perfil.tipo} — acero Fy={reporte.perfil.acero.Fy} kN/cm²")
    f = _etiqueta_valor(ws, f, "Verificación gobernante", reporte.gobernante.nombre)
    f = _etiqueta_valor(ws, f, "Artículo gobernante", reporte.gobernante.articulo)
    f = _etiqueta_valor(ws, f, "Ratio máximo", round(reporte.ratio_max_global, 4))
    celda = ws.cell(row=f - 1, column=2)
    celda.font = Font(bold=True, color="1E7B1E" if reporte.verifica_global else "B00020")
    f = _etiqueta_valor(ws, f, "Verifica", "SI" if reporte.verifica_global else "NO")
    ws.cell(row=f - 1, column=2).font = Font(bold=True, color="1E7B1E" if reporte.verifica_global else "B00020")

    f += 2
    ws.cell(row=f, column=1, value="VERIFICACIONES NORMATIVAS (CIRSOC 303, vinculantes)").font = ETIQUETA_FONT
    f += 1
    return _escribir_tabla_verificaciones(ws, f, reporte.verificaciones_normativas)


def _escribir_hoja_resultado(
    wb: openpyxl.Workbook, reporte: ReporteCorrea | ReporteCorreaVerificacionEmpalmes,
) -> None:
    if "Resultado" in wb.sheetnames:
        del wb["Resultado"]
    ws = wb.create_sheet("Resultado")
    _titulo(ws, "RESULTADO — IngroCZ (CIRSOC 303-2009)")

    f = 3
    if isinstance(reporte, ReporteCorreaVerificacionEmpalmes):
        # Correa con empalme: se verifican SIEMPRE los dos tramos (mismo
        # criterio que la interfaz, ver `entrada.construir_entrada`).
        ok = reporte.verifica_global
        f = _etiqueta_valor(ws, f, "Verifica (ambos tramos)", "SI" if ok else "NO")
        ws.cell(row=f - 1, column=2).font = Font(bold=True, color="1E7B1E" if ok else "B00020")
        f += 1
        f = _escribir_bloque_reporte(
            ws, f, reporte.con_empalme, "TRAMO CON EMPALME (zona de solape, perfil a doble espesor)")
        f += 2
        _escribir_bloque_reporte(ws, f, reporte.sin_empalme, "TRAMO SIN EMPALME (perfil simple)")
    else:
        _escribir_bloque_reporte(ws, f, reporte, "RESUMEN")

    for col, w in zip("ABCDEFGH", (45, 20, 10, 12, 12, 10, 12, 45)):
        ws.column_dimensions[col].width = w


def escribir_resultado(ruta: str, reporte: ReporteCorrea | ReporteCorreaVerificacionEmpalmes) -> None:
    """Agrega/reemplaza la hoja "Resultado" en el libro `ruta` (que ya debe
    tener las hojas de entrada) sin tocar las demás hojas."""
    wb = openpyxl.load_workbook(ruta)
    _escribir_hoja_resultado(wb, reporte)
    wb.save(ruta)


def calcular_desde_excel(ruta: str) -> ReporteCorrea | ReporteCorreaVerificacionEmpalmes:
    """Lee la entrada de `ruta`, calcula y escribe el resultado de vuelta en
    el mismo libro. Con solapes (siempre en correas Z) verifica los DOS
    tramos — con y sin empalme, `calcular_correa_verificacion_empalmes` —
    igual que la interfaz; si no, `calcular_correa()`."""
    perfil, geo, hipotesis, opciones, config = leer_entrada(ruta)
    if geo.solapes:
        reporte = calcular_correa_verificacion_empalmes(perfil, geo, hipotesis, opciones, config)
    else:
        reporte = calcular_correa(perfil, geo, hipotesis, opciones, config)
    escribir_resultado(ruta, reporte)
    return reporte
