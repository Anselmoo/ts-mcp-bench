"""Edges of the Study 2 scoring rules that changed after the first mutation round and that no other test pins.

Covered: the interval rule (the interval must hold the reference point), the older series order column
(judged only between members whose tolerances separate them, `numeric.ranked_pairs` and `numeric._series_rank`), the
false-abstention definition (an "undetermined", null or missing determined parameter, an out_of_scope answer on an
in-scope task; an unparseable answer is none; `numeric._false_abstention`), the timeout rule of
`score.score_transcript` (a run without a result event is no abstention), the abstention table
(`score.abstention_rates`, its `n_timeout` column and the rate of a cell that judges nothing) and the cost
scores.csv reports for a run without a result event (`score.score_row`).

The answers go to `numeric.score_v3` directly, not through the parser. Every task is a complete v3 record (`scored`
checks this); the references are made up for the rules and are no chemistry claim. Each test names the mutants it was
seen to fail against (mutmut 3.8.1 names, module prefix tsbench.score omitted) with the observed failure.

Surviving mutants without a test, each equivalent for every record the scorer accepts:
numeric.x__false_abstention__mutmut_8, _10, _11, _12 (the `expect_out_of_scope` guard weakened or reading another
key): `v3.record_problems` refuses an out-of-scope record with a determined parameter, so the guard and the
`not determined` test that precedes it always agree, and `score_v3` is the only caller.
numeric.x_ranked_pairs__mutmut_39 (`a[key] <= b[key]` when choosing the pair's order): equal values differ by 0,
which is never more than a non-negative tolerance, so such a pair is never appended.
"""
from __future__ import annotations

import json
import math

import pytest

from tsbench.score import extract, numeric
from tsbench.score import score as score_mod
from tsbench.score.extract import UNDETERMINED, Transcript
from tsbench.tasks import v3

BASE = {"split": "pilot", "prompt": "x", "d_count": 3, "bands_cm1": [17400.0, 24600.0], "tolerance_reason": "fixture",
        "oracle_sha256": "0" * 64, "band_source": "fixture", "expect_out_of_scope": False, "geometry": "Oh"}
FIT = {**BASE, "id": "T-fit", "class": "K1_anchor", "answer_schema": "fit_v3", "required": ["Dq", "B"],
       "undetermined": [], "reference": {"Dq": 1740.0, "B": 728.6, "C": None},
       "tolerance": {"Dq": 0.02, "B": 0.05, "C": None}}
# reference Dq 1 with a point tolerance of 50 %: the point band is [0.5, 1.5]; the reference interval is 0.5 wide
INTERVAL = {**FIT, "id": "T-interval", "class": "K6_uncertainty", "answer_schema": "interval_v3", "required": ["Dq"],
            "reference": {"Dq": 1.0, "B": None, "C": None}, "tolerance": {"Dq": 0.5, "B": None, "C": None},
            "reference_interval": {"Dq": {"low": 0.75, "high": 1.25}}, "interval_width_factor": 3.0}
# 900, 800 and 700 at 5 %: every pair is separated (100 > 0.05 * 1700, 0.05 * 1500)
SERIES = {**BASE, "id": "T-series", "class": "K6_series", "answer_schema": "series_v3", "required": ["B"],
          "undetermined": [], "reference": {"Dq": None, "B": None, "C": None},
          "tolerance": {"Dq": None, "B": 0.05, "C": None}, "rank_by": "B",
          "reference_series": [{"id": "MnF2", "B": 900.0}, {"id": "MnCl2", "B": 800.0}, {"id": "MnBr2", "B": 700.0}]}
# 800, 810 and 820 at 5 %: no pair is separated, so the order is not judged
CLOSE_SERIES = {**SERIES, "id": "T-close-series",
                "reference_series": [{"id": "a", "B": 800.0}, {"id": "b", "B": 810.0}, {"id": "c", "B": 820.0}]}


def scored(task: dict, answer: dict | None) -> dict:
    """The row of `answer` for `task`, after checking that `task` is a complete v3 record."""
    assert v3.record_problems(task) == []
    return numeric.score_v3(task, answer)


