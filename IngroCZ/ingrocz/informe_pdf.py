"""
Generación del informe de cálculo en PDF — un documento por Proyecto, con
una sección por correa (portada + esquemas + diagramas + memoria de
cálculo detallada de cada verificación).

Funciones PURAS, sin Tkinter: van de `Proyecto` (`proyecto.py`) directo al
PDF, reutilizando exactamente el mismo camino headless que usa
`EditorCorreaFrame._calcular` (`entrada.construir_entrada` + `main.calcular_correa`)
y las mismas funciones de dibujo de `ui_dibujos.py` que usa la UI — nada se
recalcula ni se redibuja distinto, el PDF muestra lo mismo que ve el
usuario en pantalla. Antes importaba `_construir_entrada` desde `app.py`
(arrastraba Tkinter + matplotlib TkAgg solo para traducir un dict); ahora
importa esa lógica pura desde `entrada.py`.

Usa `matplotlib.backends.backend_pdf.PdfPages` (matplotlib ya es
dependencia del proyecto desde el Bloque 2 — cero dependencias nuevas).
"""

from __future__ import annotations

import logging
import textwrap
from datetime import date

from matplotlib.axes import Axes
from matplotlib.backends.backend_pdf import PdfPages
from matplotlib.figure import Figure

from .entrada import construir_entrada as _construir_entrada, validar_entrada
from .cargas import pasos_hipotesis, pasos_de_combinacion
from .dominio import PerfilCZ, TipoArmado, TipoCombinacion
from .main import (
    calcular_correa, calcular_correa_dos_secciones, calcular_correa_verificacion_empalmes,
    ReporteCorrea,
)
from .proyecto import Proyecto, CorreaProyecto, NOMBRES_TIPO_CORREA
from .resumen_proyecto import resumir_proyecto, totales, formato_kg
from .ui_dibujos import (
    dibujar_seccion, dibujar_seccion_espalda_espalda, dibujar_seccion_tubo,
    dibujar_elevacion_correa, dibujar_pendiente,
    dibujar_carga_correa, dibujar_diagrama_momento, dibujar_diagrama_corte,
    dibujar_diagrama_flecha,
)

_VERDE = "#1E7B1E"
_ROJO = "#B00020"
_NARANJA = "#B06000"
_A4 = (8.27, 11.69)


def _pagina_texto() -> tuple[Figure, Axes]:
    fig = Figure(figsize=_A4, dpi=150)
    ax = fig.add_axes((0.08, 0.06, 0.84, 0.88))
    ax.axis("off")
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    return fig, ax


def _pagina_resumen(pdf: PdfPages, proyecto: Proyecto) -> None:
    """Primera página: todas las correas del proyecto (verifica, ratio y
    cómputo de acero, ver `resumen_proyecto.py`) y los totales."""
    filas = resumir_proyecto(proyecto)
    fig, ax = _pagina_texto()
    ax.text(0.5, 0.99, f"Resumen del proyecto — {proyecto.nombre_proyecto}", fontsize=14,
            weight="bold", ha="center", va="top")
    ax.text(0.5, 0.955, f"{len(filas)} correa(s) — {date.today().strftime('%d/%m/%Y')}",
            fontsize=9, color="#666", ha="center", va="top")
    cols = [(0.0, "Correa"), (0.25, "Ubicación"), (0.38, "Cant."), (0.45, "Sección"),
            (0.77, "Verifica"), (0.87, "Ratio"), (1.0, "Total [kg]")]
    y = 0.90
    for x, t in cols:
        ax.text(x, y, t, fontsize=8.5, weight="bold", ha="right" if x == 1.0 else "left", va="top")
    y -= 0.03
    for f in filas:
        if y < 0.12:
            pdf.savefig(fig)
            fig, ax = _pagina_texto()
            y = 0.97
        verif = "ERROR" if f.verifica is None else ("SÍ" if f.verifica else "NO")
        color = _VERDE if f.verifica else _ROJO
        valores = [f.nombre[:28], f.tipo_correa, str(f.cantidad), (f.seccion or f.error)[:44], verif,
                   "—" if f.verifica is None else f"{f.ratio:.3f}",
                   "—" if f.verifica is None else formato_kg(f.peso_total_kg)]
        for (x, _), v in zip(cols, valores):
            ax.text(x, y, v, fontsize=8, ha="right" if x == 1.0 else "left", va="top",
                    color=color if v == verif else "black", weight="bold" if v == verif else "normal")
        y -= 0.025
    t = totales(filas)
    y -= 0.02
    for etq, clave in (("Perfiles", "perfiles_kg"), ("Tillas", "tillas_kg"), ("TOTAL", "total_kg")):
        ax.text(0.70, y, etq, fontsize=9, weight="bold", va="top")
        ax.text(1.0, y, f"{formato_kg(t[clave])} kg", fontsize=9, weight="bold", ha="right", va="top")
        y -= 0.025
    ax.text(0.0, 0.02, "Peso por metro = desarrollo exterior × espesor × 7850 kg/m³; perfil por línea = "
            "luces × luz + solapes; tillas del largo de la separación entre correas.",
            fontsize=7, color="#666", va="bottom")
    pdf.savefig(fig)


