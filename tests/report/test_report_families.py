"""The Study 2 analysis on the report pages (report/prereg.py `families` and the macro `family_tables`): every page
that shows tests reads families.json, the one primary family, and never the Study 1 hypotheses.json of a v3 run set.

Red before the fix:
- AttributeError: module 'tsbench.report.prereg' has no attribute 'families' (no page read families.json; every
  report surface rendered hypotheses.json, the H2-per-model / H3 family that includes K5);
- `prereg.hypotheses` returned one block for a run set of task set v3 holding a stale hypotheses.json
  ("assert [{'set': 'v3set', ...}] == []");
- jinja2.exceptions.TemplateRuntimeError: the template '_macros.html.j2' does not export the requested name
  'family_tables'.
"""
from __future__ import annotations

import json
import sys

from tsbench.report import page, prereg
from tsbench.stats import families as F

sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[1] / "stats"))
from test_families import TASKS, rows_for  # noqa: E402


def _analysis(pilot=False):
    rows = rows_for(TASKS, lambda m, c, t: {"A": 0, "B": 1, "C": 3}[c])
    out = F.analyse(rows, TASKS, n_sign=2000, n_boot=500, pilot=pilot)
    return {"split": "confirmatory", "settings": {"k": 3, "effort": "medium", "alpha": 0.05, "seed": 20261201,
                                                  "n_sign": 2000, "n_boot": 500}, **F._jsonable(out)}


def _run_set(tmp_path, name, task_set="v3"):
    d = tmp_path / name
    d.mkdir()
    (d / "plan.jsonl").write_text(json.dumps({"spec": {"task_set": task_set}}) + "\n", encoding="utf-8")
    return d


def test_the_family_block_has_the_fixed_sequence_with_status_and_intervals(tmp_path):
    d = _run_set(tmp_path, "pilot")
    (d / "families.json").write_text(json.dumps(_analysis(pilot=True)), encoding="utf-8")
    (block,) = prereg.families([d])
    assert block["pilot"] and block["label"].startswith("PILOT DATA")
    (claude,) = block["families"]
    assert [r["id"] for r in claude["tests"]] == ["H1", "H2", "H3a", "H3b", "H3c"]
    h1 = claude["tests"][0]
    assert h1["statement"] == "C > A, pooled over the tested tasks" and h1["n"] == 41 and h1["diff"] == "+100.0 pp"
    assert h1["ci"] == "+100.0 to +100.0 pp (degenerate: every task has the same difference)"
    assert h1["status"] == "supported"
    assert len(block["per_model"]) == 18 and block["b_minus_a"]["contrast"] == "B − A"
    assert {e["group"] for e in block["errors"]} == {"S1", "S2", "S3", "K5"}
    assert block["runs"] and block["k5"]


def test_a_family_over_several_run_sets_is_read_from_their_folder(tmp_path):
    a, b = _run_set(tmp_path, "pilot"), _run_set(tmp_path, "calib")
    (tmp_path / "families.json").write_text(json.dumps(_analysis()), encoding="utf-8")
    blocks = prereg.families([a, b])
    assert [x["set"] for x in blocks] == [tmp_path.name]


def test_a_v3_run_set_never_shows_the_study1_hypotheses(tmp_path):
    d = _run_set(tmp_path, "v3set")
    (d / "hypotheses.json").write_text(json.dumps({"primary": [{"name": "H3", "n": 5, "p": 0.5}]}), encoding="utf-8")
    assert prereg.hypotheses([d]) == []
    old = _run_set(tmp_path, "v2set", task_set="v2")
    (old / "hypotheses.json").write_text(json.dumps({"primary": [{"name": "H3", "n": 5, "p": 0.5}]}),
                                         encoding="utf-8")
    assert [x["set"] for x in prereg.hypotheses([old])] == ["v2set"]


def test_the_macro_renders_every_part_and_the_pilot_label(tmp_path):
    d = _run_set(tmp_path, "pilot")
    (d / "families.json").write_text(json.dumps(_analysis(pilot=True)), encoding="utf-8")
    html = page.ENV.from_string('{% from "_macros.html.j2" import family_tables %}{{ family_tables(b, ids=true) }}'
                                ).render(b=prereg.families([d]))
    for text in ("PILOT DATA", "Primary family: Claude models", "H3c", "Holm p", "Sensitivity: timeouts as missing",
                 "Secondary tests", "Logistic mixed model", "Descriptive", 'id="tbl-fam-claude"', "timeout share",
                 "supported"):
        assert text in html, text
