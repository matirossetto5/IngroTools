"""Pestaña "Cargas" (PySide6) — migrada de `fundar/ui/app.py` (Tkinter). Mismo
alcance funcional: coeficientes de combinación (A.4.3), alta/edición de hipótesis
de carga y visualización en vivo de las combinaciones generadas.

Lee y escribe el `EstadoFundacion` compartido: las hipótesis y los coeficientes
viven en el estado, y el cálculo usa los datos REALES cargados en «Geometría y
datos» (ya no se usan valores por defecto). Cualquier edición reagenda el recálculo
automático; el botón «Calcular» lo fuerza y avisa si faltan datos.
"""

from __future__ import annotations

from PySide6.QtCore import QSignalBlocker, Qt
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMessageBox,
    QPushButton,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from ... import controlador as ctrl
from ..esquema_cargas import EsquemaCargasWidget
from ..estado import ERROR, FALLA, OK, EstadoFundacion

_COLS_HIP = ("tipo", "nombre", "Rx", "Ry", "Rz", "Mx", "My", "Mz")
_TIPOS_ACCION = ["D", "L", "Lr", "W", "E", "S", "R", "H", "F", "T"]
_COLS_COMBOS = ("Combinación", "Tipo", "N [Ton]", "Vx [Ton]", "Vy [Ton]",
                "Mx [Ton·m]", "My [Ton·m]")

OK_COLOR = "#15803d"
MAL = "#b91c1c"
MUTED = "#6b7280"

