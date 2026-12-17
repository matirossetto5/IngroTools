"""Memoria técnica por el motor común de memorias (`shared/ingro_brand/memoria`).

Convierte `TechnicalReportData` (el mismo dato que alimenta el HTML) a una `Memoria` neutral; el PDF
(A4, membrete, carátula, índice, «Página n de N») y el Word salen del motor común, con el mismo formato que
el resto de las herramientas de la plataforma. El motor no depende de Qt: los gráficos SVG se pasan a imagen
con un `rasterizar(svg) -> ndarray RGBA | None` que inyecta quien llama (la UI usa QtSvg). Sin rasterizador,
los gráficos se omiten y quedan las tablas."""

from __future__ import annotations

import sys
from collections.abc import Callable, Mapping, Sequence
from dataclasses import fields
from datetime import date
from pathlib import Path

from engine.diagrams.charts import (
    MONTH_LABELS,
    bar_chart_svg,
    cashflow_chart_svg,
    heatmap_svg,
    line_chart_svg,
    stacked_bar_svg,
)
from engine.formatting import num
from engine.reports.bom import total_bom_cost
from engine.reports.summaries import CABLE_HEADERS, INSTALLATION_LABELS, PROTECTION_HEADERS
from engine.reports.technical_report import (
    CALC_METHOD_HEADERS,
    CALC_STEP_HEADERS,
    TechnicalReportData,
    calc_method_rows,
    calc_step_rows,
)

if not getattr(sys, "frozen", False):
    _SHARED = Path(__file__).resolve().parents[3] / "shared"
    if _SHARED.is_dir() and str(_SHARED) not in sys.path:
        sys.path.insert(0, str(_SHARED))

from ingro_brand.memoria import Bloque, DatosProyecto, Memoria  # noqa: E402

PRODUCTO = "Ingroma Solar"
SUBTITULO = "Memoria técnica de instalación fotovoltaica"
ALCANCE = (
    ("Alcance", (
        "Predimensionado y estimación de producción con datos climáticos y de catálogo; no reemplaza el "
        "proyecto ejecutivo ni la verificación en obra.",
    )),
    ("Responsabilidad", (
        "El plano eléctrico definitivo, las protecciones y la conexión a la red los firma un profesional "
        "matriculado, con los recorridos reales y la aprobación de la distribuidora.",
    )),
)

Rasterizador = Callable[[str], object]
"""Recibe un SVG y devuelve un arreglo RGBA (alto x ancho x 4) o None si no pudo."""

_MESES = ["Ene", "Feb", "Mar", "Abr", "May", "Jun", "Jul", "Ago", "Sep", "Oct", "Nov", "Dic"]
_CAPEX = {
    "modules": "Módulos", "inverters": "Inversores", "batteries": "Baterías", "structure": "Estructura",
    "electrical_bos": "BOS eléctrico", "installation_labor": "Mano de obra", "engineering": "Ingeniería", "other": "Otros",
}


class _Armador:
    """Acumula bloques numerando los pasos («1. Datos del proyecto»)."""

    def __init__(self, rasterizar: Rasterizador | None) -> None:
        self.bloques: list[Bloque] = []
        self._raster = rasterizar
        self._n = 0

    def seccion(self, titulo: str) -> None:
        self._n += 1
        self.bloques.append(Bloque("seccion", f"{self._n}. {titulo}"))

    def sub(self, titulo: str) -> None:
        self.bloques.append(Bloque("sub", titulo))

    def texto(self, texto: str) -> None:
        self.bloques.append(Bloque("texto", texto))

    def nota(self, texto: str) -> None:
        self.bloques.append(Bloque("nota", texto))

    def nok(self, texto: str) -> None:
        self.bloques.append(Bloque("nok", texto))

    def pares(self, pares: Mapping[str, str], titulo: str = "") -> None:
        if not pares:
            return
        filas = (("Concepto", "Valor"), *((str(k), str(v)) for k, v in pares.items()))
        self.bloques.append(Bloque("tabla", titulo, filas=filas, estilos=("",) * len(filas)))

    def tabla(self, encabezado: Sequence[str], filas: Sequence[Sequence[object]], titulo: str = "",
              destacar_ultima: bool = False) -> None:
        todas = (tuple(str(c) for c in encabezado), *(tuple(str(c) for c in f) for f in filas))
        estilos = [""] * len(todas)
        if destacar_ultima and len(todas) > 1:
            estilos[-1] = "destacado"
        self.bloques.append(Bloque("tabla", titulo, filas=todas, estilos=tuple(estilos)))

    def figura(self, svg: str | None, leyenda: str = "") -> None:
        """Inserta el gráfico como imagen; sin rasterizador (o si falla) no agrega nada."""
        if not svg or self._raster is None:
            return
        try:
            imagen = self._raster(svg)
        except Exception:  # noqa: BLE001 -- un gráfico que no se puede dibujar no debe impedir la memoria
            return
        if imagen is not None:
            self.bloques.append(Bloque("figura", leyenda, imagen=imagen))


