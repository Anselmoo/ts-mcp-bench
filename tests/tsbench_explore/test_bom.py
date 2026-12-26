"""The bills of materials of figures and tables: what they list, and that they notice a change."""
from __future__ import annotations

import csv
import json
import pathlib
import shutil

import pytest

from tsbench_explore import bom, simulate, tool_circle


@pytest.fixture(autouse=True)
def _empty_log():
    simulate.reset()
    yield
    simulate.reset()


def test_the_log_holds_every_call_with_its_inputs():
    simulate.compute_point(3, 1000.0, 700.0, 3000.0)
    simulate.compute_point(3, 2000.0, 700.0, 3000.0)
    (entry,) = simulate.summary()
    assert entry["calls"] == 2
    assert entry["inputs"] == {"d": "3", "Dq": "1000 to 2000", "B": "700", "C": "3000"}


def test_another_input_gives_another_digest():
    simulate.compute_point(3, 1000.0, 700.0, 3000.0)
    before = simulate.summary()[0]["calls_sha256"]
    simulate.reset()
    simulate.compute_point(3, 1000.001, 700.0, 3000.0)
    assert simulate.summary()[0]["calls_sha256"] != before


def test_nothing_in_the_package_goes_around_the_log():
    for path in pathlib.Path(bom.__file__).parent.glob("*.py"):
        if path.stem != "simulate":
            assert "from tanabesugano" not in path.read_text(encoding="utf-8"), path.name


def test_modules_follow_imports_of_imports():
    found = bom.modules("typical_spectrum")
    assert {"typical_spectrum", "answer_atlas", "error_stages", "levels", "simulate"} <= set(found)
    assert "server_message" not in found


def test_a_noting_row_keeps_the_columns_that_are_read():
    seen: set[str] = set()
    row = bom._Noting({"a": 1, "b": 2, "c": 3}, seen)
    assert row["a"] == 1 and row.get("b") == 2 and seen == {"a", "b"}


def test_a_changed_part_is_named(tmp_path):
    table = tmp_path / "t.csv"
    with table.open("w", newline="", encoding="utf-8") as fh:
        csv.writer(fh).writerows([["x"], [1]])
    part = bom._part("table:t.csv", "data", "t.csv", bom.sha256_file(table))
    assert bom._broken({"components": [part]}, None, tmp_path) == []
    table.write_text("x\n2\n", encoding="utf-8")
    assert bom._broken({"components": [part]}, None, tmp_path) == ["t.csv"]
    assert json.dumps(part)


RESULTS = pathlib.Path(bom.REPO_ROOT) / "results" / "study-2" / "analysis" / "results"
needs_results = pytest.mark.skipif(not (RESULTS / "confirmatory" / "tests.csv").is_file(),
                                   reason="needs the delivered results")


@pytest.fixture(scope="module")
def si():
    return bom.si_tables()


@pytest.fixture(scope="module")
def tables(si):
    return {key: bom.table_bill(key, RESULTS, si) for key in si.TABLES}


@needs_results
def test_every_table_of_the_supporting_information_has_a_bill_with_its_sources(si, tables):
    assert set(tables) == set(si.TABLES)
    for key, (doc, facts) in tables.items():
        refs = [p["bom-ref"] for p in doc["components"]]
        assert len(set(refs)) == len(refs), key
        assert facts["sources"] and all(s["columns"] and s["rows"] for s in facts["sources"].values()), key
        assert f"code:{bom.SI_TABLES}" in refs, key
        known = {*refs, "table"}
        steps = doc["formulation"][0]["workflows"][0]["tasks"]
        used = {r["resource"]["ref"] for s in steps for r in (*s["inputs"], *s["outputs"])}
        used |= {r for d in doc["dependencies"] for r in (d["ref"], *d["dependsOn"])}
        assert used <= known, key
        assert not [p for p in bom._broken(doc, None, RESULTS) if p.startswith(("confirmatory/", "other_rules/"))], key