def _pagina_portada(pdf: PdfPages, proyecto: Proyecto, correa: CorreaProyecto, r: ReporteCorrea,
                     perfil_intermedio: PerfilCZ | None = None,
                     perfil_empalme: PerfilCZ | None = None,
                     resumen: tuple[str, str, float, bool] | None = None) -> None:
    """
    `r` es el reporte "base" (vanos extremos, o tramo sin empalme si la
    correa usa `calcular_correa_verificacion_empalmes` — siempre presente).
    Si la correa usa dos secciones (`perfil_intermedio` no es `None`), se
    agrega una línea con el espesor de los vanos intermedios. Si usa
    verificación de empalme por separado (`perfil_empalme` no es `None`,
    el perfil a doble espesor de la zona de solape), se agrega una línea
    equivalente para esa zona — mutuamente excluyente con
    `perfil_intermedio` en esta UI (ver `app._on_verificar_empalme`).
    `resumen` (opcional) reemplaza el resumen de resultados de `r` por el
    gobernante REAL entre ambos reportes (`nombre, articulo, ratio,
    verifica` — ver `_generar_correa`), para no mostrar solo el resultado
    de uno de los dos.
    """
    fig, ax = _pagina_texto()
    y = 0.97
    ax.text(0.5, y, proyecto.nombre_proyecto, fontsize=18, weight="bold", ha="center", va="top")
    y -= 0.045
    ax.text(0.5, y, f"Memoria de cálculo — {correa.nombre} ({NOMBRES_TIPO_CORREA[correa.tipo_correa]})",
            fontsize=13, ha="center", va="top")
    y -= 0.03
    ax.text(0.5, y, date.today().strftime("%d/%m/%Y"), fontsize=9, color="#666", ha="center", va="top")
    y -= 0.06

    p = r.perfil
    lineas_perfil = [
        "Perfil", "",
        f"Tipo: {p.tipo}",
        f"H = {p.H * 10:.0f} mm   B = {p.B * 10:.0f} mm   B2 = {p.B2 * 10:.0f} mm",
        f"D = {p.D * 10:.0f} mm   t = {p.t * 10:.2f} mm   R = {p.R * 10:.2f} mm"
        + ("  (vanos extremos)" if perfil_intermedio is not None else "")
        + ("  (tramo sin empalme)" if perfil_empalme is not None else ""),
        f"Acero: Fy = {p.acero.Fy:.2f} kN/cm²   Fu = {p.acero.Fu:.2f} kN/cm²",
    ]
    if perfil_intermedio is not None:
        lineas_perfil.append(
            f"Vanos intermedios: t = {perfil_intermedio.t * 10:.2f} mm (mismo perfil, distinto espesor)")
    if perfil_empalme is not None:
        lineas_perfil.append(
            f"Tramo con empalme: t = {perfil_empalme.t * 10:.2f} mm (perfil a doble espesor, zona de solape)")
    g = r.geo
    nombre_armado = "Espalda con espalda" if r.armado.tipo != TipoArmado.SIMPLE else "Simple (un perfil)"
    lineas_geo = [
        "", "Geometría", "",
        f"Luz de cálculo: {g.separacion_porticos:.2f} m   Separación entre correas: {g.separacion_correas:.2f} m",
        f"Cantidad de pórticos: {g.n_apoyos}   Condición de apoyo: {g.condicion_apoyo}",
        f"Cantidad de tillas: {g.n_tillas}   Pendiente de cubierta: {g.pendiente_grados:.1f}°",
        f"Correa lateral (pared, sin proyección por pendiente): {'Sí' if g.correa_lateral else 'No'}",
        f"Armado de la sección: {nombre_armado}"
        + (f" — separación entre almas: {r.armado.separacion_almas * 10:.0f} mm"
           if r.armado.tipo != TipoArmado.SIMPLE else ""),
    ]
    for linea in lineas_perfil + lineas_geo:
        peso = "bold" if linea and linea in ("Perfil", "Geometría") else "normal"
        ax.text(0.06, y, linea, fontsize=10, weight=peso, ha="left", va="top")
        y -= 0.028

    nombre_gob, articulo_gob, ratio, verifica = resumen or (
        r.gobernante.nombre, r.gobernante.articulo, r.ratio_max_global, r.verifica_global)
    y -= 0.03
    ax.text(0.06, y, "Resumen de resultados", fontsize=12, weight="bold", ha="left", va="top")
    y -= 0.035
    ax.text(0.06, y, f"Verificación gobernante: {nombre_gob}", fontsize=10, ha="left", va="top")
    y -= 0.028
    ax.text(0.06, y, f"Artículo: {articulo_gob}", fontsize=10, ha="left", va="top")
    y -= 0.028
    ax.text(0.06, y, f"Ratio máximo: {ratio:.3f}", fontsize=10, ha="left", va="top")
    y -= 0.028
    color = _VERDE if verifica else _ROJO
    ax.text(0.06, y, "VERIFICA" if verifica else "NO VERIFICA",
            fontsize=12, weight="bold", color=color, ha="left", va="top")

    avisos = r.advertencias_limites
    if avisos:
        y -= 0.045
        ax.text(0.06, y, "Advertencias de límites de aplicabilidad", fontsize=11,
                weight="bold", color=_NARANJA, ha="left", va="top")
        for aviso in avisos:
            for linea in textwrap.wrap(f"⚠ {aviso}", width=95) or [""]:
                y -= 0.024
                ax.text(0.06, y, linea, fontsize=8.5, color=_NARANJA, ha="left", va="top")
            y -= 0.006

    pdf.savefig(fig)


