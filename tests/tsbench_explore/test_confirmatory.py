"""The Supporting Information tables repeat the frozen results: counts, percent, and what stays empty."""
from __future__ import annotations

import importlib.util
import pathlib
import re
import shutil
import zipfile

import pytest

from tsbench_explore import confirmatory
from tsbench_explore.data import load

REPO = pathlib.Path(__file__).resolve().parents[2]
DATA = REPO / "runs" / "study2" / "confirmatory"
SCRIPT = REPO / "results" / "study-2" / "analysis" / "si_tables.py"
needs_data = pytest.mark.skipif(not (DATA / "claude" / "scores.csv").is_file(), reason="needs the unpacked run data")


@pytest.fixture(scope="module")
def tables() -> dict[str, list[dict]]:
    return {name: rows for name, (_columns, rows) in confirmatory.run(load(DATA)).tables.items()}


@pytest.fixture(scope="module")
def si_tables():
    spec = importlib.util.spec_from_file_location("si_tables", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize(("value", "expected"), [("", None), (None, None), ("0", 0), (0.0, 0), ("0.25", 25),
                                                 ("-0.5", -50), (1, 100)])
def test_percent(value, expected):
    assert confirmatory.percent(value) == expected


@needs_data
def test_row_counts(tables):
    assert {name: len(rows) for name, rows in tables.items()} == {
        "tests.csv": 66, "model_check.csv": 4, "model_refit.csv": 2, "origin.csv": 8, "rates.csv": 90, "tasks.csv":
            53, "conduct.csv": 6,
        "invocations.csv": 14, "deviations.csv": 4, "references.csv": 16}


@needs_data
def test_tests_are_the_frozen_rows_times_100(tables):
    for row, frozen in zip(tables["tests.csv"], load(DATA).families(), strict=True):
        assert row["difference_pp"] == pytest.approx(100 * float(frozen["mean_diff"]))
        assert row["ci_low_pp"] == pytest.approx(100 * float(frozen["ci_low"]))
        assert row["p"] == (float(frozen["p"]) if frozen["p"] else None)
    h1 = tables["tests.csv"][0]
    assert (h1["family"], h1["test"], h1["status"]) == ("claude", "H1", "supported")
    assert round(h1["difference_pp"], 1) == 42.4


@needs_data
def test_model_check_of_claude_has_no_estimate(tables):
    claude, opened = ([r for r in tables["model_check.csv"] if r["family"] == f] for f in ("claude", "open"))
    for r in claude:
        assert r["converged"] is False and r["why_no_estimate"] == "the fit did not converge"
        assert all(r[k] is None for k in ("log_odds", "se", "odds_ratio", "or_ci_low", "or_ci_high", "p"))
    assert all(r["or_ci_low"] < r["odds_ratio"] < r["or_ci_high"] for r in opened)


@needs_data
def test_the_refit_stands_apart_and_agrees_with_the_registered_fit_where_that_converged(tables):
    h1, h2 = tables["model_refit.csv"]
    assert h1["note"] == h2["note"] == "post hoc refit, the registered fit did not converge"
    assert (round(h2["odds_ratio"], 2), round(h2["p"], 3)) == (2.36, 0.008)
    opened = [r for r in load(DATA).rows if r["family"] == "open"]
    registered = [r for r in tables["model_check.csv"] if r["family"] == "open"]
    for again, first in zip(confirmatory.refit_rows("open", opened), registered, strict=True):
        assert again["odds_ratio"] == pytest.approx(first["odds_ratio"], rel=1e-4)
    assert "Post hoc refit" in tables["deviations.csv"][2]["what_happened"]


@needs_data
def test_tasks_and_their_origin(tables):
    tested = [r for r in tables["tasks.csv"] if r["tested"]]
    assert len(tested) == 44
    assert [sum(r["origin"] == o for r in tested) for o in ("reused", "new")] == [27, 17]
    assert {(r["tasks"], r["n_tasks"]) for r in tables["origin.csv"]} == {("reused tasks", 27), ("new tasks", 17)}


@needs_data
def test_a_source_stands_only_where_bands_were_observed(tables):
    for r in tables["tasks.csv"]:
        assert bool(r["literature_source"]) == (r["bands_from"] == "observed"), r["task_id"]
        assert not r["compilation_source"] or r["literature_source"]


@needs_data
def test_runs_not_evaluable_and_timeouts(tables):
    by_model = {r["model"]: r for r in tables["conduct.csv"]}
    assert {m: r["n_not_evaluable"] for m, r in by_model.items() if r["n_not_evaluable"]} == {"claude-sonnet-5-5": 2}
    assert sum(r["n_timeout"] for r in by_model.values() if r["family"] == "open") == 9
    assert all(r["n_present"] == r["n_planned"] == 477 for r in by_model.values())
    assert all(r["n_evaluable"] + r["n_not_evaluable"] == r["n_present"] for r in by_model.values())


@needs_data
def test_invocations_account_for_every_run_and_rerun(tables):
    for family, n in (("claude", 2), ("open", 12)):
        rows = [r for r in tables["invocations.csv"] if r["family"] == family]
        reruns = sum(r["n_rerun_api_error"] for r in tables["conduct.csv"] if r["family"] == family)
        assert len(rows) == n and rows[-1]["n_left"] == 0
        assert sum(r["n_executed"] for r in rows) == 1431 + reruns
        assert all(a["end_utc"] < b["start_utc"] < b["end_utc"] for a, b in zip(rows, rows[1:], strict=False))


def test_a_changed_frozen_file_is_refused(tmp_path):
    (tmp_path / "families-claude").mkdir()
    (tmp_path / "families-claude" / "families.json").write_text("{}", encoding="utf-8")
    study = type("S", (), {"root": tmp_path, "inputs": {}})()
    with pytest.raises(ValueError, match="differs from runs.sha256"):
        confirmatory.frozen_json(study, "families-claude/families.json")
    assert study.inputs == {}


def test_the_arm_not_run_and_the_failed_check_must_still_hold():
    summary = {"claude": {"exploratory": {"c_named": [{}]}}}
    with pytest.raises(ValueError, match="C_named"):
        confirmatory.deviation_rows([], [], summary, {}, [])
    summary["claude"]["exploratory"]["c_named"] = []
    with pytest.raises(ValueError, match="converged"):
        confirmatory.deviation_rows([], [{"family": "claude", "converged": True}], summary, {}, [])


@pytest.mark.parametrize(("cell", "signed", "text"), [("", True, "–"), ("-1.6e-08", True, "0.0"), ("0", True, "0.0"),
                                                      ("42.42", True, "+42.4"), ("-8.33", False, "−8.3"),
                                                      ("56.25", True, "+56.3"), ("-0.05", False, "−0.1")])
def test_number_has_no_negative_zero(si_tables, cell, signed, text):
    assert si_tables.number(cell, signed=signed) == text


@pytest.mark.parametrize(("cell", "text"), [("", "–"), ("9.9e-05", "< 0.0001"), ("0.0001", "0.0001"),
                                            ("0.00099", "0.0010"), ("0.001", "0.001"), ("0.0443", "0.044")])
def test_p_value(si_tables, cell, text):
    assert si_tables.p_value(cell) == text


@pytest.mark.parametrize(("label", "text"), [("4_T_1#1", "⁴T₁(2)"), ("4_T_2#0", "⁴T₂"), ("2_E#0", "²E"),
                                             ("4_E#1", "⁴E(2)"), ("lowest_forbidden", "lf"), ("any", "x")])
def test_level(si_tables, label, text):
    assert si_tables.level(label) == text


@pytest.mark.parametrize(("label", "text"), [("4_T_1#1", "⁴T~1g~(2)"), ("3_A_2#0", "³A~2g~"), ("1_E#0", "¹E~g~"),
                                             ("4_E#1", "⁴E~g~(2)"), ("lowest_allowed", "la")])
def test_level_of_an_octahedral_complex_carries_a_g(si_tables, label, text):
    assert si_tables.level(label, gerade=True) == text


def test_the_table_of_tasks_takes_the_g_from_the_geometry_of_the_task(si_tables):
    rows = si_tables.read(si_tables.source(si_tables.HERE / "results", "confirmatory/tasks.csv"))
    lines = dict(zip((r["task_id"] for r in rows), si_tables.tasks(rows).splitlines()[2:], strict=True))
    assert "4400 ³T₂; 15500 ³T₁(2)" in lines["S2-C-K2_literature-01"]
    assert "17500 ⁴T~2g~; 23800 ⁴T~1g~; 14300 ²E~g~" in lines["S2-C-K2_literature-03"]
    assert "18190 ± 300 ¹T~1g~; 27410 ± 50 ¹T~2g~" in lines["S2-C-K6_uncertainty_series-02"]
    named = re.compile(r"[⁰¹²³⁴⁵⁶][AET](~\d?g~)?")
    for r in rows:
        assert {bool(g) for g in named.findall(lines[r["task_id"]])} <= {r["geometry"] == "Oh"}, r["task_id"]


@pytest.mark.skipif(shutil.which("pandoc") is None, reason="needs pandoc")
def test_the_word_file_sets_the_index_as_a_subscript(si_tables, tmp_path):
    assert si_tables.main([str(tmp_path / "si.docx")]) == 0
    with zipfile.ZipFile(tmp_path / "si.docx") as z:
        text = z.read("word/document.xml").decode()
    lowered = re.findall(r'<w:vertAlign w:val="subscript" ?/></w:rPr><w:t[^>]*>([^<]*)</w:t>', text)
    source = (tmp_path / "si.md").read_text(encoding="utf-8")
    assert lowered == re.findall(r"~([^~]*)~", source) != []
    assert set(lowered) == {"1g", "2g", "g"}
    assert "~" not in re.sub(r"<[^>]*>", "", text)


def test_every_observed_spectrum_has_a_source_and_no_source_names_another_task():
    from tsbench_explore.confirmatory import reference_rows

    tasks = [{"task_id": "S2-C-K2_literature-01", "bands_from": "observed"},
             {"task_id": "S2-C-K1_anchor-01", "bands_from": "calculated"}]
    source = {"cite": "x", "authors": ["A, B.", "C, D."], "tasks": ["K2-01"]}
    assert reference_rows(tasks, [source])[0]["authors"] == "A, B.; C, D."
    for wrong in ([], [source | {"tasks": ["K2-01", "K1-01"]}]):
        with pytest.raises(ValueError, match="disagree"):
            reference_rows(tasks, wrong)
