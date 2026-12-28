"""
Memoria de cálculo de un proyecto: el resumen con el cómputo de acero y una sección por
correa (esquemas, solicitaciones, análisis de cargas y cada verificación paso a paso).

Sale en PDF y en Word con el motor común `ingro_brand.memoria`. El cálculo es el mismo de
la pantalla (`entrada.construir_entrada`) y los dibujos también (`ui_dibujos`).
"""

from __future__ import annotations

import textwrap
from collections.abc import Callable
from datetime import date

from ingro_brand.memoria import Bloque, DatosProyecto, Memoria, exportar_docx, exportar_pdf, figura_a_array
from matplotlib.axes import Axes
from matplotlib.figure import Figure

from .cargas import pasos_de_combinacion, pasos_hipotesis
from .dominio import ResultadoVerificacion, TipoArmado
from .etiquetas import ARMADOS, CONDICIONES_APOYO, TRAMOS
from .main import ReporteCorrea
from .proyecto import NOMBRES_TIPO_CORREA, CorreaProyecto, Proyecto
from .resumen_proyecto import FilaResumen, formato_kg, resumir_proyecto, totales
from .ui_dibujos import (
    dibujar_carga_correa,
    dibujar_diagrama_corte,
    dibujar_diagrama_flecha,
    dibujar_diagrama_momento,
    dibujar_elevacion_correa,
    dibujar_pendiente,
    dibujar_seccion,
)

PRODUCTO = "IngroCZ — CIRSOC 303"
REGLAMENTO = "CIRSOC 303-2009"
SUBTITULO = "Verificación de correas C y Z conformadas en frío"
ALCANCE = (("Responsabilidad", (
    "Este documento es una ayuda de cálculo. La verificación final y la responsabilidad profesional del "
    "diseño quedan a cargo del ingeniero actuante.",)),)


def _dato(*lineas: str) -> Bloque:
    return Bloque("dato", "\n".join(lineas))


def _figura(dibujar: Callable[[Axes], None], leyenda: str = "", alto: float = 2.9) -> Bloque:
    fig = Figure(figsize=(7.4, alto), dpi=150)
    dibujar(fig.add_subplot(1, 1, 1))
    fig.tight_layout()
    return Bloque("figura", leyenda, imagen=figura_a_array(fig, dpi=150))


def _bloques_resumen(filas: list[FilaResumen]) -> list[Bloque]:
    """Primera sección: todas las correas del proyecto (verifica, ratio y cómputo de acero) y los totales."""
    tabla = [("Correa", "Ubicación", "Cant.", "Sección", "Verifica", "Ratio", "Total [kg]")]
    for f in filas:
        verif = "ERROR" if f.verifica is None else ("SÍ" if f.verifica else "NO")
        tabla.append((f.nombre, f.tipo_correa, str(f.cantidad), f.seccion or f.error, verif,
                      "—" if f.verifica is None else f"{f.ratio:.3f}",
                      "—" if f.verifica is None else formato_kg(f.peso_total_kg)))
    t = totales(filas)
    tabla += [("Perfiles", "", "", "", "", "", formato_kg(t["perfiles_kg"])),
              ("Tillas", "", "", "", "", "", formato_kg(t["tillas_kg"])),
              ("TOTAL", "", "", "", "", "", formato_kg(t["total_kg"]))]
    estilos = ("",) * (len(filas) + 1) + ("rubro", "rubro", "destacado")
    return [
        Bloque("titulo", "Resumen del proyecto"),
        Bloque("texto", f"{len(filas)} correa(s) — {date.today().strftime('%d/%m/%Y')}"),
        Bloque("tabla", "", filas=tuple(tabla), estilos=estilos),
        Bloque("nota", "Peso por metro = desarrollo exterior × espesor × 7850 kg/m³; perfil por línea = luces × luz "
                       "+ solapes; tillas del largo de la separación entre correas."),
    ]


def _pares(titulo: str, pares: list[tuple[str, str]]) -> Bloque:
    filas = (("Concepto", "Valor"), *pares)
    return Bloque("tabla", titulo, filas=filas, estilos=("",) * len(filas))


