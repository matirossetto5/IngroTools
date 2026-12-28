"""Paso Dimensionamiento: strings, orientación, diagramas y unifilar."""

from __future__ import annotations

import pandas as pd
from ingro_brand.numeros import CampoDecimal
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMessageBox,
    QPushButton,
    QSlider,
    QVBoxLayout,
    QWidget,
)

from engine.catalog.cabling import ProtectionType
from engine.catalog.structure import MountingType
from engine.climate.solar_position import compute_solar_position
from engine.climate.weather import WeatherSeries
from engine.diagrams import (
    SingleLineDiagramData,
    generate_single_line_diagram_svg,
)
from engine.diagrams.array_geometry import DrawingMount, build_system_layout
from engine.diagrams.array_plan import array_plan_svg
from engine.diagrams.installation_3d import installation_3d_svg
from engine.diagrams.single_line_diagram import InverterLane
from engine.formatting import num, num_trim
from engine.models.enums import InstallationType
from engine.reports.summaries import (
    system_summary_rows,
)
from engine.reports.technical_report import CALC_STEP_HEADERS, calc_step_rows
from engine.sizing.calc_steps import sizing_calculation_steps
from engine.sizing.compatibility import advise_panel_inverter_mismatch
from engine.sizing.string_config import PanelInverterMismatchError
from engine.sizing.system import CRITERION_COVERAGE, CRITERION_KWP, CRITERION_LABELS
from ui.dialogs.mismatch_dialog import PanelInverterMismatchDialog
from ui.pages.design_steps.common import (
    _AUTO_MIN_TEMP,
    _FALLBACK_WARNING,
    _SUN_MOMENTS,
    _int_spin,
    _metric_spin,
    _section_title,
    _step_intro,
    _wrap_scroll,
)
from ui.widgets.data_table import ResultsTable
from ui.widgets.svg_chart import SvgChart


