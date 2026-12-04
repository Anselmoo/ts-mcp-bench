"""An init mismatch (a wrong tool list, an MCP server that did not connect) is retried on the same run, up to
`runner.INIT_ATTEMPTS` times; claude sends no API request before its init event, so a retry costs nothing. Only when
every attempt fails does the runner stop, and then it stops the whole invocation, not one model x condition x effort
cell: the rest of the plan is `not_run` with the reason `init_abort_stop`, and `--resume` continues in the seeded order
of the plan instead of running an aborted cell as one late contiguous block.

Dry runs with the fake claude or a stubbed `execute_with_retries` (no model call); the private /tmp is off
(tests/conftest.py).
"""
from __future__ import annotations

import json
import pathlib

import pytest

from tsbench import plan as plan_mod
from tsbench.run import runner

HAIKU = "claude-haiku-5-5"


@pytest.fixture(autouse=True)
def fake_venv(monkeypatch, tmp_path_factory):
    d = tmp_path_factory.getbasetemp() / "fake-venv-B-init-retry"
    (d / "bin").mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("TSBENCH_B_VENV", str(d))


def dry(out: pathlib.Path, *extra: str, conds: str = "A,C", limit: int = 2) -> int:
    return runner.main(["--split", "pilot", "--models", HAIKU, "--conditions", conds, "--effort", "medium", "--k", "1",
                        "--budget-usd", "10", "--out", str(out), "--dry-run", "--limit", str(limit), *extra])


