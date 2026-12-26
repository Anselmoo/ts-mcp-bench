"""The options of the outcome rule change one thing each, and rules that repeat another one count once."""

from __future__ import annotations

from tsbench_explore.error_stages import outcome


def row(**verdicts: str) -> dict:
    base = {"correct": "False", "unparseable": "False", "condition": "C", "answer_json": "{}", "verdicts_json": "",
            "verdict_dq": "within", "verdict_b": "within", "verdict_c": "not_required"}
    return base | {f"verdict_{k}": v for k, v in verdicts.items()}


def test_a_run_with_both_errors_follows_the_chosen_rule():
    r = row(dq="out_of_tolerance", b="false_abstention")
    assert [outcome(r, both=b) for b in ("calculation", "judgment", "own group")] == ["calculation", "judgment", "both"]


def test_an_empty_parameter_makes_no_answer_only_when_asked():
    r = row(dq="out_of_tolerance", c="missing")
    assert (outcome(r), outcome(r, empty="no answer")) == ("calculation", "none")
    assert (outcome(row(c="missing")), outcome(row(c="missing"), empty="no answer")) == ("judgment", "none")


def test_two_rules_with_the_same_numbers_count_once():
    from tsbench_explore.other_rules import _distinct

    base = {"figure": 2, "statement": "s", "default": False}
    rows = [base | {"rule": r, "mean_diff": d, "holds": d > 0} for r, d in (("a", 0.1), ("b", 0.1), ("c", -0.1))]
    assert sorted(_distinct(rows)) == [False, True]


def test_a_judgment_out_of_scope_is_its_own_group_only_when_asked():
    r = row(dq="false_abstention") | {"answer_json": '{"reason": "the tools do not cover this"}'}
    assert (outcome(r), outcome(r, scope="own group")) == ("judgment", "tool scope")
    assert outcome(r | {"condition": "B"}, scope="own group") == "judgment"


def test_the_grid_counts_each_option_of_each_choice():
    from tsbench_explore.other_rules import _choices

    rows = [{"figure": 9, "statement": "s", "rule": f"a: {a}; b: {b}", "holds": a == "x"} for a in "xy" for b in "pq"]
    got = {(c["choice"], c["option"]): (c["n_hold"], c["n_rules"]) for c in _choices({"f": rows})}
    assert got == {("a", "x"): (2, 2), ("a", "y"): (0, 2), ("b", "p"): (1, 2), ("b", "q"): (1, 2)}
