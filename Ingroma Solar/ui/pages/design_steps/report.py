"""Paso Informe: memoria técnica, propuesta al cliente y exportación (PDF, Word, Excel)."""

from __future__ import annotations

import webbrowser
from pathlib import Path

from PySide6.QtCore import QUrl
from PySide6.QtWidgets import (
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from engine.diagrams import (
    build_battery_datasheet,
    build_inverter_datasheet,
    build_pv_module_datasheet,
)
from engine.diagrams.sun_path import sun_path_svg
from engine.formatting import num
from engine.models.enums import InstallationType
from engine.reports import (
    BOMItem,
    CompanyProfile,
    TechnicalReportData,
    export_budget_xlsx,
    generate_technical_report_html,
)
from engine.reports.proposal import ProposalData, ProposalTerms, default_terms, generate_proposal_html
from engine.reports.summaries import (
    cable_rows,
    loss_rows,
    protection_rows,
    system_summary_rows,
)
from engine.simulation import (
    project_multi_year_production,
)
from ui.branding import logo_data_uri
from ui.dialogs.company_dialog import CompanyDialog
from ui.pages.design_steps.common import (
    _COMPENSATION_LABELS,
    _FALLBACK_WARNING,
    _int_spin,
    _percent_spin,
    _step_intro,
    _wrap_scroll,
    _years_suffix,
)
from ui.widgets.status_banner import FRESH


class ReportMixin:
    """Métodos del paso, mezclados en `DesignPage`."""

    def _build_report_step(self) -> QWidget:
        container = QWidget()
        layout = QVBoxLayout(container)
        layout.addWidget(
            _step_intro("Generá la memoria técnica (con gráficos y tablas) en HTML o PDF, la propuesta para el cliente "
                        "y guardá escenarios para comparar alternativas.")
        )
        buttons_row = QHBoxLayout()
        self.report_button = QPushButton("Generar reporte HTML")
        self.report_button.setObjectName("primaryButton")
        self.report_button.clicked.connect(self._generate_report)
        self.pdf_button = QPushButton("Exportar PDF")
        self.pdf_button.clicked.connect(self._export_pdf)
        self.word_button = QPushButton("Exportar Word")
        self.word_button.clicked.connect(self._export_word)
        self.txt_button = QPushButton("Exportar texto")
        self.txt_button.setToolTip("La misma memoria técnica en texto plano (como en el resto de las herramientas).")
        self.txt_button.clicked.connect(self._export_txt)
        buttons_row.addWidget(self.report_button)
        buttons_row.addWidget(self.pdf_button)
        self.excel_button = QPushButton("Planilla a Excel")
        self.excel_button.setToolTip(
            "Exporta la planilla de materiales y el presupuesto a un .xlsx con los totales como fórmulas."
        )
        self.excel_button.clicked.connect(self._export_excel)
        buttons_row.addWidget(self.word_button)
        buttons_row.addWidget(self.txt_button)
        buttons_row.addWidget(self.excel_button)
        layout.addLayout(buttons_row)
        layout.addWidget(self._build_scenarios_group())
        layout.addWidget(self._build_alternatives_group())
        layout.addWidget(self._build_proposal_group())
        layout.addStretch()
        return _wrap_scroll(container)

    def _build_proposal_group(self) -> QGroupBox:
        group = QGroupBox("Propuesta comercial para el cliente")
        outer = QVBoxLayout(group)
        outer.addWidget(_step_intro(
            "Un documento para el cliente: precio final, ahorro, equipos y garantías, impacto ambiental y "
            "condiciones. Muestra el precio de venta (costo × (1 + margen)), no los costos, y el recupero se "
            "calcula con ese precio. Necesita la economía calculada."
        ))
        form = QFormLayout()
        terms = ProposalTerms()
        self.margin_spin = _percent_spin(terms.margin * 100, maximum=300.0)
        self.margin_spin.setToolTip("Margen sobre el costo total de la instalación (CAPEX del paso Economía).")
        form.addRow("Margen sobre el costo", self.margin_spin)
        self.proposal_price_label = QLabel("Calculá la economía para ver el precio.")
        form.addRow("Precio al cliente", self.proposal_price_label)
        self.validity_days_spin = _int_spin(terms.validity_days, 1, 180)
        self.validity_days_spin.setSuffix(" días")
        form.addRow("Validez de la oferta", self.validity_days_spin)
        self.payment_terms_edit = QLineEdit(terms.payment_terms)
        form.addRow("Forma de pago", self.payment_terms_edit)
        self.installation_time_edit = QLineEdit(terms.installation_time)
        form.addRow("Plazo de instalación", self.installation_time_edit)
        self.includes_text = QPlainTextEdit("\n".join(terms.includes))
        self.includes_text.setMaximumHeight(90)
        form.addRow("Incluye (uno por línea)", self.includes_text)
        self.excludes_text = QPlainTextEdit("\n".join(terms.excludes))
        self.excludes_text.setMaximumHeight(70)
        form.addRow("No incluye (uno por línea)", self.excludes_text)
        for attr, label, value, maximum in (
            ("warranty_panel_product_spin", "Garantía de producto de los paneles", terms.warranty_panel_product_years, 40),
            ("warranty_panel_performance_spin", "Garantía de rendimiento de los paneles", terms.warranty_panel_performance_years, 40),
            ("warranty_inverter_spin", "Garantía del inversor", terms.warranty_inverter_years, 30),
            ("warranty_battery_spin", "Garantía de las baterías", terms.warranty_battery_years, 30),
            ("warranty_installation_spin", "Garantía de la instalación", terms.warranty_installation_years, 20),
        ):
            spin = _int_spin(value, 0, maximum)
            _years_suffix(spin)
            setattr(self, attr, spin)
            form.addRow(label, spin)
        outer.addLayout(form)
        self.margin_spin.valueChanged.connect(self._refresh_proposal_price)

        row = QHBoxLayout()
        self.company_button = QPushButton("Datos de la empresa…")
        self.company_button.clicked.connect(self._edit_company)
        self.proposal_button = QPushButton("Generar propuesta HTML")
        self.proposal_button.setObjectName("primaryButton")
        self.proposal_button.clicked.connect(self._generate_proposal)
        self.proposal_pdf_button = QPushButton("Propuesta en PDF")
        self.proposal_pdf_button.clicked.connect(self._export_proposal_pdf)
        row.addWidget(self.company_button)
        row.addStretch()
        row.addWidget(self.proposal_button)
        row.addWidget(self.proposal_pdf_button)
        outer.addLayout(row)
        return group

    def _build_report_data(self):
        """Arma los datos del reporte a partir del estado actual del diseño.
        Devuelve `None` si todavía no hay dimensionamiento calculado."""
        project = self._state.current_project
        design = self._state.design
        if project is None or design.sizing_result is None:
            return None

        panel = self._state.catalog.panels.get(design.panel_name)
        inverter = self._state.catalog.inverters.get(design.inverter_name)
        battery = self._state.catalog.batteries.get(design.battery_name) if design.battery_name else None
        sizing = design.sizing_result

        diagram_svg, layout_svg, view3d_svg, _ = self._diagram_svgs(sizing, panel, inverter)

        # Los importes del informe van en la moneda con la que se calculó la economía.
        report_usd = design.economic_currency == "USD"
        cur = "US$" if report_usd else "$"
        view = 1.0 / design.economic_exchange_rate if report_usd else 1.0
        bom_items = []
        if design.capex is not None:
            fx = self._cost_to_local() * view  # el cómputo va en pesos, igual que el CAPEX
            bom_items = [
                BOMItem("Paneles", panel.name, sizing.n_panels, "u", self.cost_per_panel_spin.value() * fx),
                BOMItem("Inversor", inverter.name, sizing.n_inverters, "u", self.cost_inverter_spin.value() * fx),
                BOMItem("Estructura", "Estructura de montaje", sizing.n_panels, "u",
                        self.cost_structure_per_panel_spin.value() * fx),
                BOMItem("Eléctrico", "Cableado, protecciones y tablero", 1, "gl", self.cost_bos_spin.value() * fx),
                BOMItem("Instalación", "Mano de obra", 1, "gl", self.cost_labor_spin.value() * fx),
            ]
            if battery is not None:
                bom_items.insert(2, BOMItem("Baterías", battery.name, sizing.n_batteries, "u",
                                            self.cost_battery_spin.value() * fx))
        report_capex = design.capex
        if report_usd and design.capex is not None:
            report_capex = design.capex.scaled(view)

        multi_year = None
        losses_rows = None
        if design.simulation_summary is not None:
            multi_year = project_multi_year_production(
                design.simulation_summary.total_ac_energy_kwh, self._losses.annual_degradation,
                int(self.lifetime_spin.value()),
            )
            losses_rows = loss_rows(self._losses, design.simulation_summary, self._thermal_used, self._shading_loss,
                                    wiring_from_cables=self._wiring_from_cables)
        tariff_rows = assumptions = None
        if design.economic_result is not None and design.tariff_structure is not None:
            t = design.tariff_structure
            tariff_rows = {
                "Precio del kWh": f"$ {num(t.variable_price_per_kwh, 2)}",
                "Cargo fijo mensual": f"$ {num(t.fixed_charge_per_month, 2)}",
                "Tramos": (f"hasta {num(t.tier1_limit_kwh_per_month)} kWh/mes a precio base; el resto a $ {num(t.tier2_price_per_kwh, 2)}"
                           if t.tier1_limit_kwh_per_month else "Sin tramos"),
                "Impuestos": f"{num(t.tax_rate * 100, 1)} %",
            }
            if sizing.installation_type != InstallationType.OFF_GRID:  # un aislado no inyecta
                tariff_rows["Esquema de excedentes"] = _COMPENSATION_LABELS[design.economic_scheme]
                tariff_rows["Precio de inyección"] = f"$ {num(self.export_price_spin.value(), 2)}"
            assumptions = {
                "Vida útil analizada": f"{int(self.lifetime_spin.value())} años",
                "Tasa de descuento": f"{num(self.discount_rate_spin.value(), 1)} %",
                "Escalación anual de la tarifa": f"{num(self.escalation_spin.value(), 1)} %",
                "Crecimiento anual del consumo": f"{num(self.consumption_growth_spin.value(), 1)} %",
                "Degradación anual de los paneles": f"{num(self._losses.annual_degradation * 100, 2)} %",
                "Reemplazo de inversores": (
                    f"año {int(self.inverter_replacement_spin.value())} "
                    f"({cur} {num(self.cost_inverter_spin.value() * self._cost_to_local() * sizing.n_inverters * view)})"
                    if 0 < self.inverter_replacement_spin.value() <= self.lifetime_spin.value() else "Sin reemplazo"
                ),
                **self._battery_assumption_row(sizing, view, cur),
                **(
                    {
                        "Moneda del análisis": "dólares (US$), con el tipo de cambio de cada año",
                        "Tipo de cambio inicial": f"$ {num(design.economic_exchange_rate, 2)} por US$",
                        "Devaluación anual estimada": f"{num(self.devaluation_spin.value(), 1)} %",
                    } if report_usd else {}
                ),
                "Pago inicial": f"{num(self.down_payment_spin.value())} %"
                + (f" (crédito {num(self.loan_rate_spin.value(), 1)} % a {int(self.loan_term_spin.value())} años)"
                   if self.down_payment_spin.value() < 100 else ""),
            }
        return TechnicalReportData(
            company=self._company_for_reports(), project=project,
            array_kwp=sizing.array_kwp, n_panels=sizing.n_panels,
            panel_datasheet=build_pv_module_datasheet(panel), inverter_datasheet=build_inverter_datasheet(inverter),
            battery_datasheet=build_battery_datasheet(battery) if battery is not None else None,
            single_line_diagram_svg=diagram_svg, panel_layout_svg=layout_svg, installation_3d_svg=view3d_svg,
            production_summary=design.simulation_summary, economic_result=design.economic_result,
            energy_balance=design.energy_balance, consumption_source=design.consumption_source,
            compliance_issues=design.compliance_issues, bom_items=bom_items,
            system_rows=system_summary_rows(sizing, panel, inverter, battery),
            daily_profile_kw=design.daily_profile, production_heatmap_kwh=design.heatmap,
            capex=report_capex, tariff_rows=tariff_rows, economic_assumptions=assumptions, currency_symbol=cur,
            cable_rows=cable_rows(design.electrical) if design.electrical is not None else None,
            protection_rows=protection_rows(design.electrical) if design.electrical is not None else None,
            electrical_inputs=self._electrical_input_rows() if design.electrical is not None else None,
            electrical_warnings=design.electrical.warnings if design.electrical is not None else [],
            loss_rows=losses_rows, multi_year_production_kwh=multi_year,
            sun_path_svg=(
                sun_path_svg(project.site, self.obstacle_editor.obstacles())
                if self.obstacle_editor.obstacles() else None
            ),
            weather_source=design.weather.source_label if design.weather is not None else "",
            weather_warning=_FALLBACK_WARNING if design.weather is not None and design.weather.is_fallback else "",
            calc_methods=self._calc_methods(),
            calc_steps=self._calc_steps(sizing, panel, inverter, battery),
        )

    # --- propuesta comercial ---------------------------------------------

    def _sync_default_terms(self, installation_type: InstallationType) -> None:
        """Al abrir otro tipo de proyecto cambia lo que la propuesta incluye y no incluye, salvo que esté editado."""
        texts = [["\n".join(lines) for lines in default_terms(kind)] for kind in InstallationType]
        current = ["\n".join(lines) for lines in default_terms(installation_type)]
        for i, widget in enumerate((self.includes_text, self.excludes_text)):
            if widget.toPlainText() in {pair[i] for pair in texts}:
                widget.setPlainText(current[i])

    def _proposal_terms(self) -> ProposalTerms:
        def lines(widget: QPlainTextEdit) -> list[str]:
            return [line.strip() for line in widget.toPlainText().splitlines() if line.strip()]

        return ProposalTerms(
            margin=self.margin_spin.value() / 100,
            validity_days=int(self.validity_days_spin.value()),
            payment_terms=self.payment_terms_edit.text().strip(),
            installation_time=self.installation_time_edit.text().strip(),
            includes=lines(self.includes_text),
            excludes=lines(self.excludes_text),
            warranty_panel_product_years=int(self.warranty_panel_product_spin.value()),
            warranty_panel_performance_years=int(self.warranty_panel_performance_spin.value()),
            warranty_inverter_years=int(self.warranty_inverter_spin.value()),
            warranty_battery_years=int(self.warranty_battery_spin.value()),
            warranty_installation_years=int(self.warranty_installation_spin.value()),
        )

    def _client_price_local(self) -> float | None:
        capex = self._state.design.capex
        if capex is None:
            return None
        return capex.total * (1 + self.margin_spin.value() / 100)

    def _refresh_proposal_price(self, *_args) -> None:
        price = self._client_price_local()
        if price is None:
            self.proposal_price_label.setText("Calculá la economía para ver el precio.")
            return
        fx = self.exchange_rate_spin.value()
        self.proposal_price_label.setText(f"US$ {num(price / fx)}  (≈ $ {num(price)})")

    def _edit_company(self) -> None:
        dialog = CompanyDialog(self._state.load_company(), self)
        if dialog.exec() and dialog.company is not None:
            try:
                self._state.save_company(dialog.company)
            except OSError as exc:
                QMessageBox.critical(self, "No se pudieron guardar los datos", str(exc))
                return
            self._append_result("Datos de la empresa guardados.")

    def _company_for_reports(self) -> CompanyProfile:
        company = self._state.load_company()
        if not company.logo_data_uri:
            company.logo_data_uri = logo_data_uri()
        return company

    def _build_proposal_html(self) -> str | None:
        """HTML de la propuesta, o `None` si falta la economía (se avisa)."""
        project = self._state.current_project
        design = self._state.design
        if project is None or design.sizing_result is None or design.simulation_summary is None:
            QMessageBox.warning(self, "Falta información", "Dimensioná y simulá el sistema primero.")
            return None
        if design.capex is None or self._evaluate_for_client is None or self._banners["economics"].state != FRESH:
            QMessageBox.warning(
                self, "Falta la economía",
                "Calculá (o recalculá) la economía en el paso Economía: el precio y el ahorro salen de ahí.",
            )
            return None
        terms = self._proposal_terms()
        price_capex = design.capex.scaled(1 + terms.margin)
        economics = self._evaluate_for_client(price_capex)
        balance = design.energy_balance
        battery = self._state.catalog.batteries.get(design.battery_name) if design.battery_name else None
        panel = self._state.catalog.panels.get(design.panel_name)
        inverter = self._state.catalog.inverters.get(design.inverter_name)
        data = ProposalData(
            company=self._company_for_reports(), project=project,
            client_name=project.client_name or "", sizing=design.sizing_result,
            panel=panel, inverter=inverter, battery=battery,
            annual_production_kwh=design.simulation_summary.total_ac_energy_kwh,
            lifetime_production_kwh=float(self._production_by_year.sum()),
            price_local=price_capex.total, exchange_rate=self.exchange_rate_spin.value(),
            economics=economics, terms=terms,
            annual_consumption_kwh=balance.consumption_kwh if balance is not None else None,
            self_sufficiency=balance.self_sufficiency_ratio if balance is not None else None,
            climate_is_estimate=bool(design.weather is not None and design.weather.is_fallback),
            installation_svg=self._diagram_svgs(design.sizing_result, panel, inverter)[2],
        )
        return generate_proposal_html(data)

    def _proposal_file_stem(self) -> str:
        project = self._state.current_project
        return f"propuesta_{project.name.replace(' ', '_')}" if project else "propuesta"

    def _generate_proposal(self) -> None:
        try:
            html = self._build_proposal_html()
        except Exception as exc:
            QMessageBox.critical(self, "No se pudo generar la propuesta", str(exc))
            return
        if html is None:
            return
        path_str, _ = QFileDialog.getSaveFileName(
            self, "Guardar propuesta", f"{self._proposal_file_stem()}.html", "HTML (*.html)"
        )
        if not path_str:
            return
        path = Path(path_str)
        try:
            path.write_text(html, encoding="utf-8")
        except OSError as exc:
            QMessageBox.critical(self, "No se pudo guardar el archivo", str(exc))
            return
        self._append_result(f"\nPropuesta guardada en: {path}")
        webbrowser.open(path.as_uri())

    def _export_proposal_pdf(self) -> None:
        try:
            html = self._build_proposal_html()
        except Exception as exc:
            QMessageBox.critical(self, "No se pudo generar la propuesta", str(exc))
            return
        if html is None:
            return
        path_str, _ = QFileDialog.getSaveFileName(
            self, "Propuesta en PDF", f"{self._proposal_file_stem()}.pdf", "PDF (*.pdf)"
        )
        if path_str:
            self.export_pdf_to(html, Path(path_str))

    def _build_report_html(self):
        """HTML del reporte, o `None` si todavía no hay dimensionamiento.
        Separado de `_generate_report` para poder probarlo sin disparar el
        diálogo de guardado ni abrir el navegador."""
        data = self._build_report_data()
        return generate_technical_report_html(data) if data is not None else None

    def _generate_report(self) -> None:
        project = self._require_project()
        if project is None:
            return
        try:
            html = self._build_report_html()
        except Exception as exc:
            QMessageBox.critical(self, "No se pudo generar el reporte", str(exc))
            return
        if html is None:
            QMessageBox.warning(self, "Falta el dimensionamiento", "Calculá el dimensionamiento primero.")
            return

        default_name = f"memoria_tecnica_{project.name.replace(' ', '_')}.html"
        path_str, _ = QFileDialog.getSaveFileName(self, "Guardar reporte", default_name, "HTML (*.html)")
        if not path_str:
            return
        path = Path(path_str)
        try:
            path.write_text(html, encoding="utf-8")
        except OSError as exc:
            QMessageBox.critical(self, "No se pudo guardar el archivo", str(exc))
            return
        self._append_result(f"\nReporte guardado en: {path}")
        webbrowser.open(path.as_uri())

    def _build_memoria(self):
        """Memoria técnica del motor común (la misma de PDF y Word), o `None` sin dimensionamiento."""
        from engine.reports.technical_common import memoria_tecnica
        from ui.svg_raster import svg_a_array

        data = self._build_report_data()
        return memoria_tecnica(data, svg_a_array) if data is not None else None

    def _export_memoria(self, formato: str) -> None:
        project = self._require_project()
        if project is None:
            return
        try:
            memoria = self._build_memoria()
        except Exception as exc:
            QMessageBox.critical(self, "No se pudo generar el reporte", str(exc))
            return
        if memoria is None:
            QMessageBox.warning(self, "Falta el dimensionamiento", "Calculá el dimensionamiento primero.")
            return
        from ingro_brand.ventana import exportar_memoria

        ruta = exportar_memoria(self, memoria, formato, f"memoria_tecnica_{project.name.replace(' ', '_')}")
        if ruta:
            self._append_result(f"\nMemoria guardada en: {ruta}")

    def _export_pdf(self) -> None:
        self._export_memoria("pdf")

    def _export_word(self) -> None:
        self._export_memoria("docx")

    def _export_txt(self) -> None:
        self._export_memoria("txt")

    def export_budget_to(self, path: str | Path) -> Path | None:
        """Escribe la planilla de materiales y el presupuesto en `path` (.xlsx), en la moneda
        con la que se calculó la economía. Devuelve la ruta, o `None` (avisando) si todavía
        falta calcular la economía."""
        data = self._build_report_data()
        if data is None or not data.bom_items or data.capex is None:
            QMessageBox.warning(self, "Falta la economía", "Calculá la economía primero: los costos salen de ahí.")
            return None
        project = self._state.current_project
        return export_budget_xlsx(
            path, data.bom_items, data.capex, data.currency_symbol,
            project_name=project.name if project else "", margin=self.margin_spin.value() / 100,
        )

    def _export_excel(self) -> None:
        project = self._require_project()
        if project is None:
            return
        suggested = f"presupuesto_{project.name.replace(' ', '_')}.xlsx"
        path_str, _ = QFileDialog.getSaveFileName(self, "Planilla de materiales y presupuesto", suggested, "Excel (*.xlsx)")
        if not path_str:
            return
        try:
            written = self.export_budget_to(path_str)
        except (OSError, RuntimeError) as exc:
            QMessageBox.critical(self, "No se pudo exportar", str(exc))
            return
        if written is not None:
            self._append_result(f"\nPlanilla guardada en: {written}")

    def export_pdf_to(self, html: str, path: Path) -> bool:
        """Imprime `html` a `path` con el motor web de Qt (conserva gráficos
        y tablas). El resultado llega de forma asíncrona: se informa en el
        registro y `pdf_finished` se emite con `(ruta, ok)`. Devuelve False si
        el motor web no está disponible."""
        try:
            from PySide6.QtWebEngineCore import QWebEnginePage
        except ImportError:
            QMessageBox.information(
                self, "PDF no disponible",
                "Esta instalación no incluye el motor web de Qt. Generá el reporte HTML y usá Imprimir → Guardar como PDF del navegador.",
            )
            return False
        page = QWebEnginePage(self)
        self._pdf_page = page

        def on_load(ok: bool) -> None:
            if not ok:
                self._on_pdf_done(str(path), False)
                return
            page.printToPdf(str(path))

        page.loadFinished.connect(on_load)
        page.pdfPrintingFinished.connect(self._on_pdf_done)
        page.setHtml(html, QUrl("about:blank"))
        self._append_result(f"\nGenerando PDF en {path}…")
        return True

    def _on_pdf_done(self, file_path: str, success: bool) -> None:
        self._pdf_page = None
        self._append_result(f"PDF guardado en: {file_path}" if success else f"No se pudo generar el PDF en {file_path}")
        if success:
            webbrowser.open(Path(file_path).as_uri())
        self.pdf_finished.emit(file_path, success)