def _portada(bq: list[Bloque], correa: CorreaProyecto, reportes: dict[str, ReporteCorrea]) -> None:
    """Datos de la correa y resultado. Con más de un tramo, el del más exigido."""
    bq.append(Bloque("titulo", f"{correa.nombre} ({NOMBRES_TIPO_CORREA[correa.tipo_correa]})"))
    r = reportes.get("extremo") or reportes["sin_empalme"]
    p, g, armado = r.perfil, r.geo, r.armado
    perfil = [("Tipo", p.tipo),
              ("H / B / B2", f"{p.H * 10:g} / {p.B * 10:g} / {p.B2 * 10:g} mm"),
              ("D / R", f"{p.D * 10:g} / {p.R * 10:g} mm"),
              ("Espesor t", f"{p.t * 10:g} mm" + (" (vanos extremos)" if "intermedio" in reportes else "")),
              ("Acero", f"Fy = {p.acero.Fy:.2f} kN/cm²   Fu = {p.acero.Fu:.2f} kN/cm²")]
    if "intermedio" in reportes:
        perfil.append(("Vanos intermedios", f"t = {reportes['intermedio'].perfil.t * 10:g} mm (el resto, igual)"))
    if "con_empalme" in reportes:
        largo = max(s.longitud for s in g.solapes)
        perfil.append(("Empalme en los apoyos internos", f"{largo:.2f} m, dos perfiles superpuestos"))
    texto_armado = ARMADOS[armado.tipo.value]
    if armado.tipo is TipoArmado.ESPALDA_ESPALDA:
        texto_armado += (f", {armado.separacion_almas * 10:g} mm entre almas" if armado.separacion_almas
                         else ", almas en contacto")
    geo = [("Luz de cálculo", f"{g.separacion_porticos:.2f} m"),
           ("Separación entre correas", f"{g.separacion_correas:.2f} m"),
           ("Condición de apoyo", CONDICIONES_APOYO[g.condicion_apoyo]),
           ("Cantidad de pórticos", str(g.n_apoyos)),
           ("Tillas por luz", f"{g.n_tillas} (longitud no arriostrada {g.longitud_no_arriostrada:.2f} m)"),
           ("Orientación", "Correa lateral (pared): peso en el eje débil" if g.correa_lateral
            else f"Pendiente de {g.pendiente_grados:.1f}°"),
           ("Armado de la sección", texto_armado)]
    bq += [Bloque("seccion", "Perfil y geometría"), _pares("Perfil", perfil), _pares("Geometría", geo)]

    clave, peor = max(reportes.items(), key=lambda par: par[1].ratio_max_global)
    verifica = all(rep.verifica_global for rep in reportes.values())
    filas = [("Verificación gobernante", peor.gobernante.nombre), ("Artículo", peor.gobernante.articulo),
             ("Ratio máximo", f"{peor.ratio_max_global:.3f}")]
    if len(reportes) > 1:
        filas.insert(1, ("Tramo", TRAMOS[clave]))
    bq += [Bloque("seccion", "Resumen de resultados"), _pares("", filas),
           Bloque("ok" if verifica else "nok", "VERIFICA" if verifica else "NO VERIFICA")]
    for aviso in dict.fromkeys(a for rep in reportes.values() for a in rep.advertencias_limites):
        bq.append(Bloque("nota", "\n".join(textwrap.wrap(f"⚠ {aviso}", 95))))


def _esquemas(bq: list[Bloque], r: ReporteCorrea) -> None:
    lateral = r.geo.correa_lateral
    bq.append(Bloque("sub", "Esquemas"))
    bq.append(_figura(lambda ax: dibujar_seccion(ax, r.perfil, r.armado, correa_lateral=lateral),
                      "Sección transversal", alto=3.2))
    bq.append(_figura(lambda ax: dibujar_elevacion_correa(ax, r.geo), "Elevación de la correa"))
    if not lateral and r.geo.pendiente_grados:
        bq.append(_figura(lambda ax: dibujar_pendiente(ax, r.geo), "Pendiente de la cubierta"))


