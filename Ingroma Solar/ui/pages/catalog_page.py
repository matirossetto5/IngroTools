"""Pestaña de catálogo: explorar (con buscador y filtros por marca,
tecnología y rangos de potencia, tensiones, etc.) y administrar paneles,
inversores, baterías, estructuras de montaje y electrodomésticos. Paneles e
inversores muestran la base estándar CEC completa junto con los propios.

Paneles e inversores propios se cargan con un formulario simple, con los
mismos datos que trae cualquier ficha técnica (potencia, tensiones,
corrientes, coeficientes de temperatura); los parámetros eléctricos que
usa el motor de simulación (modelo de un diodo CEC / modelo Sandia) se
calculan automáticamente a partir de esos datos, así que no hace falta
conocerlos ni cargarlos por CSV. La importación/exportación CSV se
mantiene como opción avanzada para cargas masivas."""

from __future__ import annotations

from typing import Any

import pandas as pd
from pvlib.ivtools.sdm import fit_desoto_batzelis
from PySide6.QtWidgets import (
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from engine.catalog.appliance import Appliance
from engine.catalog.battery import Battery, BatteryChemistry
from engine.catalog.browse import INVERTER_COLUMNS, PANEL_COLUMNS, inverter_table, panel_table
from engine.catalog.inverter import Inverter, InverterType
from engine.catalog.panel import CellTechnology, PVModule
from engine.catalog.structure import MountingStructure, MountingType
from engine.diagrams.datasheet import (
    build_battery_datasheet,
    build_inverter_datasheet,
    build_pv_module_datasheet,
    build_structure_datasheet,
)
from engine.formatting import num
from ui.state import AppState
from ui.widgets.catalog_editor import CatalogEditorWidget, FieldSpec
from ui.widgets.component_browser import ComponentBrowser

_CHEMISTRY_LABELS = {
    BatteryChemistry.LFP: "Litio LFP",
    BatteryChemistry.NMC: "Litio NMC",
    BatteryChemistry.LEAD_ACID: "Plomo-ácido",
    BatteryChemistry.OTHER: "Otra",
}

_CELL_TECHNOLOGY_LABELS = {
    CellTechnology.MONO_C_SI: "Monocristalino",
    CellTechnology.POLY_C_SI: "Policristalino",
    CellTechnology.THIN_FILM_CDTE: "Capa fina (CdTe)",
    CellTechnology.THIN_FILM_CIGS: "Capa fina (CIGS)",
}

_INVERTER_TYPE_LABELS = {
    InverterType.STRING: "String",
    InverterType.CENTRAL: "Central",
    InverterType.MICRO: "Microinversor",
    InverterType.HYBRID: "Híbrido",
}

_PANEL_FIELDS = [
    FieldSpec("name", "Nombre / modelo"),
    FieldSpec("manufacturer", "Fabricante"),
    FieldSpec(
        "technology", "Tecnología de celda", kind="choice",
        choices=list(_CELL_TECHNOLOGY_LABELS.items()),
    ),
    FieldSpec("bifacial", "Bifacial", kind="choice", choices=[(False, "No"), (True, "Sí")]),
    FieldSpec("stc_power_w", "Potencia nominal (Pmp, STC)", kind="number", suffix=" W", default=550, maximum=1000),
    FieldSpec("v_oc_ref", "Tensión de circuito abierto (Voc)", kind="number", suffix=" V", default=49.5, maximum=100),
    FieldSpec("i_sc_ref", "Corriente de cortocircuito (Isc)", kind="number", suffix=" A", default=14.0, maximum=50),
    FieldSpec("v_mp_ref", "Tensión en punto de máxima potencia (Vmp)", kind="number", suffix=" V", default=41.5, maximum=100),
    FieldSpec("i_mp_ref", "Corriente en punto de máxima potencia (Imp)", kind="number", suffix=" A", default=13.2, maximum=50),
    FieldSpec("cells_in_series", "Cantidad de celdas en serie", kind="number", default=144, maximum=200, decimals=0),
    FieldSpec("alpha_sc_pct", "Coef. de temperatura de Isc", kind="number", suffix=" %/°C", default=0.05, minimum=-1, maximum=1, decimals=3),
    FieldSpec("beta_oc_pct", "Coef. de temperatura de Voc", kind="number", suffix=" %/°C", default=-0.27, minimum=-1, maximum=1, decimals=3),
    FieldSpec("gamma_r", "Coef. de temperatura de Pmp", kind="number", suffix=" %/°C", default=-0.35, minimum=-1, maximum=1, decimals=3),
    FieldSpec("length_m", "Largo", kind="number", suffix=" m", default=2.28, maximum=3, decimals=3),
    FieldSpec("width_m", "Ancho", kind="number", suffix=" m", default=1.13, maximum=3, decimals=3),
    FieldSpec(
        "max_system_voltage_v", "Tensión máxima del sistema", kind="choice",
        choices=[(1000.0, "1000 V"), (1500.0, "1500 V"), (None, "Sin dato (se supone 1000 V)")],
    ),
    FieldSpec("max_series_fuse_a", "Fusible serie máximo (0 = sin dato)", kind="number", suffix=" A",
              default=25, maximum=100, decimals=0),
    FieldSpec("bifaciality", "Bifacialidad (0 = sin dato; se supone 0,70)", kind="number",
              default=0, maximum=1, decimals=2),
]

_INVERTER_FIELDS = [
    FieldSpec("name", "Nombre / modelo"),
    FieldSpec("manufacturer", "Fabricante"),
    FieldSpec("inverter_type", "Tipo", kind="choice", choices=list(_INVERTER_TYPE_LABELS.items())),
    FieldSpec("pac_max_w", "Potencia AC nominal", kind="number", suffix=" W", default=5000, maximum=2_000_000),
    FieldSpec(
        "nominal_efficiency_pct", "Eficiencia (europea / ponderada)", kind="number", suffix=" %", default=97.0,
        minimum=80.0, maximum=99.9, decimals=1,
    ),
    FieldSpec("vdc0_v", "Tensión DC nominal", kind="number", suffix=" V", default=360, maximum=1500),
    FieldSpec("vdc_max_v", "Tensión DC máxima admisible", kind="number", suffix=" V", default=550, maximum=1500),
    FieldSpec("idc_max_a", "Corriente DC máxima (total)", kind="number", suffix=" A", default=20, maximum=2000),
    FieldSpec("n_mppt", "Entradas MPPT", kind="number", default=1, minimum=1, maximum=50, decimals=0),
    FieldSpec("mppt_max_current_a", "Corriente máx. por MPPT (0 = total / MPPT)", kind="number", suffix=" A",
              default=0, maximum=500, decimals=1),
    FieldSpec("mppt_max_isc_a", "Cortocircuito máx. por MPPT (0 = sin dato)", kind="number", suffix=" A",
              default=0, maximum=500, decimals=1),
    FieldSpec("mppt_low_v", "Tensión mínima de rango MPPT", kind="number", suffix=" V", default=200, maximum=1500),
    FieldSpec("mppt_high_v", "Tensión máxima de rango MPPT", kind="number", suffix=" V", default=500, maximum=1500),
    FieldSpec("vac_nominal_v", "Tensión AC nominal", kind="number", suffix=" V", default=230, maximum=1000),
]


def _build_panel(data: dict[str, Any]) -> PVModule:
    """Arma un `PVModule` a partir de los datos típicos de una ficha
    técnica; ajusta los parámetros del modelo de un diodo (CEC) que
    necesita el motor de simulación con `pvlib.ivtools.sdm.fit_cec_sam`,
    en vez de pedírselos al usuario."""
    name = str(data["name"]).strip()
    if not name:
        raise ValueError("El panel necesita un nombre.")

    alpha_sc = data["i_sc_ref"] * data["alpha_sc_pct"] / 100.0
    beta_oc = data["v_oc_ref"] * data["beta_oc_pct"] / 100.0

    try:
        fit = fit_desoto_batzelis(
            v_mp=data["v_mp_ref"],
            i_mp=data["i_mp_ref"],
            v_oc=data["v_oc_ref"],
            i_sc=data["i_sc_ref"],
            alpha_sc=alpha_sc,
            beta_voc=beta_oc,
        )
    except Exception as exc:
        raise ValueError(
            "No se pudo ajustar el modelo eléctrico con estos datos "
            "(revisá que las tensiones/corrientes sean consistentes entre sí)."
        ) from exc
    if fit["R_s"] <= 0 or fit["R_sh_ref"] <= 0:
        raise ValueError(
            "Los datos ingresados no describen una curva I-V físicamente válida "
            "(dio resistencia serie o paralelo negativa); revisá los valores."
        )

    return PVModule(
        name=name,
        manufacturer=str(data["manufacturer"]).strip(),
        technology=data["technology"],
        bifacial=data["bifacial"],
        stc_power_w=data["stc_power_w"],
        v_oc_ref=data["v_oc_ref"],
        i_sc_ref=data["i_sc_ref"],
        v_mp_ref=data["v_mp_ref"],
        i_mp_ref=data["i_mp_ref"],
        cells_in_series=int(data["cells_in_series"]),
        alpha_sc=alpha_sc,
        beta_oc=beta_oc,
        gamma_r=data["gamma_r"],
        a_ref=fit["a_ref"],
        i_l_ref=fit["I_L_ref"],
        i_o_ref=fit["I_o_ref"],
        r_s=fit["R_s"],
        r_sh_ref=fit["R_sh_ref"],
        adjust=0.0,
        length_m=data["length_m"] or None,
        width_m=data["width_m"] or None,
        max_system_voltage_v=data.get("max_system_voltage_v"),
        max_series_fuse_a=data.get("max_series_fuse_a") or None,
        bifaciality=data.get("bifaciality") or None,
    )


def _build_inverter(data: dict[str, Any]) -> Inverter:
    """Arma un `Inverter` a partir de los datos típicos de una ficha
    técnica. La curva de eficiencia del modelo Sandia (C0-C3) se deja
    plana (0) por no venir en las fichas comerciales; da una aproximación
    razonable para dimensionamiento, a diferencia de la base CEC (que sí
    trae la curva medida) para los inversores estándar.

    La potencia DC de referencia del modelo (Pdco, la que entrega la potencia
    AC nominal) sale de la eficiencia de la ficha: Pdco = Pac / eficiencia.
    No es la "potencia FV máxima de entrada" de las fichas (típicamente 1,3 a
    1,5 x Pac): usarla como Pdco bajaba la eficiencia simulada a ~67 %."""
    name = str(data["name"]).strip()
    if not name:
        raise ValueError("El inversor necesita un nombre.")
    efficiency = data.get("nominal_efficiency_pct")
    if efficiency is not None:
        if not 50.0 <= efficiency < 100.0:
            raise ValueError("La eficiencia del inversor debe estar entre 50 % y 100 %.")
        pdc0_w = data["pac_max_w"] / (efficiency / 100.0)
    else:  # CSV / llamadas viejas con la potencia DC de referencia explícita
        pdc0_w = data["pdc0_w"]
    if data["mppt_low_v"] >= data["mppt_high_v"]:
        raise ValueError("La tensión mínima del rango MPPT debe ser menor que la máxima.")
    if data["mppt_high_v"] > data["vdc_max_v"]:
        raise ValueError("El rango MPPT no puede superar la tensión DC máxima admisible.")

    return Inverter(
        name=name,
        manufacturer=str(data["manufacturer"]).strip(),
        inverter_type=data["inverter_type"],
        pac_max_w=data["pac_max_w"],
        pdc0_w=pdc0_w,
        vdc0_v=data["vdc0_v"],
        pso_w=data["pac_max_w"] * 0.001,
        c0=0.0,
        c1=0.0,
        c2=0.0,
        c3=0.0,
        pnt_w=1.0,
        vdc_max_v=data["vdc_max_v"],
        idc_max_a=data["idc_max_a"],
        mppt_low_v=data["mppt_low_v"],
        mppt_high_v=data["mppt_high_v"],
        vac_nominal_v=data["vac_nominal_v"],
        n_mppt=int(data.get("n_mppt") or 1),
        mppt_max_current_a=data.get("mppt_max_current_a") or None,
        mppt_max_isc_a=data.get("mppt_max_isc_a") or None,
    )

_MOUNTING_LABELS = {
    MountingType.ROOF_PITCHED: "Techo inclinado",
    MountingType.ROOF_FLAT: "Techo plano",
    MountingType.GROUND_FIXED: "Suelo fijo",
    MountingType.TRACKER_1AXIS: "Seguidor 1 eje",
    MountingType.TRACKER_2AXIS: "Seguidor 2 ejes",
    MountingType.CARPORT: "Carport",
    MountingType.FACADE: "Fachada",
}

_BATTERY_FIELDS = [
    FieldSpec("name", "Nombre"),
    FieldSpec("manufacturer", "Fabricante"),
    FieldSpec("chemistry", "Química", kind="choice", choices=list(_CHEMISTRY_LABELS.items())),
    FieldSpec("nominal_capacity_kwh", "Capacidad nominal", kind="number", suffix=" kWh", default=10, maximum=10_000),
    FieldSpec("nominal_voltage_v", "Tensión nominal", kind="number", suffix=" V", default=48, maximum=1000),
    FieldSpec("max_dod", "Profundidad de descarga máx.", kind="number", default=0.9, maximum=1, decimals=2),
    FieldSpec("round_trip_efficiency", "Eficiencia ida y vuelta", kind="number", default=0.95, maximum=1, decimals=2),
    FieldSpec("max_charge_power_kw", "Potencia máx. de carga", kind="number", suffix=" kW", default=5, maximum=1000),
    FieldSpec("max_discharge_power_kw", "Potencia máx. de descarga", kind="number", suffix=" kW", default=5, maximum=1000),
]

_STRUCTURE_FIELDS = [
    FieldSpec("name", "Nombre"),
    FieldSpec("manufacturer", "Fabricante"),
    FieldSpec("mounting_type", "Tipo de montaje", kind="choice", choices=list(_MOUNTING_LABELS.items())),
    FieldSpec("material", "Material", default="aluminio"),
    FieldSpec("min_tilt_deg", "Inclinación mínima", kind="number", suffix=" °", default=0, maximum=90),
    FieldSpec("max_tilt_deg", "Inclinación máxima", kind="number", suffix=" °", default=35, maximum=90),
]

_APPLIANCE_FIELDS = [
    FieldSpec("name", "Nombre"),
    FieldSpec("category", "Categoría", default="General"),
    FieldSpec("typical_power_w", "Potencia típica", kind="number", suffix=" W", default=100, maximum=20_000),
    FieldSpec(
        "default_hours_per_day", "Uso diario por defecto", kind="number", suffix=" h/día", default=1, maximum=24
    ),
]


def _readable_sheet(sheet: dict[str, str], row) -> dict[str, str]:
    """Completa la ficha de un ítem de la base CEC (que no trae marca) con la
    marca deducida del nombre, y usa la etiqueta legible de tipo/tecnología."""
    sheet = dict(sheet)
    if "Fabricante" in sheet and sheet["Fabricante"] == "—":
        sheet["Fabricante"] = str(row.get("manufacturer", "—"))
    if "Tecnología" in sheet and row.get("technology"):
        sheet["Tecnología"] = str(row["technology"])
    if "Tipo" in sheet and row.get("inverter_type"):
        sheet["Tipo"] = str(row["inverter_type"])
    if pd.notna(row.get("efficiency_pct")):
        label = "Eficiencia (STC)" if "technology" in row else "Pac/Pdc nominal"
        sheet[label] = f"{num(row['efficiency_pct'], 1)} %"
    sheet["Origen"] = str(row.get("origin", ""))
    return sheet


def _with_subtabs(*pages: tuple[QWidget, str]) -> QTabWidget:
    tabs = QTabWidget()
    for widget, title in pages:
        tabs.addTab(widget, title)
    return tabs


class CatalogPage(QWidget):
    """Catálogo de componentes propios: consultar, agregar y eliminar
    baterías, estructuras, electrodomésticos, paneles e inversores, todo
    con formularios (sin necesidad de CSV para el alta individual)."""

    def __init__(self, state: AppState, parent=None):
        super().__init__(parent)
        self._state = state

        header = QLabel("Catálogo de componentes")
        header.setObjectName("pageHeader")
        subheader = QLabel(
            "Explorá todos los componentes disponibles —la base estándar CEC de miles de paneles e inversores "
            "más los propios— con buscador y filtros por marca, tecnología y rangos de potencia, tensiones y "
            "demás características; tocá el título de una columna para ordenar. Los componentes propios se "
            "cargan en las pestañas “Mis …”; los cambios se guardan solos y quedan disponibles en todos los proyectos."
        )
        subheader.setObjectName("pageSubheader")
        subheader.setWordWrap(True)

        tabs = QTabWidget()
        catalog = state.catalog
        self._panel_editor = CatalogEditorWidget(
            catalog.panels.custom, PVModule, _PANEL_FIELDS, self._on_change,
            builder=_build_panel,
            intro=(
                "Cargá un panel con los mismos datos de la ficha técnica del fabricante (potencia, "
                "tensiones, corrientes y coeficientes de temperatura). El modelo eléctrico que usa el "
                "motor de simulación se calcula automáticamente a partir de estos datos."
            ),
            detail=build_pv_module_datasheet,
        )
        self._inverter_editor = CatalogEditorWidget(
            catalog.inverters.custom, Inverter, _INVERTER_FIELDS, self._on_change,
            builder=_build_inverter,
            intro="Cargá un inversor con los datos de su ficha técnica (potencias, tensiones y corrientes).",
            detail=build_inverter_datasheet,
        )
        self._battery_editor = CatalogEditorWidget(
            catalog.batteries, Battery, _BATTERY_FIELDS, self._on_change, detail=build_battery_datasheet
        )
        self._structure_editor = CatalogEditorWidget(
            catalog.structures, MountingStructure, _STRUCTURE_FIELDS, self._on_change,
            detail=build_structure_datasheet,
        )
        self._appliance_editor = CatalogEditorWidget(catalog.appliances, Appliance, _APPLIANCE_FIELDS, self._on_change)

        self.panel_browser = ComponentBrowser(
            PANEL_COLUMNS, lambda: panel_table(catalog.panels),
            detail=lambda name, row: _readable_sheet(build_pv_module_datasheet(catalog.panels.get(name)), row),
            search_placeholder="Buscar panel por modelo o marca (p. ej. “jinko 550”)…",
        )
        self.inverter_browser = ComponentBrowser(
            INVERTER_COLUMNS, lambda: inverter_table(catalog.inverters),
            detail=lambda name, row: _readable_sheet(build_inverter_datasheet(catalog.inverters.get(name)), row),
            search_placeholder="Buscar inversor por modelo o marca (p. ej. “fronius 5000”)…",
        )
        tabs.addTab(_with_subtabs(
            (self.panel_browser, "Explorar todos (base CEC + propios)"), (self._panel_editor, "Mis paneles (alta y baja)")
        ), "Paneles")
        tabs.addTab(_with_subtabs(
            (self.inverter_browser, "Explorar todos (base CEC + propios)"), (self._inverter_editor, "Mis inversores (alta y baja)")
        ), "Inversores")
        tabs.addTab(self._battery_editor, "Baterías")
        tabs.addTab(self._structure_editor, "Estructuras")
        tabs.addTab(self._appliance_editor, "Electrodomésticos")
        tabs.addTab(self._build_bulk_import_tab(), "Importación masiva (CSV)")

        layout = QVBoxLayout(self)
        layout.addWidget(header)
        layout.addWidget(subheader)
        layout.addWidget(tabs)

    def _on_change(self) -> None:
        self._state.save_catalog()
        self.panel_browser.refresh()
        self.inverter_browser.refresh()

    def refresh(self) -> None:
        """Vuelve a leer los catálogos (p. ej. tras importar un respaldo)."""
        for editor in self.findChildren(CatalogEditorWidget):
            editor.refresh()
        self.panel_browser.refresh()
        self.inverter_browser.refresh()
        self._refresh_counts()

    def _build_bulk_import_tab(self) -> QWidget:
        """Opción avanzada para cargar muchos paneles/inversores propios de
        una vez desde un CSV (por ejemplo, exportado de otra instalación de
        Ingroma Solar), en vez de cargarlos uno por uno con el formulario."""
        container = QWidget()
        layout = QVBoxLayout(container)
        info = QLabel(
            "Para cargar muchos paneles o inversores propios de una sola vez (por ejemplo, para pasarlos "
            "de otra instalación de Ingroma Solar), importalos desde un CSV con las columnas del modelo. "
            "Para cargar uno o pocos, es más simple usar las pestañas Paneles / Inversores."
        )
        info.setWordWrap(True)
        layout.addWidget(info)

        catalog = self._state.catalog
        self._panels_count_label = QLabel()
        self._inverters_count_label = QLabel()
        layout.addWidget(self._panels_count_label)
        layout.addWidget(self._inverters_count_label)

        panel_row = QHBoxLayout()
        import_panels = QPushButton("Importar paneles (CSV)")
        import_panels.clicked.connect(lambda: self._import_csv(catalog.panels.custom, self._panel_editor))
        export_panels = QPushButton("Exportar paneles propios (CSV)")
        export_panels.clicked.connect(lambda: self._export_csv(catalog.panels.custom))
        panel_row.addWidget(import_panels)
        panel_row.addWidget(export_panels)
        layout.addLayout(panel_row)

        inverter_row = QHBoxLayout()
        import_inverters = QPushButton("Importar inversores (CSV)")
        import_inverters.clicked.connect(lambda: self._import_csv(catalog.inverters.custom, self._inverter_editor))
        export_inverters = QPushButton("Exportar inversores propios (CSV)")
        export_inverters.clicked.connect(lambda: self._export_csv(catalog.inverters.custom))
        inverter_row.addWidget(import_inverters)
        inverter_row.addWidget(export_inverters)
        layout.addLayout(inverter_row)

        layout.addStretch()
        self._refresh_counts()
        return container

    def _refresh_counts(self) -> None:
        catalog = self._state.catalog
        self._panels_count_label.setText(f"Paneles propios cargados: {len(catalog.panels.custom)}")
        self._inverters_count_label.setText(f"Inversores propios cargados: {len(catalog.inverters.custom)}")

    def _import_csv(self, custom_catalog, editor: CatalogEditorWidget) -> None:
        path_str, _ = QFileDialog.getOpenFileName(self, "Importar CSV", "", "CSV (*.csv)")
        if not path_str:
            return
        try:
            items = custom_catalog.load_csv(path_str)
        except Exception as exc:  # noqa: BLE001 - CSV mal formado puede fallar de muchas formas
            QMessageBox.critical(self, "No se pudo importar", str(exc))
            return
        self._state.save_catalog()
        editor.refresh()
        self.panel_browser.refresh()
        self.inverter_browser.refresh()
        self._refresh_counts()
        QMessageBox.information(self, "Importación completa", f"Se cargaron {len(items)} ítems.")

    def _export_csv(self, custom_catalog) -> None:
        if len(custom_catalog) == 0:
            QMessageBox.information(self, "Nada para exportar", "Todavía no hay ítems propios cargados.")
            return
        path_str, _ = QFileDialog.getSaveFileName(self, "Exportar CSV", "catalogo.csv", "CSV (*.csv)")
        if not path_str:
            return
        custom_catalog.export_csv(path_str)
