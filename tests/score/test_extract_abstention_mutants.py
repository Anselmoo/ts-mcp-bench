"""Edges of the v3 answer parser (`extract.answer_v3`) and of the abstention table (`score.abstention_rates`).

Each test pins one decision of the two functions that the tests of the answer matrix leave open: which interval bounds
are accepted, which series members are refused, that `reason` and `reasons` are passed through, which rows the
abstention table counts and under which column names.

The interval fixtures set every other parameter to None, so that a refusal has exactly one cause; a valid twin of each
refused answer is parsed first.
"""
from __future__ import annotations

from tsbench.score import extract, score


def interval(dq) -> dict:
    """An interval_v3 answer whose only reported parameter is Dq."""
    return {"Dq": dq, "B": None, "C": None, "out_of_scope": False, "reason": "x"}


def series(*members) -> dict:
    """A series_v3 answer with the given members."""
    return {"members": list(members), "reason": "ordered by B"}


MEMBER = {"id": "MnF2", "Dq": None, "B": 900.0, "C": None}


# ------------------------------------------------------------------ interval bounds
def test_an_interval_of_zero_width_is_accepted():
    """low == high is an interval (low <= high). Observed red against mutant extract.x__v3_value__mutmut_25
    (`low > high` -> `low >= high`): AssertionError: assert None == {'Dq': {'low': 1740.0, 'high': 1740.0}, ...}.
    Also red against extract.x_answer_v3__mutmut_59 to _65 (keys "reason" / "reasons" renamed, `.get("reason")` with
    another key) and _67 (`isinstance(reasons, dict)` -> `... or True`, so an absent `reasons` stays None):
    AssertionError: assert {'Dq': {'low'...': False, ...} == {'Dq': {'low'...': False, ...}."""
    got = extract.answer_v3(interval({"low": 1740.0, "high": 1740.0}), "interval_v3")
    assert got == {"Dq": {"low": 1740.0, "high": 1740.0}, "B": None, "C": None, "out_of_scope": False,
                   "reason": "x", "reasons": {}}


def test_an_interval_with_low_above_high_is_refused():
    """Observed red against mutant extract.x__v3_value__mutmut_21 (`high is None or low > high` ->
    `high is None and low > high`): AssertionError: assert {'Dq': {'low': 1780.0, 'high': 1700.0}, ...} is None."""
    assert extract.answer_v3(interval({"low": 1700.0, "high": 1780.0}), "interval_v3") is not None
    assert extract.answer_v3(interval({"low": 1780.0, "high": 1700.0}), "interval_v3") is None


def test_an_interval_without_a_high_bound_is_refused():
    """Observed red against mutants extract.x__v3_value__mutmut_21 (`high is None or low > high` ->
    `high is None and low > high`) and _22 (`low is None or high is None` -> `low is None and high is None`):
    TypeError: '>' not supported between instances of 'float' and 'NoneType'."""
    assert extract.answer_v3(interval({"low": 1700.0, "high": None}), "interval_v3") is None


def test_an_interval_without_a_low_bound_is_refused():
    """Observed red against mutant extract.x__v3_value__mutmut_22 (`low is None or high is None` ->
    `low is None and high is None`): TypeError: '>' not supported between instances of 'NoneType' and 'float'."""
    assert extract.answer_v3(interval({"low": None, "high": 1780.0}), "interval_v3") is None


# ------------------------------------------------------------------ series members
def test_a_series_without_members_is_refused():
    """Observed red against mutant extract.x_answer_v3__mutmut_11 (`not isinstance(members, list) or not members` ->
    `... and not members`): AssertionError: assert {'members': [], 'reason': 'ordered by B'} is None."""
    assert extract.answer_v3(series(MEMBER), "series_v3") is not None
    assert extract.answer_v3(series(), "series_v3") is None


def test_a_member_with_a_blank_id_is_refused():
    """Observed red against mutant extract.x_answer_v3__mutmut_15 (`not isinstance(m.get("id"), str) or not
    m["id"].strip()` -> `... and not m["id"].strip()`): AssertionError: assert {'members': [{'id': '', ...}], ...}
    is None."""
    assert extract.answer_v3(series({**MEMBER, "id": "   "}), "series_v3") is None


def test_a_member_without_an_id_is_refused():
    """Observed red against mutants extract.x_answer_v3__mutmut_16 (`not isinstance(m, dict) or not isinstance(...)`
    -> `not isinstance(m, dict) and not isinstance(...)`) and _15 (`not isinstance(m.get("id"), str) or not
    m["id"].strip()` -> `... and not m["id"].strip()`): KeyError: 'id'."""
    assert extract.answer_v3(series({k: v for k, v in MEMBER.items() if k != "id"}), "series_v3") is None


def test_a_member_that_is_not_an_object_is_refused():
    """Observed red against mutant extract.x_answer_v3__mutmut_16 (`not isinstance(m, dict) or not isinstance(...)`
    -> `not isinstance(m, dict) and not isinstance(...)`): AttributeError: 'str' object has no attribute 'get'."""
    assert extract.answer_v3(series("MnF2"), "series_v3") is None


# ------------------------------------------------------------------ reason and reasons are passed through
def test_a_series_answer_keeps_its_reason():
    """Observed red against mutants extract.x_answer_v3__mutmut_36 and _37 (key "reason" -> "XXreasonXX" / "REASON"):
    AssertionError: assert {'members': [...ordered by B'} == {'members': [...ordered by B'}; and _38, _39, _40
    (`structured.get("reason")` -> `.get(None)` / `.get("XXreasonXX")` / `.get("REASON")`): AssertionError: assert
    {'members': [...reason': None} == {'members': [...ordered by B'}."""
    got = extract.answer_v3(series(MEMBER), "series_v3")
    assert got == {"members": [MEMBER], "reason": "ordered by B"}


