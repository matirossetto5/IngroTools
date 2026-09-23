import pytest

from engine.models import CountryCode, InstallationType, Project, Site
from engine.storage import Client, ProjectRepository, ProjectStatus


@pytest.fixture
def repo():
    with ProjectRepository(":memory:") as r:
        yield r


@pytest.fixture
def site() -> Site:
    return Site(
        name="Sitio de prueba", latitude=-32.9468, longitude=-60.6393, country=CountryCode.ARGENTINA
    )


@pytest.fixture
def sample_project(site) -> Project:
    return Project(name="Proyecto de prueba", installation_type=InstallationType.RESIDENTIAL, site=site)


# --- clientes -------------------------------------------------------------


def test_add_and_get_client(repo):
    client = Client(name="Juan Pérez", email="juan@example.com")
    repo.add_client(client)
    fetched = repo.get_client(client.id)
    assert fetched.name == "Juan Pérez"
    assert fetched.email == "juan@example.com"


def test_get_unknown_client_raises(repo):
    from uuid import uuid4

    with pytest.raises(KeyError):
        repo.get_client(uuid4())


def test_list_clients_sorted_by_name(repo):
    repo.add_client(Client(name="Zapata"))
    repo.add_client(Client(name="Alonso"))
    names = [c.name for c in repo.list_clients()]
    assert names == ["Alonso", "Zapata"]


def test_update_client(repo):
    client = Client(name="Juan Pérez")
    repo.add_client(client)
    client.phone = "+54 341 555-0000"
    repo.update_client(client)
    assert repo.get_client(client.id).phone == "+54 341 555-0000"


def test_update_unknown_client_raises(repo):
    with pytest.raises(KeyError):
        repo.update_client(Client(name="Fantasma"))


def test_delete_client(repo):
    client = Client(name="Juan Pérez")
    repo.add_client(client)
    repo.delete_client(client.id)
    with pytest.raises(KeyError):
        repo.get_client(client.id)


# --- proyectos ------------------------------------------------------------


def test_save_and_get_project(repo, sample_project):
    repo.save_project(sample_project)
    record = repo.get_project(sample_project.id)
    assert record.project.name == sample_project.name
    assert record.status == ProjectStatus.DRAFT


def test_save_project_with_client(repo, sample_project):
    client = Client(name="Juan Pérez")
    repo.add_client(client)
    repo.save_project(sample_project, client_id=client.id, status=ProjectStatus.IN_PROGRESS)
    record = repo.get_project(sample_project.id)
    assert record.client_id == client.id
    assert record.status == ProjectStatus.IN_PROGRESS


def test_save_project_upserts_and_keeps_created_at(repo, sample_project):
    first = repo.save_project(sample_project)
    sample_project.notes = "Actualizado"
    second = repo.save_project(sample_project)
    assert second.created_at == first.created_at
    assert repo.get_project(sample_project.id).project.notes == "Actualizado"


def test_get_unknown_project_raises(repo):
    from uuid import uuid4

    with pytest.raises(KeyError):
        repo.get_project(uuid4())


def test_list_projects_filters_by_status(repo, site):
    draft = Project(name="Borrador", installation_type=InstallationType.RESIDENTIAL, site=site)
    approved = Project(name="Aprobado", installation_type=InstallationType.RESIDENTIAL, site=site)
    repo.save_project(draft, status=ProjectStatus.DRAFT)
    repo.save_project(approved, status=ProjectStatus.APPROVED)

    approved_only = repo.list_projects(status=ProjectStatus.APPROVED)
    assert len(approved_only) == 1
    assert approved_only[0].project.name == "Aprobado"


def test_list_projects_filters_by_client(repo, site):
    client_a = Client(name="Cliente A")
    client_b = Client(name="Cliente B")
    repo.add_client(client_a)
    repo.add_client(client_b)
    project_a = Project(name="Proyecto A", installation_type=InstallationType.RESIDENTIAL, site=site)
    project_b = Project(name="Proyecto B", installation_type=InstallationType.RESIDENTIAL, site=site)
    repo.save_project(project_a, client_id=client_a.id)
    repo.save_project(project_b, client_id=client_b.id)

    only_a = repo.list_projects(client_id=client_a.id)
    assert [r.project.name for r in only_a] == ["Proyecto A"]


def test_update_project_status(repo, sample_project):
    repo.save_project(sample_project)
    repo.update_project_status(sample_project.id, ProjectStatus.INSTALLED)
    assert repo.get_project(sample_project.id).status == ProjectStatus.INSTALLED


def test_update_status_of_unknown_project_raises(repo):
    from uuid import uuid4

    with pytest.raises(KeyError):
        repo.update_project_status(uuid4(), ProjectStatus.APPROVED)


def test_delete_project(repo, sample_project):
    repo.save_project(sample_project)
    repo.delete_project(sample_project.id)
    with pytest.raises(KeyError):
        repo.get_project(sample_project.id)


# --- versiones de diseño ----------------------------------------------


def test_save_and_list_versions(repo, sample_project):
    repo.save_project(sample_project)
    repo.save_version(sample_project.id, {"array_kwp": 5.0, "n_panels": 12}, label="Primer dimensionamiento")
    repo.save_version(sample_project.id, {"array_kwp": 6.5, "n_panels": 16}, label="Ajuste de cobertura")

    versions = repo.list_versions(sample_project.id)
    assert [v.version_number for v in versions] == [1, 2]
    assert versions[1].design_snapshot["array_kwp"] == 6.5


def test_save_version_for_unknown_project_raises(repo):
    from uuid import uuid4

    with pytest.raises(KeyError):
        repo.save_version(uuid4(), {"array_kwp": 5.0})


def test_get_version(repo, sample_project):
    repo.save_project(sample_project)
    repo.save_version(sample_project.id, {"array_kwp": 5.0})
    version = repo.get_version(sample_project.id, 1)
    assert version.design_snapshot["array_kwp"] == 5.0


def test_get_unknown_version_raises(repo, sample_project):
    repo.save_project(sample_project)
    with pytest.raises(KeyError):
        repo.get_version(sample_project.id, 99)


def test_compare_versions_reports_changes(repo, sample_project):
    repo.save_project(sample_project)
    repo.save_version(sample_project.id, {"array_kwp": 5.0, "n_panels": 12, "tilt_deg": 30})
    repo.save_version(sample_project.id, {"array_kwp": 6.5, "n_panels": 12, "inverter": "X"})

    diff = repo.compare_versions(sample_project.id, 1, 2)
    assert diff.changed == {"array_kwp": (5.0, 6.5)}
    assert diff.removed == {"tilt_deg": 30}
    assert diff.added == {"inverter": "X"}
    assert diff.has_changes


def test_compare_identical_versions_has_no_changes(repo, sample_project):
    repo.save_project(sample_project)
    repo.save_version(sample_project.id, {"array_kwp": 5.0})
    repo.save_version(sample_project.id, {"array_kwp": 5.0})

    diff = repo.compare_versions(sample_project.id, 1, 2)
    assert not diff.has_changes


# --- persistencia real en archivo -------------------------------------


def test_data_survives_reconnect(tmp_path, sample_project):
    db_path = tmp_path / "ingroma.db"
    with ProjectRepository(db_path) as repo:
        repo.save_project(sample_project)
        repo.save_version(sample_project.id, {"array_kwp": 5.0})

    with ProjectRepository(db_path) as reopened:
        record = reopened.get_project(sample_project.id)
        assert record.project.name == sample_project.name
        versions = reopened.list_versions(sample_project.id)
        assert len(versions) == 1