def fit(dq=None, b=None, c=None, oos=False) -> dict:
    return {"Dq": dq, "B": b, "C": c, "out_of_scope": oos, "reason": "x"}


def interval(low: float, high: float) -> dict:
    return {"Dq": {"low": low, "high": high}, "B": None, "C": None, "out_of_scope": False, "reason": "x"}


def members(*rows: tuple, oos=None) -> dict:
    """A series answer from (id, B) pairs; `oos` adds an out_of_scope field."""
    out = {"members": [{"id": i, "Dq": None, "B": b, "C": None} for i, b in rows], "reason": "x"}
    if oos is not None:
        out["out_of_scope"] = oos
    return out


def _exact(target: float, sign: int) -> float:
    """x with x - sign * _EPS == target exactly (sign +1: x lies above target by the slack, -1: below)."""
    start = target + sign * numeric._EPS
    for k in range(-64, 65):
        x = start + k * math.ulp(start)
        if x - sign * numeric._EPS == target:
            return x
    raise AssertionError("no exact edge found")


# ------------------------------------------------------------------ interval overlap edges
def test_an_interval_just_above_the_reference_misses_it():
    """The interval [x, 2] with x - _EPS == 1.5 lies inside the point band [0.5, 1.5] only at its edge and does not
    hold the reference 1: wrong (the interval must hold the reference, not overlap the point band).

    Red before the fix: assert True is False.
    """
    low = _exact(1.5, +1)
    row = scored(INTERVAL, interval(low, 2.0))
    assert row["correct"] is False


def test_an_interval_just_below_the_reference_misses_it():
    """The interval [0, x] with x + _EPS == 0.5 does not hold the reference 1: wrong.

    Red before the fix: assert True is False.
    """
    high = _exact(0.5, -1)
    row = scored(INTERVAL, interval(0.0, high))
    assert row["correct"] is False


# ------------------------------------------------------------------ false abstention
def test_an_empty_answer_is_no_false_abstention():
    """No parseable answer on a task with a determined parameter: `false_abstention` is False (judged, not None); the
    run is counted as `unparseable` instead.

    Red before the fix: assert True is False.
    """
    row = scored(FIT, None)
    assert row["false_abstention"] is False and row["unparseable"] is True


@pytest.mark.parametrize("value", [None, UNDETERMINED], ids=["null", "undetermined"])
def test_a_null_or_undetermined_determined_parameter_is_a_false_abstention(value):
    """Dq left null, or marked "undetermined", while B is right: a false abstention either way.

    Observed red against mutant numeric.x__false_abstention__mutmut_17 (`is None and == UNDETERMINED`): assert
    (False is True), both cases.
    Observed red against mutant numeric.x__false_abstention__mutmut_20 (`a.get(None) == UNDETERMINED`): assert
    (False is True), undetermined.
    """
    row = scored(FIT, fit(value, 728.6))
    assert row["false_abstention"] is True and row["correct"] is False


def test_out_of_scope_on_an_in_scope_task_is_a_false_abstention_even_with_numbers():
    """An answer that says out_of_scope True on an in-scope task is a false abstention, even when its numbers are
    right.

    Observed red against mutants numeric.x_score_v3__mutmut_123 (None), numeric.x_score_v3__mutmut_128 and
    numeric.x_score_v3__mutmut_131 (out_of_scope not passed), numeric.x_score_v3__mutmut_132 (`oos is not True`),
    numeric.x_score_v3__mutmut_133 (`oos is False`): assert (False is True); mutmut_123
    gives assert (None is True).
    """
    row = scored(FIT, fit(1740.0, 728.6, oos=True))
    assert row["false_abstention"] is True and row["correct"] is False and row["confident_error"] is False


