"""Pestaña "Cargas" (PySide6) — primera pieza migrada de `fundar/ui/app.py`
(Tkinter). Mismo alcance funcional que la pestaña original: coeficientes de
combinación (A.4.3), alta/edición de hipótesis de carga y visualización en
vivo de las combinaciones generadas.

El resto de los datos de la fundación (geometría, materiales, suelo, tronco
— pestaña "Geometría y datos" en la versión Tkinter, todavía no migrada acá)
se completa con los valores por defecto de
`fundar.ui.controlador.campos_por_defecto()` para poder calcular igual desde
esta sola pestaña mientras avanza la migración — ver
ESTADO_MIGRACION_PYSIDE6.md.
"""

from __future__ import annotations

from PySide6.QtCore import Qt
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
    QTableWidget,
    QTableWidgetItem,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from ...ui import controlador as ctrl

_COLS_HIP = ("tipo", "nombre", "Rx", "Ry", "Rz", "Mx", "My", "Mz")
_TIPOS_ACCION = ["D", "L", "Lr", "W", "E", "S", "R", "H", "F", "T"]
_COLS_COMBOS = ("Combinación", "Tipo", "N [Ton]", "Vx [Ton]", "Vy [Ton]",
                "Mx [Ton·m]", "My [Ton·m]")

OK = "#15803d"
MAL = "#b91c1c"
MUTED = "#6b7280"

AVISO_DATOS_POR_DEFECTO = (
    "Vista en migración: el cálculo usa geometría, materiales y suelo POR DEFECTO "
    "(la pestaña «Geometría y datos» todavía no existe acá). El resultado "
    "VERIFICA / NO VERIFICA no corresponde a tu fundación. Para un cálculo real "
    "usá la versión completa: python run_ui.py."
)


class CargasPage(QWidget):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._coef_editable = False
        layout = QVBoxLayout(self)

        layout.addWidget(self._build_aviso_datos_por_defecto())
        layout.addWidget(self._build_coeficientes())
        layout.addWidget(self._build_hipotesis(), stretch=1)
        layout.addWidget(self._build_combos(), stretch=1)
        layout.addLayout(self._build_barra_calculo())

        self._precargar_defecto()

    # ---- Aviso: geometría y suelo por defecto -----------------------------
    def _build_aviso_datos_por_defecto(self) -> QLabel:
        aviso = QLabel(AVISO_DATOS_POR_DEFECTO)
        aviso.setWordWrap(True)
        aviso.setStyleSheet(
            "background: #fef3c7; color: #92400e; border: 1px solid #f59e0b; "
            "border-radius: 6px; padding: 8px; font-weight: bold;")
        return aviso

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
        self._fw.addItems(["1.6", "1.5"])
        fila.addWidget(self._fw)

        fila.addSpacing(16)
        self._industrial = QCheckBox("Combinación industrial (A.4.3-7)")
        fila.addWidget(self._industrial)
        fila.addStretch()

        self._btn_editar = QPushButton("Editar coeficientes")
        self._btn_editar.clicked.connect(self._toggle_coef)
        fila.addWidget(self._btn_editar)

        btn_restaurar = QPushButton("Restaurar según CIRSOC")
        btn_restaurar.clicked.connect(self._restaurar_cirsoc)
        fila.addWidget(btn_restaurar)

        vbox = QVBoxLayout(box)
        vbox.addLayout(fila)
        self._set_coef_editable(False)
        return box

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
        self._tabla_hip.setCellWidget(n, 0, combo)
        for j, clave in enumerate(_COLS_HIP[1:], start=1):
            self._tabla_hip.setItem(n, j, QTableWidgetItem(str(fila.get(clave, ""))))

    def _quitar_fila_hip(self) -> None:
        filas = sorted({idx.row() for idx in self._tabla_hip.selectedIndexes()}, reverse=True)
        for fila in filas:
            self._tabla_hip.removeRow(fila)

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

    def _precargar_defecto(self) -> None:
        for fila in ctrl.hipotesis_por_defecto():
            self._agregar_fila_hip(fila)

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
        filas_hip = self._leer_hipotesis()
        campos = ctrl.campos_por_defecto()
        campos.update(self._campos_coeficientes())
        try:
            resultado, combos = ctrl.calcular_desde_hipotesis(campos, filas_hip)
        except ctrl.EntradaInvalida as exc:
            self._estado.setText("Datos incompletos")
            self._estado.setStyleSheet(f"color: {MUTED}; font-weight: bold; font-size: 13px;")
            QMessageBox.warning(self, "Datos inválidos", str(exc))
            return
        except Exception as exc:  # noqa: BLE001 — se muestra tal cual al usuario
            self._estado.setText("Error de cálculo")
            self._estado.setStyleSheet(f"color: {MAL}; font-weight: bold; font-size: 13px;")
            QMessageBox.critical(self, "Error al calcular", str(exc))
            return

        self._mostrar_combos(combos)
        if resultado.verifica:
            self._estado.setText("✔ VERIFICA (con la geometría por defecto)")
            self._estado.setStyleSheet(f"color: {OK}; font-weight: bold; font-size: 13px;")
        else:
            n_falla = sum(1 for v in resultado.verificaciones if not v.estado.value == "VERIFICA")
            self._estado.setText(
                f"✘ NO VERIFICA ({n_falla} verificación/es) (con la geometría por defecto)")
            self._estado.setStyleSheet(f"color: {MAL}; font-weight: bold; font-size: 13px;")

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
