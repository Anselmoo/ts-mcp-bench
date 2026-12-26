"""The per-model tables behind the figures of single answers, server messages, intervals, tools and programs."""

from __future__ import annotations

from collections import Counter

import pytest

from tsbench_explore import (
    back_to_bands,
    pick_the_fit,
    repeats_vs_chance,
    script_circle,
    server_message,
    stated_intervals,
    tool_circle,
    typical_spectrum,
)

MODELS = ["opus", "sonnet", "qwen"]


def _answer(misfit, run_id="r", outcome="calculation", model="opus", condition="A"):
    return {
        "run_id": run_id,
        "model": model,
        "condition": condition,
        "outcome": outcome,
        "misfit_cm1": misfit,
    }


@pytest.mark.parametrize(
    ("misfits", "expected"),
    [([5.0], 5.0), ([9.0, 1.0], 1.0), ([9.0, 1.0, 4.0], 4.0), ([9.0, None, 1.0, 4.0, 7.0], 4.0)],
)
def test_the_example_is_the_middle_calculation_error(misfits, expected):
    rows = [_answer(x, f"r{k}") for k, x in enumerate(misfits)]
    assert back_to_bands.middle([*rows, _answer(0.1, "right", "right")])["misfit_cm1"] == expected


def test_equal_misfits_are_ordered_by_run_id():
    rows = [_answer(3.0, "c"), _answer(3.0, "a"), _answer(3.0, "b")]
    assert back_to_bands.middle(rows)["run_id"] == back_to_bands.middle(rows[::-1])["run_id"] == "b"


def test_only_a_misfit_over_the_limit_or_no_reading_counts_as_above():
    rows = [_answer(x) for x in (back_to_bands.LIMIT - 0.1, back_to_bands.LIMIT, back_to_bands.LIMIT + 0.1, None)]
    cell = back_to_bands.by_model(rows, MODELS)[1]
    assert (cell["model"], cell["outcome"], cell["n"], cell["n_no_reading"]) == ("opus", "calculation", 4, 1)
    assert [cell[f"n_above_{x}"] for x in (150, 300, 600)] == [4, 2, 1]


@pytest.mark.parametrize(("n", "expected"), [(0, None), (4, None), (5, 2.0), (6, 2.5)])
def test_a_median_needs_five_readings(n, expected):
    rows = [_answer(float(k), outcome="right") for k in range(n)] + [_answer(None, outcome="right")]
    out = back_to_bands.by_model(rows, MODELS)
    assert len(out) == 3 * len(MODELS) * 2
    assert out[0]["n"] == n + 1 and out[0]["median_cm1"] == expected


def test_server_messages_per_model_sum_to_all_parameters():
    rows = [
        {"determined": True, "model": "opus", "message": "fitted", "answer": "right"},
        {"determined": True, "model": "opus", "message": "fitted", "answer": "judgment"},
        {"determined": False, "model": "qwen", "message": "no fit", "answer": "none"},
    ]
    out = server_message.by_model(rows, MODELS)
    assert [(r["determined"], r["model"], r["message"]) for r in out] == [
        (d, m, g) for d in (True, False) for m in MODELS for g in server_message.MESSAGES
    ]
    assert out[0] == {
        "determined": True,
        "model": "opus",
        "message": "fitted",
        "n": 2,
        "n_right": 1,
        "n_calculation": 0,
        "n_judgment": 1,
        "n_none": 0,
    }
    assert sum(r["n"] for r in out) == len(rows)


def test_intervals_per_model_take_the_absolute_offset_and_leave_empty_cells_open():
    row = {"condition": "B", "model": "sonnet", "format_rejected": False}
    rows = [
        row | {"kind": "misses", "offset": -5.0, "width": 1.0},
        row | {"kind": "right", "offset": 1.0, "width": 2.0, "format_rejected": True},
        row | {"kind": "too wide", "offset": 0.0, "width": 9.0},
    ]
    cells = {(r["condition"], r["model"]): r for r in stated_intervals.by_model(rows, MODELS)}
    assert list(cells) == [(c, m) for c in "ABC" for m in MODELS]
    got = cells["B", "sonnet"]
    assert [got[f"n_{k}"] for k in ("intervals", "right", "misses", "too_wide", "format_rejected")] == [3, 1, 1, 1, 1]
    assert got["median_abs_offset"] == 1.0 and got["median_width"] == 2.0
    assert cells["A", "opus"]["n_intervals"] == 0 and cells["A", "opus"]["median_width"] is None


