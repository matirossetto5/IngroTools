"""Paso Simulación: sombras, pérdidas, producción y balance de energía."""

from __future__ import annotations

from dataclasses import replace

from PySide6.QtWidgets import (
    QComboBox,
    QFormLayout,
    QGroupBox,
    QLabel,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from engine.climate.plane_of_array import (
    DEFAULT_SKY_MODEL,
    SKY_MODEL_DESCRIPTIONS,
    SKY_MODEL_LABELS,
)
from engine.climate.weather import infer_step_hours
from engine.consumption import (
    build_load_series,
    compute_energy_balance,
)
from engine.diagrams import (
    MONTH_LABELS,
    heatmap_svg,
    line_chart_svg,
    stacked_bar_svg,
)
from engine.diagrams.sun_path import sun_path_svg
from engine.formatting import num
from engine.models.enums import InstallationType
from engine.reports.summaries import (
    daily_profile_kw,
    loss_rows,
    monthly_hourly_matrix,
)
from engine.reports.technical_report import CALC_METHOD_HEADERS, calc_method_rows
from engine.simulation import (
    LossParameters,
    ThermalMounting,
    simulate_battery_dispatch,
    simulate_system,
    summarize_annual_production,
)
from engine.sizing.calc_steps import calculation_methods
from ui.pages.design_steps.common import (
    _percent_spin,
    _same_location,
    _section_title,
    _step_intro,
    _wrap_scroll,
)
from ui.widgets.data_table import ResultsTable
from ui.widgets.monthly_chart import MonthlyBarChart
from ui.widgets.obstacle_editor import ObstacleEditor
from ui.widgets.spinboxes import NoScrollDoubleSpinBox
from ui.widgets.svg_chart import SvgChart


class SimulationMixin:
    """Métodos del paso, mezclados en `DesignPage`."""

    def _build_simulation_step(self) -> QWidget:
        container = QWidget()
        layout = QVBoxLayout(container)
        layout.addWidget(_step_intro("Simulá la producción energética horaria a lo largo de un año típico."))
        thermal_group = QGroupBox("Montaje de los paneles y modelo de irradiancia")
        thermal_form = QFormLayout(thermal_group)
        self.thermal_mounting_combo = QComboBox()
        for mounting in ThermalMounting:
            self.thermal_mounting_combo.addItem(mounting.label, mounting.value)
        self.thermal_mounting_combo.setToolTip(
            "Cuánto se ventila el panel: define su temperatura de trabajo. Sobre techo, pegado a la cubierta, "
            "trabaja más caliente y produce menos que en una estructura abierta (modelo térmico de PVsyst)."
        )
        thermal_form.addRow("Ventilación", self.thermal_mounting_combo)
        self.thermal_group = thermal_group
        self.sky_model_combo = QComboBox()
        for key, label in SKY_MODEL_LABELS.items():
            self.sky_model_combo.addItem(label, key)
        self.sky_model_combo.setCurrentIndex(self.sky_model_combo.findData(DEFAULT_SKY_MODEL))
        self.sky_model_combo.setToolTip("\n".join(
            f"{SKY_MODEL_LABELS[k]}: {SKY_MODEL_DESCRIPTIONS[k]}" for k in SKY_MODEL_LABELS
        ))
        thermal_form.addRow("Modelo de cielo difuso (irradiancia sobre el plano)", self.sky_model_combo)
        sky_hint = QLabel(
            "Isotrópico es el más conservador; Hay-Davies y Perez suman el brillo alrededor del sol y del "
            "horizonte (Perez es el de PVsyst) y suelen dar 1-4 % más en planos inclinados."
        )
        sky_hint.setObjectName("fieldHint")
        sky_hint.setWordWrap(True)
        thermal_form.addRow("", sky_hint)
        layout.addWidget(thermal_group)
        layout.addWidget(self._build_shading_group())
        layout.addWidget(self._build_losses_group())
        self.simulate_button = QPushButton("Simular producción")
        self.simulate_button.setObjectName("primaryButton")
        self.simulate_button.clicked.connect(self._run_simulation)
        layout.addWidget(self.simulate_button)
        layout.addWidget(self._banners["simulation"])
        layout.addWidget(self.simulation_kpis)
        self.simulation_table = ResultsTable()
        self.balance_chart = MonthlyBarChart()
        self.balance_label = QLabel("")
        self.balance_label.setWordWrap(True)
        self.destination_chart = SvgChart()
        self.coverage_chart = SvgChart()
        self.daily_chart = SvgChart()
        self.heatmap_chart = SvgChart()
        self.balance_table = ResultsTable()
        self.loss_table = ResultsTable()
        self.methods_table = ResultsTable()
        self.methods_title = _section_title("Métodos de cálculo usados")
        self._sim_titles = {
            "summary": _section_title("Resultados de la simulación"),
            "balance": _section_title("Consumo y producción por mes"),
            "destination": _section_title("Destino de la energía solar y origen del consumo"),
            "daily": _section_title("Día típico (promedio anual por hora)"),
            "heatmap": _section_title("Producción por mes y hora del día"),
            "table": _section_title("Balance mensual [kWh]"),
            "losses": _section_title("Pérdidas del sistema"),
            "methods": self.methods_title,
        }
        for key, widgets in (
            ("summary", [self.simulation_table]),
            ("balance", [self.balance_chart, self.balance_label]),
            ("destination", [self.destination_chart, self.coverage_chart]),
            ("daily", [self.daily_chart]),
            ("heatmap", [self.heatmap_chart]),
            ("table", [self.balance_table]),
            ("losses", [self.loss_table]),
            ("methods", [self.methods_table]),
        ):
            layout.addWidget(self._sim_titles[key])
            self._sim_titles[key].setVisible(False)
            for widget in widgets:
                layout.addWidget(widget)
        self.balance_chart.setVisible(False)
        layout.addStretch()
        return _wrap_scroll(container)

    def _build_shading_group(self) -> QGroupBox:
        group = QGroupBox("Sombras de obstáculos cercanos")
        self.shading_group = group
        outer = QVBoxLayout(group)
        outer.addWidget(_step_intro(
            "Cargá lo que puede tapar el sol: edificios vecinos, árboles, tanques, chimeneas. Azimut medido desde "
            "el norte (0° norte, 90° este, 180° sur, 270° oeste); altura por encima de los paneles; distancia "
            "horizontal hasta el arreglo; «arreglo afectado» es qué parte de los paneles queda a la sombra (100 % "
            "es lo más seguro). Las montañas y el relieve ya vienen en el clima de PVGIS."
        ))
        self.obstacle_editor = ObstacleEditor()
        outer.addWidget(self.obstacle_editor)
        self.sun_path_chart = SvgChart()
        outer.addWidget(self.sun_path_chart)
        self.shading_label = QLabel("")
        self.shading_label.setWordWrap(True)
        outer.addWidget(self.shading_label)
        self.obstacle_editor.changed.connect(self._on_obstacles_changed)
        self._shading_loss: float | None = None
        return group

    def _on_obstacles_changed(self) -> None:
        self._refresh_sun_path()
        if not self._restoring_inputs:
            self._mark_inputs_changed("simulation")
            self._schedule_inputs_save()

    def _refresh_sun_path(self) -> None:
        project = self._state.current_project
        if project is None:
            self.sun_path_chart.set_svg(None)
            return
        self.sun_path_chart.set_svg(sun_path_svg(project.site, self.obstacle_editor.obstacles()))

    def _build_losses_group(self) -> QGroupBox:
        group = QGroupBox("Pérdidas del sistema")
        group.setCheckable(True)
        group.setChecked(False)
        group.setToolTip("Valores típicos de la industria; tildá para editarlos.")
        form = QFormLayout(group)
        defaults = LossParameters()
        self.loss_spins: dict[str, NoScrollDoubleSpinBox] = {}
        for name, label in (
            ("soiling", "Suciedad (soiling)"), ("mismatch", "Dispersión entre módulos (mismatch)"),
            ("dc_wiring", "Cableado DC"), ("ac_wiring", "Cableado AC"), ("availability", "Indisponibilidad"),
            ("light_induced_degradation", "Degradación inicial (LID)"),
            ("annual_degradation", "Degradación anual (desde el año 2)"),
        ):
            spin = _percent_spin(getattr(defaults, name) * 100, maximum=20.0)
            spin.setDecimals(2)
            spin.setSingleStep(0.1)
            self.loss_spins[name] = spin
            form.addRow(label, spin)
        reset = QPushButton("Restablecer valores típicos")
        reset.clicked.connect(self._reset_losses)
        form.addRow(reset)
        self.losses_group = group
        return group

    def _reset_losses(self) -> None:
        defaults = LossParameters()
        for name, spin in self.loss_spins.items():
            spin.setValue(getattr(defaults, name) * 100)

    def _current_losses(self) -> LossParameters:
        return LossParameters(**{name: spin.value() / 100 for name, spin in self.loss_spins.items()})

    def _simulation_losses(self) -> LossParameters:
        """Pérdidas para simular. Con los valores típicos (grupo sin tildar) y los
        cables ya calculados, el cableado DC y AC sale de la caída de tensión real
        de esos cables; tildando el grupo manda lo que cargó el usuario."""
        losses = self._current_losses()
        electrical = self._state.design.electrical
        self._wiring_from_cables = not self.losses_group.isChecked() and electrical is not None
        if self._wiring_from_cables:
            dc, ac = electrical.wiring_loss_fractions()
            losses = replace(losses, dc_wiring=min(dc, 0.99), ac_wiring=min(ac, 0.99))
        return losses

    def _calc_methods(self):
        """Métodos de cálculo del diseño actual (para la pantalla y la memoria)."""
        design = self._state.design
        thermal = getattr(self, "_thermal_used", None)
        return calculation_methods(
            design.sizing_result,
            sky_model=getattr(self, "_sky_used", None) or self.sky_model_combo.currentData() or DEFAULT_SKY_MODEL,
            thermal_label=thermal.label if thermal is not None else None,
            weather_label=design.weather.source_label if design.weather is not None else None,
            losses_manual=self.losses_group.isChecked() if design.sizing_result is not None else None,
        )

    def _show_calc_methods(self) -> None:
        self.methods_table.setWordWrap(True)
        self.methods_table.set_rows(CALC_METHOD_HEADERS, calc_method_rows(self._calc_methods()),
                                    align_right_from=None, stretch_last_only=True)
        self.methods_table.setVisible(True)
        self.methods_title.setVisible(True)

    def _run_simulation(self) -> None:
        design = self._state.design
        project = self._require_project()
        if project is None or design.sizing_result is None:
            QMessageBox.warning(self, "Falta el dimensionamiento", "Calculá el dimensionamiento primero.")
            return

        weather = design.weather
        if weather is None or not _same_location(weather.site, project.site):
            QMessageBox.warning(
                self,
                "Falta el clima del sitio",
                "Se cambió la ubicación del proyecto desde el dimensionamiento. Volvé a calcular el "
                "dimensionamiento para descargar el clima del nuevo sitio.",
            )
            return
        panel = self._state.catalog.panels.get(design.panel_name)
        inverter = self._state.catalog.inverters.get(design.inverter_name)

        self._losses = self._simulation_losses()
        try:
            self._thermal_used = ThermalMounting(self.thermal_mounting_combo.currentData())
            obstacles = self.obstacle_editor.obstacles()
            self._sky_used = self.sky_model_combo.currentData() or DEFAULT_SKY_MODEL
            simulation = simulate_system(
                weather, design.sizing_result, panel, inverter, self._losses, thermal_mounting=self._thermal_used,
                obstacles=obstacles, sky_model=self._sky_used,
            )
            summary = summarize_annual_production(simulation)
            self._shading_loss = None
            if obstacles:
                unshaded = simulate_system(
                    weather, design.sizing_result, panel, inverter, self._losses,
                    thermal_mounting=self._thermal_used, sky_model=self._sky_used,
                ).timeseries["ac_power_w"].sum()
                shaded = simulation.timeseries["ac_power_w"].sum()
                self._shading_loss = 1 - shaded / unshaded if unshaded > 0 else 0.0
        except Exception as exc:
            QMessageBox.critical(self, "No se pudo simular la producción", str(exc))
            return
        design.simulation_summary = summary
        if self._shading_loss is not None:
            self.shading_label.setText(
                f"Las sombras de los obstáculos cargados restan {num(self._shading_loss * 100, 1)} % de la "
                "producción anual (ya descontado en los resultados)."
            )
        else:
            self.shading_label.setText("")
        design.economic_result = design.capex = None

        pr = summary.performance_ratio
        self.simulation_kpis.set_cards([
            ("Producción año 1", f"{num(summary.total_ac_energy_kwh)} kWh", None),
            ("Producción específica", f"{num(summary.specific_yield_kwh_per_kwp)} kWh/kWp", None),
            ("Performance Ratio", f"{num(pr * 100, 1)} %", "good" if pr >= 0.75 else "warn" if pr >= 0.65 else "bad"),
            ("Factor de capacidad", f"{num(summary.capacity_factor * 100, 1)} %", None),
        ])
        self._mark_calculated("simulation")
        self.simulation_table.set_pairs([
            ("Producción año 1", f"{num(summary.total_ac_energy_kwh)} kWh"),
            ("Producción específica", f"{num(summary.specific_yield_kwh_per_kwp)} kWh/kWp"),
            ("Performance Ratio", f"{num(summary.performance_ratio * 100, 1)} %"),
            ("Factor de capacidad", f"{num(summary.capacity_factor * 100, 1)} %"),
        ])
        self.loss_table.set_rows(
            ["Concepto", "Valor", "Efecto"], loss_rows(self._losses, summary, self._thermal_used, self._shading_loss,
                      wiring_from_cables=self._wiring_from_cables),
            align_right_from=None
        )
        for key in ("summary", "losses"):
            self._sim_titles[key].setVisible(True)
        self._show_calc_methods()

        self._append_result(
            "\n--- Simulación energética (Etapa 6) ---\n"
            f"Producción año 1: {num(summary.total_ac_energy_kwh)} kWh\n"
            f"Producción específica: {num(summary.specific_yield_kwh_per_kwp)} kWh/kWp\n"
            f"Performance Ratio: {num(summary.performance_ratio * 100, 1)} %\n"
            f"Factor de capacidad: {num(summary.capacity_factor * 100, 1)} %"
        )
        self._update_energy_balance(project, simulation)

    def _update_energy_balance(self, project, simulation) -> None:
        """Cruza la producción horaria con el consumo (curva medida, mensual de
        las facturas o parejo si sólo hay un total) para estimar autoconsumo,
        excedente y energía comprada; con batería, la despacha hora a hora."""
        design = self._state.design
        sizing = design.sizing_result
        timeseries = simulation.timeseries
        index = timeseries.index
        timezone = project.site.timezone
        freq_hours = infer_step_hours(index)
        production_kwh = timeseries["ac_power_w"] * freq_hours / 1000.0
        monthly_production = production_kwh.groupby(index.tz_convert(timezone).month if index.tz is not None else index.month).sum()
        monthly_production = monthly_production.reindex(range(1, 13), fill_value=0.0)

        design.energy_balance = None
        design.consumption_source = self.consumption_editor.source_description()
        design.heatmap = monthly_hourly_matrix(production_kwh, timezone)
        self.heatmap_chart.set_svg(heatmap_svg(
            design.heatmap, MONTH_LABELS, [f"{h} h" for h in range(24)], unit="kW", height=300,
        ))
        self._sim_titles["heatmap"].setVisible(True)

        if sizing.installation_type == InstallationType.UTILITY_SCALE:
            # La planta inyecta todo: no hay consumo contra el cual balancear.
            self.balance_chart.set_series([("Producción solar [kWh]", monthly_production.round(1).tolist())])
            self.balance_chart.setVisible(True)
            self._sim_titles["balance"].setVisible(True)
            self.balance_label.setText("Planta de inyección: toda la producción se exporta a la red.")
            self.destination_chart.set_svg(None)
            self.coverage_chart.set_svg(None)
            self.daily_chart.set_svg(line_chart_svg(
                [f"{h} h" for h in range(24)],
                list(daily_profile_kw({"Producción": production_kwh}, timezone).items()), unit="kW", label_every=3))
            self._sim_titles["daily"].setVisible(True)
            self.balance_table.set_rows(["Mes", "Producción [kWh]"], [[MONTH_LABELS[m - 1], f"{num(v)}"] for m, v in monthly_production.items()])
            self._sim_titles["table"].setVisible(True)
            return

        try:
            load_kwh = build_load_series(
                self.consumption_editor.monthly_kwh(), index, timezone, self.consumption_editor.load_shape(),
                profile_12x24=self.consumption_editor.load_profile(),
            )
            if sizing.n_batteries and design.battery_name:
                battery = self._state.catalog.batteries.get(design.battery_name)
                balance = simulate_battery_dispatch(production_kwh, load_kwh, battery, sizing.n_batteries, timezone)
            else:
                balance = compute_energy_balance(production_kwh, load_kwh, timezone)
        except Exception as exc:
            self._append_result(f"No se pudo calcular el balance de consumo y producción: {exc}")
            return
        design.energy_balance = balance

        self.balance_chart.set_series(
            [
                ("Consumo [kWh]", balance.monthly["consumption"].round(1).tolist()),
                ("Producción solar [kWh]", balance.monthly["production"].round(1).tolist()),
            ]
        )
        self.balance_chart.setVisible(True)
        off_grid = sizing.installation_type == InstallationType.OFF_GRID
        text = (
            f"Autoconsumo: {num(balance.self_consumption_ratio * 100)} % de lo producido  ·  "
            f"Autosuficiencia: {num(balance.self_sufficiency_ratio * 100)} % del consumo\n"
            + (f"Producción no aprovechada: {num(balance.exported_kwh)} kWh/año  ·  Consumo sin abastecer: {num(balance.imported_kwh)} kWh/año"
               if off_grid else
               f"Excedente exportado: {num(balance.exported_kwh)} kWh/año  ·  Energía comprada a la red: {num(balance.imported_kwh)} kWh/año")
        )
        self.balance_label.setText(text)
        export_name = "Producción no aprovechada" if off_grid else "Excedente exportado"
        import_name = "Consumo sin abastecer" if off_grid else "Comprado a la red"
        self.destination_chart.set_svg(stacked_bar_svg(
            [("Autoconsumo", balance.self_consumed_kwh), (export_name, balance.exported_kwh)], unit="kWh"))
        self.coverage_chart.set_svg(stacked_bar_svg(
            [("Cubierto por solar", balance.self_consumed_kwh), (import_name, balance.imported_kwh)], unit="kWh"))
        profile = daily_profile_kw({"Consumo": load_kwh, "Producción solar": production_kwh}, timezone)
        design.daily_profile = profile
        self.daily_chart.set_svg(line_chart_svg([f"{h} h" for h in range(24)], list(profile.items()), unit="kW", label_every=3))
        rows = [
            [MONTH_LABELS[m - 1], f"{num(r.consumption)}", f"{num(r.production)}", f"{num(r.self_consumed)}",
             f"{num(r.exported)}", f"{num(r.imported)}"]
            for m, r in balance.monthly.iterrows()
        ]
        rows.append(["Año", f"{num(balance.consumption_kwh)}", f"{num(balance.production_kwh)}",
                     f"{num(balance.self_consumed_kwh)}", f"{num(balance.exported_kwh)}", f"{num(balance.imported_kwh)}"])
        self.balance_table.set_rows(["Mes", "Consumo", "Producción", "Autoconsumo", export_name, import_name], rows)
        for key in ("balance", "destination", "daily", "table"):
            self._sim_titles[key].setVisible(True)
        self._append_result("\n--- Balance consumo / producción ---\n" + text)
