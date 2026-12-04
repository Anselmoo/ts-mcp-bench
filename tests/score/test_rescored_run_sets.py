"""A run set made with an earlier version of task set v3 (same prompts, other references) goes through the whole
analysis once `tsbench score --rescore-current-tasks` has scored it: every reader then accepts it, the coverage page
and the figures included. Found by the analysis dry run on the Study 2 pilot and calibration.

Observed red against 12e901e: ValueError: ... was made with another task set than v3: tasks_sha256 differs (the
readers), AssertionError: assert ([]) for the coverage cells (the run set was skipped) and for the figure rows (they
read task set v2). The coverage page itself crashed on that empty table with IndexError: list index out of range.
"""
from __future__ import annotations

import json
import pathlib

import pytest

from tsbench.run import runner
from tsbench.score import score as S
from tsbench.tasks import load


@pytest.fixture(scope="module")
def old_set(tmp_path_factory) -> pathlib.Path:
    root = tmp_path_factory.mktemp("rescored") / "sets"
    out = root / "pilot"
    assert runner.main(["--split", "pilot", "--task-set", "v3", "--models", "claude-haiku-5-5", "--conditions",
                        "A,C", "--effort", "medium", "--k", "1", "--limit", "3", "--budget-usd", "1", "--out", str(out),
                        "--dry-run"]) == 0
    m = json.loads((out / "MANIFEST.json").read_text(encoding="utf-8"))
    m["tasks_sha256"] = "1" * 64  # made with an earlier version of the task set
    (out / "MANIFEST.json").write_text(json.dumps(m), encoding="utf-8")
    assert S.main(["--runs", str(out), "--rescore-current-tasks"]) == 0
    return root


def test_every_reader_accepts_a_run_set_scored_against_the_current_tasks(old_set):
    tasks = {t["id"]: t for t in load("pilot", "v3")}
    S.check_runs_match(old_set / "pilot", tasks, "v3", "pilot")  # no ValueError: rescored.json names both hashes
    from tsbench.stats.metrics import main as metrics_main
    assert metrics_main(["--runs", str(old_set / "pilot")]) == 0


def test_a_rescored_json_for_another_hash_is_no_licence(old_set, tmp_path):
    import shutil
    other = tmp_path / "pilot"
    shutil.copytree(old_set / "pilot", other)
    note = json.loads((other / "rescored.json").read_text(encoding="utf-8"))
    note["run_set_tasks_sha256"] = "2" * 64
    (other / "rescored.json").write_text(json.dumps(note), encoding="utf-8")
    with pytest.raises(ValueError, match="tasks_sha256 differs"):
        S.check_runs_match(other, {t["id"]: t for t in load("pilot", "v3")}, "v3", "pilot")


def test_the_coverage_page_of_such_a_set_has_its_cells_and_an_empty_one_does_not_crash(old_set, tmp_path):
    from tsbench.report import coverage
    cov = coverage.coverage([old_set / "pilot"], k=1)
    assert cov["cells"] and not cov["skipped_run_sets"]
    empty = {**cov, "cells": [], "tasks": []}
    assert "No cells" in coverage.context(empty)["summary"]


def test_the_figures_read_the_task_set_of_the_run_set(old_set):
    from tsbench.figures import data
    rs = data.load_runset(old_set / "pilot")
    assert rs.rows and {r["task_id"] for r in rs.rows} <= {t["id"] for t in load("pilot", "v3")}