def _pagina_esquemas(pdf: PdfPages, r: ReporteCorrea) -> None:
    fig = Figure(figsize=_A4, dpi=150)
    fig.suptitle("Perfil y geometría", fontsize=13, weight="bold")
    ax1 = fig.add_subplot(3, 1, 1)
    ax2 = fig.add_subplot(3, 1, 2)
    ax3 = fig.add_subplot(3, 1, 3)
    correa_lateral = r.geo.correa_lateral
    if r.armado.tipo == TipoArmado.SIMPLE:
        dibujar_seccion(ax1, r.perfil, correa_lateral=correa_lateral)
    elif r.armado.tipo == TipoArmado.TUBO:
        dibujar_seccion_tubo(ax1, r.perfil, correa_lateral=correa_lateral)
    else:
        dibujar_seccion_espalda_espalda(ax1, r.perfil, r.armado.separacion_almas, correa_lateral=correa_lateral)
    dibujar_elevacion_correa(ax2, r.geo)
    dibujar_pendiente(ax3, r.geo)
    fig.tight_layout(rect=(0, 0, 1, 0.95))
    pdf.savefig(fig)


def _pagina_diagramas(pdf: PdfPages, r: ReporteCorrea) -> None:
    gobernante = r.envolvente.gobernante_momento or r.envolvente.gobernante_flecha
    if gobernante is None:
        return
    fig = Figure(figsize=_A4, dpi=150)
    fig.suptitle(f"Solicitaciones — combinación gobernante: {gobernante.combinacion.nombre}",
                 fontsize=12, weight="bold")
    ax1 = fig.add_subplot(3, 1, 1)
    ax2 = fig.add_subplot(3, 1, 2)
    ax3 = fig.add_subplot(3, 1, 3)
    dibujar_carga_correa(ax1, r.geo, gobernante.combinacion.q_fuerte, gobernante.resultado.reacciones,
                          plano_label="fuerte",
                          q_por_luz=gobernante.combinacion.q_por_luz("fuerte", r.geo.n_luces))
    # Solo se marca el punto de M/V de CÁLCULO cuando `gobernante` es
    # justamente la combinación que lo generó (`r.c_M_pos`/`c_M_neg`/`c_V`,
    # ver `main._extremos_momento_ultima`) — en cualquier otra combinación
    # se cae al comportamiento original (marca el máximo local de la curva).
    x_pos = r.x_M_pos if gobernante.combinacion is r.c_M_pos else None
    x_neg = r.x_M_neg if gobernante.combinacion is r.c_M_neg else None
    x_v = r.x_V if gobernante.combinacion is r.c_V else None
    dibujar_diagrama_momento(ax2, gobernante.resultado.x, gobernante.resultado.M, plano_label="fuerte",
                              x_diseno_pos=x_pos, x_diseno_neg=x_neg, rangos_verificados=r.rangos_x)
    dibujar_diagrama_corte(ax3, gobernante.resultado.x, gobernante.resultado.V, plano_label="fuerte",
                            x_diseno=x_v, rangos_verificados=r.rangos_x)
    fig.tight_layout(rect=(0, 0, 1, 0.95))
    pdf.savefig(fig)
    _pagina_deformadas(pdf, r)
    _pagina_diagramas_debil(pdf, r)


