"""Smoke tests de la UI de escritorio (PySide6): construyen los widgets y
disparan el pipeline completo sin mostrar una ventana real (`offscreen`).

Se saltan automáticamente si PySide6 no está instalado (extra opcional
`ui`), para no romper la suite del motor cuando no se instaló esa extra.
"""

import os
from pathlib import Path

import pandas as pd
import pytest

from engine.formatting import num

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QObject, Qt, QTimer, Signal
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QMessageBox, QPushButton

from engine.catalog import Inverter
from engine.models import CountryCode, InstallationType, Project, Site
from engine.storage.repository import ProjectRepository
from ui.dialogs.new_project_dialog import NewProjectDialog
from ui.main_window import MainWindow
from ui.pages.catalog_page import CatalogPage
from ui.pages.design_page import DesignPage
from ui.pages.projects_page import ProjectsPage
from ui.state import AppState


@pytest.fixture(scope="session")
def qapp():
    return QApplication.instance() or QApplication([])


@pytest.fixture(autouse=True)
def _suppress_message_boxes(monkeypatch):
    """Evita que un QMessageBox bloquee el test esperando un click real."""
    monkeypatch.setattr(QMessageBox, "warning", staticmethod(lambda *a, **k: QMessageBox.StandardButton.Ok))
    monkeypatch.setattr(QMessageBox, "critical", staticmethod(lambda *a, **k: QMessageBox.StandardButton.Ok))
    monkeypatch.setattr(QMessageBox, "information", staticmethod(lambda *a, **k: QMessageBox.StandardButton.Ok))
    monkeypatch.setattr(QMessageBox, "question", staticmethod(lambda *a, **k: QMessageBox.StandardButton.Yes))


@pytest.fixture
def state(tmp_path):
    return AppState(repository=ProjectRepository(":memory:"), catalog_dir=tmp_path / "catalog")


@pytest.fixture
def rosario_project() -> Project:
    site = Site(
        name="Casa Rosario", latitude=-32.9468, longitude=-60.6393, altitude_m=25,
        country=CountryCode.ARGENTINA,
    )
    return Project(name="Proyecto UI test", installation_type=InstallationType.RESIDENTIAL, site=site)


@pytest.fixture
def ui_test_inverter() -> Inverter:
    return Inverter(
        name="UI Test Inverter 5kW", pac_max_w=5000, pdc0_w=5200, vdc0_v=360, pso_w=15,
        c0=0, c1=0, c2=0, c3=0, pnt_w=1, vdc_max_v=550, idc_max_a=20, mppt_low_v=80,
        mppt_high_v=500, vac_nominal_v=400,
    )


# --- ventana principal --------------------------------------------------


def test_main_window_has_expected_tabs(qapp, state):
    window = MainWindow(state)
    assert window.tabs.count() == 5
    assert "Asistente" in window.tabs.tabText(0)
    assert "Proyectos" in window.tabs.tabText(1)
    assert "Diseño" in window.tabs.tabText(2)
    assert "Clima" in window.tabs.tabText(3)
    assert "Catálogo" in window.tabs.tabText(4)
    assert window.tabs.currentWidget() is window.quick_page


# --- diálogo de nuevo proyecto ------------------------------------------


def test_new_project_dialog_builds_valid_project(qapp):
    dialog = NewProjectDialog()
    dialog.project_name_edit.setText("Mi proyecto")
    dialog.client_name_edit.setText("Cliente X")
    dialog.site_name_edit.setText("Techo casa")
    dialog.latitude_spin.setValue(-32.9468)
    dialog.longitude_spin.setValue(-60.6393)
    dialog._on_accept()

    assert dialog.project is not None
    assert dialog.project.name == "Mi proyecto"
    assert dialog.project.site.latitude == pytest.approx(-32.9468)
    assert dialog.client_name == "Cliente X"


def test_new_project_dialog_rejects_empty_name(qapp):
    dialog = NewProjectDialog()
    dialog._on_accept()
    assert dialog.project is None


def test_new_project_dialog_prefills_and_edits_existing_project(qapp, rosario_project):
    dialog = NewProjectDialog(project=rosario_project, client_name="Cliente original")
    assert dialog.project_name_edit.text() == rosario_project.name
    assert dialog.client_name_edit.text() == "Cliente original"
    assert dialog.latitude_spin.value() == pytest.approx(rosario_project.site.latitude)

    dialog.project_name_edit.setText("Nombre editado")
    dialog._on_accept()

    assert dialog.project is not None
    assert dialog.project.id == rosario_project.id  # sigue siendo el mismo proyecto (upsert)
    assert dialog.project.name == "Nombre editado"


# --- pestaña de proyectos ---------------------------------------------


def test_projects_page_lists_saved_projects(qapp, state, rosario_project):
    state.repository.save_project(rosario_project)
    page = ProjectsPage(state)
    assert len(page._records) == 1
    assert page._records[0].project.name == rosario_project.name
    assert len(page._cards) == 1


def test_projects_page_open_emits_selected_project(qapp, state, rosario_project):
    state.repository.save_project(rosario_project)
    page = ProjectsPage(state)
    page._select(page._records[0])

    received = {}
    page.project_opened.connect(lambda proj, cid: received.update(project=proj, client_id=cid))
    page._open_selected()

    assert received["project"].id == rosario_project.id


def test_projects_page_edit_updates_project_preserving_status(qapp, state, rosario_project, monkeypatch):
    import ui.pages.projects_page as projects_page_module
    from engine.storage.status import ProjectStatus

    state.repository.save_project(rosario_project, status=ProjectStatus.APPROVED)
    page = ProjectsPage(state)
    page._select(page._records[0])

    received = {}
    page.project_edited.connect(lambda proj, cid: received.update(project=proj, client_id=cid))

    edited_project = rosario_project.model_copy(update={"name": "Proyecto renombrado"})

    class _FakeEditDialog:
        Accepted = NewProjectDialog.Accepted

        def __init__(self, parent=None, *, project=None, client_name="", state=None):
            self.project = edited_project
            self.client_name = ""

        def exec(self):
            return self.Accepted

        def deleteLater(self):
            pass

    monkeypatch.setattr(projects_page_module, "NewProjectDialog", _FakeEditDialog)
    page._edit_selected()

    updated = state.repository.get_project(rosario_project.id)
    assert updated.project.name == "Proyecto renombrado"
    assert updated.status == ProjectStatus.APPROVED  # el estado no se pisa al editar
    assert received["project"].name == "Proyecto renombrado"


# --- pipeline completo de diseño ----------------------------------------


class _FakeWeatherWorker(QObject):
    """Sustituto de `_WeatherFetchWorker` para tests: entrega el resultado
    en un ciclo del event loop (vía `QTimer.singleShot`) en lugar de un
    hilo de SO real, para no depender del scheduler del entorno de test."""

    succeeded = Signal(object)
    failed = Signal(object, str)
    finished = Signal()

    def __init__(self, site, parent=None):
        super().__init__(parent)
        self._site = site

    def start(self) -> None:
        QTimer.singleShot(0, self._run)

    def _run(self) -> None:
        import ui.pages.design_page as design_page_module

        try:
            weather = design_page_module.load_pvgis_tmy(self._site)
        except Exception as exc:  # noqa: BLE001 - misma semántica que el worker real
            self.failed.emit(design_page_module._synthetic_clearsky_weather(self._site), str(exc))
        else:
            self.succeeded.emit(weather)
        self.finished.emit()


def test_design_page_full_pipeline(qapp, state, rosario_project, ui_test_inverter, monkeypatch):
    import ui.pages.design_page as design_page_module

    def _no_network(*_args, **_kwargs):
        raise ConnectionError("sin red (test)")

    monkeypatch.setattr(design_page_module, "load_pvgis_tmy", _no_network)
    monkeypatch.setattr(design_page_module, "_WeatherFetchWorker", _FakeWeatherWorker)

    state.repository.save_project(rosario_project)
    state.select_project(rosario_project)
    state.catalog.inverters.custom.add(ui_test_inverter)

    page = DesignPage(state)
    page.load_project()
    page.panel_combo.addItem("Advance_Power_API_M310")
    page.inverter_combo.addItem(ui_test_inverter.name)

    page.prelim_consumption_spin.setValue(6000)
    page._run_preliminary_sizing()
    QTest.qWait(200)
    assert page.prelim_cards["power"][0].text().endswith("kWp")
    assert "estimación de cielo despejado" in page.prelim_warning_label.text()
    assert state.design.sizing_result is None  # el predimensionado no toca el dimensionamiento detallado

    page._run_sizing()
    # El clima ya quedó cacheado por el predimensionado (mismo sitio), así
    # que este paso no dispara una segunda descarga.
    QTest.qWait(200)
    assert state.design.sizing_result is not None
    assert state.design.sizing_result.n_panels > 0

    page._run_simulation()
    assert state.design.simulation_summary is not None
    assert state.design.simulation_summary.total_ac_energy_kwh > 0

    page._run_economics()
    assert state.design.economic_result is not None

    page._run_compliance()
    assert isinstance(state.design.compliance_issues, list)

    html = page._build_report_html()
    assert html is not None
    assert "<!DOCTYPE html>" in html
    assert rosario_project.name in html

    page._save_version()
    versions = state.repository.list_versions(rosario_project.id)
    assert len(versions) == 1
    assert versions[0].design_snapshot["n_panels"] == state.design.sizing_result.n_panels


def test_design_page_offers_compatible_equipment_on_mismatch(qapp, state, rosario_project, ui_test_inverter, monkeypatch):
    import ui.pages.design_page as design_page_module
    from ui.dialogs.mismatch_dialog import PanelInverterMismatchDialog

    monkeypatch.setattr(design_page_module, "load_pvgis_tmy", lambda *_a, **_k: (_ for _ in ()).throw(ConnectionError("x")))
    monkeypatch.setattr(design_page_module, "_WeatherFetchWorker", _FakeWeatherWorker)
    shown = []

    def _pick_first_inverter(dialog):
        shown.append(dialog)
        dialog.inverter_list.setCurrentRow(0)
        dialog._use_inverter()
        return 1

    monkeypatch.setattr(PanelInverterMismatchDialog, "exec", _pick_first_inverter)

    state.repository.save_project(rosario_project)
    state.select_project(rosario_project)
    narrow = ui_test_inverter.model_copy(update={"name": "Inversor angosto", "mppt_low_v": 520, "mppt_high_v": 540})
    state.catalog.inverters.custom.add(narrow)

    page = DesignPage(state)
    page.load_project()
    assert page.panel_picker.set_selected("Advance_Power_API_M310")
    assert page.inverter_picker.set_selected(narrow.name)
    page._run_sizing()
    QTest.qWait(200)

    assert len(shown) == 1
    chosen = shown[0].chosen_inverter
    assert chosen and chosen != narrow.name
    assert page.inverter_combo.currentText() == chosen
    assert "Qué buscar" in page.results_text.toPlainText()
    # Con el inversor sugerido el dimensionamiento se rehízo y salió bien.
    assert state.design.sizing_result is not None
    assert state.design.inverter_name == chosen


def test_design_page_uses_bills_for_balance_economics_and_persistence(
    qapp, state, rosario_project, ui_test_inverter, monkeypatch
):
    import ui.pages.design_page as design_page_module
    from engine.storage.status import ProjectStatus

    monkeypatch.setattr(design_page_module, "_WeatherFetchWorker", _FakeWeatherWorker)
    monkeypatch.setattr(design_page_module, "load_pvgis_tmy", lambda *_a, **_k: (_ for _ in ()).throw(ConnectionError("x")))

    state.repository.save_project(rosario_project, status=ProjectStatus.IN_PROGRESS)
    state.select_project(rosario_project)
    state.catalog.inverters.custom.add(ui_test_inverter)

    page = DesignPage(state)
    page.load_project()
    page.panel_combo.addItem("Advance_Power_API_M310")
    page.inverter_combo.addItem(ui_test_inverter.name)

    editor = page.consumption_editor
    csv_text = (
        "desde;hasta;kwh;importe\n"
        "01/01/2025;28/02/2025;700;105000\n01/03/2025;30/04/2025;500;75000\n"
        "01/05/2025;30/06/2025;600;90000\n01/07/2025;31/08/2025;800;120000\n"
        "01/09/2025;31/10/2025;450;67500\n01/11/2025;31/12/2025;550;82500\n"
    )
    assert editor.import_csv_text(csv_text) == 6
    assert editor.analysis().complete_year
    editor._apply_bills()
    assert page.consumption_spin.value() == pytest.approx(3600, rel=0.01)

    # Se persistió en el proyecto, sin pisar el estado del proyecto.
    record = state.repository.get_project(rosario_project.id)
    assert len(record.project.consumption_bills) == 6
    assert record.project.annual_consumption_kwh == pytest.approx(3600, rel=0.01)
    assert record.status == ProjectStatus.IN_PROGRESS

    page._use_bill_price()
    assert page.tariff_spin.value() == pytest.approx(150, rel=0.01)

    page._run_sizing()
    QTest.qWait(200)
    page._run_simulation()
    balance = state.design.energy_balance
    assert balance is not None
    assert balance.consumption_kwh == pytest.approx(page.consumption_spin.value(), rel=0.001)
    assert 0 < balance.self_consumption_ratio <= 1
    assert len(page.balance_chart.series()) == 2

    page._run_economics()
    assert state.design.economic_result is not None
    html = page._build_report_html()
    assert "Consumo y balance energético" in html
    assert state.design.to_snapshot()["self_consumption_ratio"] == pytest.approx(
        balance.self_consumption_ratio, abs=1e-4
    )

    # Al abrir otro proyecto no se arrastran las facturas anteriores.
    other = rosario_project.model_copy(update={"id": __import__("uuid").uuid4(), "name": "Otro", "consumption_bills": []})
    state.select_project(other)
    page.load_project()
    assert editor.bills() == []


def test_consumption_editor_bill_form_and_cleanup(qapp, state):
    from ui.widgets.consumption_editor import ConsumptionEditor

    editor = ConsumptionEditor(state.catalog.appliances)
    editor.bill_period_combo.setCurrentText("Bimestral")
    editor.bill_start_edit.setDate(editor.bill_start_edit.date().addYears(0))
    assert editor.bill_start_edit.date().daysTo(editor.bill_end_edit.date()) in (58, 59, 60, 61)

    editor.bill_kwh_spin.setValue(0)
    editor._add_bill()  # sin kWh: no agrega
    assert editor.bills() == []

    editor.bill_kwh_spin.setValue(480)
    editor.bill_amount_spin.setValue(72000)
    first_end = editor.bill_end_edit.date()
    editor._add_bill()
    assert len(editor.bills()) == 1
    assert editor.bill_start_edit.date() == first_end.addDays(1)  # encadena la próxima factura
    assert editor.use_bills_button.isEnabled()
    assert editor.average_price() == pytest.approx(150)

    editor.bill_table.selectRow(0)
    editor.bill_table.setCurrentCell(0, 0)
    editor._remove_bill()
    assert editor.bills() == []
    assert not editor.use_bills_button.isEnabled()

    # Editar el total a mano mantiene la forma mensual pero cambia el origen informado.
    editor.set_annual_consumption(3650, [100.0] * 12, "Facturas")
    editor.total_spin.setValue(2400)
    assert sum(editor.monthly_kwh()) == pytest.approx(2400)
    assert "a mano" in editor.source_description()


