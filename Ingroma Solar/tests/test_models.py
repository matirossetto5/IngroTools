import pytest
from pydantic import ValidationError

from engine.models import CountryCode, InstallationType, Project, Site


def test_site_creation():
    site = Site(
        name="Depósito Ingroma",
        latitude=-32.9468,
        longitude=-60.6393,
        altitude_m=25,
        country=CountryCode.ARGENTINA,
    )
    assert site.timezone == "America/Argentina/Buenos_Aires"


def test_site_rejects_invalid_latitude():
    with pytest.raises(ValidationError):
        Site(name="Inválido", latitude=200, longitude=0, country=CountryCode.ARGENTINA)


def test_project_creation():
    site = Site(
        name="Depósito Ingroma",
        latitude=-32.9468,
        longitude=-60.6393,
        country=CountryCode.ARGENTINA,
    )
    project = Project(
        name="Planta Rosario 1",
        installation_type=InstallationType.COMMERCIAL_INDUSTRIAL,
        site=site,
    )
    assert project.id is not None
    assert project.site.country == CountryCode.ARGENTINA
