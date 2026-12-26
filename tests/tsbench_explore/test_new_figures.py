"""Rules behind the figures on single mechanisms."""
from __future__ import annotations

import pytest

from tsbench_explore import foreign_band, lowest_band, server_message, stated_intervals, what_fixes_c
from tsbench_explore.levels import levels


def test_the_rule_is_met_within_one_percent_and_by_magnitude():
    assert lowest_band.on_rule(-1005, 10000) and not lowest_band.on_rule(1011, 10000)


def test_lowest_band_is_8_dq_in_a_weak_field_and_10_dq_without_a_partner_term():
    _, d7 = levels(7, 1.0, 1000.0, 4500.0)
    _, d3 = levels(3, 1000.0, 800.0, 3600.0)
    assert min(e for e, n in d7 if n == "4_T_2#0") == pytest.approx(8, rel=0.01)
    assert min(e for e, n in d3 if n == "4_T_2#0") == pytest.approx(10000)


@pytest.mark.parametrize(("dq", "b", "expected"), [
    (1000, 700, "without 9000"), (1015, 715, "without 9000"), (1000, 800, "other"), (1000, 734.9, "without 9000"),
        (1000, 736, "other"), (None, 700, "none")])
def test_choice_needs_both_parameters(dq, b, expected):
    fits = [{"left_out_cm1": 9000.0, "Dq": 1000.0, "B": 700.0}, {"left_out_cm1": 8000.0, "Dq": 1200.0, "B": 700.0}]
    assert foreign_band.choice(dq, b, fits, {"Dq": 0.02, "B": 0.05}) == expected


def test_an_answer_that_matches_two_fits_is_refused():
    fits = [{"left_out_cm1": x, "Dq": 1000.0, "B": b} for x, b in ((9000.0, 700.0), (8000.0, 710.0))]
    with pytest.raises(ValueError, match="matches 2 fits"):
        foreign_band.choice(1000, 705, fits, {"Dq": 0.02, "B": 0.05})


def test_only_a_spin_forbidden_band_makes_the_misfit_depend_on_c():
    allowed, start = ["3_T_2#0", "3_T_1#0", "3_T_1#1"], (980, 880)
    found = {n: e for e, n in levels(8, 980, 880, 3200)[1]}
    free = [what_fixes_c.misfit(8, [found[n] for n in allowed], allowed, c, start) for c in (2000, 5000)]
    names = [*allowed, "1_E#0"]
    fixed = [what_fixes_c.misfit(8, [found[n] for n in names], names, c, start) for c in (3200, 5000)]
    assert max(free) < 0.1 and fixed[0] < 0.1 and fixed[1] > 100


def test_every_verdict_of_a_parameter_has_one_answer_kind():
    assert set(server_message.ANSWERS.values()) == {"right", "calculation", "judgment", "none"}


def test_place_of_the_reference_interval_itself_and_of_a_shifted_one():
    assert stated_intervals.place(90, 110, 100, 90, 110) == (0, 1)
    assert stated_intervals.place(110, 130, 100, 90, 110) == (2, 1)
