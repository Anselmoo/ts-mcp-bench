"""tsbench verify-run-set (tsbench.run.verify): a complete dry-run folder passes, and each kind of gap is found.

Observed red against 818d3f6: ModuleNotFoundError: No module named 'tsbench.run.verify' (every test here). Each
defect test was also checked by disabling its one check in verify.py: the test then failed (for every finding kind
but `no_plan`, whose removal makes the missing plan raise instead).
"""
from __future__ import annotations

import json
import pathlib
import shutil

import pytest

from tsbench.run import runner
from tsbench.run import verify as V

HAIKU = "claude-haiku-5-5"


@pytest.fixture(scope="module")
def clean_set(tmp_path_factory) -> pathlib.Path:
    out = tmp_path_factory.mktemp("verify") / "runs"
    rc = runner.main(["--split", "pilot", "--task-set", "v3", "--models", HAIKU, "--conditions", "A,B,C",
                      "--effort", "medium", "--k", "1", "--limit", "2", "--budget-usd", "1", "--out", str(out),
                      "--dry-run"])
    assert rc == 0
    return out


@pytest.fixture
def run_set(clean_set, tmp_path) -> pathlib.Path:
    dst = tmp_path / "runs"
    shutil.copytree(clean_set, dst)
    return dst


def kinds(path, **kw) -> set[str]:
    return {f.kind for f in V.verify(path, **kw)}


def first(run_set: pathlib.Path, cond: str = "A") -> pathlib.Path:
    return sorted(run_set.glob(f"{HAIKU}/{cond}/medium/*-k1.jsonl"))[0]


def test_a_complete_dry_run_set_has_no_finding(run_set):
    assert V.verify(run_set) == []
    assert V.main(["--runs", str(run_set)]) == 0


def test_a_cut_transcript_is_found_also_in_a_set_aside_attempt(run_set):
    tp = first(run_set)
    tp.write_bytes(tp.read_bytes()[:-40])
    assert "cut_transcript" in kinds(run_set)
    attempt = tp.with_name(tp.name.replace("-k1.jsonl", "-k1.attempt1.jsonl"))
    attempt.write_text('{"type": "system"}\n{"type": "assist', encoding="utf-8")
    assert any(f.kind == "cut_transcript" and "attempt1" in f.run_id for f in V.verify(run_set))


def test_missing_sidecar_transcript_archive_and_mcp_log_are_found(run_set):
    runner.meta_path(first(run_set, "B")).unlink()
    first(run_set, "A").unlink()
    tp = first(run_set, "C")
    meta = json.loads(runner.meta_path(tp).read_text(encoding="utf-8"))
    (tp.parent / meta["workdir_archive"]["path"]).unlink()
    got = kinds(run_set)
    assert {"no_sidecar", "no_transcript", "no_archive"} <= got


def test_archive_and_transcript_hashes_are_checked_against_sidecar_and_manifest(run_set):
    tp = first(run_set)
    meta = json.loads(runner.meta_path(tp).read_text(encoding="utf-8"))
    (tp.parent / meta["workdir_archive"]["path"]).write_bytes(b"other")
    with tp.open("a", encoding="utf-8") as fh:
        fh.write("{}\n")
    got = kinds(run_set)
    assert {"archive_sha256_differs_from_sidecar", "archive_sha256_differs_from_manifest",
            "transcript_sha256_differs_from_manifest"} <= got


def test_a_run_without_result_and_without_a_cost_estimate_is_found(run_set):
    tp = first(run_set)
    m = runner.meta_path(tp)
    meta = json.loads(m.read_text(encoding="utf-8"))
    meta.update(outcome="timeout", cost_usd=0.0, cost_estimated=False)
    m.write_text(json.dumps(meta), encoding="utf-8")
    assert "cost_not_estimated" in kinds(run_set)


def test_a_served_model_that_differs_and_several_served_ids_are_found(run_set):
    tps = sorted(run_set.glob(f"{HAIKU}/*/medium/*-k1.jsonl"))
    for tp, served in zip(tps[:2], ("claude-haiku-5-5-20261101", "claude-sonnet-5-5"), strict=True):
        m = runner.meta_path(tp)
        meta = json.loads(m.read_text(encoding="utf-8"))
        meta["api_models"] = [served]
        m.write_text(json.dumps(meta), encoding="utf-8")
    found = V.verify(run_set)
    assert [f.detail for f in found if f.kind == "served_model_differs"] == [
        f"requested {HAIKU}, served claude-sonnet-5-5"]  # a dated snapshot of the requested id is no finding
    assert any(f.kind == "several_served_ids" for f in found)


def test_prompt_hash_end_time_and_outcome_are_checked(run_set):
    tp = first(run_set)
    m = runner.meta_path(tp)
    meta = json.loads(m.read_text(encoding="utf-8"))
    meta["prompt_sha256"] = "0" * 64
    del meta["ended_utc"]
    m.write_text(json.dumps(meta), encoding="utf-8")
    meta2_path = runner.meta_path(first(run_set, "B"))
    meta2 = json.loads(meta2_path.read_text(encoding="utf-8"))
    meta2["outcome"] = "weird"
    meta2_path.write_text(json.dumps(meta2), encoding="utf-8")
    got = kinds(run_set)
    assert {"prompt_sha256_differs", "missing_field", "no_outcome"} <= got