def _pagina_deformadas(pdf: PdfPages, r: ReporteCorrea) -> None:
    """Deformada de la combinación de SERVICIO que gobierna la flecha, en
    cada plano, con el límite admisible."""
    fuerte = r.envolvente.gobernante_flecha
    debil = r.envolvente_debil.gobernante_flecha
    if fuerte is None:
        return
    fig = Figure(figsize=_A4, dpi=150)
    fig.suptitle("Deformadas — combinación de servicio que gobierna la flecha", fontsize=12, weight="bold")
    ax1 = fig.add_subplot(2, 1, 1)
    dibujar_diagrama_flecha(ax1, fuerte.resultado.x, fuerte.resultado.v_diag, plano_label="fuerte",
                            flecha_admisible=r.v_flecha.capacidad, combinacion=fuerte.combinacion.nombre)
    if debil is not None:
        ax2 = fig.add_subplot(2, 1, 2)
        dibujar_diagrama_flecha(ax2, debil.resultado.x, debil.resultado.v_diag, plano_label="débil",
                                flecha_admisible=r.v_flecha_debil.capacidad,
                                combinacion=debil.combinacion.nombre)
    fig.tight_layout(rect=(0, 0, 1, 0.95))
    pdf.savefig(fig)


def _pagina_diagramas_debil(pdf: PdfPages, r: ReporteCorrea) -> None:
    """Carga, M y V del plano DÉBIL para la combinación ÚLTIMA con mayor
    |My| (tillas como apoyo). Se omite si no hay carga en ese plano."""
    candidatos = [res for res in r.envolvente_debil._de_tipo(TipoCombinacion.ULTIMA) if res.M_max_abs > 1e-9]
    if not candidatos:
        return
    gob = max(candidatos, key=lambda res: res.M_max_abs)
    fig = Figure(figsize=_A4, dpi=150)
    fig.suptitle(f"Solicitaciones del plano débil — combinación: {gob.combinacion.nombre}",
                 fontsize=12, weight="bold")
    ax1 = fig.add_subplot(3, 1, 1)
    ax2 = fig.add_subplot(3, 1, 2)
    ax3 = fig.add_subplot(3, 1, 3)
    dibujar_carga_correa(ax1, r.geo, gob.combinacion.q_debil, gob.resultado.reacciones,
                          plano_label="débil", tillas_como_apoyo=True,
                          q_por_luz=gob.combinacion.q_por_luz("debil", r.geo.n_luces))
    dibujar_diagrama_momento(ax2, gob.resultado.x, gob.resultado.M, plano_label="débil",
                              rangos_verificados=r.rangos_x)
    dibujar_diagrama_corte(ax3, gob.resultado.x, gob.resultado.V, plano_label="débil",
                            rangos_verificados=r.rangos_x)
    fig.tight_layout(rect=(0, 0, 1, 0.95))
    pdf.savefig(fig)


