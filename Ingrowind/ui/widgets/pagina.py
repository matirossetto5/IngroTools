"""Piezas comunes de las pestañas de tipología con el diseño «limpio» (el mismo de Edificio — SPRFV):

- panel izquierdo con secciones plegables numeradas y las acciones fijas al pie;
- fila de tarjetas con los resultados clave, al día con cada edición;
- pestaña «Modelo 3D» con el visor propio y un selector de caso de carga;
- exportación de la memoria a PDF (portada con datos y resultados, vistas 3D de cada caso y el reporte).

``PaginaTipologia`` es un mixin para las páginas que ya derivan de ``FormularioBase`` y se recalculan solas: la
página define ``TITULO``, ``SUBTITULO``, ``ARCHIVO``, ``casos_3d(r)``, ``escena_3d(r, caso)`` y
``tarjetas_de(r)``, arma sus secciones con ``seccion(...)`` y llama a ``al_actualizar(r)`` al recalcular."""

from __future__ import annotations

import html
from collections.abc import Callable
from datetime import date

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from reportes import memoria_comun
from reportes import unidades as un
from reportes.documento_pdf import DatosProyecto
from reportes.escena_3d import Escena

from .datos_proyecto import pedir_datos_proyecto
from .seccion import Seccion, TarjetaResultado, nota
from .visor_3d import Visor3D, imagen_escena, renderizar

AYUDA_3D = ("Arrastrá para girar · clic derecho o Mayús para desplazar · rueda para acercar · doble clic restablece · "
            "pasá el mouse sobre una cara para ver sus valores.")


