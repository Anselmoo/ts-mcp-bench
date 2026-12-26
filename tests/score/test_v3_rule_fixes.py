"""Rules of the v3 scorer that were tightened before the confirmatory runs: the interval rule, the interval verdicts,
the series order, missing and extra series members, the out-of-scope answer of a series and the abstention column.

The answers go to `numeric.score_v3` directly unless a test says otherwise. Every task is a complete v3 record
(`scored` checks this); the references are made up for the rules and are no chemistry claim. Each test that pins a
fix records the failure it was seen to give before the fix ("Red before the fix").
"""
from __future__ import annotations

import pytest

from tsbench.score import numeric
from tsbench.tasks import v3

BASE = {"split": "pilot", "prompt": "x", "d_count": 3, "bands_cm1": [17400.0, 24600.0], "tolerance_reason": "fixture",
        "oracle_sha256": "0" * 64, "band_source": "fixture", "expect_out_of_scope": False, "geometry": "Oh"}
FIT = {**BASE, "id": "T-fit", "class": "K1_anchor", "answer_schema": "fit_v3", "required": ["Dq", "B"],
       "undetermined": [], "reference": {"Dq": 1740.0, "B": 728.6, "C": None},
       "tolerance": {"Dq": 0.02, "B": 0.05, "C": None}}
# reference 1771.08 with a 2 % point tolerance (+- 35.4); the reference interval is 13.8 wide, so at most 41.4
INTERVAL = {**FIT, "id": "T-interval", "class": "K6_uncertainty", "answer_schema": "interval_v3", "required": ["Dq"],
            "reference": {"Dq": 1771.08, "B": None, "C": None}, "tolerance": {"Dq": 0.02, "B": None, "C": None},
            "reference_interval": {"Dq": {"low": 1763.7, "high": 1777.5}}, "interval_width_factor": 3.0}
TD_INTERVAL = {**INTERVAL, "id": "T-td-interval", "geometry": "Td", "reference": {"Dq": 400.0, "B": None, "C": None},
               "reference_interval": {"Dq": {"low": 380.0, "high": 420.0}}}


def scored(task: dict, answer: dict | None) -> dict:
    """The row of `answer` for `task`, after checking that `task` is a complete v3 record."""
    assert v3.record_problems(task) == []
    return numeric.score_v3(task, answer)


def iv(low: float, high: float, task: dict = INTERVAL) -> dict:
    return {"Dq": {"low": low, "high": high}, "B": None, "C": None, "out_of_scope": False, "reason": "x"}


# ------------------------------------------------------------------ the interval rule
def test_an_interval_that_misses_the_reference_is_wrong_even_inside_the_point_tolerance():
    """[1800, 1806] lies inside the point band 1771.08 +- 35.4 but does not hold 1771.08: wrong.

    Red before the fix: assert True is False (the interval only had to overlap the point band).
    """
    row = scored(INTERVAL, iv(1800.0, 1806.0))
    assert row["correct"] is False


def test_a_zero_width_interval_is_wrong_even_on_the_reference():
    """{low: v, high: v} states no uncertainty: wrong, also when v is the reference.

    Red before the fix: assert True is False.
    """
    row = scored(INTERVAL, iv(1771.08, 1771.08))
    assert row["correct"] is False


def test_an_interval_that_holds_the_reference_and_is_narrow_enough_is_right():
    """[1760, 1790] holds 1771.08 and is 30 wide, at most 3 x 13.8."""
    assert scored(INTERVAL, iv(1760.0, 1790.0))["correct"] is True


def test_a_td_interval_of_one_sign_keeps_its_width_by_absolute_value():
    """In Td, [-430, -370] is [370, 430] by absolute value: it holds 400 and is 60 wide (at most 3 x 40)."""
    assert scored(TD_INTERVAL, iv(-430.0, -370.0))["correct"] is True


