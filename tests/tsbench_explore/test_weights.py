"""The matched comparison: it holds task and model fixed, and each factor is what its name says."""

from __future__ import annotations

import ast

import pytest

from tsbench_explore.fits import FIT_TOOL, FitCall
from tsbench_explore.weights import (
    FACTORS,
    TOKENS,
    by_model,
    derived,
    factors,
    server_factors,
    shell_factors,
    stratified,
    wrote_more,
)

CALLED, NAMED, SEVERAL, FAILED, FITTED, SMALL, OTHER, _ = FACTORS["C"]
USED, DERIVED, TYPED, MANY, _ = FACTORS["B"]
TASK = {"required": ["Dq", "B"], "undetermined": [], "answer_schema": "fit_v3", "bands_cm1": [1.0, 2.0], "prompt": ""}


def rows(task: str, did: list[int], did_not: list[int], model: str = "m") -> list[dict]:
    """Runs of one stratum; 1 is a right run."""
    return [{"model": model, "task_id": task, "right": bool(x), "did": k}
            for k, xs in ((True, did), (False, did_not)) for x in xs]


def runs(stratum: list[dict], condition: str = "B", factor: str = USED) -> list[dict]:
    return [{k: r[k] for k in ("model", "task_id", "right")} | {"condition": condition, "factors": {factor: r["did"]}}
            for r in stratum]


# an easy task where most runs did it, a hard one where few did: inside each task it makes no difference
CONFOUNDED = [*rows("easy", [1] * 8, [1] * 2), *rows("hard", [0] * 2, [0] * 8)]


def test_a_difference_that_comes_from_the_task_alone_is_gone_in_the_matched_comparison():
    row = next(r for r in factors(runs(CONFOUNDED)) if (r["condition"], r["factor"]) == ("B", USED))
    assert row["raw_difference"] == pytest.approx(60)
    assert row["difference"] == 0
    assert (row["n_with"], row["n_runs"], row["n_informative"]) == (10, 20, 20)


def test_strata_whose_repeats_all_did_the_same_do_not_count():
    mixed = rows("t", [1], [0, 0])
    assert stratified([*mixed, *rows("all", [0, 0, 0], []), *rows("none", [], [1, 1, 1])]) == stratified(mixed)
    assert stratified(mixed) == (pytest.approx(100), 3)
    assert stratified(rows("all", [1, 1, 1], [])) == (None, 0)
    assert stratified([]) == (None, 0)


def test_the_difference_equals_a_value_worked_out_by_hand():
    # weights 1*2/3 and 1*1/2, differences 1 - 1/2 and 0 - 1: (1/3 - 1/2) / (7/6) = -1/7
    assert stratified([*rows("a", [1], [1, 0]), *rows("b", [0], [1])]) == (pytest.approx(-100 / 7), 5)


def test_the_same_task_with_another_model_is_another_stratum():
    assert stratified([*rows("t", [1], [], "m"), *rows("t", [], [0], "n")]) == (None, 0)


def test_one_model_alone_equals_the_estimator_on_its_rows():
    own, other = [*rows("a", [1], [1, 0]), *rows("b", [0], [1])], rows("a", [1, 1], [0], "n")
    table = {(r["model"], r["factor"], r["condition"]): r for r in by_model(runs([*own, *other]), ["m", "n"])}
    for model, mine in (("m", own), ("n", other)):
        row = table[model, USED, "B"]
        assert (row["difference"], row["n_informative"]) == stratified(mine)
    assert table["m", TOKENS, "B"]["difference"] is None


def fit(index: int, misfit: float = 1.0, b: str = "fitted", n_bands: int = 2) -> FitCall:
    result = {"rmse_cm1": misfit, "Dq_source": "fitted", "B_source": b}
    return FitCall(index, str(index), "ok", result, n_bands=n_bands)


def use(labels: list | None = None, name: str = FIT_TOOL) -> dict:
    return {"name": name, "input": {"observed_peaks_cm1": [1.0, 2.0], "band_labels": labels}}


@pytest.mark.parametrize(("misfit", "small"), [(19.999, True), (20.0, False), (20.001, False)])
def test_a_small_misfit_is_below_the_limit(misfit, small):
    assert server_factors(TASK, [use()], [fit(0, misfit)])[SMALL] is small
    assert server_factors(TASK, [use()], [fit(0, misfit, n_bands=1)])[SMALL] is False


@pytest.mark.parametrize(("labels", "named"), [
    (["3_T_2", "3_T_1#0"], True), ([["3_T_2", "3_E"], "3_T_1"], True), (["3_T_2", None], False), (["3_T_2"], False),
    (None, False)])
def test_every_band_needs_a_name(labels, named):
    assert server_factors(TASK, [use(labels)], [fit(0)])[NAMED] is named


def test_names_in_a_refused_call_do_not_count():
    refused = FitCall(0, "0", "server_error", None, "unknown level")
    did = server_factors(TASK, [use(["x", "y"]), use()], [refused, fit(1)])
    assert (did[NAMED], did[FAILED], did[SEVERAL]) == (False, True, False)


def test_the_last_returned_fit_decides_and_an_open_parameter_is_not_needed():
    fits = [fit(0), fit(1, b="undetermined")]
    assert server_factors(TASK, [use(), use()], fits)[FITTED] is False
    assert server_factors(TASK | {"undetermined": ["B"]}, [use(), use()], fits)[FITTED] is True
    assert server_factors(TASK, [use(), use()], fits)[SEVERAL] is True


def test_a_series_has_no_last_fit_and_a_run_without_a_fit_only_the_first_factor():
    assert not {FITTED, SMALL} & set(server_factors(TASK | {"answer_schema": "series_v3"}, [use()], [fit(0)]))
    assert server_factors(TASK, [], []) == {CALLED: False}
    assert server_factors(TASK, [use(name="mcp__tanabesugano__ts_explain")], []) == {CALLED: True}
    assert server_factors(TASK, [use(), use(name="mcp__tanabesugano__ts_explain")], [fit(0)])[OTHER] is True


@pytest.mark.parametrize(("code", "expected"), [
    ("combinations(range(10), 3)", True), ("itertools.combinations(range(5), 3)", True),
    ("combinations(spin_orbitals, 2)", True), ("wigner_3j(2, 2, 2, 0, 0, 0)", True),
    ("combinations(bands, 3)", False), ("combinations(range(4), 3)", False), ("least_squares(f, x)", False)])
def test_leaving_a_band_out_is_not_a_matrix_element(code, expected):
    assert derived([ast.parse(code)], n_bands=4) is expected


def test_a_range_as_long_as_the_bands_picks_bands():
    assert derived([ast.parse("combinations(range(5), 3)")], n_bands=5) is False


@pytest.mark.parametrize(("n", "many"), [(2, False), (3, True), (4, True)])
def test_three_shell_calls_are_many(n, many):
    did = shell_factors(n, [ast.parse("H = [[a, b], [b, c]]")], 3)
    assert did == {USED: True, DERIVED: False, TYPED: True, MANY: many}


def test_without_python_only_the_use_of_the_shell_is_defined():
    assert shell_factors(0, [], 3) == {USED: False}
    assert shell_factors(1, [], 3) == {USED: True}


@pytest.mark.parametrize(("tokens", "expected"), [
    ([10, 30, 20], [False, True, None]), ([10, None, 20], [False, None, True]), ([5, 5, 5], [None] * 3),
    ([None, 7, None], [None] * 3), ([None] * 3, [None] * 3)])
def test_the_middle_repeat_and_a_run_without_a_record_are_left_out(tokens, expected):
    assert wrote_more(tokens) == expected
