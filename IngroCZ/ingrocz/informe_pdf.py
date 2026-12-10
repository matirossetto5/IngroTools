"""
Informe de cálculo de un proyecto IngroCZ — un documento por Proyecto, con una sección por correa (esquemas,
diagramas, análisis de cargas y memoria detallada de cada verificación).

Usa el motor común de memorias (`shared/ingro_brand/memoria`): el mismo formato (A4, carátula, índice,
«Página n de N») que el resto de las herramientas, y de la misma memoria salen PDF y Word. Funciones PURAS, sin
Tkinter ni Qt: van de `Proyecto` (`proyecto.py`) a la `Memoria`, con el mismo camino de cálculo que el botón
Calcular (`entrada.construir_entrada` + `main.calcular_correa`) y las mismas funciones de dibujo de
`ui_dibujos.py` que usa la pantalla.
"""

from __future__ import annotations

import logging
import textwrap
from collections.abc import Callable
from datetime import date

from matplotlib.figure import Figure

from ingro_brand.memoria import Bloque, DatosProyecto, Memoria, exportar_docx, exportar_pdf, figura_a_array

from .cargas import pasos_de_combinacion, pasos_hipotesis
from .dominio import PerfilCZ, TipoArmado, TipoCombinacion
from .entrada import construir_entrada as _construir_entrada, validar_entrada
from .main import (
    ReporteCorrea,
    calcular_correa,
    calcular_correa_dos_secciones,
    calcular_correa_verificacion_empalmes,
)
from .proyecto import NOMBRES_TIPO_CORREA, CorreaProyecto, Proyecto
from .resumen_proyecto import formato_kg, resumir_proyecto, totales
from .ui_dibujos import (
    dibujar_carga_correa,
    dibujar_diagrama_corte,
    dibujar_diagrama_flecha,
    dibujar_diagrama_momento,
    dibujar_elevacion_correa,
    dibujar_pendiente,
    dibujar_seccion,
    dibujar_seccion_espalda_espalda,
    dibujar_seccion_tubo,
)

PRODUCTO = "IngroCZ — CIRSOC 303"
REGLAMENTO = "CIRSOC 303-2009"
SUBTITULO = "Verificación de correas C y Z conformadas en frío"
ALCANCE = (("Responsabilidad", (
    "Este documento es una ayuda de cálculo. La verificación final y la responsabilidad profesional del "
    "diseño quedan a cargo del ingeniero actuante.",)),)


def _dato(*lineas: str) -> Bloque:
    return Bloque("dato", "\n".join(lineas))


def _figura(dibujar: Callable[[Figure], None], leyenda: str = "", alto: float = 2.9) -> Bloque:
    fig = Figure(figsize=(7.4, alto), dpi=150)
    dibujar(fig)
    fig.tight_layout()
    return Bloque("figura", leyenda, imagen=figura_a_array(fig, dpi=150))


def _bloques_resumen(proyecto: Proyecto) -> list[Bloque]:
    """Primera sección: todas las correas del proyecto (verifica, ratio y cómputo de acero) y los totales."""
    filas = resumir_proyecto(proyecto)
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


