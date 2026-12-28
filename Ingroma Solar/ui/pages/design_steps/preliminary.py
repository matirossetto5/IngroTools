"""Paso Predimensionado: estimación rápida por consumo y cobertura."""

from __future__ import annotations

from ingro_brand.numeros import CampoDecimal
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QGridLayout,
    QGroupBox,
    QLabel,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from engine.climate.weather import WeatherSeries
from engine.formatting import num
from ui.pages.design_steps.common import (
    _prelim_card,
    _step_intro,
    _wrap_scroll,
)


class PreliminaryMixin:
    """Métodos del paso, mezclados en `DesignPage`."""

    # --- pasos del asistente -------------------------------------------

    def _build_preliminary_step(self) -> QWidget:
        container = QWidget()
        layout = QVBoxLayout(container)
        layout.addWidget(
            _step_intro(
                "Antes de armar el diseño completo, obtené una idea rápida de anteproyecto: potencia, "
                "cantidad de paneles, superficie y costo aproximado, a partir del consumo y el sitio del "
                "proyecto. Usa un panel genérico y valores de referencia, así que sirve para una primera "
                "estimación; el paso Dimensionamiento calcula el diseño detallado con el panel e inversor reales."
            )
        )

        inputs_box = QGroupBox("Datos de partida")
        inputs_grid = QGridLayout(inputs_box)
        inputs_grid.setHorizontalSpacing(24)
        inputs_grid.setVerticalSpacing(4)

        self.prelim_consumption_spin = CampoDecimal()
        self.prelim_consumption_spin.setRange(1, 10_000_000_000)
        self.prelim_consumption_spin.setDecimals(0)
        self.prelim_consumption_spin.setGroupSeparatorShown(True)
        self.prelim_consumption_spin.setSuffix(" kWh/año")
        self.prelim_consumption_spin.setValue(6000)
        self.prelim_consumption_spin.setMinimumWidth(170)

        self.prelim_coverage_spin = CampoDecimal()
        self.prelim_coverage_spin.setRange(0.05, 1.0)
        self.prelim_coverage_spin.setSingleStep(0.05)
        self.prelim_coverage_spin.setValue(0.8)
        self.prelim_coverage_spin.setMinimumWidth(110)

        self.prelim_button = QPushButton("Calcular predimensionado")
        self.prelim_button.setObjectName("primaryButton")
        self.prelim_button.setMinimumWidth(200)
        self.prelim_button.clicked.connect(self._run_preliminary_sizing)

        fields = (
            ("Consumo anual estimado", self.prelim_consumption_spin, "Lo que consume el cliente en un año."),
            (
                "Cobertura objetivo",
                self.prelim_coverage_spin,
                "Fracción del consumo a cubrir (0,70 = 70 %). Es la misma del Dimensionamiento.",
            ),
        )
        for column, (title, spin, hint) in enumerate(fields):
            title_label = QLabel(title)
            title_label.setStyleSheet("font-weight: 600;")
            hint_label = QLabel(hint)
            hint_label.setObjectName("fieldHint")
            hint_label.setWordWrap(True)
            inputs_grid.addWidget(title_label, 0, column)
            inputs_grid.addWidget(spin, 1, column, alignment=Qt.AlignLeft)
            inputs_grid.addWidget(hint_label, 2, column)
        inputs_grid.addWidget(self.prelim_button, 1, len(fields), alignment=Qt.AlignRight | Qt.AlignVCenter)
        inputs_grid.setColumnStretch(len(fields), 1)
        layout.addWidget(inputs_box)

        # Aviso de clima (sin PVGIS) y resultado, en tarjetas.
        self.prelim_warning_label = QLabel("")
        self.prelim_warning_label.setObjectName("prelimWarning")
        self.prelim_warning_label.setWordWrap(True)
        self.prelim_warning_label.setVisible(False)
        layout.addWidget(self.prelim_warning_label)

        self.prelim_empty_label = QLabel(
            "Cargá el consumo y la cobertura y tocá «Calcular predimensionado» para ver la estimación."
        )
        self.prelim_empty_label.setObjectName("prelimEmpty")
        self.prelim_empty_label.setAlignment(Qt.AlignCenter)
        layout.addWidget(self.prelim_empty_label)

        self.prelim_results = QWidget()
        cards_grid = QGridLayout(self.prelim_results)
        cards_grid.setContentsMargins(0, 6, 0, 0)
        cards_grid.setSpacing(10)
        self.prelim_cards: dict[str, tuple[QLabel, QLabel]] = {}
        card_specs = (
            ("power", "Potencia estimada", True),
            ("production", "Producción anual estimada", False),
            ("coverage", "Cobertura estimada", False),
            ("area", "Superficie aproximada", False),
            ("cost", "Costo aproximado", False),
            ("orientation", "Orientación óptima del sitio", False),
        )
        for position, (key, caption, accent) in enumerate(card_specs):
            card, value_label, detail_label = _prelim_card(caption, accent)
            cards_grid.addWidget(card, position // 3, position % 3)
            self.prelim_cards[key] = (value_label, detail_label)
        for column in range(3):
            cards_grid.setColumnStretch(column, 1)
        self.prelim_results.setVisible(False)
        layout.addWidget(self.prelim_results)

        self.prelim_result_label = QLabel(
            "Es una estimación con un panel genérico de 550 Wp y un costo de referencia. El paso "
            "Dimensionamiento usa el panel y el inversor reales y arma strings completos, así que la "
            "potencia y la cobertura pueden variar un poco."
        )
        self.prelim_result_label.setObjectName("prelimNote")
        self.prelim_result_label.setWordWrap(True)
        self.prelim_result_label.setVisible(False)
        layout.addWidget(self.prelim_result_label)
        layout.addStretch()
        return _wrap_scroll(container)

    def _use_prelim_target(self) -> None:
        if self._prelim_kwp is not None:
            self.rec_target_kwp_spin.setValue(self._prelim_kwp)

    def _on_prelim_weather_ready(
        self, request_project_id, consumption: float, coverage: float, weather: WeatherSeries, error: str | None
    ) -> None:
        self.prelim_button.setEnabled(True)
        self.prelim_button.setText("Calcular predimensionado")
        current_project = self._state.current_project
        if current_project is None or current_project.id != request_project_id:
            return
        self._weather = weather
        self._state.remember_weather(weather)
        self._perform_preliminary_sizing(consumption, coverage, weather, weather_error=error)

    def _perform_preliminary_sizing(
        self, consumption: float, coverage: float, weather: WeatherSeries, weather_error: str | None = None
    ) -> None:
        from engine.sizing import quick_preliminary_sizing

        try:
            result = quick_preliminary_sizing(weather, consumption, target_coverage=coverage)
        except ValueError as exc:
            QMessageBox.critical(self, "No se pudo predimensionar", str(exc))
            return

        if weather_error:
            warning = (
                f"No se pudo descargar el clima de PVGIS ({weather_error}): se usa una estimación de "
                "cielo despejado, que sobrestima la producción."
            )
        elif weather.is_fallback:
            warning = "Sin datos de PVGIS: se usa una estimación de cielo despejado, que sobrestima la producción."
        else:
            warning = ""
        self.prelim_warning_label.setText(f"⚠  {warning}" if warning else "")
        self.prelim_warning_label.setVisible(bool(warning))

        values = {
            "power": (
                f"{num(result.array_kwp_estimate, 2)} kWp",
                f"≈ {result.n_panels_estimate} paneles genéricos de 550 Wp",
            ),
            "production": (
                f"{num(result.estimated_annual_production_kwh)} kWh/año",
                f"{num(result.specific_yield_kwh_per_kwp)} kWh/kWp/año de producción específica",
            ),
            "coverage": (
                f"{num(result.estimated_coverage_ratio * 100)} %",
                f"Objetivo {num(coverage * 100)} % de {num(consumption)} kWh/año",
            ),
            "area": (f"{num(result.estimated_area_m2)} m²", "Superficie libre de techo o terreno"),
            "cost": (f"US$ {num(result.estimated_cost)}", "Orden de magnitud, sin impuestos"),
            "orientation": (
                f"{num(result.tilt_deg)}° / {num(result.azimuth_deg)}°",
                "Inclinación / azimut",
            ),
        }
        self._prelim_kwp = round(result.array_kwp_estimate, 2)
        if self.rec_target_kwp_spin.value() <= 0:
            self.rec_target_kwp_spin.setValue(self._prelim_kwp)
        self._refresh_recommendation_texts()
        for key, (value, detail) in values.items():
            value_label, detail_label = self.prelim_cards[key]
            value_label.setText(value)
            detail_label.setText(detail)
        self.prelim_empty_label.setVisible(False)
        self.prelim_results.setVisible(True)
        self.prelim_result_label.setVisible(True)
