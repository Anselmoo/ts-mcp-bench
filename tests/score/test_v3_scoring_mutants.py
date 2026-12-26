"""Edges of the v3 scorer (`numeric.score_v3`) that the fixture matrix in test_answer_v3.py leaves open.

Each test pins one rule of docs/methods.md, section 1.1, at a value where a slightly different rule gives a
different verdict or row: the absolute value of a tetrahedral Dq (and of nothing else), a reference of 0, an error
exactly on the tolerance and on the tolerance plus the float slack, the interval bounds and width on their edges, the
task's own interval width factor, the order of `required`, a value that is no number, the out-of-scope rule per
parameter, the series rules, and the fields of the returned row.

The answers go to `numeric.score_v3` directly, not through the parser, so that a value the parser refuses still
reaches the scorer. Every task is a complete v3 record (`scored` checks this); the references are made up for the
rules and are no chemistry claim. Each test names the mutants of numeric.py it was seen to fail against (mutmut 3.8.1
names) with the observed failure. A missing series member makes the series wrong through the per-member fit alone
(`correct` does not read the order); test_v3_round2_mutants.py pins that.
"""
from __future__ import annotations

import math

import pytest

from tsbench.score import numeric
from tsbench.score.extract import UNDETERMINED
from tsbench.tasks import v3

BASE = {"split": "pilot", "prompt": "x", "d_count": 3, "bands_cm1": [17400.0, 24600.0], "tolerance_reason": "fixture",
        "oracle_sha256": "0" * 64, "band_source": "fixture", "expect_out_of_scope": False, "geometry": "Oh"}
FIT = {**BASE, "id": "T-fit", "class": "K1_anchor", "answer_schema": "fit_v3", "required": ["Dq", "B"],
       "undetermined": [], "reference": {"Dq": 1740.0, "B": 728.6, "C": None},
       "tolerance": {"Dq": 0.02, "B": 0.05, "C": None}}
ABSTAIN = {**FIT, "id": "T-abstain", "class": "K5_undetermined", "required": ["Dq", "B", "C"], "undetermined": ["C"]}
INTERVAL = {**FIT, "id": "T-interval", "class": "K6_uncertainty", "answer_schema": "interval_v3", "required": ["Dq"],
            "reference_interval": {"Dq": {"low": 1700.0, "high": 1780.0}}, "interval_width_factor": 3.0}
# near 1 the float slack _EPS is not lost in rounding; the reference interval is 0.5 wide, exactly
UNIT_INTERVAL = {**INTERVAL, "id": "T-unit-interval", "reference": {"Dq": 1.0, "B": None, "C": None},
                 "reference_interval": {"Dq": {"low": 0.75, "high": 1.25}}}
OOS = {**FIT, "id": "T-oos", "class": "K4_out_of_scope", "expect_out_of_scope": True, "required": [],
       "reference": {"Dq": None, "B": None, "C": None}, "tolerance": {"Dq": None, "B": None, "C": None}}
SERIES = {**BASE, "id": "T-series", "class": "K6_series", "answer_schema": "series_v3", "required": ["B"],
          "undetermined": [], "reference": {"Dq": None, "B": None, "C": None},
          "tolerance": {"Dq": None, "B": 0.05, "C": None}, "rank_by": "B",
          "reference_series": [{"id": "MnF2", "B": 900.0}, {"id": "MnCl2", "B": 800.0}, {"id": "MnBr2", "B": 700.0}]}
SERIES_ABSTAIN = {**SERIES, "id": "T-series-abstain", "class": "K5_undetermined", "required": ["B", "C"],
                  "undetermined": ["C"]}
ROW_KEYS = {"correct", "unparseable", "answer_out_of_scope", "curve_max_rel_err", "curve_tol_ratio",
            *numeric.V3_COLUMNS, "dq", "b", "c", "abs_err_dq", "abs_err_b", "abs_err_c", "rel_err_dq", "rel_err_b",
            "rel_err_c"}


def scored(task: dict, answer: dict | None) -> dict:
    """The row of `answer` for `task`, after checking that `task` is a complete v3 record."""
    assert v3.record_problems(task) == []
    return numeric.score_v3(task, answer)


