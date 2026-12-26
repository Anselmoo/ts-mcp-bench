"""The six analyses of links across the data, on hand-made answers, transcripts and times."""

from __future__ import annotations

import json
from fractions import Fraction

import pytest

from tsbench.score.extract import read_transcript
from tsbench_explore import links
from tsbench_explore.after_the_warning import reaction
from tsbench_explore.last_fits import change, misfits
from tsbench_explore.links import (
    Call,
    cell_test,
    cells,
    differ,
    share_interval,
    sign_test,
    steps,
    tool_seconds,
    values,
)
from tsbench_explore.same_path import by_task, path, similarity
from tsbench_explore.time_split import compare, split
from tsbench_explore.when_it_pays import extra_gain, third_repeat
from tsbench_explore.who_confirms import confirmed, pairs

TASK = {"required": ["Dq", "B"], "tolerance": {"Dq": 0.02}}
FIT = "mcp__tanabesugano__ts_fit_spectrum"


def _answer(**given) -> dict:
    return {"answer_json": json.dumps(given)}


def _fit(ambiguous: bool = False, rmse: float = 5.0, c_fitted: bool = False) -> str:
    return json.dumps({"result": {"fitted_Dq": 1000.0, "fitted_B": 800.0, "fitted_C": 3200.0, "rmse_cm1": rmse,
        "c_fitted": c_fitted,
                                  "minima": [{"ambiguous": ambiguous}]}})


def _at(second: float) -> str:
    return f"2026-12-01T10:00:{second:06.3f}Z"


def _call(message: str, uid: str, at: float, name: str = FIT, **given) -> dict:
    return {"type": "assistant", "timestamp": _at(at),
            "message": {"id": message, "content": [{"type": "tool_use", "id": uid, "name": name, "input": given}]}}


def _reply(uid: str, at: float, text: str) -> dict:
    return {"type": "user", "timestamp": _at(at),
            "message": {"content": [{"type": "tool_result", "tool_use_id": uid, "content": text}]}}


@pytest.fixture
def transcript(tmp_path):
    """Write events as a transcript and read them the way the study does."""
    def write(*events: dict):
        file = tmp_path / "run.jsonl"
        file.write_text("\n".join(json.dumps(e) for e in events), encoding="utf-8")
        return read_transcript(file)
    return write


def test_values_read_numbers_intervals_and_series():
    assert values(_answer(Dq=-1000, B=None), TASK) == {("", "Dq"): 1000, ("", "B"): None}
    assert values(_answer(Dq={"low": 900, "high": 1100}, B=True), TASK) == {("", "Dq"): 1000, ("", "B"): None}
    series = values(_answer(members=[{"id": "Mn F2", "Dq": 1, "B": 2}]), TASK)
    assert series == {("mnf2", "Dq"): 1, ("mnf2", "B"): 2}
    assert values({"answer_json": ""}, TASK) is None
    assert values({"answer_json": "[1]"}, TASK) is None


@pytest.mark.parametrize(("dq", "b", "expected"), [
    (1000, 800, False), (980, 800, False), (979, 800, True),  # 2 % of the larger value is allowed for Dq
    (1000, 760, False), (1000, 759, True),  # 5 % where the key gives no tolerance
    (1000, None, True),
])
def test_differ_at_the_tolerance(dq, b, expected):
    a, other = ({("", "Dq"): x, ("", "B"): y} for x, y in ((1000, 800), (dq, b)))
    assert differ(a, other, TASK) is expected
    assert differ(other, a, TASK) is expected


def test_differ_without_answer_or_with_other_members():
    a = {("", "Dq"): 1000.0}
    assert differ(None, None, TASK)
    assert differ(a, None, TASK)
    assert differ(a, {("x", "Dq"): 1000.0}, TASK)
    assert not differ({("", "B"): None}, {("", "B"): None}, TASK)
    assert differ({("", "Dq"): 1000}, {("", "Dq"): 985}, TASK, tolerance=0.01)


def test_tested_leaves_out_the_class_without_enough_data():
    assert links.tested({"class": "K1_anchor"})
    assert not links.tested({"class": "K5_undetermined"})


def test_steps_group_the_calls_of_one_message_without_the_answer_tool(transcript):
    tr = transcript(_call("m1", "a", 0), _call("m1", "b", 0), _reply("a", 1, _fit()), _reply("b", 1, "no"),
                    _call("m2", "c", 2, name="mcp__tanabesugano__ts_plot"),
                    _call("m3", "d", 3, name="StructuredOutput"))
    got = steps(tr)
    assert [[c.tool for c in s] for s in got] == [["ts_fit_spectrum"] * 2, ["ts_plot"]]
    assert got[0][0].fit.result["fitted_Dq"] == 1000.0
    assert not got[0][1].fit.result
    assert got[1][0].fit is None


