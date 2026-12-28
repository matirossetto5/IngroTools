"""
Resumen y cómputo de materiales de un proyecto.

Por cada correa del proyecto: la sección, si verifica (con el mismo cálculo
del botón Calcular, `entrada.calcular_caso`), el ratio y la verificación que
gobiernan, y el cómputo de acero de una línea de correa y de todas las
líneas iguales (`CorreaProyecto.cantidad`):

  - perfil: n_luces × luz entre pórticos, más el largo de cada solape
    (dos perfiles superpuestos) — con espesor distinto en los vanos
    intermedios, cada vano con su peso; sección armada = dos perfiles;
  - tillas: n_tillas por luz, cada una del largo de la separación entre
    correas (mismo criterio que `estudio_correas`).

Peso por metro con `geometria_seccion.peso_lineal_kg_m` (criterio de la
planilla de la empresa) y tilla de `estudio_correas.ParametrosEstudio`.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Callable

from .dominio import TipoArmado
from .entrada import EntradaCorrea, construir_entrada
from .estudio_correas import ParametrosEstudio
from .geometria_seccion import peso_lineal_kg_m
from .main import ReporteCorrea
from .proyecto import NOMBRES_TIPO_CORREA, CorreaProyecto, Proyecto

logger = logging.getLogger(__name__)

_NOMBRE_ARMADO = {TipoArmado.ESPALDA_ESPALDA: "espalda con espalda", TipoArmado.TUBO: "tubo"}


@dataclass
class FilaResumen:
    nombre: str
    tipo_correa: str             # nombre legible ("Cubierta", ...)
    cantidad: int
    seccion: str = ""
    verifica: bool | None = None  # None = no se pudo calcular (ver `error`)
    ratio: float = 0.0
    gobernante: str = ""
    luz_m: float = 0.0
    n_luces: int = 0
    longitud_linea_m: float = 0.0     # largo de la correa (sin solapes)
    peso_perfil_linea_kg: float = 0.0  # perfiles de UNA línea, solapes incluidos
    n_tillas_linea: int = 0
    peso_tillas_linea_kg: float = 0.0
    error: str = ""
    reportes: dict[str, ReporteCorrea] = field(default_factory=dict, repr=False)   # por tramo, para la memoria

    @property
    def peso_linea_kg(self) -> float:
        return self.peso_perfil_linea_kg + self.peso_tillas_linea_kg

    @property
    def peso_total_kg(self) -> float:
        return self.cantidad * self.peso_linea_kg


def _descripcion_seccion(e: EntradaCorrea, caso: dict) -> str:
    p, perfil = caso["perfil"], e.perfil
    if p["modo"] == "catalogo":
        nombre = p["nombre_catalogo"].strip()
    else:
        nombre = (f"{perfil.tipo} {perfil.H * 10:g}x{perfil.B * 10:g}x{perfil.D * 10:g}"
                  f"x{perfil.t * 10:g} (manual)")
    if e.armado.tipo in _NOMBRE_ARMADO:
        nombre += f" — 2 perfiles {_NOMBRE_ARMADO[e.armado.tipo]}"
    if e.perfil_intermedio is not None:
        nombre += f" — vanos intermedios t={e.perfil_intermedio.t * 10:g} mm"
    return nombre


def resumir_correa(correa: CorreaProyecto, tilla_peso_kg_m: float | None = None) -> FilaResumen:
    """Una fila del resumen (no lanza: un error de cálculo queda en `error`)."""
    if tilla_peso_kg_m is None:
        tilla_peso_kg_m = ParametrosEstudio(stock=[]).tilla_peso_kg_m
    fila = FilaResumen(nombre=correa.nombre, cantidad=correa.cantidad,
                       tipo_correa=NOMBRES_TIPO_CORREA.get(correa.tipo_correa, correa.tipo_correa))
    try:
        entrada = construir_entrada(correa.caso)
        fila.seccion = _descripcion_seccion(entrada, correa.caso)
        fila.reportes = reportes = entrada.calcular()
    except KeyError as exc:
        fila.error = f"Dato faltante en la correa: {exc}"
        return fila
    except (ValueError, ArithmeticError) as exc:
        fila.error = str(exc)
        return fila
    except Exception as exc:  # noqa: BLE001 -- una correa con un error de programa no impide ver las demás
        logger.exception("Error interno calculando la correa «%s»", correa.nombre)
        fila.error = f"Error interno ({type(exc).__name__}): {exc}"
        return fila

    peor = max(reportes.values(), key=lambda r: r.ratio_max_global)
    fila.verifica = all(r.verifica_global for r in reportes.values())
    fila.ratio = peor.ratio_max_global
    fila.gobernante = peor.gobernante.nombre

    geo = entrada.geo
    L, n = geo.separacion_porticos, geo.n_luces
    n_perfiles = 2 if entrada.armado.es_armada else 1
    q_ext = n_perfiles * peso_lineal_kg_m(entrada.perfil)
    q_int = n_perfiles * peso_lineal_kg_m(entrada.perfil_intermedio or entrada.perfil)
    n_ext = min(n, 2)
    fila.luz_m, fila.n_luces = L, n
    fila.longitud_linea_m = n * L
    fila.peso_perfil_linea_kg = (n_ext * q_ext + (n - n_ext) * q_int) * L \
        + sum(s.longitud for s in geo.solapes) * q_ext
    fila.n_tillas_linea = geo.n_tillas * n
    fila.peso_tillas_linea_kg = fila.n_tillas_linea * geo.separacion_correas * tilla_peso_kg_m
    return fila


def resumir_proyecto(proyecto: Proyecto,
                     progreso: Callable[[int, int, str], None] | None = None) -> list[FilaResumen]:
    filas = []
    for i, correa in enumerate(proyecto.correas):
        if progreso:
            progreso(i, len(proyecto.correas), correa.nombre)
        filas.append(resumir_correa(correa))
    if progreso:
        progreso(len(proyecto.correas), len(proyecto.correas), "")
    return filas


COLUMNAS_RESUMEN = [
    ("Correa", 24), ("Ubicación", 14), ("Cant.", 7), ("Sección", 34), ("Verifica", 10),
    ("Ratio máx.", 10), ("Verificación gobernante", 40), ("Luz [m]", 8), ("Luces", 7),
    ("Long. por línea [m]", 12), ("Perfil por línea [kg]", 12), ("Tillas por línea", 10),
    ("Tillas por línea [kg]", 12), ("Total por línea [kg]", 12), ("Total [kg]", 12),
]


def valores_fila(f: FilaResumen) -> list:
    """Valores de `COLUMNAS_RESUMEN` para una fila (interfaz y Excel)."""
    if f.verifica is None:
        return [f.nombre, f.tipo_correa, f.cantidad, f.seccion, "ERROR", None, f.error,
                None, None, None, None, None, None, None, None]
    return [f.nombre, f.tipo_correa, f.cantidad, f.seccion, "SÍ" if f.verifica else "NO",
            round(f.ratio, 3), f.gobernante, f.luz_m, f.n_luces, round(f.longitud_linea_m, 2),
            round(f.peso_perfil_linea_kg, 1), f.n_tillas_linea, round(f.peso_tillas_linea_kg, 1),
            round(f.peso_linea_kg, 1), round(f.peso_total_kg, 1)]


def formato_kg(valor: float) -> str:
    """1234.56 -> '1.234,6' (separador de miles y coma decimal)."""
    return f"{valor:,.1f}".replace(",", "X").replace(".", ",").replace("X", ".")


def totales(filas: list[FilaResumen]) -> dict[str, float]:
    """kg totales de perfiles, de tillas y en total (todas las líneas)."""
    perfil = sum(f.cantidad * f.peso_perfil_linea_kg for f in filas)
    tillas = sum(f.cantidad * f.peso_tillas_linea_kg for f in filas)
    return {"perfiles_kg": perfil, "tillas_kg": tillas, "total_kg": perfil + tillas}


def escribir_resumen_excel(ruta: str, nombre_proyecto: str, filas: list[FilaResumen]) -> None:
    import openpyxl
    from openpyxl.styles import Font, PatternFill, Alignment

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Resumen"
    ws["A1"] = f"Resumen y cómputo de correas — {nombre_proyecto}"
    ws["A1"].font = Font(bold=True, size=13)
    enc_font, enc_fill = Font(bold=True, color="FFFFFF"), PatternFill("solid", fgColor="1F4E78")
    for j, (titulo, ancho) in enumerate(COLUMNAS_RESUMEN, start=1):
        c = ws.cell(row=3, column=j, value=titulo)
        c.font, c.fill = enc_font, enc_fill
        c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        ws.column_dimensions[openpyxl.utils.get_column_letter(j)].width = ancho
    colores = {"SÍ": "1E7B1E", "NO": "B00020", "ERROR": "B00020"}
    for i, f in enumerate(filas, start=4):
        for j, v in enumerate(valores_fila(f), start=1):
            c = ws.cell(row=i, column=j, value=v)
            if j == 5:
                c.font = Font(bold=True, color=colores[v])
    t = totales(filas)
    fila = len(filas) + 5
    for etq, clave in (("Perfiles [kg]", "perfiles_kg"), ("Tillas [kg]", "tillas_kg"),
                       ("TOTAL [kg]", "total_kg")):
        ws.cell(row=fila, column=14, value=etq).font = Font(bold=True)
        ws.cell(row=fila, column=15, value=round(t[clave], 1)).font = Font(bold=True)
        fila += 1
    ws.cell(row=fila + 1, column=1, value=(
        "Peso por metro = desarrollo exterior × espesor × 7850 kg/m³. Perfil por línea = luces × luz "
        "+ largo de los solapes. Tillas: n por luz, del largo de la separación entre correas."
    )).font = Font(italic=True, color="666666", size=9)
    wb.save(ruta)