def test_design_page_report_is_none_without_sizing(qapp, state, rosario_project):
    state.repository.save_project(rosario_project)
    state.select_project(rosario_project)
    page = DesignPage(state)
    page.load_project()
    assert page._build_report_html() is None


# --- interacción real de mouse (no solo llamar al método) ------------------


def test_real_mouse_click_on_refresh_updates_projects_table(qapp, state, rosario_project):
    """Confirma que el signal `clicked` de un botón está realmente conectado
    al handler, disparando un click de mouse de verdad (no solo invocando el
    método `_open_selected`/`refresh` directamente como hacen los demás
    tests de este archivo)."""
    page = ProjectsPage(state)
    assert len(page._records) == 0

    state.repository.save_project(rosario_project)
    assert len(page._records) == 0  # todavía no se refrescó el tablero

    refresh_button = next(b for b in page.findChildren(QPushButton) if b.text() == "Actualizar")
    QTest.mouseClick(refresh_button, Qt.LeftButton)

    assert len(page._records) == 1
    assert page._records[0].project.name == rosario_project.name


# --- pestaña de catálogo (baterías/paneles/inversores por formulario) ------


def test_catalog_editor_choice_field_round_trips_the_enum_value(qapp, state):
    """Regresión: el combo de un campo `kind='choice'` debía mostrar la
    etiqueta legible pero enviar el valor (enum) al modelo; antes de este
    fix estaba invertido y agregar una batería tiraba un error de
    validación apenas se tocaba el combo."""
    from engine.catalog.battery import CHEMISTRY_LABELS, BatteryChemistry

    page = CatalogPage(state)
    battery_editor = next(
        w for w in page.findChildren(object)
        if w.__class__.__name__ == "CatalogEditorWidget" and "chemistry" in getattr(w, "_inputs", {})
    )

    chemistry_combo = battery_editor._inputs["chemistry"]
    assert chemistry_combo.currentText() in CHEMISTRY_LABELS.values()
    assert chemistry_combo.currentData() in BatteryChemistry

    battery_editor._inputs["name"].setText("Batería de prueba")
    battery_editor._add_item()

    assert state.catalog.batteries.get("Batería de prueba").chemistry == chemistry_combo.currentData()


def test_catalog_page_adds_panel_from_datasheet_form(qapp, state):
    """El alta de un panel propio usa datos típicos de ficha técnica
    (potencias, tensiones, corrientes, coeficientes de temperatura) y
    ajusta el modelo eléctrico solo, sin pedir CSV ni parámetros del
    modelo de un diodo."""
    page = CatalogPage(state)
    panel_editor = page._panel_editor

    panel_editor._inputs["name"].setText("Panel de prueba 550W")
    panel_editor._add_item()

    panel = state.catalog.panels.custom.get("Panel de prueba 550W")
    assert panel.stc_power_w == pytest.approx(550)
    assert panel.a_ref > 0
    assert panel.r_s > 0
    assert panel.r_sh_ref > 0

    curve = panel.iv_curve(1000, 25)
    assert curve["p_mp"] == pytest.approx(panel.stc_power_w, rel=0.03)


def test_catalog_page_adds_inverter_from_datasheet_form(qapp, state):
    page = CatalogPage(state)
    inverter_editor = page._inverter_editor

    inverter_editor._inputs["name"].setText("Inversor de prueba 5kW")
    inverter_editor._add_item()

    inverter = state.catalog.inverters.custom.get("Inversor de prueba 5kW")
    assert inverter.pac_max_w == pytest.approx(5000)
    assert inverter.ac_power(360, 4000) > 0


def test_catalog_editor_survives_disk_error_on_save(qapp, state):
    """Si falla el guardado a disco (disco lleno, permisos, etc.) al agregar
    o borrar un ítem, se avisa con un diálogo en vez de tirar abajo la UI
    con una excepción sin manejar."""

    def _broken_save():
        raise OSError("disco lleno (simulado)")

    from engine.catalog.battery import Battery, BatteryChemistry
    from ui.pages.catalog_page import _BATTERY_FIELDS
    from ui.widgets.catalog_editor import CatalogEditorWidget

    catalog = state.catalog.batteries
    catalog.add(
        Battery(
            name="Preexistente", chemistry=BatteryChemistry.LFP, nominal_capacity_kwh=5,
            nominal_voltage_v=48, max_charge_power_kw=5, max_discharge_power_kw=5,
        )
    )

    editor = CatalogEditorWidget(catalog, Battery, _BATTERY_FIELDS, on_change=_broken_save)

    editor._inputs["name"].setText("Batería nueva")
    editor._add_item()  # no debe lanzar, aunque el guardado falle
    assert catalog.get("Batería nueva") is not None  # se agregó en memoria igual

    editor.table.selectRow(0)
    editor._delete_selected()  # tampoco debe lanzar


def test_projects_page_export_and_import_database(qapp, state, rosario_project, tmp_path):
    from engine.catalog import Battery
    from ui.main_window import MainWindow

    state.repository.save_project(rosario_project)
    state.catalog.batteries.add(
        Battery(name="LFP test", nominal_capacity_kwh=5, nominal_voltage_v=51.2,
                max_charge_power_kw=2, max_discharge_power_kw=2)
    )
    page = ProjectsPage(state)
    backup = tmp_path / "respaldo.zip"
    assert page.export_database_to(backup).projects == 1

    other_state = AppState(repository=ProjectRepository(":memory:"), catalog_dir=tmp_path / "otro")
    window = MainWindow(other_state)
    summary = window.projects_page.import_database_from(backup)
    assert summary.projects == 1
    assert len(window.projects_page._records) == 1
    assert "LFP test" in other_state.catalog.batteries.list_names()
    assert (tmp_path / "otro" / "batteries.csv").exists()  # el catálogo importado queda guardado


# --- tipos de instalación, viento, tarifa, financiamiento, PDF ---------------


def _prepared_page(state, project, inverter, monkeypatch, battery=True):
    import ui.pages.design_page as design_page_module
    from engine.catalog import Battery

    monkeypatch.setattr(design_page_module, "_WeatherFetchWorker", _FakeWeatherWorker)
    monkeypatch.setattr(
        design_page_module, "load_pvgis_tmy", lambda *_a, **_k: (_ for _ in ()).throw(ConnectionError("x"))
    )
    state.repository.save_project(project)
    state.select_project(project)
    state.catalog.inverters.custom.add(inverter)
    if battery:
        state.catalog.batteries.add(
            Battery(name="LFP 5", nominal_capacity_kwh=5, nominal_voltage_v=51.2,
                    max_charge_power_kw=2.5, max_discharge_power_kw=2.5)
        )
    page = DesignPage(state)
    page.load_project()
    page.panel_combo.addItem("Advance_Power_API_M310")
    page.inverter_combo.addItem(inverter.name)
    return page


@pytest.mark.parametrize(
    "kind",
    [InstallationType.COMMERCIAL_INDUSTRIAL, InstallationType.UTILITY_SCALE, InstallationType.OFF_GRID,
     InstallationType.HYBRID],
)
def test_design_page_runs_every_installation_type(qapp, state, rosario_project, ui_test_inverter, monkeypatch, kind):
    project = rosario_project.model_copy(update={"installation_type": kind})
    page = _prepared_page(state, project, ui_test_inverter, monkeypatch)
    page.consumption_spin.setValue(20000 if kind != InstallationType.OFF_GRID else 3000)
    if kind == InstallationType.UTILITY_SCALE:
        page.target_kwp_spin.setValue(1000)

    # los parámetros específicos del tipo son los únicos visibles (la potencia
    # objetivo, en todos menos el aislado, que va por el mes más desfavorable)
    assert (not page.target_kwp_spin.isHidden()) == (kind != InstallationType.OFF_GRID)
    assert (not page.sizing_criterion_combo.isHidden()) == (
        kind in (InstallationType.COMMERCIAL_INDUSTRIAL, InstallationType.HYBRID)
    )
    assert (not page.battery_group.isHidden()) == (kind in (InstallationType.OFF_GRID, InstallationType.HYBRID))
    assert (not page.autonomy_days_spin.isHidden()) == (kind == InstallationType.OFF_GRID)

    page.battery_combo.setCurrentText("LFP 5")
    page._run_sizing()
    QTest.qWait(200)
    sizing = state.design.sizing_result
    assert sizing is not None and sizing.installation_type == kind
    assert page.sizing_table.rowCount() >= 8
    assert page.unifilar_chart.svg().startswith("<svg")

    page._run_simulation()
    assert state.design.simulation_summary is not None
    assert page.loss_table.rowCount() >= 7
    if kind == InstallationType.UTILITY_SCALE:
        assert state.design.energy_balance is None
    else:
        assert state.design.energy_balance is not None
        assert page.balance_table.rowCount() == 13

    page.export_price_spin.setValue(40)
    page._run_economics()
    assert state.design.economic_result is not None
    assert page.cashflow_chart.svg().startswith("<svg")
    assert page.production_chart.svg().startswith("<svg")  # la «Producción proyectada» de la memoria
    assert page.economics_table.rowCount() == 6
    expects_comparison = kind not in (InstallationType.UTILITY_SCALE, InstallationType.OFF_GRID)
    assert (not page.compensation_combo.isHidden()) == expects_comparison
    assert (not page.export_price_spin.isHidden()) == (kind != InstallationType.OFF_GRID)
    assert (page.schemes_table.rowCount() == 3) == expects_comparison

    html = page._build_report_html()
    assert "Resumen del sistema" in html and "Flujo de caja" in html
    if sizing.n_batteries:
        assert "Baterías" in html
        assert "Pérdidas en las baterías" in html
    assert ("distribuidora" in page.excludes_text.toPlainText()) == (kind != InstallationType.OFF_GRID)
    if kind == InstallationType.OFF_GRID:  # sin red no hay excedentes para vender ni energía comprada
        assert "Producción no aprovechada" in html and "Consumo sin abastecer" in html
        assert "Esquema de excedentes" not in html and "Precio de inyección" not in html
        page.export_price_spin.setValue(4000)
        npv = state.design.economic_result.npv
        page._run_economics()
        assert state.design.economic_result.npv == pytest.approx(npv)
    assert state.design.to_snapshot()["n_inverters"] == sizing.n_inverters


def test_hybrid_and_off_grid_need_a_battery(qapp, state, rosario_project, ui_test_inverter, monkeypatch):
    project = rosario_project.model_copy(update={"installation_type": InstallationType.HYBRID})
    page = _prepared_page(state, project, ui_test_inverter, monkeypatch, battery=False)
    page._weather = None
    page._run_sizing()
    QTest.qWait(200)
    assert state.design.sizing_result is None


def test_no_wind_or_snow_in_design_and_old_inputs_are_ignored(qapp, state, rosario_project, ui_test_inverter,
                                                              monkeypatch):
    """Viento y nieve se retiraron (la app es solo para el diseño eléctrico): un
    proyecto guardado con esos campos abre igual y la memoria no los menciona."""
    rosario_project.design_inputs = {"wind_speed_ms_spin": 45.0, "design_snow_load_spin": 30.0,
                                     "structure_combo": "Vieja"}
    page = _prepared_page(state, rosario_project, ui_test_inverter, monkeypatch, battery=False)
    assert not hasattr(page, "wind_speed_ms_spin") and not hasattr(page, "design_snow_load_spin")
    page._run_sizing()
    QTest.qWait(200)
    page._run_compliance()
    html = page._build_report_html()
    assert "CIRSOC" not in html and "viento" not in html.lower().replace("viento medio", "")


def test_analysis_currency_usd_with_devaluation(qapp, state, rosario_project, ui_test_inverter, monkeypatch):
    page = _prepared_page(state, rosario_project, ui_test_inverter, monkeypatch, battery=False)
    page._run_sizing()
    QTest.qWait(200)
    page._run_simulation()
    page.tariff_spin.setValue(100)
    page.escalation_spin.setValue(20)
    page.exchange_rate_spin.setValue(1000)
    page.cost_currency_combo.setCurrentIndex(page.cost_currency_combo.findData("ARS"))  # costos en pesos

    page._run_economics()  # costos y análisis en pesos, como antes
    assert state.design.economic_result.currency == "ARS" and state.design.economic_currency == "ARS"
    assert "$ " in page.economics_table.item(0, 1).text() and "US$" not in page.economics_table.item(0, 1).text()
    assert page.devaluation_spin.isHidden()  # costos en pesos y análisis en pesos: no hace falta

    page.cost_currency_combo.setCurrentIndex(page.cost_currency_combo.findData("USD"))  # equipos en dólares
    page._run_economics()
    ars = state.design.economic_result

    page.analysis_currency_combo.setCurrentIndex(page.analysis_currency_combo.findData("USD"))
    assert not page.devaluation_spin.isHidden()  # con análisis en dólares sí se pide
    page.devaluation_spin.setValue(20)  # igual a la escalación de la tarifa
    page._run_economics()
    usd = state.design.economic_result
    assert usd.currency == "USD" and state.design.economic_exchange_rate == 1000
    assert page.economics_table.item(0, 1).text().startswith("US$ ")
    assert state.design.capex.total == pytest.approx(-ars.cash_flows.loc[0])  # el CAPEX guardado sigue en pesos
    assert usd.cash_flows.loc[0] == pytest.approx(ars.cash_flows.loc[0] / 1000)
    assert state.design.to_snapshot()["economic_currency"] == "USD"

    # con devaluación = escalación, el resultado en dólares no depende de ese valor común
    page.escalation_spin.setValue(35)
    page.devaluation_spin.setValue(35)
    page._run_economics()
    assert state.design.economic_result.npv == pytest.approx(usd.npv, rel=1e-6)

    html = page._build_report_html()
    assert "US$" in html and "Devaluación anual estimada" in html

    page.devaluation_spin.setValue(60)
    page._run_economics()
    assert state.design.economic_result.npv < usd.npv