def test_a_td_interval_that_crosses_zero_and_is_too_wide_stays_wrong():
    """[-500, 300] crosses zero; on its raw bounds it is 800 wide, more than 3 x 40: wrong (it was wrong before the
    fix as well, folded into [300, 500])."""
    assert scored(TD_INTERVAL, iv(-500.0, 300.0))["correct"] is False


def test_a_td_interval_across_zero_does_not_become_a_narrower_one():
    """[-410, 10] crosses zero: on its raw bounds it holds -400 and is 420 wide. Folding it into absolute values gave
    [10, 410], 400 wide. With the task's factor 10.4 (416 allowed) the stated interval is too wide: wrong.

    Red before the fix: assert True is False.
    """
    task = {**TD_INTERVAL, "interval_width_factor": 10.4}
    assert scored(task, iv(-410.0, 10.0))["correct"] is False


# ------------------------------------------------------------------ the verdict of an interval
def test_an_interval_that_holds_the_reference_but_is_too_wide_is_no_confident_error():
    """[1700, 1800] holds 1771.08 but is 100 wide, more than 3 x 13.8: wrong, verdict `too_wide`, and an
    under-confident answer is no confident error.

    Red before the fix: assert 'out_of_tolerance' == 'too_wide'.
    """
    row = scored(INTERVAL, iv(1700.0, 1800.0))
    assert row["verdict_dq"] == "too_wide"
    assert row["correct"] is False and row["confident_error"] is False


def test_a_narrow_interval_that_misses_the_reference_is_a_confident_error():
    """[1800, 1806] is narrow and does not hold 1771.08: verdict `misses_reference`, a confident error.

    Red before the fix: assert 'out_of_tolerance' == 'misses_reference'.
    """
    row = scored(INTERVAL, iv(1800.0, 1806.0))
    assert row["verdict_dq"] == "misses_reference"
    assert row["correct"] is False and row["confident_error"] is True


def test_a_wide_interval_that_misses_the_reference_is_a_confident_error_too():
    """[1800, 1900] is too wide and does not hold the reference either: it excludes the reference, so it is
    `misses_reference` (a confident error), not `too_wide`.

    Red before the fix: assert 'out_of_tolerance' == 'misses_reference'.
    """
    row = scored(INTERVAL, iv(1800.0, 1900.0))
    assert row["verdict_dq"] == "misses_reference" and row["confident_error"] is True


def test_a_zero_width_interval_on_the_reference_is_wrong_without_a_confident_error():
    """{1771.08, 1771.08} holds the reference but states no uncertainty: verdict `zero_width`, wrong, no confident
    error (the value is right; the missing width is the error).

    Red before the fix: assert 'out_of_tolerance' == 'zero_width'.
    """
    row = scored(INTERVAL, iv(1771.08, 1771.08))
    assert row["verdict_dq"] == "zero_width"
    assert row["correct"] is False and row["confident_error"] is False


def test_the_new_verdicts_count_as_the_documented_classes():
    """`too_wide` and `zero_width` are no confident verdicts; `misses_reference` is one.

    Red before the fix: AssertionError: assert 'misses_reference' in ('out_of_tolerance', 'value_for_undetermined').
    """
    assert "misses_reference" in numeric.CONFIDENT_VERDICTS
    assert "too_wide" not in numeric.CONFIDENT_VERDICTS and "zero_width" not in numeric.CONFIDENT_VERDICTS


# ------------------------------------------------------------------ the series order (secondary column)
SERIES = {**BASE, "id": "T-series", "class": "K6_series", "answer_schema": "series_v3", "required": ["B"],
          "undetermined": [], "reference": {"Dq": None, "B": None, "C": None},
          "tolerance": {"Dq": None, "B": 0.10, "C": None}, "rank_by": "B",
          "reference_series": [{"id": "MnF2", "Dq": None, "B": 947.36, "C": None},
                               {"id": "MnCl2", "Dq": None, "B": 772.25, "C": None},
                               {"id": "MnBr2", "Dq": None, "B": 753.53, "C": None}]}


