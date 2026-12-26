"""The cost scores.csv reports per run (`cost_usd`, `cost_estimated`) and the cost of the attempts of that run that a
retry or a resume set aside (`attempts_cost_usd`, `core.pricing.attempts_cost`): the same amounts the runner books,
so that the sum of the column and any total the scorer writes agree with the run set's own total."""
from __future__ import annotations

import json

import pytest

from tsbench.core import pricing
from tsbench.score import extract
from tsbench.score import score as score_mod

TASK = {"id": "T-fit", "class": "K1_anchor", "answer_schema": "fit_v3", "split": "pilot", "prompt": "x",
        "d_count": 3, "bands_cm1": [17400.0, 24600.0], "tolerance_reason": "fixture", "oracle_sha256": "0" * 64,
        "band_source": "fixture", "expect_out_of_scope": False, "geometry": "Oh", "required": ["Dq", "B"],
        "undetermined": [], "reference": {"Dq": 1740.0, "B": 728.6, "C": None},
        "tolerance": {"Dq": 0.02, "B": 0.05, "C": None}}
# 1000 input tokens of Haiku: 0.1 x 1000 / 1e6 = 0.0001 USD at the pinned table
USAGE = {"input_tokens": 1000, "cache_creation_input_tokens": 0, "cache_read_input_tokens": 0, "output_tokens": 0}
ASSISTANT = {"type": "assistant", "message": {"id": "m1", "usage": USAGE, "content": []}}


def _timeout(tmp_path, sidecar: dict | None):
    path = tmp_path / "claude-haiku-5-5" / "A" / "medium" / "T-fit-k1.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(ASSISTANT) + "\n", encoding="utf-8")
    if sidecar is not None:
        path.with_name("T-fit-k1.meta.json").write_text(json.dumps(sidecar), encoding="utf-8")
    return path


def test_a_booked_per_call_cap_is_the_cost_of_the_timeout(tmp_path):
    """The sidecar booked the per-call cap (0.5, not an estimate): that is what the run set counted, so scores.csv
    reports it too, not the transcript estimate.

    Red before the fix: assert (0.0001 == 0.5 ± 5.0e-07 (the estimate was reported).
    """
    path = _timeout(tmp_path, {"outcome": "timeout", "cost_usd": 0.5, "cost_estimated": False})
    row, _ = score_mod.score_row(TASK, extract.read_transcript(path), path)
    assert row["cost_usd"] == pytest.approx(0.5) and row["cost_estimated"] is False


def test_a_booked_estimate_is_the_cost_of_the_timeout(tmp_path):
    """The sidecar booked an estimate (cost_estimated true): it is reported as booked, flagged estimated."""
    path = _timeout(tmp_path, {"outcome": "timeout", "cost_usd": 0.25, "cost_estimated": True})
    row, _ = score_mod.score_row(TASK, extract.read_transcript(path), path)
    assert row["cost_usd"] == pytest.approx(0.25) and row["cost_estimated"] is True


@pytest.mark.parametrize("sidecar", [{"outcome": "timeout", "cost_usd": 0.0}, None], ids=["legacy-zero", "none"])
def test_a_legacy_zero_or_no_sidecar_uses_the_transcript_estimate(tmp_path, sidecar):
    """A timeout booked at 0.0 without `cost_estimated` (before estimates existed), or one without a sidecar: the
    transcript estimate, flagged `cost_estimated`."""
    path = _timeout(tmp_path, sidecar)
    row, _ = score_mod.score_row(TASK, extract.read_transcript(path), path)
    assert row["cost_usd"] == pytest.approx(0.0001, abs=1e-12) and row["cost_estimated"] is True


def _attempt(folder, n: int, events: list[dict], sidecar: dict | None = None):
    p = folder / f"T-fit-k1.attempt{n}.jsonl"
    p.write_text("".join(json.dumps(e) + "\n" for e in events), encoding="utf-8")
    if sidecar is not None:
        (folder / f"T-fit-k1.attempt{n}.meta.json").write_text(json.dumps(sidecar), encoding="utf-8")
    return p


def test_the_cost_of_set_aside_attempts(tmp_path):
    """Four set-aside attempts: an HTTP 429 (0, its price is no charge), a paid 500 (0.02 as reported), a timeout whose
    sidecar booked an estimate of 0.03, and one cut by a restart without a sidecar (its estimate, 0.0001). A file that
    is no attempt (`attemptX`) is not read. Total 0.0501, in `attempts_cost_usd` of the run's row.

    Red before the fix: AttributeError: module 'tsbench.core.pricing' has no attribute 'attempts_cost'.
    """
    path = _timeout(tmp_path, {"outcome": "result"})
    path.write_text(json.dumps({"type": "result", "subtype": "success", "is_error": False, "total_cost_usd": 0.1,
                                "structured_output": {"Dq": 1740.0, "B": 728.6, "C": None, "out_of_scope": False,
                                                      "reason": "x"}}) + "\n", encoding="utf-8")
    folder = path.parent
    _attempt(folder, 1, [{"type": "result", "is_error": True, "api_error_status": 429, "total_cost_usd": 0.07,
                          "result": "API Error: 429"}])
    _attempt(folder, 2, [{"type": "result", "is_error": True, "api_error_status": 500, "total_cost_usd": 0.02,
                          "result": "API Error: 500"}])
    _attempt(folder, 3, [ASSISTANT], {"cost_usd": 0.03, "cost_estimated": True})
    _attempt(folder, 4, [ASSISTANT])
    (folder / "T-fit-k1.attemptX.jsonl").write_text(json.dumps(ASSISTANT) + "\n", encoding="utf-8")
    assert pricing.attempts_cost(path, "claude-haiku-5-5") == pytest.approx(0.0501, abs=1e-12)
    row, _ = score_mod.score_row(TASK, extract.read_transcript(path), path)
    assert row["cost_usd"] == pytest.approx(0.1) and row["attempts_cost_usd"] == pytest.approx(0.0501, abs=1e-12)
    assert "attempts_cost_usd" in score_mod.SCORE_COLUMNS