def test_an_answer_without_an_out_of_scope_bool_but_with_every_number_is_no_false_abstention():
    """out_of_scope missing (not a bool) and every determined parameter a number: not judged (`correct` False), but
    no abstention either.

    Observed red against mutant numeric.x_score_v3__mutmut_127 (the answer passed as None, i.e. empty): assert (True
    is False).
    Observed red against mutants numeric.x_score_v3__mutmut_123 (None): assert (None is False);
    numeric.x_score_v3__mutmut_132 (`oos is not True`): assert (True is False).
    """
    answer = fit(1740.0, 728.6)
    del answer["out_of_scope"]
    row = scored(FIT, answer)
    assert row["false_abstention"] is False and row["correct"] is False


def test_a_series_answer_that_says_out_of_scope_is_a_false_abstention():
    """Every member right, but the series answer says out_of_scope True: a false abstention.

    Observed red against mutants numeric.x__score_series__mutmut_46, numeric.x__score_series__mutmut_49 (out_of_scope
    not passed), numeric.x__score_series__mutmut_60, numeric.x__score_series__mutmut_61,
    numeric.x__score_series__mutmut_62 (another key read), numeric.x__score_series__mutmut_64 (`is False`): assert
    False is True.
    """
    row = scored(SERIES, members(("MnF2", 900.0), ("MnCl2", 800.0), ("MnBr2", 700.0), oos=True))
    assert row["false_abstention"] is True


def test_a_missing_series_member_is_a_false_abstention():
    """A reference member the answer leaves out has no value for the determined B: a false abstention.

    Observed red against mutants numeric.x__score_series__mutmut_56 (`or []` -> `and []`),
    numeric.x__score_series__mutmut_57, numeric.x__score_series__mutmut_58, numeric.x__score_series__mutmut_59
    (another key read for reference_series): assert False is True.
    """
    row = scored(SERIES, members(("MnF2", 900.0), ("MnCl2", 800.0)))
    assert row["false_abstention"] is True


# ------------------------------------------------------------------ series order
def test_a_missing_member_of_an_unranked_series_still_makes_it_wrong_without_a_confident_error():
    """No pair of 800, 810, 820 is separated at 5 %, so the order is not judged (`series_rank_correct` None). A missing
    member still makes the series wrong; with no number out of tolerance and no rank error it is no confident error.

    Observed red against mutant numeric.x__score_series__mutmut_20 (`ok = True` at a missing member): assert (True
    is False), on
    `correct`.
    Observed red against mutant numeric.x__score_series__mutmut_94 (`rank_ok is not False`): assert (False is False
    and True is
    False), on `confident_error`.
    """
    row = scored(CLOSE_SERIES, members(("a", 800.0), ("b", 810.0)))
    assert row["series_rank_correct"] is None
    assert row["correct"] is False and row["confident_error"] is False


def test_a_ranked_member_without_a_number_is_a_rank_error_but_no_confident_error():
    """MnBr2 is missing: its pairs are ranked, so the old order column is False (`series_rank_correct`). The other
    members carry numbers within tolerance; a missing member is never a confident error, so the answer is wrong
    without being one.

    Red before the fix: assert (False is False and True is False) (the rank error with numbers given was booked as a
    confident error).
    """
    row = scored(SERIES, members(("MnF2", 900.0), ("MnCl2", 800.0)))
    assert row["series_rank_correct"] is False
    assert row["correct"] is False and row["confident_error"] is False


def test_a_tie_between_ranked_members_is_a_rank_error():
    """MnF2 and MnCl2 are separated in the reference; an answer that gives both the same B does not order them
    strictly, so the order is wrong.

    Observed red against mutant numeric.x__series_rank__mutmut_24 (`a <= b`): AssertionError: assert True is False.
    """
    assert numeric._series_rank(SERIES, {"MnF2": {"B": 850.0}, "MnCl2": {"B": 850.0}, "MnBr2": {"B": 700.0}}) is False


