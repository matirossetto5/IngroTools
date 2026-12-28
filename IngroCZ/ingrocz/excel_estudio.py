"""
Exporta un estudio de correas (`estudio_correas.ejecutar_estudio`) a Excel,
con el mismo formato que la planilla "Análisis de correas" de la empresa:

  - "Estudio": una fila por caso (ubicación × tipo × separación × luz), con
    la sección adoptada, tillas, pesos por m² y ratio/verificación gobernante.
  - "Resumen": por ubicación, kg/m² de C y de Z (separación × luz) con escala
    de color común (verde = más liviano), en negrita el más liviano de cada
    luz, y la tabla "Opción más liviana por luz".
  - "Perfiles": la lista de stock usada, con sus propiedades.
  - "Parámetros": bases del estudio (cargas de cada correa de referencia,
    tillas, criterios fijos).

Sin fórmulas vivas: todos los valores los calcula la herramienta.
"""

from __future__ import annotations

from datetime import date

import openpyxl
from openpyxl.formatting.rule import ColorScaleRule
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from .entrada import (
    SEPARACION_TORNILLOS_CM, CB_FIJO, FRACCION_EMPALME_Z_POR_LADO, numero_opcional, opciones_combinacion_dict,
)
from .estudio_correas import FilaEstudio, ParametrosEstudio, N_LUCES_Z_POR_DEFECTO
from .verif_flecha import denominador_limite
from .geometria_seccion import propiedades_brutas
from .materiales import F_24

TITULO_FONT = Font(bold=True, size=13)
ENC_FONT = Font(bold=True, color="FFFFFF")
ENC_FILL = PatternFill("solid", fgColor="1F4E78")
NOTA_FONT = Font(italic=True, color="666666", size=9)
NEGRITA = Font(bold=True)
SIN_SOLUCION = "—"


def _encabezado(ws, fila: int, col: int, textos: list[str]) -> None:
    for j, t in enumerate(textos):
        c = ws.cell(row=fila, column=col + j, value=t)
        c.font = ENC_FONT
        c.fill = ENC_FILL
        c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)


# ---------------------------------------------------------------------------
_COLS_ESTUDIO = [
    ("Separación entre pórticos", "[m]", 11), ("Separación entre correas", "[m]", 11),
    ("Ubicación", "", 12), ("Tipo de sección", "[C/Z]", 9), ("Sección adoptada", "", 22),
    ("Peso sección", "[kg/m]", 10), ("Solape", "[m]", 9), ("Tillas", "[und]", 8),
    ("Long. libre entre tillas", "[m]", 11), ("Desarrollo del fleje", "[mm]", 11),
    ("Largo de pieza", "[m]", 10), ("Peso de pieza", "[kg]", 10), ("Área", "[cm²]", 9),
    ("Ix", "[cm⁴]", 10), ("Sx", "[cm³]", 9), ("Iy", "[cm⁴]", 10),
    ("Correas por m²", "[kg/m²]", 10), ("Tillas por m²", "[kg/m²]", 10),
    ("Total por m²", "[kg/m²]", 10), ("Ratio máx.", "[-]", 9),
    ("Verificación gobernante", "", 42), ("Observaciones", "", 40),
]


def _hoja_estudio(wb, filas: list[FilaEstudio]) -> None:
    ws = wb.create_sheet("Estudio")
    _encabezado(ws, 1, 1, [c[0] for c in _COLS_ESTUDIO])
    for j, (_, unidad, ancho) in enumerate(_COLS_ESTUDIO, start=1):
        ws.cell(row=2, column=j, value=unidad).alignment = Alignment(horizontal="center")
        ws.column_dimensions[get_column_letter(j)].width = ancho
    ws.row_dimensions[1].height = 32
    ws.freeze_panes = "A3"
    for i, f in enumerate(filas, start=3):
        base = [f.luz_m, f.separacion_m, f.ubicacion, f.tipo]
        if f.tiene_solucion:
            valores = base + [
                f.perfil.nombre, round(f.peso_kg_m, 4), round(f.solape_m, 3), f.n_tillas,
                round(f.lu_m, 3), f.perfil.desarrollo_mm, round(f.largo_pieza_m, 3),
                round(f.peso_pieza_kg, 3), round(f.area_cm2, 3), round(f.Ix_cm4, 2),
                round(f.Sx_cm3, 3), round(f.Iy_cm4, 2), round(f.correas_kg_m2, 4),
                round(f.tillas_kg_m2, 4), round(f.total_kg_m2, 4), round(f.ratio, 3),
                f.gobernante, f.observaciones,
            ]
        else:
            valores = base + [SIN_SOLUCION] + [None] * 16 + [f.observaciones]
        for j, v in enumerate(valores, start=1):
            ws.cell(row=i, column=j, value=v)
        if f.tiene_solucion:
            ws.cell(row=i, column=19).font = NEGRITA