class CargasPage(QWidget):
    def __init__(self, estado: EstadoFundacion | None = None,
                 parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._estado_fundacion = estado or EstadoFundacion()
        self._coef_editable = False
        self._poblando = False        # evita que repoblar la tabla re-escriba el estado
        izquierda = QWidget()
        layout = QVBoxLayout(izquierda)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self._build_coeficientes())
        layout.addWidget(self._build_hipotesis(), stretch=1)
        layout.addWidget(self._build_combos(), stretch=1)
        layout.addLayout(self._build_barra_calculo())

        # A la derecha, el esquema de las cargas pésimas aplicadas (mismo dibujo del PDF).
        derecha = QGroupBox("Cargas pésimas aplicadas")
        d = QVBoxLayout(derecha)
        self.esquema_cargas = EsquemaCargasWidget(self._estado_fundacion)
        d.addWidget(self.esquema_cargas)

        divisor = QSplitter(Qt.Horizontal)
        divisor.addWidget(izquierda)
        divisor.addWidget(derecha)
        divisor.setStretchFactor(0, 1)
        divisor.setStretchFactor(1, 1)
        divisor.setSizes([620, 620])
        raiz = QVBoxLayout(self)
        raiz.addWidget(divisor)

        self._poblar_desde_estado()
        self._estado_fundacion.datos_reemplazados.connect(self._poblar_desde_estado)
        self._estado_fundacion.resultado_cambiado.connect(self._on_resultado)
        self._on_resultado()

    # ---- Coeficientes de combinación (A.4.3) ---------------------------
    def _build_coeficientes(self) -> QGroupBox:
        box = QGroupBox("Factores de combinación (A.4.3)")
        fila = QHBoxLayout()

        fila.addWidget(QLabel("f₁ (sobrecarga L)"))
        self._f1 = QComboBox()
        self._f1.addItems(["0.5", "1.0"])
        fila.addWidget(self._f1)

        fila.addSpacing(16)
        fila.addWidget(QLabel("f₂ (nieve)"))
        self._f2 = QComboBox()
        self._f2.addItems(["0.2", "0.7"])
        fila.addWidget(self._f2)

        fila.addSpacing(16)
        fila.addWidget(QLabel("factor viento"))
        self._fw = QComboBox()
        self._fw.addItems(["1.6", "1.5", "1.0"])
        fila.addWidget(self._fw)

        fila.addSpacing(16)
        self._industrial = QCheckBox("Combinación industrial (A.4.3-7)")
        fila.addWidget(self._industrial)
        fila.addStretch()

        # Los botones van en una segunda fila: una sola fila obligaba a un ancho mínimo
        # enorme y le dejaba casi sin lugar al esquema de cargas del costado.
        fila_botones = QHBoxLayout()
        self._btn_editar = QPushButton("Editar coeficientes")
        self._btn_editar.clicked.connect(self._toggle_coef)
        fila_botones.addWidget(self._btn_editar)

        btn_restaurar = QPushButton("Restaurar según CIRSOC")
        btn_restaurar.clicked.connect(self._restaurar_cirsoc)
        fila_botones.addWidget(btn_restaurar)
        fila_botones.addStretch()

        for combo in (self._f1, self._f2, self._fw):
            combo.currentTextChanged.connect(self._coeficientes_a_estado)
        self._industrial.toggled.connect(self._coeficientes_a_estado)

        vbox = QVBoxLayout(box)
        vbox.addLayout(fila)
        vbox.addLayout(fila_botones)
        self._set_coef_editable(False)
        return box

    def _coeficientes_a_estado(self, *_args) -> None:
        if self._poblando:
            return
        self._estado_fundacion.set_campos(**self._campos_coeficientes())

    def _set_coef_editable(self, editable: bool) -> None:
        self._coef_editable = editable
        for combo in (self._f1, self._f2, self._fw):
            combo.setEnabled(editable)
        self._industrial.setEnabled(editable)
        self._btn_editar.setText("Bloquear coeficientes" if editable else "Editar coeficientes")

    def _toggle_coef(self) -> None:
        self._set_coef_editable(not self._coef_editable)

    def _restaurar_cirsoc(self) -> None:
        self._f1.setCurrentText("0.5")
        self._f2.setCurrentText("0.2")
        self._fw.setCurrentText("1.6")
        self._industrial.setChecked(False)

    # ---- Hipótesis de carga --------------------------------------------
    def _build_hipotesis(self) -> QGroupBox:
        box = QGroupBox("Hipótesis de carga")
        vbox = QVBoxLayout(box)
        vbox.addWidget(QLabel(
            "Unidades: Ton y Ton·m  ·  Rz(−) = compresión, Rz(+) = tracción / levantamiento"))

        self._tabla_hip = QTableWidget(0, len(_COLS_HIP))
        self._tabla_hip.setHorizontalHeaderLabels(
            ["Tipo", "Nombre", "Rx", "Ry", "Rz", "Mx", "My", "Mz"])
        self._tabla_hip.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        self._tabla_hip.setSelectionBehavior(QAbstractItemView.SelectRows)
        self._tabla_hip.itemChanged.connect(self._hipotesis_a_estado)
        vbox.addWidget(self._tabla_hip)

        fila_botones = QHBoxLayout()
        btn_agregar = QPushButton("+  Agregar hipótesis")
        btn_agregar.clicked.connect(lambda: self._agregar_fila_hip())
        fila_botones.addWidget(btn_agregar)
        btn_quitar = QPushButton("Quitar seleccionada")
        btn_quitar.clicked.connect(self._quitar_fila_hip)
        fila_botones.addWidget(btn_quitar)
        fila_botones.addStretch()
        vbox.addLayout(fila_botones)
        return box

    def _agregar_fila_hip(self, fila: dict | None = None) -> None:
        n = self._tabla_hip.rowCount()
        self._tabla_hip.insertRow(n)
        fila = fila or {"tipo": "D", "nombre": f"H{n + 1}",
                        "Rx": "0", "Ry": "0", "Rz": "0", "Mx": "0", "My": "0", "Mz": "0"}
        combo = QComboBox()
        combo.addItems(_TIPOS_ACCION)
        combo.setCurrentText(fila.get("tipo", "D"))
        combo.currentTextChanged.connect(self._hipotesis_a_estado)
        self._tabla_hip.setCellWidget(n, 0, combo)
        for j, clave in enumerate(_COLS_HIP[1:], start=1):
            self._tabla_hip.setItem(n, j, QTableWidgetItem(str(fila.get(clave, ""))))
        self._hipotesis_a_estado()

    def _quitar_fila_hip(self) -> None:
        filas = sorted({idx.row() for idx in self._tabla_hip.selectedIndexes()}, reverse=True)
        for fila in filas:
            self._tabla_hip.removeRow(fila)
        self._hipotesis_a_estado()

    def _hipotesis_a_estado(self, *_args) -> None:
        if self._poblando:
            return
        self._estado_fundacion.set_hipotesis(self._leer_hipotesis())

    def _leer_hipotesis(self) -> list[dict]:
        filas = []
        for i in range(self._tabla_hip.rowCount()):
            combo = self._tabla_hip.cellWidget(i, 0)
            fila = {"tipo": combo.currentText() if combo is not None else "D"}
            for j, clave in enumerate(_COLS_HIP[1:], start=1):
                item = self._tabla_hip.item(i, j)
                fila[clave] = item.text() if item is not None else ""
            filas.append(fila)
        return filas

    def _poblar_desde_estado(self) -> None:
        """Vuelca coeficientes e hipótesis del estado a los widgets."""
        e = self._estado_fundacion
        self._poblando = True
        try:
            for combo, clave, defecto in ((self._f1, "f1", "0.5"), (self._f2, "f2", "0.2"),
                                          (self._fw, "factor_viento", "1.6")):
                with QSignalBlocker(combo):
                    combo.setCurrentText(str(e.campos.get(clave, defecto)))
            with QSignalBlocker(self._industrial):
                self._industrial.setChecked(bool(e.campos.get("incluir_industrial", False)))
            self._tabla_hip.setRowCount(0)
            for fila in e.hipotesis:
                self._agregar_fila_hip(fila)
        finally:
            self._poblando = False

    # ---- Combinaciones generadas (solo lectura) -------------------------
    def _build_combos(self) -> QGroupBox:
        box = QGroupBox("Combinaciones generadas")
        vbox = QVBoxLayout(box)
        vbox.addWidget(QLabel(
            "Unidades: Ton y Ton·m  ·  N(+) = compresión, N(−) = tracción / levantamiento"))
        self._tabla_combos = QTableWidget(0, len(_COLS_COMBOS))
        self._tabla_combos.setHorizontalHeaderLabels(list(_COLS_COMBOS))
        self._tabla_combos.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self._tabla_combos.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        for columna in range(1, len(_COLS_COMBOS)):
            self._tabla_combos.horizontalHeader().setSectionResizeMode(
                columna, QHeaderView.ResizeToContents)
        vbox.addWidget(self._tabla_combos)
        return box

    # ---- Cálculo ----------------------------------------------------------
    def _build_barra_calculo(self) -> QHBoxLayout:
        fila = QHBoxLayout()
        btn = QPushButton("Calcular")
        btn.clicked.connect(self._calcular)
        fila.addWidget(btn)
        self._estado = QLabel("— sin calcular —")
        self._estado.setStyleSheet(f"color: {MUTED}; font-weight: bold; font-size: 13px;")
        fila.addWidget(self._estado)
        fila.addStretch()
        return fila

    def _campos_coeficientes(self) -> dict:
        return {
            "f1": self._f1.currentText(),
            "f2": self._f2.currentText(),
            "factor_viento": self._fw.currentText(),
            "incluir_industrial": self._industrial.isChecked(),
        }

    def _calcular(self) -> None:
        """Fuerza el recálculo ya y avisa con un diálogo si faltan datos."""
        e = self._estado_fundacion
        if e.recalcular():
            return
        if e.nivel_estado == ERROR:
            QMessageBox.critical(self, "Error al calcular", e.mensaje)
        else:
            QMessageBox.warning(self, "Datos inválidos", e.mensaje)

    def _on_resultado(self) -> None:
        e = self._estado_fundacion
        color = {OK: OK_COLOR, FALLA: MAL, ERROR: MAL}.get(e.nivel_estado, MUTED)
        texto = e.texto_estado or "— sin calcular —"
        if e.nivel_estado == FALLA and e.resultado is not None:
            n_falla = sum(1 for v in e.resultado.verificaciones if v.estado.value != "VERIFICA")
            texto = f"{texto} ({n_falla} verificación/es)"
        self._estado.setText(texto)
        self._estado.setStyleSheet(f"color: {color}; font-weight: bold; font-size: 13px;")
        self._mostrar_combos(e.combos)

    def _mostrar_combos(self, combos) -> None:
        self._tabla_combos.setRowCount(0)
        for combo in combos:
            fila = self._tabla_combos.rowCount()
            self._tabla_combos.insertRow(fila)
            tipo = "Servicio" if combo.tipo.name == "SERVICIO" else "Última"
            from ...core.unidades import desde_canonico
            valores = [
                combo.nombre, tipo,
                f"{desde_canonico(combo.N, 'tonf', 'fuerza'):.2f}",
                f"{desde_canonico(combo.Vx, 'tonf', 'fuerza'):.2f}",
                f"{desde_canonico(combo.Vy, 'tonf', 'fuerza'):.2f}",
                f"{desde_canonico(combo.Mx, 'tonf.m', 'momento'):.2f}",
                f"{desde_canonico(combo.My, 'tonf.m', 'momento'):.2f}",
            ]
            for j, valor in enumerate(valores):
                item = QTableWidgetItem(valor)
                if j > 1:
                    item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
                self._tabla_combos.setItem(fila, j, item)
