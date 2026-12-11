"""Paso Catálogo: elegir panel, inversor y batería, con recomendaciones."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from engine.catalog.browse import inverter_table, panel_table
from engine.catalog.recommend import (
    GRID_ANY,
    GRID_LABELS,
    RecommendationCriteria,
    inverter_criteria_text,
    panel_criteria_text,
    recommend_inverters,
    recommend_panels,
)
from engine.models.enums import InstallationType
from engine.sizing.string_config import design_cell_temperatures
from ui.pages.design_steps.common import (
    _describe_inverter,
    _describe_panel,
    _step_intro,
    _wrap_scroll,
)
from ui.widgets.component_picker import ComponentPicker
from ui.widgets.spinboxes import NoScrollDoubleSpinBox


class CatalogMixin:
    """Métodos del paso, mezclados en `DesignPage`."""

    def _build_catalog_step(self) -> QWidget:
        container = QWidget()
        layout = QVBoxLayout(container)
        layout.addWidget(_step_intro("Elegí el panel solar y el inversor del catálogo para este proyecto."))
        layout.addWidget(self._build_selection_guide())
        layout.addWidget(self._build_recommendation_group())
        layout.addWidget(self._build_catalog_group())
        layout.addWidget(self._build_battery_group())
        layout.addStretch()
        return _wrap_scroll(container)

    # --- construcción de widgets -------------------------------------

    def _build_selection_guide(self) -> QGroupBox:
        group = QGroupBox("Cómo elegir panel e inversor")
        group.setCheckable(True)
        group.setChecked(True)
        layout = QVBoxLayout(group)
        text = QLabel(
            "<b>1. Panel</b> — Empezá por la potencia (W) y el tamaño: más potencia por panel significa menos "
            "paneles, menos estructura y menos cableado, pero paneles más grandes y pesados de manejar en un techo. "
            "Una eficiencia mayor rinde más en el mismo espacio. Si el sitio es muy caluroso, mirá también el "
            "coeficiente de temperatura (cuanto menos negativo, mejor).<br><br>"
            "<b>2. Inversor</b> — Elegí su potencia AC cerca de la potencia del arreglo: lo ideal es que la potencia "
            "de los paneles (DC) sea entre 1,0 y 1,3 veces la del inversor (AC). Menos de 0,8 deja al inversor "
            "subutilizado; más de 1,4 recorta producción en las horas pico. Verificá que la tensión de la red "
            "coincida (monofásico 220 V o trifásico 380 V). Si el sistema lleva batería (híbrido o aislado), "
            "necesitás un inversor que la soporte.<br><br>"
            "<b>3. Que se lleven bien</b> — Los paneles se conectan en serie (strings): la tensión del string "
            "tiene que caer dentro del rango MPPT del inversor, tanto en frío (sube la tensión) como en calor "
            "(baja), sin pasar su Vdc máx. Y la corriente de los paneles no debe superar la entrada del inversor. "
            "No hace falta calcularlo a mano: al dimensionar, el programa lo verifica y, si no son compatibles, "
            "te explica por qué y te propone equipos que sí funcionan.<br><br>"
            "<b>4. Tip práctico</b> — Para una primera vuelta, usá el predimensionado para saber qué potencia "
            "necesitás y tocá «Aplicar recomendaciones» acá abajo: las listas se acotan a los equipos que "
            "cumplen estos criterios, del más conveniente al menos. Probá un par de combinaciones y comparás "
            "resultados recalculando el dimensionamiento. La pestaña Catálogo del programa permite comparar "
            "equipos lado a lado."
        )
        text.setWordWrap(True)
        text.setTextFormat(Qt.RichText)
        layout.addWidget(text)
        group.toggled.connect(text.setVisible)
        return group

    def _build_recommendation_group(self) -> QGroupBox:
        group = QGroupBox("Recomendación según la guía")
        layout = QVBoxLayout(group)

        row = QHBoxLayout()
        row.addWidget(QLabel("Potencia objetivo del arreglo"))
        self.rec_target_kwp_spin = NoScrollDoubleSpinBox()
        self.rec_target_kwp_spin.setRange(0, 1_000_000)
        self.rec_target_kwp_spin.setDecimals(2)
        self.rec_target_kwp_spin.setSingleStep(0.5)
        self.rec_target_kwp_spin.setSuffix(" kWp")
        self.rec_target_kwp_spin.setSpecialValueText("Sin definir")
        self.rec_target_kwp_spin.setMinimumWidth(130)
        row.addWidget(self.rec_target_kwp_spin)
        self.rec_use_prelim_button = QPushButton("Usar el predimensionado")
        self.rec_use_prelim_button.setEnabled(False)
        self.rec_use_prelim_button.setToolTip("Calculá el predimensionado (paso 1) para usar su potencia.")
        self.rec_use_prelim_button.clicked.connect(self._use_prelim_target)
        row.addWidget(self.rec_use_prelim_button)
        row.addSpacing(24)
        row.addWidget(QLabel("Red eléctrica"))
        self.rec_grid_combo = QComboBox()
        for key, label in GRID_LABELS.items():
            self.rec_grid_combo.addItem(label, key)
        row.addWidget(self.rec_grid_combo)
        row.addStretch()
        self.rec_apply_button = QPushButton("Aplicar recomendaciones")
        self.rec_apply_button.setObjectName("primaryButton")
        self.rec_apply_button.clicked.connect(self._apply_recommendations)
        row.addWidget(self.rec_apply_button)
        layout.addLayout(row)

        criteria_row = QHBoxLayout()
        self.rec_panel_criteria_label = QLabel("")
        self.rec_inverter_criteria_label = QLabel("")
        for label in (self.rec_panel_criteria_label, self.rec_inverter_criteria_label):
            label.setObjectName("recommendCriteria")
            label.setWordWrap(True)
            label.setTextFormat(Qt.RichText)
            label.setAlignment(Qt.AlignTop | Qt.AlignLeft)
            criteria_row.addWidget(label, stretch=1)
        layout.addLayout(criteria_row)

        self._prelim_kwp: float | None = None
        self._rec_cascading = False
        self.rec_target_kwp_spin.valueChanged.connect(self._on_recommendation_criteria_changed)
        self.rec_grid_combo.currentIndexChanged.connect(self._on_recommendation_criteria_changed)
        return group

    def _build_battery_group(self) -> QGroupBox:
        group = QGroupBox("Batería")
        form = QFormLayout(group)
        self.battery_combo = QComboBox()
        self.battery_combo.addItems(self._state.catalog.batteries.list_names())
        form.addRow("Batería elegida", self.battery_combo)
        form.addRow(QLabel("Cargá baterías propias en la pestaña Catálogo del programa."))
        self.battery_group = group
        return group

    def _build_catalog_group(self) -> QGroupBox:
        group = QGroupBox("Catálogo")
        form = QFormLayout(group)
        catalog = self._state.catalog

        self.panel_picker = ComponentPicker(
            lambda: panel_table(catalog.panels), "stc_power_w", "W", _describe_panel, noun="panel"
        )
        self.panel_combo = self.panel_picker.combo
        form.setLabelAlignment(Qt.AlignRight | Qt.AlignTop)
        form.setVerticalSpacing(14)
        form.addRow("Panel", self.panel_picker)

        self.inverter_picker = ComponentPicker(
            lambda: inverter_table(catalog.inverters), "pac_w", "W", _describe_inverter, noun="inversor"
        )
        self.inverter_combo = self.inverter_picker.combo
        form.addRow("Inversor", self.inverter_picker)
        self.panel_picker.set_recommender(
            lambda table: recommend_panels(table, self._recommendation_criteria(), self.inverter_picker.selected_row())
        )
        self.inverter_picker.set_recommender(
            lambda table: recommend_inverters(table, self._recommendation_criteria(), self.panel_picker.selected_row())
        )
        self.panel_picker.changed.connect(lambda *_: self._on_picker_changed(self.inverter_picker))
        self.inverter_picker.changed.connect(lambda *_: self._on_picker_changed(self.panel_picker))
        form.addRow(QLabel(
            "La lista se acota sola mientras escribís o filtrás. Para ver todas las características "
            "y comparar equipos, usá la pestaña Catálogo del programa."
        ))
        return group

    # --- recomendación de panel e inversor -----------------------------

    def _recommendation_criteria(self) -> RecommendationCriteria:
        project = self._state.current_project
        installation = project.installation_type if project is not None else InstallationType.RESIDENTIAL
        max_air = None
        min_cell, max_cell = design_cell_temperatures(None)
        weather = self._weather
        if weather is not None:
            min_cell, max_cell = design_cell_temperatures(weather)
            temps = weather.data["temp_air"].dropna() if "temp_air" in weather.data else None
            if temps is not None and not temps.empty and not weather.is_fallback:
                max_air = float(temps.max())
        target = self.rec_target_kwp_spin.value()
        return RecommendationCriteria(
            target_kwp=target if target > 0 else None,
            installation_type=installation,
            grid=self.rec_grid_combo.currentData() or GRID_ANY,
            max_air_temp_c=max_air,
            min_cell_temp_c=min_cell,
            max_cell_temp_c=max_cell,
        )

    def _refresh_recommendation_texts(self) -> None:
        criteria = self._recommendation_criteria()
        panel_lines = panel_criteria_text(criteria, self.inverter_picker.selected_row())
        inverter_lines = inverter_criteria_text(criteria, self.panel_picker.selected_row())
        if criteria.needs_battery and not self._catalog_has_hybrid_inverter():
            inverter_lines.append(
                "<span style='color:#b45309'>No hay inversores híbridos en el catálogo: cargá uno propio "
                "en la pestaña Catálogo del programa.</span>"
            )
        if criteria.max_air_temp_c is None:
            panel_lines.append("Temperatura del sitio todavía sin datos de clima: no se exige coef. de temperatura")

        def bullets(title: str, lines: list[str]) -> str:
            return f"<b>{title}</b><br>" + "<br>".join(f"• {line}" for line in lines)

        self.rec_panel_criteria_label.setText(bullets("Panel recomendado", panel_lines))
        self.rec_inverter_criteria_label.setText(bullets("Inversor recomendado", inverter_lines))
        self.rec_use_prelim_button.setEnabled(self._prelim_kwp is not None)

    def _catalog_has_hybrid_inverter(self) -> bool:
        table = inverter_table(self._state.catalog.inverters)
        return bool((table["inverter_type"] == "Híbrido").any())

    def _on_recommendation_criteria_changed(self, *_args) -> None:
        self._refresh_recommendation_texts()
        if self._rec_cascading:
            return
        self._rec_cascading = True
        try:
            self.panel_picker.invalidate_recommendations()
            self.inverter_picker.invalidate_recommendations()
        finally:
            self._rec_cascading = False
        self._refresh_recommendation_texts()

    def _on_picker_changed(self, other: ComponentPicker) -> None:
        """Panel e inversor se recomiendan uno en función del otro (strings
        compatibles): al cambiar uno se recalculan los recomendados del otro."""
        if self._rec_cascading:
            return
        self._rec_cascading = True
        try:
            other.invalidate_recommendations()
        finally:
            self._rec_cascading = False
        self._refresh_recommendation_texts()

    def _apply_recommendations(self) -> None:
        if self.rec_target_kwp_spin.value() <= 0 and self._prelim_kwp is not None:
            self.rec_target_kwp_spin.setValue(self._prelim_kwp)
        for picker in (self.inverter_picker, self.panel_picker):
            picker.ensure_loaded()
            picker.recommend_check.setChecked(True)
            picker.apply_filters()
        # El inversor quedó elegido según el panel anterior: con el panel
        # recomendado ya elegido, se vuelve a acotar el inversor.
        self.inverter_picker.invalidate_recommendations()
        self._refresh_recommendation_texts()

    def refresh_catalog(self) -> None:
        """Actualiza los combos que dependen del catálogo propio."""
        self.consumption_editor.refresh_appliances()
        for picker in (self.panel_picker, self.inverter_picker):
            if picker.isVisible() or picker.match_count():
                picker.refresh()
        previous = self.battery_combo.currentText()
        self.battery_combo.clear()
        self.battery_combo.addItems(self._state.catalog.batteries.list_names())
        idx = self.battery_combo.findText(previous)
        if idx >= 0:
            self.battery_combo.setCurrentIndex(idx)
