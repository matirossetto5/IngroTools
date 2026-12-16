"""
Memoria de cálculo — salida en texto, PDF y Word.

El contenido lo arma `informe.py` (agrupado por verificación, con combinaciones críticas, fallas y
recomendaciones) y `comun.py` lo traduce al modelo común de memorias de la plataforma
(`shared/ingro_brand/memoria`): el PDF y el Word tienen el mismo formato que en las demás herramientas
INGROMA (carátula, índice, membrete, pie «Página n de N»). Este módulo conserva los puntos de entrada de siempre:

  - `memoria_texto`, `memoria_texto_combinada`: texto plano.
  - `memoria_pdf`, `memoria_pdf_combinada`, `memoria_pdf_proyecto`.
  - `memoria_docx`, `memoria_docx_combinada`, `memoria_docx_proyecto` (requieren python-docx).

`meta` (todos los campos opcionales): proyecto, cliente, obra, fundacion, ingeniero, matricula, fecha.
"""

from __future__ import annotations

from ..calculo.combinada import ResultadoBaseCombinada
from ..calculo.pipeline import ResultadoZapata
from . import comun
from .informe import construir_informe, segmentos_combinada, texto_plano

__all__ = [
    "memoria_texto", "memoria_pdf", "memoria_pdf_proyecto",
    "memoria_texto_combinada", "memoria_pdf_combinada",
    "memoria_docx", "memoria_docx_combinada", "memoria_docx_proyecto",
]


def memoria_texto(rz: ResultadoZapata) -> str:
    """Informe completo en texto plano."""
    return texto_plano(construir_informe(rz))


def memoria_texto_combinada(rc: ResultadoBaseCombinada) -> str:
    """Como `memoria_texto`, para una base combinada de N columnas."""
    return texto_plano(construir_informe(rc), fn_segmentos=segmentos_combinada)


def memoria_pdf(rz: ResultadoZapata, ruta: str, meta: dict | None = None) -> str:
    """Memoria de cálculo de una zapata en PDF. Devuelve `ruta`."""
    from ingro_brand.memoria import exportar_pdf
    return exportar_pdf(comun.memoria_zapata(rz, meta), ruta)


def memoria_pdf_combinada(rc: ResultadoBaseCombinada, ruta: str, meta: dict | None = None) -> str:
    """Como `memoria_pdf`, para una base combinada de N columnas."""
    from ingro_brand.memoria import exportar_pdf
    return exportar_pdf(comun.memoria_combinada(rc, meta), ruta)


def memoria_pdf_proyecto(proyecto, resultados: dict[str, ResultadoZapata], ruta: str) -> str:
    """Un único PDF con TODAS las fundaciones de `proyecto` (`resultados`: {nombre: ResultadoZapata})."""
    from ingro_brand.memoria import exportar_pdf
    return exportar_pdf(comun.memoria_proyecto(proyecto, resultados), ruta)


def memoria_docx(rz: ResultadoZapata, ruta: str, meta: dict | None = None) -> str:
    from ingro_brand.memoria import exportar_docx
    return exportar_docx(comun.memoria_zapata(rz, meta), ruta)


def memoria_docx_combinada(rc: ResultadoBaseCombinada, ruta: str, meta: dict | None = None) -> str:
    from ingro_brand.memoria import exportar_docx
    return exportar_docx(comun.memoria_combinada(rc, meta), ruta)


def memoria_docx_proyecto(proyecto, resultados: dict[str, ResultadoZapata], ruta: str) -> str:
    from ingro_brand.memoria import exportar_docx
    return exportar_docx(comun.memoria_proyecto(proyecto, resultados), ruta)


# Texto: el mismo contenido que el PDF y el Word, por el motor común (como el resto de las herramientas).
def memoria_txt(rz: ResultadoZapata, ruta: str, meta: dict | None = None) -> str:
    from ingro_brand.memoria import exportar_texto
    return exportar_texto(comun.memoria_zapata(rz, meta), ruta)


def memoria_txt_combinada(rc: ResultadoBaseCombinada, ruta: str, meta: dict | None = None) -> str:
    from ingro_brand.memoria import exportar_texto
    return exportar_texto(comun.memoria_combinada(rc, meta), ruta)


def memoria_txt_proyecto(proyecto, resultados: dict[str, ResultadoZapata], ruta: str) -> str:
    from ingro_brand.memoria import exportar_texto
    return exportar_texto(comun.memoria_proyecto(proyecto, resultados), ruta)