# ------------------------------------------------------------------------- secciones
def _datos_proyecto(a: _Armador, d: TechnicalReportData) -> None:
    p = d.project
    a.seccion("Datos del proyecto")
    a.pares({
        "Proyecto": p.name,
        "Cliente": p.client_name or "—",
        "Tipo de instalación": INSTALLATION_LABELS.get(p.installation_type, p.installation_type.value),
        "Sitio": p.site.name,
        "Ubicación": f"{p.site.latitude:.4f}, {p.site.longitude:.4f}",
        "País": p.site.country.value,
        "Fecha de emisión": (d.report_date or date.today()).strftime("%d/%m/%Y"),  # noqa: DTZ011
        "Proyecto creado el": p.created_at.strftime("%d/%m/%Y"),
        "Potencia instalada": f"{num(d.array_kwp, 2)} kWp",
        "Cantidad de paneles": str(d.n_panels),
    })


def _sistema(a: _Armador, d: TechnicalReportData) -> None:
    if d.system_rows:
        a.seccion("Resumen del sistema")
        a.pares(d.system_rows)


def _calculo(a: _Armador, d: TechnicalReportData) -> None:
    if not (d.calc_methods or d.calc_steps):
        return
    a.seccion("Bases y procedimiento de cálculo")
    if d.calc_methods:
        a.tabla(CALC_METHOD_HEADERS, calc_method_rows(d.calc_methods), "Métodos y criterios de cálculo")
    if d.calc_steps:
        a.tabla(CALC_STEP_HEADERS, calc_step_rows(d.calc_steps), "Dimensionamiento paso a paso")


def _diagramas(a: _Armador, d: TechnicalReportData) -> None:
    if not (d.installation_3d_svg or d.panel_layout_svg or d.single_line_diagram_svg):
        return
    a.seccion("Diagramas")
    a.figura(d.installation_3d_svg, "Vista de la instalación")
    a.figura(d.panel_layout_svg, "Plano del arreglo")
    a.figura(d.single_line_diagram_svg, "Diagrama unifilar")


def _fichas(a: _Armador, d: TechnicalReportData) -> None:
    fichas = (("Panel fotovoltaico", d.panel_datasheet), ("Inversor", d.inverter_datasheet),
              ("Batería", d.battery_datasheet), ("Estructura de montaje", d.structure_datasheet))
    if not any(f for _, f in fichas):
        return
    a.seccion("Fichas técnicas")
    for titulo, campos in fichas:
        if campos:
            a.pares(campos, titulo)


