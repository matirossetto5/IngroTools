import json
import zipfile

import pytest

from engine.catalog import Battery, ComponentCatalog
from engine.consumption import ElectricBill
from engine.models import CountryCode, InstallationType, Project, Site
from engine.storage import (
    BackupError,
    Client,
    ProjectRepository,
    ProjectStatus,
    export_backup,
    import_backup,
)


def _project(name="P1"):
    return Project(
        name=name, installation_type=InstallationType.RESIDENTIAL,
        site=Site(name="s", latitude=-32.9, longitude=-60.6, country=CountryCode.ARGENTINA),
        consumption_bills=[ElectricBill(period_start="2025-01-01", period_end="2025-02-28", kwh=500, amount=75000)],
    )


@pytest.fixture
def source(tmp_path):
    repo = ProjectRepository(":memory:")
    client = repo.add_client(Client(name="Cliente"))
    project = _project()
    repo.save_project(project, client.id, ProjectStatus.IN_PROGRESS)
    repo.save_version(project.id, {"n_panels": 10}, label="v1")
    catalog = ComponentCatalog()
    catalog.batteries.add(Battery(name="LFP 5", nominal_capacity_kwh=5, nominal_voltage_v=51.2,
                                  max_charge_power_kw=2, max_discharge_power_kw=2))
    return repo, project, client, catalog


def test_round_trip_preserves_everything(tmp_path, source):
    repo, project, client, catalog = source
    path = tmp_path / "backup.zip"
    summary = export_backup(repo, path, catalog)
    assert (summary.clients, summary.projects, summary.versions) == (1, 1, 1)

    target, target_catalog = ProjectRepository(":memory:"), ComponentCatalog()
    result = import_backup(target, path, target_catalog)
    assert (result.clients, result.projects, result.versions, result.catalog_items) == (1, 1, 1, 1)
    record = target.get_project(project.id)
    assert record.status == ProjectStatus.IN_PROGRESS and record.client_id == client.id
    assert record.project.consumption_bills[0].kwh == 500
    assert target.get_version(project.id, 1).design_snapshot == {"n_panels": 10}
    assert target_catalog.batteries.get("LFP 5").nominal_capacity_kwh == 5


def test_import_merges_without_overwriting_unless_asked(tmp_path, source):
    repo, project, _, catalog = source
    path = tmp_path / "b.zip"
    export_backup(repo, path, catalog)

    renamed = project.model_copy(update={"name": "Editado"})
    repo.save_project(renamed, status=ProjectStatus.APPROVED)
    result = import_backup(repo, path, catalog)
    assert result.projects == 0 and result.skipped >= 1
    assert repo.get_project(project.id).project.name == "Editado"

    import_backup(repo, path, catalog, overwrite=True)
    assert repo.get_project(project.id).project.name == "P1"


def test_overwriting_keeps_what_the_backup_does_not_have(tmp_path, source):
    """«Reemplazar» no puede borrar trabajo posterior al respaldo: ni versiones nuevas de un
    proyecto que sí está, ni el cliente de un proyecto que no está."""
    repo, project, client, catalog = source
    path = tmp_path / "b.zip"
    export_backup(repo, path, catalog)

    repo.save_version(project.id, {"n_panels": 14}, label="posterior")
    later = _project("Posterior")
    repo.save_project(later, client.id)
    repo.save_version(later.id, {"n_panels": 20})

    result = import_backup(repo, path, catalog, overwrite=True)
    assert (result.clients, result.projects, result.versions, result.invalid) == (1, 1, 1, 0)
    assert [v.label for v in repo.list_versions(project.id)] == ["v1", "posterior"]
    assert repo.get_project(later.id).client_id == client.id
    assert len(repo.list_versions(later.id)) == 1


def test_import_rejects_foreign_or_corrupt_files(tmp_path):
    repo = ProjectRepository(":memory:")
    bad = tmp_path / "x.zip"
    bad.write_text("no soy un zip")
    with pytest.raises(BackupError):
        import_backup(repo, bad)
    other = tmp_path / "y.zip"
    with zipfile.ZipFile(other, "w") as z:
        z.writestr("database.json", json.dumps({"format": "otra-cosa"}))
    with pytest.raises(BackupError):
        import_backup(repo, other)
    future = tmp_path / "z.zip"
    with zipfile.ZipFile(future, "w") as z:
        z.writestr("database.json", json.dumps({"format": "ingroma-solar-backup", "version": 99}))
    with pytest.raises(BackupError, match="más nueva"):
        import_backup(repo, future)


def test_invalid_rows_are_counted_not_fatal(tmp_path):
    path = tmp_path / "w.zip"
    data = {"clients": [{"id": "no-uuid", "name": "x"}], "projects": [{"id": "1", "data": "{}", "created_at": "x", "updated_at": "x"}],
            "project_versions": [{"id": "1", "project_id": "inexistente"}]}
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("database.json", json.dumps({"format": "ingroma-solar-backup", "version": 1, "data": data}))
    repo = ProjectRepository(":memory:")
    result = import_backup(repo, path)
    assert result.invalid == 3 and result.projects == 0
    assert repo.list_projects() == []


def test_zip_with_path_traversal_member_is_ignored(tmp_path, source):
    repo, _, _, catalog = source
    path = tmp_path / "t.zip"
    export_backup(repo, path, catalog)
    with zipfile.ZipFile(path, "a") as z:
        z.writestr("catalog/../../evil.csv", "name\nx\n")
        z.writestr("catalog/unknown.csv", "name\nx\n")
    target_catalog = ComponentCatalog()
    result = import_backup(ProjectRepository(":memory:"), path, target_catalog)
    assert result.catalog_items == 1
