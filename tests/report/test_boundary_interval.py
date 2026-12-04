"""The share interval of the report pages at 0 % and 100 %.

Red before the fix: the comparison page printed "21 of 21 correct (100 %; 95 % interval 100 to 100 %)" for the Opus
C cell of the Study 2 pilot: `page.share_interval([(3, 3)] * 7)` returned (100.0, 100.0), and `base.share` gave
lo = hi = 1.0 with no word on the method (KeyError: 'interval').
"""
from __future__ import annotations

import pytest

from tsbench.report import base, page


def test_every_run_correct_gives_the_exact_interval_over_runs():
    lo, hi = page.share_interval([(3, 3)] * 7)
    assert hi == 100.0 and lo == pytest.approx(100 * 0.025 ** (1 / 21))
    sh = base.share([{"task_id": f"t{i}", "correct": True} for i in range(7) for _ in range(3)])
    assert sh["interval"] == "Clopper-Pearson over runs" and sh["hi"] == 1.0 and sh["lo"] < 0.9


def test_a_mixed_cell_keeps_the_task_bootstrap_and_says_so():
    sh = base.share([{"task_id": f"t{i}", "correct": i > 0} for i in range(7) for _ in range(3)])
    assert sh["interval"] == "task bootstrap"
    row = page.rate_row("C", "C", {"correct": 21}, 21, 21, [(3, 3)] * 7)
    assert row["exact"] and "every run correct or every run wrong" in row["tip"]


def test_the_dashboard_tiles_leave_k5_out():
    """Red before the fix: the tiles pooled every K5 run (about 100 % in every condition) with the tested classes
    (KeyError: 'left_out'; the Opus A tile counted the K5 run correct)."""
    from tsbench.report import dashboard
    rows = []
    for cond in "ABC":
        for t, cls in (("k1", "K5_undetermined"), ("a1", "K1_anchor"), ("a2", "K1_anchor"), ("a3", "K1_anchor")):
            rows.append({"model": "claude-opus-5-5", "condition": cond, "_cond": cond, "task_id": t, "class": cls,
                         "correct": cls == "K5_undetermined" or cond == "C", "evaluable": True, "_task": None,
                         "_category": "correct" if (cls == "K5_undetermined" or cond == "C") else "wrong",
                         "_flags": [], "_na": False, "_set": "s", "_view": None, "_images": []})
    v = dashboard._verdict({"rows": rows})
    assert v["left_out"].startswith("3 runs of K5")
    hero = {h["cond"]: h for h in v["hero"]}
    assert hero["A"]["pct"] == "0" and hero["C"]["pct"] == "100"