@needs_results
def test_the_bill_of_a_table_notes_what_it_reads(tables):
    assert set(tables["choices"][1]["sources"]) == {"other_rules/summary.csv", "other_rules/choices.csv"}
    assert "p_holm" in tables["tests"][1]["sources"]["confirmatory/tests.csv"]["columns"]
    assert "p_holm" not in tables["secondary"][1]["sources"]["confirmatory/tests.csv"]["columns"]
    assert tables["links"][1]["sources"]["links-tested.csv"]["analysis"] == ""
    papers = [p for p in tables["references"][0]["components"] if p["bom-ref"].startswith("literature:")]
    assert len(papers) == tables["references"][1]["rows"]
    assert any(x["externalReferences"][0]["url"].startswith("https://doi.org/10.") for x in papers
               if "externalReferences" in x)


@needs_results
def test_a_changed_source_of_a_table_is_reported(tmp_path, si):
    shutil.copytree(RESULTS / "confirmatory", tmp_path / "confirmatory")
    path = tmp_path / "confirmatory" / "origin.csv"
    assert "confirmatory/origin.csv" not in bom._broken(bom.table_bill("origin", tmp_path, si)[0], None, tmp_path)
    path.write_text(path.read_text(encoding="utf-8").replace("claude", "open", 1), encoding="utf-8")
    assert "confirmatory/origin.csv" in bom._broken(bom.table_bill("origin", tmp_path, si)[0], None, tmp_path)


@needs_results
def test_the_index_lists_every_figure_and_table_once_and_takes_the_numbers(si):
    numbers = {("figure", "task_map"): "10", ("figure", "effect_sizes"): "4b", ("table", "links"): "S2"}
    rows = bom.index(RESULTS, numbers)
    keys = [(r["kind"], r["key"]) for r in rows]
    assert len(set(keys)) == len(keys)
    assert {k for kind, k in keys if kind == "table"} == set(si.TABLES)
    assert keys[:2] == [("figure", "effect_sizes"), ("figure", "task_map")]
    assert next(k for k in keys if k[0] == "table") == ("table", "links")
    by = {r["key"]: r for r in rows}
    assert by["effect_sizes"]["status"] == by["tests"]["status"] == "confirmatory"
    assert by["tests"]["conditions_read"] == "A B C" and by["links"]["runs_read"] == ""
    assert by["answer_atlas_1"]["tasks_in_sources"] == 8


def test_the_tables_without_a_texts_file_have_their_key_as_heading(si, monkeypatch, tmp_path):
    monkeypatch.setattr(si, "TABLES", {"one": lambda _read, _texts: "| a |"})
    assert si.document(tmp_path) == "## one\n\n| a |\n"


@pytest.mark.parametrize("own", [{}, {"one": {"order": 2, "title": "t", "caption": "c"}},
                                 {"two": {"order": 1, "title": "t", "caption": "c"}}])
def test_texts_must_name_and_number_every_table(si, monkeypatch, tmp_path, own):
    monkeypatch.setattr(si, "TABLES", {"one": lambda _read, _texts: "| a |"})
    with pytest.raises(ValueError, match="name and number"):
        si.document(tmp_path, {"tables": own})


def test_titles_of_links_must_fit_the_list(si):
    rows = [{"link": "1", "relation": "a"}, {"link": "own", "relation": "b"}, {"link": "1", "relation": "c"}]
    assert "| 1 | 2 | a; c |" in si.links(rows, {})
    assert si.links(rows, {"own": "Second", "1": "First"}).splitlines()[2].startswith("| Second | 1 |")
    with pytest.raises(ValueError, match="disagree"):
        si.links(rows, {"1": "First"})


def test_a_data_file_of_the_package_is_looked_up_in_the_package(tmp_path):
    rel = "tsbench_explore/sources.json"
    part = bom._part(f"data:{rel}", "data", rel, bom.sha256_file(bom.REPO_ROOT / "src" / rel))
    assert bom._broken({"components": [part]}, tmp_path, tmp_path) == []
    part["hashes"][0]["content"] = "0"
    assert bom._broken({"components": [part]}, tmp_path, tmp_path) == [rel]