def _diagramas(bq: list[Bloque], reportes: dict[str, ReporteCorrea]) -> None:
    """Diagramas de la correa entera. Con un solo tramo se marcan los valores de cálculo; con varios (que comparten
    la viga) cada uno tiene los suyos, y se marcan los máximos de la curva."""
    r = next(iter(reportes.values()))
    gob = r.envolvente.gobernante_momento or r.envolvente.gobernante_flecha
    if gob is None:
        return
    c, res, n = gob.combinacion, gob.resultado, r.geo.n_luces
    marcar = len(reportes) == 1
    x_pos = r.x_M_pos if marcar and c is r.c_M_pos else None
    x_neg = r.x_M_neg if marcar and c is r.c_M_neg else None
    x_v = r.x_V if marcar and c is r.c_V else None
    bq.append(Bloque("seccion", "Solicitaciones"))
    bq.append(Bloque("texto", f"Combinación gobernante: {c.nombre}"))
    bq.append(_figura(lambda ax: dibujar_carga_correa(ax, r.geo, c.q_fuerte, res.reacciones,
                                                      q_por_luz=c.q_por_luz("fuerte", n)), "Carga (plano fuerte)"))
    bq.append(_figura(lambda ax: dibujar_diagrama_momento(ax, res.x, res.M, x_diseno_pos=x_pos, x_diseno_neg=x_neg),
                      "Momento flector"))
    bq.append(_figura(lambda ax: dibujar_diagrama_corte(ax, res.x, res.V, x_diseno=x_v), "Esfuerzo de corte"))

    bq.append(Bloque("sub", "Deformadas — combinación de servicio que gobierna la flecha"))
    for envolvente, v, plano in ((r.envolvente, r.v_flecha, "fuerte"), (r.envolvente_debil, r.v_flecha_debil, "débil")):
        flecha = envolvente.gobernante_flecha
        if flecha is not None and abs(flecha.flecha_max) > 1e-9:
            bq.append(_figura(lambda ax, f=flecha, v=v, plano=plano: dibujar_diagrama_flecha(
                ax, f.resultado.x, f.resultado.v_diag, plano_label=plano, flecha_admisible=v.capacidad,
                combinacion=f.combinacion.nombre), f"Plano {plano}"))

    debil = r.envolvente_debil.gobernante_momento
    if debil is None or debil.M_max_abs <= 1e-9:
        return
    cd, rd = debil.combinacion, debil.resultado
    bq.append(Bloque("sub", f"Solicitaciones del plano débil — combinación: {cd.nombre}"))
    bq.append(_figura(lambda ax: dibujar_carga_correa(ax, r.geo, cd.q_debil, rd.reacciones, plano_label="débil",
                                                      tillas_como_apoyo=True, q_por_luz=cd.q_por_luz("debil", n)),
                      "Carga (plano débil)"))
    bq.append(_figura(lambda ax: dibujar_diagrama_momento(ax, rd.x, rd.M, plano_label="débil"),
                      "Momento flector (plano débil)"))
    bq.append(_figura(lambda ax: dibujar_diagrama_corte(ax, rd.x, rd.V, plano_label="débil"),
                      "Esfuerzo de corte (plano débil)"))


def _lineas_pasos(pasos: list) -> list[str]:
    lineas: list[str] = []
    for p in pasos:
        lineas.append(f"{p.variable} = {p.valor_texto}")
        descripcion = p.descripcion + (f"  ({p.origen})" if p.origen else "")
        lineas += ["    " + x for x in textwrap.wrap(descripcion, width=88)]
    return lineas