@pytest.mark.parametrize(("names", "expected"), [
    (["4_T_2", "4_T_1"], True), (["4_T_2", None], False), (None, False), (["4T2", "4T1"], False)])
def test_a_call_names_every_band(names, expected):
    assert Call("ts_fit_spectrum", {"observed_peaks_cm1": [1, 2], "band_labels": names}, None).named is expected


def test_tool_seconds_count_parallel_calls_once(transcript):
    tr = transcript({"type": "system", "message": "text"}, _call("m", "a", 0), _call("m", "b", 1), _reply("a", 4, "x"),
                    _reply("b", 6, "x"), _call("n", "c", 10), _reply("c", 11.5, "x"),
                    _call("o", "d", 20, name="StructuredOutput"), _reply("d", 30, "x"), _call("p", "e", 40))
    assert tool_seconds(tr) == pytest.approx(7.5)


def test_cells_compare_repeats_of_one_task_by_one_model():
    runs = [{"model": m, "task_id": t, "did": d, "right": r} for m, t, d, r in (
        ("x", "1", True, True), ("x", "1", False, False), ("x", "1", False, True), ("y", "1", True, True),
        ("y", "2", True, False), ("y", "2", False, True))]
    got = cells(runs)
    assert [(c["model"], c["task_id"], c["difference"]) for c in got] == [("x", "1", Fraction(1, 2)), ("y", "2", -1)]
    assert cell_test(got) == {"n_cells": 2, "n_better": 1, "n_worse": 1, "p": 1.0}
    assert cell_test([{"task_id": str(k), "difference": Fraction(1)} for k in range(4)])["p"] == 2 / 16
    assert cell_test([{"task_id": "1", "difference": Fraction(1)}] * 4)["p"] == 1.0  # one task flips as a whole


@pytest.mark.parametrize(("k", "n", "p"), [(0, 5, 2 / 32), (5, 5, 2 / 32), (1, 5, 12 / 32), (2, 4, 1.0)])
def test_sign_test(k, n, p):
    assert sign_test(k, n) == pytest.approx(p)


def test_share_interval():
    same = {"a": [True, True], "b": [True]}
    assert share_interval((same, {"a": [False], "b": [False]}), ["a", "b"]) == (1.0, 1.0)
    assert share_interval((same, {}), ["a", "b"]) is None


def _run(model: str, k: int, dq: float | None, right: bool, condition: str = "A") -> dict:
    return {"model": model, "condition": condition, "task_id": "t", "k_index": k, "right": right,
            "values": None if dq is None else {("", "Dq"): dq}}


def test_pairs_count_own_and_other_confirmations():
    runs = [_run("x", 1, 1000, True), _run("x", 2, 1000, True), _run("x", 3, None, False), _run("y", 1, 1000, True),
            _run("y", 2, 500, False)]
    rows = pairs(runs, {"t": TASK})
    assert len(rows) == 4 * 4  # an answer that cannot be read confirms nothing and is not confirmed
    got = {(r["model"], r["kind"]): r for r in confirmed(rows, ["x", "y"]) if r["condition"] == "A"}
    assert (got["x", "own"]["n_pairs"], got["x", "own"]["share_right"]) == (2, 1.0)
    assert (got["x", "other"]["n_pairs"], got["y", "other"]["n_pairs"]) == (2, 2)
    assert (got["y", "own"]["n_pairs"], got["y", "own"]["share_right"]) == (0, None)


def test_split_closes_and_refuses_impossible_times():
    assert split(20.0, 18.0, 5.0) == {"start": 2.0, "tool": 5.0, "model": 13.0}
    assert split(1800.0, None, 100.0) == {"start": 0.0, "tool": 100.0, "model": 1700.0}
    with pytest.raises(ValueError, match="wall"):
        split(10.0, 9.0, 12.0)
    with pytest.raises(ValueError, match="wall"):
        split(10.0, 11.0, 0.0)


def test_the_clock_can_turn_the_comparison():
    times = {"A": (20.3, 20.0), "B": (40.5, 40.0), "C": (21.0, 18.5)}
    runs = [{"model": "x", "task_id": "t", "condition": c, "wall_s": w, "duration_s": d}
            for c, (w, d) in times.items() for _ in range(3)]
    got = {(r["clock"], r["against"]): r["factor"] for r in compare(runs, ["x"])}
    assert got["wall", "A"] < 1 < got["duration", "A"]