# ---------------------------------------------------------------------------
def _hoja_resumen(wb, filas: list[FilaEstudio], p: ParametrosEstudio, titulo: str) -> None:
    ws = wb.create_sheet("Resumen", 0)
    ws["A1"] = "Resumen: peso de correas + tillas por m²" + (" (Z con solape)" if "Z" in p.tipos else "")
    ws["A1"].font = TITULO_FONT
    ws["A2"] = ("Valores de la hoja Estudio, columna \"Total por m²\". Escala de color común a C y Z "
                "de cada ubicación (verde = más liviano). En negrita, la opción más liviana de cada luz.")
    ws["A2"].font = NOTA_FONT
    if titulo:
        ws["A3"] = f"Bases: {titulo}."
        ws["A3"].font = NOTA_FONT

    ubicaciones = list(dict.fromkeys(f.ubicacion for f in filas))
    indice = {(f.ubicacion, f.tipo, f.luz_m, f.separacion_m): f for f in filas}
    luces, seps = p.luces_m, p.separaciones_m
    ancho = len(luces) + 1
    fila = 5
    for u in ubicaciones:
        ws.cell(row=fila, column=1, value=u).font = TITULO_FONT
        fila += 1
        rangos = []
        celdas_por_luz: dict[float, list] = {L: [] for L in luces}
        for k, tipo in enumerate(p.tipos):
            col0 = 2 + k * (ancho + 1)
            ws.cell(row=fila, column=col0, value=f"Perfil {tipo} — kg/m²").font = NEGRITA
            _encabezado(ws, fila + 1, col0, ["s \\ L [m]"] + [f"{L:g}" for L in luces])
            for i, s in enumerate(seps):
                r = fila + 2 + i
                ws.cell(row=r, column=col0, value=s).font = NEGRITA
                for j, L in enumerate(luces):
                    f = indice.get((u, tipo, L, s))
                    c = ws.cell(row=r, column=col0 + 1 + j)
                    if f is not None and f.tiene_solucion:
                        c.value = round(f.total_kg_m2, 3)
                        c.number_format = "0.00"
                        celdas_por_luz[L].append((f.total_kg_m2, c))
                    else:
                        c.value = SIN_SOLUCION
                        c.alignment = Alignment(horizontal="center")
            rangos.append(f"{get_column_letter(col0 + 1)}{fila + 2}:"
                          f"{get_column_letter(col0 + len(luces))}{fila + 1 + len(seps)}")
        ws.conditional_formatting.add(" ".join(rangos), ColorScaleRule(
            start_type="min", start_color="63BE7B", mid_type="percentile", mid_value=50,
            mid_color="FFEB84", end_type="max", end_color="F8696B"))
        for L in luces:
            if celdas_por_luz[L]:
                min(celdas_por_luz[L], key=lambda x: x[0])[1].font = NEGRITA
        fila += 3 + len(seps)

        ws.cell(row=fila, column=2, value="Opción más liviana por luz").font = NEGRITA
        fila += 1
        _encabezado(ws, fila, 2, ["Luz [m]", "Tipo", "Separación [m]", "Sección", "Tillas [und]",
                                  "Total [kg/m²]", "Ratio máx."])
        fila += 1
        for L in luces:
            candidatas = [f for f in filas if f.ubicacion == u and f.luz_m == L and f.tiene_solucion]
            ws.cell(row=fila, column=2, value=L)
            if candidatas:
                b = min(candidatas, key=lambda f: f.total_kg_m2)
                for j, v in enumerate([b.tipo, b.separacion_m, b.perfil.nombre, b.n_tillas,
                                       round(b.total_kg_m2, 3), round(b.ratio, 3)], start=3):
                    ws.cell(row=fila, column=j, value=v)
            else:
                ws.cell(row=fila, column=3, value=SIN_SOLUCION)
            fila += 1
        fila += 2

    ws.column_dimensions["A"].width = 12
    for j in range(2, 2 + len(p.tipos) * (ancho + 1)):
        ws.column_dimensions[get_column_letter(j)].width = 11
    ws.column_dimensions["E"].width = 22


