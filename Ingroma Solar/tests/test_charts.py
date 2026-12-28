import xml.etree.ElementTree as ET

import pytest

from engine.diagrams import (
    bar_chart_svg,
    cashflow_chart_svg,
    heatmap_svg,
    line_chart_svg,
    stacked_bar_svg,
)
from engine.months import MONTH_LABELS


def _valid(svg: str) -> ET.Element:
    root = ET.fromstring(svg)
    assert root.tag.endswith("svg")
    return root


def test_bar_chart_grouped_and_stacked_are_valid_svg_with_all_bars():
    series = [("A", [1.0] * 12), ("B", [2.0] * 12)]
    for stacked in (False, True):
        svg = bar_chart_svg(MONTH_LABELS, series, unit="kWh", stacked=stacked)
        root = _valid(svg)
        assert len([e for e in root.iter() if e.tag.endswith("rect")]) >= 24


def test_bar_chart_handles_negative_and_zero_values_and_escapes_text():
    svg = bar_chart_svg(["a<b", "c"], [("X & Y", [-5.0, 0.0])], title="t<>")
    _valid(svg)
    assert "a&lt;b" in svg and "X &amp; Y" in svg


def test_line_chart_polylines_match_series():
    root = _valid(line_chart_svg(["1", "2", "3"], [("a", [0, 1, 2]), ("b", [2, 1, 0])]))
    assert len([e for e in root.iter() if e.tag.endswith("polyline")]) == 2


def test_heatmap_and_stacked_and_cashflow():
    root = _valid(heatmap_svg([[0, 1], [2, 3]], ["r1", "r2"], ["c1", "c2"]))
    assert len([e for e in root.iter() if e.tag.endswith("rect")]) >= 4
    _valid(stacked_bar_svg([("a", 3), ("b", 1)]))
    _valid(stacked_bar_svg([("vacío", 0)]))
    _valid(cashflow_chart_svg([0, 1, 2], [-10, 6, 6], [-10, -4, 2]))


@pytest.mark.parametrize("fn_args", [([], []), ([], [("a", [])])])
def test_empty_inputs_do_not_crash(fn_args):
    _valid(bar_chart_svg(*fn_args))