def test_a_fit_answer_keeps_its_reason_and_its_reasons_per_parameter():
    """Observed red against mutants extract.x_answer_v3__mutmut_51 to _54 (`structured.get("reasons")` -> None /
    `.get(None)` / `.get("XXreasonsXX")` / `.get("REASONS")`), _66 (`isinstance(reasons, dict)` -> `... and False`),
    _59 and _60 (key "reason" -> "XXreasonXX" / "REASON"), _61 to _63 (`structured.get("reason")` -> `.get(None)` /
    `.get("XXreasonXX")` / `.get("REASON")`) and _64, _65 (key "reasons" -> "XXreasonsXX" / "REASONS"), each with
    AssertionError: assert {'Dq': 1745.0...': False, ...} == {'Dq': 1745.0...': False, ...}."""
    reasons = {"C": "two spin-allowed bands do not fix C"}
    got = extract.answer_v3({"Dq": 1745.0, "B": 720.0, "C": "undetermined", "out_of_scope": False,
                             "reason": "two bands", "reasons": reasons}, "fit_v3")
    assert got == {"Dq": 1745.0, "B": 720.0, "C": extract.UNDETERMINED, "out_of_scope": False,
                   "reason": "two bands", "reasons": reasons}


def test_reasons_that_are_not_an_object_become_empty():
    """Observed red against mutant extract.x_answer_v3__mutmut_67 (`isinstance(reasons, dict)` -> `... or True`):
    AssertionError: assert ({...} is not None and 'see the reason' == {}); and _64, _65 (key "reasons" renamed):
    KeyError: 'reasons'."""
    got = extract.answer_v3({"Dq": 1745.0, "B": 720.0, "C": None, "out_of_scope": False, "reason": "r",
                             "reasons": "see the reason"}, "fit_v3")
    assert got is not None and got["reasons"] == {}


# ------------------------------------------------------------------ abstention table
def row(condition="A", *, false_abstention=False, confident_error=False, **extra) -> dict:
    """A scored v3 row with the fields `abstention_rates` reads; `extra` overrides or adds fields."""
    return {"model": "m", "condition": condition, "effort": "medium", "evaluable": True,
            "false_abstention": false_abstention, "confident_error": confident_error, **extra}


def test_a_row_that_is_not_evaluable_is_not_counted():
    """Observed red against mutants score.x_abstention_rates__mutmut_9 (`r.get("evaluable", True)` ->
    `r.get(None, True)`), _13 and _14 (key "evaluable" -> "XXevaluableXX" / "EVALUABLE"): AssertionError: assert
    [(2, 1, 1)] == [(1, 0, 0)]."""
    got = score.abstention_rates([row(false_abstention=True, confident_error=True, evaluable=False), row()])
    assert [(r["n_judged"], r["n_false_abstention"], r["n_confident_error"]) for r in got] == [(1, 0, 0)]


def test_a_row_without_the_evaluable_field_is_counted():
    """Observed red against mutants score.x_abstention_rates__mutmut_10 (`r.get("evaluable", True)` ->
    `r.get("evaluable", None)`), _12 (-> `r.get("evaluable", )`) and _15 (-> `r.get("evaluable", False)`):
    AssertionError: assert [] == [...]."""
    bare = {k: v for k, v in row(false_abstention=True).items() if k != "evaluable"}
    got = score.abstention_rates([bare])
    assert [(r["n_judged"], r["n_false_abstention"]) for r in got] == [(1, 1)]


def test_confident_errors_are_summed_over_the_rows_of_a_cell():
    """Observed red against mutant score.x_abstention_rates__mutmut_38 (`a[2] += ...` -> `a[2] = ...`):
    AssertionError: assert [('A', True), ('C', False)] == [('A', 2), ('C', 1)]."""
    got = score.abstention_rates([row("A", confident_error=True), row("A", confident_error=True),
                                  row("C", confident_error=True), row("C", confident_error=False)])
    assert [(r["condition"], r["n_confident_error"]) for r in got] == [("A", 2), ("C", 1)]


def test_a_table_row_has_exactly_the_abstention_columns():
    """The rows go to csv.DictWriter with ABSTENTION_COLUMNS as field names. Observed red against mutants
    score.x_abstention_rates__mutmut_45 and _46 (key "model" -> "XXmodelXX" / "MODEL") and _49, _50 (key "effort" ->
    "XXeffortXX" / "EFFORT"): AssertionError: assert [{'XXmodelXX'...ged': 2, ...}] == [{'model': 'm...ged': 2, ...}]
    for _45, the same with 'MODEL' for _46, and assert [{'model': 'm...ged': 2, ...}] == [{'model': 'm...ged': 2, ...}]
    for _49 and _50."""
    got = score.abstention_rates([row(false_abstention=True), row()])
    assert got == [{"model": "m", "condition": "A", "effort": "medium", "n_runs": 2, "n_judged": 2,
                    "n_false_abstention": 1, "false_abstention_rate": 0.5, "n_timeout": 0, "n_unparseable": 0,
                    "n_confident_error": 0}]
    assert tuple(got[0]) == score.ABSTENTION_COLUMNS
