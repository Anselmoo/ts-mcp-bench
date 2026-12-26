"""Rules behind the figures that need a stated reading: shared failures, open parameters, unused offers."""

from __future__ import annotations

import pathlib
import re

import pytest

from tsbench_explore import ANALYSES, answer_atlas, effect_sizes, foreign_band, hard_together

MODULES = sorted({path.split(":")[0].rsplit(".", 1)[1] for path in ANALYSES.values()})
SRC = pathlib.Path(answer_atlas.__file__).parent


def _pair(one: str, two: str, both: int, expected: float) -> dict:
    return {"model_1": one, "model_2": two, "n_both": both, "n_expected": expected}


def test_difference_passes_over_a_model_with_itself_and_counts_only_pairs_above_chance():
    pairs = [_pair("a", "a", 9, 1.0), _pair("a", "b", 3, 2.5), _pair("a", "c", 2, 2.0), _pair("b", "c", 1, 2.0)]
    assert hard_together.difference(pairs) == {
        "n_pairs": 3,
        "n_above": 1,
        "smallest": -1.0,
        "mean": pytest.approx(-0.5 / 3),
        "largest": 0.5,
    }


@pytest.mark.parametrize(
    ("outcome", "rejected", "dq", "b", "c", "expected"),
    [
        ("right", False, "within", "within", "within", ""),
        ("right", True, "no_answer", "no_answer", "no_answer", "format rejected"),
        ("judgment", False, "within", "within", "value_for_undetermined", "C given though open"),
        ("judgment", False, "within", "within", "false_abstention", "C declined though fixed"),
        ("none", False, "within", "within", "missing", "C left out"),
        ("none", False, "within", "within", "missing_abstention", "C left out"),
        ("calculation", False, "within", "within", "out_of_tolerance", ""),
        ("calculation", False, "too_wide", "within", "not_required", "interval too wide"),
        ("calculation", False, "too_wide", "out_of_tolerance", "not_required", ""),
        ("calculation", True, "no_answer", "no_answer", "no_answer", ""),
        ("judgment", False, "false_abstention", "within", "false_abstention", ""),
    ],
)
def test_reason_of_a_wrong_run_with_right_dq_and_b(outcome, rejected, dq, b, c, expected):
    """Decision table: a refused form first, then what went wrong with C, then a range that is too wide."""
    assert answer_atlas.reason_wrong(outcome, rejected, dq, b, c) == expected


def test_reasons_of_a_panel_are_counted_per_condition_and_sorted_by_number():
    rows = [("x", "judgment", c) for c in "ACC"] + [("y", "none", "B"), ("", "right", "A")]
    found = answer_atlas._reasons([{"reason": r, "outcome": o, "condition": c} for r, o, c in rows])
    assert found == [("x", "judgment", {"A": 1, "C": 2}), ("y", "none", {"B": 1})]


def test_an_open_c_is_counted_only_for_runs_that_left_out_the_foreign_band():
    verdicts = ["correct_abstention", "value_for_undetermined", "value_for_undetermined", "missing_abstention"]
    rows = [{"task_id": "t", "condition": "C", "run_id": str(k), "verdict_c": v} for k, v in enumerate(verdicts)]
    left_out = {"0": "without 5", "1": "without 5", "2": "other", "3": "without 5"}
    a, b, c = foreign_band.open_c(rows, left_out, {("t", "without 5")})
    assert a["n_runs"] == b["n_runs"] == 0
    assert list(c.values()) == ["t", "C", 4, 3, 1, 1]


def test_descriptive_tasks_and_unused_offers_are_counted_apart_from_the_tests():
    def row(condition, kind, calls, correct):
        return {"model": "m", "family": "claude", "condition": condition, "class": kind, "task_id": kind,
                "n_mcp_calls": calls, "correct": correct}

    aside = effect_sizes.DESCRIPTIVE
    rows = [row("A", aside, "", "True"), row("B", aside, "", "False"), row("C", aside, "0", "True"),
            row("C", aside, "1", "False"), row("C", "K1_anchor", "", "True"), row("C", "K1_anchor", "3", "True")]
    assert [(r["condition"], r["n_runs"], r["n_right"]) for r in effect_sizes.untested(rows, ["m"])] == [
        ("A", 1, 1), ("B", 1, 0), ("C", 2, 1)]
    (got,) = effect_sizes.calls(rows, ["m"])
    assert (got["n_runs"], got["n_without_call"], got["n_tested"], got["n_tested_without_call"]) == (4, 2, 2, 1)


@pytest.mark.parametrize("module", MODULES)
def test_no_card_names_an_analysis_of_the_package(module):
    """Names in backticks inside a string that goes into a card; docstrings may keep them."""
    text = re.sub(r'""".*?"""', "", (SRC / f"{module}.py").read_text(encoding="utf-8"), flags=re.S)
    assert not re.findall(rf"`(?:{'|'.join(ANALYSES)})`", text)