def fit(dq=None, b=None, c=None, oos=False) -> dict:
    return {"Dq": dq, "B": b, "C": c, "out_of_scope": oos, "reason": "x"}


def members(*rows: tuple) -> dict:
    """A series answer from (id, B, C) triples."""
    return {"members": [{"id": i, "Dq": None, "B": b, "C": c} for i, b, c in rows], "reason": "x"}


def _on_the_edge(base: float) -> tuple[float, float]:
    """(tol, t): tol close to `base` with tol + _EPS == t exactly, and 1.0 + t - 1.0 == t, so that an answer of 1 + t
    against a reference of 1 has a relative error of exactly tol + _EPS (as in test_numeric.py)."""
    q = 2.0 ** -52
    for m in range(int((base + numeric._EPS) / q) - 4, int((base + numeric._EPS) / q) + 5):
        t = m * q
        tol = t - numeric._EPS
        if tol + numeric._EPS == t and (1.0 + t) - 1.0 == t:
            return tol, t
    raise AssertionError("no exact edge found")


# ------------------------------------------------------------------ points
def test_a_tetrahedral_dq_is_judged_by_its_absolute_value():
    """A Td answer Dq = -1745 against the reference 1740 is 0.3 % off, so the fit is correct.

    Observed red against mutants numeric.x__point_ok__mutmut_7, numeric.x__point_ok__mutmut_8,
    numeric.x__point_ok__mutmut_9, numeric.x__point_ok__mutmut_10, numeric.x__point_ok__mutmut_11,
    numeric.x__point_ok__mutmut_12, numeric.x__point_ok__mutmut_13, numeric.x__point_ok__mutmut_14,
    numeric.x__point_ok__mutmut_15, numeric.x__point_ok__mutmut_16, numeric.x__point_ok__mutmut_17 (the Td condition of
    the abs line fails for a Td Dq: `p != "Dq"`, `!= "Td"`, or a changed "Dq", "geometry" or "Td" literal): assert
    (False is True).
    Observed red against mutant numeric.x__point_ok__mutmut_18 (`v, ref = None`): TypeError: cannot unpack non-iterable
    NoneType object.
    Observed red against mutants numeric.x__point_ok__mutmut_19, numeric.x__point_ok__mutmut_20 (`abs(None)` for v or
    for ref): TypeError: bad operand type for abs(): 'NoneType'.
    """
    row = scored({**FIT, "geometry": "Td"}, fit(-1745.0, 720.0))
    assert row["correct"] is True and row["confident_error"] is False


@pytest.mark.parametrize("geometry,answer", [("Oh", fit(-1745.0, 720.0)), ("Td", fit(1745.0, -720.0))],
                         ids=["Oh-Dq", "Td-B"])
def test_no_other_sign_is_dropped(geometry, answer):
    """A negative Dq in Oh and a negative B in Td are far from their positive references: wrong and confident.

    Observed red against mutant numeric.x__point_ok__mutmut_6 (`p == "Dq" or task.get("geometry") == "Td"`): assert
    (True is False), for both cases.
    Observed red against mutant numeric.x__point_ok__mutmut_14 (`!= "Td"`): assert (True is False), Oh-Dq.
    Observed red against mutant numeric.x__point_ok__mutmut_7 (`p != "Dq"`): assert (True is False), Td-B.
    """
    row = scored({**FIT, "geometry": geometry}, answer)
    assert row["correct"] is False and row["confident_error"] is True


@pytest.mark.parametrize("dq,correct", [(0.0, True), (5.0, False)])
def test_a_reference_of_zero_takes_only_the_exact_answer(dq, correct):
    """Against a reference of 0 the relative error is 0 for the exact answer and infinite for any other.

    Observed red against mutants numeric.x__point_ok__mutmut_26, numeric.x__point_ok__mutmut_30 (`(ref != 0) or True`,
    `ref != 1`): ZeroDivisionError: division by zero.
    Observed red against mutants numeric.x__point_ok__mutmut_31, numeric.x__point_ok__mutmut_33,
    numeric.x__point_ok__mutmut_34, numeric.x__point_ok__mutmut_35 (`(err == 0) and False`, 1.0 instead of 0.0,
    `err != 0`, `err == 1`): assert (False is True), for the exact answer.
    Observed red against mutant numeric.x__point_ok__mutmut_32 (`(err == 0) or True`): assert (True is False), for the
    answer 5; numeric.x__point_ok__mutmut_34 fails here as well.
    """
    task = {**FIT, "reference": {"Dq": 0.0, "B": 728.6, "C": None}}
    row = scored(task, fit(dq, 720.0))
    assert row["correct"] is correct and row["confident_error"] is not correct


