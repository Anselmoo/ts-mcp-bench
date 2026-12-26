"""The outcome `not_run`: every plan entry that never starts (the rest of an invocation stopped by the init check, a
failed or not evaluable
sandbox probe, a budget, quota or API-error stop) gets a sidecar with `outcome: not_run` and its reason, so every entry
of the plan has a named outcome. A later `--resume` runs such an entry and replaces the sidecar; it is never counted
done or charged.

Dry runs with the fake claude (no model call); the private /tmp is off (tests/conftest.py).
"""
from __future__ import annotations

import json
import pathlib

from tsbench.run import runner

FLAGS = ["--split", "pilot", "--models", "claude-haiku-5-5", "--effort", "medium", "--k", "1", "--limit", "2",
         "--dry-run"]


def run(out: pathlib.Path, conds: str, budget: str, *extra: str) -> int:
    return runner.main([*FLAGS, "--conditions", conds, "--budget-usd", budget, "--out", str(out), *extra])


def sidecars(out: pathlib.Path) -> dict[str, dict]:
    return {str(p.relative_to(out))[: -len(".meta.json")]: json.loads(p.read_text(encoding="utf-8"))
            for p in sorted(out.glob("*/*/*/*.meta.json")) if ".attempt" not in p.name}


def test_the_rest_of_an_invocation_stopped_by_the_init_check_is_not_run(tmp_path, monkeypatch):
    """Observed red against 2933e6a: KeyError: 'not_run' (3 planned entries had no sidecar and no outcome)."""
    monkeypatch.setenv("FAKE_BAD_INIT", "1")
    out = tmp_path / "runs"
    assert run(out, "A,B,C", "1") == 1
    m = json.loads((out / "MANIFEST.json").read_text(encoding="utf-8"))
    assert m["outcomes"]["not_run"] == 5 and m["outcomes"]["init_abort"] == 1
    assert m["sidecars"] == m["counts"]["planned"] == 6
    not_run = {rid: s for rid, s in sidecars(out).items() if s["outcome"] == "not_run"}
    assert len(not_run) == 5 and {s["not_run_reason"] for s in not_run.values()} == {"init_abort_stop"}
    assert all(s["cost_usd"] == 0.0 and s["started_utc"] is None for s in not_run.values())
    assert {r["outcome"] for r in m["runs_without_result"]} == {"init_abort", "not_run"}
    assert not any((out / f"{rid}.jsonl").exists() for rid in not_run)


def test_a_budget_stop_leaves_not_run_entries_that_a_resume_runs(tmp_path, monkeypatch):
    """Observed red against 2933e6a: AssertionError: assert ({'result': 1} == {'not_run': 1, 'result': 1})."""
    monkeypatch.setenv("FAKE_COST_USD", "1.0")
    out = tmp_path / "runs"
    assert run(out, "A", "1") == runner.EX_TEMPFAIL  # after the first run the budget is spent
    m = json.loads((out / "MANIFEST.json").read_text(encoding="utf-8"))
    assert m["outcomes"] == {"not_run": 1, "result": 1} and m["stopped_by_budget"] is True
    first = sidecars(out)
    stopped = [rid for rid, s in first.items() if s["outcome"] == "not_run"]
    assert stopped and all(first[rid]["not_run_reason"] == "budget" for rid in stopped)
    assert m["sidecars"] == m["counts"]["planned"]
    # the resume runs them: not skipped, not charged before they run, sidecar replaced
    assert run(out, "A", "10", "--resume") == 0
    m2 = json.loads((out / "MANIFEST.json").read_text(encoding="utf-8"))
    assert m2["counts"]["done"] == len(stopped) and "not_run" not in m2["outcomes"]
    assert m2["total_cost_usd"] == 2.0  # one paid run before the stop, one after: the not_run entry cost nothing
    assert all(sidecars(out)[rid]["outcome"] == "result" for rid in stopped)
