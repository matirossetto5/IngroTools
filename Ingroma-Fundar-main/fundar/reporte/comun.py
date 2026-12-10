"""Puente entre el informe de Fundar (`informe.segmentos`: párrafos con estilo, ecuaciones en mathtext) y el
motor común de memorias de la plataforma (`shared/ingro_brand/memoria`): el mismo PDF, Word, HTML y texto que
el resto de las herramientas INGROMA.

Un solo lugar arma la `Memoria` de una zapata, de una base combinada o de un proyecto completo (una sección por
fundación, plano de replanteo y cómputo total de la obra); `memoria.py` y `memoria_docx.py` solo la exportan.
"""

from __future__ import annotations

import functools
import logging
import sys
from collections.abc import Callable
from datetime import date, datetime
from io import BytesIO
from pathlib import Path

_SHARED = Path(__file__).resolve().parents[3] / "shared"
if _SHARED.exists() and str(_SHARED) not in sys.path:
    sys.path.insert(0, str(_SHARED))

import numpy as np  # noqa: E402

from ingro_brand.memoria import Bloque, DatosProyecto, Memoria  # noqa: E402

from .informe import construir_informe, segmentos, segmentos_combinada, texto_de_runs  # noqa: E402

logger = logging.getLogger(__name__)

PRODUCTO = "Ingroma Fundar"
REGLAMENTO = "CIRSOC 201-2025"
SUBTITULO = f"Fundaciones de hormigón armado — {REGLAMENTO}"
ALCANCE = (("Responsabilidad", ("Este documento es una ayuda de cálculo. La verificación final y la responsabilidad "
                                "profesional del diseño quedan a cargo del ingeniero actuante.",)),)
SECCION_DATOS = "Datos"
SECCION_CRITICAS = "Combinaciones críticas"


def figura_a_array(fig, dpi: int = 170) -> np.ndarray:
    """Figura de matplotlib -> arreglo RGBA (fondo blanco, recortada), lista para insertar en la memoria."""
    from PIL import Image
    buf = BytesIO()
    fig.savefig(buf, format="png", bbox_inches="tight", facecolor="white", dpi=dpi)
    buf.seek(0)
    return np.asarray(Image.open(buf).convert("RGBA"))


def _fecha(valor) -> date:
    if isinstance(valor, date):
        return valor
    for formato in ("%d/%m/%Y", "%Y-%m-%d"):
        try:
            return datetime.strptime(str(valor), formato).date()
        except ValueError:
            continue
    return date.today()


def _estado(runs) -> str:
    return "ok" if any(r.estilo in ("badge_ok", "ok") for r in runs) else "nok"


# --------------------------------------------------------------------------- cuerpo
def _bloques_segmentos(inf, fn_segmentos, fn_esquemas: Callable[[], list[Bloque]],
                       fn_cargas: Callable[[], list[Bloque]]) -> list[Bloque]:
    """Traduce `fn_segmentos(inf)` a bloques; los esquemas van al terminar «Datos» y «Combinaciones críticas»."""
    bloques: list[Bloque] = []
    n = 0
    en_datos = en_criticas = False
    for estilo, runs in fn_segmentos(inf):
        texto = texto_de_runs(runs).strip()
        if estilo == "espacio":
            if bloques and bloques[-1].tipo != "sep":
                bloques.append(Bloque("sep"))
            continue
        if estilo == "seccion":
            if en_datos and texto != SECCION_DATOS:
                bloques += fn_esquemas()
                en_datos = False
            if en_criticas and texto != SECCION_CRITICAS:
                bloques += fn_cargas()
                en_criticas = False
            en_datos, en_criticas = texto == SECCION_DATOS, texto == SECCION_CRITICAS
            n += 1
            bloques.append(Bloque("seccion", f"{n}. {texto}"))
            continue
        if estilo == "titulo":
            bloques.append(Bloque("titulo", texto.replace("INFORME DE CÁLCULO — ", "")))
        elif estilo == "estado":
            bloques.append(Bloque(_estado(runs), texto))
        elif estilo == "check":
            bloques += [Bloque("bar"), Bloque("sub", texto)]
        elif estilo == "sub":
            bloques.append(Bloque("sub", texto))
        elif any(r.bloque and r.tex for r in runs):
            bloques += _con_ecuaciones(estilo, runs)
        elif not texto:
            continue
        elif all(r.estilo in ("ok", "fail", "badge_ok", "badge_fail") for r in runs if r.texto.strip()):
            bloques.append(Bloque(_estado(runs), texto))
        elif estilo in ("dato", "paso"):
            bloques.append(Bloque("dato", ("      " if estilo == "paso" else "  ") + texto))
        else:
            bloques.append(Bloque("texto", texto))
    if en_datos:
        bloques += fn_esquemas()
    if en_criticas:
        bloques += fn_cargas()
    return bloques


