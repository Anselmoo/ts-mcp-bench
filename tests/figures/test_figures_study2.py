"""Study 2 figures: the interval does not collapse at 0 % or 100 %, K5 stays out of the headline accuracy figure, and
the task bootstrap is the default for task set v3.

Red before the fix: `plots.share(rows, "bootstrap")` for 21 of 21 correct runs over 7 tasks returned (100.0, 100.0,
100.0) (a zero-width interval); `plots.headline_rows` and `cli.default_ci` did not exist (AttributeError), and the
figures pooled every K5 run into accuracy_by_model with the Wilson interval over runs as the default.
"""
from __future__ import annotations

import json

import pytest

from tsbench.figures import cli, plots


def rows(n_tasks, k, ok, cls="K1_anchor"):
    return [{"task_id": f"t{t}", "correct": ok(t, i), "class": cls} for t in range(n_tasks) for i in range(k)]


def test_a_cell_with_every_run_correct_gets_the_exact_interval_not_a_point():
    r = rows(7, 3, lambda t, i: True)
    s, lo, hi = plots.share(r, "bootstrap")
    assert s == 100.0 and hi == 100.0 and lo == pytest.approx(100 * (0.025 ** (1 / 21)))
    assert plots.interval_method(r, "bootstrap") == "clopper-pearson"
    mixed = rows(7, 3, lambda t, i: t > 0)
    assert plots.interval_method(mixed, "bootstrap") == "bootstrap"


def test_k5_is_not_in_the_headline_figure():
    r = rows(5, 1, lambda t, i: True, "K5_undetermined") + rows(5, 1, lambda t, i: False)
    assert {x["class"] for x in plots.headline_rows(r)} == {"K1_anchor"}


def test_the_task_bootstrap_is_the_default_for_task_set_v3(tmp_path):
    d = tmp_path / "s2"
    d.mkdir()
    (d / "plan.jsonl").write_text(json.dumps({"spec": {"task_set": "v3"}}) + "\n", encoding="utf-8")
    assert cli.default_ci([(d, "s2", "")]) == "bootstrap"
    e = tmp_path / "s1"
    e.mkdir()
    assert cli.default_ci([(e, "s1", "")]) == "wilson"
