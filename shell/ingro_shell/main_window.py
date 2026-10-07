from __future__ import annotations

import logging

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from ingro_brand import app_icon, wordmark_pixmap
from ingro_brand.flow_layout import FlowLayout
from ingro_shell.launcher import launch, read_log_tail
from ingro_shell.module_card import ModuleCard
from ingro_shell.modules import MODULES, ModuleInfo

logger = logging.getLogger(__name__)


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("INGROMA")
        self.setWindowIcon(app_icon())
        self.resize(1000, 700)
        self._processes = []  # referencias vivas, para que no las recolecte el GC

        central = QWidget()
        layout = QVBoxLayout(central)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self._build_brand_bar())
        layout.addWidget(self._build_board())
        self.setCentralWidget(central)

    def _build_brand_bar(self) -> QWidget:
        bar = QWidget()
        bar.setObjectName("brandBar")
        logo = QLabel()
        pixmap = wordmark_pixmap(26)
        if not pixmap.isNull():
            logo.setPixmap(pixmap)
        row = QHBoxLayout(bar)
        row.setContentsMargins(16, 10, 16, 10)
        row.addWidget(logo)
        row.addStretch()
        return bar

    def _build_board(self) -> QWidget:
        header = QLabel("Herramientas")
        header.setObjectName("pageHeader")
        subheader = QLabel("Elegí una herramienta para abrirla.")
        subheader.setObjectName("pageSubheader")

        board = QWidget()
        flow = FlowLayout(board, margin=0, h_spacing=16, v_spacing=16)
        for module in MODULES:
            card = ModuleCard(module)
            card.open_requested.connect(self._open_module)
            flow.addWidget(card)

        content = QWidget()
        content_layout = QVBoxLayout(content)
        content_layout.setContentsMargins(24, 20, 24, 24)
        content_layout.setSpacing(4)
        content_layout.addWidget(header)
        content_layout.addWidget(subheader)
        content_layout.addSpacing(12)
        content_layout.addWidget(board)
        content_layout.addStretch()

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(content)
        return scroll

    def _open_module(self, module: ModuleInfo) -> None:
        try:
            process = launch(module)
        except (FileNotFoundError, OSError) as exc:
            QMessageBox.critical(self, "No se pudo abrir", f"{module.name}: {exc}")
            return
        except Exception as exc:  # defensa en profundidad: un ModuleInfo mal
            # formado (p.ej. TypeError/AttributeError) no debe tumbar el shell.
            logger.exception("Error inesperado al abrir el módulo %s", module.name)
            QMessageBox.critical(self, "No se pudo abrir", f"{module.name}: {exc}")
            return
        # Antes de sumar el nuevo proceso, descartamos los que ya terminaron
        # para no acumular referencias muertas durante toda la vida de la app.
        self._processes = [p for p in self._processes if p.poll() is None]
        self._processes.append(process)
        # Si el módulo se cierra enseguida, algo falló al arrancar: se avisa
        # con el final de su log en vez de dejar el botón "sin hacer nada".
        QTimer.singleShot(3000, lambda: self._check_started(module, process))

    def _check_started(self, module: ModuleInfo, process) -> None:
        code = process.poll()
        if code is None or code == 0:
            return
        tail = read_log_tail(process.log_path) if hasattr(process, "log_path") else ""
        QMessageBox.critical(
            self,
            "El módulo se cerró al iniciar",
            f"{module.name} terminó con código {code}.\n\n{tail or '(sin salida de error)'}",
        )