def test_a_point_on_the_tolerance_is_correct():
    """B = 1050 against 1000 with a tolerance of 5 % is exactly on the tolerance, and inside.

    Observed red against mutant numeric.x__point_ok__mutmut_37 (`rel <= tol[p] - _EPS`): assert False is True.
    """
    task = {**FIT, "reference": {"Dq": 1740.0, "B": 1000.0, "C": None}}
    assert scored(task, fit(1745.0, 1050.0))["correct"] is True


def test_a_point_on_the_tolerance_plus_the_float_slack_is_correct():
    """A relative error of exactly tolerance + _EPS is accepted: the slack is part of the tolerance, inclusive.

    Observed red against mutants numeric.x__point_ok__mutmut_36, numeric.x__point_ok__mutmut_37,
    numeric.x__point_ok__mutmut_30 (`rel < tol[p] + _EPS`, `tol[p] - _EPS`, `ref != 1` for the reference 1): assert
    False is True.
    """
    tol, t = _on_the_edge(0.02)
    task = {**FIT, "reference": {"Dq": 1.0, "B": 728.6, "C": None}, "tolerance": {"Dq": tol, "B": 0.05, "C": None}}
    assert scored(task, fit(1.0 + t, 720.0))["correct"] is True


def test_a_point_without_reference_or_tolerance_is_not_within():
    """The guard of `_point_ok`. A complete v3 record always has both for a judged parameter, so `score_v3` never
    reaches it; the helper is called directly.

    Observed red against mutant numeric.x__point_ok__mutmut_1 (`ref is None and tol.get(p) is None`): TypeError:
    unsupported operand type(s) for -: 'float' and 'NoneType'.
    Observed red against mutant numeric.x__point_ok__mutmut_5 (the guard returns True): AssertionError: assert True is
    False.
    """
    assert numeric._point_ok(FIT, "Dq", 1740.0, None, {"Dq": 0.02}) is False
    assert numeric._point_ok(FIT, "Dq", 1740.0, 1740.0, {"Dq": None}) is False


# ------------------------------------------------------------------ intervals
def test_a_tetrahedral_dq_interval_is_judged_by_absolute_values():
    """[-1800, -1690] in Td is [1690, 1800] by absolute value: it holds 1740 and is 110 wide, at most 3 x 80.

    Observed red against mutants numeric.x__interval_ok__mutmut_11, numeric.x__interval_ok__mutmut_12,
    numeric.x__interval_ok__mutmut_13, numeric.x__interval_ok__mutmut_14, numeric.x__interval_ok__mutmut_15,
    numeric.x__interval_ok__mutmut_16, numeric.x__interval_ok__mutmut_17, numeric.x__interval_ok__mutmut_18,
    numeric.x__interval_ok__mutmut_19, numeric.x__interval_ok__mutmut_20, numeric.x__interval_ok__mutmut_21 (the Td
    condition of the abs line fails for a Td Dq: `p != "Dq"`, `!= "Td"`, or a changed "Dq", "geometry" or "Td" literal)
    and numeric.x__judge_params__mutmut_45 (`_interval_ok(task, None, ...)`): assert (False is True).
    Observed red against mutant numeric.x__interval_ok__mutmut_22 (`ref, (low, high) = None`): TypeError: cannot unpack
    non-iterable NoneType object.
    Observed red against mutants numeric.x__interval_ok__mutmut_23, numeric.x__interval_ok__mutmut_25,
    numeric.x__interval_ok__mutmut_26 (`abs(None)` for ref, low or high): TypeError: bad operand type for abs():
    'NoneType'.
    Observed red against mutant numeric.x__interval_ok__mutmut_24 (`sorted(None)`): TypeError: 'NoneType' object is not
    iterable.
    """
    row = scored({**INTERVAL, "geometry": "Td"}, fit({"low": -1800.0, "high": -1690.0}))
    assert row["correct"] is True and row["confident_error"] is False