def _pagina_pasos(pdf: PdfPages, titulo: str, subtitulo: str, pasos: list) -> None:
    """Página genérica de desarrollo numérico (lista de `PasoCalculo`), sin
    fórmula ni demanda/capacidad/ratio — usada para el análisis de cargas
    (PASO 1: hipótesis: PASO 2: combinaciones), donde no hay verificación
    normativa asociada, solo el desarrollo aritmético completo. Salta de
    página si el contenido no entra (combinaciones con muchos términos)."""
    fig, ax = _pagina_texto()
    y = 0.97
    ax.text(0.5, y, titulo, fontsize=13, weight="bold", ha="center", va="top")
    y -= 0.035
    ax.text(0.5, y, subtitulo, fontsize=9.5, color="#666", ha="center", va="top")
    y -= 0.06

    for p in pasos:
        if y < 0.10:
            pdf.savefig(fig)
            fig, ax = _pagina_texto()
            y = 0.97
        ax.text(0.08, y, f"{p.variable} = {p.valor:.4f} {p.unidad}", fontsize=10, ha="left", va="top")
        descripcion = p.descripcion + (f"  ({p.origen})" if p.origen else "")
        for linea in textwrap.wrap(descripcion, width=80) or [""]:
            y -= 0.024
            ax.text(0.10, y, linea, fontsize=8.5, color="#555", ha="left", va="top")
        y -= 0.032

    pdf.savefig(fig)


def _paginas_analisis_cargas(pdf: PdfPages, r: ReporteCorrea) -> None:
    """
    Desarrollo numérico completo del análisis de cargas — nada reducido al
    resultado final: una página por hipótesis (PASO 1, `cargas.pasos_hipotesis`)
    y una página por CADA combinación generada (PASO 2, servicio+última,
    `cargas.pasos_de_combinacion`), no solo las gobernantes. `r.hipotesis`/
    `r.combinaciones` son las mismas para todas las secciones/tramos de una
    misma correa (ver `main.py`), así que se emite una sola vez por correa.
    """
    for h in r.hipotesis:
        pasos = pasos_hipotesis(h, r.geo)
        if not pasos:
            continue
        _pagina_pasos(
            pdf, f"Análisis de cargas — Hipótesis: {h.tipo.value} — {h.nombre}",
            "PASO 1: conversión de la hipótesis a carga distribuida en ejes locales de correa",
            pasos)
    for c in r.combinaciones:
        pasos = pasos_de_combinacion(c)
        if not pasos:
            continue
        _pagina_pasos(
            pdf, f"Análisis de cargas — Combinación: {c.nombre}",
            f"PASO 2 ({'servicio, ASD' if c.es_servicio else 'última, LRFD'}) — "
            f"resultado: q_fuerte = {c.q_fuerte:.4f} kN/m, q_débil = {c.q_debil:.4f} kN/m",
            pasos)


