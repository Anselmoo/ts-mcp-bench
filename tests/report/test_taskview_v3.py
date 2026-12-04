"""The task tab of the full report with task set v3 records, whose `oracle` is the record of the determinant oracle.

Red before the fix: once `report full` read the v3 tasks of a Study 2 run set, `taskview.tasks_view` failed with
"TypeError: unhashable type: 'dict'" at ORACLE_TEXT.get(task.get("oracle") or "none", "") (and again in `_source`).
"""
from __future__ import annotations

from tsbench.report import taskview
from tsbench.tasks import load


def test_v3_tasks_get_a_block_per_class_with_the_determinant_oracle():
    tasks = {t["id"]: t for t in load("pilot", "v3")}
    blocks = taskview.tasks_view(list(tasks), tasks, {}, ("A", "B", "C"), None)
    assert sum(len(b["tasks"]) for b in blocks) == len(tasks)
    anchor = next(b for b in blocks if b["class"] == "K1_anchor")
    assert anchor["oracle"].startswith("determinant oracle")
    assert anchor["tasks"][0]["source"]["text"].startswith("determinant oracle")