def test_the_repeat_left_out_takes_no_part_in_the_comparison():
    runs = [_run("x", 1, 1000, True), _run("x", 2, 1000, True), _run("x", 3, 500, False)]
    runs += [_run("x", k, 1000, k < 3, "C") for k in (1, 2, 3)]
    got = {r["k_index"]: r for r in third_repeat(runs, {"t": TASK})}
    assert [got[k]["others_differ"] for k in (1, 2, 3)] == [True, True, False]
    assert [got[k]["right_A"] for k in (1, 2, 3)] == [True, True, False]
    assert got[1]["right_C"] == pytest.approx(2 / 3)


def test_extra_gain_is_differ_minus_agree():
    rows = [{"task_id": t, "others_differ": d, "right_A": a, "right_C": 1.0}
            for t in "abcd" for d, a in ((True, False), (False, True))]
    assert extra_gain(rows, 200) == {"extra_gain": 100.0, "ci_low": 100.0, "ci_high": 100.0}


@pytest.mark.parametrize(("first", "names", "after", "expected"), [
    (True, None, True, "went on"), (True, None, False, "answered"), (False, None, True, "no message"),
    (True, ["4_T_2"], True, "named before")])
def test_reaction_to_the_first_message(transcript, first, names, after, expected):
    events = [_call("m1", "a", 0, observed_peaks_cm1=[1], band_labels=names), _reply("a", 1, _fit(first))]
    if after:
        events += [_call("m2", "b", 2), _reply("b", 3, _fit())]
    events.append(_call("m3", "z", 5, name="StructuredOutput"))
    assert reaction(steps(transcript(*events))) == expected


@pytest.mark.parametrize(("misfit", "expected"), [(89.9, "lower"), (90.0, "same"), (110.0, "same"), (110.2, "higher")])
def test_change_against_the_smallest_misfit_before(misfit, expected):
    assert change(misfit, [500.0, 100.0]) == expected
    assert change(misfit, []) == "first"


def test_misfits_use_only_fits_that_can_be_compared(transcript):
    three, four = {"observed_peaks_cm1": [1, 2, 3]}, {"observed_peaks_cm1": [1, 2, 3, 4]}
    tr = transcript(_call("m1", "a", 0, **three), _call("m1", "b", 0, **three), _reply("a", 1, _fit(rmse=9)),
                    _reply("b", 1, _fit(rmse=4)), _call("m2", "c", 2, **three), _reply("c", 3, _fit(c_fitted=True)),
                    _call("m3", "d", 4, **four), _reply("d", 5, _fit()), _call("m4", "e", 6, **three),
                    _reply("e", 7, _fit(rmse=0)))
    assert misfits(steps(tr), 3) == [4, 0.1]
    assert misfits(steps(tr), 2) == []


@pytest.mark.parametrize(("a", "b", "expected"), [
    ("", "", 1.0), ("ab", "ab", 1.0), ("ab", "", 0.0), ("abc", "abd", 2 / 3), ("ab", "ba", 0.0), ("abcd", "bcd", 0.75)])
def test_similarity_of_two_paths(a, b, expected):
    assert similarity(list(a), list(b)) == pytest.approx(expected)
    assert similarity(list(b), list(a)) == pytest.approx(expected)


def test_path_adds_the_reply_only_when_detailed(transcript):
    tr = transcript(_call("m1", "a", 0, observed_peaks_cm1=[1]), _reply("a", 1, _fit(True)),
                    _call("m2", "b", 2, observed_peaks_cm1=[1]), _reply("b", 3, _fit()))
    assert path(steps(tr), False) == [("ts_fit_spectrum",)] * 2
    assert [p[1] for p in path(steps(tr), True)] == ["ambiguous", "clean"]


def test_by_task_splits_pairs_by_the_same_answer():
    rows = by_task([{"task_id": "t", "same_answer": s, "tools": x, "detailed": x}
                    for s, x in ((True, 1.0), (True, 0.5), (False, 0.0))]
                   + [{"task_id": "u", "same_answer": True, "tools": 1.0, "detailed": 1.0}])
    assert (rows[0]["n_same"], rows[0]["n_other"], rows[0]["tools_same"]) == (2, 1, 0.75)
    assert rows[1]["tools_other"] is None
