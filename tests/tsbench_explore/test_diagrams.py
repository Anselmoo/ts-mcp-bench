"""The diagram figures: the simulation, the reading of answers, and figures that see only their tables."""
from __future__ import annotations

import csv
import json
import pathlib

import pytest

from tsbench_explore import answer_atlas, named_levels, second_solution, task_map, trace
from tsbench_explore.levels import levels, match, symbol
from tsbench_explore.record import draw, read_table, write_table

KEY = {"Dq": 1935.7, "B": 886.8, "C": 3671.2}
SECOND = {"Dq": 936.7, "B": 645.5, "C": 4109.0}
BANDS, SAME = [17040.0, 17730.0, 19360.0, 31000.0], [True, True, False, False]


def test_octahedral_d8_levels_against_the_closed_form():
    """10 Dq is the first band of d8, and nu1..nu3 obey nu2 + nu3 = 15 B + 30 Dq (Tanabe-Sugano matrices)."""
    ground, found = levels(8, 850.0, 900.0, 4000.0)
    triplets = [e for e, t in found if t.startswith("3_") and e > 1]
    assert ground == "3_A_2"
    assert triplets[0] == pytest.approx(8500.0)
    assert triplets[1] + triplets[2] == pytest.approx(15 * 900 + 30 * 850)


@pytest.mark.parametrize(("dq", "ground"), [(2000.0, "4_T_1"), (2300.0, "2_E")])
def test_d7_changes_its_ground_term(dq, ground):
    assert levels(7, dq, 1000.0, 4500.0)[0] == ground


@pytest.mark.parametrize(("p", "miss"), [(KEY, 2.0), (SECOND, 4.0)])
def test_both_solutions_reach_every_band(p, miss):
    ground, found = levels(7, p["Dq"], p["B"], p["C"])
    index = match(BANDS, SAME, ground, found)
    assert len(set(index)) == 4
    assert all(abs(found[j][0] - b) <= miss for b, j in zip(BANDS, index, strict=True))
    assert [found[j][1][0] == ground[0] for j in index] == SAME


def answer(dq="", b="", c="", reasons=None):
    return {"dq": dq, "b": b, "c": c, "answer_json": json.dumps({"reasons": reasons}) if reasons else ""}


@pytest.mark.parametrize(("row", "expected"), [
    (answer("1936", "887", "3671"), "key"),
    (answer("937", "647", "4100"), "second"),
    (answer("1500", "887", "3671"), "other"),
    (answer(reasons={"Dq": "1936 or 937", "B": "887 or 646", "C": "3671 or 4109"}), "both"),
    (answer(reasons={"Dq": "1936 or 937", "B": "not unique", "C": "3671 or 4109"}), "other"),
    (answer(reasons={"Dq": "spin state unknown"}), "other"),
    (answer(), "other"),
])
def test_reading_of_an_answer(row, expected):
    assert second_solution.reading(row, KEY, SECOND) == expected


def test_a_table_reads_back_as_written(tmp_path: pathlib.Path):
    rows = [{"a": 1, "b": 0.25, "c": True, "d": None, "e": "x"}]
    write_table(tmp_path / "t.csv", list("abcde"), rows)
    assert read_table(tmp_path / "t.csv") == rows


def test_a_figure_cannot_carry_other_data(tmp_path: pathlib.Path):
    hidden = [1, 2]
    with pytest.raises(ValueError, match="other data"):
        draw(lambda out, tables: hidden, [], tmp_path, tmp_path)


@pytest.mark.parametrize("module", [task_map, named_levels, second_solution, answer_atlas])
def test_figures_take_nothing_but_tables(module):
    assert module.figure.__closure__ is None and not module.figure.__defaults__
    assert module.__name__.rsplit(".", 1)[1] in trace.TRACED


@pytest.mark.parametrize(("term", "expected"), [
    ("4_T_1#0", r"$^4\mathrm{T}_{1}$"), ("4_T_1#1", r"$^4\mathrm{T}_{1}$(2)"), ("2_T_1#3", r"$^2\mathrm{T}_{1}$(4)"),
    ("4_T_1", r"$^4\mathrm{T}_{1}$"), ("1_E#1", r"$^1\mathrm{E}$(2)"), ("6_A_1#0", r"$^6\mathrm{A}_{1}$")])
def test_the_second_level_of_a_symbol_carries_its_count(term, expected):
    assert symbol(term) == expected


@pytest.mark.parametrize(("system", "expected"), [
    ("[Ni(H2O)6]2+", "[Ni(H$_{2}$O)$_{6}$]$^{2+}$"),
    ("[Cr(oxalate)3]3−", "[Cr(oxalate)$_{3}$]$^{3-}$"),
    ("Al2O3:V3+", "Al$_{2}$O$_{3}$:V$^{3+}$"),
    ("KCoF3", "KCoF$_{3}$"),
])
def test_formula(system, expected):
    assert answer_atlas.formula(system) == expected


def test_value_of_an_answer_is_the_number_or_the_middle_of_the_interval():
    row = {"dq": "", "dq_low": "800", "dq_high": "900", "b": "950", "b_low": "", "b_high": "", "c": "", "c_low": "",
           "c_high": ""}
    assert [answer_atlas._value(row, p) for p in ("dq", "b", "c")] == [850.0, 950.0, None]


DELIVERED = pathlib.Path(__file__).resolve().parents[2] / "results" / "study-2" / "analysis" / "results"
DATA = pathlib.Path(__file__).resolve().parents[2] / "runs" / "study2" / "confirmatory"


@pytest.fixture
def delivered(tmp_path):
    source = DELIVERED / "named_levels"
    if not source.is_dir() or not DATA.is_dir():
        pytest.skip("run data or results not unpacked")
    (tmp_path / "named_levels").mkdir()
    for p in source.iterdir():
        (tmp_path / "named_levels" / p.name).write_bytes(p.read_bytes())
    return tmp_path


def test_the_chain_holds_and_a_changed_number_breaks_it(delivered):
    text, good = trace.trace("named_levels", DATA, delivered)
    assert good, text
    path = delivered / "named_levels" / "fits.csv"
    with path.open(newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    rows[0]["C"] = "4000"
    write_table(path, list(rows[0]), rows)
    text, good = trace.trace("named_levels", DATA, delivered)
    assert not good
    assert "fits.csv: 2 rows, in the figure" in text and "CHANGED" in text and "DIFFERENT" in text
