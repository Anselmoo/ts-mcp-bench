"""The effort a run sent (`effort_used`) next to the effort its plan requested (`effort`), through every Study 2 place
that shows or groups by effort: scores.csv, `analyze effort` and the report's run tables.

The case is a gateway DeepSeek V4.1 run: the plan requests `medium`, the effort rule sends `high` (the model answers
medium with HTTP 400), the run folder and run id keep `medium`.

Red before the fix: `KeyError: 'effort_used'` (score_row, the scores.csv rows, analyze effort's runs.csv, the gallery
run), `AssertionError: assert 'medium (sent high)' in '<!doctype html>...'` (views index). The `stats families` case is
in tests/stats/test_families.py.
"""
from __future__ import annotations

import csv
import json

from tsbench.score import extract
from tsbench.score import score as score_mod
from tsbench.tasks import load

DEEPSEEK = "deepseek-v4.1-flash-1017"
HAIKU = "claude-haiku-5-5"
NOTE = ("--effort high sent (requested medium); the stream events do not confirm that the model applied it, so "
        "effort_applied is null.")


def _task():
    return next(t for t in load("pilot", "v3") if t["answer_schema"] == "interval_v3")


def _run(root, model, effort, task, sent=None, argv=True):
    """A finished run of `task` under `root/<model>/C/<effort>/`, with a gateway-style sidecar whose argv carries
    `--effort <sent>` (`argv=False`: a sidecar without argv)."""
    p = root / model / "C" / effort / f"{task['id']}-k1.jsonl"
    p.parent.mkdir(parents=True, exist_ok=True)
    ref = task["reference"]["Dq"]
    answer = {"Dq": {"low": ref - 1, "high": ref + 1}, "B": None, "C": None, "out_of_scope": False, "reason": "x"}
    events = [{"type": "system", "subtype": "init", "model": model},
              {"type": "result", "subtype": "success", "is_error": False, "result": "", "num_turns": 2,
               "total_cost_usd": 0.01, "duration_ms": 1000, "duration_api_ms": 900,
               "usage": {"input_tokens": 1, "output_tokens": 2}, "structured_output": answer}]
    p.write_text("".join(json.dumps(e) + "\n" for e in events), encoding="utf-8")
    meta = {"run_id": f"{model}/C/{effort}/{task['id']}-k1", "model": model, "condition": "C", "effort": effort,
            "task_id": task["id"], "k": 1, "outcome": "result", "flags": [], "effort_applied": None,
            "effort_note": NOTE}
    if argv:
        meta["argv"] = ["claude", "-p", "--model", model, "--effort", sent or effort, "--output-format", "stream-json"]
    p.with_name(p.name[: -len(".jsonl")] + ".meta.json").write_text(json.dumps(meta), encoding="utf-8")
    return p


def test_score_row_has_the_effort_sent_from_the_sidecar_argv(tmp_path):
    t = _task()
    p = _run(tmp_path, DEEPSEEK, "medium", t, sent="high")
    row, _ = score_mod.score_row(t, extract.read_transcript(p), p)
    assert row["effort"] == "medium" and row["effort_used"] == "high"
    assert "effort_used" in score_mod.SCORE_COLUMNS


def test_without_argv_the_plan_record_names_the_effort_sent(tmp_path):
    t = _task()
    p = _run(tmp_path / "runs", DEEPSEEK, "medium", t, argv=False)
    rid = f"{DEEPSEEK}/C/medium/{t['id']}-k1"
    (tmp_path / "runs" / "plan.jsonl").write_text(
        json.dumps({"kind": "header"}) + "\n"
        + json.dumps({"kind": "run", "run_id": rid, "model": DEEPSEEK, "effort": "medium", "effort_used": "high"})
        + "\n", encoding="utf-8")
    row, _ = score_mod.score_row(t, extract.read_transcript(p), p)
    assert row["effort_used"] == "high"


def test_a_run_the_rule_does_not_touch_sent_what_was_requested(tmp_path):
    t = _task()
    p = _run(tmp_path, HAIKU, "medium", t, argv=False)
    row, _ = score_mod.score_row(t, extract.read_transcript(p), p)
    assert row["effort_used"] == "medium"
    assert score_mod.effort_shown("medium", "medium") == "medium"
    assert score_mod.effort_shown("medium", "high") == "medium (sent high)"


def test_scores_csv_has_the_column(tmp_path):
    t = _task()
    runs = tmp_path / "runs"
    _run(runs, DEEPSEEK, "medium", t, sent="high")
    score_mod.score_dir(runs, split="pilot", version="v3")
    with open(runs / "scores.csv", newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    assert [(r["effort"], r["effort_used"]) for r in rows] == [("medium", "high")]


def test_analyze_effort_shows_requested_and_sent(tmp_path):
    from tsbench.analyze import effort

    t = _task()
    runs, out = tmp_path / "runs", tmp_path / "out"
    _run(runs, DEEPSEEK, "medium", t, sent="high")
    _run(runs, HAIKU, "medium", t)
    score_mod.score_dir(runs, split="pilot", version="v3")
    assert effort.main(["--runs", str(runs), "--out", str(out)]) == 0
    with open(out / "runs.csv", newline="", encoding="utf-8") as fh:
        runs_rows = {r["model"]: r for r in csv.DictReader(fh)}
    assert (runs_rows[DEEPSEEK]["effort"], runs_rows[DEEPSEEK]["effort_used"]) == ("medium", "high")
    assert runs_rows[HAIKU]["effort_used"] == "medium"
    for name in ("by_group.csv", "tasks.csv"):
        with open(out / name, newline="", encoding="utf-8") as fh:
            got = {r["model"]: (r["effort"], r["effort_used"]) for r in csv.DictReader(fh)}
        assert got == {DEEPSEEK: ("medium", "high"), HAIKU: ("medium", "medium")}, name


def test_the_views_index_and_page_show_requested_and_sent(tmp_path):
    from tsbench.report import views

    t = _task()
    runs = tmp_path / "runs"
    _run(runs, DEEPSEEK, "medium", t, sent="high")
    _run(runs, HAIKU, "medium", t)
    views.render_dir(runs)
    index = (runs / "views" / "INDEX.html").read_text(encoding="utf-8")
    assert "medium (sent high)" in index
    page = (runs / "views" / DEEPSEEK / "C" / "medium" / f"{t['id']}-k1.html").read_text(encoding="utf-8")
    assert "effort sent" in page and "high" in page
    haiku = (runs / "views" / HAIKU / "C" / "medium" / f"{t['id']}-k1.html").read_text(encoding="utf-8")
    assert "effort sent" not in haiku


def test_the_gallery_card_shows_requested_and_sent(tmp_path):
    from tsbench.report import gallery

    t = _task()
    runs = tmp_path / "runs"
    _run(runs, DEEPSEEK, "medium", t, sent="high")
    (run,) = gallery.collect_runs([runs])
    assert run["effort"] == "medium" and run["effort_used"] == "high"
    assert gallery._head(run, tmp_path)["effort"] == "medium (sent high)"