def test_budget_exports_to_excel_in_the_analysis_currency(qapp, state, rosario_project, ui_test_inverter, monkeypatch,
                                                         tmp_path):
    openpyxl = pytest.importorskip("openpyxl")
    page = _prepared_page(state, rosario_project, ui_test_inverter, monkeypatch, battery=False)
    page._run_sizing()
    QTest.qWait(200)
    page._run_simulation()
    import ui.pages.design_page as design_page_module

    warned = []
    monkeypatch.setattr(design_page_module.QMessageBox, "warning", lambda *a, **k: warned.append(a[1]))
    assert page.export_budget_to(tmp_path / "antes.xlsx") is None and warned  # sin economía no exporta

    page.analysis_currency_combo.setCurrentIndex(page.analysis_currency_combo.findData("USD"))
    page.exchange_rate_spin.setValue(1000)
    page.margin_spin.setValue(20)
    page._run_economics()
    path = page.export_budget_to(tmp_path / "pres.xlsx")
    wb = openpyxl.load_workbook(path)
    assert wb.sheetnames == ["Materiales", "Presupuesto"]
    assert wb["Materiales"]["E4"].number_format.startswith('"US$"')
    n_panels = state.design.sizing_result.n_panels
    assert wb["Materiales"]["C4"].value == n_panels
    # costo unitario del panel: se cargó en US$ y el costo por panel de la planilla es ese mismo valor
    assert wb["Materiales"]["E4"].value == pytest.approx(page.cost_per_panel_spin.value())
    budget = wb["Presupuesto"]
    margin_cells = [c.value for row in budget.iter_rows() for c in row if c.value == pytest.approx(0.20)]
    assert margin_cells  # el margen cargado en la propuesta viaja a la planilla


def test_alternatives_comparator_compares_and_restores_the_design(qapp, state, rosario_project, ui_test_inverter,
                                                                  monkeypatch):
    page = _prepared_page(state, rosario_project, ui_test_inverter, monkeypatch, battery=False)
    smaller = ui_test_inverter.model_copy(update={"name": "UI Test Inverter 3kW", "pac_max_w": 3000, "pdc0_w": 3200})
    state.catalog.inverters.custom.add(smaller)
    page.consumption_spin.setValue(6000)
    page.panel_picker.set_selected("Advance_Power_API_M310")
    page.inverter_picker.set_selected(ui_test_inverter.name)
    page._run_sizing()
    QTest.qWait(200)
    page._run_simulation()
    page._run_economics()
    before = state.design
    kept = (before.panel_name, before.inverter_name, before.economic_result.npv, before.sizing_result.array_kwp)

    assert page.alternatives_table.rowCount() == 0
    page._add_alternative()
    page.inverter_picker.set_selected(smaller.name)
    page.cost_inverter_spin.setValue(700)
    page._add_alternative()
    assert page.alternatives_table.rowCount() == 2
    assert page.alternatives_table.item(1, 2).text() == smaller.name
    page.inverter_picker.set_selected(ui_test_inverter.name)  # lo que el usuario tenía al terminar de armar la lista
    page.cost_inverter_spin.setValue(900)

    page.compare_alternatives()
    table = page.alternatives_result_table
    assert not table.isHidden()
    labels = [table.item(r, 0).text() for r in range(table.rowCount())]
    assert {"Producción específica", "Inversión (costo)", "TIR", "Costo de la energía (LCOE)"} <= set(labels)
    assert [table.horizontalHeaderItem(c).text() for c in range(table.columnCount())][1:] == ["Alternativa A", "Alternativa B"]
    assert page.alternative_selector.count() == 2
    # cada alternativa usa su inversor y su costo: las inversiones difieren
    capex_row = labels.index("Inversión (costo)")
    assert table.item(capex_row, 1).text() != table.item(capex_row, 2).text()
    # el diseño del usuario quedó como estaba
    assert page.inverter_combo.currentText() == ui_test_inverter.name and page.cost_inverter_spin.value() == 900
    after = state.design
    assert (after.panel_name, after.inverter_name, after.economic_result.npv, after.sizing_result.array_kwp) == kept

    page.alternative_selector.setCurrentIndex(1)
    page._use_selected_alternative()
    QTest.qWait(200)
    assert page.inverter_combo.currentText() == smaller.name and page.cost_inverter_spin.value() == 700
    assert state.design.inverter_name == smaller.name


def test_alternatives_comparator_reports_incompatible_pairs_without_dialogs(qapp, state, rosario_project,
                                                                            ui_test_inverter, monkeypatch):
    page = _prepared_page(state, rosario_project, ui_test_inverter, monkeypatch, battery=False)
    tiny = ui_test_inverter.model_copy(update={"name": "Inversor de baja tensión", "vdc_max_v": 30, "mppt_low_v": 10,
                                               "mppt_high_v": 28})
    state.catalog.inverters.custom.add(tiny)
    page.panel_picker.set_selected("Advance_Power_API_M310")
    page.inverter_picker.set_selected(ui_test_inverter.name)
    page._run_sizing()
    QTest.qWait(200)
    page._run_simulation()
    page._run_economics()
    page._add_alternative()
    page.inverter_picker.set_selected(tiny.name)
    page._add_alternative()
    page.inverter_picker.set_selected(ui_test_inverter.name)
    page.compare_alternatives()  # si abriera un diálogo modal, el test se colgaría
    table = page.alternatives_result_table
    assert any((table.item(r, 0).text() == "No se pudieron calcular") for r in range(table.rowCount()))
    assert page.alternative_selector.count() == 1
    assert state.design.inverter_name == ui_test_inverter.name and state.design.economic_result is not None


def test_alternatives_comparator_needs_two_alternatives_and_a_design(qapp, state, rosario_project, ui_test_inverter,
                                                                    monkeypatch):
    import ui.pages.design_page as design_page_module

    page = _prepared_page(state, rosario_project, ui_test_inverter, monkeypatch, battery=False)
    messages = []
    monkeypatch.setattr(design_page_module.QMessageBox, "information", lambda *a, **k: messages.append(a[1]))
    monkeypatch.setattr(design_page_module.QMessageBox, "warning", lambda *a, **k: messages.append(a[1]))
    page.compare_alternatives()
    assert messages[-1] == "Faltan alternativas"
    page.panel_picker.set_selected("Advance_Power_API_M310")
    page.inverter_picker.set_selected(ui_test_inverter.name)
    for _ in range(5):
        page._add_alternative()
    assert page.alternatives_table.rowCount() == 4 and messages[-1] == "Máximo de alternativas"
    page.compare_alternatives()
    assert messages[-1] == "Falta el diseño"


def test_tiered_tariff_and_financing_change_results(qapp, state, rosario_project, ui_test_inverter, monkeypatch):
    page = _prepared_page(state, rosario_project, ui_test_inverter, monkeypatch, battery=False)
    page.consumption_spin.setValue(4800)
    page._run_sizing()
    QTest.qWait(200)
    page._run_simulation()
    page.tariff_spin.setValue(100)
    page._run_economics()
    flat = state.design.economic_result.npv

    page.tier1_limit_spin.setValue(200)
    page.tier2_price_spin.setValue(250)  # los kWh que desplaza el sistema son los del tramo caro
    page._run_economics()
    tiered = state.design.economic_result.npv
    assert tiered > flat

    page.down_payment_spin.setValue(30)
    page.loan_rate_spin.setValue(40)
    page._run_economics()
    assert state.design.economic_result.cash_flows.loc[0] == pytest.approx(-0.3 * state.design.capex.total)
    assert state.design.economic_result.npv != tiered

    page.tier1_limit_spin.setValue(0)
    page.tier2_price_spin.setValue(0)


def test_losses_are_editable_and_change_production(qapp, state, rosario_project, ui_test_inverter, monkeypatch):
    page = _prepared_page(state, rosario_project, ui_test_inverter, monkeypatch, battery=False)
    page._run_sizing()
    QTest.qWait(200)
    page._run_simulation()
    base = state.design.simulation_summary.total_ac_energy_kwh
    page.loss_spins["soiling"].setValue(15.0)
    page._run_simulation()
    assert state.design.simulation_summary.total_ac_energy_kwh < base * 0.95
    page._reset_losses()
    assert page.loss_spins["soiling"].value() == pytest.approx(2.0)


def test_measured_load_curve_is_adopted_and_persisted(qapp, state, rosario_project, ui_test_inverter, monkeypatch):
    page = _prepared_page(state, rosario_project, ui_test_inverter, monkeypatch, battery=False)
    lines = ["fecha_hora;kw"]
    for month in ("01", "02", "03"):
        for day in range(1, 29):
            for hour in range(24):
                lines.append(f"{day:02d}/{month}/2025 {hour:02d}:00;{1.5 if 19 <= hour <= 22 else 0.3}".replace(".", ","))
    editor = page.consumption_editor
    assert editor.import_curve_text("\n".join(lines))
    assert editor.use_curve_button.isEnabled()
    editor._apply_curve()
    assert editor.load_profile() is not None and not editor.load_shape_combo.isEnabled()
    record = state.repository.get_project(rosario_project.id)
    assert record.project.load_profile_12x24 is not None

    page.load_project()  # reabrir el proyecto restaura la curva
    assert page.consumption_editor.load_profile() is not None

    page._run_sizing()
    QTest.qWait(200)
    page._run_simulation()
    # La noche concentra el consumo y no hay sol: el autoconsumo baja respecto del perfil típico.
    assert state.design.energy_balance.self_consumption_ratio < 0.6
    assert "Curva de carga medida" in state.design.consumption_source


def test_pdf_export_runs_when_web_engine_is_available(qapp, state, rosario_project, ui_test_inverter, monkeypatch, tmp_path):
    pytest.importorskip("PySide6.QtWebEngineCore")
    if hasattr(os, "geteuid") and os.geteuid() == 0 and "no-sandbox" not in os.environ.get("QTWEBENGINE_CHROMIUM_FLAGS", ""):
        pytest.skip("Chromium no corre como root sin --no-sandbox (QTWEBENGINE_CHROMIUM_FLAGS)")
    page = _prepared_page(state, rosario_project, ui_test_inverter, monkeypatch, battery=False)
    page._run_sizing()
    QTest.qWait(200)
    import webbrowser

    monkeypatch.setattr(webbrowser, "open", lambda *_a, **_k: True)
    results = []
    page.pdf_finished.connect(lambda path, ok: results.append((path, ok)))
    target = tmp_path / "memoria.pdf"
    assert page.export_pdf_to(page._build_report_html(), target)
    for _ in range(100):
        if results:
            break
        QTest.qWait(100)
    assert results and results[0][1] is True
    assert target.read_bytes().startswith(b"%PDF")


def test_memoria_tecnica_del_motor_comun_con_graficos(qapp, state, rosario_project, ui_test_inverter, monkeypatch, tmp_path):
    pytest.importorskip("matplotlib")
    pytest.importorskip("fitz")
    from ui.svg_raster import svg_a_array

    imagen = svg_a_array("<svg xmlns='http://www.w3.org/2000/svg' width='40' height='20'><rect width='40' height='20' fill='red'/></svg>", 200)
    assert imagen.shape == (100, 200, 4) and tuple(imagen[50, 100]) == (255, 0, 0, 255)
    assert svg_a_array("no es svg") is None

    page = _prepared_page(state, rosario_project, ui_test_inverter, monkeypatch, battery=False)
    assert page._build_memoria() is None
    page._run_sizing()
    QTest.qWait(200)
    memoria = page._build_memoria()
    assert any(b.tipo == "figura" for b in memoria.bloques)   # unifilar / plano / vista 3D
    from ingro_brand.memoria import exportar_pdf

    destino = Path(os.environ.get("SOLAR_PDF_OUT") or tmp_path / "memoria.pdf")
    exportar_pdf(memoria, destino)
    assert destino.read_bytes().startswith(b"%PDF")
    # el mismo contenido sale en texto, como en el resto de las herramientas (PDF · Word · texto)
    from ingro_brand.memoria import exportar_texto

    assert page.txt_button.text() == "Exportar texto"
    texto = tmp_path / "memoria.txt"
    exportar_texto(memoria, texto)
    assert len(texto.read_text(encoding="utf-8")) > 500


# --- mejoras: búsqueda interactiva, explorador de catálogo, clima y análisis de consumo ---


def _wait_for(qapp, condition, timeout=30.0):
    """Espera sin `QTest.qWait` (que retiene el GIL y frena a los hilos que usan numpy)."""
    import time

    deadline = time.time() + timeout
    while not condition() and time.time() < deadline:
        qapp.processEvents()
        time.sleep(0.02)
    return condition()


def test_design_pickers_list_everything_and_filter_live(qapp, state):
    page = DesignPage(state)
    picker = page.panel_picker
    picker.ensure_loaded()
    # Sin escribir nada ya aparece la lista (acotada), no hay botón "Buscar".
    assert picker.combo.count() > 0
    assert picker.match_count() > 10_000

    picker.search_edit.setText("canadian")
    picker.apply_filters()
    assert 0 < picker.match_count() < 1000
    assert all("canadian" in picker.combo.itemText(i).lower() for i in range(picker.combo.count()))

    picker.min_edit.setText("400")
    picker.max_edit.setText("450")
    picker.apply_filters()
    assert "W" in picker.summary_label.text()
    assert 0 < picker.match_count()

    picker.clear_filters()
    assert picker.set_selected("Advance_Power_API_M310")
    assert page.panel_combo.currentText() == "Advance_Power_API_M310"

    inverter_picker = page.inverter_picker
    inverter_picker.ensure_loaded()
    assert inverter_picker.combo.count() > 0
    assert "kW" in inverter_picker.summary_label.text()


def test_catalog_browser_filters_by_brand_technology_and_power(qapp, state):
    page = CatalogPage(state)
    browser = page.panel_browser
    total = browser.total_count()
    assert total > 10_000 and browser.filtered().shape[0] == total

    browser.set_choice("technology", "Monocristalino")
    browser.set_range("stc_power_w", 400, 450)
    browser.apply_filters()
    shown = browser.filtered()
    assert 0 < len(shown) < total
    assert (shown["technology"] == "Monocristalino").all() and shown["stc_power_w"].between(400, 450).all()

    browser.table.selectRow(0)
    assert browser.selected_name() == shown.iloc[0]["name"]
    assert browser.detail_table.rowCount() > 5  # ficha con todos los datos

    browser.clear_filters()
    assert len(browser.filtered()) == total

    browser.search_edit.setText("fronius")
    browser.apply_filters()
    inverter_browser = page.inverter_browser
    inverter_browser.search_edit.setText("fronius")
    inverter_browser.apply_filters()
    assert len(inverter_browser.filtered()) > 0


