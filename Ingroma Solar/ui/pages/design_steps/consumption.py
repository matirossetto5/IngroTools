"""Paso Consumo: facturas, artefactos y curva de carga."""

from __future__ import annotations

from PySide6.QtWidgets import (
    QFormLayout,
    QGroupBox,
    QMessageBox,
    QVBoxLayout,
    QWidget,
)

from engine.consumption import (
    estimate_tariff_from_bills,
)
from engine.formatting import num
from ui.pages.design_steps.common import (
    _step_intro,
    _wrap_scroll,
)
from ui.widgets.consumption_editor import ConsumptionEditor
from ui.widgets.spinboxes import NoScrollDoubleSpinBox


class ConsumptionMixin:
    """Métodos del paso, mezclados en `DesignPage`."""

    def _build_consumption_step(self) -> QWidget:
        container = QWidget()
        layout = QVBoxLayout(container)
        layout.addWidget(_step_intro("Indicá el consumo anual del sitio y qué porcentaje querés cubrir con energía solar."))
        layout.addWidget(self._build_consumption_group())
        layout.addStretch()
        return _wrap_scroll(container)

    def _build_consumption_group(self) -> QGroupBox:
        group = QGroupBox("Consumo y cobertura")
        self.consumption_group = group
        layout = QVBoxLayout(group)

        self.consumption_editor = ConsumptionEditor(
            self._state.catalog.appliances, on_appliance_added=self._state.save_catalog
        )
        self.consumption_spin = self.consumption_editor.total_spin
        self.consumption_editor.bills_changed.connect(self._persist_consumption)
        self.consumption_editor.consumption_applied.connect(self._on_consumption_applied)
        self.consumption_editor.load_shape_combo.currentIndexChanged.connect(self._persist_consumption)
        # Un total tipeado a mano también se guarda en el proyecto (antes se perdía al reabrirlo).
        self.consumption_spin.editingFinished.connect(self._persist_consumption)
        layout.addWidget(self.consumption_editor)

        self.coverage_spin = NoScrollDoubleSpinBox()
        self.coverage_spin.setRange(0.05, 1.0)
        self.coverage_spin.setSingleStep(0.05)
        self.coverage_spin.setValue(0.8)
        coverage_form = QFormLayout()
        coverage_form.addRow("Cobertura objetivo (0-1)", self.coverage_spin)
        layout.addLayout(coverage_form)

        return group

    def _load_consumption(self, project) -> None:
        """Carga en el editor el consumo guardado del proyecto (o lo deja en
        blanco si es nuevo), para no arrastrar datos del proyecto anterior."""
        self._loading_consumption = True
        try:
            self.consumption_editor.reset()
            if project is not None:
                self.consumption_editor.set_bills(project.consumption_bills)
                self.consumption_editor.set_load_shape(project.load_shape)
                if project.annual_consumption_kwh:
                    analysis = self.consumption_editor.analysis()
                    monthly = analysis.monthly_kwh if analysis and project.consumption_bills else None
                    profile = project.load_profile_12x24
                    if profile:
                        source = "Curva de carga medida"
                    elif monthly:
                        source = "Facturas eléctricas"
                    else:
                        source = "Total anual guardado en el proyecto"
                    self.consumption_editor.set_annual_consumption(
                        project.annual_consumption_kwh, monthly, source, profile
                    )
                    self.prelim_consumption_spin.setValue(project.annual_consumption_kwh)
        finally:
            self._loading_consumption = False

    def _persist_consumption(self) -> None:
        """Guarda en el proyecto las facturas, el perfil y el consumo adoptado,
        conservando su cliente y estado en la base."""
        project = self._state.current_project
        if project is None or self._loading_consumption:
            return
        project.consumption_bills = self.consumption_editor.bills()
        project.load_shape = self.consumption_editor.load_shape()
        project.load_profile_12x24 = self.consumption_editor.load_profile()
        project.annual_consumption_kwh = self.consumption_spin.value()
        try:
            try:
                record = self._state.repository.get_project(project.id)
                client_id, status = record.client_id, record.status
            except KeyError:
                client_id, status = self._state.current_client_id, None
            if status is None:
                self._state.repository.save_project(project, client_id)
            else:
                self._state.repository.save_project(project, client_id, status)
        except Exception as exc:
            self._append_result(f"No se pudo guardar el consumo en el proyecto: {exc}")

    def _on_consumption_applied(self) -> None:
        self.prelim_consumption_spin.setValue(self.consumption_spin.value())
        self._persist_consumption()
        self._append_result(
            f"Consumo adoptado: {num(self.consumption_spin.value())} kWh/año ({self.consumption_editor.source_description()})"
        )

    def _use_bill_price(self) -> None:
        estimate = estimate_tariff_from_bills(self.consumption_editor.bills())
        if estimate is None:
            QMessageBox.information(
                self, "Sin importes", "Ninguna factura cargada informa el importe: cargalo en el paso Consumo."
            )
            return
        self.tariff_spin.setValue(estimate.price_per_kwh)
        self.fixed_charge_spin.setValue(estimate.fixed_charge_per_month)
        self.tax_spin.setValue(0.0)  # los importes de las facturas ya incluyen impuestos
        self.tier1_limit_spin.setValue(0)
        r2 = f", R² = {num(estimate.r_squared, 2)}" if estimate.r_squared is not None else ""
        self._append_result(
            f"Tarifa estimada de {estimate.n_bills} facturas: $ {num(estimate.price_per_kwh, 2)}/kWh + cargo fijo "
            f"$ {num(estimate.fixed_charge_per_month)}/mes{r2}. {estimate.note}."
        )
