"""Comparación de escenarios guardados (versiones con nombre)."""

import pytest

from engine.reports.scenarios import scenario_comparison_table
from engine.storage.repository import ProjectRepository


def test_table_marks_the_best_value_per_row():
    table = scenario_comparison_table([
        ("Base", {"array_kwp": 3.1, "annual_production_kwh": 5000, "npv": -100.0, "simple_payback_years": 14.0,
                  "panel_name": "Panel_A"}),
        ("Más grande", {"array_kwp": 4.3, "annual_production_kwh": 7000, "npv": 250.0, "simple_payback_years": 11.5,
                        "panel_name": "Panel_B"}),
    ])
    assert table.headers == ["Concepto", "Base", "Más grande"]
    labels = [row[0] for row in table.rows]
    assert labels[0] == "Panel" and "Panel A" in table.rows[0][1]
    production = labels.index("Producción año 1")
    assert table.rows[production][1:] == ["5.000 kWh", "7.000 kWh"]
    assert table.best[production] == {2}
    assert table.best[labels.index("Recupero simple")] == {2}  # menos años es mejor
    assert table.best[labels.index("Panel")] == set()          # descriptivo: sin «mejor»
    assert "TIR" not in labels                                   # nadie lo tiene: no hay fila


def test_missing_values_show_a_dash_and_ties_are_not_marked():
    table = scenario_comparison_table([
        ("A", {"annual_production_kwh": 5000, "npv": 10.0}),
        ("B", {"annual_production_kwh": 5000}),
    ])
    labels = [row[0] for row in table.rows]
    assert table.rows[labels.index("VAN")][2] == "—"
    assert table.best[labels.index("VAN")] == set()                    # un solo dato: no se compara
    assert table.best[labels.index("Producción año 1")] == set()       # empate


def test_versions_can_be_deleted():
    from engine.models import CountryCode, InstallationType, Project, Site

    repo = ProjectRepository(":memory:")
    project = Project(name="P", installation_type=InstallationType.RESIDENTIAL,
                      site=Site(name="S", latitude=-33, longitude=-60, country=CountryCode.ARGENTINA))
    repo.save_project(project)
    repo.save_version(project.id, {"a": 1}, label="uno")
    repo.save_version(project.id, {"a": 2}, label="dos")
    repo.delete_version(project.id, 1)
    assert [v.label for v in repo.list_versions(project.id)] == ["dos"]
    with pytest.raises(KeyError):
        repo.delete_version(project.id, 1)


def test_payback_that_never_happens_is_shown_not_hidden():
    table = scenario_comparison_table([("A", {"simple_payback_years": None}), ("B", {"simple_payback_years": 12.0})])
    assert table.rows == [["Recupero simple", "no se recupera", "12,0 años"]]
    assert table.best == [set()]  # un solo valor numérico: no se marca


def test_values_that_look_equal_are_a_tie():
    table = scenario_comparison_table([
        ("A", {"self_sufficiency_ratio": 0.35812}), ("B", {"self_sufficiency_ratio": 0.35791}),
        ("C", {"self_sufficiency_ratio": 0.30}),
    ])
    assert table.best == [{1, 2}]


def test_dollar_and_peso_scenarios_are_labelled_and_not_ranked_against_each_other():
    table = scenario_comparison_table([
        ("En pesos", {"npv": 5_000_000.0, "capex_total": 8_000_000.0}),
        ("En dólares", {"npv": 4_000.0, "capex_total": 7_000_000.0, "economic_currency": "USD"}),
    ])
    rows = {row[0]: row for row in table.rows}
    assert rows["VAN"][1].startswith("$ ") and rows["VAN"][2].startswith("US$ ")
    assert rows["Inversión (costo)"][1].startswith("$ ") and rows["Inversión (costo)"][2].startswith("$ ")
    best = {row[0]: marks for row, marks in zip(table.rows, table.best, strict=True)}
    assert best["VAN"] == set()  # 5.000.000 pesos vs 4.000 dólares: no se compara
    assert best["Inversión (costo)"] == {2}  # el CAPEX sí está en pesos en ambos