def _pagina_verificacion(pdf: PdfPages, v, etiqueta_seccion: str | None = None) -> None:
    fig, ax = _pagina_texto()
    y = 0.97
    titulo = v.nombre if etiqueta_seccion is None else f"{v.nombre} — {etiqueta_seccion}"
    ax.text(0.5, y, titulo, fontsize=14, weight="bold", ha="center", va="top")
    y -= 0.035
    ax.text(0.5, y, v.articulo, fontsize=10, color="#666", ha="center", va="top")
    y -= 0.07

    if v.formula_tex:
        ax.text(0.5, y, f"${v.formula_tex}$", fontsize=16, ha="center", va="top")
    y -= 0.09

    ax.text(0.06, y, "Términos intermedios", fontsize=11, weight="bold", ha="left", va="top")
    y -= 0.04
    for p in v.pasos:
        simbolo = f"${p.simbolo_tex}$" if p.simbolo_tex else p.variable
        ax.text(0.08, y, f"{simbolo} = {p.valor:.4f} {p.unidad}", fontsize=10, ha="left", va="top")
        descripcion = p.descripcion + (f"  ({p.origen})" if p.origen else "")
        for linea in textwrap.wrap(descripcion, width=70) or [""]:
            y -= 0.024
            ax.text(0.10, y, linea, fontsize=8.5, color="#555", ha="left", va="top")
        y -= 0.032

    y = min(y - 0.02, 0.20)
    ax.axhline(y + 0.015, xmin=0.06, xmax=0.94, color="#ccc", linewidth=0.8)
    ax.text(0.06, y, f"Demanda: {v.demanda:.4f}   Capacidad: {v.capacidad:.4f}   "
                      f"Ratio: {v.ratio:.4f}", fontsize=10, ha="left", va="top")
    color = _VERDE if v.verifica else _ROJO
    ax.text(0.94, y, "VERIFICA" if v.verifica else "NO VERIFICA",
            fontsize=11, weight="bold", color=color, ha="right", va="top")
    y -= 0.045

    # Notas de la verificación: acá viajan las advertencias que hoy solo se
    # calculan en código (no-convergencia de ancho efectivo, límites de
    # validez de la Tabla C.3-1/aplastamiento, aviso de sección armada no
    # cubierta por CIRSOC 303) — antes se perdían al exportar el PDF, que
    # solo mostraba nombre/artículo/fórmula/pasos/ratio.
    if v.notas:
        es_advertencia = "ADVERTENCIA" in v.notas
        color_notas = _NARANJA if es_advertencia else "#555"
        for linea in textwrap.wrap(v.notas, width=105) or [""]:
            if y < 0.06:
                pdf.savefig(fig)
                fig, ax = _pagina_texto()
                y = 0.97
            ax.text(0.06, y, linea, fontsize=8, color=color_notas, ha="left", va="top")
            y -= 0.022

    pdf.savefig(fig)


