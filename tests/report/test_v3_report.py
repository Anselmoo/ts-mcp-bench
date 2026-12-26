"""The report stage reads the task set a run set was planned with: a v3 run set is compared, viewed and measured
against task set v3, a v2 run set against v2 (dry runs with the fake claude, no model call).

Observed red against cb5474f: AssertionError: assert 0 == 81 (comparison.collect found no run of the v3 run set,
since it looked the tasks up in task set v2).
"""
from __future__ import annotations

import pytest

from tsbench.report import base, comparison
from tsbench.run import runner
from tsbench.tasks import load


@pytest.fixture(scope="module")
def v3_runs(tmp_path_factory):
    out = tmp_path_factory.mktemp("v3report") / "runs"
    assert runner.main(["--split", "pilot", "--task-set", "v3", "--models", "claude-haiku-5-5", "--effort", "medium",
                        "--conditions", "A,B,C", "--k", "1", "--budget-usd", "100", "--dry-run",
                        "--out", str(out)]) == 0
    return out


def test_the_tasks_of_a_run_set_come_from_its_plan(v3_runs):
    assert set(base.tasks_of_runs(v3_runs)) == {t["id"] for t in load("pilot", "v3")}


def test_the_comparison_finds_every_run_of_a_v3_run_set(v3_runs):
    data = comparison.collect([v3_runs])
    assert len(data["runs"]) == 81
    assert {r["cond"] for r in data["runs"]} == {"A", "B", "C"}
    assert sum(r["evaluable"] for r in data["runs"]) == 81


def test_the_coverage_table_counts_the_runs_of_a_v3_run_set(v3_runs):
    """Observed red against cb5474f: AssertionError: assert set() == {'S2-P-K1_anc...ture-01', ...} (every v3 run set
    was skipped; the CLI then failed with IndexError: list index out of range)."""
    from tsbench.report import coverage

    cov = coverage.coverage([v3_runs], k=1)
    assert {c["task"] for c in cov["cells"]} == {t["id"] for t in load("pilot", "v3")}
    assert not cov["skipped_run_sets"]


def test_explain_refuses_a_v3_confirmatory_id_before_any_task_is_loaded(tmp_path, monkeypatch):
    """Observed red against cb5474f: Failed: a task was loaded (an S2-C- id passed the C- guard)."""
    import tsbench.tasks
    from tsbench.report import explain

    monkeypatch.setattr(tsbench.tasks, "load", lambda *a, **k: pytest.fail("a task was loaded"))
    path = tmp_path / "runs" / "m" / "A" / "medium" / "S2-C-K1_anchor-01-k1.jsonl"
    with pytest.raises(explain.Refusal):
        explain.load_pilot_task("S2-C-K1_anchor-01", path)
