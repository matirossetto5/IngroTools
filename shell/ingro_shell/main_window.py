from __future__ import annotations

import logging
import subprocess
from pathlib import Path

from PySide6.QtCore import QEvent, Qt, QTimer, QUrl
from PySide6.QtGui import QDesktopServices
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
from ingro_brand.cierre import COD_VOLVER
from ingro_brand.flow_layout import FlowLayout
from ingro_brand.obras import nombre_carpeta
from ingro_shell.launcher import launch, log_path_for, read_log_tail
from ingro_shell.module_card import ModuleCard
from ingro_shell.obras_panel import PanelObras
from ingro_shell.modules import MODULES, ModuleInfo

logger = logging.getLogger(__name__)


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("INGROMA")
        self.setWindowIcon(app_icon())
        self.resize(1000, 700)
        self._processes: dict[str, subprocess.Popen] = {}  # id de módulo -> proceso vivo
        self._cards: dict[str, ModuleCard] = {}

        central = QWidget()
        layout = QVBoxLayout(central)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self._build_brand_bar())
        self.obras = PanelObras()
        self.obras.archivo_pedido.connect(self._abrir_archivo)
        layout.addWidget(self.obras)
        layout.addWidget(self._build_board(), 1)
        self.setCentralWidget(central)

        # Refresca el estado "En ejecución" de las tarjetas cuando un módulo se cierra, y se muestra si el módulo se
        # cerró con «← Tablero» (por eso el intervalo corto: es lo que tarda en volver).
        self._poll_timer = QTimer(self)
        self._poll_timer.setInterval(300)
        self._poll_timer.timeout.connect(self._refresh_running)
        self._poll_timer.start()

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
        subheader = QLabel("Elegí una herramienta para abrirla (dentro de la obra elegida arriba, si hay una).")
        subheader.setObjectName("pageSubheader")

        board = QWidget()
        flow = FlowLayout(board, margin=0, h_spacing=16, v_spacing=16)
        for module in MODULES:
            card = ModuleCard(module)
            card.open_requested.connect(self._open_module)
            card.log_requested.connect(self._open_log)
            card.set_log_available(log_path_for(module).exists())
            self._cards[module.id] = card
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

    def _abrir_archivo(self, herramienta: str, ruta: Path) -> None:
        """Doble clic en un archivo de datos de la obra: lo abre la herramienta que lo guardó."""
        module = next((m for m in MODULES if nombre_carpeta(m.name) == herramienta), None)
        if module is not None:
            self._open_module(module, ruta)

    def _open_module(self, module: ModuleInfo, archivo: Path | None = None) -> None:
        running = self._processes.get(module.id)
        if running is not None and running.poll() is None:
            QMessageBox.information(
                self, "Ya está abierto",
                f"{module.name} ya está en ejecución. Buscá su ventana en la barra de tareas.")
            return
        try:
            process = launch(module, self.obras.obra(), archivo)
        except (FileNotFoundError, OSError) as exc:
            QMessageBox.critical(self, "No se pudo abrir", f"{module.name}: {exc}")
            return
        except Exception as exc:  # defensa en profundidad: un ModuleInfo mal
            # formado (p.ej. TypeError/AttributeError) no debe tumbar el shell.
            logger.exception("Error inesperado al abrir el módulo %s", module.name)
            QMessageBox.critical(self, "No se pudo abrir", f"{module.name}: {exc}")
            return
        self._processes[module.id] = process
        self._cards[module.id].set_running(True)
        self._cards[module.id].set_log_available(True)
        # Si el módulo se cierra enseguida, algo falló al arrancar: se avisa
        # con el final de su log en vez de dejar el botón "sin hacer nada".
        QTimer.singleShot(3000, lambda: self._check_started(module, process))

    def _refresh_running(self) -> None:
        # Descarta los procesos que ya terminaron (sin acumular referencias muertas).
        for module_id, process in list(self._processes.items()):
            codigo = process.poll()
            if codigo is not None:
                del self._processes[module_id]
                self._cards[module_id].set_running(False)
                self.obras.actualizar_archivos()  # lo que haya guardado la herramienta al cerrarse
                if codigo == COD_VOLVER:
                    self._mostrarse()

    def _mostrarse(self) -> None:
        """Trae el tablero al frente (se pidió «← Tablero» desde una herramienta)."""
        self.setWindowState(self.windowState() & ~Qt.WindowMinimized)
        self.show()
        self.raise_()
        self.activateWindow()

    def changeEvent(self, event) -> None:
        # Al volver al tablero (desde una herramienta) se ven los archivos nuevos de la obra.
        super().changeEvent(event)
        if event.type() == QEvent.ActivationChange and self.isActiveWindow():
            self.obras.actualizar_archivos()

    def _open_log(self, module: ModuleInfo) -> None:
        path = log_path_for(module)
        if not path.exists() or not QDesktopServices.openUrl(QUrl.fromLocalFile(str(path))):
            QMessageBox.information(self, "Registro", f"Sin registro todavía para {module.name}.")

    def _check_started(self, module: ModuleInfo, process) -> None:
        code = process.poll()
        if code in (None, 0, COD_VOLVER):
            return
        tail = read_log_tail(process.log_path) if hasattr(process, "log_path") else ""
        QMessageBox.critical(
            self,
            "El módulo se cerró al iniciar",
            f"{module.name} terminó con código {code}.\n\n{tail or '(sin salida de error)'}",
        )
