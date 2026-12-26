"""The per-model tables and marks behind the figures of single runs."""

from __future__ import annotations

import pytest

from tsbench_explore import (
    error_compass,
    foreign_band,
    other_cases,
    other_spin,
    task_models,
    theme,
    trace,
    what_fixes_c,
)

MODELS = ["opus", "sonnet", "qwen"]


def test_every_run_has_its_own_lane_and_a_model_stands_together():
    lanes = [what_fixes_c.lane(MODELS, m, k) for m in MODELS for k in (1, 2, 3)]
    assert lanes == sorted(lanes) and len(set(lanes)) == 9
    assert (lanes[0], lanes[-1]) == (-0.5, 0.5)
    assert {round(b - a, 9) for a, b in zip(lanes, lanes[1:], strict=False)} == {0.125}


@pytest.mark.parametrize("model", theme.MODELS)
def test_a_mark_keeps_the_shape_of_the_model_in_the_color_of_the_other_family(model):
    ink = theme.COLOR["ink"]
    got, own = what_fixes_c.shaped(model, ink), theme.mark(theme.MODELS[model])
    assert got["marker"] == own["marker"] and got["color"] == ink
    assert got["markerfacecolor"] == (ink if theme.MODELS[model]["filled"] else theme.COLOR["paper"])


def test_choices_on_the_foreign_band_add_up_per_model():
    row = {"task_id": "t", "model": "opus", "condition": "A"}
    runs = [row | {"left_out": x} for x in ("without 5", "without 7", "other", "none", "without 5")]
    out = foreign_band.by_model(runs, {("t", "without 5")}, MODELS)
    assert [(r["model"], r["condition"]) for r in out] == [(m, c) for m in MODELS for c in "ABC"]
    assert list(out[0].values()) == ["opus", "A", 5, 2, 1, 1, 1]
    assert all(r["n_runs"] == 0 for r in out[1:])


def test_other_spin_counts_only_calculation_errors_with_a_ground_term():
    row = {"condition": "B", "model": "qwen", "outcome": "calculation", "ground": "2_E", "other_spin": True}
    runs = [row, row | {"other_spin": False}, row | {"ground": "", "other_spin": None}, row | {"outcome": "right"}]
    out = {(r["condition"], r["model"]): (r["n_errors"], r["n_other_spin"]) for r in other_spin.by_model(runs, MODELS)}
    assert len(out) == 9 and out.pop(("B", "qwen")) == (2, 1)
    assert set(out.values()) == {(0, 0)}


def test_wedges_split_by_model_add_up_to_all_runs():
    row = {"condition": "A", "group": error_compass.GROUPS[1], "wedge": 11, "model": "opus"}
    out = error_compass.by_model([row, row, row | {"model": "qwen"}, row | {"wedge": 0}], MODELS)
    assert len(out) == 3 * 2 * error_compass.WEDGES * len(MODELS) and sum(r["n_runs"] for r in out) == 4
    last = [r["n_runs"] for r in out if (r["condition"], r["group"], r["wedge"]) == ("A", error_compass.GROUPS[1], 11)]
    assert last == [2, 0, 1]


def test_inside_a_model_only_pairs_with_both_groups_are_compared():
    def runs(model, yes, no, what="names"):
        row = {"what": what, "task_id": "t", "model": model}
        return [row | {"yes": v, "right": x} for v, s in ((True, yes), (False, no)) for x in s]

    rows = [*runs("a", [True], [False, True]), *runs("b", [True, True], [True]), *runs("c", [False], [True]),
            *runs("d", [True] * 3, []), *runs("e", [], [False] * 3)]
    names, fit = other_cases.within_model(rows)
    assert names == {"what": "names", "n_pairs": 5, "n_mixed": 3, "n_higher": 1, "n_equal": 1, "n_lower": 1}
    assert fit["n_pairs"] == fit["n_mixed"] == 0


def _runs(right: dict[tuple[str, str, str], int]) -> list[dict]:
    return [{"task_id": t, "condition": c, "model": m, "correct": str(k < n)}
            for (t, c, m), n in right.items() for k in range(3)]


def test_cells_hold_zero_to_three_and_the_summary_names_the_unsolved_tasks():
    tasks = {"S2-C-K2_x-01": {"class": "K2", "d_count": None}, "S2-C-K3_x-02": {"class": "K1", "d_count": 3}}
    first, second = tasks
    rows = task_models.cells(_runs({(first, "C", "opus"): 3, (first, "C", "qwen"): 1, (second, "C", "opus"): 2,
                                    (second, "A", "opus"): 0}), tasks, MODELS)
    assert len(rows) == 2 * 3 * len(MODELS)
    assert [r["label"] for r in rows[:1] + rows[-1:]] == ["K3-02", "K2-01"]  # by class, not by label
    a, _b, c = task_models.summary(rows)
    assert [c[f"n_{k}"] for k in range(4)] == [3, 1, 1, 1] and c["n_cells"] == 6
    assert (c["never_right"], c["never_three"]) == ("", "K3-02")
    assert a["never_right"] == a["never_three"] == "K3-02; K2-01"


@pytest.mark.parametrize("module", [task_models, foreign_band, other_spin, error_compass, other_cases, what_fixes_c])
def test_these_figures_take_nothing_but_tables(module):
    assert module.figure.__closure__ is None and not module.figure.__defaults__
    assert module.__name__.rsplit(".", 1)[1] in trace.TRACED