def test_catalog_editor_filters_custom_items(qapp, state):
    from engine.catalog.battery import Battery, BatteryChemistry

    for name, kwh in (("Pila chica", 5), ("Pila grande", 20)):
        state.catalog.batteries.add(Battery(
            name=name, chemistry=BatteryChemistry.LFP, nominal_capacity_kwh=kwh, nominal_voltage_v=48,
            max_charge_power_kw=5, max_discharge_power_kw=5,
        ))
    page = CatalogPage(state)
    browser = page._battery_editor.browser
    assert len(browser.filtered()) == 2
    browser.set_range("nominal_capacity_kwh", 10, None)
    browser.apply_filters()
    assert list(browser.filtered()["name"]) == ["Pila grande"]


def test_climate_page_renders_charts_and_tables(qapp, state, rosario_project):
    from pvlib.location import Location

    from engine.climate import WeatherSeries
    from engine.climate.optimal_angle import OptimalAngleResult
    from ui.pages.climate_page import ClimatePage

    def loader(site):
        times = pd.date_range("2024-01-01", "2025-01-01", freq="1h", tz="UTC", inclusive="left")
        data = Location(site.latitude, site.longitude).get_clearsky(times)
        data["temp_air"], data["wind_speed"] = 18.0, 3.0
        return WeatherSeries(data=data, source="pvgis_tmy", site=site), OptimalAngleResult(30, 0, 1900)

    state.select_project(rosario_project)
    page = ClimatePage(state, loader=loader)
    assert not page.export_button.isEnabled()
    page.load()
    assert _wait_for(qapp, lambda: page.export_button.isEnabled())
    assert page.monthly_table.rowCount() == 12
    assert page.summary_table.rowCount() >= 8
    for chart in (page.irradiation_chart, page.temperature_chart, page.wind_chart, page.typical_day_chart,
                  page.ghi_heatmap, page.temp_heatmap):
        assert chart.svg().startswith("<svg")
    assert state.climate_cache  # segunda apertura no vuelve a descargar

    page.set_project(None)
    assert page.monthly_table.rowCount() == 0 and not page.export_button.isEnabled()


def test_climate_page_reports_download_failure(qapp, state, rosario_project):
    from ui.pages.climate_page import ClimatePage

    def broken(_site):
        raise ConnectionError("sin red (test)")

    state.select_project(rosario_project)
    page = ClimatePage(state, loader=broken)
    page.load()
    assert _wait_for(qapp, lambda: "No se pudieron descargar" in page.status_label.text())
    assert page.reload_button.isEnabled()


def _clearsky_weather(site, source, ghi_scale=1.0):
    from pvlib.location import Location

    from engine.climate import WeatherSeries
    from engine.climate.optimal_angle import OptimalAngleResult

    times = pd.date_range("2023-01-01", "2024-01-01", freq="1h", tz="UTC", inclusive="left")
    data = Location(site.latitude, site.longitude).get_clearsky(times)
    data["ghi"] *= ghi_scale
    data["temp_air"], data["wind_speed"] = 18.0, 3.0
    return WeatherSeries(data=data, source=source, site=site), OptimalAngleResult(30, 0, 1900)


def test_climate_page_switches_source_and_design_adopts_it(qapp, state, rosario_project):
    from ui.pages.climate_page import ClimatePage

    state.select_project(rosario_project)
    page = ClimatePage(
        state,
        loader=lambda site: _clearsky_weather(site, "pvgis_tmy"),
        nasa_loader=lambda site: _clearsky_weather(site, "nasa_power", 0.9),
    )
    design = DesignPage(state)
    page.load()
    assert _wait_for(qapp, lambda: page.export_button.isEnabled())
    assert page.source_combo.currentIndex() == 0
    assert design._get_weather(rosario_project).source == "pvgis_tmy"
    serial = state.weather_choice_serial

    page.source_combo.setCurrentIndex(1)
    page._on_source_chosen(1)
    assert _wait_for(qapp, lambda: state.cached_weather(rosario_project.site).source == "nasa_power")
    assert _wait_for(qapp, lambda: page.source_combo.isEnabled())
    assert page.source_combo.currentIndex() == 1 and "NASA" in page.status_label.text()
    assert state.weather_choice_serial == serial + 1
    # el diseño deja su copia de PVGIS y usa la que se eligió
    assert design._get_weather(rosario_project).source == "nasa_power"


def test_climate_page_failed_source_switch_keeps_previous_source(qapp, state, rosario_project):
    from ui.pages.climate_page import ClimatePage

    def broken(_site):
        raise ConnectionError("NASA caída (test)")

    state.select_project(rosario_project)
    page = ClimatePage(state, loader=lambda site: _clearsky_weather(site, "pvgis_tmy"), nasa_loader=broken)
    page.load()
    assert _wait_for(qapp, lambda: page.export_button.isEnabled())
    page.source_combo.setCurrentIndex(1)
    page._on_source_chosen(1)
    assert _wait_for(qapp, lambda: "No se pudieron descargar" in page.status_label.text())
    assert page.source_combo.isEnabled() and page.source_combo.currentIndex() == 0
    assert state.cached_weather(rosario_project.site).source == "pvgis_tmy"


def test_climate_page_loads_custom_tmy_in_local_time_and_reports_bad_files(qapp, state, rosario_project, tmp_path):
    from pvlib.location import Location

    from ui.pages.climate_page import ClimatePage

    site = rosario_project.site
    utc = pd.date_range("2023-01-01", "2024-01-01", freq="1h", tz="UTC", inclusive="left")
    df = Location(site.latitude, site.longitude).get_clearsky(utc)[["ghi", "dni", "dhi"]]
    df["temp_air"], df["wind_speed"] = 20.0, 2.0
    df.index = utc.tz_convert("America/Argentina/Buenos_Aires").tz_localize(None)
    df.index.name = "time"
    good = tmp_path / "mi_tmy.csv"
    df.to_csv(good)

    state.select_project(rosario_project)
    page = ClimatePage(state, loader=lambda s: _clearsky_weather(s, "pvgis_tmy"))
    assert page.load_custom_file(good) is None
    weather = state.cached_weather(site)
    assert weather.source == "custom:mi_tmy.csv" and "mi_tmy.csv" in page.status_label.text()
    assert weather.data.index[0] == utc[0]  # el CSV en hora local vuelve exactamente a los instantes UTC de origen
    assert page.source_combo.currentIndex() == -1 and page.export_button.isEnabled()

    broken = tmp_path / "roto.csv"
    df.drop(columns=["dni"]).to_csv(broken)
    assert "Faltan columnas" in page.load_custom_file(broken)
    assert state.cached_weather(site).source == "custom:mi_tmy.csv"  # el clima anterior queda


def test_climate_page_compares_pvgis_and_nasa(qapp, state, rosario_project):
    from ui.pages.climate_page import ClimatePage

    state.select_project(rosario_project)
    page = ClimatePage(
        state,
        loader=lambda site: _clearsky_weather(site, "pvgis_tmy"),
        nasa_loader=lambda site: _clearsky_weather(site, "nasa_power", 0.93),
    )
    assert not page.comparison_table.isVisibleTo(page)
    page.compare_button.click()
    assert _wait_for(qapp, lambda: page.comparison_table.rowCount() == 4)
    assert page.comparison_chart.svg().startswith("<svg")
    ghi_row = [page.comparison_table.item(0, c).text() for c in range(4)]
    assert "-7,0 %" in ghi_row[3]
    assert "-7,0 %" in page.comparison_note.text() and "normal" not in page.comparison_note.text()
    assert page.compare_button.isEnabled()


def test_consumption_editor_shows_charts_and_tables(qapp, state):
    import datetime as dt

    from engine.consumption import ElectricBill
    from ui.widgets.consumption_editor import ConsumptionEditor

    editor = ConsumptionEditor(state.catalog.appliances)
    assert editor.monthly_table.rowCount() == 12  # ya con el total por defecto
    assert editor.monthly_chart.svg().startswith("<svg") and editor.heatmap_chart.svg()
    assert editor.hourly_table.rowCount() == 24
    assert not editor.appliance_chart.isVisibleTo(editor)

    bills = [
        ElectricBill(period_start=dt.date(2025, m, 1), period_end=dt.date(2025, m + 1, 1) - dt.timedelta(days=1),
                     kwh=100 + 20 * m, amount=(100 + 20 * m) * (90 + 5 * m))
        for m in (1, 3, 5, 7)
    ]
    editor.set_bills(bills)
    assert editor.price_chart.svg().startswith("<svg")

    editor.appliance_combo.setCurrentText("Heladera con freezer")
    editor._add_appliance_row()
    assert editor.appliance_chart.svg().startswith("<svg")
    assert editor.appliance_share_table.rowCount() == 1
    editor.total_spin.setValue(9000)
    assert "9.000" in editor.overview_label.text()


# --- regresiones: datos del proyecto, clima compartido y nuevas opciones -------


def _project_with_consumption(rosario_project):
    import datetime as dt

    from engine.consumption import ElectricBill

    return rosario_project.model_copy(update={
        "consumption_bills": [ElectricBill(period_start=dt.date(2025, 1, 1), period_end=dt.date(2025, 2, 28), kwh=600)],
        "annual_consumption_kwh": 3600.0, "load_shape": "commercial_daytime",
        "load_profile_12x24": [[1.0] * 24 for _ in range(12)], "notes": "nota",
    })


def test_editing_a_project_keeps_its_consumption_data(qapp, rosario_project):
    project = _project_with_consumption(rosario_project)
    dialog = NewProjectDialog(project=project, client_name="Cliente")
    dialog.project_name_edit.setText("Renombrado")
    dialog.installation_type_combo.setCurrentIndex(dialog.installation_type_combo.findData(InstallationType.HYBRID))
    dialog._on_accept()
    edited = dialog.project
    assert edited.name == "Renombrado" and edited.installation_type == InstallationType.HYBRID
    # Antes el diálogo armaba un Project nuevo y se perdían facturas, curva y consumo.
    assert len(edited.consumption_bills) == 1
    assert edited.annual_consumption_kwh == 3600.0
    assert edited.load_shape == "commercial_daytime" and edited.load_profile_12x24 is not None
    assert edited.notes == "nota" and edited.created_at == project.created_at and edited.id == project.id


def test_projects_page_opens_and_edits_the_current_database_record(qapp, state, rosario_project, monkeypatch):
    import ui.pages.projects_page as projects_page_module

    state.repository.save_project(rosario_project)
    page = ProjectsPage(state)
    page._select(page._records[0])
    # Diseño guarda el consumo después de armar el tablero (la tarjeta queda vieja).
    state.repository.save_project(_project_with_consumption(rosario_project))

    opened = []
    page.project_opened.connect(lambda project, _client: opened.append(project))
    page._open_selected()
    assert len(opened[0].consumption_bills) == 1

    seen = {}

    class _CapturingDialog:
        Accepted = NewProjectDialog.Accepted

        def __init__(self, parent=None, *, project=None, client_name="", state=None):
            seen["project"] = project
            self.project, self.client_name = None, ""

        def exec(self):
            return 0

        def deleteLater(self):
            pass

    monkeypatch.setattr(projects_page_module, "NewProjectDialog", _CapturingDialog)
    page._edit_selected()
    assert len(seen["project"].consumption_bills) == 1


def test_deleting_the_open_project_closes_it_everywhere(qapp, state, rosario_project):
    state.repository.save_project(rosario_project)
    window = MainWindow(state)
    page = window.projects_page
    page._open(page._records[0])
    assert state.current_project is not None
    page._select(page._records[0])
    page._delete_selected()
    assert state.current_project is None
    # Tocar el consumo ya no vuelve a guardar (resucitar) el proyecto borrado.
    window.design_page._persist_consumption()
    assert state.repository.list_projects() == []
    assert "Ningún proyecto" in window.design_page.project_label.text()


def test_manual_annual_consumption_is_saved_in_the_project(qapp, state, rosario_project):
    state.repository.save_project(rosario_project)
    state.select_project(rosario_project)
    page = DesignPage(state)
    page.load_project()
    page.consumption_spin.setValue(2_500_000)  # más de 1 GWh/año (antes el tope era 1.000.000)
    page.consumption_spin.editingFinished.emit()
    record = state.repository.get_project(rosario_project.id)
    assert record.project.annual_consumption_kwh == pytest.approx(2_500_000)


def test_design_page_reuses_weather_downloaded_by_another_screen(qapp, state, rosario_project, ui_test_inverter, monkeypatch):
    from pvlib.location import Location

    import ui.pages.design_page as design_page_module
    from engine.climate import WeatherSeries

    class _NoDownload:
        def __init__(self, *_a, **_k):
            raise AssertionError("no debería volver a descargar el clima")

    monkeypatch.setattr(design_page_module, "_WeatherFetchWorker", _NoDownload)
    times = pd.date_range("2023-01-01", "2024-01-01", freq="1h", tz="UTC", inclusive="left")
    data = Location(rosario_project.site.latitude, rosario_project.site.longitude).get_clearsky(times) * 0.8
    data["temp_air"], data["wind_speed"] = 18.0, 3.0
    state.remember_weather(WeatherSeries(data=data, source="pvgis_tmy", site=rosario_project.site))

    state.repository.save_project(rosario_project)
    state.select_project(rosario_project)
    state.catalog.inverters.custom.add(ui_test_inverter)
    page = DesignPage(state)
    page.load_project()
    page.panel_combo.addItem("Advance_Power_API_M310")
    page.inverter_combo.addItem(ui_test_inverter.name)
    page._run_sizing()
    assert state.design.sizing_result is not None
    assert state.design.weather.source == "pvgis_tmy"
    assert "PVGIS" in dict(page.sizing_table.to_rows())["Datos climáticos"]
    assert page.sizing_warning_label.text() == "" or "sin conexión" not in page.sizing_warning_label.text()


def test_offline_fallback_is_flagged_in_sizing_and_report(qapp, state, rosario_project, ui_test_inverter, monkeypatch):
    page = _prepared_page(state, rosario_project, ui_test_inverter, monkeypatch, battery=False)
    page._run_sizing()
    QTest.qWait(200)
    assert state.design.weather.is_fallback
    assert not state.climate_cache  # la estimación de respaldo no se comparte
    assert "sin conexión" in page.sizing_warning_label.text()
    page._run_simulation()
    html = page._build_report_html()
    assert "Datos climáticos" in html and "cielo despejado" in html and "sobrestimadas" in html