# ---------------------------------------------------------------------------
def _hoja_perfiles(wb, p: ParametrosEstudio) -> None:
    ws = wb.create_sheet("Perfiles")
    cols = ["Sección", "Tipo", "h [mm]", "b1 (ala sup.) [mm]", "b2 (ala inf.) [mm]", "c (labio) [mm]",
            "t [mm]", "Desarrollo [mm]", "Peso teórico [kg/m]", "Área [cm²]", "Ix [cm⁴]",
            "Sx [cm³]", "Iy [cm⁴]"]
    _encabezado(ws, 1, 1, cols)
    ws.row_dimensions[1].height = 32
    for i, s in enumerate(sorted(p.stock, key=lambda s: (s.tipo, s.peso_kg_m(p.densidad_kg_m3))), start=2):
        b = propiedades_brutas(s.a_perfil_cz(F_24))
        for j, v in enumerate([s.nombre, s.tipo, s.h, s.b1, s.b2, s.c, s.t, s.desarrollo_mm,
                               round(s.peso_kg_m(p.densidad_kg_m3), 4), round(b.area, 3),
                               round(b.Ix, 2), round(min(b.Sx_sup, b.Sx_inf), 3), round(b.Iy, 2)],
                              start=1):
            ws.cell(row=i, column=j, value=v)
    n = len(p.stock) + 3
    for k, nota in enumerate([
        "Lista de stock del estudio (editable desde IngroCZ). C: h×b×c×t; Z: h×b1×b2×c×t.",
        "Peso teórico = desarrollo exterior × t × densidad.",
        "Propiedades brutas de la herramienta (R interior = t). La verificación usa la sección "
        "efectiva de CIRSOC 303.",
    ]):
        ws.cell(row=n + k, column=1, value=nota).font = NOTA_FONT
    ws.column_dimensions["A"].width = 22
    for j in range(2, len(cols) + 1):
        ws.column_dimensions[get_column_letter(j)].width = 12