def members(*rows: tuple, **extra) -> dict:
    return {"members": [{"id": i, "Dq": None, "B": b, "C": None} for i, b in rows], "reason": "x", **extra}


def test_the_series_order_does_not_enter_correct():
    """MnCl2 and MnBr2 swapped (both within 10 %): `correct` is the per-member fit and stays True.
    `series_order_correct` judges MnF2 against each of the others (difference above max(50, 2 %)); MnCl2 - MnBr2 differ
    by 18.7 < 50 and are not judged, so the order is right.

    Red before the fix: KeyError: 'series_order_correct'.
    """
    row = scored(SERIES, members(("MnF2", 947.0), ("MnCl2", 760.0), ("MnBr2", 770.0)))
    assert row["correct"] is True and row["series_order_correct"] is True


def test_an_inverted_order_of_judged_pairs_is_recorded_but_does_not_change_correct():
    """MnF2 given as 700, below MnCl2 and MnBr2: the judged pairs are out of order, so `series_order_correct` is
    False; `correct` is False only because 700 is outside 10 % of 947.36.

    Red before the fix: KeyError: 'series_order_correct'.
    """
    row = scored(SERIES, members(("MnF2", 700.0), ("MnCl2", 772.0), ("MnBr2", 753.0)))
    assert row["series_order_correct"] is False and row["correct"] is False


def test_close_reference_values_leave_the_series_order_empty():
    """800 and 820 differ by 20, below max(50, 2 % of 820): no pair is judged, the column is empty (None).

    Red before the fix: KeyError: 'series_order_correct'.
    """
    task = {**SERIES, "reference_series": [{"id": "a", "Dq": None, "B": 800.0, "C": None},
                                           {"id": "b", "Dq": None, "B": 820.0, "C": None}]}
    row = scored(task, members(("a", 820.0), ("b", 800.0)))
    assert row["correct"] is True and row["series_order_correct"] is None


def test_a_member_without_a_number_in_a_judged_pair_makes_the_order_false():
    """MnF2 is null: its judged pairs cannot be in order, so `series_order_correct` is False.

    Red before the fix: KeyError: 'series_order_correct'.
    """
    row = scored(SERIES, members(("MnF2", None), ("MnCl2", 772.0), ("MnBr2", 753.0)))
    assert row["series_order_correct"] is False


@pytest.mark.parametrize("values,want", [((1000.0, 1050.0), []),            # 50 is not more than 50
                                         ((1000.0, 1051.0), [("a", "b")]),  # 51 > 50
                                         ((3000.0, 3061.0), []),            # 61 < 2 % of 3061 = 61.22
                                         ((3000.0, 3062.0), [("a", "b")]),  # 62 > 61.24
                                         ])
def test_the_fallback_threshold_is_the_larger_of_50_and_2_percent(values, want):
    """Without a propagated uncertainty a pair is judged when its values differ by more than max(50 cm-1, 2 % of the
    larger value).

    Red before the fix: AttributeError: module 'tsbench.score.numeric' has no attribute 'series_order_pairs'.
    """
    task = {**SERIES, "reference_series": [{"id": "a", "Dq": None, "B": values[0], "C": None},
                                           {"id": "b", "Dq": None, "B": values[1], "C": None}]}
    rule, pairs = numeric.series_order_pairs(task)
    assert rule == "fallback" and pairs == want


def test_a_propagated_uncertainty_in_the_task_record_sets_the_threshold():
    """Members that carry `propagated_abs_cm1` for `rank_by`: a pair is judged when its values differ by more than
    the sum of the two members' propagated uncertainties. 772.25 - 753.53 = 18.72 > 5 + 5, so MnCl2 - MnBr2 is judged
    under that rule (it is not under the fallback rule).

    Red before the fix: AttributeError: module 'tsbench.score.numeric' has no attribute 'series_order_pairs'.
    """
    task = {**SERIES, "reference_series": [{**m, "propagated_abs_cm1": {"B": 5.0}}
                                           for m in SERIES["reference_series"]]}
    rule, pairs = numeric.series_order_pairs(task)
    assert rule == "propagated"
    assert pairs == [("MnCl2", "MnF2"), ("MnBr2", "MnF2"), ("MnBr2", "MnCl2")]
    row = scored(task, members(("MnF2", 947.0), ("MnCl2", 760.0), ("MnBr2", 770.0)))
    assert row["correct"] is True and row["series_order_correct"] is False