def _generar_correa(pdf: PdfPages, proyecto: Proyecto, correa: CorreaProyecto) -> None:
    perfil, geo, hipotesis, opciones, config, perfil_intermedio, verificar_empalme, armado = \
        _construir_entrada(correa.caso)
    validar_entrada(armado, verificar_empalme, perfil_intermedio)

    if verificar_empalme:
        # Tramo con empalme (perfil a doble espesor, zona de solape) vs. sin
        # empalme (perfil simple, resto de la correa) — ver
        # `main.calcular_correa_verificacion_empalmes`. Mismo patrón que el
        # caso de dos secciones (portada/esquemas/diagramas una vez, dos
        # juegos de páginas de verificación), pero mutuamente excluyente
        # con `perfil_intermedio` en esta UI.
        emp = calcular_correa_verificacion_empalmes(perfil, geo, hipotesis, opciones, config)
        peor = max((emp.sin_empalme, emp.con_empalme), key=lambda rep: rep.ratio_max_global)
        resumen = (peor.gobernante.nombre, peor.gobernante.articulo, peor.ratio_max_global, peor.verifica_global)

        _pagina_portada(pdf, proyecto, correa, emp.sin_empalme,
                         perfil_empalme=emp.con_empalme.perfil, resumen=resumen)
        _pagina_esquemas(pdf, emp.sin_empalme)
        _pagina_diagramas(pdf, emp.sin_empalme)
        _paginas_analisis_cargas(pdf, emp.sin_empalme)
        for v in emp.con_empalme.verificaciones_normativas:
            _pagina_verificacion(pdf, v, etiqueta_seccion="tramo con empalme")
        for v in emp.sin_empalme.verificaciones_normativas:
            _pagina_verificacion(pdf, v, etiqueta_seccion="tramo sin empalme")
        return

    if perfil_intermedio is None:
        r = calcular_correa(perfil, geo, hipotesis, opciones, config, armado=armado)
        _pagina_portada(pdf, proyecto, correa, r)
        _pagina_esquemas(pdf, r)
        _pagina_diagramas(pdf, r)
        _paginas_analisis_cargas(pdf, r)
        for v in r.verificaciones_normativas:
            _pagina_verificacion(pdf, v)
        return

    # Dos secciones (vanos extremos vs. intermedios, ver `main.calcular_correa_dos_secciones`):
    # portada/esquemas/diagramas se arman UNA vez (comparten geo/envolvente —
    # es la misma correa física), pero cada sección lleva su propio juego de
    # páginas de verificación, etiquetadas para que quede claro a cuál vano
    # corresponde cada una. El resumen de portada usa el peor ratio entre
    # ambas secciones, no solo el de los vanos extremos.
    rds = calcular_correa_dos_secciones(perfil, perfil_intermedio, geo, hipotesis, opciones, config)
    candidatos = [rds.extremo] + ([rds.intermedio] if rds.intermedio is not None else [])
    peor = max(candidatos, key=lambda rep: rep.ratio_max_global)
    resumen = (peor.gobernante.nombre, peor.gobernante.articulo, peor.ratio_max_global, peor.verifica_global)

    _pagina_portada(pdf, proyecto, correa, rds.extremo, perfil_intermedio=perfil_intermedio, resumen=resumen)
    _pagina_esquemas(pdf, rds.extremo)
    _pagina_diagramas(pdf, rds.extremo)
    _paginas_analisis_cargas(pdf, rds.extremo)
    for v in rds.extremo.verificaciones_normativas:
        _pagina_verificacion(pdf, v, etiqueta_seccion="vanos extremos")
    if rds.intermedio is not None:
        for v in rds.intermedio.verificaciones_normativas:
            _pagina_verificacion(pdf, v, etiqueta_seccion="vanos intermedios")


logger = logging.getLogger(__name__)


def generar_informe_proyecto(proyecto: Proyecto, ruta: str) -> list[tuple[str, str]]:
    """Genera el PDF en `ruta` con una sección por correa del proyecto.
    Devuelve pares (nombre_correa, mensaje_excepción) de las correas que se
    saltearon por error de cálculo (caso incompleto/inválido) — una correa
    mal cargada no aborta el informe completo. El error queda también
    logueado (`logger.exception`) para poder diagnosticarlo sin pedirle al
    usuario que reproduzca el caso a mano."""
    saltadas: list[tuple[str, str]] = []
    with PdfPages(ruta) as pdf:
        _pagina_resumen(pdf, proyecto)
        for correa in proyecto.correas:
            try:
                _generar_correa(pdf, proyecto, correa)
            except Exception as exc:
                logger.exception("Error generando el informe PDF de la correa %r", correa.nombre)
                saltadas.append((correa.nombre, str(exc)))
    return saltadas