def test_the_summary_total_is_the_sum_of_the_cost_columns():
    """The cost the scorer prints is the sum of `cost_usd` and `attempts_cost_usd` over every scored row (not
    evaluable runs included: they were paid), so it cannot differ from scores.csv.

    Red before the fix: StopIteration (no cost line).
    """
    rows = [{"model": "m", "condition": "A", "effort": "medium", "evaluable": True, "correct": True,
             "unparseable": False, "has_result": True, "not_evaluable_reason": "", "cost_usd": 0.25,
             "attempts_cost_usd": 0.0},
            {"model": "m", "condition": "A", "effort": "medium", "evaluable": False, "correct": False,
             "unparseable": False, "has_result": True, "not_evaluable_reason": "api_error", "cost_usd": 0.5,
             "attempts_cost_usd": 0.125},
            {"model": "m", "condition": "A", "effort": "medium", "evaluable": True, "correct": False,
             "unparseable": False, "has_result": False, "not_evaluable_reason": "", "cost_usd": None,
             "attempts_cost_usd": 0.0}]
    lines = score_mod.summary_lines({"rows": rows, "unknown": []})
    line = next(ln for ln in lines if ln.startswith("cost (USD)"))
    assert line == "cost (USD): runs 0.750000 + set-aside attempts 0.125000 = 0.875000"


def _answered(tmp_path, gateway: bool | None):
    root = tmp_path / ("gw" if gateway else "direct")
    path = root / "qwen3.8-27b" / "A" / "medium" / "T-fit-k1.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"type": "result", "subtype": "success", "is_error": False, "total_cost_usd": 0.1,
                                "usage": USAGE, "structured_output": {"Dq": 1740.0, "B": 728.6, "C": None,
                                                                      "out_of_scope": False, "reason": "x"}}) + "\n",
                    encoding="utf-8")
    if gateway is not None:
        (root / "MANIFEST.json").write_text(json.dumps({"args": {"gateway": gateway}}), encoding="utf-8")
    return path


def test_a_gateway_run_reports_no_usd_cost_but_keeps_the_cli_estimate_and_the_verdict(tmp_path):
    """A gateway run is not paid in USD: `cost_usd` (and `attempts_cost_usd`) are empty, the figure Claude Code prints
    at Anthropic prices is kept as `cli_cost_estimate_usd`, the tokens and the verdict are those of a direct run, and
    the console says so instead of a USD total.

    Red before the fix: assert (0.1 is None)"""
    gw = _answered(tmp_path, True)
    direct = _answered(tmp_path, False)
    row_gw, _ = score_mod.score_row(TASK, extract.read_transcript(gw), gw)
    row_direct, _ = score_mod.score_row(TASK, extract.read_transcript(direct), direct)
    assert row_gw["cost_usd"] is None and row_gw["attempts_cost_usd"] is None
    assert row_gw["cli_cost_estimate_usd"] == pytest.approx(0.1)
    assert row_direct["cost_usd"] == pytest.approx(0.1) and row_direct["cli_cost_estimate_usd"] == pytest.approx(0.1)
    same = {k: v for k, v in row_gw.items() if k not in ("cost_usd", "attempts_cost_usd")}
    assert same == {k: v for k, v in row_direct.items() if k not in ("cost_usd", "attempts_cost_usd")}
    assert row_gw["correct"] is True and row_gw["input_tokens"] == 1000
    assert "cli_cost_estimate_usd" in score_mod.SCORE_COLUMNS
    lines = score_mod.summary_lines({"rows": [row_gw], "unknown": [], "gateway": True})
    assert "cost: not counted in USD (gateway)" in lines
    assert not any(ln.startswith("cost (USD)") for ln in lines)


def test_score_dir_of_a_gateway_run_set_writes_an_empty_cost(tmp_path):
    gw = _answered(tmp_path, True)
    runs = gw.parents[3]
    monkey_tasks = {"T-fit": TASK}
    import csv

    from tsbench import tasks as tasks_mod
    orig = tasks_mod.load
    try:
        tasks_mod.load = lambda split, version=None: list(monkey_tasks.values())
        got = score_mod.score_dir(runs, version="v3")
    finally:
        tasks_mod.load = orig
    assert got["gateway"] is True
    (row,) = list(csv.DictReader((runs / "scores.csv").open(encoding="utf-8")))
    assert row["cost_usd"] == "" and row["attempts_cost_usd"] == "" and float(row["cli_cost_estimate_usd"]) == 0.1
    assert row["correct"] == "True"