def _con_ecuaciones(estilo, runs) -> list[Bloque]:
    salida: list[Bloque] = []
    pendiente: list = []

    def vaciar() -> None:
        texto = texto_de_runs(pendiente).strip()
        if texto:
            salida.append(Bloque("dato" if estilo in ("dato", "paso") else "texto", texto))
        pendiente.clear()

    for r in runs:
        if r.bloque and r.tex:
            vaciar()
            for linea in r.tex:
                salida.append(Bloque("ecuacion", linea, extra=f"${linea}$"))
        else:
            pendiente.append(r)
    vaciar()
    return salida


def _figura(fig, titulo: str) -> Bloque | None:
    return None if fig is None else Bloque("figura", titulo, figura_a_array(fig))


def _esquemas(resultado, *, planta, corte, tres_d, tronco=None, tronco_elevacion=None) -> list[Bloque]:
    bloques = [Bloque("sub", "Esquemas"), _figura(planta(resultado), "Planta"),
               _figura(corte(resultado, "x"), "Corte X-X"), _figura(corte(resultado, "y"), "Corte Y-Y"),
               _figura(tres_d(resultado), "Vista 3D")]
    if tronco is not None:
        bloques.append(_figura(tronco(resultado), "Sección de armadura del tronco"))
    if tronco_elevacion is not None:
        for eje in ("x", "y"):
            bloques.append(_figura(tronco_elevacion(resultado, eje), f"Corte longitudinal del tronco ({eje.upper()}-{eje.upper()})"))
    return [b for b in bloques if b is not None]


def _computo(items, titulo: str, subtitulo: str = "") -> list[Bloque]:
    if not items:
        return []
    filas, estilos = [("Ítem", "Detalle", "Cantidad", "Unidad")], [""]
    rubro = None
    for it in items:
        if it.rubro and it.rubro != rubro:
            rubro = it.rubro
            filas.append((it.rubro, "", "", ""))
            estilos.append("rubro")
        filas.append((it.nombre, it.detalle, f"{it.cantidad:g}", it.unidad))
        estilos.append("destacado" if it.destacado else "")
    bloques = [Bloque("seccion", titulo)]
    if subtitulo:
        bloques.append(Bloque("texto", subtitulo))
    bloques.append(Bloque("tabla", "", filas=tuple(filas), estilos=tuple(estilos)))
    return bloques


def _computo_de_zapata(rz):
    from ..calculo.computos import computar_materiales
    try:
        return computar_materiales(rz)
    except Exception:  # noqa: BLE001 -- una fundación sin cómputo no impide la memoria
        logger.exception("No se pudo computar materiales de la zapata")
        return []


def _bloques_zapata(rz) -> list[Bloque]:
    from . import esquemas as esq
    return _bloques_segmentos(
        construir_informe(rz), segmentos,
        functools.partial(_esquemas, rz, planta=esq.fig_planta, corte=esq.fig_corte, tres_d=esq.fig_3d,
                          tronco=esq.fig_tronco_seccion, tronco_elevacion=esq.fig_tronco_elevacion),
        lambda: [Bloque("sub", "Esquema de cargas aplicadas"), _figura(esq.fig_cargas(rz), "Cargas pésimas")])


def _bloques_combinada(rc) -> list[Bloque]:
    from . import esquemas as esq
    return _bloques_segmentos(
        construir_informe(rc), segmentos_combinada,
        functools.partial(_esquemas, rc, planta=esq.fig_planta_combinada, corte=esq.fig_corte_combinada,
                          tres_d=esq.fig_3d_combinada, tronco=esq.fig_tronco_seccion_combinada,
                          tronco_elevacion=esq.fig_tronco_elevacion_combinada),
        lambda: [Bloque("sub", "Diagramas de la viga longitudinal"),
                 _figura(esq.fig_diagramas_combinada(rc), "Diagramas")])