def test_fixed_orientation_from_the_ui(qapp, state, rosario_project, ui_test_inverter, monkeypatch):
    page = _prepared_page(state, rosario_project, ui_test_inverter, monkeypatch, battery=False)
    page._run_sizing()
    QTest.qWait(200)
    optimal = state.design.sizing_result
    page.optimal_orientation_check.setChecked(False)
    assert page.tilt_spin.isEnabled()
    page.tilt_spin.setValue(10)
    page.azimuth_spin.setValue(270)
    page._run_sizing()
    fixed = state.design.sizing_result
    assert (fixed.tilt_deg, fixed.azimuth_deg) == (10, 270)
    assert fixed.specific_yield_kwh_per_kwp < optimal.specific_yield_kwh_per_kwp


def test_inverter_replacement_lowers_npv_and_is_reported(qapp, state, rosario_project, ui_test_inverter, monkeypatch):
    page = _prepared_page(state, rosario_project, ui_test_inverter, monkeypatch, battery=False)
    page._run_sizing()
    QTest.qWait(200)
    page._run_simulation()
    page._run_economics()
    without = state.design.economic_result.npv
    page.inverter_replacement_spin.setValue(12)
    page._run_economics()
    assert state.design.economic_result.npv < without
    assert "Reemplazo de inversores" in page._build_report_html()


def test_ui_compliance_checks_string_voltages(qapp, state, rosario_project, ui_test_inverter, monkeypatch):
    page = _prepared_page(state, rosario_project, ui_test_inverter, monkeypatch, battery=False)
    page._run_sizing()
    QTest.qWait(200)
    page._run_compliance()
    codes = {issue.code for issue in state.design.compliance_issues}
    assert "ar_string_overvoltage" not in codes  # el dimensionamiento respeta la Vdc máx.

    # Un string más largo que lo admisible se detecta como error.
    from engine.sizing.string_config import StringConfiguration

    sizing = state.design.sizing_result
    sizing.inverter_groups[0].string_configuration = StringConfiguration(20, 1, 20)
    page._run_compliance()
    assert "ar_string_overvoltage" in {issue.code for issue in state.design.compliance_issues}


def test_custom_inverter_uses_datasheet_efficiency(qapp, state):
    page = CatalogPage(state)
    editor = page._inverter_editor
    editor._inputs["name"].setText("Inversor 5k eficiente")
    editor._inputs["nominal_efficiency_pct"].setValue(97.5)
    editor._add_item()
    inverter = state.catalog.inverters.custom.get("Inversor 5k eficiente")
    assert inverter.nominal_efficiency_pct == pytest.approx(97.5)
    # A media potencia la eficiencia simulada queda cerca de la de la ficha (antes podía dar ~67 %).
    assert inverter.ac_power(inverter.vdc0_v, 2500) / 2500 == pytest.approx(0.975, abs=0.01)


def test_sizing_warns_about_inverters_with_implausible_efficiency(qapp, state, rosario_project, ui_test_inverter, monkeypatch):
    # Inversor propio cargado con el formulario anterior: Pdco = potencia FV máxima (7,5 kW para 5 kW AC).
    legacy = ui_test_inverter.model_copy(update={"name": "Propio viejo", "pdc0_w": 7500})
    page = _prepared_page(state, rosario_project, legacy, monkeypatch, battery=False)
    page._run_sizing()
    QTest.qWait(200)
    assert "eficiencia nominal de 67 %" in page.sizing_warning_label.text()


def test_design_page_flags_stale_results(qapp, state, rosario_project, ui_test_inverter, monkeypatch):
    from ui.widgets.status_banner import FRESH, PENDING, STALE

    page = _prepared_page(state, rosario_project, ui_test_inverter, monkeypatch)
    assert all(b.state == PENDING for b in page._banners.values())

    page._run_sizing()
    QTest.qWait(200)
    page._run_simulation()
    page.export_price_spin.setValue(40)
    page._run_economics()
    assert [page._banners[k].state for k in ("sizing", "simulation", "economics")] == [FRESH] * 3
    assert not page.economics_kpis.isHidden() or page.economics_kpis.isVisibleTo(page)

    # cambiar un dato del dimensionamiento avisa en éste y en los siguientes
    page.coverage_spin.setValue(page.coverage_spin.value() / 2)
    assert [page._banners[k].state for k in ("sizing", "simulation", "economics")] == [STALE] * 3

    # recalcular el dimensionamiento vacía la simulación y la economía previas
    page._run_sizing()
    QTest.qWait(200)
    assert page._banners["sizing"].state == FRESH
    assert page._banners["simulation"].state == STALE and page._banners["economics"].state == STALE
    assert page.simulation_table.rowCount() == 0 and page.economics_table.rowCount() == 0


def test_costs_in_dollars_are_converted_before_comparing_with_the_peso_tariff(
    qapp, state, rosario_project, ui_test_inverter, monkeypatch
):
    """Los equipos se cotizan en US$ y la tarifa en $: sin convertir, un
    CAPEX de miles de «dólares» contra un kWh de 120 «pesos» daba recupero
    de 0 años y TIR inexistente."""
    page = _prepared_page(state, rosario_project, ui_test_inverter, monkeypatch, battery=False)
    page.consumption_spin.setValue(6000)
    page._run_sizing()
    QTest.qWait(200)
    page._run_simulation()

    assert page.cost_currency_combo.currentData() == "USD"
    page.exchange_rate_spin.setValue(1000)
    page._run_economics()
    sizing = state.design.sizing_result
    expected_usd = (
        page.cost_per_panel_spin.value() * sizing.n_panels
        + page.cost_inverter_spin.value() * sizing.n_inverters
        + page.cost_structure_per_panel_spin.value() * sizing.n_panels
        + page.cost_bos_spin.value() + page.cost_labor_spin.value()
    )
    result = state.design.economic_result
    assert state.design.capex.total == pytest.approx(expected_usd * 1000)
    assert result.simple_payback_years > 1
    assert result.irr is not None

    page.cost_currency_combo.setCurrentIndex(page.cost_currency_combo.findData("ARS"))
    assert page.exchange_rate_spin.isHidden()
    page._run_economics()
    assert state.design.capex.total == pytest.approx(expected_usd)


# --- datos de Diseño guardados con el proyecto ------------------------------


def test_design_inputs_are_saved_with_the_project_and_restored_on_reopen(qapp, state, rosario_project, ui_test_inverter):
    state.repository.save_project(rosario_project)
    state.catalog.inverters.custom.add(ui_test_inverter)
    state.select_project(rosario_project)
    page = DesignPage(state)
    page.load_project()

    page.panel_picker.set_selected("Advance_Power_API_M310")
    page.inverter_picker.set_selected(ui_test_inverter.name)
    page.cost_currency_combo.setCurrentIndex(page.cost_currency_combo.findData("ARS"))
    page.cost_per_panel_spin.setValue(250_000)
    page.tariff_spin.setValue(185.5)
    page.losses_group.setChecked(True)
    page.loss_spins["soiling"].setValue(4.0)
    page.dc_length_spin.setValue(47)
    assert page._inputs_timer.isActive()  # se guarda solo, con una pequeña demora
    page.flush_design_inputs()

    # «Reabrir la app»: página nueva, proyecto leído de la base.
    stored = state.repository.get_project(rosario_project.id).project
    assert stored.design_inputs["tariff_spin"] == pytest.approx(185.5)
    state.select_project(stored)
    reopened = DesignPage(state)
    reopened.load_project()
    assert reopened.cost_currency_combo.currentData() == "ARS"
    assert reopened.exchange_rate_spin.isHidden()
    assert reopened.cost_per_panel_spin.value() == pytest.approx(250_000)
    assert reopened.tariff_spin.value() == pytest.approx(185.5)
    assert reopened.losses_group.isChecked()
    assert reopened.loss_spins["soiling"].value() == pytest.approx(4.0)
    assert reopened.dc_length_spin.value() == pytest.approx(47)
    assert reopened.panel_combo.currentText() == "Advance_Power_API_M310"
    assert reopened.inverter_combo.currentText() == ui_test_inverter.name
    assert not reopened._inputs_timer.isActive()  # restaurar no dispara otro guardado


def test_switching_projects_does_not_carry_over_inputs(qapp, state, rosario_project):
    other = Project(name="Otro", installation_type=InstallationType.RESIDENTIAL, site=rosario_project.site)
    for project in (rosario_project, other):
        state.repository.save_project(project)
    state.select_project(rosario_project)
    page = DesignPage(state)
    page.load_project()
    default_tariff = page.tariff_spin.value()
    page.tariff_spin.setValue(999)

    state.select_project(other)
    page.load_project()  # guarda lo pendiente en el primero y abre el segundo
    assert page.tariff_spin.value() == pytest.approx(default_tariff)
    assert state.repository.get_project(rosario_project.id).project.design_inputs["tariff_spin"] == 999
    assert state.repository.get_project(other.id).project.design_inputs == {}


def test_pending_inputs_do_not_resurrect_a_deleted_project(qapp, state, rosario_project):
    state.repository.save_project(rosario_project)
    window = MainWindow(state)
    window._on_project_opened(rosario_project, None)
    window.design_page.tariff_spin.setValue(321)
    state.repository.delete_project(rosario_project.id)
    window._on_project_deleted(rosario_project.id)
    assert state.repository.list_projects() == []


def test_closing_the_window_saves_pending_inputs(qapp, state, rosario_project):
    state.repository.save_project(rosario_project)
    window = MainWindow(state)
    window._on_project_opened(rosario_project, None)
    window.design_page.opex_spin.setValue(123)
    window.close()
    assert state.repository.get_project(rosario_project.id).project.design_inputs["opex_spin"] == 123


def _window_with_quote(state, monkeypatch, weather):
    window = MainWindow(state)
    page = window.quick_page
    page.city_combo.setCurrentText("Rosario")
    page.bill_kwh_spin.setValue(400)
    page.price_spin.setValue(150)
    monkeypatch.setattr(state, "cached_weather", lambda _site: weather)
    page.calculate()
    assert page.quote() is not None
    return window


def test_closing_with_an_unsaved_proposal_offers_to_save_it(qapp, state, representative_year_weather, monkeypatch):
    from ingro_brand import cierre

    window = _window_with_quote(state, monkeypatch, representative_year_weather)
    answers = [cierre.Respuesta.CANCELAR, cierre.Respuesta.GUARDAR]
    monkeypatch.setattr(cierre, "preguntar_guardar", lambda *_a: answers.pop(0))
    assert window.close() is False and state.repository.list_projects() == []
    assert window.close() is True and len(state.repository.list_projects()) == 1
    assert not window.quick_page.has_unsaved_proposal()
    assert window.close() is True and answers == []  # ya guardada: no vuelve a preguntar


def test_edited_data_is_recalculated_before_saving_or_sending(qapp, state, representative_year_weather, monkeypatch):
    window = _window_with_quote(state, monkeypatch, representative_year_weather)
    page = window.quick_page
    page._choose(0)
    before = page.quote().annual_consumption_kwh
    page.bill_kwh_spin.setValue(800)
    project, _client = page.save_as_project()
    assert project.annual_consumption_kwh == pytest.approx(2 * before, rel=0.01)
    assert page.chosen_offer() is page.quote().offers[0]  # se conserva la opción elegida
    page.price_spin.setValue(0)
    assert page.build_proposal_html() is None and page.summary_text() is None  # falta un dato: no sale nada viejo


def test_design_downloads_do_not_block_or_crash_the_exit(monkeypatch):
    from ui.widgets import background

    codes = []
    monkeypatch.setattr(background.os, "_exit", codes.append)
    monkeypatch.setattr(background, "_RUNNING", {type("T", (), {"isRunning": lambda self: True})()})
    background.leave(76)
    monkeypatch.setattr(background, "_RUNNING", set())
    assert codes == [76] and background.leave(0) == 0


def test_rooftop_panels_run_hotter_and_produce_less_than_open_rack(qapp, state, rosario_project, ui_test_inverter, monkeypatch):
    page = _prepared_page(state, rosario_project, ui_test_inverter, monkeypatch, battery=False)
    # Residencial: por defecto, sobre techo con cámara de aire.
    assert page.thermal_mounting_combo.currentData() == "roof_ventilated"
    page.consumption_spin.setValue(6000)
    page._run_sizing()
    QTest.qWait(200)
    page._run_simulation()
    roof = state.design.simulation_summary.total_ac_energy_kwh
    assert any("Uc = 20" in page.loss_table.item(r, 1).text() for r in range(page.loss_table.rowCount()))

    page.thermal_mounting_combo.setCurrentIndex(page.thermal_mounting_combo.findData("open_rack"))
    assert page._banners["simulation"].state == "stale"
    page._run_simulation()
    open_rack = state.design.simulation_summary.total_ac_energy_kwh
    assert open_rack > roof * 1.01
    assert "Uc = 29" in page._build_report_html()


# --- propuesta comercial ------------------------------------------------------


def _priced_page(state, project, inverter, monkeypatch):
    page = _prepared_page(state, project, inverter, monkeypatch, battery=False)
    page.consumption_spin.setValue(6000)
    page._run_sizing()
    QTest.qWait(200)
    page._run_simulation()
    page.tariff_spin.setValue(180)
    page._run_economics()
    return page


def test_proposal_shows_the_sale_price_and_payback_with_that_price(
    qapp, state, rosario_project, ui_test_inverter, monkeypatch
):
    page = _priced_page(state, rosario_project.model_copy(update={"client_name": "Familia Pérez"}),
                        ui_test_inverter, monkeypatch)
    cost = state.design.capex.total
    page.margin_spin.setValue(30)
    fx = page.exchange_rate_spin.value()
    price = cost * 1.30
    assert f"US$ {num(price / fx)}" in page.proposal_price_label.text()

    html = page._build_proposal_html()
    assert "Propuesta de instalación solar" in html and "Familia Pérez" in html
    assert f"US$ {num(price / fx)}" in html
    # El cliente no ve el desglose de costos internos.
    assert "BOS" not in html and "Mano de obra:" not in html
    for section in ("Tu ahorro", "Equipos y garantías", "Impacto ambiental", "Condiciones comerciales"):
        assert section in html
    # Con margen, el recupero del cliente es más largo que el del costo.
    # Sin margen y al contado, la economía del cliente es la misma del paso Economía.
    client = page._evaluate_for_client(state.design.capex)
    assert client.simple_payback_years == pytest.approx(state.design.economic_result.simple_payback_years)
    assert "clima estimado" in html  # el clima de prueba es la estimación sin PVGIS


def test_proposal_needs_up_to_date_economics(qapp, state, rosario_project, ui_test_inverter, monkeypatch):
    page = _priced_page(state, rosario_project, ui_test_inverter, monkeypatch)
    page.tariff_spin.setValue(250)  # economía desactualizada
    assert page._build_proposal_html() is None


