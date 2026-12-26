"""The per-model tables behind the figures that no longer pool the six models."""

from __future__ import annotations

import pytest

from tsbench_explore import mixed_element, small_print, strong_and_weak, wrong_matrix

MODELS = ["opus", "sonnet", "qwen"]


def test_ways_per_model_sum_to_the_ways_and_keep_the_order():
    pair = [
        {"way": "no tools", "model": "sonnet", "kind": "formula"},
        {"way": "no tools", "model": "opus", "kind": "right"},
        {"way": "server", "model": "sonnet", "kind": "right"},
        {"way": "server", "model": "sonnet", "kind": "none"},
    ]
    rows = wrong_matrix.by_model_and_way(pair, MODELS)
    assert [(r["way"], r["model"]) for r in rows] == [(w, m) for w in wrong_matrix.WAYS for m in MODELS]
    cell = {(r["way"], r["model"]): r for r in rows}
    assert cell["no tools", "sonnet"]["n_formula"] == 1 and cell["no tools", "sonnet"]["n_runs"] == 1
    assert cell["server", "sonnet"] == {
        "way": "server",
        "model": "sonnet",
        "n_runs": 2,
        "n_right": 1,
        "n_formula": 0,
        "n_calculation": 0,
        "n_judgment": 0,
        "n_none": 1,
    }
    assert cell["shell, matrix", "qwen"]["n_runs"] == 0
    for r in rows:
        assert r["n_runs"] == sum(r[f"n_{k}"] for k in wrong_matrix.KINDS)
    assert sum(r["n_runs"] for r in rows) == len(pair)


@pytest.mark.parametrize(
    ("outcome", "solution_of", "expected"),
    [
        ("right", "mixed", "right"),
        ("right", None, "right"),
        ("calculation", "mixed", "wrong"),
        ("judgment", "mixed", "wrong"),
        ("calculation", "correct", "calculation"),
        ("judgment", None, "judgment"),
        ("none", None, "none"),
    ],
)
def test_kind_of_a_run_puts_right_before_a_mixed_solution(outcome, solution_of, expected):
    """Decision table: right wins, then a solution of a mixed matrix, then the outcome itself."""
    assert mixed_element.kind({"outcome": outcome, "solution_of": solution_of}) == expected


def _run(model, typed, outcome, solution_of=None, values=True):
    return {"model": model, "typed": typed, "outcome": outcome, "solution_of": solution_of, "values": values}


def test_mixed_element_per_model_counts_follow_models_csv():
    runs = [
        _run("sonnet", "mixed", "calculation", "mixed"),
        _run("sonnet", "mixed", "right", "mixed"),
        _run("sonnet", "both", "right"),
        _run("sonnet", "not found", "none", values=False),
        _run("opus", "correct", "right", "correct"),
        _run("opus", "not found", "judgment", "mixed", values=False),
    ]
    rows = {r["model"]: r for r in mixed_element.by_model(runs, MODELS)}
    assert list(rows) == MODELS
    assert rows["sonnet"] == {
        "model": "sonnet",
        "n_runs": 4,
        "n_right": 2,
        "n_wrong_values": 1,
        "n_mixed_solution": 1,
    }
    assert rows["opus"]["n_wrong_values"] == 0 and rows["opus"]["n_mixed_solution"] == 0
    assert rows["qwen"]["n_runs"] == 0 and rows["qwen"]["n_right"] == 0


def test_groups_of_the_typed_matrix_cover_every_reading_once():
    typed = [t for group in mixed_element.GROUPS.values() for t in group]
    assert sorted(typed) == sorted(("mixed", "correct", "both", "not found"))


def test_places_per_model_sum_to_the_pooled_counts():
    runs = [
        {"model": "opus", "place": "headline", "outcome": "right"},
        {"model": "opus", "place": "headline", "outcome": "judgment"},
        {"model": "qwen", "place": "nowhere", "outcome": "calculation"},
        {"model": "qwen", "place": "no fit", "outcome": "right"},
    ]
    rows = small_print.by_model(runs, MODELS)
    assert [(r["model"], r["place"]) for r in rows] == [(m, p) for m in MODELS for p in small_print.PLACES]
    cell = {(r["model"], r["place"]): r for r in rows}
    assert cell["opus", "headline"] == {"model": "opus", "place": "headline", "n_runs": 2, "n_right": 1, "n_wrong": 1}
    assert cell["sonnet", "small print"]["n_runs"] == 0 and cell["sonnet", "small print"]["n_wrong"] == 0
    assert sum(r["n_runs"] for r in rows) == len(runs)
    assert sum(r["n_right"] for r in rows) == 2


def test_told_per_model_keeps_told_first_and_empty_cells():
    runs = [
        {"model": "opus", "told": True, "outcome": "right"},
        {"model": "opus", "told": False, "outcome": "judgment"},
        {"model": "opus", "told": False, "outcome": "right"},
        {"model": "qwen", "told": True, "outcome": "calculation"},
    ]
    rows = strong_and_weak.by_model(runs, MODELS)
    assert [(r["model"], r["told"]) for r in rows] == [(m, k) for m in MODELS for k in (True, False)]
    cell = {(r["model"], r["told"]): r for r in rows}
    assert cell["opus", False] == {"model": "opus", "told": False, "n_runs": 2, "n_right": 1, "n_judgment": 1}
    assert cell["qwen", True] == {"model": "qwen", "told": True, "n_runs": 1, "n_right": 0, "n_judgment": 0}
    assert cell["sonnet", True]["n_runs"] == 0
    assert sum(r["n_runs"] for r in rows) == len(runs)