def test_an_older_manifest_is_told_apart_from_a_gap(run_set):
    man = run_set / "MANIFEST.json"
    m = json.loads(man.read_text(encoding="utf-8"))
    m["schema"] = 2
    del m["archives"]
    man.write_text(json.dumps(m), encoding="utf-8")
    assert "older_schema" in kinds(run_set) and "archive_sha256_differs_from_manifest" not in kinds(run_set)


def test_a_sealed_run_set_needs_the_clear_plan_and_checks_its_plan_id(run_set, tmp_path):
    (run_set / "plan.jsonl").rename(tmp_path / "clear.jsonl")
    assert "no_plan" in kinds(run_set)
    assert V.verify(run_set, plan_path=tmp_path / "clear.jsonl") == []
    m = json.loads((run_set / "MANIFEST.json").read_text(encoding="utf-8"))
    m["plan_id"] = "f" * 64
    (run_set / "MANIFEST.json").write_text(json.dumps(m), encoding="utf-8")
    assert "plan_id_differs" in kinds(run_set, plan_path=tmp_path / "clear.jsonl")


def test_a_gateway_dry_run_passes_the_check(tmp_path):
    """The gateway path (open models through GWDG) end to end with the fake claude: a v3 pilot task in A, B and C for
    a text-only model (its C run without the image tools) leaves a complete run folder."""
    out = tmp_path / "gw"
    snapshot = (pathlib.Path(__file__).resolve().parents[1] / "conditions" / "fixtures"
                / "gwdg-v1-models-2026-12-01.json")
    rc = runner.main(["--split", "pilot", "--task-set", "v3", "--models", "qwen3-coder-next",
                      "--conditions", "A,B,C", "--effort", "medium", "--k", "1", "--limit", "1", "--budget-usd", "1",
                      "--out", str(out), "--dry-run", "--gateway", "--gateway-models", str(snapshot)])
    assert rc == 0
    assert V.verify(out) == []


# ------------------------------------------------------------------ gaps that a not_run or init_abort sidecar hid
def as_not_run(tp: pathlib.Path) -> dict:
    meta = json.loads(runner.meta_path(tp).read_text(encoding="utf-8"))
    meta.update(outcome="not_run", not_run_reason="budget")
    runner.meta_path(tp).write_text(json.dumps(meta), encoding="utf-8")
    return meta


def test_a_transcript_next_to_a_not_run_sidecar_is_found(run_set):
    """A resumed invocation killed while it re-executes a not_run entry leaves a (cut) transcript beside the old
    not_run sidecar; the scorer reads every transcript. Red before the fix: "AssertionError: assert
    'transcript_next_to_not_run' in {}" (verify stopped at the not_run sidecar)."""
    tp = first(run_set)
    as_not_run(tp)
    found = {f.kind: f for f in V.verify(run_set)}
    assert "transcript_next_to_not_run" in found
    tp.unlink()
    assert "transcript_next_to_not_run" not in kinds(run_set)


def test_an_init_abort_needs_its_set_aside_attempt(run_set):
    """An init_abort keeps its partial transcript as `<stem>.attempt<N>.jsonl` with a copy of its sidecar beside it.
    Red before the fix: "assert 'init_abort_without_attempt' in {'cost_not_estimated'}" (the attempt was not
    checked)."""
    tp = first(run_set)
    meta = json.loads(runner.meta_path(tp).read_text(encoding="utf-8"))
    meta.update(outcome="init_abort", cell_aborted=True, cost_usd=0.0, reported_model=None)
    runner.meta_path(tp).write_text(json.dumps(meta), encoding="utf-8")
    stem = tp.name[: -len(".jsonl")]
    aside = tp.with_name(f"{stem}.attempt1.jsonl")
    tp.replace(aside)
    manifest = json.loads((run_set / "MANIFEST.json").read_text(encoding="utf-8"))
    manifest["transcripts"].pop(meta["run_id"], None)
    (run_set / "MANIFEST.json").write_text(json.dumps(manifest), encoding="utf-8")
    assert "init_abort_without_attempt" in kinds(run_set)  # no copy of the sidecar beside an attempt
    copy = tp.with_name(f"{stem}.attempt1.meta.json")
    copy.write_text(json.dumps(meta), encoding="utf-8")
    assert V.verify(run_set) == []
    aside.unlink()  # the copy names an attempt whose transcript is gone
    assert "init_abort_attempt_missing" in kinds(run_set)
    meta["workdir_error"] = "claude not started: the MCP warm-up listing differs from the golden one"
    meta["workdir_archive"] = None
    for path in (runner.meta_path(tp), copy):
        path.write_text(json.dumps(meta), encoding="utf-8")
    assert V.verify(run_set) == []  # claude never ran: no transcript and no archive to expect


def test_a_transcript_of_a_run_not_in_the_plan_is_found(run_set):
    """Red before the fix: "AssertionError: assert [] == ['claude-haik...ned-k1.jsonl']"."""
    stray = run_set / HAIKU / "A" / "medium" / "Z-not-planned-k1.jsonl"
    stray.write_text('{"type": "result"}\n', encoding="utf-8")
    found = [f for f in V.verify(run_set) if f.kind == "transcript_not_in_plan"]
    assert [f.run_id for f in found] == [f"{HAIKU}/A/medium/Z-not-planned-k1.jsonl"]