def test_company_data_is_saved_and_used_in_reports(qapp, state, rosario_project, ui_test_inverter, monkeypatch, tmp_path):
    from engine.reports.company import CompanyProfile
    from ui.dialogs.company_dialog import CompanyDialog

    dialog = CompanyDialog(state.load_company())
    assert dialog.name_edit.text() == "Ingroma Solar"
    dialog.phone_edit.setText("341 555-0101")
    dialog.tax_id_edit.setText("30-12345678-9")
    logo = tmp_path / "logo.png"
    logo.write_bytes(b"\x89PNG\r\n\x1a\nfake")
    assert dialog.set_logo_file(logo)
    dialog._on_accept()
    state.save_company(dialog.company)

    loaded = CompanyProfile.load(state.company_path)
    assert loaded.phone == "341 555-0101" and loaded.logo_data_uri.startswith("data:image/png;base64,")

    page = _priced_page(state, rosario_project, ui_test_inverter, monkeypatch)
    html = page._build_proposal_html()
    assert "341 555-0101" in html and "CUIT 30-12345678-9" in html
    assert "generado por el sol" in html
    # En un aislado vale lo que el sistema cubre hora a hora, no la producción contra el consumo del año.
    rosario_project.installation_type = InstallationType.OFF_GRID
    covered = num(state.design.energy_balance.self_sufficiency_ratio * 100)
    assert f'{covered} %</div><div class="l">de tu consumo anual, abastecido por el sistema' in page._build_proposal_html()
    rosario_project.installation_type = InstallationType.RESIDENTIAL
    assert "341 555-0101" in page._build_report_html()


def test_proposal_terms_are_saved_with_the_project(qapp, state, rosario_project):
    state.repository.save_project(rosario_project)
    state.select_project(rosario_project)
    page = DesignPage(state)
    page.load_project()
    page.margin_spin.setValue(35)
    page.payment_terms_edit.setText("Contado con 10 % de descuento")
    page.includes_text.setPlainText("Paneles\nInversor")
    page.flush_design_inputs()

    state.select_project(state.repository.get_project(rosario_project.id).project)
    reopened = DesignPage(state)
    reopened.load_project()
    assert reopened.margin_spin.value() == pytest.approx(35)
    assert reopened.payment_terms_edit.text() == "Contado con 10 % de descuento"
    assert reopened._proposal_terms().includes == ["Paneles", "Inversor"]


def test_preliminary_and_detailed_sizing_share_the_coverage_target(qapp, state):
    page = DesignPage(state)
    page.prelim_coverage_spin.setValue(0.95)
    assert page.coverage_spin.value() == pytest.approx(0.95)
    page.coverage_spin.setValue(0.6)
    assert page.prelim_coverage_spin.value() == pytest.approx(0.6)


def test_stepper_steps_are_clickable(qapp, state):
    page = DesignPage(state)
    stepper = page.stepper
    item = stepper._dots[4].parentWidget()
    QTest.mouseClick(item, Qt.LeftButton)
    assert stepper.current_index() == 4
    QTest.mouseClick(stepper._dots[1].parentWidget(), Qt.LeftButton)
    assert stepper.current_index() == 1


def test_results_log_is_folded_but_shows_the_last_message(qapp, state):
    page = DesignPage(state)
    page.show()
    assert not page.results_text.isVisible()
    page._append_result("--- Título ---\nAviso importante")
    assert page.last_result_label.text() == "Aviso importante"
    page.results_toggle.setChecked(True)
    assert page.results_text.isVisible()
    page.close()


# --- cables y protecciones ------------------------------------------------------


def test_cables_and_protections_follow_the_sizing_and_feed_compliance_and_report(
    qapp, state, rosario_project, ui_test_inverter, monkeypatch
):
    page = _prepared_page(state, rosario_project, ui_test_inverter, monkeypatch, battery=False)
    page.consumption_spin.setValue(6000)
    page._run_sizing()
    QTest.qWait(200)

    electrical = state.design.electrical
    assert electrical is not None
    assert page.cables_table.rowCount() == 3  # DC, AC y PE
    assert page.protections_table.rowCount() >= 4
    assert "Protección AC" in page.unifilar_chart.svg()

    # En vivo: un tendido DC muy largo engrosa el cable.
    section = electrical.groups[0].dc_cable.section_mm2
    page.dc_length_spin.setValue(180)
    assert state.design.electrical.groups[0].dc_cable.section_mm2 > section
    assert state.design.electrical.groups[0].dc_cable.governed_by == "caída de tensión"

    page._run_compliance()
    codes = {issue.code for issue in state.design.compliance_issues}
    assert "ar_protections_not_specified" not in codes
    assert "ar_missing_disconnect_switch" not in codes
    items = [page.compliance_list.item(i).text() for i in range(page.compliance_list.count())]
    assert not any(text.startswith("Referencia:") for text in items)
    assert not any("ar_" in text or "WARNING" in text for text in items)  # sin códigos internos

    html = page._build_report_html()
    assert "Cables y protecciones" in html and "Seccionador DC bajo carga" in html
    assert "180 m" in html


def test_wiring_inputs_are_saved_and_electrical_clears_on_project_change(qapp, state, rosario_project, ui_test_inverter, monkeypatch):
    page = _prepared_page(state, rosario_project, ui_test_inverter, monkeypatch, battery=False)
    page._run_sizing()
    QTest.qWait(200)
    page.ac_length_spin.setValue(42)
    page.flush_design_inputs()
    assert state.repository.get_project(rosario_project.id).project.design_inputs["ac_length_spin"] == 42

    page.load_project()
    assert state.design.electrical is None and not page.cables_table.isVisibleTo(page)
    assert page.ac_length_spin.value() == pytest.approx(42)


# --- escenarios -------------------------------------------------------------------


def test_scenarios_are_compared_and_reloaded_with_a_full_recalculation(
    qapp, state, rosario_project, ui_test_inverter, monkeypatch
):
    page = _prepared_page(state, rosario_project, ui_test_inverter, monkeypatch, battery=False)
    page.consumption_spin.setValue(6000)
    page.coverage_spin.setValue(0.6)
    page._recalculate_all()
    QTest.qWait(200)
    assert state.design.economic_result is not None  # dimensionamiento, simulación y economía seguidos
    page.scenario_name_input.setText("Chico")
    page._save_version()

    page.coverage_spin.setValue(1.0)
    page._save_version()  # cambios sin recalcular: no guarda cifras viejas
    assert len(state.repository.list_versions(rosario_project.id)) == 1

    page._recalculate_all()
    QTest.qWait(200)
    page.scenario_name_input.setText("Grande")
    page._save_version()

    versions = state.repository.list_versions(rosario_project.id)
    assert [v.label for v in versions] == ["Chico", "Grande"]
    assert versions[0].design_snapshot["inputs"]["coverage_spin"] == pytest.approx(0.6)
    table = page.scenarios_table
    assert [table.horizontalHeaderItem(c).text() for c in range(table.columnCount())] == ["Concepto", "Chico", "Grande"]
    labels = [table.item(r, 0).text() for r in range(table.rowCount())]
    production_row = labels.index("Producción año 1")
    assert table.item(production_row, 2).font().bold()       # el grande produce más
    assert not table.item(production_row, 1).font().bold()
    assert "Inversión (costo)" in labels and "Recupero simple" in labels

    # Cargar «Chico» vuelve a poner sus datos y recalcula todo.
    big_kwp = state.design.sizing_result.array_kwp
    page.scenario_selector.setCurrentIndex(page.scenario_selector.findText("Chico"))
    page._load_selected_scenario()
    QTest.qWait(200)
    assert page.coverage_spin.value() == pytest.approx(0.6)
    assert state.design.sizing_result.array_kwp < big_kwp
    assert state.design.economic_result is not None

    page._delete_selected_scenario()
    assert [v.label for v in state.repository.list_versions(rosario_project.id)] == ["Grande"]
    assert page.scenario_selector.count() == 1


# --- sombras ------------------------------------------------------------------------


def test_obstacles_reduce_production_show_on_the_sun_path_and_are_saved(
    qapp, state, rosario_project, ui_test_inverter, monkeypatch
):
    page = _prepared_page(state, rosario_project, ui_test_inverter, monkeypatch, battery=False)
    page.consumption_spin.setValue(6000)
    page._recalculate_all()
    QTest.qWait(200)
    clear = state.design.simulation_summary.total_ac_energy_kwh
    assert page.sun_path_chart.svg().startswith("<svg") and "Obstáculos" not in page.sun_path_chart.svg()

    page.obstacle_editor.add_row({"name": "Edificio vecino", "azimuth_deg": 10, "height_m": 9,
                                  "distance_m": 10, "width_m": 20, "affected_pct": 100})
    assert "Edificio vecino" in page.sun_path_chart.svg()           # el diagrama se actualiza al cargar
    assert page._banners["simulation"].state == "stale"              # y la simulación queda desactualizada

    page._recalculate_all()
    QTest.qWait(200)
    shaded = state.design.simulation_summary.total_ac_energy_kwh
    assert shaded < clear * 0.95
    assert page._shading_loss == pytest.approx(1 - shaded / clear, rel=0.05)
    rows = [page.loss_table.item(r, 0).text() for r in range(page.loss_table.rowCount())]
    assert "Sombras de obstáculos cercanos" in rows
    assert "restan" in page.shading_label.text()
    html = page._build_report_html()
    assert "Recorrido del sol y obstáculos cercanos" in html and "Sombras de obstáculos cercanos" in html

    # Una fila inválida se ignora (y se marca), no rompe el cálculo.
    page.obstacle_editor.add_row({"name": "Mal cargado", "height_m": 0})
    assert len(page.obstacle_editor.obstacles()) == 1

    page.flush_design_inputs()
    saved = state.repository.get_project(rosario_project.id).project
    assert saved.design_inputs["obstacles"][0]["name"] == "Edificio vecino"
    state.select_project(saved)
    reopened = DesignPage(state)
    reopened.load_project()
    assert [o.name for o in reopened.obstacle_editor.obstacles()] == ["Edificio vecino"]
    assert "Edificio vecino" in reopened.sun_path_chart.svg()


def test_installation_drawings_redraw_live_and_reach_report_and_proposal(
    qapp, state, rosario_project, ui_test_inverter, monkeypatch
):
    page = _prepared_page(state, rosario_project, ui_test_inverter, monkeypatch, battery=False)
    page.consumption_spin.setValue(6000)
    page._recalculate_all()
    QTest.qWait(200)
    # Residencial: por defecto sobre el techo.
    assert page.drawing_mount_combo.currentData() == "flush"
    assert "sobre el techo" in page.view3d_chart.svg()
    assert "Seccionador DC" in page.unifilar_chart.svg() and "mm²" in page.unifilar_chart.svg()

    page.drawing_mount_combo.setCurrentIndex(page.drawing_mount_combo.findData("racks"))
    page.panels_per_row_spin.setValue(4)
    assert "en filas inclinadas" in page.view3d_chart.svg()
    assert "pasillo" in page.layout_chart.svg()
    assert page._banners["sizing"].state == "fresh"  # el dibujo no desactualiza el cálculo

    html = page._build_report_html()
    assert "Vista de la instalación" in html and "Plano del arreglo" in html
    proposal = page._build_proposal_html()
    assert "Así va a quedar" in proposal and "Vista 3D de la instalación" in proposal


def test_3d_view_rotates_and_moves_the_sun(qapp, state, rosario_project, ui_test_inverter, monkeypatch):
    page = _prepared_page(state, rosario_project, ui_test_inverter, monkeypatch, battery=False)
    page._recalculate_all()
    QTest.qWait(200)
    page.drawing_mount_combo.setCurrentIndex(page.drawing_mount_combo.findData("racks"))
    winter = page.view3d_chart.svg()
    page.sun_moment_combo.setCurrentIndex(page.sun_moment_combo.findData("summer_noon"))
    summer = page.view3d_chart.svg()
    assert "21 de diciembre al mediodía" in summer and summer != winter
    page.view_yaw_slider.setValue(-40)
    assert page.view3d_chart.svg() != summer
    az, el, _ = page._sun_for_drawing()
    assert 75 < el < 82  # Rosario, solsticio de verano al mediodía: ~80°


def test_design_page_sizes_residential_by_target_kwp_and_shows_steps(
    qapp, state, rosario_project, ui_test_inverter, monkeypatch
):
    page = _prepared_page(state, rosario_project, ui_test_inverter, monkeypatch, battery=False)
    assert not page.sizing_criterion_combo.isHidden()
    page.target_kwp_spin.setValue(3.0)
    assert page.sizing_criterion_combo.currentData() == "kwp"
    assert not page.sizing_coverage_spin.isEnabled()
    page.sky_model_combo.setCurrentIndex(page.sky_model_combo.findData("perez"))
    page._recalculate_all()
    QTest.qWait(200)
    sizing = state.design.sizing_result
    assert sizing.sizing_criterion == "kwp"
    assert sizing.array_kwp == pytest.approx(3.0, abs=1.0)
    assert page.calc_steps_table.rowCount() > 10
    assert not page.calc_steps_table.isHidden()
    methods = [page.methods_table.item(r, 1).text() for r in range(page.methods_table.rowCount())]
    assert any("Perez" in m for m in methods)
    html = page._build_report_html()
    assert "Bases y procedimiento de cálculo" in html and "Perez" in html


def test_multi_inverter_installation_is_drawn_whole(qapp, state, rosario_project, ui_test_inverter, monkeypatch):
    project = rosario_project.model_copy(update={"installation_type": InstallationType.COMMERCIAL_INDUSTRIAL})
    page = _prepared_page(state, project, ui_test_inverter, monkeypatch, battery=False)
    page.target_kwp_spin.setValue(25)
    page._recalculate_all()
    QTest.qWait(200)
    sizing = state.design.sizing_result
    assert sizing.n_inverters > 1
    assert f"{sizing.n_inverters} inversores" in page.view3d_chart.svg()
    assert f"Inversor {sizing.n_inverters}" in page.layout_chart.svg() or f">{sizing.n_inverters}<" in page.layout_chart.svg()
    assert "Tablero general" in page.unifilar_chart.svg()
    assert "Seccionador DC" in page.unifilar_chart.svg()