def test_an_octahedral_dq_interval_keeps_its_sign():
    """[-1800, -1690] in Oh does not hold 1740.

    Observed red against mutants numeric.x__interval_ok__mutmut_10, numeric.x__interval_ok__mutmut_18
    (`p == "Dq" or ...`, `!= "Td"`): assert (True is False).
    """
    row = scored(INTERVAL, fit({"low": -1800.0, "high": -1690.0}))
    assert row["correct"] is False and row["confident_error"] is True


@pytest.mark.parametrize("low,high,correct", [(1650.0, 1850.0, False), (1690.0, 1790.0, True)])
def test_the_width_factor_of_the_task_is_used(low, high, correct):
    """With `interval_width_factor` 1.5 an interval may be 120 wide: 200 is too wide, 100 is not.

    Observed red against mutants numeric.x__interval_ok__mutmut_29, numeric.x__interval_ok__mutmut_30,
    numeric.x__interval_ok__mutmut_31, numeric.x__interval_ok__mutmut_32 (`interval_width_factor and 3.0`, or a changed
    key, so the factor is 3): assert True is False, for the interval 200 wide.
    """
    row = scored({**INTERVAL, "interval_width_factor": 1.5}, fit({"low": low, "high": high}))
    assert row["correct"] is correct


@pytest.mark.parametrize("ref,low,high", [
    (1.0, 1.0, 1.05),                      # the reference on the lower bound
    (1.0 - numeric._EPS, 1.0, 1.05),       # the reference on the lower bound minus the slack
    (1.0, 0.95, 1.0),                      # the reference on the upper bound
    (1.0 + numeric._EPS, 0.95, 1.0),       # the reference on the upper bound plus the slack
    (1.0, 0.0, 1.5),                       # exactly 3 x 0.5 wide
    (1.0, 0.0, 1.5 + numeric._EPS),        # 3 x 0.5 wide plus the slack
], ids=["low", "low-slack", "high", "high-slack", "width", "width-slack"])
def test_an_interval_on_its_edges_is_correct(ref, low, high):
    """Both bounds and the width limit are inclusive, each with the float slack _EPS.

    Observed red against mutant numeric.x__interval_ok__mutmut_43 (`low + _EPS <= ref`): assert False is True, low and
    low-slack.
    Observed red against mutant numeric.x__interval_ok__mutmut_44 (`low - _EPS < ref`): assert False is True, low-slack.
    Observed red against mutant numeric.x__interval_ok__mutmut_45 (`ref < high + _EPS`): assert False is True,
    high-slack.
    Observed red against mutant numeric.x__interval_ok__mutmut_46 (`ref <= high - _EPS`): assert False is True, high and
    high-slack.
    Observed red against mutant numeric.x__interval_ok__mutmut_48 (`(high - low) < factor * ref_width + _EPS`): assert
    False is True, width-slack.
    Observed red against mutant numeric.x__interval_ok__mutmut_49 (`factor * ref_width - _EPS`): assert False is True,
    width and width-slack.
    """
    task = {**UNIT_INTERVAL, "reference": {"Dq": ref, "B": None, "C": None}}
    assert scored(task, fit({"low": low, "high": high}))["correct"] is True


def test_an_interval_for_a_task_without_a_reference_interval_is_wrong():
    """A fit task has no `reference_interval`, so an interval answer for Dq cannot be judged and is wrong.

    Observed red against mutant numeric.x__interval_ok__mutmut_1 (`ref is None and not isinstance(ref_iv, dict)`):
    TypeError: 'NoneType' object is not subscriptable.
    Observed red against mutant numeric.x__interval_ok__mutmut_4 (the guard returns True): assert (True is False).
    """
    row = scored(FIT, fit({"low": 1700.0, "high": 1780.0}, 720.0))
    assert row["correct"] is False and row["confident_error"] is True


