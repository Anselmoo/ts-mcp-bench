"""Tests for the record behind the lineage map: what was read, what a figure draws."""
from __future__ import annotations

from tsbench_explore import ANALYSES, lineage
from tsbench_explore.data import Row
from tsbench_explore.record import Result, draws_from


def test_a_row_notes_the_columns_that_are_read():
    reads: set[str] = set()
    r = Row({"model": "m", "correct": "True", "task_id": "t"}, reads)
    assert (r["model"], r.get("correct")) == ("m", "True")
    assert reads == {"model", "correct"}


def test_a_figure_that_draws_something_undelivered_is_noted():
    kept, lost = [{"x": 1}], [{"x": 2}]
    result = Result(name="n", question="q", tables={"t.csv": (["x"], kept)}, figure=lambda folder: (kept, lost, folder))
    found = draws_from(result)
    assert found["tables"] == ["t.csv"]
    assert found["other"]


def test_every_analysis_has_an_operator():
    assert set(lineage.OPERATORS) == set(ANALYSES)