def test_catalog_recommendations_filter_the_pickers(qapp, state, rosario_project):
    state.repository.save_project(rosario_project)
    state.select_project(rosario_project)
    page = DesignPage(state)
    page.load_project()
    page.rec_target_kwp_spin.setValue(2.75)
    page.rec_grid_combo.setCurrentIndex(page.rec_grid_combo.findData("single"))
    page._apply_recommendations()
    assert page.inverter_picker.recommending() and page.panel_picker.recommending()
    assert 0 < page.inverter_picker.match_count() < len(page.inverter_picker._table)
    assert 0 < page.panel_picker.match_count() < len(page.panel_picker._table)
    assert "Recomendado" in page.inverter_picker.recommend_label.text()
    assert "DC/AC" in page.inverter_picker.recommend_label.text()
    assert "Recomendado" in page.panel_picker.recommend_label.text()
    assert "Relación DC/AC" in page.rec_inverter_criteria_label.text()
    # Destildar vuelve a la lista completa.
    page.panel_picker.recommend_check.setChecked(False)
    page.panel_picker.apply_filters()
    assert page.panel_picker.match_count() == len(page.panel_picker._table)


def test_detector_de_factura_precarga_el_formulario_sin_agregarla(qapp, state, monkeypatch):
    import datetime as dt

    from PySide6.QtWidgets import QMessageBox

    from engine.consumption.bill_extract import detect_bill_data
    from ui.widgets.consumption_editor import ConsumptionEditor

    monkeypatch.setattr(QMessageBox, "information", lambda *a, **k: None)
    monkeypatch.setattr(QMessageBox, "warning", lambda *a, **k: None)
    editor = ConsumptionEditor(state.catalog.appliances)
    editor.fill_form_from_detected(
        detect_bill_data("Período de consumo: 01/09/2025 al 31/10/2025\nConsumo total 620 kWh\nTotal a pagar $ 98.500,45")
    )
    assert editor.bill_kwh_spin.value() == 620 and editor.bill_amount_spin.value() == 98500.45
    assert editor.bill_end_edit.date().toPython() == dt.date(2025, 10, 31)
    assert editor.bills() == []  # se confirma con «Agregar factura»


def test_asistente_rapido_arma_tres_propuestas_desde_la_factura(qapp, state, representative_year_weather):
    from engine.climate.weather import WeatherSeries
    from engine.quick import find_city
    from ui.pages.quick_page import QuickPage

    page = QuickPage(state)
    page.city_combo.setCurrentText("Rosario, Santa Fe")
    city_site = find_city("Rosario").to_site()
    state.remember_weather(WeatherSeries(data=representative_year_weather.data, source="synthetic", site=city_site))

    page.calculate()  # sin datos: pide la factura y no calcula
    assert "kWh" in page.status_label.text() and page.quote() is None

    page.bill_kwh_spin.setValue(600)
    page.bill_period_combo.setCurrentText("Bimestral")
    page.bill_amount_spin.setValue(60000)
    assert page.price_spin.value() == pytest.approx(100)
    assert "kWh" in page.annual_label.text()

    page.roof_spin.setValue(0)
    page.calculate()
    quote = page.quote()
    assert quote is not None and [o.recommended for o in quote.offers] == [False, True, False]
    assert page.results.isVisibleTo(page) and page.cards_row.count() == 3
    assert "paneles" in page.summary_label.text()

    page.roof_spin.setValue(20)
    page.calculate()
    assert all(o.n_panels <= 5 for o in page.quote().offers)


def test_asistente_rapido_boton_siguiente_guia_paso_a_paso(qapp, state, representative_year_weather):
    from engine.climate.weather import WeatherSeries
    from engine.quick import find_city
    from ui.pages.quick_page import QuickPage

    page = QuickPage(state)
    state.remember_weather(
        WeatherSeries(data=representative_year_weather.data, source="synthetic", site=find_city("Rosario").to_site())
    )
    page.city_combo.setCurrentText("texto que no es una ciudad")
    assert "ciudad" in page.next_button.text()
    page.city_combo.setCurrentText("Rosario, Santa Fe")
    assert "factura" in page.next_button.text()
    page.go_next()  # sin factura: no calcula
    assert page.quote() is None
    page.bill_kwh_spin.setValue(400)
    page.bill_amount_spin.setValue(40000)
    assert "propuesta" in page.next_button.text()
    page.go_next()
    assert page.quote() is not None
    assert page.next_button.isHidden()
    page.bill_kwh_spin.setValue(500)
    assert not page.next_button.isHidden() and "Actualizar" in page.next_button.text()


def _factura_pdf(path, desde: str, hasta: str, kwh: int, importe: str, extra: str = ""):
    import pymupdf

    doc = pymupdf.open()
    doc.new_page().insert_text(
        (50, 80),
        f"EDENOR S.A.\nPeriodo de consumo: {desde} al {hasta}\nConsumo total {kwh} kWh\nTotal a pagar $ {importe}\n{extra}",
        fontsize=10,
    )
    doc.save(str(path))
    return str(path)


def test_asistente_rapido_lee_un_pdf_de_factura(qapp, state, tmp_path):
    pytest.importorskip("pymupdf")
    from ui.pages.quick_page import QuickPage

    page = QuickPage(state)
    path = _factura_pdf(tmp_path / "f.pdf", "01/09/2025", "31/10/2025", 620, "98.500,45")
    assert page.add_pdfs([path]) == 1
    assert page.bills_table.rowCount() == 1 and page.bills_table.isVisibleTo(page)
    assert "Leída" in page.bills_table.item(0, 4).text()
    assert page.price_spin.value() == pytest.approx(98500.45 / 620, abs=0.05)
    assert not page.bill_kwh_spin.isVisibleTo(page)  # con facturas cargadas, el formulario manual no se usa


def test_asistente_rapido_permite_corregir_lo_leido_en_la_tabla(qapp, state, tmp_path):
    pytest.importorskip("pymupdf")
    from ui.pages.quick_page import QuickPage

    page = QuickPage(state)
    page.add_pdfs([_factura_pdf(tmp_path / "f.pdf", "01/09/2025", "31/10/2025", 620, "98.500,45")])
    table = page.bills_table
    assert "kWh" in table.item(0, 2).toolTip() or "Doble clic" in table.item(0, 2).toolTip()

    table.item(0, 2).setText("700")  # kWh corregido
    assert page._pdf_bills[0][1].kwh == 700 and "Corregida" in table.item(0, 4).text()
    assert page.price_spin.value() == pytest.approx(98500.45 / 700, abs=0.05)

    table.item(0, 1).setText("01/10/2025 - 30/11/2025")
    assert page._pdf_bills[0][1].period_start.isoformat() == "2025-10-01"

    table.item(0, 2).setText("no es un número")  # inválido: vuelve al valor anterior
    assert page._pdf_bills[0][1].kwh == 700 and table.item(0, 2).text() == "700"
    assert "No se pudo" in page.status_label.text()


def test_asistente_rapido_guarda_las_facturas_cargadas_en_el_proyecto(
    qapp, state, tmp_path, representative_year_weather
):
    pytest.importorskip("pymupdf")
    from engine.climate.weather import WeatherSeries
    from engine.quick import find_city
    from ui.pages.quick_page import QuickPage

    page = QuickPage(state)
    page.city_combo.setCurrentText("Rosario, Santa Fe")
    state.remember_weather(
        WeatherSeries(data=representative_year_weather.data, source="synthetic", site=find_city("Rosario").to_site())
    )
    page.add_pdfs([_factura_pdf(tmp_path / "f.pdf", "01/09/2025", "31/10/2025", 620, "98.500,45")])
    page.bills_table.item(0, 2).setText("700")
    page.calculate()
    project, _client = page.save_as_project()
    assert [(b.kwh, b.period_start.isoformat()) for b in project.consumption_bills] == [(700, "2025-09-01")]
    assert state.repository.get_project(project.id).project.consumption_bills[0].kwh == 700


def test_asistente_rapido_retoma_un_proyecto_guardado(qapp, state, tmp_path, representative_year_weather):
    pytest.importorskip("pymupdf")
    from engine.climate.weather import WeatherSeries
    from engine.quick import find_city
    from ui.pages.quick_page import QuickPage

    state.remember_weather(
        WeatherSeries(data=representative_year_weather.data, source="synthetic", site=find_city("Rosario").to_site())
    )
    first = QuickPage(state)
    first.city_combo.setCurrentText("Rosario, Santa Fe")
    first.client_edit.setText("Ana Pérez")
    first.add_pdfs([_factura_pdf(tmp_path / "f.pdf", "01/09/2025", "31/10/2025", 620, "98.500,45")])
    first.roof_spin.setValue(40)
    first.cost_spin.setValue(1.1)
    first.calculate()
    first._choose(0)
    project, client_id = first.save_as_project()

    other = QuickPage(state)  # otra sesión: parte de cero
    assert QuickPage.can_resume(project)
    assert other.load_project(project, client_id)
    assert other.city_combo.currentText() == "Rosario, Santa Fe" and other.client_edit.text() == "Ana Pérez"
    assert other.roof_spin.value() == 40 and other.cost_spin.value() == pytest.approx(1.1)
    assert len(other._pdf_bills) == 1 and other._pdf_bills[0][1].kwh == 620
    assert other.quote() is not None and other._chosen == 0
    assert other.open_design_button.isVisibleTo(other)

    other.roof_spin.setValue(20)
    other.calculate()
    again, _ = other.save_as_project()
    assert again.id == project.id  # actualiza el mismo proyecto, no crea otro


def test_asistente_rapido_lista_propuestas_anteriores_y_las_retoma(
    qapp, state, tmp_path, representative_year_weather, rosario_project
):
    pytest.importorskip("pymupdf")
    from engine.climate.weather import WeatherSeries
    from engine.quick import find_city
    from ui.pages.quick_page import QuickPage

    state.remember_weather(
        WeatherSeries(data=representative_year_weather.data, source="synthetic", site=find_city("Rosario").to_site())
    )
    state.repository.save_project(rosario_project, None)  # del modo experto: no aparece
    page = QuickPage(state)
    page.refresh_recent()
    assert not page.recent_box.isVisibleTo(page) and page.recent_combo.count() == 0

    page.city_combo.setCurrentText("Rosario, Santa Fe")
    page.client_edit.setText("Ana Pérez")
    page.bill_kwh_spin.setValue(450)
    page.bill_amount_spin.setValue(45000)
    page.calculate()
    project, _ = page.save_as_project()
    assert page.recent_combo.count() == 1 and "Ana Pérez" in page.recent_combo.itemText(0)

    other = QuickPage(state)
    other.refresh_recent()
    other._resume_recent()
    assert other.client_edit.text() == "Ana Pérez" and other.bill_kwh_spin.value() == 450
    assert other.quote() is not None

    state.repository.delete_project(project.id)
    other._resume_recent()
    assert "ya no existe" in other.status_label.text() and other.recent_combo.count() == 0


def test_asistente_rapido_mensajes_de_exito_en_verde_y_avisos_en_naranja(qapp, state, tmp_path):
    pytest.importorskip("pymupdf")
    from ui.pages.quick_page import QuickPage

    page = QuickPage(state)
    page.add_pdfs([_factura_pdf(tmp_path / "f.pdf", "01/09/2025", "31/10/2025", 620, "98.500,45")])
    assert "#2c7a4b" in page.status_label.styleSheet()
    page.add_pdfs([str(tmp_path / "no_existe.pdf")])
    assert "#b45309" in page.status_label.styleSheet()


def test_asistente_rapido_copia_un_resumen_para_compartir(qapp, state, representative_year_weather):
    from PySide6.QtGui import QGuiApplication

    from engine.climate.weather import WeatherSeries
    from engine.quick import find_city
    from ui.pages.quick_page import QuickPage

    state.remember_weather(
        WeatherSeries(data=representative_year_weather.data, source="synthetic", site=find_city("Rosario").to_site())
    )
    page = QuickPage(state)
    page.copy_summary()  # sin propuesta: avisa y no copia
    assert page.summary_text() is None and "calculá" in page.status_label.text()
    page.city_combo.setCurrentText("Rosario, Santa Fe")
    page.client_edit.setText("Ana Pérez")
    page.bill_kwh_spin.setValue(450)
    page.bill_amount_spin.setValue(45000)
    page.calculate()
    page.copy_summary()
    text = QGuiApplication.clipboard().text()
    assert "Ana Pérez" in text and "Rosario" in text and "paneles" in text and "por mes" in text
    assert "#2c7a4b" in page.status_label.styleSheet()


@pytest.mark.parametrize(
    ("escrito", "esperado"),
    [
        ("341 5551234", "5493415551234"),
        ("0341-555-1234", "5493415551234"),
        ("+54 9 341 555 1234", "5493415551234"),
        ("011 4555-1234", "5491145551234"),
        ("15 5551234", ""),
        ("123", ""),
        ("", ""),
    ],
)
def test_asistente_rapido_normaliza_el_telefono_para_whatsapp(escrito, esperado):
    from ui.pages.quick_page import QuickPage

    assert QuickPage.normalize_phone(escrito) == esperado


def test_asistente_rapido_envia_el_resumen_por_whatsapp(qapp, state, representative_year_weather, monkeypatch):
    from PySide6.QtGui import QDesktopServices

    from engine.climate.weather import WeatherSeries
    from engine.quick import find_city
    from ui.pages.quick_page import QuickPage

    state.remember_weather(
        WeatherSeries(data=representative_year_weather.data, source="synthetic", site=find_city("Rosario").to_site())
    )
    opened = []
    monkeypatch.setattr(QDesktopServices, "openUrl", lambda url: opened.append(url.toString()) or True)
    page = QuickPage(state)
    page.send_whatsapp()  # sin propuesta
    assert not opened and "calculá" in page.status_label.text()

    page.city_combo.setCurrentText("Rosario, Santa Fe")
    page.bill_kwh_spin.setValue(450)
    page.bill_amount_spin.setValue(45000)
    page.calculate()
    page.phone_edit.setText("12")
    page.send_whatsapp()  # teléfono inválido: no abre nada
    assert not opened and "teléfono" in page.status_label.text()

    page.phone_edit.setText("341 5551234")
    page.send_whatsapp()
    assert opened[0].startswith("https://wa.me/5493415551234?text=") and "paneles" in opened[0].replace("%20", " ").replace("+", " ")
    page.phone_edit.clear()
    page.send_whatsapp()
    assert opened[1].startswith("https://wa.me/?text=")


def test_asistente_rapido_recuerda_los_supuestos_propios(qapp, state):
    from ui.pages.quick_page import QuickPage

    page = QuickPage(state)
    assert page.cost_spin.value() == pytest.approx(0.9) and not state.quick_defaults_path.exists()
    page.cost_spin.setValue(1.2)
    page.usd_spin.setValue(1500)
    assert state.load_quick_defaults()["cost_spin"] == pytest.approx(1.2)

    otra_sesion = QuickPage(state)
    assert otra_sesion.cost_spin.value() == pytest.approx(1.2) and otra_sesion.usd_spin.value() == 1500
    assert otra_sesion._assumptions().cost_per_wp_usd == pytest.approx(1.2)

    otra_sesion.reset_assumptions()
    assert otra_sesion.cost_spin.value() == pytest.approx(0.9) and not state.quick_defaults_path.exists()
    assert QuickPage(state).cost_spin.value() == pytest.approx(0.9)