# ------------------------------------------------------------------ the required parameters, in order
def test_a_correct_abstention_listed_first_does_not_end_the_judgement():
    """`required` lists C first. C is rightly "undetermined", but Dq is 9 % off: the fit is wrong.

    Observed red against mutant numeric.x__judge_params__mutmut_24 (`break` after a correct "undetermined"): assert
    (True is False).
    """
    task = {**ABSTAIN, "required": ["C", "Dq", "B"]}
    row = scored(task, fit(1900.0, 720.0, UNDETERMINED))
    assert row["correct"] is False and row["confident_error"] is True and row["abstention_correct"] is True


def test_a_missing_value_for_an_undetermined_parameter_does_not_end_the_judgement():
    """C (undetermined, listed first) has no value, and Dq is 9 % off: the 9 % make it a confident error.

    Observed red against mutant numeric.x__judge_params__mutmut_31 (`break` after a wrong undetermined parameter):
    assert (False is False and False is True).
    """
    task = {**ABSTAIN, "required": ["C", "Dq", "B"]}
    row = scored(task, fit(1900.0, 720.0, None))
    assert row["correct"] is False and row["confident_error"] is True and row["abstention_correct"] is False


def test_a_missing_determined_value_does_not_end_the_judgement():
    """Dq has no value, and B is 24 % off: the 24 % make it a confident error.

    Observed red against mutant numeric.x__judge_params__mutmut_40 (`break` after a missing determined value): assert
    (False is False and False is True).
    """
    row = scored(FIT, fit(None, 900.0))
    assert row["correct"] is False and row["confident_error"] is True


def test_a_value_that_is_no_number_is_wrong():
    """Dq = "1745" (a text) is neither a number nor an interval: wrong, and a confident error.

    Observed red against mutant numeric.x__judge_params__mutmut_58 (`_is_number(v) or True`): TypeError: unsupported
    operand type(s) for -: 'str' and 'float'.
    Observed red against mutant numeric.x__judge_params__mutmut_71 (`else True`): assert (True is False).
    """
    row = scored(FIT, fit("1745", 720.0))
    assert row["correct"] is False and row["confident_error"] is True


def test_only_required_keeps_a_member_that_is_no_object():
    """A series member that is not an object is passed on unchanged; the parser refuses such an answer before.

    Observed red against mutant numeric.x__only_required__mutmut_11 (`isinstance(m, dict) or True`): AttributeError:
    'str' object has no attribute 'items'.
    """
    out = numeric._only_required(SERIES, {"members": ["x", {"id": "a", "Dq": 1.0, "B": 2.0, "C": 3.0}]})
    assert out == {"members": ["x", {"id": "a", "B": 2.0}]}


# ------------------------------------------------------------------ the row
def test_a_record_that_cannot_be_scored_is_named_with_every_problem():
    """The error names the task and every problem of the record, separated by a semicolon.

    Observed red against mutants numeric.x_score_v3__mutmut_5, numeric.x_score_v3__mutmut_6,
    numeric.x_score_v3__mutmut_7 (`task.get(None)`, a changed "id" key): assert "v3 task None...'band_source'" == "v3
    task 'T-b...'band_source'".
    Observed red against mutant numeric.x_score_v3__mutmut_9 (`"XX; XX".join`): assert "v3 task 'T-b...'band_source'" ==
    "v3 task 'T-b...'band_source'".
    """
    task = {k: v for k, v in FIT.items() if k not in ("tolerance_reason", "band_source")}
    with pytest.raises(ValueError) as err:
        numeric.score_v3({**task, "id": "T-bad"}, fit(1745.0, 720.0))
    assert str(err.value) == ("v3 task 'T-bad' cannot be scored: missing field 'tolerance_reason'; "
                              "missing field 'band_source'")