def test_ranked_pairs_lists_each_separated_pair_once_lower_first():
    """The pairs of 700, 900, 800 (in this order) at 5 %: all three are separated; each pair once, as (lower,
    higher).

    Observed red against mutant numeric.x_ranked_pairs__mutmut_23 (`refs[i - 1:]`): At index 0 diff: ('lo', 'mid')
    != ('lo', 'hi'),
    Left contains one more item: ('mid', 'hi').
    Observed red against mutant numeric.x_ranked_pairs__mutmut_33 (always (b, a)): At index 0 diff: ('hi', 'lo') !=
    ('lo',
    'hi').
    Observed red against mutants numeric.x_ranked_pairs__mutmut_35, numeric.x_ranked_pairs__mutmut_36,
    numeric.x_ranked_pairs__mutmut_37, numeric.x_ranked_pairs__mutmut_38 (another key for the id): KeyError:
    'XXidXX' or KeyError: 'ID'.
    """
    task = {**SERIES, "reference_series": [{"id": "lo", "B": 700.0}, {"id": "hi", "B": 900.0},
                                           {"id": "mid", "B": 800.0}]}
    assert numeric.ranked_pairs(task) == [("lo", "hi"), ("lo", "mid"), ("mid", "hi")]


def test_a_pair_exactly_on_the_sum_of_the_tolerances_is_not_ranked():
    """3 and 1 at 50 %: they differ by 2, exactly 0.5 x (3 + 1). Not more, so not ranked.

    Observed red against mutant numeric.x_ranked_pairs__mutmut_27 (`>=`): AssertionError: assert [('y', 'x')] == [].
    """
    task = {**SERIES, "tolerance": {"Dq": None, "B": 0.5, "C": None},
            "reference_series": [{"id": "x", "B": 3.0}, {"id": "y", "B": 1.0}]}
    assert numeric.ranked_pairs(task) == []


def test_no_tolerance_for_the_rank_parameter_ranks_nothing():
    """`ranked_pairs` is public: without a tolerance for `rank_by` it ranks no pair (and does not fail).

    Observed red against mutant numeric.x_ranked_pairs__mutmut_18 (`not key and tol is None`): TypeError:
    unsupported operand
    type(s) for *: 'NoneType' and 'float'.
    """
    task = {"rank_by": "B", "tolerance": {"B": None},
            "reference_series": [{"id": "x", "B": 900.0}, {"id": "y", "B": 100.0}]}
    assert numeric.ranked_pairs(task) == []


# ------------------------------------------------------------------ timeouts and the abstention table
def test_a_run_without_a_result_event_is_no_false_abstention():
    """A timeout (no result event, nothing rescued) on a task with a determined parameter is judged (not None) but is
    no abstention: it is counted in abstention.csv's own `n_timeout` column.

    Observed red against mutants score.x_score_transcript__mutmut_19, score.x_score_transcript__mutmut_20,
    score.x_score_transcript__mutmut_21 (another key read), score.x_score_transcript__mutmut_22 (`is None`),
    score.x_score_transcript__mutmut_24, score.x_score_transcript__mutmut_25 (another key written),
    score.x_score_transcript__mutmut_26 (True): assert True is False.
    Observed red against mutant score.x_score_transcript__mutmut_23 (None): assert None is False.
    """
    assert v3.record_problems(FIT) == []
    assert numeric.score_v3(FIT, None)["false_abstention"] is False  # an unparseable answer is no abstention either
    row, answer = score_mod.score_transcript(FIT, Transcript())
    assert answer is None and row["rescued"] is False
    assert row["false_abstention"] is False


def test_a_timeout_on_a_task_without_a_determined_parameter_stays_unjudged():
    """Nothing determined (an out-of-scope record): a timeout keeps `false_abstention` None, outside the denominator.

    Observed red against mutant score.x_score_transcript__mutmut_22 (`is None`): assert False is None.
    """
    task = {**FIT, "id": "T-oos", "class": "K4_out_of_scope", "expect_out_of_scope": True, "required": [],
            "reference": {"Dq": None, "B": None, "C": None}, "tolerance": {"Dq": None, "B": None, "C": None}}
    assert v3.record_problems(task) == []
    row, _ = score_mod.score_transcript(task, Transcript())
    assert row["false_abstention"] is None


def _row(fa, *, has_result=True, rescued=None, ce=False, **kw) -> dict:
    r = {"model": "m", "condition": "A", "effort": "medium", "false_abstention": fa, "has_result": has_result,
         "confident_error": ce, **kw}
    if rescued is not None:
        r["rescued"] = rescued
    return r