class VistaModelo(QWidget):
    """Visor 3D con un selector de caso arriba (oculto si hay un solo caso)."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.visor = Visor3D()
        self.combo = QComboBox()
        self.combo.setMinimumWidth(260)
        self._etiqueta = QLabel("Caso")
        self._etiqueta.setStyleSheet("color: #64738a;")
        fila = QHBoxLayout()
        fila.setContentsMargins(0, 0, 0, 0)
        fila.addWidget(self._etiqueta)
        fila.addWidget(self.combo)
        fila.addStretch(1)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 6, 0, 0)
        lay.addLayout(fila)
        lay.addWidget(self.visor, 1)
        lay.addWidget(nota(AYUDA_3D))
        self._constructor: Callable[[str], Escena] | None = None
        self.combo.currentIndexChanged.connect(self._dibujar)

    def poner(self, casos: list[str], constructor: Callable[[str], Escena] | None) -> None:
        actual = self.combo.currentText()
        self._constructor = constructor
        self.combo.blockSignals(True)
        self.combo.clear()
        self.combo.addItems(casos)
        i = self.combo.findText(actual)
        self.combo.setCurrentIndex(i if i >= 0 else 0)
        self.combo.blockSignals(False)
        visible = len(casos) > 1 and constructor is not None
        self.combo.setVisible(visible)
        self._etiqueta.setVisible(visible)
        self._dibujar()

    def casos(self) -> list[str]:
        return [self.combo.itemText(i) for i in range(self.combo.count())]

    def escena(self, caso: str | None = None) -> Escena:
        if self._constructor is None:
            return Escena(aviso="Completá datos válidos para ver el modelo 3D.")
        return self._constructor(caso if caso is not None else self.combo.currentText())

    def _dibujar(self) -> None:
        self.visor.mostrar(self.escena())


ANCHO_PANEL_FORMULARIO = 500

def panel_formulario(subtitulo: str, secciones: list[QWidget], acciones: list[QPushButton]) -> QWidget:
    cuerpo = QWidget()
    lay = QVBoxLayout(cuerpo)
    lay.setContentsMargins(4, 4, 10, 4)
    lay.setSpacing(10)
    for s in secciones:
        lay.addWidget(s)
    lay.addStretch(1)
    scroll = QScrollArea()
    scroll.setWidgetResizable(True)
    scroll.setFrameShape(QScrollArea.NoFrame)
    scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
    scroll.setWidget(cuerpo)
    fila = QHBoxLayout()
    for i, b in enumerate(acciones):
        fila.addWidget(b, 2 if i == 0 else 1)
    panel = QWidget()
    lp = QVBoxLayout(panel)
    lp.setContentsMargins(0, 0, 0, 0)
    sub = QLabel(html.escape(subtitulo))
    sub.setTextFormat(Qt.RichText)
    sub.setStyleSheet("color: #64738a; font-size: 12px; padding: 2px 4px 6px 4px;")
    sub.setWordWrap(True)
    lp.addWidget(sub)
    lp.addWidget(scroll, 1)
    lp.addLayout(fila)
    panel.setFixedWidth(ANCHO_PANEL_FORMULARIO)  # mismo ancho en todas las pestañas: nada salta al cambiar
    return panel


class PaginaTipologia:
    """Mixin (ver el docstring del módulo). Se usa como ``class X(PaginaTipologia, FormularioBase)``."""

    TITULO = ""
    SUBTITULO = ""
    ARCHIVO = "memoria"
    TARJETAS: dict[str, tuple[str, str]] = {}  # clave -> (leyenda, ayuda); la primera va destacada

    # ------------------------------------------------------------------ a definir por la página
    def casos_3d(self, r) -> list[str]:
        return ["—"]

    def escena_3d(self, r, caso: str) -> Escena:
        return Escena(aviso="Sin modelo 3D para esta tipología.")

    def tarjetas_de(self, r) -> dict[str, tuple[str, str]]:
        return {}

    def resultado_actual(self):
        return getattr(self, "_ultimo", None)

    # ------------------------------------------------------------------ armado
    def seccion(self, titulo: str, abierta: bool = True) -> Seccion:
        if not hasattr(self, "_secciones"):
            self._secciones: list[Seccion] = []
        s = Seccion(len(self._secciones) + 1, titulo, abierta)
        self._secciones.append(s)
        return s

    def armar_pagina(self, resultados: QTabWidget, memoria: QWidget) -> None:
        """Arma el layout completo: panel izquierdo con las secciones, tarjetas, pestaña «Modelo 3D» primero y la
        memoria al final. ``resultados`` es el QTabWidget de la página con sus pestañas propias."""
        pdf = QPushButton("Exportar PDF…")
        pdf.setObjectName("primaryButton")
        pdf.setCursor(Qt.PointingHandCursor)
        pdf.clicked.connect(self.exportar_pdf)
        texto = QPushButton("Exportar texto…")
        texto.clicked.connect(self.exportar_texto)
        restablecer = QPushButton("Restablecer")
        restablecer.setToolTip("Vuelve a los valores por defecto")
        restablecer.clicked.connect(self.restablecer)
        panel = panel_formulario(self.SUBTITULO, self._secciones, [pdf, texto, restablecer])

        self.vista = VistaModelo()
        resultados.insertTab(0, self.vista, "Modelo 3D")
        i = resultados.indexOf(memoria)
        if i >= 0:
            resultados.setTabText(i, "Memoria de cálculo")
        resultados.setCurrentIndex(0)

        self.tarjetas = {clave: TarjetaResultado(leyenda, ayuda, j == 0)
                         for j, (clave, (leyenda, ayuda)) in enumerate(self.TARJETAS.items())}
        fila = QHBoxLayout()
        fila.setSpacing(8)
        for t in self.tarjetas.values():
            fila.addWidget(t, 1)
        derecha = QWidget()
        ld = QVBoxLayout(derecha)
        ld.setContentsMargins(6, 0, 0, 0)
        if self.tarjetas:
            ld.addLayout(fila)
        ld.addWidget(resultados, 1)

        layout = QHBoxLayout(self)
        layout.addWidget(panel)
        layout.addWidget(derecha, 1)

    def renumerar(self) -> None:
        """Numera de corrido solo las secciones visibles (las que dependen del modo se ocultan)."""
        n = 0
        for s in getattr(self, "_secciones", []):
            if not s.isHidden():
                n += 1
                s.numerar(n)

    def al_actualizar(self, r) -> None:
        """Refresca tarjetas, modelo 3D y numeración de secciones visibles."""
        self.renumerar()
        if not hasattr(self, "vista"):
            return
        if r is None:
            for t in self.tarjetas.values():
                t.poner("—", "revisá los datos")
            self.vista.poner(["—"], None)
            self._figuras_memoria([], None, None)
            return
        valores = self.tarjetas_de(r)
        for clave, t in self.tarjetas.items():
            t.poner(*valores.get(clave, ("—", "")))
        self.vista.poner(self.casos_3d(r), lambda caso, r=r: self.escena_3d(r, caso))
        self._figuras_memoria(self.casos_3d(r), lambda caso, r=r: imagen_escena(self.escena_3d(r, caso)),
                              self.paso_de_figura)

    def paso_de_figura(self, caso: str) -> str:
        """Texto del título del paso de la memoria donde va la figura de ese caso ('' = bloque de figuras del
        principio). Cada tipología lo redefine según los pasos de su memoria."""
        return ""

    def _figuras_memoria(self, casos, fabrica, destino) -> None:
        """La memoria guiada muestra los mismos modelos 3D que el visor (y que el PDF)."""
        memoria = getattr(self, "reporte", None)
        if hasattr(memoria, "poner_figuras"):
            memoria.poner_figuras(casos, fabrica, destino)

    # ------------------------------------------------------------------ PDF
    def datos_formulario(self) -> list[tuple[str, str]]:
        """(etiqueta, valor) de los campos visibles y habilitados de las secciones, para la portada del PDF."""
        datos = []
        for s in getattr(self, "_secciones", []):
            if s.isHidden():
                continue
            form = s.form
            for fila in range(form.rowCount()):
                etiqueta = form.itemAt(fila, QFormLayout.LabelRole)
                campo = form.itemAt(fila, QFormLayout.FieldRole) or form.itemAt(fila, QFormLayout.SpanningRole)
                w = campo.widget() if campo is not None else None
                if w is None or not w.isEnabled():
                    continue
                if isinstance(w, QCheckBox):
                    if w.isChecked():
                        datos.append((w.text(), "sí"))
                    continue
                texto = etiqueta.widget().text().replace("&&", "&") if etiqueta and etiqueta.widget() else ""
                if isinstance(w, QComboBox):
                    valor = w.currentText()
                elif isinstance(w, QLineEdit):
                    valor = w.text().strip()
                else:
                    continue
                if texto and valor and not valor.startswith("("):
                    datos.append((texto, valor))
        return datos

    def exportar_pdf(self) -> None:
        r = self.resultado_actual()
        if r is None:
            QMessageBox.information(self, "Exportar", "Completá datos válidos antes de exportar.")
            return
        proyecto = pedir_datos_proyecto(self)
        if proyecto is None:
            return
        ruta, _ = QFileDialog.getSaveFileName(self, "Exportar memoria de cálculo",
                                              f"{self.ARCHIVO}_{date.today().isoformat()}.pdf",
                                              "Documento PDF (*.pdf)")
        if not ruta:
            return
        try:
            self.generar_pdf(ruta, proyecto)
        except OSError as exc:
            QMessageBox.critical(self, "No se pudo guardar el PDF", str(exc))
            return
        QMessageBox.information(self, "Memoria exportada", f"Se guardó la memoria de cálculo en:\n{ruta}")

    def memoria_comun(self, proyecto: DatosProyecto | None = None):
        """Memoria de la tipología en el formato común, con las vistas 3D en su paso (None sin cálculo)."""
        r = self.resultado_actual()
        if r is None:
            return None
        casos = self.casos_3d(r)
        imagenes = [(caso if caso != "—" else "", renderizar(self.escena_3d(r, caso))) for caso in casos]
        resultados = [(html.unescape(t.leyenda.text()), html.unescape(t.valor.text())) for t in self.tarjetas.values()]
        return memoria_comun.memoria_de_texto(
            self.TITULO, self.reporte.toPlainText(), self.datos_formulario(), resultados, proyecto, imagenes,
            [self.paso_de_figura(caso) for caso in casos],
            "Vistas esquemáticas: flechas normales a cada cara, de largo proporcional a |p| (la presión llega a la "
            "cara, la succión sale de ella). Valores en " + un.actual() + " salvo indicación.")

    def generar_pdf(self, ruta: str, proyecto: DatosProyecto | None = None) -> None:
        """PDF por el motor común de la plataforma (el mismo contenido que el Word y el texto)."""
        from ingro_brand.memoria import exportar_pdf
        exportar_pdf(self.memoria_comun(proyecto), ruta)