def test_asistente_rapido_avisa_si_el_dolar_guardado_esta_viejo(qapp, state):
    import json
    import time

    from ui.pages.quick_page import QuickPage

    page = QuickPage(state)
    assert not page.usd_is_stale() and not page.usd_notice.isVisibleTo(page)
    page.usd_spin.setValue(1600)  # lo toca hoy: no hay aviso
    assert not page.usd_is_stale()

    hace_45_dias = time.time() - 45 * 86400
    state.quick_defaults_path.write_text(
        json.dumps({"usd_spin": 1600, "usd_updated": hace_45_dias}), encoding="utf-8"
    )
    vieja = QuickPage(state)
    assert vieja.usd_is_stale() and vieja.usd_notice.isVisibleTo(vieja)
    assert "45 días" in vieja.usd_notice_label.text()

    vieja._confirm_usd()  # «Sigue igual»
    assert not vieja.usd_is_stale() and not vieja.usd_notice.isVisibleTo(vieja)
    assert not QuickPage(state).usd_is_stale()

    # el dólar de fábrica no genera aviso (no hay fecha que comparar)
    state.quick_defaults_path.write_text(json.dumps({"cost_spin": 1.1}), encoding="utf-8")
    assert not QuickPage(state).usd_is_stale()


def test_asistente_rapido_ignora_un_archivo_de_supuestos_dañado(qapp, state):
    from ui.pages.quick_page import QuickPage

    state.quick_defaults_path.parent.mkdir(parents=True, exist_ok=True)
    state.quick_defaults_path.write_text("{no es json", encoding="utf-8")
    assert state.load_quick_defaults() == {}
    assert QuickPage(state).cost_spin.value() == pytest.approx(0.9)


def test_proyecto_del_modo_experto_no_se_retoma_en_el_asistente(qapp, state, rosario_project):
    from ui.pages.quick_page import QuickPage

    page = QuickPage(state)
    assert not QuickPage.can_resume(rosario_project)
    assert page.load_project(rosario_project, None) is False


def test_asistente_rapido_suma_varias_facturas_y_usa_el_año_completo(
    qapp, state, tmp_path, representative_year_weather
):
    pytest.importorskip("pymupdf")
    from PySide6.QtCore import QMimeData, QPointF, Qt, QUrl
    from PySide6.QtGui import QDropEvent

    from engine.climate.weather import WeatherSeries
    from engine.quick import find_city
    from ui.pages.quick_page import QuickPage

    page = QuickPage(state)
    page.city_combo.setCurrentText("Rosario, Santa Fe")
    state.remember_weather(
        WeatherSeries(data=representative_year_weather.data, source="synthetic", site=find_city("Rosario").to_site())
    )
    periodos = [("01/01/2025", "28/02/2025"), ("01/03/2025", "30/04/2025"), ("01/05/2025", "30/06/2025"),
                ("01/07/2025", "31/08/2025"), ("01/09/2025", "31/10/2025"), ("01/11/2025", "31/12/2025")]
    paths = [_factura_pdf(tmp_path / f"f{i}.pdf", d, h, 600 + i * 10, "90.000,00") for i, (d, h) in enumerate(periodos)]

    # Se arrastran 5 archivos juntos (uno desordenado) y después el sexto.
    mime = QMimeData()
    mime.setUrls([QUrl.fromLocalFile(p) for p in reversed(paths[:5])])
    page.dropEvent(QDropEvent(QPointF(5, 5), Qt.CopyAction, mime, Qt.LeftButton, Qt.NoModifier))
    assert page.bills_table.rowCount() == 5 and page.bills_table.item(0, 1).text().startswith("01/01/2025")
    assert "8 de 12" not in page.annual_label.text() and "10 de 12" in page.annual_label.text()

    assert page.add_pdfs([paths[5], paths[0]]) == 1  # la repetida no entra
    assert "ya hay una factura" in page.status_label.text()
    assert "12 de 12" in page.annual_label.text()

    page.calculate()
    quote = page.quote()
    esperado = sum(600 + i * 10 for i in range(6)) * 365 / 365  # año completo: 6 facturas
    assert quote.annual_consumption_kwh == pytest.approx(esperado, rel=0.01)
    assert not any("de los 12 meses" in w for w in quote.warnings)
    assert quote.seasonal and "mes a mes" in page.notes_label.text()  # año completo: se usa la estacionalidad
    assert page.monthly_chart.isVisibleTo(page) and "Tu consumo" in page.monthly_chart.svg()
    page._choice_group.buttons()[0].click()
    assert page.quote().offers[0].name in page.monthly_chart.svg()  # el gráfico sigue a la opción elegida

    page.bills_table.selectRow(0)
    page.remove_bill_button.click()
    page.calculate()
    assert any("de los 12 meses" in w for w in page.quote().warnings)  # con 5 facturas avisa que extrapoló
    assert page.quote().seasonal  # 10 meses alcanzan para la estacionalidad

    page.bills_table.selectRow(0)
    page.remove_bill_button.click()
    page.calculate()
    assert not page.quote().seasonal and "mes a mes" not in page.notes_label.text()  # 8 meses: consumo parejo
    assert any("se aprovecha cómo varía" in w for w in page.quote().warnings)


def test_asistente_rapido_informa_los_pdf_que_no_pudo_leer(qapp, state, tmp_path):
    pymupdf = pytest.importorskip("pymupdf")
    from ui.pages.quick_page import QuickPage

    vacio = tmp_path / "vacio.pdf"
    doc = pymupdf.open()
    doc.new_page().insert_text((50, 80), "Factura de teléfono", fontsize=10)
    doc.save(str(vacio))
    page = QuickPage(state)
    assert page.add_pdfs([str(vacio), str(tmp_path / "no_existe.pdf")]) == 0
    assert "vacio.pdf" in page.status_label.text() and "no_existe.pdf" in page.status_label.text()
    assert page.bills_table.rowCount() == 0 and page.bill_kwh_spin.isVisibleTo(page)


def _quick_page_with_quote(state, representative_year_weather):
    from engine.climate.weather import WeatherSeries
    from engine.quick import find_city
    from ui.pages.quick_page import QuickPage

    page = QuickPage(state)
    page.city_combo.setCurrentText("Rosario, Santa Fe")
    site = find_city("Rosario").to_site()
    state.remember_weather(WeatherSeries(data=representative_year_weather.data, source="synthetic", site=site))
    page.bill_kwh_spin.setValue(600)
    page.bill_period_combo.setCurrentText("Bimestral")
    page.bill_amount_spin.setValue(60000)
    page.calculate()
    return page


def test_asistente_rapido_guarda_la_opcion_elegida_como_proyecto(qapp, state, representative_year_weather):
    page = _quick_page_with_quote(state, representative_year_weather)
    created, opened = [], []
    page.project_created.connect(lambda p, c: created.append((p, c)))
    page.open_requested.connect(lambda p, c: opened.append((p, c)))

    assert [b.isChecked() for b in page._choice_group.buttons()] == [False, True, False]  # la recomendada viene marcada
    page._choice_group.buttons()[2].click()
    assert page.chosen_offer().name == "Máxima producción"

    page.client_edit.setText("Ana Pérez")
    project, client_id = page.save_as_project()
    offer = page.chosen_offer()
    record = state.repository.get_project(project.id)
    assert record.client_id == client_id and state.repository.get_client(client_id).name == "Ana Pérez"
    assert record.project.design_inputs["rec_target_kwp_spin"] == round(offer.array_kwp, 2)
    assert record.project.annual_consumption_kwh == round(page.quote().annual_consumption_kwh)
    assert created and page.open_design_button.isVisibleTo(page)

    # Guardar de nuevo con otra opción actualiza el mismo proyecto y no duplica ni al cliente.
    page._choice_group.buttons()[0].click()
    again, same_client = page.save_as_project()
    assert again.id == project.id and same_client == client_id
    assert len(state.repository.list_projects()) == 1 and len(state.repository.list_clients()) == 1

    page.open_design_button.click()
    assert opened and opened[0][0].id == project.id


def test_asistente_rapido_ventana_principal_abre_el_proyecto_guardado(qapp, state, representative_year_weather):
    window = MainWindow(state)
    page = window.quick_page
    from engine.climate.weather import WeatherSeries
    from engine.quick import find_city

    state.remember_weather(
        WeatherSeries(data=representative_year_weather.data, source="synthetic", site=find_city("Buenos Aires").to_site())
    )
    page.bill_kwh_spin.setValue(300)
    page.bill_amount_spin.setValue(30000)
    page.calculate()
    page.save_as_project()
    assert len(window.projects_page._records) == 1
    page.open_design_button.click()
    assert window.tabs.currentWidget() is window.design_page
    assert state.current_project is not None and state.current_project.site.name.startswith("Buenos Aires")


def test_asistente_rapido_arma_la_propuesta_html_y_pide_el_pdf(qapp, state, representative_year_weather, tmp_path, monkeypatch):
    page = _quick_page_with_quote(state, representative_year_weather)
    page.client_edit.setText("Ana Pérez")
    html = page.build_proposal_html()
    assert "Ana Pérez" in html and page.chosen_offer().name in html

    sent = {}
    monkeypatch.setattr(page, "export_pdf_to", lambda h, path: sent.update(html=h, path=path) or True)
    monkeypatch.setattr(
        "ui.pages.quick_page.QFileDialog.getSaveFileName", staticmethod(lambda *a, **k: (str(tmp_path / "p.pdf"), ""))
    )
    page.pdf_button.click()
    assert sent["path"] == tmp_path / "p.pdf" and "Propuesta de energía solar" in sent["html"]


def test_asistente_rapido_guia_paso_a_paso(qapp, state, representative_year_weather):
    from ui.widgets.guided import CURRENT, DONE, STALE, TODO

    page = _quick_page_with_quote_inputs_only(state, representative_year_weather)
    assert page.step_bar.states() == [DONE, CURRENT, TODO, TODO]  # ciudad elegida, falta el consumo
    assert "Falta" in page.step_bar.hint_label.text() and "factura" in page.step_bar.hint_label.text()

    page.bill_kwh_spin.setValue(600)
    assert page.step_bar.states() == [DONE, CURRENT, TODO, TODO]  # hay kWh pero falta el precio
    assert "precio" in page.step_bar.hint_label.text()
    page.bill_amount_spin.setValue(60000)
    assert page.step_bar.states() == [DONE, DONE, DONE, CURRENT]
    assert "Todo listo" in page.step_bar.hint_label.text()

    page.calculate()
    assert page.step_bar.states() == [DONE, DONE, DONE, DONE] and "Propuesta lista" in page.step_bar.hint_label.text()

    page.roof_spin.setValue(25)  # cambiar un dato después de calcular marca la propuesta como desactualizada
    assert page.step_bar.states()[3] == STALE and "Cambiaste datos" in page.step_bar.hint_label.text()
    page.calculate()
    assert page.step_bar.states()[3] == DONE

    page.city_combo.setCurrentText("Atlantis")
    assert page.step_bar.states()[0] == CURRENT and "ciudad" in page.step_bar.hint_label.text()
    page.calculate()
    assert "ciudad" in page.status_label.text()


def test_asistente_rapido_explicaciones_y_glosario(qapp, state):
    from ui.pages.quick_page import QuickPage

    page = QuickPage(state)
    help_button = page.price_spin.parentWidget().help_button
    help_label = page.price_spin.parentWidget().help_label
    assert not help_label.isVisibleTo(page)
    help_button.click()
    assert help_label.isVisibleTo(page) and "cargos fijos" in help_label.text()
    help_button.click()
    assert not help_label.isVisibleTo(page)

    assert not page.glossary_label.isVisibleTo(page)
    page.results.setVisible(True)
    page.glossary_button.click()
    assert page.glossary_label.isVisibleTo(page) and "kWp" in page.glossary_label.text()


def _quick_page_with_quote_inputs_only(state, representative_year_weather):
    from engine.climate.weather import WeatherSeries
    from engine.quick import find_city
    from ui.pages.quick_page import QuickPage

    page = QuickPage(state)
    page.city_combo.setCurrentText("Rosario, Santa Fe")
    state.remember_weather(
        WeatherSeries(data=representative_year_weather.data, source="synthetic", site=find_city("Rosario").to_site())
    )
    return page


def test_quick_page_asks_again_if_the_city_changed_while_downloading(qapp, state, representative_year_weather):
    """El clima que llega es el de la ciudad pedida: no se puede usar para la que se eligió después."""
    from engine.climate.weather import WeatherSeries
    from engine.quick import find_city

    page = _quick_page_with_quote_inputs_only(state, representative_year_weather)  # Rosario, ya descargada
    page.bill_kwh_spin.setValue(300)
    page.price_spin.setValue(150)
    salta = find_city("Salta").to_site()
    late = WeatherSeries(data=representative_year_weather.data * 1.3, source="synthetic", site=salta)
    page._on_weather_ready(salta, late, "")
    rosario = page.quote()
    assert rosario is not None and state.cached_weather(salta) is not None  # la de Salta queda guardada, sin usarse
    page.calculate()
    assert page.quote().offers[0].annual_production_kwh == pytest.approx(rosario.offers[0].annual_production_kwh)


def test_asistente_rapido_se_apila_en_ventana_angosta(qapp, state):
    from ui.pages.quick_page import QuickPage

    page = QuickPage(state)
    page.resize(1100, 800)
    page.show()
    qapp.processEvents()
    where_box, bill_box, roof_box = page._boxes
    assert bill_box.x() > where_box.x()  # ancho: dos columnas
    page.resize(560, 800)
    qapp.processEvents()
    assert bill_box.x() == where_box.x() == roof_box.x()  # angosto: una columna
    assert page.cards_row.direction() == page.cards_row.Direction.TopToBottom
    assert not page._scroll.horizontalScrollBar().isVisible()
    page.resize(1100, 800)
    qapp.processEvents()
    assert bill_box.x() > where_box.x()


def test_consumption_tabs_size_to_the_visible_tab(qapp, state):
    from ui.widgets.consumption_editor import ConsumptionEditor

    editor = ConsumptionEditor(state.catalog.appliances)
    tabs = editor.mode_tabs
    tabs.setCurrentIndex(0)
    total_height = tabs.sizeHint().height()
    tabs.setCurrentIndex(1)
    bills_height = tabs.sizeHint().height()
    # «Total anual» tiene un solo campo: no debe heredar el alto de «Facturas».
    assert total_height < 150
    assert bills_height > total_height * 3