def _portada(bq: list[Bloque], proyecto: Proyecto, correa: CorreaProyecto, r: ReporteCorrea,
             perfil_intermedio: PerfilCZ | None = None, perfil_empalme: PerfilCZ | None = None,
             resumen: tuple[str, str, float, bool] | None = None) -> None:
    """`r` es el reporte base (vanos extremos, o tramo sin empalme). Con dos secciones (`perfil_intermedio`) o con
    verificación de empalme (`perfil_empalme`) se agrega el espesor de esa zona. `resumen` reemplaza el de `r` por
    el gobernante real entre ambos reportes (`nombre, artículo, ratio, verifica`)."""
    bq.append(Bloque("titulo", f"{correa.nombre} ({NOMBRES_TIPO_CORREA[correa.tipo_correa]})"))
    p, g = r.perfil, r.geo
    perfil = [("Tipo", p.tipo),
              ("H / B / B2", f"{p.H * 10:.0f} / {p.B * 10:.0f} / {p.B2 * 10:.0f} mm"),
              ("D / R", f"{p.D * 10:.0f} / {p.R * 10:.2f} mm"),
              ("Espesor t", f"{p.t * 10:.2f} mm" + (" (vanos extremos)" if perfil_intermedio is not None else "")
               + (" (tramo sin empalme)" if perfil_empalme is not None else "")),
              ("Acero", f"Fy = {p.acero.Fy:.2f} kN/cm²   Fu = {p.acero.Fu:.2f} kN/cm²")]
    if perfil_intermedio is not None:
        perfil.append(("Vanos intermedios", f"t = {perfil_intermedio.t * 10:.2f} mm (mismo perfil, distinto espesor)"))
    if perfil_empalme is not None:
        perfil.append(("Tramo con empalme", f"t = {perfil_empalme.t * 10:.2f} mm (perfil a doble espesor, zona de solape)"))
    armado = ("Espalda con espalda" if r.armado.tipo != TipoArmado.SIMPLE else "Simple (un perfil)") + (
        f" — separación entre almas: {r.armado.separacion_almas * 10:.0f} mm" if r.armado.tipo != TipoArmado.SIMPLE else "")
    geo = [("Luz de cálculo", f"{g.separacion_porticos:.2f} m"),
           ("Separación entre correas", f"{g.separacion_correas:.2f} m"),
           ("Cantidad de pórticos", str(g.n_apoyos)), ("Condición de apoyo", str(g.condicion_apoyo)),
           ("Cantidad de tillas", str(g.n_tillas)), ("Pendiente de cubierta", f"{g.pendiente_grados:.1f}°"),
           ("Correa lateral (pared, sin proyección por pendiente)", "Sí" if g.correa_lateral else "No"),
           ("Armado de la sección", armado)]
    bq += [Bloque("seccion", "Perfil y geometría"), _pares("Perfil", perfil), _pares("Geometría", geo)]

    nombre_gob, articulo_gob, ratio, verifica = resumen or (
        r.gobernante.nombre, r.gobernante.articulo, r.ratio_max_global, r.verifica_global)
    bq += [Bloque("seccion", "Resumen de resultados"),
           _pares("", [("Verificación gobernante", nombre_gob), ("Artículo", articulo_gob),
                       ("Ratio máximo", f"{ratio:.3f}")]),
           Bloque("ok" if verifica else "nok", "VERIFICA" if verifica else "NO VERIFICA")]
    for aviso in r.advertencias_limites:
        bq.append(Bloque("nota", "\n".join(textwrap.wrap(f"⚠ Límite de aplicabilidad: {aviso}", 95))))


def _esquemas(bq: list[Bloque], r: ReporteCorrea) -> None:
    lateral = r.geo.correa_lateral

    def seccion(fig: Figure) -> None:
        ax = fig.add_subplot(1, 1, 1)
        if r.armado.tipo == TipoArmado.SIMPLE:
            dibujar_seccion(ax, r.perfil, correa_lateral=lateral)
        elif r.armado.tipo == TipoArmado.TUBO:
            dibujar_seccion_tubo(ax, r.perfil, correa_lateral=lateral)
        else:
            dibujar_seccion_espalda_espalda(ax, r.perfil, r.armado.separacion_almas, correa_lateral=lateral)

    bq.append(Bloque("sub", "Esquemas"))
    bq.append(_figura(seccion, "Sección transversal", alto=3.2))
    bq.append(_figura(lambda f: dibujar_elevacion_correa(f.add_subplot(1, 1, 1), r.geo), "Elevación de la correa"))
    bq.append(_figura(lambda f: dibujar_pendiente(f.add_subplot(1, 1, 1), r.geo), "Pendiente de la cubierta"))


def _diagramas(bq: list[Bloque], r: ReporteCorrea) -> None:
    gob = r.envolvente.gobernante_momento or r.envolvente.gobernante_flecha
    if gob is None:
        return
    bq.append(Bloque("seccion", "Solicitaciones"))
    bq.append(Bloque("texto", f"Combinación gobernante: {gob.combinacion.nombre}"))
    bq.append(_figura(lambda f: dibujar_carga_correa(
        f.add_subplot(1, 1, 1), r.geo, gob.combinacion.q_fuerte, gob.resultado.reacciones, plano_label="fuerte",
        q_por_luz=gob.combinacion.q_por_luz("fuerte", r.geo.n_luces)), "Carga (plano fuerte)"))
    # Solo se marca el punto de M/V de CÁLCULO cuando `gob` es justamente la combinación que lo generó.
    x_pos = r.x_M_pos if gob.combinacion is r.c_M_pos else None
    x_neg = r.x_M_neg if gob.combinacion is r.c_M_neg else None
    x_v = r.x_V if gob.combinacion is r.c_V else None
    bq.append(_figura(lambda f: dibujar_diagrama_momento(
        f.add_subplot(1, 1, 1), gob.resultado.x, gob.resultado.M, plano_label="fuerte", x_diseno_pos=x_pos,
        x_diseno_neg=x_neg, rangos_verificados=r.rangos_x), "Momento flector"))
    bq.append(_figura(lambda f: dibujar_diagrama_corte(
        f.add_subplot(1, 1, 1), gob.resultado.x, gob.resultado.V, plano_label="fuerte", x_diseno=x_v,
        rangos_verificados=r.rangos_x), "Esfuerzo de corte"))
    _deformadas(bq, r)
    _diagramas_debil(bq, r)


