"""Rules behind the twenty wider figures: chance, directions, digits, budgets."""

from __future__ import annotations

import itertools
import math
import types

import pytest

from tsbench_explore import (
    error_compass,
    hard_together,
    how_runs_end,
    misfit_landscape,
    other_cases,
    repeats_vs_chance,
    shapes,
    significant_digits,
    typical_spectrum,
    what_fixes_c,
)
from tsbench_explore.levels import levels
from tsbench_explore.read_and_write import _steps


@pytest.mark.parametrize(
    ("dq", "b", "angle"), [(1100, 800, 0), (1000, 900, 90), (900, 800, 180), (1000, 700, 270), (-1000, 900, 90)]
)
def test_direction_of_an_error(dq, b, angle):
    assert error_compass.direction(dq, b, 1000, 800)[0] == pytest.approx(angle)


def test_excess_is_zero_by_chance_and_one_when_one_set_holds_the_other():
    assert hard_together.excess(5, 10, 25, 50) == (5.0, 0.0)
    assert hard_together.excess(10, 10, 25, 50)[1] == 1.0
    assert hard_together.excess(0, 0, 25, 50)[1] is None


def test_expected_repeats_add_up_and_follow_the_binomial():
    e = repeats_vs_chance.expected(0.5, 80)
    assert e == [10, 30, 30, 10]
    assert sum(repeats_vs_chance.expected(0.3, 53)) == pytest.approx(53)


@pytest.mark.parametrize(
    ("text", "n"), [("911.875", 6), ("912.0", 3), ("730.0", 2), ("0.05", 1), ("-1050", 3), ("1000.5", 5)]
)
def test_digits_stated(text, n):
    assert significant_digits.digits_stated(text) == n


def test_digits_right_runs_from_zero_to_four():
    assert significant_digits.digits_right(900, 900) == 4
    assert significant_digits.digits_right(909, 900) == pytest.approx(2)
    assert significant_digits.digits_right(3000, 900) == 0


def test_corners_of_the_triangle():
    assert shapes.ternary(1, 0, 0) == pytest.approx((0.5, math.sqrt(3) / 2))
    assert shapes.ternary(0, 7, 0) == (0, 0)
    assert shapes.ternary(0, 0, 3) == (1, 0)


def test_the_parts_of_one_message_count_once():
    def part(i, n):
        usage = {"input_tokens": n, "cache_read_input_tokens": None}
        return {"type": "assistant", "message": {"id": i, "usage": usage}}

    assert _steps([part("a", 5), part("a", 5), {"type": "user"}, part("b", 7)]) == [5, 7]


@pytest.mark.parametrize(
    ("subtype", "outcome", "unparseable", "reason", "stops", "kind"),
    [
        ("success", "result", "False", "", 0, "answered"),
        ("success", "api_error", "True", "refusal", 2, "stopped"),
        ("success", "result", "False", "", 1, "after stop"),
        ("error_max_turns", "result", "True", "", 0, "turns"),
        ("error_max_structured_output_retries", "result", "True", "", 0, "format"),
        ("success", "result", "True", "", 0, "format"),
        ("", "timeout", "False", "", 0, "time"),
    ],
)
def test_kind_of_ending(subtype, outcome, unparseable, reason, stops, kind):
    row = {"result_subtype": subtype, "outcome": outcome, "unparseable": unparseable, "not_evaluable_reason": reason}
    assert how_runs_end._kind(row, stops) == kind


@pytest.mark.parametrize(
    ("yes", "no", "expected"), [((9, 9), (0, 9), "higher"), ((4, 7), (9, 11), "lower"), ((2, 4), (3, 6), "equal")]
)
def test_direction_of_two_shares(yes, no, expected):
    assert other_cases.direction(yes, no) == expected


def test_every_selection_rule_is_ranked_and_the_middle_task_comes_first():
    task = typical_spectrum.TASK
    rows, kind = [], {}
    for t, right in ((task, 2), ("all", 4), ("none", 0)):
        for c, m, k in itertools.product("ABC", ("m", "n"), range(2)):
            run = f"{t}{c}{m}{k}"
            rows.append(
                {"task_id": t, "condition": c, "model": m, "family": m, "class": "K2_literature", "run_id": run}
            )
            kind[run] = "right" if 2 * (m == "n") + k < right else "calculation"
    rules, ranks = typical_spectrum._rules(types.SimpleNamespace(rows=rows), kind)
    assert len(rules) == 36 and len(ranks) == 108
    assert {r["first"] for r in rules if "condition; " in r["rule"]} == {task}


@pytest.mark.parametrize(("ref", "fit", "fixed", "expected"), [
    ({"B": 736.05, "C": None}, {}, {"C_over_B": 4.8}, 4.8 * 736.05),  # the ratio of the task, not a default
    ({"B": 800.0, "C": None}, {"C": 3000.0}, {}, 3000.0),
    ({"B": 800.0, "C": 3500.0}, {"C": 3000.0}, {"C_over_B": 4.8}, 3500.0),
])
def test_c_comes_from_the_key_the_fit_or_the_ratio_of_the_task(ref, fit, fixed, expected):
    assert other_cases._c_of(ref, {"global": fit, "fixed": fixed}) == pytest.approx(expected)


def test_c_without_any_source_is_an_error():
    with pytest.raises(KeyError):
        other_cases._c_of({"B": 800.0, "C": None}, {"global": {}, "fixed": {}})


@pytest.mark.parametrize(("adapted", "held", "expected"), [
    (0.0, 700.0, True), (1.0, 1.1, True), (0.0, 1.0, False), (0.0, 0.0, False), (1.1, 700.0, False)])
def test_c_is_hidden_only_when_dq_and_b_absorb_its_error(adapted, held, expected):
    assert other_cases.hidden({"C_30_off": adapted, "C_30_off_held": held}) is expected


def test_low_spin_d6_bands_depend_on_c_and_two_bands_hide_it():
    bands = [e for e, n in levels(6, 2000.0, 740.0, 3500.0)[1] if n in ("1_T_1#0", "1_T_2#0")]
    names = ["1_T_1#0", "1_T_2#0"]
    assert misfit_landscape.misfit(6, 2000.0, 740.0, 0.7 * 3500.0, names, bands) > 100
    assert what_fixes_c.misfit(6, bands, names, 0.7 * 3500.0, (2000.0, 740.0)) < 1