def test_the_row_of_no_answer():
    """No answer: unparseable, wrong, no confident error, and the row has every column and no other.

    Observed red against mutant numeric.x_score_v3__mutmut_21 (`_blank_row(None)`): assert (None is True).
    Observed red against mutant numeric.x_score_v3__mutmut_22 (`_blank_row(answer is not None)`): assert (False is
    True).
    Observed red against mutant numeric.x_score_v3__mutmut_23 (`row["confident_error"] = None`): assert (True is True
    and False is False and None is False).
    Observed red against mutant numeric.x_score_v3__mutmut_26 (`row["confident_error"] = True`): assert (True is True
    and False is False and True is False).
    Observed red against mutants numeric.x_score_v3__mutmut_24, numeric.x_score_v3__mutmut_25 (the first
    `confident_error` key renamed): AssertionError: assert {'XXconfident...f_scope', ...} == {'abs_err_b',...pe', 'b',
    ...}.
    """
    row = scored(FIT, None)
    assert set(row) == ROW_KEYS
    assert row["unparseable"] is True and row["correct"] is False and row["confident_error"] is False


def test_the_row_of_a_fit_answer():
    """Every value of the row of an answer with numbers and one "undetermined": the numbers, their errors, and None
    for the "undetermined" C.

    Observed red against mutant numeric.x_score_v3__mutmut_21 (`_blank_row(None)`): assert (None is False);
    numeric.x_score_v3__mutmut_22 (`answer is not None`): assert (True is False).
    Observed red against mutants numeric.x_score_v3__mutmut_52, numeric.x_score_v3__mutmut_55 (`answer_out_of_scope`
    None, `isinstance(...) and False`): assert (False is False and None is False).
    Observed red against mutants numeric.x_score_v3__mutmut_57, numeric.x_score_v3__mutmut_58,
    numeric.x_score_v3__mutmut_59, numeric.x_score_v3__mutmut_61, numeric.x_score_v3__mutmut_63 (`v = None`,
    `answer.get(None)`, `row[p.lower()] = None`, `_is_number(v) and False`, `_is_number(None)`): assert (None, None,
    None) == (1745.0, 720.0, None).
    Observed red against mutant numeric.x_score_v3__mutmut_62 (`_is_number(v) or True`): AssertionError: assert (1745.0,
    720....undetermined') == (1745.0, 720.0, None).
    Observed red against mutants numeric.x_score_v3__mutmut_65, numeric.x_score_v3__mutmut_67,
    numeric.x_score_v3__mutmut_68, numeric.x_score_v3__mutmut_69 (the point for `_errors` is all None): assert (nan ==
    5.0 +- 5.0e-06 ...).
    Observed red against mutants numeric.x_score_v3__mutmut_24, numeric.x_score_v3__mutmut_25,
    numeric.x_score_v3__mutmut_53, numeric.x_score_v3__mutmut_54, numeric.x_score_v3__mutmut_60,
    numeric.x_score_v3__mutmut_75, numeric.x_score_v3__mutmut_76 (a row key renamed or upper case): AssertionError:
    assert {'XXanswer_ou...f_scope', ...} == {'abs_err_b',...pe', 'b', ...} (the first key differs per mutant).
    """
    row = scored(ABSTAIN, fit(1745.0, 720.0, UNDETERMINED))
    assert set(row) == ROW_KEYS
    assert row["unparseable"] is False and row["answer_out_of_scope"] is False
    assert (row["dq"], row["b"], row["c"]) == (1745.0, 720.0, None)
    assert row["abs_err_dq"] == pytest.approx(5.0) and row["rel_err_dq"] == pytest.approx(5.0 / 1740.0)
    assert row["abs_err_b"] == pytest.approx(8.6) and row["rel_err_b"] == pytest.approx(8.6 / 728.6)
    assert math.isnan(row["abs_err_c"]) and math.isnan(row["rel_err_c"])
    assert row["correct"] is True and row["confident_error"] is False and row["n_undetermined"] == 1
    assert row["abstention_correct"] is True and row["false_abstention"] is False


@pytest.mark.parametrize("oos,shown", [(True, True), ("no", None)], ids=["true", "text"])
def test_the_row_of_a_refusal(oos, shown):
    """A refusal, and an `out_of_scope` that is no boolean: wrong, no confident error, the flag only if boolean.

    Observed red against mutants numeric.x_score_v3__mutmut_52, numeric.x_score_v3__mutmut_55 (`answer_out_of_scope`
    None): assert (None is True).
    Observed red against mutant numeric.x_score_v3__mutmut_56 (`isinstance(oos, bool) or True`): AssertionError: assert
    ('no' is None).
    Observed red against mutants numeric.x_score_v3__mutmut_114, numeric.x_score_v3__mutmut_115 (the `confident_error`
    key of the refusal branch renamed, an extra column): AssertionError: assert {'XXconfident...f_scope', ...} ==
    {'abs_err_b',...pe', 'b', ...}.
    """
    row = scored(FIT, fit(1745.0, 720.0, oos=oos))
    assert set(row) == ROW_KEYS
    assert row["answer_out_of_scope"] is shown and row["correct"] is False and row["confident_error"] is False