@needs_results
def test_the_bill_of_the_tools_names_the_package_behind_the_descriptions(tables):
    doc, facts = tables["tools"]
    (package,) = [p for p in doc["components"] if p["bom-ref"] == "package:tanabesugano"]
    assert package["version"] == "2.1.0" and len(package["hashes"][0]["content"]) == 64
    assert facts["described"][0][0] == "tool_circle/server_tools.csv"
    assert "wheel sha256" in bom.tables_readme([facts])


def _source(tables_by_name):
    return lambda name: tables_by_name[name]


def test_the_table_of_tools_keeps_a_tool_that_nobody_called(si):
    model = next(iter(si.MODELS))
    read = _source({
        "tool_circle/server_tools.csv": [{"tool": "a", "description": "Fit.", "n_calls": "3"},
                                         {"tool": "b", "description": "Draw.", "n_calls": "0"}],
        "tool_circle/server_tools_by_model.csv": [
            {"tool": t, "model": model, "n_runs": n, "n_model": "159"} for t, n in (("a", "2"), ("b", "0"))]})
    head, _rule, first, last = si.tools(read).splitlines()
    assert f"{si.MODELS[model]} (of 159)" in head
    assert (first, last) == ("| a | Fit. | 2 | 3 |", "| b | Draw. | 0 | 0 |")


@needs_results
def test_program_statistics_take_every_cell_from_the_tables_of_script_style(si):
    rows = {n: si.read(RESULTS / "script_style" / f"{n}.csv") for n in ("by_model", "uniform", "failed_calls")}
    lines = [[c.strip() for c in x.strip("|").split("|")] for x in si.program_statistics(
        lambda name: si.read(si.source(RESULTS, name))).splitlines()]
    cells = {x[0]: x[2:] for x in lines}
    assert lines[0][2:] == [si.MODELS[r["model"]] for r in rows["by_model"]]
    assert cells["Runs with a program"] == [r["n_with_program"] for r in rows["by_model"]]
    assert cells["Failed shell calls"] == [f"{r['n_failed']} of {r['n_calls']}" for r in rows["failed_calls"]]
    assert cells["Same of numpy, scipy, sympy in all repeats"] == [
        f"{r['n_same']} of {r['n_tasks']}" for r in rows["uniform"]]
    groups = [v for k, v in cells.items() if k.startswith("Angular")]
    assert [sum(map(int, x)) for x in zip(*groups, strict=True)] == [int(x) for x in cells["Runs with a program"]]


NAMES = frozenset({"fit", "plot"})
RUNS = [{"model": "a", "called": ["fit", "fit"]}, {"model": "a", "called": []}, {"model": "b", "called": ["fit"]}]


def test_server_tools_count_runs_once_and_calls_each_time():
    tools, per_model = tool_circle.server_tools([NAMES] * 3, RUNS, ["a", "b"], {"plot": "Draw.", "fit": "Fit."})
    assert [(t["tool"], t["n_runs"], t["n_calls"], t["n_runs_listed"]) for t in tools] == [
        ("fit", 2, 3, 3), ("plot", 0, 0, 3)]
    assert [(r["tool"], r["model"], r["n_runs"], r["n_calls"], r["n_model"]) for r in per_model] == [
        ("fit", "a", 1, 2, 2), ("fit", "b", 1, 1, 1), ("plot", "a", 0, 0, 2), ("plot", "b", 0, 0, 1)]


@pytest.mark.parametrize(("listed", "called", "described", "error"), [
    ([NAMES, frozenset({"fit"})], ["fit"], NAMES, "different sets"), ([NAMES], ["other"], NAMES, "not listed"),
    ([NAMES], ["fit"], {"fit"}, "other tools")])
def test_server_tools_refuse_lists_that_do_not_agree(listed, called, described, error):
    with pytest.raises(ValueError, match=error):
        tool_circle.server_tools(listed, [{"model": "a", "called": called}], ["a"], dict.fromkeys(described, "x"))


def test_descriptions_are_one_sentence_per_tool():
    found = simulate.tool_descriptions()
    assert found["ts_fit_spectrum"] == "Fit observed UV-Vis absorption bands to determine Dq and B parameters."
    assert all(x.endswith(".") and "\n" not in x for x in found.values())
    assert simulate.summary() == []
