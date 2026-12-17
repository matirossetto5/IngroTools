"""Estado de los cálculos (al día / desactualizado) y datos de entrada guardados con el proyecto."""

from __future__ import annotations

import datetime as dt
from typing import Any

from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QGroupBox,
    QLineEdit,
    QPlainTextEdit,
    QWidget,
)

from ui.pages.design_steps.common import (
    _CALC_BUTTONS,
    _CALC_NAMES,
    _CALC_ORDER,
    _CALC_STEP_INDEX,
    _NOT_PERSISTED_INPUTS,
)
from ui.widgets.status_banner import FRESH, PENDING, STALE


class CalcStateMixin:
    """Métodos del paso, mezclados en `DesignPage`."""

    # --- estado de los cálculos (sin calcular / vigente / desactualizado) ---

    def _set_calc_state(self, key: str, state: str, text: str | None = None) -> None:
        self._banners[key].set_state(state, text)
        self.stepper.set_step_badge(_CALC_STEP_INDEX[key], {FRESH: "✓", STALE: "⚠"}.get(state, ""))

    def _mark_calculated(self, key: str) -> None:
        """Marca el paso como vigente. Todo lo posterior depende de él: se
        vacía y queda pendiente de recalcular (antes seguía mostrando cifras
        del diseño anterior, sin avisar)."""
        stamp = dt.datetime.now().strftime("%H:%M")
        self._set_calc_state(
            key, FRESH, f"Calculado a las {stamp} con los datos actuales. Si cambiás algo de este paso o de los anteriores, vas a ver acá un aviso."
        )
        downstream = _CALC_ORDER[_CALC_ORDER.index(key) + 1:]
        for later in downstream:
            had_results = self._banners[later].state != PENDING
            self._clear_calc_results(later)
            if had_results:
                self._set_calc_state(
                    later, STALE,
                    f"Hay que recalcular: se volvió a calcular {_CALC_NAMES[key]} y estos resultados ya no corresponden. "
                    f"Presioná «{_CALC_BUTTONS[later]}».",
                )
            else:
                self._set_calc_state(later, PENDING)

    def _clear_calc_results(self, key: str) -> None:
        if key == "simulation":
            self.simulation_kpis.set_cards([])
            self.balance_chart.set_series([])
            self.balance_chart.setVisible(False)
            self.balance_label.setText("")
            for table in (self.simulation_table, self.balance_table, self.loss_table):
                table.setRowCount(0)
                table.setVisible(False)
            for chart in (self.destination_chart, self.coverage_chart, self.daily_chart, self.heatmap_chart):
                chart.set_svg(None)
            for title in self._sim_titles.values():
                title.setVisible(False)
        elif key == "economics":
            self.economics_kpis.set_cards([])
            for table in (self.economics_table, self.capex_table, self.schemes_table):
                table.setRowCount(0)
                table.setVisible(False)
            for chart in (self.capex_chart, self.cashflow_chart, self.production_chart):
                chart.set_svg(None)
            for title in self._eco_titles.values():
                title.setVisible(False)

    def _mark_inputs_changed(self, key: str) -> None:
        """Un dato de entrada de `key` cambió después de calcular: los
        resultados que se ven son de los valores anteriores."""
        if self._banners[key].state != FRESH:
            return
        self._set_calc_state(
            key, STALE,
            f"Cambiaste datos de este paso: los resultados de abajo son de los valores anteriores. "
            f"Presioná «{_CALC_BUTTONS[key]}» para actualizarlos.",
        )
        for later in _CALC_ORDER[_CALC_ORDER.index(key) + 1:]:
            if self._banners[later].state == FRESH:
                self._set_calc_state(
                    later, STALE,
                    f"Desactualizado: depende de {_CALC_NAMES[key]}, que tiene cambios sin recalcular.",
                )

    def _watch_calc_inputs(self) -> None:
        """Conecta los campos de entrada de cada cálculo para avisar cuando
        cambian después de haberlo calculado."""
        from PySide6.QtWidgets import QAbstractSpinBox

        def watch(widget: QWidget, key: str) -> None:
            if isinstance(widget, QComboBox):
                widget.currentIndexChanged.connect(lambda *_: self._mark_inputs_changed(key))
            elif isinstance(widget, QCheckBox):
                widget.toggled.connect(lambda *_: self._mark_inputs_changed(key))
            elif isinstance(widget, QAbstractSpinBox):
                widget.valueChanged.connect(lambda *_: self._mark_inputs_changed(key))

        for widget in (self.consumption_spin, self.coverage_spin):
            watch(widget, "sizing")
        for widget in self.sizing_params_group.findChildren(QWidget):
            watch(widget, "sizing")
        for combo in (self.panel_combo, self.inverter_combo, self.battery_combo):
            combo.currentTextChanged.connect(lambda *_: self._catalog_selection_changed())
        for widget in self.losses_group.findChildren(QWidget):
            watch(widget, "simulation")
        self.losses_group.toggled.connect(lambda *_: self._mark_inputs_changed("simulation"))
        watch(self.thermal_mounting_combo, "simulation")
        watch(self.sky_model_combo, "simulation")
        for widget in self.economic_group.findChildren(QWidget):
            watch(widget, "economics")

    def _catalog_selection_changed(self) -> None:
        """Sólo cuenta si la selección difiere de la que se dimensionó (el
        filtro del buscador también cambia el combo mientras se escribe)."""
        design = self._state.design
        if design.sizing_result is None:
            return
        battery = self.battery_combo.currentText().strip() or None
        sizing_battery = design.battery_name
        if (
            self.panel_combo.currentText() != design.panel_name
            or self.inverter_combo.currentText() != design.inverter_name
            or (design.sizing_result.n_batteries and battery != sizing_battery)
        ):
            self._mark_inputs_changed("sizing")

    # --- datos de entrada guardados con el proyecto -------------------------

    def _persisted_input_widgets(self) -> dict[str, QWidget]:
        """Campos de los pasos de Diseño que se guardan con el proyecto, por
        nombre de atributo (estable entre versiones de la app)."""
        from PySide6.QtWidgets import QAbstractSpinBox

        widgets: dict[str, QWidget] = {}
        for name, widget in vars(self).items():
            if name in _NOT_PERSISTED_INPUTS or not name.endswith(("_spin", "_combo", "_check", "_edit", "_text")):
                continue
            if isinstance(widget, (QAbstractSpinBox, QComboBox, QCheckBox, QLineEdit, QPlainTextEdit)):
                widgets[name] = widget
        for name, spin in self.loss_spins.items():
            widgets[f"loss_{name}"] = spin
        widgets["losses_group"] = self.losses_group
        return widgets

    def _collect_design_inputs(self) -> dict[str, Any]:
        values: dict[str, Any] = {}
        for name, widget in self._persisted_input_widgets().items():
            if isinstance(widget, QComboBox):
                values[name] = widget.currentText()
            elif isinstance(widget, (QCheckBox, QGroupBox)):
                values[name] = widget.isChecked()
            elif isinstance(widget, QLineEdit):
                values[name] = widget.text()
            elif isinstance(widget, QPlainTextEdit):
                values[name] = widget.toPlainText()
            else:
                values[name] = widget.value()
        values["panel_name"] = self.panel_combo.currentText()
        values["obstacles"] = self.obstacle_editor.rows()
        values["inverter_name"] = self.inverter_combo.currentText()
        return values

    def _restore_design_inputs(self, project) -> None:
        """Pone en los campos lo guardado en el proyecto; lo que no esté
        guardado vuelve al valor inicial (no queda el del proyecto anterior)."""
        self._inputs_timer.stop()
        self._inputs_project = project
        if project is None:
            return
        values = {**self._input_defaults, **(project.design_inputs or {})}
        widgets = self._persisted_input_widgets()
        self._restoring_inputs = True
        try:
            for name, value in values.items():
                widget = widgets.get(name)
                if widget is None or value is None:
                    continue
                try:
                    if isinstance(widget, QComboBox):
                        index = widget.findText(str(value))
                        if index >= 0:
                            widget.setCurrentIndex(index)
                    elif isinstance(widget, (QCheckBox, QGroupBox)):
                        widget.setChecked(bool(value))
                    elif isinstance(widget, QLineEdit):
                        widget.setText(str(value))
                    elif isinstance(widget, QPlainTextEdit):
                        widget.setPlainText(str(value))
                    else:
                        widget.setValue(value)
                except (TypeError, ValueError):
                    continue  # dato guardado por otra versión con otro tipo: se ignora
            for key, picker in (("panel_name", self.panel_picker), ("inverter_name", self.inverter_picker)):
                name = (project.design_inputs or {}).get(key)
                if name:
                    picker.set_selected(name)
            obstacles = values.get("obstacles")
            self.obstacle_editor.set_rows(obstacles if isinstance(obstacles, list) else [])
            self._refresh_sun_path()
        finally:
            self._restoring_inputs = False

    def _watch_persisted_inputs(self) -> None:
        for widget in [*self._persisted_input_widgets().values(), self.panel_combo, self.inverter_combo]:
            if isinstance(widget, QComboBox):
                widget.currentIndexChanged.connect(self._schedule_inputs_save)
            elif isinstance(widget, (QCheckBox, QGroupBox)):
                widget.toggled.connect(self._schedule_inputs_save)
            elif isinstance(widget, (QLineEdit, QPlainTextEdit)):
                widget.textChanged.connect(self._schedule_inputs_save)
            else:
                widget.valueChanged.connect(self._schedule_inputs_save)

    def _schedule_inputs_save(self, *_args) -> None:
        if not self._restoring_inputs and self._inputs_project is not None:
            self._inputs_timer.start()

    def flush_design_inputs(self) -> None:
        """Guarda ya lo pendiente (al cambiar de proyecto o cerrar la app)."""
        pending = self._inputs_timer.isActive()
        self._inputs_timer.stop()
        target = self._inputs_project
        if target is None or not pending:
            return
        current = self._state.current_project
        if current is not None and current.id == target.id:
            target = current  # pudo reemplazarse al editar nombre/sitio
        try:
            record = self._state.repository.get_project(target.id)
        except KeyError:
            return  # proyecto borrado: no hay que «resucitarlo»
        target.design_inputs = self._collect_design_inputs()
        try:
            self._state.repository.save_project(target, record.client_id, record.status)
        except Exception as exc:
            self._append_result(f"No se pudieron guardar los datos del diseño: {exc}")
