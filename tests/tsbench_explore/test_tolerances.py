"""Recorded answers judged under other limits: frozen verdicts come back, and each rule decides hand-made answers."""
from __future__ import annotations

import json
import pathlib

import pytest

import tsbench
from tsbench_explore import tolerances
from tsbench_explore.tolerances import REGISTERED, VARIANTS, limits, rescore

FOLDER = pathlib.Path(tsbench.__file__).parent / "data" / "tasks" / "v3"


def _records(name: str) -> dict[str, dict]:
    return {r["id"]: r for r in map(json.loads, (FOLDER / name).read_text(encoding="utf-8").splitlines())}


TASKS, REFERENCES = _records("tasks.jsonl"), _records("references.jsonl")
CONFIRMATORY = sorted(i for i in TASKS if i.startswith("S2-C-"))
VERDICTS = ("verdict_dq", "verdict_b", "verdict_c")


def judge(task_id: str, variant: str, **factors: float) -> str:
    """The kind of an answer that is the reference times a factor per parameter."""
    answer = {p: None if v is None else v * factors.get(p, 1.0) for p, v in TASKS[task_id]["reference"].items()}
    row = {"run_id": "x", "task_id": task_id, "unparseable": "False", "condition": "A",
           "answer_json": json.dumps(answer | {"out_of_scope": False, "reason": ""})}
    if variant == REGISTERED:                            # the frozen columns: what the frozen scorer gives
        row |= tolerances._judged(row, TASKS[task_id])
    return rescore([row], TASKS, REFERENCES, variant)[0]["kind"]


def right_under(task_id: str, **factors: float) -> set[str]:
    return {v for v in VARIANTS if judge(task_id, v, **factors) == "right"}


@pytest.mark.parametrize("task_id", CONFIRMATORY)
def test_the_registered_floors_give_the_limits_of_every_task(task_id):
    assert limits(TASKS[task_id], REFERENCES[task_id], REGISTERED) == TASKS[task_id]["tolerance"]


def test_an_answer_that_only_the_reversed_limits_accept():
    assert right_under("S2-C-K2_literature-01", Dq=1.12) == {"reversed"}


def test_a_limit_widened_by_the_precision_of_the_bands():
    task = "S2-C-K3_fullspectrum-03"
    assert limits(TASKS[task], REFERENCES[task], "2 % for all") == {"Dq": 0.0315, "B": 0.035, "C": 0.0314}
    assert judge(task, "2 % for all", Dq=1.031) == "right"
    assert judge(task, "2 % for all", Dq=1.032) == "calculation"


@pytest.mark.parametrize(("variant", "limit"), [(REGISTERED, 0.02), ("reversed", 0.10), ("2 % for all", 0.02),
                                                ("5 % for all", 0.05), ("10 % for all", 0.10)])
def test_dq_on_and_beside_the_limit(variant, limit):
    kinds = [judge("S2-C-K1_anchor-01", variant, Dq=1 + limit + d) for d in (-1e-6, 0.0, 1e-6)]
    assert kinds == ["right", "right", "calculation"]


def test_a_series_takes_the_largest_limit_of_its_members():
    reference = REFERENCES["S2-C-K6_uncertainty_series-07"]
    shares = [m["propagated_abs_cm1"]["B"] / m["global"]["B"] for m in reference["members"]]
    got = limits(TASKS[reference["id"]], reference, "2 % for all")["B"]
    assert got == round(max(shares), 4) and got > min(shares) > 0.02


@pytest.mark.parametrize("variant", VARIANTS)
def test_a_jahn_teller_task_keeps_its_interval(variant):
    task = "S2-C-K5_undetermined-02"
    assert limits(TASKS[task], REFERENCES[task], variant) == TASKS[task]["tolerance"]


def test_a_run_without_an_answer_stays_without_one():
    row = {"task_id": "S2-C-K1_anchor-01", "unparseable": "False", "condition": "A", "answer_json": ""}
    assert rescore([row], TASKS, REFERENCES, "10 % for all")[0]["kind"] == "none"


@pytest.mark.parametrize("change", [{"correct": "False"}, {"verdict_b": "out_of_tolerance"}])
def test_another_verdict_than_the_frozen_one_stops_the_analysis(change):
    row = {"run_id": "run 1", "task_id": "S2-C-K1_anchor-01", "unparseable": "False", "condition": "A"}
    row["answer_json"] = json.dumps(TASKS[row["task_id"]]["reference"] | {"out_of_scope": False, "reason": ""})
    row |= tolerances._judged(row, TASKS[row["task_id"]])
    assert rescore([row], TASKS, REFERENCES, REGISTERED)[0]["kind"] == "right"
    with pytest.raises(ValueError, match="1 of 1 runs do not get their frozen verdict, first run 1"):
        rescore([row | change], TASKS, REFERENCES, REGISTERED)


def test_other_primary_numbers_than_the_frozen_ones_stop_the_analysis():
    row = {"family": "claude", **{f"{t}_{k}": v for t in ("h1", "h2")
                                  for k, v in (("pp", 10.0), ("low_pp", 5.0), ("high_pp", 15.0), ("p", 0.04))}}
    frozen = [{"family": "claude", "id": t, "analysis": "primary", "mean_diff": "0.1", "ci_low": "0.05",
               "ci_high": "0.15", "p": "0.04"} for t in ("H1", "H2")]
    tolerances._same_as_frozen(row, frozen)
    with pytest.raises(ValueError, match="claude h2: p is not that"):
        tolerances._same_as_frozen(row | {"h2_p": 0.05}, frozen)


def test_the_share_per_model_is_the_mean_over_tasks_of_the_evaluable_runs():
    rows = [{"model": "m", "condition": "A", "task_id": t, "k_index": k, "evaluable": e}
            for t, k, e in (("a", "1", "True"), ("a", "2", "False"), ("b", "1", "True"), ("b", "2", "True"))]
    judged = [{"correct": c, "kind": k} for c, k in (("True", "right"), ("False", "none"), ("True", "right"),
                                                     ("False", "calculation"))]
    (row,) = tolerances.model_rows("x", rows, judged, tolerances._rates(rows, judged), ["a", "b"])
    assert (row["right_percent"], row["n_runs"], row["n_right"], row["n_none"]) == (75.0, 4, 2, 1)


def test_narrow_limits_would_leave_c_open_in_one_task_that_is_not_tested():
    tasks = {i: TASKS[i] for i in CONFIRMATORY}
    open_c = "S2-C-K4_crossover_freeC-01"
    classes = {i: "K5_undetermined" if i == open_c else t["class"] for i, t in tasks.items()}
    found = tolerances.determined_rows(tasks, REFERENCES, classes)
    assert {(r["variant"], r["task_id"], r["parameter"], r["tested"], r["fixed_in_the_study"]) for r in found} == {
        (v, open_c, "C", False, True) for v in ("reversed", "2 % for all", "5 % for all")}
