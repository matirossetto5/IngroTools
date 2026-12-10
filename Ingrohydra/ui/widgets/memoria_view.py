"""Render de la memoria de cálculo (lista de segmentos `(etiqueta, texto)`) en un QTextBrowser, con el mismo HTML
(colores, ecuaciones, pasos numerados) que el motor común usa para el PDF y el Word."""

from __future__ import annotations

from PySide6.QtWidgets import QTextBrowser

from ingro_brand.memoria import a_html
from ingrohydra.reporte.comun import memoria_de


def segmentos_a_html(segmentos: list[tuple[str, str]]) -> str:
    return a_html(memoria_de("Memoria de cálculo", segmentos))


def render_memoria(browser: QTextBrowser, segmentos: list[tuple[str, str]]) -> None:
    browser.setHtml(segmentos_a_html(segmentos))
