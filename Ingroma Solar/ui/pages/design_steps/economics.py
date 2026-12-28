"""Paso Economía: costos, tarifa, moneda del análisis y flujo de caja."""

from __future__ import annotations

from ingro_brand.numeros import CampoDecimal
from PySide6.QtWidgets import (
    QComboBox,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from engine.diagrams import (
    cashflow_chart_svg,
    line_chart_svg,
    stacked_bar_svg,
)
from engine.financial import (
    CapexBreakdown,
    CompensationScheme,
    CurrencyModel,
    ElectricityTariff,
    OpexParameters,
    TariffStructure,
    evaluate_project_economics,
    make_monthly_value_fn,
)
from engine.formatting import num
from engine.models.enums import InstallationType
from engine.simulation import (
    battery_life_years,
    battery_replacement_years,
    project_multi_year_production,
)
from ui.pages.design_steps.common import (
    _COMPENSATION_LABELS,
    DEFAULT_EXCHANGE_RATE,
    _int_spin,
    _money_spin,
    _percent_spin,
    _section_title,
    _step_intro,
    _sub_form,
    _wrap_scroll,
    _years_suffix,
)
from ui.widgets.data_table import ResultsTable
from ui.widgets.svg_chart import SvgChart


class EconomicsMixin:
    """Métodos del paso, mezclados en `DesignPage`."""

    def _build_economics_step(self) -> QWidget:
        container = QWidget()
        layout = QVBoxLayout(container)
        layout.addWidget(_step_intro("Cargá los costos del proyecto y la tarifa eléctrica para evaluar su rentabilidad. La tarifa va en pesos; los costos pueden ir en dólares (se convierten con el tipo de cambio) o en pesos. Los resultados se muestran en pesos."))
        layout.addWidget(self._build_economic_group())
        self.economics_button = QPushButton("Calcular economía")
        self.economics_button.setObjectName("primaryButton")
        self.economics_button.clicked.connect(self._run_economics)
        layout.addWidget(self.economics_button)
        layout.addWidget(self._banners["economics"])
        layout.addWidget(self.economics_kpis)
        self.economics_table = ResultsTable()
        self.capex_chart = SvgChart()
        self.capex_table = ResultsTable()
        self.cashflow_chart = SvgChart()
        self.production_chart = SvgChart()
        self.schemes_table = ResultsTable()
        self._eco_titles = {
            "indicators": _section_title("Indicadores de rentabilidad"),
            "capex": _section_title("Inversión (CAPEX)"),
            "cash": _section_title("Flujo de caja y recupero de la inversión"),
            "production": _section_title("Producción proyectada (con la degradación de los módulos)"),
            "schemes": _section_title("Comparación de esquemas de excedentes"),
        }
        for key, widgets in (
            ("indicators", [self.economics_table]), ("capex", [self.capex_chart, self.capex_table]),
            ("cash", [self.cashflow_chart]), ("production", [self.production_chart]), ("schemes", [self.schemes_table]),
        ):
            layout.addWidget(self._eco_titles[key])
            self._eco_titles[key].setVisible(False)
            for widget in widgets:
                layout.addWidget(widget)
        layout.addStretch()
        return _wrap_scroll(container)

    def _build_economic_group(self) -> QGroupBox:
        group = QGroupBox("Parámetros económicos")
        self.economic_group = group
        columns = QGridLayout(group)
        cost_box, cost_form = _sub_form("Costos de la instalación")
        tariff_box, tariff_form = _sub_form("Tarifa eléctrica (en pesos)")
        analysis_box, analysis_form = _sub_form("Análisis y financiamiento")
        self._tariff_form = tariff_form
        columns.addWidget(cost_box, 0, 0)
        columns.addWidget(analysis_box, 1, 0)
        columns.addWidget(tariff_box, 0, 1, 2, 1)
        columns.setColumnStretch(0, 1)
        columns.setColumnStretch(1, 1)
        columns.setRowStretch(2, 1)

        # Los equipos se cotizan en dólares y la tarifa eléctrica en pesos: se
        # elige la moneda de los costos y, si es US$, el tipo de cambio para
        # pasar todo a pesos antes de compararlo con el ahorro en la factura.
        self.cost_currency_combo = QComboBox()
        self.cost_currency_combo.addItem("US$ (dólares)", "USD")
        self.cost_currency_combo.addItem("$ (pesos)", "ARS")
        self.cost_currency_combo.setToolTip(
            "Moneda en la que cargás los costos de equipos, mano de obra y O&M. La tarifa eléctrica "
            "siempre va en pesos; si los costos están en dólares se convierten con el tipo de cambio."
        )
        cost_form.addRow("Moneda de los costos", self.cost_currency_combo)
        self.exchange_rate_spin = CampoDecimal()
        self.exchange_rate_spin.setRange(1, 1_000_000)
        self.exchange_rate_spin.setDecimals(2)
        self.exchange_rate_spin.setValue(DEFAULT_EXCHANGE_RATE)
        self.exchange_rate_spin.setSuffix(" $ por US$")
        self.exchange_rate_spin.setToolTip("Tipo de cambio para pasar los costos en dólares a pesos (actualizalo al del día).")
        self.exchange_rate_label = QLabel("Tipo de cambio")
        cost_form.addRow(self.exchange_rate_label, self.exchange_rate_spin)

        self.cost_per_panel_spin = _money_spin(180)
        self.cost_inverter_spin = _money_spin(900)
        self.cost_structure_per_panel_spin = _money_spin(35)
        self.cost_bos_spin = _money_spin(400)
        self.cost_labor_spin = _money_spin(1200)
        self.cost_battery_spin = _money_spin(1500)
        self.cost_battery_label = QLabel("Costo por batería")
        cost_form.addRow("Costo por panel", self.cost_per_panel_spin)
        cost_form.addRow("Costo por inversor", self.cost_inverter_spin)
        cost_form.addRow("Estructura, por panel", self.cost_structure_per_panel_spin)
        cost_form.addRow(self.cost_battery_label, self.cost_battery_spin)
        cost_form.addRow("BOS eléctrico", self.cost_bos_spin)
        cost_form.addRow("Mano de obra e ingeniería", self.cost_labor_spin)

        self.opex_spin = _money_spin(80)
        cost_form.addRow("O&&M anual", self.opex_spin)
        self._cost_spins = (
            self.cost_per_panel_spin, self.cost_inverter_spin, self.cost_structure_per_panel_spin,
            self.cost_bos_spin, self.cost_labor_spin, self.cost_battery_spin, self.opex_spin,
        )
        self.cost_currency_combo.currentIndexChanged.connect(self._sync_cost_currency)
        self.inverter_replacement_spin = _int_spin(0, 0, 40)
        self.inverter_replacement_spin.setSpecialValueText("(sin reemplazo)")
        self.inverter_replacement_spin.setPrefix("año ")
        self.inverter_replacement_spin.setToolTip(
            "Los inversores suelen durar 10 a 15 años, menos que los paneles: indicá en qué año se reemplazan "
            "(al costo por inversor de arriba, escalado como el O&M)."
        )
        cost_form.addRow("Reemplazo de inversores", self.inverter_replacement_spin)
        self.battery_life_spin = _int_spin(0, 0, 30)
        self.battery_life_spin.setSpecialValueText("(automático, según ciclos)")
        _years_suffix(self.battery_life_spin)
        self.battery_life_spin.setToolTip(
            "Años que dura el banco de baterías antes de reemplazarlo (al costo por batería de arriba, escalado "
            "como el O&M). En automático sale de los ciclos que hace en la simulación horaria y de los ciclos de "
            "la ficha (o típicos de la química), con un tope por envejecimiento."
        )
        self.battery_life_label = QLabel("Vida de las baterías")
        cost_form.addRow(self.battery_life_label, self.battery_life_spin)

        self.tariff_spin = _money_spin(120)
        self.use_bill_price_button = QPushButton("Estimar de las facturas")
        self.use_bill_price_button.setToolTip(
            "Separa por mínimos cuadrados el cargo fijo del precio del kWh a partir de las facturas con importe "
            "(con 3 o más facturas de consumos distintos). Los importes ya incluyen impuestos."
        )
        self.use_bill_price_button.clicked.connect(self._use_bill_price)
        tariff_row_widget = QWidget()
        tariff_row = QHBoxLayout(tariff_row_widget)
        tariff_row.setContentsMargins(0, 0, 0, 0)
        tariff_row.addWidget(self.tariff_spin)
        tariff_row.addWidget(self.use_bill_price_button)
        self.off_grid_tariff_hint = QLabel(
            "Sin red no hay factura: cargá lo que te cuesta hoy el kWh (por ejemplo, el de un grupo electrógeno). "
            "La energía que el sistema no llega a aprovechar no vale nada."
        )
        self.off_grid_tariff_hint.setObjectName("mutedLabel")
        self.off_grid_tariff_hint.setWordWrap(True)
        tariff_form.addRow(self.off_grid_tariff_hint)
        tariff_form.addRow("Precio del kWh (tramo 1) [$/kWh]", tariff_row_widget)

        self.fixed_charge_spin = _money_spin(0)
        tariff_form.addRow("Cargo fijo mensual [$]", self.fixed_charge_spin)
        self.tier1_limit_spin = CampoDecimal()
        self.tier1_limit_spin.setRange(0, 100_000)
        self.tier1_limit_spin.setDecimals(0)
        self.tier1_limit_spin.setSuffix(" kWh/mes")
        self.tier1_limit_spin.setSpecialValueText("(sin tramos)")
        tariff_form.addRow("Tramo 1 hasta", self.tier1_limit_spin)
        self.tier2_price_spin = _money_spin(0)
        tariff_form.addRow("Precio del kWh del tramo 2 [$/kWh]", self.tier2_price_spin)
        self.tax_spin = _percent_spin(0.0, maximum=100.0)
        self.tax_spin.setToolTip("Impuestos sobre energía y cargo fijo. Dejalo en 0 si los precios ya los incluyen.")
        tariff_form.addRow("Impuestos sobre la factura", self.tax_spin)

        self.export_price_spin = _money_spin(60)
        tariff_form.addRow("Precio de inyección [$/kWh] (net billing / venta)", self.export_price_spin)

        self.escalation_spin = _percent_spin(3.0)
        tariff_form.addRow("Escalación anual de tarifa", self.escalation_spin)
        self.consumption_growth_spin = _percent_spin(0.0, maximum=20.0)
        tariff_form.addRow("Crecimiento anual del consumo", self.consumption_growth_spin)

        self.compensation_combo = QComboBox()
        for scheme, label in _COMPENSATION_LABELS.items():
            self.compensation_combo.addItem(label, scheme)
        tariff_form.addRow("Esquema de excedentes", self.compensation_combo)

        self.lifetime_spin = CampoDecimal()
        self.lifetime_spin.setDecimals(0)
        self.lifetime_spin.setRange(5, 40)
        self.lifetime_spin.setValue(25)
        _years_suffix(self.lifetime_spin)
        analysis_form.addRow("Vida útil analizada", self.lifetime_spin)

        self.analysis_currency_combo = QComboBox()
        self.analysis_currency_combo.addItem("$ (pesos)", "ARS")
        self.analysis_currency_combo.addItem("US$ (dólares)", "USD")
        self.analysis_currency_combo.setToolTip(
            "Moneda en que se expresan VAN, flujo de caja y LCOE. En dólares, cada año se convierte con el "
            "tipo de cambio de ese año (el inicial más la devaluación estimada)."
        )
        analysis_form.addRow("Moneda del análisis", self.analysis_currency_combo)
        self.analysis_currency_combo.currentIndexChanged.connect(self._sync_cost_currency)
        self.devaluation_spin = _percent_spin(0.0, minimum=0.0, maximum=300.0)
        self.devaluation_spin.setToolTip(
            "Devaluación anual estimada del peso. Hace subir en pesos los costos dolarizados y baja en dólares "
            "el ahorro (la tarifa está en pesos). Si es igual a la escalación de la tarifa, el ahorro en "
            "dólares queda constante. 0 = tipo de cambio fijo."
        )
        self.devaluation_label = QLabel("Devaluación anual estimada")
        analysis_form.addRow(self.devaluation_label, self.devaluation_spin)
        self._sync_cost_currency()

        self.discount_rate_spin = _percent_spin(10.0, minimum=1.0)
        self.discount_rate_spin.setToolTip(
            "Tasa de descuento en la moneda del análisis: una tasa en dólares suele ser bastante menor que "
            "una en pesos nominales."
        )
        analysis_form.addRow("Tasa de descuento", self.discount_rate_spin)

        self.down_payment_spin = _percent_spin(100.0, maximum=100.0)
        self.down_payment_spin.setToolTip("Porcentaje de la inversión que se paga al contado; el resto se financia.")
        analysis_form.addRow("Pago inicial (resto financiado)", self.down_payment_spin)
        self.loan_rate_spin = _percent_spin(30.0, maximum=200.0)
        analysis_form.addRow("Tasa anual del crédito", self.loan_rate_spin)
        self.loan_term_spin = _int_spin(5, 1, 30)
        _years_suffix(self.loan_term_spin)
        analysis_form.addRow("Plazo del crédito", self.loan_term_spin)

        return group

    def cost_battery_widgets_visible(self, visible: bool) -> None:
        self.cost_battery_label.setVisible(visible)
        self.cost_battery_spin.setVisible(visible)
        self.battery_life_label.setVisible(visible)
        self.battery_life_spin.setVisible(visible)

    def _sync_tariff_rows(self, installation_type: InstallationType) -> None:
        """Los campos de excedentes sólo valen donde hay red: un aislado no inyecta y una
        planta vende toda su producción."""
        off_grid = installation_type == InstallationType.OFF_GRID
        self._tariff_form.setRowVisible(self.off_grid_tariff_hint, off_grid)
        self._tariff_form.setRowVisible(self.export_price_spin, not off_grid)
        self._tariff_form.setRowVisible(
            self.compensation_combo, installation_type not in (InstallationType.OFF_GRID, InstallationType.UTILITY_SCALE)
        )

    def _battery_replacement_plan(self, sizing, fx: float) -> tuple[tuple[int, ...], float, float | None, bool]:
        """(años de reemplazo, costo de cada uno, vida usada en años, automática).
        Sin baterías: sin reemplazos y vida `None`."""
        design = self._state.design
        if not sizing.n_batteries or not design.battery_name:
            return (), 0.0, None, False
        battery = self._state.catalog.batteries.get(design.battery_name)
        manual = int(self.battery_life_spin.value())
        if manual:
            life, auto = float(manual), False
        else:
            discharged = design.energy_balance.battery_discharged_kwh if design.energy_balance is not None else 0.0
            life, auto = battery_life_years(battery, sizing.n_batteries, discharged), True
        years = battery_replacement_years(life, int(self.lifetime_spin.value()))
        return years, self.cost_battery_spin.value() * fx * sizing.n_batteries, life, auto

    def _battery_assumption_row(self, sizing, view: float = 1.0, cur: str = "$") -> dict[str, str]:
        years, cost, life, auto = self._battery_replacement_plan(sizing, self._cost_to_local())
        if life is None:
            return {}
        origin = "según ciclos simulados y vida de la química" if auto else "indicada"
        text = f"vida {num(life, 1)} años ({origin}); "
        text += (f"reemplazo en {'el año' if len(years) == 1 else 'los años'} " + ", ".join(map(str, years))
                 + f" ({cur} {num(cost * view)} cada uno)") if years else "sin reemplazo dentro de la vida analizada"
        return {"Reemplazo de baterías": text}

    def _cost_to_local(self) -> float:
        """Factor para pasar los costos cargados a la moneda de la tarifa (pesos)."""
        if self.cost_currency_combo.currentData() == "USD":
            return self.exchange_rate_spin.value()
        return 1.0

    def _analysis_in_usd(self) -> bool:
        return self.analysis_currency_combo.currentData() == "USD"

    def _currency_symbol(self) -> str:
        """Símbolo de la moneda en que se muestran los resultados económicos."""
        return "US$" if self._analysis_in_usd() else "$"

    def _currency_model(self) -> CurrencyModel:
        return CurrencyModel(
            analysis_currency=self.analysis_currency_combo.currentData(),
            initial_exchange_rate=self.exchange_rate_spin.value(),
            annual_devaluation=self.devaluation_spin.value() / 100,
        )

    def _sync_cost_currency(self, *_args) -> None:
        usd = self.cost_currency_combo.currentData() == "USD"
        needs_fx = usd or self._analysis_in_usd()
        self.exchange_rate_spin.setVisible(needs_fx)
        self.exchange_rate_label.setVisible(needs_fx)
        self.devaluation_spin.setVisible(needs_fx)
        self.devaluation_label.setVisible(needs_fx)
        for spin in self._cost_spins:
            spin.setPrefix("US$ " if usd else "$ ")

    def _run_economics(self) -> None:
        design = self._state.design
        sizing = design.sizing_result
        if sizing is None or design.simulation_summary is None:
            QMessageBox.warning(self, "Falta información", "Calculá dimensionamiento y simulación primero.")
            return

        fx = self._cost_to_local()
        capex = CapexBreakdown(
            modules=self.cost_per_panel_spin.value() * fx * sizing.n_panels,
            inverters=self.cost_inverter_spin.value() * fx * sizing.n_inverters,
            batteries=self.cost_battery_spin.value() * fx * sizing.n_batteries,
            structure=self.cost_structure_per_panel_spin.value() * fx * sizing.n_panels,
            electrical_bos=self.cost_bos_spin.value() * fx,
            installation_labor=self.cost_labor_spin.value() * fx,
        )
        replacement_year = int(self.inverter_replacement_spin.value())
        if replacement_year > int(self.lifetime_spin.value()):
            replacement_year = 0
        battery_years, battery_cost, _, _ = self._battery_replacement_plan(sizing, fx)
        opex = OpexParameters(
            annual_om_cost=self.opex_spin.value() * fx,
            inverter_replacement_year=replacement_year or None,
            inverter_replacement_cost=self.cost_inverter_spin.value() * fx * sizing.n_inverters if replacement_year else 0.0,
            battery_replacement_years=battery_years,
            battery_replacement_cost=battery_cost if battery_years else 0.0,
            # equipos en dólares: sus reemplazos y el O&M suben en pesos con la devaluación
            local_currency_drift=self.devaluation_spin.value() / 100 if self.cost_currency_combo.currentData() == "USD" else 0.0,
        )
        currency = self._currency_model()
        fixed_schemes = {
            InstallationType.UTILITY_SCALE: CompensationScheme.NET_BILLING,  # vende todo lo que produce
            InstallationType.OFF_GRID: CompensationScheme.SELF_CONSUMPTION_ONLY,  # no tiene a quién venderle
        }
        scheme = fixed_schemes.get(sizing.installation_type) or self.compensation_combo.currentData()
        escalation = self.escalation_spin.value() / 100
        growth = self.consumption_growth_spin.value() / 100
        tariff = ElectricityTariff(
            energy_price_per_kwh=self.tariff_spin.value(),
            export_price_per_kwh=self.export_price_spin.value(),
            annual_escalation=escalation,
            compensation_scheme=scheme,
        )
        production = project_multi_year_production(
            design.simulation_summary.total_ac_energy_kwh,
            annual_degradation=self._losses.annual_degradation,
            years=int(self.lifetime_spin.value()),
        )
        balance = design.energy_balance
        down = self.down_payment_spin.value() / 100
        financing = {
            "down_payment_fraction": down,
            "loan_interest_rate": self.loan_rate_spin.value() / 100,
            "loan_term_years": int(self.loan_term_spin.value()) if down < 1 else 0,
        }
        try:
            structure = self._tariff_structure()
        except ValueError as exc:
            QMessageBox.critical(self, "Tarifa inválida", str(exc))
            return

        def evaluate(selected_scheme, capex_override=None, cash_purchase=False, in_analysis_currency=True):
            tariff.compensation_scheme = selected_scheme
            terms = dict(financing)
            if cash_purchase:
                terms.update(down_payment_fraction=1.0, loan_interest_rate=0.0, loan_term_years=0)
            value_fn = None
            if balance is not None:
                value_fn = make_monthly_value_fn(
                    balance.monthly, structure, selected_scheme, self.export_price_spin.value(), escalation, growth,
                )
            return evaluate_project_economics(
                capex=capex_override or capex, production_by_year_kwh=production,
                annual_consumption_kwh=balance.consumption_kwh if balance is not None else 0.0,
                tariff=tariff, opex=opex, discount_rate=self.discount_rate_spin.value() / 100,
                self_consumption_ratio=0.0 if balance is None else None,
                consumption_growth_rate=growth, annual_value_fn=value_fn,
                currency=currency if in_analysis_currency else None, **terms,
            )

        try:
            result = evaluate(scheme)
            comparison = (
                [(label, evaluate(sch)) for sch, label in _COMPENSATION_LABELS.items()]
                if balance is not None and sizing.installation_type not in fixed_schemes else []
            )
        except Exception as exc:
            QMessageBox.critical(self, "No se pudo calcular la economía del proyecto", str(exc))
            return
        tariff.compensation_scheme = scheme
        # Para la propuesta: la misma economía con el precio de venta, al contado.
        # La propuesta al cliente va siempre en pesos nominales.
        self._evaluate_for_client = lambda price_capex: evaluate(
            scheme, price_capex, cash_purchase=True, in_analysis_currency=False
        )
        self._production_by_year = production
        design.economic_result = result
        design.capex = capex
        design.tariff_structure = structure
        design.economic_scheme = scheme
        design.economic_currency = currency.analysis_currency
        design.economic_exchange_rate = currency.initial_exchange_rate
        cur = self._currency_symbol()
        # el desglose del CAPEX se muestra en la moneda del análisis (el guardado queda en pesos)
        view = 1.0 / currency.initial_exchange_rate if currency.in_usd else 1.0
        capex_total_view = capex.total * view

        irr_text = f"{num(result.irr * 100, 1)} %" if result.irr is not None else "no se encontró"
        payback_text = (
            f"{num(result.simple_payback_years, 1)} años" if result.simple_payback_years is not None else "no se recupera"
        )
        disc_text = (
            f"{num(result.discounted_payback_years, 1)} años" if result.discounted_payback_years is not None else "no se recupera"
        )
        self.economics_kpis.set_cards([
            ("Inversión (CAPEX)", f"{cur} {num(capex_total_view)}", None),
            ("VAN", f"{cur} {num(result.npv)}", "good" if result.npv > 0 else "bad"),
            ("TIR", irr_text, None),
            ("Recupero simple", payback_text, "good" if result.simple_payback_years is not None else "bad"),
            ("LCOE", f"{cur} {num(result.lcoe_per_kwh, 2)}/kWh", None),
        ])
        self._mark_calculated("economics")
        self._refresh_proposal_price()
        self.economics_table.set_pairs([
            ("CAPEX total", f"{cur} {num(capex_total_view)}"), ("VAN", f"{cur} {num(result.npv)}"), ("TIR", irr_text),
            ("Payback simple", payback_text), ("Payback descontado", disc_text),
            ("LCOE", f"{cur} {num(result.lcoe_per_kwh, 2)} / kWh"),
        ], headers=("Indicador", "Valor"))
        parts = capex.scaled(view).parts()
        self.capex_chart.set_svg(stacked_bar_svg(parts, unit=cur) if parts else None)
        self.capex_table.set_rows(["Rubro", "Monto", "%"],
                                  [[n, f"{cur} {num(v)}", f"{num(v / capex_total_view * 100)} %"] for n, v in parts]
                                  + [["Total", f"{cur} {num(capex_total_view)}", "100 %"]])
        years = [int(y) for y in result.cash_flows.index]
        flows = [float(v) for v in result.cash_flows.to_list()]
        cumulative = []
        acc = 0.0
        for v in flows:
            acc += v
            cumulative.append(acc)
        self.cashflow_chart.set_svg(cashflow_chart_svg(years, flows, cumulative, currency=cur))
        # el mismo gráfico «Producción proyectada» de la memoria técnica
        prod_years = [str(int(y)) for y in production.index]
        self.production_chart.set_svg(line_chart_svg(
            prod_years, [("Producción anual", [float(v) for v in production.to_list()])], unit="kWh",
            label_every=max(1, len(prod_years) // 12)) if prod_years else None)
        if comparison:
            self.schemes_table.set_rows(
                ["Esquema", "VAN", "TIR", "Payback simple", "LCOE"],
                [[label, f"{cur} {num(r.npv)}", f"{num(r.irr * 100, 1)} %" if r.irr is not None else "—",
                  f"{num(r.simple_payback_years, 1)} años" if r.simple_payback_years is not None else "—",
                  f"{cur} {num(r.lcoe_per_kwh, 2)}"] for label, r in comparison],
            )
        else:
            self.schemes_table.setVisible(False)
        self._eco_titles["schemes"].setVisible(bool(comparison))
        for key in ("indicators", "capex", "cash", "production"):
            self._eco_titles[key].setVisible(True)

        self._append_result(
            "\n--- Análisis económico ---\n"
            f"CAPEX total: {cur} {num(capex_total_view)}\n"
            f"VAN: {cur} {num(result.npv)}\n"
            f"TIR: {irr_text}\n"
            f"Payback simple: {payback_text}\n"
            f"LCOE: {cur} {num(result.lcoe_per_kwh, 2)} / kWh"
        )
        if balance is None and sizing.installation_type != InstallationType.UTILITY_SCALE:
            self._append_result("Aviso: sin balance horario, no se pudo valorizar con la tarifa mensual.")

    def _tariff_structure(self) -> TariffStructure:
        tier1 = self.tier1_limit_spin.value() or None
        return TariffStructure(
            variable_price_per_kwh=self.tariff_spin.value(),
            fixed_charge_per_month=self.fixed_charge_spin.value(),
            tier1_limit_kwh_per_month=tier1,
            tier2_price_per_kwh=self.tier2_price_spin.value() if tier1 else None,
            tax_rate=self.tax_spin.value() / 100,
        )