class SizingMixin:
    """Métodos del paso, mezclados en `DesignPage`."""

    def _build_sizing_step(self) -> QWidget:
        container = QWidget()
        layout = QVBoxLayout(container)
        layout.addWidget(
            _step_intro(
                "Con el catálogo y el consumo definidos, calculá cuántos paneles e inversores necesita el sistema. "
                "Los parámetros que se piden dependen del tipo de instalación del proyecto."
            )
        )
        layout.addWidget(self._build_sizing_params_group())
        self.size_button = QPushButton("Calcular dimensionamiento")
        self.size_button.setObjectName("primaryButton")
        self.size_button.clicked.connect(self._run_sizing)
        layout.addWidget(self.size_button)
        layout.addWidget(self._banners["sizing"])
        layout.addWidget(self.sizing_kpis)
        self.sizing_table = ResultsTable()
        self.sizing_warning_label = QLabel("")
        self.sizing_warning_label.setWordWrap(True)
        self.sizing_warning_label.setStyleSheet("color: #b45309;")
        self.calc_steps_title = _section_title("Cómo se calculó, paso a paso")
        self.calc_steps_table = ResultsTable()
        self.calc_steps_title.setVisible(False)
        self.unifilar_title = _section_title("Esquema unifilar")
        self.unifilar_chart = SvgChart()
        self.layout_title = _section_title("La instalación")
        self.view3d_chart = SvgChart()
        self.layout_chart = SvgChart()
        self.drawing_controls = self._build_drawing_controls()
        for widget in (self.sizing_table, self.sizing_warning_label, self.calc_steps_title, self.calc_steps_table,
                       self.layout_title, self.drawing_controls,
                       self.view3d_chart, self.layout_chart, self.unifilar_title, self.unifilar_chart):
            layout.addWidget(widget)
        self.unifilar_title.setVisible(False)
        self.layout_title.setVisible(False)
        self.drawing_controls.setVisible(False)
        layout.addStretch()
        return _wrap_scroll(container)

    def _build_drawing_controls(self) -> QWidget:
        """Cómo se dibuja la instalación: cambia el dibujo al instante, no el cálculo."""
        box = QWidget()
        outer = QVBoxLayout(box)
        outer.setContentsMargins(0, 0, 0, 0)
        row = QHBoxLayout()
        view_row = QHBoxLayout()
        outer.addLayout(row)
        outer.addLayout(view_row)
        self.drawing_mount_combo = QComboBox()
        self.drawing_mount_combo.addItem("Sobre el techo (paralelo a la cubierta)", DrawingMount.FLUSH.value)
        self.drawing_mount_combo.addItem("Filas inclinadas (techo plano o suelo)", DrawingMount.RACKS.value)
        self.panel_orientation_combo = QComboBox()
        self.panel_orientation_combo.addItem("Paneles en vertical", "portrait")
        self.panel_orientation_combo.addItem("Paneles en horizontal", "landscape")
        self.panels_per_row_spin = _int_spin(0, 0, 200)
        self.panels_per_row_spin.setSpecialValueText("automático")
        self.panels_per_row_spin.setPrefix("")
        self.panels_per_row_spin.setSuffix(" por fila")
        self.panels_per_row_spin.setToolTip("Cuántos paneles entran a lo ancho del techo o de la fila.")
        for label, widget in (("Montaje", self.drawing_mount_combo), ("Disposición", self.panel_orientation_combo),
                              ("Paneles por fila", self.panels_per_row_spin)):
            row.addWidget(QLabel(label))
            row.addWidget(widget)
        row.addStretch()
        self.view_yaw_slider = QSlider(Qt.Horizontal)
        self.view_yaw_slider.setRange(-70, 70)
        self.view_yaw_slider.setValue(28)
        self.view_yaw_slider.setMaximumWidth(260)
        self.view_yaw_slider.setToolTip("Gira la vista 3D alrededor de la instalación.")
        self.sun_moment_combo = QComboBox()
        for key, label in _SUN_MOMENTS:
            self.sun_moment_combo.addItem(label, key)
        self.sun_moment_combo.setToolTip("Dónde está el sol y qué sombras hacen las filas en ese momento.")
        view_row.addWidget(QLabel("Girar la vista 3D"))
        view_row.addWidget(self.view_yaw_slider)
        view_row.addWidget(QLabel("Sol"))
        view_row.addWidget(self.sun_moment_combo)
        view_row.addStretch()
        self.view_yaw_slider.valueChanged.connect(self._redraw_installation)
        self.sun_moment_combo.currentIndexChanged.connect(self._redraw_installation)
        self.drawing_mount_combo.currentIndexChanged.connect(self._redraw_installation)
        self.panel_orientation_combo.currentIndexChanged.connect(self._redraw_installation)
        self.panels_per_row_spin.valueChanged.connect(self._redraw_installation)
        return box

    def _redraw_installation(self, *_args) -> None:
        design = self._state.design
        if self._restoring_inputs or design.sizing_result is None or not design.panel_name:
            return
        panel = self._state.catalog.panels.get(design.panel_name)
        inverter = self._state.catalog.inverters.get(design.inverter_name)
        if panel is not None and inverter is not None:
            self._show_diagrams(design.sizing_result, panel, inverter)

    def _set_default_drawing_mount(self, installation_type: InstallationType) -> None:
        on_roof = installation_type in (InstallationType.RESIDENTIAL, InstallationType.HYBRID)
        mount = DrawingMount.FLUSH if on_roof else DrawingMount.RACKS
        self._restoring_inputs = True
        try:
            self.drawing_mount_combo.setCurrentIndex(self.drawing_mount_combo.findData(mount.value))
        finally:
            self._restoring_inputs = False

    def _build_sizing_params_group(self) -> QGroupBox:
        group = QGroupBox("Parámetros de dimensionamiento")
        self.sizing_params_group = group
        form = QFormLayout(group)
        self._mode_rows: dict[str, list[QWidget]] = {}

        def add(key: str, label: str, widget: QWidget, modes: tuple[str, ...]) -> None:
            label_widget = QLabel(label)
            form.addRow(label_widget, widget)
            for mode in modes:
                self._mode_rows.setdefault(mode, []).extend([label_widget, widget])
            self._mode_rows.setdefault("_all_rows", []).extend([label_widget, widget])

        everyone = tuple(t.value for t in InstallationType)
        self.max_dcac_spin = CampoDecimal()
        self.max_dcac_spin.setRange(1.0, 2.0)
        self.max_dcac_spin.setSingleStep(0.05)
        self.max_dcac_spin.setValue(1.3)
        self.max_dcac_spin.setToolTip("Relación máxima potencia DC / potencia AC por inversor; si el arreglo la supera se suman inversores.")
        add("dcac", "Relación DC/AC máxima por inversor", self.max_dcac_spin, everyone)

        self.design_min_temp_spin = CampoDecimal()
        self.design_min_temp_spin.setRange(_AUTO_MIN_TEMP, 15)
        self.design_min_temp_spin.setDecimals(0)
        self.design_min_temp_spin.setSuffix(" °C")
        self.design_min_temp_spin.setSpecialValueText("(del clima del sitio)")
        self.design_min_temp_spin.setValue(_AUTO_MIN_TEMP)
        self.design_min_temp_spin.setToolTip(
            "Temperatura mínima con la que se verifica la Voc de los strings contra la tensión máxima del "
            "inversor. Por defecto: la mínima del año típico del sitio menos 5 °C (nunca más templada que "
            "-10 °C). Si conocés la mínima récord de la zona, cargala acá."
        )
        add("tmin", "Temperatura mínima de diseño", self.design_min_temp_spin, everyone)

        self.optimal_orientation_check = QCheckBox("Usar la orientación óptima del sitio")
        self.optimal_orientation_check.setChecked(True)
        self.optimal_orientation_check.setToolTip(
            "Destildalo para fijar la inclinación y el azimut reales (p. ej. los del techo). En sistemas aislados "
            "la óptima es la que maximiza el mes de menor sol; con seguidores no aplica."
        )
        add("orient", "Orientación", self.optimal_orientation_check, everyone)
        self.tilt_spin = CampoDecimal()
        self.tilt_spin.setRange(0, 90)
        self.tilt_spin.setDecimals(0)
        self.tilt_spin.setValue(30)
        self.tilt_spin.setSuffix(" °")
        add("tilt", "Inclinación de los paneles", self.tilt_spin, everyone)
        self.azimuth_spin = CampoDecimal()
        self.azimuth_spin.setRange(0, 359)
        self.azimuth_spin.setDecimals(0)
        self.azimuth_spin.setValue(0)
        self.azimuth_spin.setSuffix(" °")
        self.azimuth_spin.setToolTip("0° = norte, 90° = este, 180° = sur, 270° = oeste.")
        add("azimuth", "Azimut (0° = norte, 90° = este)", self.azimuth_spin, everyone)
        self.optimal_orientation_check.toggled.connect(self._sync_orientation_inputs)

        with_choice = (InstallationType.RESIDENTIAL.value, InstallationType.HYBRID.value,
                       InstallationType.COMMERCIAL_INDUSTRIAL.value)
        self.sizing_criterion_combo = QComboBox()
        for key in (CRITERION_COVERAGE, CRITERION_KWP):
            self.sizing_criterion_combo.addItem(CRITERION_LABELS[key], key)
        self.sizing_criterion_combo.setToolTip(
            "Cobertura: la potencia sale del consumo anual y el porcentaje a cubrir. Potencia objetivo: la "
            "fijás vos (p. ej. lo que entra en el techo o lo que pidió el cliente)."
        )
        add("criterion", "Criterio de dimensionamiento", self.sizing_criterion_combo, with_choice)
        self.utility_criterion_label = QLabel(CRITERION_LABELS[CRITERION_KWP] + " (la planta inyecta todo)")
        add("criterion_u", "Criterio de dimensionamiento", self.utility_criterion_label,
            (InstallationType.UTILITY_SCALE.value,))
        self.off_grid_criterion_label = QLabel("Por el mes más desfavorable (con 10 % de margen)")
        self.off_grid_criterion_label.setToolTip("El arreglo cubre el consumo diario del mes con menos sol, más 10 %.")
        add("criterion_o", "Criterio de dimensionamiento", self.off_grid_criterion_label,
            (InstallationType.OFF_GRID.value,))

        self.sizing_coverage_spin = CampoDecimal()
        self.sizing_coverage_spin.setRange(0.05, 1.0)
        self.sizing_coverage_spin.setSingleStep(0.05)
        self.sizing_coverage_spin.setDecimals(2)
        self.sizing_coverage_spin.setValue(0.8)
        self.sizing_coverage_spin.setToolTip("Fracción del consumo anual a cubrir (la misma del paso Consumo).")
        add("coverage", "Cobertura objetivo (0-1)", self.sizing_coverage_spin, with_choice)

        self.target_kwp_spin = CampoDecimal()
        self.target_kwp_spin.setRange(0, 1_000_000)
        self.target_kwp_spin.setDecimals(1)
        self.target_kwp_spin.setSuffix(" kWp")
        self.target_kwp_spin.setSpecialValueText("(indicá la potencia)")
        add("kwp", "Potencia objetivo", self.target_kwp_spin, (*with_choice, InstallationType.UTILITY_SCALE.value))
        self.sizing_criterion_combo.currentIndexChanged.connect(self._sync_criterion_inputs)
        self.target_kwp_spin.valueChanged.connect(self._on_target_kwp_typed)

        self.autonomy_hours_spin = CampoDecimal()
        self.autonomy_hours_spin.setRange(1, 96)
        self.autonomy_hours_spin.setValue(12)
        self.autonomy_hours_spin.setSuffix(" h")
        add("hours", "Autonomía de la batería", self.autonomy_hours_spin, (InstallationType.HYBRID.value,))

        self.autonomy_days_spin = CampoDecimal()
        self.autonomy_days_spin.setRange(0.5, 10)
        self.autonomy_days_spin.setSingleStep(0.5)
        self.autonomy_days_spin.setValue(1.0)
        self.autonomy_days_spin.setSuffix(" días")
        add("days", "Autonomía del banco de baterías", self.autonomy_days_spin, (InstallationType.OFF_GRID.value,))

        utility = (InstallationType.UTILITY_SCALE.value,)
        self.mounting_combo = QComboBox()
        for mounting, label in ((MountingType.TRACKER_1AXIS, "Seguidor de 1 eje"), (MountingType.TRACKER_2AXIS, "Seguidor de 2 ejes"),
                                (MountingType.GROUND_FIXED, "Estructura fija")):
            self.mounting_combo.addItem(label, mounting)
        add("mount", "Tipo de montaje", self.mounting_combo, utility)
        self.panels_per_table_spin = _int_spin(28, 1, 200)
        add("ppt", "Paneles por mesa", self.panels_per_table_spin, utility)
        self.table_length_spin = _metric_spin(32.0, " m")
        add("tl", "Largo de la mesa", self.table_length_spin, utility)
        self.table_width_spin = _metric_spin(2.3, " m")
        add("tw", "Ancho (cuerda) de la mesa", self.table_width_spin, utility)
        self.tables_per_row_spin = _int_spin(20, 1, 500)
        add("tpr", "Mesas por fila", self.tables_per_row_spin, utility)
        self.gcr_spin = CampoDecimal()
        self.gcr_spin.setRange(0.1, 0.9)
        self.gcr_spin.setSingleStep(0.05)
        self.gcr_spin.setValue(0.35)
        add("gcr", "Ground Coverage Ratio (GCR)", self.gcr_spin, utility)
        self.mounting_combo.currentIndexChanged.connect(self._sync_orientation_inputs)
        self._sync_orientation_inputs()
        return group

    def _sync_orientation_inputs(self, *_args) -> None:
        project = self._state.current_project
        tracker = (
            project is not None and project.installation_type == InstallationType.UTILITY_SCALE
            and MountingType(self.mounting_combo.currentData()).is_tracker
        )
        # Con seguidor la orientación la da el propio seguidor.
        self.optimal_orientation_check.setEnabled(not tracker)
        manual = not tracker and not self.optimal_orientation_check.isChecked()
        self.tilt_spin.setEnabled(manual)
        self.azimuth_spin.setEnabled(manual)

    def _update_mode_visibility(self) -> None:
        project = self._state.current_project
        mode = project.installation_type.value if project is not None else InstallationType.RESIDENTIAL.value
        for widget in self._mode_rows.get("_all_rows", []):
            widget.setVisible(False)
        for widget in self._mode_rows.get(mode, []):
            widget.setVisible(True)
        uses_battery = mode in (InstallationType.OFF_GRID.value, InstallationType.HYBRID.value)
        self.battery_group.setVisible(uses_battery)
        self.cost_battery_widgets_visible(uses_battery)
        self._sync_tariff_rows(InstallationType(mode))
        self._sync_default_terms(InstallationType(mode))
        self.consumption_group.setTitle(
            "Consumo y cobertura" if mode != InstallationType.UTILITY_SCALE.value
            else "Consumo local (opcional: la planta inyecta toda su producción)"
        )
        self._sync_orientation_inputs()
        self._sync_criterion_inputs()

    def _sizing_criterion(self) -> str:
        """Criterio con que se fija la potencia según el tipo de proyecto y lo elegido."""
        project = self._state.current_project
        kind = project.installation_type if project is not None else InstallationType.RESIDENTIAL
        if kind == InstallationType.UTILITY_SCALE:
            return CRITERION_KWP
        if kind == InstallationType.OFF_GRID:
            return CRITERION_COVERAGE  # no se usa: el aislado va por el mes más desfavorable
        return self.sizing_criterion_combo.currentData() or CRITERION_COVERAGE

    def _on_target_kwp_typed(self, value: float) -> None:
        """Cargar una potencia objetivo es elegir ese criterio (así funcionaba en C&I)."""
        if value > 0 and not self._restoring_inputs:
            self.sizing_criterion_combo.setCurrentIndex(self.sizing_criterion_combo.findData(CRITERION_KWP))

    def _sync_criterion_inputs(self, *_args) -> None:
        by_kwp = self._sizing_criterion() == CRITERION_KWP
        self.sizing_coverage_spin.setEnabled(not by_kwp)
        project = self._state.current_project
        kind = project.installation_type if project is not None else InstallationType.RESIDENTIAL
        self.coverage_spin.setEnabled(not by_kwp and kind in (
            InstallationType.RESIDENTIAL, InstallationType.HYBRID, InstallationType.COMMERCIAL_INDUSTRIAL))

    def _target_kwp_for_sizing(self) -> float | None:
        if self._sizing_criterion() != CRITERION_KWP:
            return None
        return self.target_kwp_spin.value() or None

    def _offer_compatible_alternatives(self, error: PanelInverterMismatchError) -> None:
        """Panel e inversor incompatibles: en vez de solo avisar, explica por
        qué y ofrece equipos del catálogo que sí funcionan; si el usuario
        elige uno, lo selecciona y vuelve a dimensionar."""
        if self._in_batch:  # comparando alternativas: sin diálogo; el motivo va a la tabla
            QMessageBox.warning(self, "No se pudo dimensionar", str(error))
            return
        advice = advise_panel_inverter_mismatch(error, self._state.catalog)
        self._append_result("\n--- No se pudo dimensionar ---\n" + str(error) + "\n\n" + advice.as_text())
        dialog = PanelInverterMismatchDialog(str(error), advice, self)
        dialog.exec()
        if dialog.chosen_inverter:
            self.inverter_picker.set_selected(dialog.chosen_inverter)
        elif dialog.chosen_panel:
            self.panel_picker.set_selected(dialog.chosen_panel)
        else:
            return
        self._run_sizing()

    def _perform_sizing(self, panel_name: str, inverter_name: str, weather: WeatherSeries) -> None:
        from engine.sizing import UtilityLayoutParams, size_system

        project = self._state.current_project
        panel = self._state.catalog.panels.get(panel_name)
        inverter = self._state.catalog.inverters.get(inverter_name)
        battery = self._selected_battery()
        installation_type = project.installation_type
        if installation_type in (InstallationType.OFF_GRID, InstallationType.HYBRID) and battery is None:
            QMessageBox.warning(self, "Falta la batería", "Este tipo de instalación necesita una batería: elegila en el paso Catálogo.")
            return

        if self._sizing_criterion() == CRITERION_KWP and not self.target_kwp_spin.value():
            QMessageBox.warning(self, "Falta la potencia objetivo",
                                "Elegiste dimensionar por potencia objetivo: indicá los kWp en «Potencia objetivo».")
            return
        try:
            result = size_system(
                installation_type, weather, panel, inverter,
                annual_consumption_kwh=self.consumption_spin.value(),
                target_coverage=self.coverage_spin.value(),
                target_kwp=self._target_kwp_for_sizing(),
                battery=battery,
                autonomy_hours=self.autonomy_hours_spin.value(),
                autonomy_days=self.autonomy_days_spin.value(),
                utility=UtilityLayoutParams(
                    panels_per_table=int(self.panels_per_table_spin.value()),
                    table_length_m=self.table_length_spin.value(), table_width_m=self.table_width_spin.value(),
                    tables_per_row=int(self.tables_per_row_spin.value()),
                    mounting_type=MountingType(self.mounting_combo.currentData()), gcr=self.gcr_spin.value(),
                ),
                max_dc_ac_ratio=self.max_dcac_spin.value(),
                min_cell_temp_c=(
                    None if self.design_min_temp_spin.value() <= _AUTO_MIN_TEMP else self.design_min_temp_spin.value()
                ),
                **self._orientation_override(),
            )
        except PanelInverterMismatchError as exc:
            self._offer_compatible_alternatives(exc)
            return
        except ValueError as exc:
            QMessageBox.critical(self, "No se pudo dimensionar", str(exc))
            return
        except Exception as exc:
            QMessageBox.critical(self, "Error inesperado al dimensionar", str(exc))
            return

        design = self._state.design
        design.panel_name = panel_name
        design.inverter_name = inverter_name
        design.battery_name = battery.name if battery is not None and result.n_batteries else None
        design.sizing_result = result
        design.weather = weather
        # Un dimensionamiento nuevo invalida lo calculado después con el anterior.
        design.simulation_summary = design.economic_result = design.capex = design.energy_balance = None
        design.compliance_issues = []

        rows = system_summary_rows(result, panel, inverter, battery)
        rows["Datos climáticos"] = weather.source_label
        self.sizing_table.set_pairs(list(rows.items()))
        self.sizing_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeToContents)
        self._show_diagrams(result, panel, inverter)
        self._show_calc_steps(result, panel, inverter, battery)

        self._append_result("\n--- Dimensionamiento ---\n" + "\n".join(f"{k}: {v}" for k, v in rows.items()))
        warnings = []
        if weather.is_fallback:
            warnings.append(_FALLBACK_WARNING)
        if inverter.nominal_efficiency_pct < 85:
            warnings.append(
                f"El inversor tiene una eficiencia nominal de {num(inverter.nominal_efficiency_pct)} % (potencia AC / "
                "potencia DC de referencia): si es un inversor propio cargado con una versión anterior, "
                "seguramente se ingresó la potencia FV máxima de entrada. Volvé a cargarlo en Catálogo con la "
                "eficiencia de la ficha, o la producción quedará subestimada."
            )
        dc_ac = result.array_kwp * 1000 / (result.n_inverters * inverter.pac_max_w) if inverter.pac_max_w else 0.0
        # En un aislado el inversor se elige por la demanda, no por los paneles.
        off_grid = result.installation_type == InstallationType.OFF_GRID
        if dc_ac > 1.4:
            warnings.append(
                f"Relación DC/AC de {num(dc_ac, 2)}: habrá recorte de potencia en las horas pico. "
                "Elegí un inversor mayor o bajá el máximo DC/AC para sumar inversores."
            )
        elif 0 < dc_ac < 0.8 and not off_grid:
            warnings.append(f"Relación DC/AC de {num(dc_ac, 2)}: el inversor trabaja subutilizado.")
        self.sizing_warning_label.setText("\n".join(warnings))
        for warning in warnings:
            self._append_result("ATENCIÓN: " + warning)

        dcac_tone = "good" if dc_ac <= 1.4 and (dc_ac >= 0.8 or off_grid) else "warn"
        cards = [
            ("Potencia del arreglo", f"{num(result.array_kwp, 2)} kWp", None),
            ("Paneles", f"{num(result.n_panels)} × {num(panel.stc_power_w)} W", None),
            ("Inversores", f"{result.n_inverters} × {num(inverter.pac_max_w / 1000, 1)} kW", None),
        ]
        if result.n_batteries:
            cards.append(("Baterías", f"{result.n_batteries} × {num(battery.nominal_capacity_kwh, 1)} kWh", None))
        cards.append(("Relación DC/AC", f"{num(dc_ac, 2)}", dcac_tone))
        self.sizing_kpis.set_cards(cards)
        self._mark_calculated("sizing")
        self._run_electrical()
        if self._chain_after_sizing:
            self._chain_after_sizing = False
            self._run_simulation()
            if self._state.design.simulation_summary is not None:
                self._run_economics()

    def _calc_steps(self, sizing, panel, inverter, battery):
        return sizing_calculation_steps(
            sizing, panel, inverter,
            annual_consumption_kwh=self.consumption_spin.value(), target_coverage=self.coverage_spin.value(),
            battery=battery, autonomy_hours=self.autonomy_hours_spin.value(),
            autonomy_days=self.autonomy_days_spin.value(),
        )

    def _show_calc_steps(self, sizing, panel, inverter, battery) -> None:
        steps = self._calc_steps(sizing, panel, inverter, battery)
        # Todas las columnas al ancho de la página y el texto partido en renglones:
        # al ancho del contenido, la tabla se salía por la derecha.
        self.calc_steps_table.setWordWrap(True)
        self.calc_steps_table.set_rows(CALC_STEP_HEADERS, calc_step_rows(steps), align_right_from=None,
                                       stretch_first=False)
        self.calc_steps_title.setVisible(True)

    def _orientation_override(self) -> dict[str, float]:
        if self.optimal_orientation_check.isChecked():
            return {}
        return {"tilt_deg": self.tilt_spin.value(), "azimuth_deg": self.azimuth_spin.value()}

    def _selected_battery(self):
        name = self.battery_combo.currentText().strip()
        if not name or name not in self._state.catalog.batteries:
            return None
        return self._state.catalog.batteries.get(name)

    def _diagram_svgs(self, sizing, panel, inverter) -> tuple[str, str, str, str]:
        """Unifilar, plano en planta y vista 3D de todo el sistema (todos los inversores)."""
        unifilar = generate_single_line_diagram_svg(self._single_line_data(sizing, panel, inverter))
        project = self._state.current_project
        layout = build_system_layout(
            [(g.string_configuration.strings_per_inverter, g.string_configuration.panels_per_string, g.count)
             for g in sizing.inverter_groups],
            panel.length_m or 1.9, panel.width_m or 1.0,
            sizing.tilt_deg, sizing.azimuth_deg, project.site.latitude if project is not None else -33.0,
            orientation=self.panel_orientation_combo.currentData() or "portrait",
            panels_per_row=int(self.panels_per_row_spin.value()) or None,
            mount=DrawingMount(self.drawing_mount_combo.currentData() or DrawingMount.FLUSH.value),
        )
        plan = array_plan_svg(layout)
        sun_az, sun_el, sun_label = self._sun_for_drawing()
        view3d = installation_3d_svg(
            layout, sun_azimuth_deg=sun_az, sun_elevation_deg=sun_el, sun_label=sun_label,
            yaw_deg=self.view_yaw_slider.value(),
        )
        note = f"{sizing.n_inverters} inversores, {num(sizing.n_panels)} paneles" if sizing.n_inverters > 1 else ""
        return unifilar, plan, view3d, note

    def _sun_for_drawing(self) -> tuple[float | None, float | None, str]:
        """Posición del sol en el sitio para el momento elegido (hora solar)."""
        project = self._state.current_project
        key = self.sun_moment_combo.currentData() or "winter_noon"
        if project is None:
            return None, None, "sol del 21 de junio al mediodía"
        site = project.site
        south = site.latitude < 0
        season, moment = key.split("_")
        winter = season == "winter"
        month_day = ("06-21" if winter else "12-21") if south else ("12-21" if winter else "06-21")
        times = pd.date_range(f"2025-{month_day} 00:00", periods=288, freq="5min", tz=site.timezone)
        pos = compute_solar_position(site, times)
        noon = int(pos["apparent_elevation"].to_numpy().argmax())
        offset = {"noon": 0, "9": -36, "15": 36}[moment]  # ±3 h de hora solar
        row = pos.iloc[max(0, min(len(pos) - 1, noon + offset))]
        day = "21 de junio" if month_day == "06-21" else "21 de diciembre"
        when = {"noon": "al mediodía", "9": "a las 9 h solar", "15": "a las 15 h solar"}[moment]
        return float(row["azimuth"]), float(max(row["apparent_elevation"], 1.0)), f"sol del {day} {when}"

    def _single_line_data(self, sizing, panel, inverter) -> SingleLineDiagramData:
        cfg = sizing.inverter_groups[0].string_configuration
        electrical = self._state.design.electrical
        phases = 3 if inverter.vac_nominal_v >= 300 else 1
        grid = sizing.installation_type != InstallationType.OFF_GRID
        data = SingleLineDiagramData(
            array_kwp=sizing.array_kwp, n_strings=cfg.strings_per_inverter, panels_per_string=cfg.panels_per_string,
            mppt_inputs=cfg.mppt_inputs,
            panel_name=panel.name,
            inverter_name=inverter.name, n_inverters=sizing.n_inverters,
            panel_power_w=panel.stc_power_w, inverter_power_kw=inverter.pac_max_w / 1000,
            grid_text=(f"{'Red trifásica' if phases == 3 else 'Red monofásica'} {num(inverter.vac_nominal_v)} V"
                       if grid else f"{'Trifásico' if phases == 3 else 'Monofásico'} {num(inverter.vac_nominal_v)} V"),
            has_grid=grid,
            battery_text=(f"{sizing.n_batteries} × {self._state.design.battery_name} "
                          f"({num(sizing.battery_bank_usable_kwh, 1)} kWh útiles)" if sizing.n_batteries else None),
        )
        data.n_strings = sizing.n_strings_total
        data.lanes = [
            InverterLane(n_strings=g.string_configuration.strings_per_inverter,
                         panels_per_string=g.string_configuration.panels_per_string, count=g.count,
                         mppt_inputs=g.string_configuration.mppt_inputs)
            for g in sizing.inverter_groups
        ]
        if electrical is None:
            return data
        group = electrical.groups[0]

        def device(kind, prefix=""):
            return next((p.device for p in group.protections
                         if p.device.protection_type == kind and p.device.name.startswith(prefix)), None)

        fuse = device(ProtectionType.FUSE)
        breaker = device(ProtectionType.CIRCUIT_BREAKER, "Interruptor termo")
        rcd = device(ProtectionType.CIRCUIT_BREAKER, "Interruptor diferencial")
        switch = device(ProtectionType.DISCONNECT_SWITCH)
        spd_dc = device(ProtectionType.SURGE_PROTECTOR, "DPS DC")
        spd_ac = device(ProtectionType.SURGE_PROTECTOR, "DPS AC")
        dc, ac = group.dc_cable, group.ac_cable
        data.dc_fuse_rating_a = fuse.rated_current_a if fuse is not None else None
        data.ac_breaker_rating_a = breaker.rated_current_a if breaker is not None else None
        data.has_surge_protection = spd_dc is not None
        data.string_voc_cold_v = group.string_voc_cold_v
        data.dc_switch_text = f"{num(switch.rated_current_a)} A · {num(switch.rated_voltage_v)} V" if switch else None
        data.rcd_text = rcd.name.removeprefix("Interruptor diferencial ") if rcd is not None else None
        data.spd_dc_text = spd_dc.name.split(", ", 1)[-1] if spd_dc is not None else None
        data.spd_ac_text = spd_ac.name.split(", ", 1)[-1] if spd_ac is not None else None
        data.dc_cable_text = f"Cable solar {num_trim(dc.section_mm2)} mm² · {num(dc.length_m)} m"
        data.ac_cable_text = f"{4 if ac.phases == 3 else 2} × {num_trim(ac.section_mm2)} mm² · {num(ac.length_m)} m"
        data.pe_text = f"{num_trim(electrical.pe_section_mm2)} mm²"
        data.lanes = []
        for sizing_group, elec in zip(sizing.inverter_groups, electrical.groups, strict=False):
            gcfg = sizing_group.string_configuration
            lane_fuse = next((p.device for p in elec.protections if p.device.protection_type == ProtectionType.FUSE), None)
            lane_switch = next((p.device for p in elec.protections
                                if p.device.protection_type == ProtectionType.DISCONNECT_SWITCH), None)
            lane_breaker = next((p.device for p in elec.protections
                                 if p.device.name.startswith("Interruptor termo")), None)
            lane_rcd = next((p.device for p in elec.protections if p.device.name.startswith("Interruptor diferencial")), None)
            data.lanes.append(InverterLane(
                n_strings=gcfg.strings_per_inverter, panels_per_string=gcfg.panels_per_string, count=sizing_group.count,
                mppt_inputs=gcfg.mppt_inputs,
                dc_fuse_rating_a=lane_fuse.rated_current_a if lane_fuse is not None else None,
                dc_switch_text=(f"{num(lane_switch.rated_current_a)} A · {num(lane_switch.rated_voltage_v)} V"
                                if lane_switch is not None else None),
                ac_breaker_rating_a=lane_breaker.rated_current_a if lane_breaker is not None else None,
                rcd_text=lane_rcd.name.removeprefix("Interruptor diferencial ") if lane_rcd is not None else None,
                dc_cable_text=f"Cable solar {num_trim(elec.dc_cable.section_mm2)} mm² · {num(elec.dc_cable.length_m)} m",
                ac_cable_text=(f"{4 if elec.ac_cable.phases == 3 else 2} × {num_trim(elec.ac_cable.section_mm2)} mm² · "
                               f"{num(elec.ac_cable.length_m)} m"),
            ))
        return data

    def _show_diagrams(self, sizing, panel, inverter) -> None:
        unifilar, plan, view3d, note = self._diagram_svgs(sizing, panel, inverter)
        self.unifilar_chart.set_svg(unifilar)
        self.layout_chart.set_svg(plan)
        self.view3d_chart.set_svg(view3d)
        self.unifilar_title.setVisible(True)
        self.layout_title.setVisible(True)
        self.drawing_controls.setVisible(True)
        self.layout_title.setText("La instalación" + (f" — {note}" if note else ""))
