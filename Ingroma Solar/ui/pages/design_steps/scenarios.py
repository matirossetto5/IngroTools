"""Escenarios guardados y comparador de alternativas panel/inversor."""

from __future__ import annotations

from contextlib import contextmanager
from typing import Any

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFont
from PySide6.QtWidgets import (
    QComboBox,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from engine.formatting import num_trim, read_number
from engine.reports.scenarios import scenario_comparison_table
from ui.pages.design_steps.common import (
    _CALC_ORDER,
    _COMPENSATION_LABELS,
    _step_intro,
)
from ui.widgets.data_table import ResultsTable
from ui.widgets.status_banner import STALE


def _mark_best(table: ResultsTable, best) -> None:
    """Resalta en verde el mejor valor de cada fila."""
    bold = QFont(table.font())
    bold.setBold(True)
    for r, columns in enumerate(best):
        for c in columns:
            item = table.item(r, c)
            item.setFont(bold)
            item.setForeground(QColor("#1f7a45"))
            item.setBackground(QColor("#e3f3e8"))


class ScenariosMixin:
    """Métodos del paso, mezclados en `DesignPage`."""

    def _build_scenarios_group(self) -> QGroupBox:
        group = QGroupBox("Escenarios para comparar")
        outer = QVBoxLayout(group)
        outer.addWidget(_step_intro(
            "Guardá el diseño actual con un nombre (p. ej. «Panel 550 W», «Con batería», «Techo al este») y probá "
            "otras alternativas: la tabla los compara lado a lado y marca en verde el mejor valor de cada fila. "
            "«Cargar y recalcular» vuelve a poner los datos de un escenario y recalcula dimensionamiento, "
            "simulación y economía."
        ))
        row = QHBoxLayout()
        self.scenario_name_input = QLineEdit()
        self.scenario_name_input.setPlaceholderText("Nombre del escenario (p. ej. «Panel 550 W»)")
        self.save_version_button = QPushButton("Guardar escenario")
        self.save_version_button.setObjectName("primaryButton")
        self.save_version_button.clicked.connect(self._save_version)
        self.recalculate_all_button = QPushButton("Recalcular todo")
        self.recalculate_all_button.setToolTip("Dimensionamiento, simulación y economía con los datos actuales.")
        self.recalculate_all_button.clicked.connect(self._recalculate_all)
        row.addWidget(self.scenario_name_input, stretch=1)
        row.addWidget(self.save_version_button)
        row.addWidget(self.recalculate_all_button)
        outer.addLayout(row)
        self.scenarios_empty_label = QLabel("Todavía no hay escenarios guardados para este proyecto.")
        self.scenarios_empty_label.setObjectName("mutedLabel")
        outer.addWidget(self.scenarios_empty_label)
        self.scenarios_table = ResultsTable()
        outer.addWidget(self.scenarios_table)
        pick_row = QHBoxLayout()
        self.scenario_selector = QComboBox()
        self.scenario_selector.setMinimumWidth(260)
        self.load_scenario_button = QPushButton("Cargar y recalcular")
        self.load_scenario_button.clicked.connect(self._load_selected_scenario)
        self.delete_scenario_button = QPushButton("Borrar")
        self.delete_scenario_button.clicked.connect(self._delete_selected_scenario)
        pick_row.addWidget(QLabel("Escenario:"))
        pick_row.addWidget(self.scenario_selector)
        pick_row.addWidget(self.load_scenario_button)
        pick_row.addWidget(self.delete_scenario_button)
        pick_row.addStretch()
        self.scenario_pick_row = QWidget()
        self.scenario_pick_row.setLayout(pick_row)
        outer.addWidget(self.scenario_pick_row)
        self._chain_after_sizing = False
        return group

    # --- comparador de alternativas (panel + inversor) ---------------------

    _MAX_ALTERNATIVES = 4

    def _build_alternatives_group(self) -> QGroupBox:
        group = QGroupBox("Comparador de alternativas (panel e inversor)")
        outer = QVBoxLayout(group)
        outer.addWidget(_step_intro(
            "Elegí un panel e inversor en el paso Catálogo y tocá «Agregar la selección actual»; repetí con otros "
            "(2 a 4). «Comparar» dimensiona, simula y calcula la economía de cada una con los mismos datos del "
            "proyecto (consumo, orientación, pérdidas, tarifa) y muestra kWh/kWp, inversión, TIR y LCOE lado a "
            "lado. Los costos por panel e inversor se pueden editar en la tabla: cada alternativa trae los que "
            "estaban cargados al agregarla. Al terminar, el diseño vuelve a su estado."
        ))
        self._alternatives: list[dict[str, Any]] = []
        self._in_batch = False
        row = QHBoxLayout()
        self.add_alternative_button = QPushButton("Agregar la selección actual")
        self.add_alternative_button.clicked.connect(self._add_alternative)
        self.remove_alternative_button = QPushButton("Quitar la última")
        self.remove_alternative_button.clicked.connect(self._remove_alternative)
        self.compare_alternatives_button = QPushButton("Comparar alternativas")
        self.compare_alternatives_button.setObjectName("primaryButton")
        self.compare_alternatives_button.clicked.connect(self.compare_alternatives)
        for widget in (self.add_alternative_button, self.remove_alternative_button):
            row.addWidget(widget)
        row.addStretch()
        row.addWidget(self.compare_alternatives_button)
        outer.addLayout(row)
        self.alternatives_table = QTableWidget(0, 5)
        self.alternatives_table.setHorizontalHeaderLabels(
            ["Alternativa", "Panel", "Inversor", "Costo por panel", "Costo por inversor"]
        )
        self.alternatives_table.setMaximumHeight(170)
        header = self.alternatives_table.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeToContents)
        for column in (1, 2):  # los nombres del panel y del inversor se llevan lo que sobra
            header.setSectionResizeMode(column, QHeaderView.Stretch)
        outer.addWidget(self.alternatives_table)
        self.alternatives_result_table = ResultsTable()
        self.alternatives_result_table.setVisible(False)
        outer.addWidget(self.alternatives_result_table)
        pick = QHBoxLayout()
        self.alternative_selector = QComboBox()
        self.use_alternative_button = QPushButton("Usar en el diseño")
        self.use_alternative_button.setToolTip("Pone ese panel, inversor y costos en el diseño y lo recalcula.")
        self.use_alternative_button.clicked.connect(self._use_selected_alternative)
        pick.addWidget(QLabel("Alternativa:"))
        pick.addWidget(self.alternative_selector)
        pick.addWidget(self.use_alternative_button)
        pick.addStretch()
        self.alternative_pick_row = QWidget()
        self.alternative_pick_row.setLayout(pick)
        self.alternative_pick_row.setVisible(False)
        outer.addWidget(self.alternative_pick_row)
        return group

    @staticmethod
    def _alternative_label(index: int) -> str:
        return f"Alternativa {chr(ord('A') + index)}"

    def _add_alternative(self) -> None:
        if len(self._alternatives) >= self._MAX_ALTERNATIVES:
            QMessageBox.information(self, "Máximo de alternativas", f"Se comparan hasta {self._MAX_ALTERNATIVES} a la vez.")
            return
        panel, inverter = self.panel_combo.currentText(), self.inverter_combo.currentText()
        if not panel or not inverter:
            QMessageBox.warning(self, "Falta elegir componentes", "Elegí un panel y un inversor en el paso Catálogo primero.")
            return
        self._alternatives.append({
            "panel": panel, "inverter": inverter,
            "panel_cost": self.cost_per_panel_spin.value(), "inverter_cost": self.cost_inverter_spin.value(),
        })
        self._refresh_alternatives_table()

    def _remove_alternative(self) -> None:
        if self._alternatives:
            self._read_alternative_costs()
            self._alternatives.pop()
            self._refresh_alternatives_table()

    def _refresh_alternatives_table(self) -> None:
        # Al cambiar la lista, la comparación anterior ya no corresponde a estas alternativas.
        self.alternatives_result_table.setVisible(False)
        self.alternative_pick_row.setVisible(False)
        table = self.alternatives_table
        table.setRowCount(len(self._alternatives))
        for r, alt in enumerate(self._alternatives):
            for c, text in enumerate((self._alternative_label(r), alt["panel"], alt["inverter"],
                                      num_trim(alt["panel_cost"], 2), num_trim(alt["inverter_cost"], 2))):
                item = QTableWidgetItem(text)
                if c < 3:
                    item.setFlags(item.flags() & ~Qt.ItemIsEditable)
                table.setItem(r, c, item)
        table.resizeColumnsToContents()
        table.horizontalHeader().setStretchLastSection(True)

    def _read_alternative_costs(self) -> bool:
        """Pasa a `self._alternatives` los costos editados en la tabla. False (avisando) si alguno no es un número."""
        for r, alt in enumerate(self._alternatives):
            for column, key in ((3, "panel_cost"), (4, "inverter_cost")):
                item = self.alternatives_table.item(r, column)
                value = read_number(item.text()) if item is not None else alt[key]
                if value is None or value < 0:
                    QMessageBox.warning(
                        self, "Costo inválido",
                        f"{self._alternative_label(r)}: el costo «{item.text() if item else ''}» no es un número válido.",
                    )
                    return False
                alt[key] = value
        return True

    @contextmanager
    def _batch_calculation(self):
        """Corre dimensionamiento, simulación y economía sin diálogos modales: los avisos y
        errores se juntan en la lista que devuelve, para mostrarlos en la tabla."""
        messages: list[str] = []

        def make_stub(result):
            def stub(*args, **_kwargs):
                messages.append(" ".join(str(a) for a in args[1:3] if isinstance(a, str)))
                return result
            return staticmethod(stub)

        patched = {
            "warning": QMessageBox.StandardButton.Ok, "critical": QMessageBox.StandardButton.Ok,
            "information": QMessageBox.StandardButton.Ok, "question": QMessageBox.StandardButton.No,
        }
        originals = {name: QMessageBox.__dict__.get(name, getattr(QMessageBox, name)) for name in patched}
        for name, result in patched.items():
            setattr(QMessageBox, name, make_stub(result))
        self._in_batch = True
        try:
            yield messages
        finally:
            self._in_batch = False
            for name, original in originals.items():
                setattr(QMessageBox, name, original)

    def _calculate_current_selection(self, weather) -> dict[str, Any] | None:
        """Dimensiona, simula y calcula la economía de la selección actual. Devuelve sus cifras
        (como las de un escenario guardado) o `None` si algún paso no se pudo calcular."""
        design = self._state.design
        design.sizing_result = design.simulation_summary = design.economic_result = design.capex = None
        self._perform_sizing(self.panel_combo.currentText(), self.inverter_combo.currentText(), weather)
        if design.sizing_result is None:
            return None
        self._run_simulation()
        if design.simulation_summary is None:
            return None
        self._run_economics()
        if design.economic_result is None or design.capex is None:
            return None
        snapshot = design.to_snapshot()
        snapshot.update(self._scenario_metrics())
        return snapshot

    def compare_alternatives(self) -> None:
        project = self._require_project()
        design = self._state.design
        if project is None:
            return
        if len(self._alternatives) < 2:
            QMessageBox.information(self, "Faltan alternativas", "Agregá al menos dos alternativas para compararlas.")
            return
        if design.sizing_result is None:
            QMessageBox.warning(
                self, "Falta el diseño", "Dimensioná, simulá y calculá la economía con tu opción actual primero: la "
                "comparación usa esos mismos datos del proyecto.",
            )
            return
        if not self._read_alternative_costs():
            return
        weather = self._get_weather(project)
        if weather is None:
            QMessageBox.warning(self, "Falta el clima", "Calculá el dimensionamiento primero para descargar el clima.")
            return

        original = {
            "panel": self.panel_combo.currentText(), "inverter": self.inverter_combo.currentText(),
            "panel_cost": self.cost_per_panel_spin.value(), "inverter_cost": self.cost_inverter_spin.value(),
            "had_simulation": design.simulation_summary is not None, "had_economics": design.economic_result is not None,
        }
        snapshots: list[dict[str, Any] | None] = []
        errors: list[str] = []
        self.compare_alternatives_button.setEnabled(False)
        try:
            with self._batch_calculation() as messages:
                for alt in self._alternatives:
                    del messages[:]
                    self._select_alternative_inputs(alt["panel"], alt["inverter"], alt["panel_cost"], alt["inverter_cost"])
                    snapshot = self._calculate_current_selection(weather)
                    snapshots.append(snapshot)
                    errors.append("" if snapshot is not None else (messages[-1] if messages else "no se pudo calcular"))
                # El diseño vuelve a lo que el usuario tenía (y a sus resultados).
                self._select_alternative_inputs(
                    original["panel"], original["inverter"], original["panel_cost"], original["inverter_cost"]
                )
                design.sizing_result = None
                self._perform_sizing(original["panel"], original["inverter"], weather)
                if design.sizing_result is not None and original["had_simulation"]:
                    self._run_simulation()
                    if original["had_economics"] and design.simulation_summary is not None:
                        self._run_economics()
        finally:
            self.compare_alternatives_button.setEnabled(True)
        self._show_alternatives_result(snapshots, errors)
        self._append_result(f"\nComparación de {len(snapshots)} alternativas lista (paso Informe).")

    def _select_alternative_inputs(self, panel: str, inverter: str, panel_cost: float, inverter_cost: float) -> None:
        self.panel_picker.set_selected(panel)
        self.inverter_picker.set_selected(inverter)
        self.cost_per_panel_spin.setValue(panel_cost)
        self.cost_inverter_spin.setValue(inverter_cost)

    def _show_alternatives_result(self, snapshots: list[dict[str, Any] | None], errors: list[str]) -> None:
        shown = [(self._alternative_label(i), snap) for i, snap in enumerate(snapshots) if snap is not None]
        self.alternative_selector.clear()
        for i, snap in enumerate(snapshots):
            if snap is not None:
                self.alternative_selector.addItem(self._alternative_label(i), i)
        failed = [f"{self._alternative_label(i)}: {errors[i]}" for i, snap in enumerate(snapshots) if snap is None]
        if len(shown) >= 1:
            table = scenario_comparison_table(shown)
            self.alternatives_result_table.set_rows(table.headers, table.rows, align_right_from=None)
            _mark_best(self.alternatives_result_table, table.best)
            if failed:
                row = self.alternatives_result_table.rowCount()
                self.alternatives_result_table.insertRow(row)
                self.alternatives_result_table.setItem(row, 0, QTableWidgetItem("No se pudieron calcular"))
                self.alternatives_result_table.setItem(row, 1, QTableWidgetItem(" | ".join(failed)))
        else:
            self.alternatives_result_table.set_rows(
                ["Alternativa", "Motivo"], [[self._alternative_label(i), errors[i]] for i in range(len(snapshots))],
                align_right_from=None,
            )
        self.alternatives_result_table.setVisible(True)
        self.alternative_pick_row.setVisible(len(shown) >= 1)

    def _use_selected_alternative(self) -> None:
        index = self.alternative_selector.currentData()
        if index is None or index >= len(self._alternatives):
            return
        alt = self._alternatives[int(index)]
        self._select_alternative_inputs(alt["panel"], alt["inverter"], alt["panel_cost"], alt["inverter_cost"])
        self._append_result(f"\nSe pasó la {self._alternative_label(int(index))} al diseño: recalculando…")
        self._recalculate_all()

    def _save_version(self) -> None:
        """Guarda el diseño actual como escenario (versión con nombre): datos
        de entrada y resultados, para compararlo con otros y volver a cargarlo."""
        project = self._require_project()
        if project is None:
            return
        design = self._state.design
        snapshot = design.to_snapshot()
        if not snapshot or design.sizing_result is None:
            QMessageBox.information(self, "Nada para guardar", "Calculá al menos el dimensionamiento primero.")
            return
        if any(self._banners[key].state == STALE for key in _CALC_ORDER):
            QMessageBox.warning(
                self, "Resultados desactualizados",
                "Hay pasos con cambios sin recalcular: el escenario guardaría cifras que no corresponden a sus "
                "datos. Presioná «Recalcular todo» y volvé a guardar.",
            )
            return
        snapshot.update(self._scenario_metrics())
        snapshot["inputs"] = self._collect_design_inputs()
        existing = len(self._state.repository.list_versions(project.id))
        label = self.scenario_name_input.text().strip() or f"Escenario {existing + 1}"
        try:
            version = self._state.repository.save_version(project.id, snapshot, label=label)
        except Exception as exc:
            QMessageBox.critical(self, "No se pudo guardar el escenario", str(exc))
            return
        self.scenario_name_input.clear()
        self._refresh_scenarios(select=version.version_number)
        self._append_result(f"\nEscenario «{label}» guardado (versión {version.version_number}).")

    def _scenario_metrics(self) -> dict[str, Any]:
        design = self._state.design
        sizing = design.sizing_result
        metrics: dict[str, Any] = {"orientation": sizing.orientation_label}
        if design.simulation_summary is not None:
            metrics["annual_production_kwh"] = round(design.simulation_summary.total_ac_energy_kwh, 1)
            if self._thermal_used is not None:
                metrics["thermal_mounting"] = self._thermal_used.label.split(",")[0].split(" (")[0]
        if design.economic_result is not None and design.capex is not None:
            metrics["capex_total"] = round(design.capex.total, 2)
            metrics["simple_payback_years"] = design.economic_result.simple_payback_years
            metrics["compensation_scheme"] = _COMPENSATION_LABELS.get(design.economic_scheme, "")
            price = self._client_price_local()
            if price is not None:
                metrics["client_price"] = round(price, 2)
        return metrics

    def _refresh_scenarios(self, select: int | None = None) -> None:
        project = self._state.current_project
        versions = self._state.repository.list_versions(project.id) if project is not None else []
        self.scenario_selector.clear()
        for version in versions:
            self.scenario_selector.addItem(version.label or f"Versión {version.version_number}", version.version_number)
        if select is not None:
            self.scenario_selector.setCurrentIndex(max(0, self.scenario_selector.findData(select)))
        has_any = bool(versions)
        self.scenarios_empty_label.setVisible(not has_any)
        self.scenario_pick_row.setVisible(has_any)
        if not has_any:
            self.scenarios_table.setRowCount(0)
            self.scenarios_table.setVisible(False)
            return
        table = scenario_comparison_table(
            [(v.label or f"Versión {v.version_number}", v.design_snapshot) for v in versions]
        )
        self.scenarios_table.set_rows(table.headers, table.rows, align_right_from=None)
        _mark_best(self.scenarios_table, table.best)

    def _selected_scenario(self):
        project = self._require_project()
        number = self.scenario_selector.currentData()
        if project is None or number is None:
            return None, None
        try:
            return project, self._state.repository.get_version(project.id, int(number))
        except KeyError:
            self._refresh_scenarios()
            return None, None

    def _load_selected_scenario(self) -> None:
        project, version = self._selected_scenario()
        if version is None:
            return
        inputs = version.design_snapshot.get("inputs")
        if not inputs:
            QMessageBox.information(
                self, "Escenario sin datos de entrada",
                "Este escenario se guardó con una versión anterior de la app, que no guardaba los datos de "
                "entrada: se puede comparar, pero no volver a cargar.",
            )
            return
        project.design_inputs = dict(inputs)
        self._restore_design_inputs(project)
        self._inputs_timer.start()  # que quede guardado como datos actuales del proyecto
        self._append_result(f"\nEscenario «{version.label}» cargado: recalculando…")
        self._recalculate_all()

    def _delete_selected_scenario(self) -> None:
        project, version = self._selected_scenario()
        if version is None:
            return
        answer = QMessageBox.question(self, "Borrar escenario", f"¿Borrar el escenario «{version.label}»?")
        if answer != QMessageBox.StandardButton.Yes:
            return
        self._state.repository.delete_version(project.id, version.version_number)
        self._refresh_scenarios()