def _produccion(a: _Armador, d: TechnicalReportData) -> None:
    s = d.production_summary
    if s is None:
        return
    a.seccion("Producción energética")
    a.pares({
        "Datos climáticos": d.weather_source or "—",
        "Producción anual estimada (año 1)": f"{num(s.total_ac_energy_kwh)} kWh",
        "Producción específica": f"{num(s.specific_yield_kwh_per_kwp)} kWh/kWp",
        "Performance Ratio": f"{num(s.performance_ratio * 100, 1)} %",
        "Factor de capacidad": f"{num(s.capacity_factor * 100, 1)} %",
    })
    if d.weather_warning:
        a.nok(d.weather_warning)
    if d.energy_balance is not None:
        mensual = d.energy_balance.monthly["production"].round(0).tolist()
        a.figura(bar_chart_svg(MONTH_LABELS, [("Producción solar", mensual)], unit="kWh"), "Producción mensual")
    if d.production_heatmap_kwh:
        a.figura(heatmap_svg(d.production_heatmap_kwh, MONTH_LABELS, [f"{h} h" for h in range(24)], unit="kWh/h"),
                 "Producción por mes y hora del día (energía AC de un día típico de cada mes, hora local)")
    if d.loss_rows:
        a.tabla(["Concepto", "Valor", "Efecto"], d.loss_rows, "Pérdidas consideradas")
    if d.sun_path_svg:
        a.figura(d.sun_path_svg, "Recorrido del sol y obstáculos cercanos: donde una curva pasa por detrás de "
                                 "un obstáculo, ese día y a esa hora el sol queda tapado")
    if d.multi_year_production_kwh is not None:
        años = [int(y) for y in d.multi_year_production_kwh.index]
        valores = [float(v) for v in d.multi_year_production_kwh.to_list()]
        a.figura(line_chart_svg([str(y) for y in años], [("Producción anual", valores)], unit="kWh",
                                label_every=max(1, len(años) // 12)), "Producción proyectada")
        a.tabla(["Año", "Producción (kWh)"], [[y, num(v)] for y, v in zip(años, valores, strict=True)],
                "Producción proyectada por año")


def _consumo(a: _Armador, d: TechnicalReportData) -> None:
    b = d.energy_balance
    if b is None:
        return
    a.seccion("Consumo y balance energético")
    pares = {
        "Consumo anual": f"{num(b.consumption_kwh)} kWh",
        "Producción solar anual": f"{num(b.production_kwh)} kWh",
        "Autoconsumo": f"{num(b.self_consumed_kwh)} kWh ({num(b.self_consumption_ratio * 100)} % de lo producido)",
        "Autosuficiencia": f"{num(b.self_sufficiency_ratio * 100)} % del consumo cubierto por el sistema",
        "Excedente exportado": f"{num(b.exported_kwh)} kWh",
        "Energía comprada a la red": f"{num(b.imported_kwh)} kWh",
    }
    if d.consumption_source:
        pares = {"Origen del consumo": d.consumption_source, **pares}
    a.pares(pares)
    a.figura(bar_chart_svg(MONTH_LABELS, [("Consumo", b.monthly["consumption"].round(0).tolist()),
                                          ("Producción solar", b.monthly["production"].round(0).tolist())], unit="kWh"),
             "Consumo y producción por mes")
    a.figura(stacked_bar_svg([("Autoconsumo", b.self_consumed_kwh), ("Excedente", b.exported_kwh)], unit="kWh"),
             "Destino de la energía solar")
    a.figura(stacked_bar_svg([("Cubierto por solar", b.self_consumed_kwh), ("Comprado a la red", b.imported_kwh)],
                             unit="kWh"), "Origen del consumo")
    if d.daily_profile_kw:
        a.figura(line_chart_svg([f"{h} h" for h in range(24)], list(d.daily_profile_kw.items()), unit="kW",
                                label_every=3), "Día típico: promedio anual por hora del día (hora local)")
    a.tabla(["Mes", "Consumo", "Producción", "Autoconsumo", "Exportado", "Comprado"],
            [[_MESES[m - 1], num(r.consumption), num(r.production), num(r.self_consumed), num(r.exported),
              num(r.imported)] for m, r in b.monthly.iterrows()], "Balance mensual (kWh)")
    a.nota("El autoconsumo se estima cruzando la producción horaria simulada con una curva de carga típica "
           "construida a partir del consumo mensual; con una curva medida el resultado puede variar.")


def _economico(a: _Armador, d: TechnicalReportData) -> None:
    r = d.economic_result
    if r is None:
        return
    cur = d.currency_symbol
    a.seccion("Análisis económico-financiero")
    if d.economic_assumptions:
        a.pares(d.economic_assumptions, "Supuestos")
    if d.tariff_rows:
        a.pares(d.tariff_rows, "Tarifa")
    if d.capex is not None and d.capex.total > 0:
        partes = [(_CAPEX.get(f.name, f.name), getattr(d.capex, f.name)) for f in fields(d.capex)
                  if getattr(d.capex, f.name) > 0]
        a.figura(stacked_bar_svg(partes, unit=cur), "Inversión (CAPEX)")
        a.tabla(["Rubro", "Monto", "%"],
                [[n, f"{cur} {num(v)}", f"{num(v / d.capex.total * 100)} %"] for n, v in partes]
                + [["Total", f"{cur} {num(d.capex.total)}", "100 %"]], "Inversión (CAPEX)", destacar_ultima=True)
    no_rec = "No se recupera en el horizonte analizado"
    a.pares({
        "VAN": f"{cur} {num(r.npv)}",
        "TIR": f"{num(r.irr * 100, 1)} %" if r.irr is not None else "No se encontró (revisar flujos)",
        "Payback simple": f"{num(r.simple_payback_years, 1)} años" if r.simple_payback_years is not None else no_rec,
        "Payback descontado": (f"{num(r.discounted_payback_years, 1)} años"
                               if r.discounted_payback_years is not None else no_rec),
        "LCOE": f"{cur} {num(r.lcoe_per_kwh, 2)} / kWh",
    }, "Indicadores")
    años = [int(y) for y in r.cash_flows.index]
    flujos = [float(v) for v in r.cash_flows.to_list()]
    acumulado, acc = [], 0.0
    for v in flujos:
        acc += v
        acumulado.append(acc)
    a.figura(cashflow_chart_svg(años, flujos, acumulado, currency=cur), "Flujo de caja")
    a.tabla(["Año", "Flujo de caja", "Acumulado"],
            [[y, f"{cur} {num(v)}", f"{cur} {num(c)}"] for y, v, c in zip(años, flujos, acumulado, strict=True)],
            "Flujo de caja por año")


def _electrico(a: _Armador, d: TechnicalReportData) -> None:
    if not d.cable_rows:
        return
    a.seccion("Cables y protecciones")
    if d.electrical_inputs:
        a.pares(d.electrical_inputs)
    a.tabla(CABLE_HEADERS, d.cable_rows, "Cables")
    if d.protection_rows:
        a.tabla(PROTECTION_HEADERS, d.protection_rows, "Protecciones")
    for aviso in d.electrical_warnings:
        a.nok(aviso)
    a.nota("Predimensionado según IEC 62548 / IEC 60364-7-712 (AEA 90364-7-712): cable DC a 1,25 × Isc y caída a "
           "Imp; cable AC con Ib ≤ In ≤ Iz (IEC 60364-5-52, método B1). El plano eléctrico definitivo lo firma "
           "un profesional matriculado con los recorridos y la canalización reales.")


def _cumplimiento(a: _Armador, d: TechnicalReportData) -> None:
    a.seccion("Cumplimiento normativo")
    if not d.compliance_issues:
        a.texto("No se detectaron incumplimientos en las reglas evaluadas con los datos de diseño disponibles.")
        return
    a.tabla(["Código", "Severidad", "Detalle"],
            [[i.code, i.severity.upper(), i.message] for i in d.compliance_issues])


def _computo(a: _Armador, d: TechnicalReportData) -> None:
    if not d.bom_items:
        return
    cur = d.currency_symbol
    a.seccion("Cómputo y presupuesto")
    filas = [[i.category, i.description, f"{i.quantity:g}", i.unit, f"{cur} {num(i.unit_cost, 2)}",
              f"{cur} {num(i.total_cost, 2)}"] for i in d.bom_items]
    filas.append(["Total", "", "", "", "", f"{cur} {num(total_bom_cost(d.bom_items), 2)}"])
    a.tabla(["Categoría", "Descripción", "Cantidad", "Unidad", "Costo unitario", "Costo total"], filas,
            destacar_ultima=True)


# ------------------------------------------------------------------------- memoria
def memoria_tecnica(data: TechnicalReportData, rasterizar: Rasterizador | None = None) -> Memoria:
    """`TechnicalReportData` -> `Memoria` del motor común (lista para exportar_pdf / exportar_docx / a_html)."""
    a = _Armador(rasterizar)
    a.bloques.append(Bloque("titulo", f"Memoria técnica — {data.project.name}"))
    for paso in (_datos_proyecto, _sistema, _calculo, _diagramas, _fichas, _produccion, _consumo, _economico, _electrico,
                 _cumplimiento, _computo):
        paso(a, data)
    p, c = data.project, data.company
    contacto = " · ".join(x for x in (c.address, c.phone, c.email, c.website) if x)
    datos = [("Proyecto", p.name), ("Cliente", p.client_name or "—"), ("Sitio", p.site.name),
             ("Potencia instalada", f"{num(data.array_kwp, 2)} kWp"), ("Paneles", str(data.n_panels))]
    resultados = []
    if data.production_summary is not None:
        s = data.production_summary
        resultados = [("Producción anual", f"{num(s.total_ac_energy_kwh)} kWh"),
                      ("Producción específica", f"{num(s.specific_yield_kwh_per_kwp)} kWh/kWp"),
                      ("Performance Ratio", f"{num(s.performance_ratio * 100, 1)} %")]
    return Memoria(
        titulo=f"Memoria técnica — {p.name}", subtitulo=SUBTITULO, producto=PRODUCTO, bloques=a.bloques,
        datos=datos, resultados=resultados,
        proyecto=DatosProyecto(obra=p.name, comitente=p.client_name or "", calculista=c.professional or c.name,
                               ubicacion=p.site.name, revision="0"),
        alcance=ALCANCE, palabras_clave=("energía solar", "fotovoltaica", p.name),
        nota_caratula=" — ".join(x for x in (c.name, contacto) if x))