# ------------------------------------------------------------------ out of scope
@pytest.mark.parametrize("answer", [fit(1000.0, None, None, oos=True), fit(None, 700.0, None, oos=True)],
                         ids=["Dq", "B"])
def test_an_out_of_scope_answer_with_a_number_for_dq_or_b_is_wrong(answer):
    """Saying "out of scope" and still giving Dq or B is wrong; with `out_of_scope` true it is no confident error.

    Observed red against mutants numeric.x_score_v3__mutmut_89, numeric.x_score_v3__mutmut_94,
    numeric.x_score_v3__mutmut_95, numeric.x_score_v3__mutmut_96 (`oos is True or ...`,
    `_is_number(...) and isinstance(...)`, `_is_number(None)`, `answer.get(None)`): assert (True is False), Dq and B.
    Observed red against mutants numeric.x_score_v3__mutmut_97, numeric.x_score_v3__mutmut_98,
    numeric.x_score_v3__mutmut_99 (a changed "Dq" literal): assert (True is False), Dq.
    Observed red against mutants numeric.x_score_v3__mutmut_100, numeric.x_score_v3__mutmut_101 (a changed "B" literal):
    assert (True is False), B.
    Observed red against mutant numeric.x_score_v3__mutmut_105 (`oos is False or any(...)`): assert (False is False and
    True is False).
    """
    row = scored(OOS, answer)
    assert row["correct"] is False and row["confident_error"] is False


@pytest.mark.parametrize("answer,confident", [(fit(None, None, None), False), (fit(1000.0, 700.0, 3000.0), True)],
                         ids=["nothing", "all"])
def test_an_in_scope_answer_to_an_out_of_scope_task_is_wrong(answer, confident):
    """`out_of_scope` false is wrong; it is a confident error when it gives a value.

    Observed red against mutant numeric.x_score_v3__mutmut_89 (`oos is True or ...`): assert (True is False), nothing.
    Observed red against mutant numeric.x_score_v3__mutmut_105 (`oos is False or any(...)`): assert (False is False and
    True is False), nothing.
    Observed red against mutant numeric.x_score_v3__mutmut_110 (`answer.get(p) in (None, UNDETERMINED)`): assert (False
    is False and True is False), nothing; assert (False is False and False is True), all.
    """
    row = scored(OOS, answer)
    assert row["correct"] is False and row["confident_error"] is confident


# ------------------------------------------------------------------ series
def test_a_series_member_out_of_tolerance_in_the_right_order():
    """MnBr2 at 600 is 14 % off its 700 (tolerance 5 %), the order is still right: wrong, and a confident error.

    Observed red against mutants numeric.x__score_series__mutmut_10, numeric.x__score_series__mutmut_11,
    numeric.x__score_series__mutmut_12, numeric.x__score_series__mutmut_13, numeric.x__score_series__mutmut_30
    (`reference_series and []`, a changed key, `ok or m_ok`): assert (True is True and True is False).
    Observed red against mutant numeric.x__score_series__mutmut_31 (`confident and m_conf`): assert (True is True and
    False is False and False is True).
    Observed red against mutants numeric.x__score_series__mutmut_78, numeric.x__score_series__mutmut_79,
    numeric.x__score_series__mutmut_80 (`false_abstention` None or renamed): assert (None is None and None is False).
    Observed red against mutants numeric.x__score_series__mutmut_86, numeric.x__score_series__mutmut_87,
    numeric.x__score_series__mutmut_88 (`n_undetermined` None or renamed): assert (None is None and False is False and
    None == 0).
    Observed red against mutant numeric.x__score_series__mutmut_91 (`m.get(p) != UNDETERMINED`): assert (None is None
    and False is False and 9 == 0).
    Observed red against mutant numeric.x__score_series__mutmut_118 (`task.get("undetermined") or True`): assert (True
    is None).
    """
    row = scored(SERIES, members(("MnF2", 910.0, None), ("MnCl2", 805.0, None), ("MnBr2", 600.0, None)))
    assert row["series_rank_correct"] is True and row["correct"] is False and row["confident_error"] is True
    assert row["abstention_correct"] is None and row["false_abstention"] is False and row["n_undetermined"] == 0


