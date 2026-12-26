"""The split of shell against server: it adds up, and skipped spectra do not count as precision."""

from __future__ import annotations

from tsbench_explore.data import Study2
from tsbench_explore.won_and_lost import causes, classes, precision, run


def runs(condition: str, outcomes: list[str], **more: str) -> list[dict]:
    base = {"model": "m", "class": "K", "task_id": "t", "verdict_dq": "", "verdict_b": "", "verdict_c": ""}
    return [base | {"condition": condition, "outcome": o} | more for o in outcomes]


RUNS = [*runs("B", ["right", "calculation", "calculation", "judgment"]),
        *runs("C", ["right", "right", "judgment", "judgment"])]


def test_the_kinds_of_error_add_up_to_the_difference_in_right_runs():
    won = {r["outcome"]: r["n_won"] for r in causes(RUNS, ["m"])}
    assert won == {"right": 1, "calculation": 2, "judgment": -1, "none": 0}


def test_classes_give_the_same_total():
    assert [(r["n_shell"], r["n_server"], r["n_won"], r["n_runs"]) for r in classes(RUNS, ["m"])] == [(1, 2, 1, 4)]


def test_a_task_that_one_condition_declines_does_not_count_in_the_paired_precision():
    rows = [*runs("B", ["right"], verdict_dq="within"), *runs("C", ["right"], verdict_dq="within"),
            *runs("B", ["calculation"], task_id="hard", verdict_dq="out_of_tolerance"),
            *runs("C", ["judgment"], task_id="hard", verdict_dq="false_abstention")]
    shell, server = precision(rows, ["m"])
    assert (shell["n_within"], shell["n_stated"], shell["n_within_paired"], shell["n_stated_paired"]) == (1, 2, 1, 1)
    assert (server["n_within"], server["n_stated"], server["n_pairs"]) == (1, 1, 1)


def table(cells: dict[str, tuple[int, int, int, int]]) -> list[dict]:
    """Rows as `causes` gives them: model -> calculation errors with shell and server, judgment errors with both."""
    return [{"model": m, "outcome": k, "n_shell": b, "n_server": c, "n_won": b - c}
            for m, (cb, cc, jb, jc) in cells.items() for k, b, c in (("calculation", cb, cc), ("judgment", jb, jc))]


def test_a_run_with_both_errors_moves_to_judgment_under_the_other_rule_only():
    from tsbench_explore import theme

    m = next(iter(theme.MODELS))
    base = {"model": m, "class": "K", "task_id": "t", "unparseable": "False", "answer_json": "{}", "correct": "False",
            "verdict_dq": "", "verdict_b": "out_of_tolerance", "verdict_c": "false_abstention"}
    rows = [base | {"run_id": "1", "condition": "B"},
            base | {"run_id": "2", "condition": "B", "verdict_c": ""},
            base | {"run_id": "3", "condition": "C", "verdict_b": "within", "verdict_c": "within", "correct": "True"}]
    rows.append(rows[-1] | {"run_id": "4"})
    tables = run(Study2(root=None, rows=rows, manifests={})).tables
    shell = {name: {r["outcome"]: r["n_shell"] for r in tables[name][1] if r["model"] == m}
             for name in ("causes.csv", "other_rule.csv")}
    assert shell["causes.csv"] == {"right": 0, "calculation": 2, "judgment": 0, "none": 0}
    assert shell["other_rule.csv"] == {"right": 0, "calculation": 1, "judgment": 1, "none": 0}