def _deformadas(bq: list[Bloque], r: ReporteCorrea) -> None:
    """Deformada de la combinación de SERVICIO que gobierna la flecha, en cada plano, con el límite admisible."""
    fuerte = r.envolvente.gobernante_flecha
    debil = r.envolvente_debil.gobernante_flecha
    if fuerte is None:
        return
    bq.append(Bloque("sub", "Deformadas — combinación de servicio que gobierna la flecha"))
    bq.append(_figura(lambda f: dibujar_diagrama_flecha(
        f.add_subplot(1, 1, 1), fuerte.resultado.x, fuerte.resultado.v_diag, plano_label="fuerte",
        flecha_admisible=r.v_flecha.capacidad, combinacion=fuerte.combinacion.nombre), "Plano fuerte"))
    if debil is not None:
        bq.append(_figura(lambda f: dibujar_diagrama_flecha(
            f.add_subplot(1, 1, 1), debil.resultado.x, debil.resultado.v_diag, plano_label="débil",
            flecha_admisible=r.v_flecha_debil.capacidad, combinacion=debil.combinacion.nombre), "Plano débil"))


def _diagramas_debil(bq: list[Bloque], r: ReporteCorrea) -> None:
    """Carga, M y V del plano DÉBIL para la combinación ÚLTIMA con mayor |My| (tillas como apoyo)."""
    candidatos = [res for res in r.envolvente_debil._de_tipo(TipoCombinacion.ULTIMA) if res.M_max_abs > 1e-9]
    if not candidatos:
        return
    gob = max(candidatos, key=lambda res: res.M_max_abs)
    bq.append(Bloque("sub", f"Solicitaciones del plano débil — combinación: {gob.combinacion.nombre}"))
    bq.append(_figura(lambda f: dibujar_carga_correa(
        f.add_subplot(1, 1, 1), r.geo, gob.combinacion.q_debil, gob.resultado.reacciones, plano_label="débil",
        tillas_como_apoyo=True, q_por_luz=gob.combinacion.q_por_luz("debil", r.geo.n_luces)), "Carga (plano débil)"))
    bq.append(_figura(lambda f: dibujar_diagrama_momento(
        f.add_subplot(1, 1, 1), gob.resultado.x, gob.resultado.M, plano_label="débil",
        rangos_verificados=r.rangos_x), "Momento flector (plano débil)"))
    bq.append(_figura(lambda f: dibujar_diagrama_corte(
        f.add_subplot(1, 1, 1), gob.resultado.x, gob.resultado.V, plano_label="débil",
        rangos_verificados=r.rangos_x), "Esfuerzo de corte (plano débil)"))


def _lineas_pasos(pasos: list) -> list[str]:
    lineas: list[str] = []
    for p in pasos:
        lineas.append(f"{p.variable} = {p.valor:.4f} {p.unidad}")
        descripcion = p.descripcion + (f"  ({p.origen})" if p.origen else "")
        lineas += ["    " + x for x in textwrap.wrap(descripcion, width=88)]
    return lineas


def _analisis_cargas(bq: list[Bloque], r: ReporteCorrea) -> None:
    """Desarrollo numérico completo: PASO 1 por hipótesis y PASO 2 por CADA combinación (no solo las gobernantes)."""
    primero = True
    for h in r.hipotesis:
        pasos = pasos_hipotesis(h, r.geo)
        if not pasos:
            continue
        if primero:
            bq.append(Bloque("seccion", "Análisis de cargas"))
            primero = False
        bq.append(Bloque("sub", f"PASO 1 — Hipótesis: {h.tipo.value} — {h.nombre}"))
        bq.append(Bloque("texto", "Conversión de la hipótesis a carga distribuida en ejes locales de correa."))
        bq.append(_dato(*_lineas_pasos(pasos)))
    for c in r.combinaciones:
        pasos = pasos_de_combinacion(c)
        if not pasos:
            continue
        if primero:
            bq.append(Bloque("seccion", "Análisis de cargas"))
            primero = False
        bq.append(Bloque("sub", f"PASO 2 — Combinación: {c.nombre}"))
        bq.append(Bloque("texto", f"{'Servicio, ASD' if c.es_servicio else 'Última, LRFD'} — resultado: "
                                  f"q_fuerte = {c.q_fuerte:.4f} kN/m, q_débil = {c.q_debil:.4f} kN/m"))
        bq.append(_dato(*_lineas_pasos(pasos)))