# ------------------------------------------------------------------------- memorias
def _memoria(titulo: str, meta: dict, bloques: list[Bloque], verifica: bool | None) -> Memoria:
    proyecto = DatosProyecto(obra=meta.get("obra", ""), comitente=meta.get("cliente", ""),
                             calculista=meta.get("ingeniero", ""), revision=meta.get("revision") or "0",
                             fecha=_fecha(meta.get("fecha", "")))
    datos = [(k, v) for k, v in (("Proyecto", meta.get("proyecto", "")), ("Fundación", meta.get("fundacion", "")),
                                  ("Matrícula", meta.get("matricula", "")), ("Reglamento", REGLAMENTO)) if v]
    resultados = [] if verifica is None else [("Verificación global", "VERIFICA" if verifica else "NO VERIFICA")]
    return Memoria(titulo=titulo, subtitulo=SUBTITULO, producto=PRODUCTO, bloques=bloques, datos=datos,
                   resultados=resultados, proyecto=proyecto, alcance=ALCANCE,
                   palabras_clave=("fundaciones", REGLAMENTO, meta.get("proyecto", "")))


def memoria_zapata(rz, meta: dict | None = None) -> Memoria:
    meta = meta or {}
    bloques = _bloques_zapata(rz) + _computo(_computo_de_zapata(rz), "Cómputo de materiales")
    return _memoria(rz.titulo, meta, bloques, rz.verifica)


def memoria_combinada(rc, meta: dict | None = None) -> Memoria:
    return _memoria(rc.titulo, meta or {}, _bloques_combinada(rc), rc.verifica)


def _plano_grilla(proyecto) -> list[Bloque]:
    from .grilla import fig_grilla
    grilla = getattr(proyecto, "grilla", None)
    if grilla is None or grilla.vacia:
        return []
    nombres = [f.nombre for f in proyecto.fundaciones]
    conteo = grilla.conteo(set(nombres))
    if not conteo:
        return []
    filas = [("Fundación", "Cantidad"), *[(n, str(c)) for n, c in conteo.items()], ("Total", str(sum(conteo.values())))]
    estilos = ("", *[""] * len(conteo), "destacado")
    return [Bloque("seccion", "Plano de fundaciones"), Bloque("figura", "Plano de replanteo", figura_a_array(fig_grilla(grilla, nombres))),
            Bloque("tabla", "Cómputo de fundaciones", filas=tuple(filas), estilos=estilos)]


def _computo_total_obra(proyecto, resultados) -> list[Bloque]:
    from ..calculo.computos import computar_materiales_proyecto
    grilla = getattr(proyecto, "grilla", None)
    nombres = list(resultados.keys())
    conteo = grilla.conteo(set(nombres)) if grilla is not None and not grilla.vacia else {}
    conteo = conteo or {n: 1 for n in nombres}      # sin plano asignado: una de cada fundación calculada
    try:
        items = computar_materiales_proyecto(resultados, conteo)
    except Exception as exc:  # noqa: BLE001 -- se deja constancia en el informe en vez de omitir la sección
        logger.exception("No se pudo computar el cómputo total de la obra")
        return [Bloque("seccion", "Cómputo total de la obra"),
                Bloque("nota", f"No se pudo calcular el cómputo total de la obra ({exc}).")]
    partes = ", ".join(f"{n} ×{c}" for n, c in conteo.items())
    return _computo(items, "Cómputo total de la obra", f"Suma de todas las fundaciones según el plano ({partes})")


def memoria_proyecto(proyecto, resultados: dict, meta: dict | None = None) -> Memoria:
    """Todas las fundaciones del proyecto en un solo documento: una sección por fundación (con su cómputo),
    el plano de replanteo y el cómputo total de la obra."""
    meta = {"proyecto": proyecto.nombre, "cliente": proyecto.cliente, "obra": proyecto.obra,
            "ingeniero": proyecto.ingeniero, "matricula": proyecto.matricula, **(meta or {})}
    bloques: list[Bloque] = []
    for nombre, rz in resultados.items():
        parte = _bloques_zapata(rz)
        if parte and parte[0].tipo == "titulo":
            parte[0] = Bloque("titulo", f"{nombre} — {parte[0].texto}")
        bloques += parte + _computo(_computo_de_zapata(rz), "Cómputo de materiales", f"{nombre} — por unidad de fundación")
    bloques += _plano_grilla(proyecto) + _computo_total_obra(proyecto, resultados)
    verifica = all(rz.verifica for rz in resultados.values()) if resultados else None
    return _memoria(proyecto.nombre or "Fundaciones del proyecto", meta, bloques, verifica)
