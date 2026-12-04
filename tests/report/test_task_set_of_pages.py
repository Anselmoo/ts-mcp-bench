"""Every report page and analyzer reads the tasks of the task set its run sets were planned with (task set v3 for
Study 2), not the default v2 split.

Red before the fix: `dashboard.load_tasks("pilot", [run_set])` raised TypeError (it took no run sets) and returned
the 50 Study 1 pilot tasks of v2; `report full` on the Study 2 pilot and calibration rendered "pilot split · 0 tasks ·
0 classes ... 0 runs"; `analyze.common.load_tasks` and `gallery.tasks_of` read v2 as well (TypeError for the extra
argument).
"""
from __future__ import annotations

import json

import pytest

from tsbench.analyze import common
from tsbench.report import base, dashboard, gallery
from tsbench.tasks import load

V3_PILOT = {t["id"] for t in load("pilot", "v3")}


def _run_set(tmp_path, name, task_set):
    d = tmp_path / name
    d.mkdir()
    (d / "plan.jsonl").write_text(json.dumps({"spec": {"task_set": task_set, "split": "pilot"}}) + "\n",
                                  encoding="utf-8")
    return d


def test_the_dashboard_and_the_full_report_read_the_run_sets_task_set(tmp_path):
    d = _run_set(tmp_path, "pilot", "v3")
    assert set(dashboard.load_tasks("pilot", [d])) == V3_PILOT
    assert set(dashboard.load_tasks("pilot")) == set(base.split_tasks("pilot"))  # no run set: the Study 1 split


def test_the_gallery_and_the_analyzers_read_it_too(tmp_path):
    d = _run_set(tmp_path, "pilot", "v3")
    assert set(gallery.tasks_of("pilot", d)) == V3_PILOT
    assert set(common.load_tasks("pilot", d)) == V3_PILOT


def test_run_sets_of_two_task_sets_on_one_page_are_refused(tmp_path):
    with pytest.raises(ValueError, match="task sets v2, v3"):
        base.tasks_of_run_sets([_run_set(tmp_path, "a", "v3"), _run_set(tmp_path, "b", "v2")], "pilot")
