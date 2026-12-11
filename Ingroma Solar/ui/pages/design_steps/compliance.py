"""Paso Normativa: diseño eléctrico (cables y protecciones) y chequeo del paquete normativo."""

from __future__ import annotations

from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QFormLayout,
    QGroupBox,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from engine.electrical import recommend_reference_protections
from engine.electrical.system_design import WiringInputs, design_electrical_system
from engine.formatting import num
from engine.regulations import DesignContext, get_regulation_package
from engine.reports.summaries import (
    CABLE_HEADERS,
    PROTECTION_HEADERS,
    cable_rows,
    protection_rows,
)
from ui.pages.design_steps.common import (
    _metric_spin,
    _percent_spin,
    _section_title,
    _step_intro,
    _wrap_scroll,
)
from ui.widgets.data_table import ResultsTable
from ui.widgets.spinboxes import NoScrollDoubleSpinBox


class ComplianceMixin:
    """Métodos del paso, mezclados en `DesignPage`."""

    def _build_compliance_step(self) -> QWidget:
        container = QWidget()
        layout = QVBoxLayout(container)
        layout.addWidget(_step_intro("Revisá si el diseño cumple con la normativa vigente para el país del sitio."))
        layout.addWidget(self._build_electrical_group())
        self.compliance_button = QPushButton("Chequear normativa")
        self.compliance_button.setObjectName("primaryButton")
        self.compliance_button.clicked.connect(self._run_compliance)
        layout.addWidget(self.compliance_button)
        self.compliance_list = QListWidget()
        layout.addWidget(QLabel("Cumplimiento normativo:"))
        layout.addWidget(self.compliance_list)
        return _wrap_scroll(container)

    def _build_electrical_group(self) -> QGroupBox:
        group = QGroupBox("Cables y protecciones")
        self.electrical_group = group
        outer = QVBoxLayout(group)
        outer.addWidget(_step_intro(
            "Se calculan solos al dimensionar y se actualizan al cambiar estos datos: sección del cable DC de cada "
            "string y del cable AC de cada inversor (por ampacidad y por caída de tensión), conductor de protección "
            "y protecciones. Los equipos DC se eligen para la Voc del string a la temperatura mínima de diseño."
        ))
        form = QFormLayout()
        defaults = WiringInputs()
        self.dc_length_spin = _metric_spin(defaults.dc_length_m, " m")
        self.dc_length_spin.setToolTip("Distancia de un string al inversor, en un sentido (no ida y vuelta).")
        form.addRow("Largo del cable DC (string → inversor)", self.dc_length_spin)
        self.ac_length_spin = _metric_spin(defaults.ac_length_m, " m")
        self.ac_length_spin.setToolTip("Distancia del inversor al tablero o punto de conexión, en un sentido.")
        form.addRow("Largo del cable AC (inversor → tablero)", self.ac_length_spin)
        self.dc_drop_spin = _percent_spin(defaults.dc_max_drop_pct, minimum=0.5, maximum=5.0)
        form.addRow("Caída de tensión admitida DC", self.dc_drop_spin)
        self.ac_drop_spin = _percent_spin(defaults.ac_max_drop_pct, minimum=0.5, maximum=5.0)
        form.addRow("Caída de tensión admitida AC", self.ac_drop_spin)
        self.derating_spin = NoScrollDoubleSpinBox()
        self.derating_spin.setRange(0.3, 1.0)
        self.derating_spin.setSingleStep(0.05)
        self.derating_spin.setDecimals(2)
        self.derating_spin.setValue(defaults.derating)
        self.derating_spin.setToolTip(
            "Corrige la corriente admisible de los cables por temperatura ambiente y agrupamiento. Sobre techo, "
            "a pleno sol, 0,7 a 0,8; en interior ventilado, 0,9 a 1."
        )
        form.addRow("Factor de corrección (temperatura y agrupamiento)", self.derating_spin)
        outer.addLayout(form)
        self.electrical_status = QLabel("Dimensioná el sistema para calcular cables y protecciones.")
        self.electrical_status.setObjectName("mutedLabel")
        self.electrical_status.setWordWrap(True)
        outer.addWidget(self.electrical_status)
        self.cables_title = _section_title("Cables")
        self.cables_table = ResultsTable()
        self.protections_title = _section_title("Protecciones")
        self.protections_table = ResultsTable()
        for widget in (self.cables_title, self.cables_table, self.protections_title, self.protections_table):
            widget.setVisible(False)
            outer.addWidget(widget)
        for spin in (self.dc_length_spin, self.ac_length_spin, self.dc_drop_spin, self.ac_drop_spin, self.derating_spin):
            spin.valueChanged.connect(self._run_electrical)
        return group

    def _electrical_input_rows(self) -> dict[str, str]:
        w = self._wiring_inputs()
        return {
            "Largo del cable DC (string → inversor, un sentido)": f"{num(w.dc_length_m)} m",
            "Largo del cable AC (inversor → tablero, un sentido)": f"{num(w.ac_length_m)} m",
            "Caída de tensión admitida DC / AC": f"{num(w.dc_max_drop_pct, 1)} % / {num(w.ac_max_drop_pct, 1)} %",
            "Factor de corrección de la ampacidad": num(w.derating, 2),
            "Temperatura mínima de diseño (Voc)": f"{num(self._state.design.sizing_result.min_cell_temp_c)} °C",
        }

    def _wiring_inputs(self) -> WiringInputs:
        return WiringInputs(
            dc_length_m=self.dc_length_spin.value(), ac_length_m=self.ac_length_spin.value(),
            dc_max_drop_pct=self.dc_drop_spin.value(), ac_max_drop_pct=self.ac_drop_spin.value(),
            derating=self.derating_spin.value(),
        )

    def _clear_electrical(self, message: str = "Dimensioná el sistema para calcular cables y protecciones.") -> None:
        self._state.design.electrical = None
        self.electrical_status.setText(message)
        for widget in (self.cables_title, self.cables_table, self.protections_title, self.protections_table):
            widget.setVisible(False)

    def _run_electrical(self, *_args) -> None:
        """Calcula cables y protecciones del dimensionamiento vigente (sin avisos
        modales: corre solo al dimensionar y con cada cambio de los datos)."""
        if self._restoring_inputs:
            return
        design = self._state.design
        sizing = design.sizing_result
        if sizing is None or not design.panel_name or not design.inverter_name:
            self._clear_electrical()
            return
        panel = self._state.catalog.panels.get(design.panel_name)
        inverter = self._state.catalog.inverters.get(design.inverter_name)
        try:
            electrical = design_electrical_system(
                panel, inverter, [(g.string_configuration, g.count) for g in sizing.inverter_groups],
                self._wiring_inputs(), min_cell_temp_c=sizing.min_cell_temp_c,
            )
        except ValueError as exc:
            self._clear_electrical(f"No se pudieron dimensionar los cables: {exc}")
            return
        design.electrical = electrical
        self.cables_table.set_rows(CABLE_HEADERS, cable_rows(electrical), align_right_from=None, stretch_last_only=True)
        self.protections_table.set_rows(
            PROTECTION_HEADERS, protection_rows(electrical), align_right_from=None, stretch_last_only=True
        )
        for widget in (self.cables_title, self.cables_table, self.protections_title, self.protections_table):
            widget.setVisible(True)
        dc, ac = electrical.groups[0].dc_cable, electrical.groups[0].ac_cable
        status = (
            f"Cable DC {num(dc.section_mm2, 1).removesuffix(',0')} mm² ({num(dc.voltage_drop_pct, 2)} % de caída) · "
            f"cable AC {num(ac.section_mm2, 1).removesuffix(',0')} mm² ({num(ac.voltage_drop_pct, 2)} %) · "
            f"PE {num(electrical.pe_section_mm2, 1).removesuffix(',0')} mm²"
        )
        if electrical.warnings:
            status += "\nATENCIÓN: " + " · ".join(electrical.warnings)
        self.electrical_status.setText(status)
        if panel is not None and inverter is not None and not self.unifilar_chart.isHidden():
            self._show_diagrams(sizing, panel, inverter)

    def _run_compliance(self) -> None:
        project = self._require_project()
        design = self._state.design
        if project is None or design.sizing_result is None:
            QMessageBox.warning(self, "Falta el dimensionamiento", "Calculá el dimensionamiento primero.")
            return

        context = DesignContext(
            project=project, array_kwp=design.sizing_result.array_kwp,
            panel=self._state.catalog.panels.get(design.panel_name),
            inverter=self._state.catalog.inverters.get(design.inverter_name),
            string_configuration=design.sizing_result.string_configuration,
            string_configurations=[g.string_configuration for g in design.sizing_result.inverter_groups],
            # Con cables y protecciones calculados se verifican; sin ellos, un solo aviso.
            protections_specified=design.electrical is not None,
            dc_cable=design.electrical.dc_cable if design.electrical is not None else None,
            ac_cable=design.electrical.ac_cable if design.electrical is not None else None,
            grounding_cable=design.electrical.grounding_cable if design.electrical is not None else None,
            electrical=design.electrical,
            protections=design.electrical.protection_devices if design.electrical is not None else [],
            min_cell_temp_c=design.sizing_result.min_cell_temp_c,
            max_cell_temp_c=design.sizing_result.max_cell_temp_c,
        )
        try:
            issues = get_regulation_package(project.site.country).check_compliance(context)
        except Exception as exc:
            QMessageBox.critical(self, "No se pudo chequear la normativa", str(exc))
            return
        design.compliance_issues = issues

        self.compliance_list.clear()
        if not issues:
            self.compliance_list.addItem("Sin observaciones con los datos de diseño disponibles.")
        for issue in issues:
            item = QListWidgetItem(f"[{issue.severity.upper()}] {issue.code}: {issue.message}")
            item.setForeground(QColor("#b91c1c" if issue.severity == "error" else "#b45309"))
            self.compliance_list.addItem(item)
        if design.electrical is None:
            for linea in self._reference_protection_lines(context):
                self.compliance_list.addItem(QListWidgetItem(linea))

    @staticmethod
    def _reference_protection_lines(context: DesignContext) -> list[str]:
        """Valores de referencia de las protecciones (fusible de string, Isc de DC y
        interruptor AC) por configuración de string; preliminares, buenas prácticas
        IEC 60364-7-712 / NEC 690. Vacío si faltan panel o inversor."""
        panel, inverter = context.panel, context.inverter
        if panel is None or inverter is None:
            return []
        lineas, vistos = [], set()
        for cfg in context.all_string_configurations():
            if cfg.max_strings_per_mppt in vistos:
                continue
            vistos.add(cfg.max_strings_per_mppt)
            ref = recommend_reference_protections(
                panel.i_sc_ref, cfg.max_strings_per_mppt, inverter.pac_max_w, inverter.vac_nominal_v,
                module_max_series_fuse_a=panel.max_series_fuse_a)
            fusible = (f"fusible de string {ref.string_fuse_a:g} A" if ref.string_fuse_a is not None
                       else "sin fusible de string (≤ 2 strings en paralelo)")
            if ref.string_fuse_exceeds_module:
                fusible += f" (¡supera el fusible serie máximo del panel, {ref.module_max_series_fuse_a:g} A!)"
            lineas.append(
                f"[REFERENCIA] {cfg.max_strings_per_mppt} string(s) en paralelo por MPPT: {fusible}; Isc DC máx. "
                f"{num(ref.max_dc_short_circuit_a, 1)} A; interruptor AC {ref.ac_breaker_a:g} A "
                f"({num(ref.ac_nominal_current_a, 1)} A nominales, {'trifásico' if ref.ac_phases == 3 else 'monofásico'})."
            )
        return lineas
