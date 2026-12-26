"""The rule that picks the typical task, and the guard between the scores and the frozen preregistered tests."""
from __future__ import annotations

import pytest

from tsbench_explore import typical_spectrum
from tsbench_explore.data import CONDITIONS, DesignError, Study2


def test_the_task_closest_to_all_runs_has_the_smallest_distance():
    rows, kind = [], {}
    for task, outcome in (("low", "calculation"), ("high", "right"), ("middle", None)):
        for c in CONDITIONS:
            for k in range(2):
                run = f"{task}{c}{k}"
                rows.append({"task_id": task, "condition": c, "run_id": run})
                kind[run] = outcome or ("right", "calculation")[k]
    d = typical_spectrum._distances(rows, kind)
    assert min(d, key=d.get) == "middle"
    assert d["middle"] == pytest.approx(0)
    assert d["low"] == pytest.approx(d["high"])
    assert typical_spectrum._rank(d)["middle"] == 1


def test_changed_preregistered_results_are_refused(tmp_path):
    (tmp_path / "families-claude").mkdir()
    (tmp_path / "families-claude" / "families.csv").write_text("analysis,id\nprimary,H1\n", encoding="utf-8")
    with pytest.raises(DesignError, match=r"differs from runs\.sha256"):
        Study2(root=tmp_path, rows=[], manifests={}).families()