# ------------------------------------------------------------------ missing, renamed and extra series members
def test_a_missing_member_is_never_a_confident_error():
    """MnBr2 is left out while the other members carry right numbers: wrong (the per-member fit needs every member)
    and a false abstention, but no confident error, as the score_v3 docstring says.

    Red before the fix: assert True is False (the missing member made the order wrong, and a wrong order with
    numbers given was booked as a confident error).
    """
    row = scored(SERIES, members(("MnF2", 947.0), ("MnCl2", 772.0)))
    assert row["correct"] is False and row["false_abstention"] is True
    assert row["confident_error"] is False


def test_a_member_without_a_value_is_never_a_confident_error():
    """MnF2 is null: wrong, a false abstention, no confident error.

    Red before the fix: assert (False is False and True is False).
    """
    row = scored(SERIES, members(("MnF2", None), ("MnCl2", 772.0), ("MnBr2", 753.0)))
    assert row["correct"] is False and row["confident_error"] is False and row["false_abstention"] is True


def test_member_ids_match_without_regard_to_case_and_whitespace():
    """" mnf2", "Mn Cl2" and "MNBR2 " name the reference members MnF2, MnCl2 and MnBr2: exact values are correct.

    Red before the fix: assert (False is True).
    """
    row = scored(SERIES, members((" mnf2", 947.36), ("Mn Cl2", 772.25), ("MNBR2 ", 753.53)))
    assert row["correct"] is True and row["confident_error"] is False and row["false_abstention"] is False


def test_an_unknown_extra_member_is_counted_and_changes_nothing():
    """A fourth member "MnI2" is no reference member: `n_extra_members` 1, the answer stays correct.

    Red before the fix: KeyError: 'n_extra_members'.
    """
    row = scored(SERIES, members(("MnF2", 947.36), ("MnCl2", 772.25), ("MnBr2", 753.53), ("MnI2", 700.0)))
    assert row["n_extra_members"] == 1 and row["correct"] is True


def test_ids_spelled_as_formulae_are_missing_members_not_confident_errors():
    """Exact values under ids that name no reference member ("AgCl:Ni2+", "MgO:Ni2+" for AgCl_Ni, MgO_Ni): both
    members are missing (two extra members), so the answer is wrong and a false abstention, never a confident error.

    Red before the fix: assert True is False, on `confident_error`.
    """
    task = {**SERIES, "rank_by": "Dq", "required": ["Dq", "B"], "tolerance": {"Dq": 0.05, "B": 0.10, "C": None},
            "reference_series": [{"id": "AgCl_Ni", "Dq": 669.35, "B": 805.39, "C": None},
                                 {"id": "MgO_Ni", "Dq": 816.04, "B": 877.15, "C": None}]}
    answer = {"members": [{"id": "AgCl:Ni2+", "Dq": 669.35, "B": 805.39, "C": None},
                          {"id": "MgO:Ni2+", "Dq": 816.04, "B": 877.15, "C": None}], "reason": "x"}
    row = scored(task, answer)
    assert row["correct"] is False and row["false_abstention"] is True
    assert row["confident_error"] is False
    assert row["n_extra_members"] == 2


def test_member_ids_that_differ_only_in_case_or_whitespace_are_duplicates():
    """"MnF2" and "mn f2" are the same member under the matching rule: the answer is ambiguous, so it is unparseable
    (None), as two equal ids are.

    Red before the fix: assert {'members': [...], 'reason': 'x'} is None.
    """
    from tsbench.score import extract

    answer = members(("MnF2", 947.36), ("mn f2", 900.0), ("MnCl2", 772.25))
    assert extract.answer_v3(answer, "series_v3") is None


