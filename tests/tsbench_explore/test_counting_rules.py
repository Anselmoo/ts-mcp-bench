"""Counting rules of the analyses: comparable fits, exact tests, all solutions, honest groups."""

from __future__ import annotations

import itertools
from fractions import Fraction

import pytest

from tsbench_explore import (
    answer_atlas,
    effect_sizes,
    error_compass,
    misfit_landscape,
    other_spin,
    second_solution,
    small_print,
    what_fixes_c,
    without_a_call,
    won_and_lost,
)
from tsbench_explore.fits import FitCall, bands_needed, uses_every_band
from tsbench_explore.levels import levels

FOREIGN = "one band does not belong to the d-d spectrum"


@pytest.mark.parametrize(
    ("n_sent", "prompt", "result", "expected"),
    [(3, "", {}, False), (3, "", {"x": 1}, True), (2, "", {"x": 1}, False), (4, "", {"x": 1}, True),
     (2, FOREIGN, {"x": 1}, True), (1, FOREIGN, {"x": 1}, False), (3, "", None, False)],
)
def test_a_fit_counts_only_with_every_band_of_the_complex(n_sent, prompt, result, expected):
    task = {"bands_cm1": [1.0, 2.0, 3.0], "prompt": prompt}
    assert bands_needed(task) == 3 - bool(prompt)
    assert uses_every_band(FitCall(0, "x", "ok", result, n_bands=n_sent), task) is expected


def test_a_task_without_bands_has_no_full_fit():
    assert not uses_every_band(FitCall(0, "x", "ok", {"x": 1}, n_bands=0), {"bands_cm1": None, "prompt": ""})


def _by_hand(differences: list[Fraction]) -> float:
    signs = list(itertools.product((1, -1), repeat=len(differences)))
    sums = [sum(s * d for s, d in zip(k, differences, strict=True)) for k in signs]
    return sum(abs(x) >= abs(sum(differences)) for x in sums) / len(signs)


@pytest.mark.parametrize(
    "values", [[(1, 9)], [(1, 9), (-1, 9)], [(1, 3), (2, 9), (-1, 9), (0, 1)], [(5, 9), (1, 9), (1, 9), (-2, 3), (1,
        6)]]
)
def test_the_exact_sign_flip_test_equals_the_list_of_all_sign_vectors(values):
    differences = [Fraction(*v) for v in values]
    p = effect_sizes.exact_p(differences)
    assert p == _by_hand(differences) == effect_sizes.exact_p([-d for d in differences])
    assert 0 < p <= 1


def test_only_levels_that_move_with_c_depend_on_it():
    high = answer_atlas.depends_on_c(8, 900.0, 900.0, 3800.0)
    assert "1_E#0" in high and not {n for n in high if n.startswith("3_")}
    low_spin = answer_atlas.depends_on_c(6, 2500.0, 700.0, 2800.0)
    assert "1_T_1#0" in low_spin  # spin-allowed, and still 10 Dq - C


def test_the_first_band_is_ten_dq_exactly_in_the_group_that_says_so():
    names = {2: "3", 3: "4", 7: "4", 8: "3"}
    for d, geometry in itertools.product(names, ("Oh", "Td")):
        ground, found = levels(d, 500.0 if geometry == "Oh" else -500.0, 900.0, 4000.0)
        first = next(e for e, n in found if n[0] == names[d] and e > 1)
        assert ((d, geometry) in error_compass.READ_OFF) == (first == pytest.approx(5000, rel=1e-3)), (d, geometry,
        ground)


def test_a_tetrahedral_spectrum_meets_its_bands_only_with_the_negative_sign():
    found = {n: e for e, n in levels(8, -430.0, 900.0, 4050.0)[1]}
    names = ["3_T_2#0", "3_A_2#0", "3_T_1#1"]
    bands = [found[n] for n in names]
    assert misfit_landscape.misfit(8, -430.0, 900.0, 4050.0, names, bands) == pytest.approx(0, abs=1e-6)
    assert misfit_landscape.misfit(8, 430.0, 900.0, 4050.0, names, bands) > 300
    assert what_fixes_c.misfit(8, bands, names, 4050.0, (-430.0, 880.0)) < 1


def test_the_search_finds_every_known_solution_of_the_spectrum_at_the_crossover():
    bands, allowed = [17040.0, 17730.0, 19360.0, 31000.0], [True, True, False, False]
    found = second_solution.solutions(7, bands, allowed)
    assert [(round(s["Dq"]), round(s["B"]), s["ground"]) for s in found] == [
        (904, 718, "4_T_1"), (1936, 887, "2_E"), (937, 646, "4_T_1")]
    assert all(s["largest_miss_cm1"] <= second_solution.WITHIN for s in found)
    assert len(second_solution.solutions(7, bands, allowed, 5.0)) == 2


def test_the_share_without_tools_follows_the_runs_of_each_row():
    runs = [{"model": "m", "task_id": t, "called": c, "right": r}
            for t, c, r in (("a", False, True), ("x", False, False), ("a", True, True), ("b", True, False))]
    rows = without_a_call.split(runs, {("m", "a"): 1.0, ("m", "b"): 0.0, ("m", "x"): 1.0}, "x")
    assert [(r["called"], r["n_runs"], r["n_right"], r["share_right_without_tools"]) for r in rows] == [
        (False, 2, 1, 1.0), (True, 2, 1, 0.5), (False, 1, 1, 1.0), (True, 2, 1, 0.5)]


@pytest.mark.parametrize("verdict", ["misses_reference", "too_wide", "zero_width", "out_of_tolerance"])
def test_a_stated_interval_that_fails_counts_against_precision(verdict):
    base = {"model": "m", "task_id": "t", "verdict_b": "", "verdict_c": ""}
    shell, server = won_and_lost.precision(
        [base | {"condition": "B", "verdict_dq": verdict}, base | {"condition": "C", "verdict_dq": "within"}], ["m"])
    assert (shell["n_stated"], shell["n_within"], server["n_within"]) == (1, 0, 1)


def test_which_value_changes_the_spin_state_is_counted_one_by_one():
    hit = {"outcome": "calculation", "other_spin": True, "restored_by_Dq": True, "restored_by_B": False,
           "restored_by_C": False}
    runs = [hit | {"wrong": "Dq C"}, hit | {"wrong": "C"}, hit | {"wrong": "Dq", "other_spin": False}]
    rows = {r["parameter"]: r for r in other_spin.causes(runs)}
    assert [(rows[p]["n_wrong"], rows[p]["n_only_wrong"], rows[p]["n_restored"]) for p in ("Dq", "B", "C")] == [
        (1, 0, 2), (0, 0, 0), (2, 1, 0)]


def test_a_right_c_that_the_server_only_held_is_not_a_find():
    task = {"required": ["Dq", "B", "C"], "reference": {"Dq": 1000.0, "B": 800.0, "C": 3600.0},
            "tolerance": {"Dq": 0.02, "B": 0.05, "C": 0.1}}
    reply = {"fitted_Dq": 1000.0, "fitted_B": 800.0, "fitted_C": 3600.0, "C_source": "default",
             "minima": [{"Dq": 1000.0, "B": 800.0, "C": 3600.0}]}
    assert small_print.only_held(task, [reply])
    assert not small_print.only_held(task, [reply | {"C_source": "fitted"}])
    assert not small_print.only_held(task, [reply | {"minima": [{"Dq": 1000.0, "B": 800.0, "C": 3500.0}]}])
    assert not small_print.only_held(task | {"required": ["Dq", "B"]}, [reply])
    assert not small_print.only_held(task, [])