def _analisis_cargas(bq: list[Bloque], r: ReporteCorrea) -> None:
    """Desarrollo numérico completo: cada hipótesis y TODAS las combinaciones, no solo las que gobiernan."""
    bq.append(Bloque("seccion", "Análisis de cargas"))
    for h in r.hipotesis:
        bq.append(Bloque("sub", f"PASO 1 — Hipótesis: {h.tipo.value} — {h.nombre}"))
        bq.append(Bloque("texto", "Conversión de la hipótesis a carga distribuida en ejes locales de la correa."))
        bq.append(_dato(*_lineas_pasos(pasos_hipotesis(h, r.geo))))
    for c in r.combinaciones:
        bq.append(Bloque("sub", f"PASO 2 — Combinación: {c.nombre}"))
        bq.append(Bloque("texto", f"{'Servicio, ASD' if c.es_servicio else 'Última, LRFD'} — resultado: "
                                  f"q_fuerte = {c.q_fuerte:.4f} kN/m, q_débil = {c.q_debil:.4f} kN/m"))
        bq.append(_dato(*_lineas_pasos(pasos_de_combinacion(c))))


def _verificacion(bq: list[Bloque], v: ResultadoVerificacion, tramo: str = "") -> None:
    bq.append(Bloque("seccion", f"{v.nombre} — {tramo}" if tramo else v.nombre))
    bq.append(Bloque("texto", v.articulo))
    if v.formula_tex:
        bq.append(Bloque("ecuacion", v.formula_tex, extra=f"${v.formula_tex}$"))
    if v.pasos:
        bq.append(Bloque("sub", "Términos intermedios"))
        bq.append(_dato(*_lineas_pasos(v.pasos)))
    bq.append(_dato(f"Demanda: {v.demanda_texto}   Capacidad: {v.capacidad_texto}   Ratio: {v.ratio:.3f}"))
    bq.append(Bloque("ok" if v.verifica else "nok", "VERIFICA" if v.verifica else "NO VERIFICA"))
    if v.notas:
        bq.append(Bloque("nota", "\n".join(textwrap.wrap(v.notas, width=95))))


def _generar_correa(bq: list[Bloque], correa: CorreaProyecto, reportes: dict[str, ReporteCorrea]) -> None:
    """Portada, esquemas, diagramas y cargas una sola vez (la viga es la misma) y las verificaciones de cada tramo."""
    _portada(bq, correa, reportes)
    base = reportes.get("extremo") or reportes["sin_empalme"]
    _esquemas(bq, base)
    _diagramas(bq, reportes)
    _analisis_cargas(bq, base)
    for clave, r in reportes.items():
        for v in r.verificaciones_normativas:
            _verificacion(bq, v, TRAMOS[clave].lower() if len(reportes) > 1 else "")


def memoria_proyecto(proyecto: Proyecto) -> tuple[Memoria, list[tuple[str, str]]]:
    """Memoria del proyecto completo y las correas omitidas por error de cálculo (pares nombre, mensaje): una correa
    mal cargada figura en el resumen con su error y no impide el resto."""
    filas = resumir_proyecto(proyecto)
    bloques = _bloques_resumen(filas)
    for correa, fila in zip(proyecto.correas, filas, strict=True):
        if not fila.error:
            _generar_correa(bloques, correa, fila.reportes)
    verifican = sum(1 for f in filas if f.verifica)
    memoria = Memoria(
        titulo=proyecto.nombre_proyecto, subtitulo=SUBTITULO, producto=PRODUCTO, bloques=bloques,
        datos=[("Proyecto", proyecto.nombre_proyecto), ("Correas", str(len(filas))), ("Reglamento", REGLAMENTO)],
        resultados=[("Correas que verifican", f"{verifican} de {len(filas)}"),
                    ("Acero total", f"{formato_kg(totales(filas)['total_kg'])} kg")],
        proyecto=DatosProyecto(obra=proyecto.nombre_proyecto), alcance=ALCANCE,
        palabras_clave=("correas", "perfiles C y Z", REGLAMENTO))
    return memoria, [(f.nombre, f.error) for f in filas if f.error]


def generar_informe_proyecto(proyecto: Proyecto, ruta: str, identificacion: DatosProyecto | None = None,
                             formato: str = "pdf") -> list[tuple[str, str]]:
    """Escribe el informe en `ruta` ('pdf' o 'docx') y devuelve las correas omitidas por error de cálculo."""
    memoria, saltadas = memoria_proyecto(proyecto)
    if identificacion is not None:
        memoria.proyecto = identificacion
    (exportar_docx if formato == "docx" else exportar_pdf)(memoria, ruta)
    return saltadas