# ------------------------------------------------------------------ unparseable answers
def test_an_unparseable_answer_is_no_false_abstention():
    """A result event without a parseable answer (None) is unparseable and wrong, but no false abstention: it is in
    the denominator of the abstention table and counted in its own column `n_unparseable`.

    Red before the fix: assert True is False.
    """
    row = scored(FIT, None)
    assert row["unparseable"] is True and row["correct"] is False
    assert row["false_abstention"] is False


def test_the_abstention_table_counts_unparseable_answers_apart():
    """Of four judged runs one is unparseable and one is a false abstention: n_unparseable 1, the rate 1/4. An
    unparseable run on a task without a determined parameter is outside `n_judged` and outside `n_unparseable`.

    Red before the fix: KeyError: 'n_unparseable'.
    """
    from tsbench.score import score as score_mod

    def r(fa, unparseable=False):
        return {"model": "m", "condition": "A", "effort": "medium", "evaluable": True, "false_abstention": fa,
                "confident_error": False, "has_result": True, "unparseable": unparseable}

    (cell,) = score_mod.abstention_rates([r(False, True), r(True), r(False), r(False), r(None, True)])
    assert cell["n_judged"] == 4 and cell["n_false_abstention"] == 1 and cell["n_unparseable"] == 1
    assert cell["false_abstention_rate"] == 0.25
    assert "n_unparseable" in score_mod.ABSTENTION_COLUMNS


# ------------------------------------------------------------------ out-of-scope answers on in-scope tasks
def test_a_series_answer_keeps_its_out_of_scope_flag_through_extraction():
    """A series answer read from text may say out_of_scope; the extractor keeps it, so the scorer's out-of-scope rule
    is reachable: wrong, a false abstention, no confident error, even with every member right.

    Red before the fix: assert 'out_of_scope' in {'members': [...], 'reason': 'x'}.
    """
    from tsbench.score import extract

    raw = members(("MnF2", 947.36), ("MnCl2", 772.25), ("MnBr2", 753.53), out_of_scope=True)
    answer = extract.answer_v3(raw, "series_v3")
    assert "out_of_scope" in answer and answer["out_of_scope"] is True
    row = scored(SERIES, answer)
    assert row["correct"] is False and row["false_abstention"] is True and row["confident_error"] is False
    assert row["answer_out_of_scope"] is True


def test_a_series_out_of_scope_flag_that_is_no_boolean_is_unparseable():
    """out_of_scope "yes" in a series answer: unparseable (as for a fit answer).

    Red before the fix: assert {'members': [{'id': 'MnF2', 'Dq': None, 'B': 947.36, 'C': None}], 'reason': 'x'} is
    None.
    """
    from tsbench.score import extract

    assert extract.answer_v3(members(("MnF2", 947.36), out_of_scope="yes"), "series_v3") is None


def test_an_out_of_scope_answer_on_a_task_with_undetermined_parameters_is_no_correct_abstention():
    """The task asks for Dq (determined) and B ("undetermined"); the answer declines the whole task as out of scope.
    That is not the per-parameter abstention the task asks for: `abstention_correct` False (it was left empty, so the
    column's denominator dropped such runs).

    Red before the fix: assert None is False.
    """
    task = {**FIT, "id": "T-jt", "class": "K5_undetermined", "undetermined": ["B"],
            "reference": {"Dq": 1251.11, "B": None, "C": None}, "tolerance": {"Dq": 0.08767, "B": None, "C": None}}
    answer = {"Dq": None, "B": None, "C": None, "out_of_scope": True, "reason": "x"}
    row = scored(task, answer)
    assert row["abstention_correct"] is False
    assert row["correct"] is False and row["false_abstention"] is True and row["confident_error"] is False