def read(path: pathlib.Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def init_mismatch(call) -> runner.Outcome:
    init = {"type": "system", "subtype": "init", "model": call["model"], "tools": [], "mcp_servers": [
        {"name": "tanabesugano", "status": "failed"}]}
    return runner.Outcome(events=[init], init=init, mismatches=["mcp server tanabesugano status failed"], result=None,
                          exit_code=None, wall_s=0.1, stderr_tail="", timed_out=False, init_aborted=True,
                          init_seen=True)


def answered(call) -> runner.Outcome:
    init = {"type": "system", "subtype": "init", "model": call["model"]}
    res = {"type": "result", "is_error": False, "total_cost_usd": 0.0}
    return runner.Outcome(events=[init, res], init=init, mismatches=[], result=res, exit_code=0, wall_s=0.1,
                          stderr_tail="", timed_out=False, init_aborted=False, init_seen=True)


def stub(monkeypatch, outcomes) -> list[dict]:
    """`execute_with_retries` returns the next of `outcomes(call)` per call; each call is recorded."""
    calls: list[dict] = []

    def fake(argv, prompt, env, transcript, cond, model, *, timeout_s, disallowed, **kw):
        transcript = pathlib.Path(transcript)
        transcript.parent.mkdir(parents=True, exist_ok=True)
        transcript.write_text(json.dumps({"type": "system", "subtype": "init"}) + "\n", encoding="utf-8")
        call = {"model": model, "run": "/".join(transcript.parts[-4:])}
        calls.append(call)
        return outcomes(call), []

    monkeypatch.setattr(runner, "execute_with_retries", fake)
    return calls


def test_one_init_mismatch_is_retried_and_the_run_goes_on(tmp_path, monkeypatch):
    """Red before the fix: the first mismatch aborted the cell ("assert 1 == 0", the exit status of an aborted cell)."""
    seen = iter([init_mismatch, answered])
    stub(monkeypatch, lambda call: next(seen, answered)(call))
    out = tmp_path / "runs"
    assert dry(out) == 0
    plan = plan_mod.load_plan(out / plan_mod.PLAN_NAME)
    first = plan.runs[0]
    tp = runner.transcript_path(out, first["model"], first["condition"], first["effort"], first["task_id"], 1)
    meta = read(runner.meta_path(tp))
    assert meta["outcome"] == "result" and meta["cell_aborted"] is False
    (retry,) = meta["init_retries"]
    assert retry["attempt"] == 1 and retry["mismatches"] == ["mcp server tanabesugano status failed"]
    assert retry["kept_as"] == tp.name[: -len(".jsonl")] + ".attempt1.jsonl"
    aside = read(tp.with_name(tp.name[: -len(".jsonl")] + ".attempt1.meta.json"))
    assert aside["outcome"] == "init_abort" and aside["init_retry"] == 1 and aside["cost_usd"] == 0.0
    m = read(out / "MANIFEST.json")
    assert m["init_retries"] == [{"run_id": first["run_id"], "retries": 1}]
    assert m["counts"]["done"] == len(plan.runs) and m["stop"] is None


def test_three_init_mismatches_stop_the_whole_invocation(tmp_path, monkeypatch, capsys):
    """Red before the fix: "AttributeError: module 'tsbench.run.runner' has no attribute 'INIT_ATTEMPTS'"; the
    invocation had made one call for the first run, aborted its cell only, and gone on with the other condition."""
    calls = stub(monkeypatch, init_mismatch)
    out = tmp_path / "runs"
    assert dry(out) == 1
    plan = plan_mod.load_plan(out / plan_mod.PLAN_NAME)
    first = plan.runs[0]
    assert len(calls) == runner.INIT_ATTEMPTS == 3 and {c["run"] for c in calls} == {
        f"{first['model']}/{first['condition']}/medium/{first['task_id']}-k1.jsonl"}
    m = read(out / "MANIFEST.json")
    assert m["stop"]["reason"] == "init_abort" and m["stop"]["run_id"] == first["run_id"]
    assert m["stop"]["after_runs"] == 3 and m["finished"] is True
    assert m["counts"]["not_run_init_abort"] == len(plan.runs) - 1
    for r in plan.runs[1:]:  # every other entry, whatever its cell
        tp = runner.transcript_path(out, r["model"], r["condition"], r["effort"], r["task_id"], 1)
        assert read(runner.meta_path(tp))["not_run_reason"] == "init_abort_stop"
    tp = runner.transcript_path(out, first["model"], first["condition"], "medium", first["task_id"], 1)
    meta = read(runner.meta_path(tp))
    assert meta["outcome"] == "init_abort" and len(meta["init_retries"]) == 2
    assert sorted(p.name for p in tp.parent.glob("*.attempt*.jsonl")) == [
        f"{first['task_id']}-k1.attempt{n}.jsonl" for n in (1, 2, 3)]
    assert m["init_retries"] == [{"run_id": first["run_id"], "retries": 2}]
    err = capsys.readouterr().err
    assert f"init mismatch for {first['run_id']} (attempt 1 of 3)" in err
    assert f"STOP: {first['run_id']} failed its init check 3 times" in err


def test_a_resume_after_an_init_stop_keeps_the_seeded_order(tmp_path, monkeypatch):
    """The resumed invocation starts with the run that stopped the first one and then follows the plan order, so no
    condition is run as one late block."""
    stub(monkeypatch, init_mismatch)
    out = tmp_path / "runs"
    assert dry(out, limit=3) == 1
    calls = stub(monkeypatch, answered)
    assert dry(out, "--resume", limit=3) == 0
    plan = plan_mod.load_plan(out / plan_mod.PLAN_NAME)
    assert [c["run"] for c in calls] == [f"{r['model']}/{r['condition']}/medium/{r['task_id']}-k1.jsonl"
                                         for r in plan.runs]


def test_the_fake_claude_with_a_bad_init_stops_after_three_attempts(tmp_path, monkeypatch):
    monkeypatch.setenv("FAKE_BAD_INIT", "1")
    out = tmp_path / "runs"
    assert dry(out, conds="A", limit=2) == 1
    m = read(out / "MANIFEST.json")
    assert m["outcomes"] == {"init_abort": 1, "not_run": 1}
    assert m["aborted_cells"][0]["condition"] == "A"


def test_a_warm_up_listing_that_differs_from_the_golden_one_is_an_init_mismatch(tmp_path, monkeypatch):
    """Condition C: the warm-up's tools/list listing must have the golden listing sha256; when it does not, claude is
    not started and the attempt is an init mismatch, retried and then stopping the invocation like any other. Red before
    the fix: claude was started anyway and the invocation finished ("AssertionError: assert 0 == 1")."""
    monkeypatch.setattr(plan_mod, "condition_order", lambda conds, *a: list(conds))
    warmups: list[int] = []

    def warm(session, env):
        warmups.append(1)
        return {"attempts": [{"s": 0.1, "tools": 22}], "ok": True, "limit_s": 10.0,
                "server": {"name": "tanabesugano", "version": "2.1.0"}, "listing_sha256": "1" * 64,
                "golden_listing_sha256": "2" * 64, "golden_file_sha256": "3" * 64, "listing_matches": False,
                "listing_problems": ["tool ts_fit_spectrum differs in input_schema"]}

    monkeypatch.setattr(runner, "warm_mcp", warm)
    calls = stub(monkeypatch, answered)
    out = tmp_path / "runs"
    assert dry(out, conds="C", limit=2) == 1
    assert calls == [] and len(warmups) == 3
    plan = plan_mod.load_plan(out / plan_mod.PLAN_NAME)
    first = plan.runs[0]
    tp = runner.transcript_path(out, first["model"], "C", "medium", first["task_id"], 1)
    meta = read(runner.meta_path(tp))
    assert meta["outcome"] == "init_abort" and meta["cost_usd"] == 0.0 and not tp.exists()
    assert meta["init_mismatches"] == [
        "MCP tools/list before the run: listing sha256 1111111111111111 differs from the golden "
        "2222222222222222 (tool ts_fit_spectrum differs in input_schema)"]
    assert meta["mcp_warmup"]["server"] == {"name": "tanabesugano", "version": "2.1.0"}
    # every attempt keeps its sidecar, the last one as the copy of the run's sidecar
    assert len(list(tp.parent.glob("*.attempt*.meta.json"))) == 3
    assert read(out / "MANIFEST.json")["stop"]["reason"] == "init_abort"


# ------------------------------------------------------------------ reruns per model x condition
def write_attempt(tp: pathlib.Path, n: int, *, last: dict | None = None, meta: dict | None = None) -> None:
    stem = tp.name[: -len(".jsonl")]
    if last is not None:
        tp.with_name(f"{stem}.attempt{n}.jsonl").write_text(
            json.dumps({"type": "system", "subtype": "init"}) + "\n" + json.dumps(last) + "\n", encoding="utf-8")
    if meta is not None:
        tp.with_name(f"{stem}.attempt{n}.meta.json").write_text(json.dumps(meta), encoding="utf-8")


def test_reruns_are_counted_per_model_and_condition_by_their_cause(tmp_path):
    """Every set-aside attempt is one rerun, named by its cause: `init_retry` (its sidecar says init_abort),
    `rate_limited`, `api_error` and `error_zero_cost` (its result event), `no_result` and `spawn_failed` (its
    sidecar), and `crash` (no result event and no sidecar: the invocation died). Red before the fix:
    "AttributeError: module 'tsbench.run.runner' has no attribute 'rerun_counts'"."""
    plan = [{"model": HAIKU, "condition": c, "effort": "medium", "task_id": t, "k": 1}
            for c in ("A", "C") for t in ("t1", "t2")]
    tp = {(r["condition"], r["task_id"]): runner.transcript_path(tmp_path, HAIKU, r["condition"], "medium",
                                                                  r["task_id"], 1) for r in plan}
    for p in tp.values():
        p.parent.mkdir(parents=True, exist_ok=True)
    write_attempt(tp["C", "t1"], 1, meta={"outcome": "init_abort"})  # claude not started: a sidecar only
    write_attempt(tp["C", "t1"], 2, last={"type": "system"}, meta={"outcome": "init_abort"})
    write_attempt(tp["C", "t1"], 3, last={"type": "result", "is_error": True, "api_error_status": 429,
                                          "result": "API Error: 429"})
    write_attempt(tp["C", "t2"], 1, last={"type": "result", "is_error": True, "api_error_status": 500,
                                          "total_cost_usd": 0.1, "result": "API Error: 500"})
    write_attempt(tp["C", "t2"], 2, last={"type": "assistant"})  # cut by a crash: no result, no sidecar
    write_attempt(tp["A", "t1"], 1, last={"type": "assistant"}, meta={"outcome": "no_result"})
    write_attempt(tp["A", "t2"], 1, last={"type": "result", "is_error": True, "total_cost_usd": 0})
    write_attempt(tp["A", "t2"], 2, meta={"outcome": "spawn_failed"})
    assert runner.rerun_counts(tmp_path, plan) == {HAIKU: {
        "A": {"error_zero_cost": 1, "no_result": 1, "spawn_failed": 1},
        "C": {"api_error": 1, "crash": 1, "init_retry": 2, "rate_limited": 1}}}


def test_the_manifest_reports_the_reruns(tmp_path, monkeypatch):
    seen = iter([init_mismatch, answered])
    stub(monkeypatch, lambda call: next(seen, answered)(call))
    out = tmp_path / "runs"
    assert dry(out) == 0
    first = plan_mod.load_plan(out / plan_mod.PLAN_NAME).runs[0]
    assert read(out / "MANIFEST.json")["reruns"] == {HAIKU: {first["condition"]: {"init_retry": 1}}}
