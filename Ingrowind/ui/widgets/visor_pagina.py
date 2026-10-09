"""Visor de páginas del reglamento (imagen con zoom y navegación) y los helpers para abrirlo."""

from __future__ import annotations

from typing import Callable

from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from .. import reglamento
from ..citas import Cita


class VisorPagina(QDialog):
    """Muestra la página `pagina` del PDF; ◀ ▶ recorren las vecinas (útil si el índice cae una página antes o después)."""

    def __init__(self, titulo: str, pagina: int, parent: QWidget | None = None, *,
                 renderizar: Callable[[int], bytes] = reglamento.renderizar_pagina, total: int | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle(titulo)
        self.resize(900, 1000)
        self._renderizar = renderizar
        self._total = total
        self.pagina = pagina
        self._pix = QPixmap()
        self._zoom = 0.7
        self._lbl = QLabel()
        self._lbl.setAlignment(Qt.AlignCenter)
        scroll = QScrollArea()
        scroll.setWidget(self._lbl)
        scroll.setWidgetResizable(False)
        self._etiqueta = QLabel()
        botones = QHBoxLayout()
        for texto, slot in (("◀ Anterior", lambda: self.ir_a(self.pagina - 1)),
                            ("Siguiente ▶", lambda: self.ir_a(self.pagina + 1)),
                            ("Acercar +", lambda: self._escalar(1.25)), ("Alejar −", lambda: self._escalar(0.8))):
            b = QPushButton(texto)
            b.clicked.connect(lambda _=False, s=slot: s())
            botones.addWidget(b)
        botones.addWidget(self._etiqueta)
        botones.addStretch(1)
        layout = QVBoxLayout(self)
        layout.addLayout(botones)
        layout.addWidget(scroll, 1)
        self.ir_a(pagina)

    def ir_a(self, pagina: int) -> None:
        if pagina < 1 or (self._total is not None and pagina > self._total):
            return
        try:
            png = self._renderizar(pagina)
        except Exception as exc:  # noqa: BLE001 -- página inexistente o PDF ilegible: se informa y se queda donde estaba
            QMessageBox.critical(self, "No se pudo leer la página", str(exc))
            return
        self.pagina = pagina
        self._pix = QPixmap()
        self._pix.loadFromData(png)
        self._etiqueta.setText(f"  Página {pagina}" + (f" de {self._total}" if self._total else ""))
        self._escalar(1.0)

    def _escalar(self, factor: float) -> None:
        self._zoom = max(0.1, min(4.0, self._zoom * factor))
        p = self._pix.scaledToWidth(max(1, int(self._pix.width() * self._zoom)), Qt.SmoothTransformation)
        self._lbl.setPixmap(p)
        self._lbl.resize(p.size())


def abrir_pagina(parent: QWidget | None, titulo: str, pagina: int) -> None:
    """Abre el visor en `pagina`; si falta el PDF o no se lee, avisa en vez de lanzar."""
    try:
        total = reglamento.total_paginas()
    except Exception as exc:  # noqa: BLE001
        mensaje = (f"No está el archivo:\n{reglamento.RUTA_REGLAMENTO}" if not reglamento.RUTA_REGLAMENTO.exists()
                   else str(exc))
        QMessageBox.critical(parent, "No se encontró el PDF" if not reglamento.RUTA_REGLAMENTO.exists()
                             else "No se pudo leer el PDF", mensaje)
        return
    VisorPagina(titulo, min(max(pagina, 1), total), parent, total=total).exec()


def abrir_cita(parent: QWidget | None, cita: Cita) -> None:
    """Abre la página del reglamento donde está la cita; avisa si no se puede ubicar."""
    try:
        pagina = reglamento.pagina_de_cita(cita)
    except FileNotFoundError as exc:
        QMessageBox.critical(parent, "No se encontró el PDF", str(exc))
        return
    except Exception as exc:  # noqa: BLE001
        QMessageBox.critical(parent, "No se pudo leer el PDF", str(exc))
        return
    if pagina is None:
        QMessageBox.information(
            parent, "Cita no ubicada",
            f"No pude ubicar «{cita.etiqueta}» en el PDF (si el epígrafe es una imagen, el índice no la ve).\n\n"
            "Podés abrir el reglamento completo, o cargar la página en ui/paginas_reglamento.json "
            f"(clave «{cita.clave}»).")
        return
    abrir_pagina(parent, f"CIRSOC 102-25 — {cita.etiqueta} (página {pagina})", pagina)
