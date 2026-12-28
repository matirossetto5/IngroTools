"""Panel «Obras» del tablero: elegir o crear una obra y ver sus archivos por herramienta.

Con una obra elegida, las herramientas se abren dentro de ella (ver `ingro_brand.obras`): la barra de
identificación viene cargada con los datos de la obra y Guardar/Exportar proponen su carpeta."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QSettings, Qt, QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ingro_brand import obras

_CLAVE_OBRA = "obra_actual"


class DialogoObra(QDialog):
    """Datos de una obra (los mismos campos que la barra de identificación de las herramientas)."""

    def __init__(self, parent: QWidget | None, titulo: str, datos: dict[str, str] | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle(titulo)
        datos = datos or {"Revisión": "0"}
        form = QFormLayout()
        self.campos: dict[str, QLineEdit] = {}
        for campo in obras.CAMPOS:
            edit = QLineEdit(datos.get(campo, ""))
            self.campos[campo] = edit
            form.addRow(campo + ":", edit)
        self.campos["Obra"].setPlaceholderText("Nombre de la obra (también es el nombre de la carpeta)")
        botones = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        botones.accepted.connect(self._aceptar)
        botones.rejected.connect(self.reject)
        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(botones)
        self.resize(460, self.sizeHint().height())

    def datos(self) -> dict[str, str]:
        return {campo: edit.text().strip() for campo, edit in self.campos.items()}

    def _aceptar(self) -> None:
        if not self.campos["Obra"].text().strip():
            QMessageBox.warning(self, "Falta el nombre", "Escribí el nombre de la obra.")
            self.campos["Obra"].setFocus()
            return
        self.accept()


class PanelObras(QFrame):
    """Selector de obra + archivos de la obra. Emite `obra_cambiada` con la obra elegida (o None) y `archivo_pedido`
    (carpeta de la herramienta, ruta) al hacer doble clic en un archivo de datos (.json)."""

    obra_cambiada = Signal(object)
    archivo_pedido = Signal(str, object)

    def __init__(self, parent: QWidget | None = None, settings: QSettings | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("obrasPanel")
        self._settings = settings if settings is not None else QSettings("Ingroma", "IngroTools")

        titulo = QLabel("Obra")
        titulo.setObjectName("sectionTitle")
        self.combo = QComboBox()
        self.combo.setMinimumWidth(320)
        self.combo.currentIndexChanged.connect(self._al_elegir)
        self.boton_nueva = QPushButton("Nueva obra…")
        self.boton_nueva.clicked.connect(self.nueva_obra)
        self.boton_datos = QPushButton("Datos de la obra…")
        self.boton_datos.clicked.connect(self.editar_obra)
        self.boton_carpeta = QPushButton("Abrir carpeta")
        self.boton_carpeta.clicked.connect(self.abrir_carpeta)
        fila = QHBoxLayout()
        fila.setSpacing(8)
        fila.addWidget(titulo)
        fila.addWidget(self.combo, 1)
        for boton in (self.boton_nueva, self.boton_datos, self.boton_carpeta):
            fila.addWidget(boton)

        self.ayuda = QLabel()
        self.ayuda.setObjectName("pageSubheader")
        self.ayuda.setWordWrap(True)

        self.archivos = QTreeWidget()
        self.archivos.setHeaderLabels(["Archivo", "Modificado"])
        self.archivos.setRootIsDecorated(True)
        self.archivos.setMinimumHeight(150)
        self.archivos.setMaximumHeight(240)
        self.archivos.header().setStretchLastSection(False)
        self.archivos.header().setSectionResizeMode(0, self.archivos.header().ResizeMode.Stretch)
        self.archivos.header().setSectionResizeMode(1, self.archivos.header().ResizeMode.ResizeToContents)
        self.archivos.itemDoubleClicked.connect(self._abrir_item)
        self.archivos.setToolTip("Doble clic: los datos (.json) se abren en su herramienta; el resto, con el programa "
                                 "de siempre")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 16, 24, 4)
        layout.setSpacing(6)
        layout.addLayout(fila)
        layout.addWidget(self.ayuda)
        layout.addWidget(self.archivos)

        self.recargar(seleccionar=self._settings.value(_CLAVE_OBRA, "", str) or None)

    # ------------------------------------------------------------------ estado
    def obra(self) -> obras.Obra | None:
        carpeta = self.combo.currentData()
        return obras.leer(carpeta) if carpeta else None

    def recargar(self, seleccionar: str | None = None) -> None:
        """Vuelve a leer las obras de la carpeta raíz; conserva la elegida (o elige `seleccionar`)."""
        objetivo = seleccionar if seleccionar is not None else self.combo.currentData()
        self.combo.blockSignals(True)
        self.combo.clear()
        self.combo.addItem("Sin obra (archivos sueltos)", None)
        for obra in obras.listar():
            self.combo.addItem(obra.nombre, str(obra.carpeta))
        indice = self.combo.findData(str(objetivo)) if objetivo else 0
        self.combo.setCurrentIndex(max(indice, 0))
        self.combo.blockSignals(False)
        self._al_elegir()

    def _al_elegir(self, *_args) -> None:
        obra = self.obra()
        self._settings.setValue(_CLAVE_OBRA, str(obra.carpeta) if obra else "")
        for boton in (self.boton_datos, self.boton_carpeta):
            boton.setEnabled(obra is not None)
        self.archivos.setVisible(obra is not None)
        if obra is None:
            self.ayuda.setText(
                "Elegí o creá una obra para guardar todo lo de un proyecto en una misma carpeta "
                f"({obras.carpeta_raiz()}). Sin obra, cada herramienta guarda donde le indiques.")
        else:
            self.ayuda.setText(
                f"Las herramientas que abras ahora trabajan en «{obra.nombre}»: traen cargados los datos de la "
                f"obra y guardan y exportan en {obra.carpeta}.")
        self.actualizar_archivos()
        self.obra_cambiada.emit(obra)

    def actualizar_archivos(self) -> None:
        self.archivos.clear()
        obra = self.obra()
        if obra is None:
            return
        por_herramienta = obra.archivos()
        if not por_herramienta:
            vacio = QTreeWidgetItem(["Todavía no hay archivos. Abrí una herramienta y guardá o exportá.", ""])
            vacio.setFlags(Qt.ItemIsEnabled)
            self.archivos.addTopLevelItem(vacio)
            return
        for herramienta, archivos in por_herramienta.items():
            grupo = QTreeWidgetItem([f"{herramienta} ({len(archivos)})", ""])
            grupo.setData(0, Qt.UserRole, str(obra.carpeta / herramienta))
            for archivo in archivos:
                fecha = datetime.fromtimestamp(archivo.stat().st_mtime).strftime("%d/%m/%Y %H:%M")
                hijo = QTreeWidgetItem([str(archivo.relative_to(obra.carpeta / herramienta)), fecha])
                hijo.setData(0, Qt.UserRole, str(archivo))
                hijo.setToolTip(0, str(archivo))
                grupo.addChild(hijo)
            self.archivos.addTopLevelItem(grupo)
            grupo.setExpanded(True)

    # ------------------------------------------------------------------ acciones
    def nueva_obra(self) -> obras.Obra | None:
        dialogo = DialogoObra(self, "Nueva obra")
        if dialogo.exec() != QDialog.Accepted:
            return None
        try:
            obra = obras.crear(dialogo.datos())
        except (OSError, ValueError) as exc:
            QMessageBox.critical(self, "No se pudo crear la obra", str(exc))
            return None
        self.recargar(seleccionar=str(obra.carpeta))
        return obra

    def editar_obra(self) -> None:
        obra = self.obra()
        if obra is None:
            return
        dialogo = DialogoObra(self, "Datos de la obra", obra.datos)
        if dialogo.exec() != QDialog.Accepted:
            return
        obra.datos = dialogo.datos()
        try:
            obra.guardar()
        except OSError as exc:
            QMessageBox.critical(self, "No se pudieron guardar los datos", str(exc))
            return
        self.recargar()

    def abrir_carpeta(self) -> None:
        obra = self.obra()
        if obra is not None:
            _abrir(obra.carpeta)

    def _abrir_item(self, item: QTreeWidgetItem, _columna: int = 0) -> None:
        texto = item.data(0, Qt.UserRole)
        if not texto:
            return
        ruta, grupo = Path(texto), item.parent()
        if grupo is not None and ruta.suffix.lower() == ".json":
            self.archivo_pedido.emit(Path(grupo.data(0, Qt.UserRole)).name, ruta)
        else:
            _abrir(ruta)


def _abrir(ruta: Path) -> bool:
    return QDesktopServices.openUrl(QUrl.fromLocalFile(str(ruta)))
