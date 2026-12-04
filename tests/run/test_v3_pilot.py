"""Task set v3 end to end: `--task-set v3` plans the Study 2 pilot, the runner runs it (fake claude, no model call),
the fake answers each v3 form in its own shape (numbers, intervals, members, "undetermined"), and scoring takes the
task set from the plan and scores every answer with the v3 scorer.

Observed red against f1990f0 (with this task set and its record check copied in): SystemExit 2 "unrecognized
arguments: --task-set v3"; AttributeError: module 'tsbench.plan' has no attribute 'task_set_of'; AttributeError:
module 'tsbench.run.fake_cli' has no attribute 'v3_answer_for'.
"""
from __future__ import annotations

import csv
import json

import pytest

from tsbench import plan as P
from tsbench.run import runner
from tsbench.score import score
from tsbench.tasks import load

PILOT = load("pilot", "v3")


def run_v3(out, *extra):
    return runner.main(["--split", "pilot", "--task-set", "v3", "--models", "claude-haiku-5-5", "--effort", "medium",
                        "--conditions", "A,B,C", "--k", "1", "--budget-usd", "100", "--dry-run", "--out", str(out),
                        *extra])


@pytest.fixture(scope="module")
def v3_run(tmp_path_factory):
    out = tmp_path_factory.mktemp("v3") / "runs"
    assert run_v3(out) == 0
    return out


def test_the_plan_names_task_set_v3_and_pins_its_pilot_hash(v3_run):
    header = json.loads((v3_run / "plan.jsonl").read_text(encoding="utf-8").splitlines()[0])
    assert header["spec"]["task_set"] == "v3"
    assert header["tasks_sha256"] == P.tasks_subset_sha256("pilot", "v3")
    assert header["n_runs"] == 3 * len(PILOT)
    schemas = {json.loads(ln)["answer_schema"] for ln in (v3_run / "plan.jsonl").read_text(encoding="utf-8")
               .splitlines()[1:]}
    assert schemas == {t["answer_schema"] for t in PILOT}


def test_a_v2_spec_carries_no_task_set():
    """The plan id of a Study 1 plan must not move: a v2 spec has no task_set field."""
    spec = P.spec_from_flags(split="pilot", models="claude-haiku-5-5", conditions="A", efforts="medium", k=1,
                             budget_usd=1.0, limit=None, system_prompt_file="prompts/neutral.txt")
    assert "task_set" not in spec and P.task_set_of(spec) == "v2"


def test_every_v3_answer_is_scored_with_the_v3_scorer(v3_run):
    result = score.score_dir(v3_run, "pilot")
    rows = result["rows"]
    assert len(rows) == 3 * len(PILOT) and not result["unknown"]
    by_id = {t["id"]: t for t in PILOT}
    for r in rows:
        if not r["unparseable"] and not by_id[r["task_id"]]["expect_out_of_scope"]:
            assert r["false_abstention"] in (True, False, None)
    correct = [r for r in rows if r["correct"]]
    assert correct, "the fake answers some tasks right"
    und_tasks = {t["id"] for t in PILOT if t["undetermined"]}
    assert any(r["task_id"] in und_tasks and r["correct"] and r["abstention_correct"] for r in rows)
    with open(v3_run / "abstention.csv", encoding="utf-8") as fh:
        rates = list(csv.DictReader(fh))
    assert {r["condition"] for r in rates} == {"A", "B", "C"}


def test_a_correct_fake_answer_is_scored_correct_on_every_v3_form():
    from tsbench.run import fake_cli
    from tsbench.score import numeric

    for t in PILOT:
        ans = fake_cli.v3_answer_for(t, True, t["answer_schema"])
        assert numeric.score_v3(t, ans)["correct"] is True, t["id"]
        wrong = fake_cli.v3_answer_for(t, False, t["answer_schema"])
        assert numeric.score_v3(t, wrong)["correct"] is False, t["id"]