def _verificacion(bq: list[Bloque], v, etiqueta_seccion: str | None = None) -> None:
    titulo = v.nombre if etiqueta_seccion is None else f"{v.nombre} — {etiqueta_seccion}"
    bq.append(Bloque("seccion", titulo))
    bq.append(Bloque("texto", v.articulo))
    if v.formula_tex:
        bq.append(Bloque("ecuacion", v.formula_tex, extra=f"${v.formula_tex}$"))
    if v.pasos:
        bq.append(Bloque("sub", "Términos intermedios"))
        bq.append(_dato(*_lineas_pasos(v.pasos)))
    bq.append(_dato(f"Demanda: {v.demanda:.4f}   Capacidad: {v.capacidad:.4f}   Ratio: {v.ratio:.4f}"))
    bq.append(Bloque("ok" if v.verifica else "nok", "VERIFICA" if v.verifica else "NO VERIFICA"))
    # Las advertencias que solo se calculan en código (no-convergencia de ancho efectivo, límites de validez,
    # sección armada no cubierta por CIRSOC 303) viajan en las notas de la verificación.
    if v.notas:
        bq.append(Bloque("nota", "\n".join(textwrap.wrap(v.notas, width=95))))


def _generar_correa(bq: list[Bloque], proyecto: Proyecto, correa: CorreaProyecto) -> None:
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

        _portada(bq, proyecto, correa, emp.sin_empalme,
                         perfil_empalme=emp.con_empalme.perfil, resumen=resumen)
        _esquemas(bq, emp.sin_empalme)
        _diagramas(bq, emp.sin_empalme)
        _analisis_cargas(bq, emp.sin_empalme)
        for v in emp.con_empalme.verificaciones_normativas:
            _verificacion(bq, v, etiqueta_seccion="tramo con empalme")
        for v in emp.sin_empalme.verificaciones_normativas:
            _verificacion(bq, v, etiqueta_seccion="tramo sin empalme")
        return

    if perfil_intermedio is None:
        r = calcular_correa(perfil, geo, hipotesis, opciones, config, armado=armado)
        _portada(bq, proyecto, correa, r)
        _esquemas(bq, r)
        _diagramas(bq, r)
        _analisis_cargas(bq, r)
        for v in r.verificaciones_normativas:
            _verificacion(bq, v)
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

    _portada(bq, proyecto, correa, rds.extremo, perfil_intermedio=perfil_intermedio, resumen=resumen)
    _esquemas(bq, rds.extremo)
    _diagramas(bq, rds.extremo)
    _analisis_cargas(bq, rds.extremo)
    for v in rds.extremo.verificaciones_normativas:
        _verificacion(bq, v, etiqueta_seccion="vanos extremos")
    if rds.intermedio is not None:
        for v in rds.intermedio.verificaciones_normativas:
            _verificacion(bq, v, etiqueta_seccion="vanos intermedios")


logger = logging.getLogger(__name__)


def memoria_proyecto(proyecto: Proyecto) -> tuple[Memoria, list[tuple[str, str]]]:
    """Memoria del proyecto completo (resumen + una sección por correa) y las correas omitidas por error de
    cálculo (pares nombre, mensaje): una correa mal cargada no aborta el informe. El error queda logueado."""
    bloques = _bloques_resumen(proyecto)
    saltadas: list[tuple[str, str]] = []
    for correa in proyecto.correas:
        parcial: list[Bloque] = []
        try:
            _generar_correa(parcial, proyecto, correa)
        except Exception as exc:
            logger.exception("Error generando el informe de la correa %r", correa.nombre)
            saltadas.append((correa.nombre, str(exc)))
            continue
        bloques += parcial
    filas = resumir_proyecto(proyecto)
    t = totales(filas)
    verifican = sum(1 for f in filas if f.verifica)
    memoria = Memoria(
        titulo=proyecto.nombre_proyecto, subtitulo=SUBTITULO, producto=PRODUCTO, bloques=bloques,
        datos=[("Proyecto", proyecto.nombre_proyecto), ("Correas", str(len(filas))), ("Reglamento", REGLAMENTO)],
        resultados=[("Correas que verifican", f"{verifican} de {len(filas)}"),
                    ("Acero total", f"{formato_kg(t['total_kg'])} kg")],
        proyecto=DatosProyecto(obra=proyecto.nombre_proyecto), alcance=ALCANCE,
        palabras_clave=("correas", "perfiles C y Z", REGLAMENTO))
    return memoria, saltadas


def generar_informe_proyecto(proyecto: Proyecto, ruta: str, identificacion: DatosProyecto | None = None,
                             formato: str = "pdf") -> list[tuple[str, str]]:
    """Escribe el informe en `ruta` ('pdf' o 'docx') y devuelve las correas omitidas por error de cálculo."""
    memoria, saltadas = memoria_proyecto(proyecto)
    if identificacion is not None:
        memoria.proyecto = identificacion
    (exportar_docx if formato == "docx" else exportar_pdf)(memoria, ruta)
    return saltadas