def test_choices_per_model_put_the_smallest_misfit_first():
    runs = [
        {"model": "opus", "took_smallest": True, "right": True, "values_right": True},
        {"model": "opus", "took_smallest": True, "right": False, "values_right": True},
        {"model": "qwen", "took_smallest": False, "right": False, "values_right": False},
    ]
    out = pick_the_fit.by_model(runs, MODELS)
    assert [(r["model"], r["took_smallest"]) for r in out] == [(m, s) for m in MODELS for s in (True, False)]
    assert [(r["n_runs"], r["n_right"], r["n_values_right"]) for r in out] == [
        (2, 1, 2), (0, 0, 0), (0, 0, 0), (0, 0, 0), (0, 0, 0), (1, 0, 0)]
    kinds = [pick_the_fit.kind(r["right"], r["values_right"]) for r in runs]
    assert kinds == ["right", "judgment", "calculation"]


def test_repeats_per_model_keep_the_number_of_tasks():
    rows = repeats_vs_chance.by_model({("A", "opus"): [3, 3, 0, 1], ("A", "qwen"): [0, 0, 0, 0]})
    assert [r["n_tasks"] for r in rows] == [1, 1, 0, 2, 4, 0, 0, 0]
    assert sum(r["n_expected"] for r in rows[:4]) == pytest.approx(4)
    assert [r["n_expected"] for r in rows[4:]] == [4, 0, 0, 0]
    assert [r["n_expected"] for r in rows[1:3]] == pytest.approx([4 * 3 * 7 * 5**2 / 12**3, 4 * 3 * 7**2 * 5 / 12**3])


def test_tools_per_model_count_runs_once_and_calls_each_time():
    runs = [
        {"model": "opus", "right": True, "tools": ["ts_fit_spectrum", "ts_explain", "ts_fit_spectrum"]},
        {"model": "opus", "right": False, "tools": ["ts_explain", "ts_fit_spectrum"]},
        {"model": "opus", "right": True, "tools": []},
    ]
    tools, links = tool_circle.by_model(runs, MODELS)
    cell = {(r["model"], r["tool"]): r for r in tools}
    assert len(tools) == len(MODELS) * (len(tool_circle.TOOLS) + 1)
    fit = cell["opus", "ts_fit_spectrum"]
    assert (fit["n_runs"], fit["n_calls"], fit["n_right"], fit["n_model"]) == (2, 3, 1, 3)
    assert cell["opus", tool_circle.NONE]["n_runs"] == 1 and cell["qwen", tool_circle.NONE]["n_runs"] == 0
    pair = {"model": "opus", "tool_1": "ts_fit_spectrum", "tool_2": "ts_explain"}
    assert links == [pair | {"n_runs": 2, "n_right": 1, "share_right": 0.5}]


def test_programs_per_model_split_into_derived_and_remembered():
    runs = [
        {"model": "opus", "right": True, "blocks": {"wigner", "eigenvalues"}},
        {"model": "opus", "right": False, "blocks": {"matrix", "eigenvalues"}},
        {"model": "opus", "right": True, "blocks": set()},
    ]
    blocks, links, ways = script_circle.by_model(runs, MODELS)
    got = {(r["model"], r["block"]): (r["n_runs"], r["n_right"]) for r in blocks}
    assert got["opus", "eigenvalues"] == (2, 1) and got["opus", "matrix"] == (1, 0) and got["qwen", "grid"] == (0, 0)
    assert [(r["block_1"], r["block_2"], r["share_right"]) for r in links] == [
        ("wigner", "eigenvalues", 1.0),
        ("matrix", "eigenvalues", 0.0),
    ]
    assert [(r["n_runs"], r["n_right"], r["n_with_python"]) for r in ways[:2]] == [(1, 1, 3), (2, 1, 3)]
    assert all(r["n_with_python"] == 0 for r in ways[2:])


def test_outcomes_per_model_fill_every_bar():
    n = Counter({("opus", "A", "right"): 2, ("opus", "A", "right_rejected"): 1, ("qwen", "C", "none"): 4})
    rows = typical_spectrum.by_model(n, MODELS)
    assert [r["outcome"] for r in rows[:5]] == list(typical_spectrum.DRAWN)
    assert len(rows) == len(MODELS) * 3 * 5 and all(r["n_all"] == 3 for r in rows[:5])
    assert sum(r["n_runs"] for r in rows) == 7