# ---------------------------------------------------------------------------
def _hoja_parametros(wb, p: ParametrosEstudio, referencias: list[dict], titulo: str) -> None:
    ws = wb.create_sheet("Parámetros")
    ws["A1"] = "Parámetros del estudio"
    ws["A1"].font = TITULO_FONT
    fila = 3

    def par(etq, valor, unidad="", nota=""):
        nonlocal fila
        ws.cell(row=fila, column=1, value=etq)
        ws.cell(row=fila, column=2, value=valor)
        ws.cell(row=fila, column=3, value=unidad)
        if nota:
            ws.cell(row=fila, column=4, value=nota).font = NOTA_FONT
        fila += 1

    def seccion(texto):
        nonlocal fila
        fila += 1
        ws.cell(row=fila, column=1, value=texto).font = NEGRITA
        fila += 1

    seccion("Bases de cálculo")
    par("Bases", titulo or "—")
    par("Fecha", date.today().isoformat())
    par("Luces estudiadas", ", ".join(f"{L:g}" for L in p.luces_m), "m")
    par("Separaciones estudiadas", ", ".join(f"{s:g}" for s in p.separaciones_m), "m")
    par("Tipos de perfil", ", ".join(p.tipos))

    seccion("Criterios de cálculo (CIRSOC 303 y CIRSOC 101-2025)")
    fw_ref = next((r["caso"].get("opciones", {}).get("factor_viento") for r in referencias
                   if r["caso"].get("opciones", {}).get("factor_viento") is not None), None)
    o = opciones_combinacion_dict(fw_ref)
    par("Combinaciones", f"f1={o['f1']:g}, f2={o['f2']:g}, viento ×{o['factor_viento']:g} "
        f"({'W de nivel último' if o['factor_viento'] <= 1.0 else 'W de servicio'}), "
        f"industriales: {'sí' if o['incluir_industrial'] else 'no'}")
    par("LTB gravedad", f"ala superior abulonada, tornillos cada {SEPARACION_TORNILLOS_CM:g} cm, Cb={CB_FIJO:g}")
    cb_calc = any(r["caso"].get("configuracion", {}).get("ltb_Cb_calculado") for r in referencias)
    par("LTB succión", "método general, Ly = Lt = separación entre tillas, "
        + ("Cb calculado por segmento (en las correas de referencia que lo indican)" if cb_calc
           else f"Cb={CB_FIJO:g}"))
    par("Correas C", "simplemente apoyadas, sin solape")
    par("Correas Z", f"continuas, empalme {FRACCION_EMPALME_Z_POR_LADO:.0%} de la luz a cada lado "
        f"del apoyo ({2 * FRACCION_EMPALME_Z_POR_LADO:.0%} total); largo de pieza = L × "
        f"{1 + 2 * FRACCION_EMPALME_Z_POR_LADO:g}")

    seccion("Tillas")
    par("Perfil de tilla", p.tilla_perfil)
    par("Desarrollo", p.tilla_desarrollo_mm, "mm")
    par("Espesor", p.tilla_espesor_mm, "mm")
    par("Peso por metro", round(p.tilla_peso_kg_m, 4), "kg/m")
    par("Descuento por tramo", p.tilla_descuento_mm, "mm", "Largo de cada tramo = separación entre correas − descuento.")
    par("Cantidad máxima probada", p.max_tillas, "und",
        "Para cada caso se prueba de 0 a este valor y se elige la combinación más liviana.")
    par("Densidad del acero", p.densidad_kg_m3, "kg/m³")

    for ref in referencias:
        caso = ref["caso"]
        g, per = caso["geometria"], caso["perfil"]
        seccion(f"Ubicación: {ref['ubicacion']} — correa de referencia «{ref['nombre']}»")
        acero = per["acero_nombre"] if per.get("acero_modo") == "catalogo" else f"Fy={per['Fy']}, Fu={per['Fu']} kN/cm²"
        par("Acero", acero)
        par("Pendiente", g["pendiente_grados"], "°")
        par("Correa lateral (sin proyección por pendiente)", "sí" if g.get("correa_lateral") else "no")
        n_luces = int(g.get("n_luces", 1))
        par("Pórticos de la correa Z", n_luces + 1 if n_luces >= 2 else N_LUCES_Z_POR_DEFECTO + 1, "",
            "" if n_luces >= 2 else "La correa de referencia es de un tramo: se usa el valor por defecto.")
        conf = caso["configuracion"]
        propio = numero_opcional(conf.get("denominador_flecha", ""), "Límite de flecha")
        par("Flecha admisible", f"L/{denominador_limite(conf['tipo_elemento_flecha'], propio):g}")
        ws.cell(row=fila, column=1, value="Hipótesis de carga").font = NEGRITA
        fila += 1
        _encabezado(ws, fila, 1, ["Nombre", "Tipo", "Valor", "Unidad"])
        fila += 1
        for h in caso["hipotesis"]:
            for j, v in enumerate([h["nombre"], h["tipo"], h["valor_ton"],
                                   "Ton/m" if h["es_valor_lineal"] else "Ton/m²"], start=1):
                ws.cell(row=fila, column=j, value=v)
            fila += 1

    ws.column_dimensions["A"].width = 44
    ws.column_dimensions["B"].width = 60
    ws.column_dimensions["C"].width = 10
    ws.column_dimensions["D"].width = 60


def escribir_estudio(ruta: str, filas: list[FilaEstudio], p: ParametrosEstudio,
                     referencias: list[dict], titulo: str = "") -> None:
    """`referencias`: [{"ubicacion", "nombre" (de la correa), "caso"}, ...].
    `titulo`: bases del estudio (p.ej. el nombre del proyecto predefinido)."""
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    _hoja_estudio(wb, filas)
    _hoja_resumen(wb, filas, p, titulo)
    _hoja_perfiles(wb, p)
    _hoja_parametros(wb, p, referencias, titulo)
    wb.active = 0
    wb.save(ruta)