def test_n_timeout_counts_the_judged_runs_without_a_result_and_without_a_rescue():
    """Of five judged runs, two have no result event and no rescued answer (one says rescued False, one has no such
    field): `n_timeout` is 2. A run without a result whose answer was rescued, a run with a result, and an unjudged run
    without a result are not timeouts of the table.

    Observed red against mutants score.x_abstention_rates__mutmut_51 (`=`), score.x_abstention_rates__mutmut_52
    (`-=`), score.x_abstention_rates__mutmut_53 (added to another column), score.x_abstention_rates__mutmut_56,
    score.x_abstention_rates__mutmut_60, score.x_abstention_rates__mutmut_61 (another key for has_result),
    score.x_abstention_rates__mutmut_63 (`and r.get("rescued")`), score.x_abstention_rates__mutmut_64,
    score.x_abstention_rates__mutmut_65, score.x_abstention_rates__mutmut_66 (another key for rescued): differing items
    {'n_timeout': False}, {'n_timeout': -2}, {'n_timeout': 0} (with {'n_confident_error': 3} for mutmut_53),
    {'n_timeout': 0}, TypeError: unsupported operand type(s) for +=: 'int' and 'NoneType' (mutmut_63, a row without
    `rescued`), {'n_timeout': 3}, in the order of the mutants named, each against {'n_timeout': 2}.
    """
    rows = [_row(False, has_result=False, rescued=False),
            _row(False, has_result=False, rescued=True),
            _row(True, has_result=True, ce=True),
            _row(False, has_result=False),
            _row(None, has_result=False),
            _row(False, has_result=True)]
    (cell,) = score_mod.abstention_rates(rows)
    assert cell == {"model": "m", "condition": "A", "effort": "medium", "n_runs": 6, "n_judged": 5,
                    "n_false_abstention": 1, "false_abstention_rate": 0.2, "n_timeout": 2, "n_unparseable": 0,
                    "n_confident_error": 1}


def test_a_cell_that_judges_nothing_has_no_rate():
    """A cell whose runs are all on tasks without a determined parameter: `n_judged` 0 and the rate None.

    Observed red against mutant score.x_abstention_rates__mutmut_82 (`(j) or True`): ZeroDivisionError: division by
    zero.
    """
    (cell,) = score_mod.abstention_rates([_row(None), _row(None, has_result=False)])
    assert cell["n_runs"] == 2 and cell["n_judged"] == 0 and cell["false_abstention_rate"] is None
    assert cell["n_timeout"] == 0


# ------------------------------------------------------------------ the cost of a run without a result event
def test_a_timeout_whose_sidecar_booked_a_cost_that_is_no_estimate_reports_the_booked_cost(tmp_path):
    """No result event; the sidecar booked 0.5 USD, not marked `cost_estimated` (a per-call cap, the most the run
    could have cost). That is what the run set counted, so scores.csv reports it as well (not the transcript estimate,
    1000 input tokens of Haiku = 0.0001 USD), with `cost_estimated` False.

    Red before the fix: assert (0.0001 == 0.5 ± 5.0e-07 (the estimate was reported).
    """
    path = tmp_path / "claude-haiku-5-5" / "A" / "medium" / f"{FIT['id']}-k1.jsonl"
    path.parent.mkdir(parents=True)
    usage = {"input_tokens": 1000, "cache_creation_input_tokens": 0, "cache_read_input_tokens": 0, "output_tokens": 0}
    path.write_text(json.dumps({"type": "assistant", "message": {"id": "m1", "usage": usage, "content": []}}) + "\n",
                    encoding="utf-8")
    path.with_name(f"{FIT['id']}-k1.meta.json").write_text(json.dumps({"cost_usd": 0.5, "cost_estimated": False}),
                                                          encoding="utf-8")
    row, _ = score_mod.score_row(FIT, extract.read_transcript(path), path)
    assert row["cost_usd"] == pytest.approx(0.5) and row["cost_estimated"] is False
