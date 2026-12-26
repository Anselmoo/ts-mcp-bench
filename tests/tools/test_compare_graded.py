"""tools/references/compare_graded.py: two rebuilds of task set v3 compared on the fields the scorer reads (reference,
interval and series references, tolerance, rule, required, undetermined, literature flag, answer schema, prompt,
geometry, interval_width_factor, rank_by, expect_out_of_scope, class, d_count). Other fields (a tolerance_reason text,
a diagnostic) may differ across machines; these may not.

Observed red before the script existed: ModuleNotFoundError: No module named 'compare_graded'.
"""
from __future__ import annotations

import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "tools" / "references"))
import compare_graded  # noqa: E402

TASK = {"id": "S1-P-K1_anchor-01", "reference": {"Dq": 2228.89, "B": 763.84, "C": None},
        "tolerance": {"Dq": 0.02, "B": 0.05, "C": None}, "reference_rule": "C: J-rank", "required": ["Dq", "B"],
        "undetermined": [], "answer_schema": "fit_v3", "prompt": "Fit the bands.",
        "tolerance_reason": "propagated 0.0123", "package_210": {"agree": True}}
REF = {"id": "S1-P-K1_anchor-01", "literature": False, "precision_diagnostic": 1.0}


def make(path: pathlib.Path, tasks: list[dict], refs: list[dict]) -> pathlib.Path:
    path.mkdir(parents=True)
    (path / "tasks.jsonl").write_text("".join(json.dumps(t) + "\n" for t in tasks), encoding="utf-8")
    (path / "references.jsonl").write_text("".join(json.dumps(r) + "\n" for r in refs), encoding="utf-8")
    return path


def test_ungraded_differences_pass_and_graded_ones_fail(tmp_path, capsys):
    old = make(tmp_path / "old", [TASK], [REF])
    same = make(tmp_path / "same", [{**TASK, "tolerance_reason": "propagated 0.0124", "package_210": {}}],
                [{**REF, "precision_diagnostic": 1.0000001}])
    assert compare_graded.main([str(old), str(same)]) == 0
    assert "graded fields identical: 1 tasks" in capsys.readouterr().out
    for i, (task, ref) in enumerate([({**TASK, "reference": {**TASK["reference"], "B": 763.85}}, REF),
                                     ({**TASK, "reference_rule": "C: fixed"}, REF),
                                     ({**TASK, "prompt": "Fit the bands!"}, REF),
                                     (TASK, {**REF, "literature": True})]):
        new = make(tmp_path / f"new{i}", [task], [ref])
        assert compare_graded.main([str(old), str(new)]) == 1
        assert "S1-P-K1_anchor-01" in capsys.readouterr().out


def test_a_task_only_in_one_dir_is_a_difference(tmp_path, capsys):
    old = make(tmp_path / "old", [TASK], [REF])
    new = make(tmp_path / "new", [TASK, {**TASK, "id": "x"}], [REF, {**REF, "id": "x"}])
    assert compare_graded.main([str(old), str(new)]) == 1
    assert "x: only in" in capsys.readouterr().out
    assert compare_graded.main([str(old), str(tmp_path / "nowhere")]) == 2


TASK_FILE = pathlib.Path(__file__).resolve().parents[2] / "src" / "tsbench" / "data" / "tasks" / "v3" / "tasks.jsonl"
SCORE_DIR = pathlib.Path(__file__).resolve().parents[2] / "src" / "tsbench" / "score"


def test_every_task_field_the_scorer_reads_is_compared():
    """Every field of a v3 task record whose name the code under src/tsbench/score/ spells as a string literal is in
    TASK_FIELDS (the task id, the key of the comparison, aside; and `system`, which the scorer spells only as the
    stream event type in extract.py, never as a task field).

    Red before the fix (the set printed in full): ['class', 'd_count', 'expect_out_of_scope', 'geometry',
    'interval_width_factor', 'rank_by', 'system'], so AssertionError: assert ['class', 'd_...rank_by', ...] == []"""
    import re
    keys = set()
    for line in TASK_FILE.read_text(encoding="utf-8").splitlines():
        if line.strip():
            keys |= set(json.loads(line))
    source = "\n".join(p.read_text(encoding="utf-8") for p in sorted(SCORE_DIR.rglob("*.py")))
    read = {k for k in keys if re.search("[\"']" + re.escape(k) + "[\"']", source)} - {"id", "system"}
    assert sorted(read - set(compare_graded.TASK_FIELDS)) == []


def test_a_change_in_a_scoring_spec_field_is_a_difference(tmp_path, capsys):
    """geometry (Td Dq handling), interval_width_factor, rank_by, expect_out_of_scope, class and d_count change how a
    run is graded or counted, so a rebuild that differs in one of them fails the comparison."""
    base = {**TASK, "geometry": "Oh", "interval_width_factor": 2.0, "rank_by": "energy", "expect_out_of_scope": False,
            "class": "K1_anchor", "d_count": 3}
    old = make(tmp_path / "old", [base], [REF])
    for i, change in enumerate([{"geometry": "Td"}, {"interval_width_factor": 3.0}, {"rank_by": "label"},
                                {"expect_out_of_scope": True}, {"class": "K2"}, {"d_count": 7}]):
        new = make(tmp_path / f"new{i}", [{**base, **change}], [REF])
        assert compare_graded.main([str(old), str(new)]) == 1, change
        assert f"S1-P-K1_anchor-01: {next(iter(change))} " in capsys.readouterr().out