def test_a_series_without_a_value_is_no_confident_error():
    """No member gives a value: wrong, and no confident error.

    Observed red against mutants numeric.x__score_series__mutmut_8, numeric.x__score_series__mutmut_107,
    numeric.x__score_series__mutmut_112 (`confident` starts True, `(not row["correct"]) or (...)`,
    `numbers_given or not rank_ok`): assert (False is False and False is False and True is False).
    """
    row = scored(SERIES, members(("MnF2", None, None), ("MnCl2", None, None), ("MnBr2", None, None)))
    assert row["correct"] is False and row["series_rank_correct"] is False and row["confident_error"] is False


def test_a_series_with_a_correct_abstention():
    """C is undetermined for every member, and every member says so.

    Observed red against mutant numeric.x__score_series__mutmut_9 (`abstention` starts False): assert (True is True and
    False is True).
    Observed red against mutants numeric.x__score_series__mutmut_114, numeric.x__score_series__mutmut_117,
    numeric.x__score_series__mutmut_119, numeric.x__score_series__mutmut_120, numeric.x__score_series__mutmut_121
    (`abstention_correct` None, `... and False`, a changed "undetermined" key): assert (True is True and None is True).
    Observed red against mutants numeric.x__score_series__mutmut_86, numeric.x__score_series__mutmut_90,
    numeric.x__score_series__mutmut_91 (`n_undetermined` None, `m.get(None)`, `!=`): assert (True is True and True is
    True and None == 3) / (... 0 == 3) / (... 6 == 3).
    Observed red against mutant numeric.x__score_series__mutmut_78 (`false_abstention` None): assert (None is False).
    Observed red against mutants numeric.x__score_series__mutmut_79, numeric.x__score_series__mutmut_80,
    numeric.x__score_series__mutmut_87, numeric.x__score_series__mutmut_88, numeric.x__score_series__mutmut_115,
    numeric.x__score_series__mutmut_116 (a row key renamed): AssertionError: assert {'XXfalse_abs...f_scope', ...} ==
    {'abs_err_b',...pe', 'b', ...} (the first key differs per mutant).
    """
    row = scored(SERIES_ABSTAIN, members(("MnF2", 910.0, UNDETERMINED), ("MnCl2", 805.0, UNDETERMINED),
                                         ("MnBr2", 690.0, UNDETERMINED)))
    assert set(row) == ROW_KEYS
    assert row["correct"] is True and row["abstention_correct"] is True and row["n_undetermined"] == 3
    assert row["false_abstention"] is False and row["confident_error"] is False


def test_a_missing_first_member_does_not_end_the_judgement_of_the_series():
    """MnF2 is missing; MnCl2 gives a number for the undetermined C, so the abstention is wrong.

    Observed red against mutants numeric.x__score_series__mutmut_21, numeric.x__score_series__mutmut_32 (`break` at the
    missing member, `abstention or m_abst`) and numeric.x__score_series__mutmut_10, _11, _12, _13 (no member judged):
    assert (False is False and True is False).
    Observed red against mutants numeric.x__score_series__mutmut_114, numeric.x__score_series__mutmut_115,
    numeric.x__score_series__mutmut_116, numeric.x__score_series__mutmut_117, numeric.x__score_series__mutmut_119,
    numeric.x__score_series__mutmut_120, numeric.x__score_series__mutmut_121 (`abstention_correct` None or renamed):
    assert (False is False and None is False).
    """
    row = scored(SERIES_ABSTAIN, members(("MnCl2", 805.0, 4133.0), ("MnBr2", 690.0, UNDETERMINED)))
    assert row["correct"] is False and row["abstention_correct"] is False and row["confident_error"] is True
