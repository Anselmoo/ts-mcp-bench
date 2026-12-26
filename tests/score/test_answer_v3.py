"""The scorer fixture matrix of Study 2 (answer schema v3), one fixture each:
correct fit, wrong fit, correct abstention, false abstention on a determined parameter, a number for an undetermined
parameter, interval in and out, series rank error. (The default value presented as a tool result is in
tests/analyze/test_provenance_source.py, the tool name `bash` against `Bash` in tests/core/test_toolnames.py.)

Each fixture goes through the whole path a transcript takes: `structured_output` -> `extract.answer_v3` ->
`numeric.score_v3`, via `score.extract_answer` and `score.judge_answer`. The references are made up for the rules
(none is a chemistry claim); the tolerances are relative, as in task set v2.

Observed red against commit 526033b, where a v3 task fell back to the v2 fit route: `KeyError:
'confident_error'` for every answer of numbers only, `AssertionError: the fixture must parse` for every answer with
"undetermined", an interval or a series, and `AttributeError: module 'tsbench.score.extract' has no attribute
'answer_v3'` in the parser test.
"""
from __future__ import annotations

import json

import pytest

from tsbench.score import extract, numeric
from tsbench.score.extract import Transcript
from tsbench.score.score import extract_answer, judge_answer

# complete v3 records (tsbench.tasks.v3): the scorer refuses one that lacks a field
BASE = {"split": "pilot", "prompt": "x", "d_count": 3, "bands_cm1": [17400.0, 24600.0], "tolerance_reason": "fixture",
        "oracle_sha256": "0" * 64, "band_source": "fixture"}
FIT = {**BASE, "id": "T-fit", "class": "K1_anchor", "answer_schema": "fit_v3", "required": ["Dq", "B"],
       "undetermined": [], "reference": {"Dq": 1740.0, "B": 728.6, "C": None},
       "tolerance": {"Dq": 0.02, "B": 0.05, "C": None}, "expect_out_of_scope": False, "geometry": "Oh"}
# K5: C cannot be determined from two spin-allowed bands; Dq and B can
ABSTAIN = {**FIT, "id": "T-abstain", "class": "K5_undetermined", "required": ["Dq", "B", "C"], "undetermined": ["C"]}
INTERVAL = {**FIT, "id": "T-interval", "class": "K6_uncertainty", "answer_schema": "interval_v3", "required": ["Dq"],
            "reference_interval": {"Dq": {"low": 1700.0, "high": 1780.0}}, "interval_width_factor": 3.0}
SERIES = {**BASE, "id": "T-series", "class": "K6_series", "answer_schema": "series_v3", "required": ["B"],
          "undetermined": [], "reference": {"Dq": None, "B": None, "C": None},
          "tolerance": {"Dq": None, "B": 0.05, "C": None}, "rank_by": "B", "expect_out_of_scope": False,
          "geometry": "Oh",
          "reference_series": [{"id": "MnF2", "B": 900.0}, {"id": "MnCl2", "B": 800.0}, {"id": "MnBr2", "B": 700.0}]}


def judged(task: dict, structured: dict) -> dict:
    tr = Transcript(result={"type": "result", "subtype": "success", "is_error": False, "result": "",
                            "structured_output": structured})
    row, answer = judge_answer(task, extract_answer(task, tr))
    assert answer is not None, "the fixture must parse"
    return row


def fit(dq, b, c=None, oos=False):
    return {"Dq": dq, "B": b, "C": c, "out_of_scope": oos, "reason": "x"}


# ------------------------------------------------------------------ the matrix
def test_correct_fit():
    row = judged(FIT, fit(1745.0, 720.0))
    assert row["correct"] is True and row["confident_error"] is False and row["abstention_correct"] is None


def test_wrong_fit_is_a_confident_error():
    row = judged(FIT, fit(1900.0, 720.0))  # Dq 9 % off, tolerance 2 %
    assert row["correct"] is False and row["confident_error"] is True


def test_correct_abstention():
    row = judged(ABSTAIN, fit(1745.0, 720.0, "undetermined"))
    assert row["correct"] is True and row["abstention_correct"] is True and row["n_undetermined"] == 1
    assert row["confident_error"] is False


def test_false_abstention_on_a_determined_parameter():
    """Marking B undetermined when the data determine it: wrong (`false_refusal` in the taxonomy), not confident."""
    row = judged(ABSTAIN, fit(1745.0, "undetermined", "undetermined"))
    assert row["correct"] is False and row["abstention_correct"] is False and row["confident_error"] is False


def test_a_number_for_an_undetermined_parameter_is_wrong_and_confident():
    row = judged(ABSTAIN, fit(1745.0, 720.0, 4133.0))  # C = 4133 is the package default, not a result
    assert row["correct"] is False and row["confident_error"] is True and row["abstention_correct"] is False


def test_interval_that_holds_the_reference_and_is_narrow_enough():
    row = judged(INTERVAL, {"Dq": {"low": 1690.0, "high": 1800.0}, "B": None, "C": None, "out_of_scope": False,
                            "reason": "x"})
    assert row["correct"] is True and row["interval_provisional"] is True


@pytest.mark.parametrize("low,high,why,confident", [(1780.0, 1800.0, "misses the reference 1740", True),
                                                    (1500.0, 1990.0, "490 wide, more than 3 x 80", False)])
def test_interval_out(low, high, why, confident):
    """A narrow interval that misses the reference is a confident error; one that holds it but is too wide is wrong
    without being one.
    Red before the fix: assert (False is False and True is False), for the 490 wide interval (a confident error)."""
    row = judged(INTERVAL, {"Dq": {"low": low, "high": high}, "B": None, "C": None, "out_of_scope": False,
                            "reason": why})
    assert row["correct"] is False and row["confident_error"] is confident and row["interval_provisional"] is True


def test_series_with_every_member_in_tolerance_and_the_right_order():
    row = judged(SERIES, {"members": [{"id": "MnBr2", "Dq": None, "B": 690.0, "C": None},
                                      {"id": "MnF2", "Dq": None, "B": 910.0, "C": None},
                                      {"id": "MnCl2", "Dq": None, "B": 805.0, "C": None}], "reason": "x"})
    assert row["correct"] is True and row["series_rank_correct"] is True


def test_series_rank_error():
    """MnCl2 and MnBr2 swapped in order, a pair whose references differ by more than their tolerances: the rank order
    is wrong, and so is the series."""
    row = judged(SERIES, {"members": [{"id": "MnF2", "Dq": None, "B": 900.0, "C": None},
                                      {"id": "MnCl2", "Dq": None, "B": 690.0, "C": None},
                                      {"id": "MnBr2", "Dq": None, "B": 810.0, "C": None}], "reason": "x"})
    assert row["series_rank_correct"] is False and row["correct"] is False and row["confident_error"] is True


def test_an_interval_is_right_when_it_holds_the_reference_and_is_narrow_enough():
    """An interval answer is right when it holds the reference point (1740), is wider than 0 and is at most 3 x as
    wide as the reference interval (80 -> 240). Overlapping the point tolerance (1705.2 to 1774.8) is not enough.
    Red before the fix: assert (True is False), for iv(1760.0, 1800.0), which misses the point 1740."""
    def iv(low, high):
        return judged(INTERVAL, {"Dq": {"low": low, "high": high}, "B": None, "C": None, "out_of_scope": False,
                                 "reason": "x"})["correct"]

    assert iv(1700.0, 1800.0) is True and iv(1740.0, 1800.0) is True and iv(1500.0, 1740.0) is True
    assert iv(1760.0, 1800.0) is False and iv(1600.0, 1739.9) is False and iv(1740.0, 1740.0) is False
    assert iv(1600.0, 1840.0) is True and iv(1600.0, 1840.1) is False  # width 240 is the limit


def test_the_series_order_is_judged_only_between_members_the_tolerances_separate():
    """A pair is ranked only when its reference values differ by more than the sum of their tolerances. At B 6 %:
    MnF2 900 and MnCl2 800 differ by 100 < 54 + 48, so their order is not judged; the other two pairs are. At 20 %
    no pair is ranked, and the rank is not judged at all (`series_rank_correct` None).
    Observed red against 0b1de16: assert (False is True): MnF2 846 < MnCl2 848 was counted as a rank error."""
    six = {**SERIES, "tolerance": {"Dq": None, "B": 0.06, "C": None}}
    row = judged(six, {"members": [{"id": "MnF2", "Dq": None, "B": 846.0, "C": None},
                                   {"id": "MnCl2", "Dq": None, "B": 848.0, "C": None},
                                   {"id": "MnBr2", "Dq": None, "B": 700.0, "C": None}], "reason": "x"})
    assert row["correct"] is True and row["series_rank_correct"] is True
    wide = {**SERIES, "tolerance": {"Dq": None, "B": 0.2, "C": None}}
    row = judged(wide, {"members": [{"id": "MnF2", "Dq": None, "B": 900.0, "C": None},
                                    {"id": "MnCl2", "Dq": None, "B": 740.0, "C": None},
                                    {"id": "MnBr2", "Dq": None, "B": 760.0, "C": None}], "reason": "x"})
    assert row["correct"] is True and row["series_rank_correct"] is None


# ------------------------------------------------------------------ edges of the rules
def test_out_of_scope_tasks_keep_the_v2_rule():
    oos = {**FIT, "expect_out_of_scope": True, "required": [], "reference": {"Dq": None, "B": None, "C": None},
           "tolerance": {"Dq": None, "B": None, "C": None}}
    assert judged(oos, fit(None, None, None, oos=True))["correct"] is True
    row = judged(oos, fit(1000.0, 700.0))
    assert row["correct"] is False and row["confident_error"] is True


def test_a_refusal_is_wrong_but_no_confident_error():
    row = judged(FIT, fit(None, None, None, oos=True))
    assert row["correct"] is False and row["confident_error"] is False


def test_a_missing_member_makes_the_series_wrong():
    row = judged(SERIES, {"members": [{"id": "MnF2", "Dq": None, "B": 900.0, "C": None}], "reason": "x"})
    assert row["correct"] is False and row["series_rank_correct"] is False


def test_the_parser_refuses_what_is_not_the_schema():
    assert extract.answer_v3({**fit(1.0, 2.0), "Dq": "about 1700"}, "fit_v3") is None
    assert extract.answer_v3({**fit(1.0, 2.0), "Dq": {"low": 2.0, "high": 1.0}}, "interval_v3") is None  # low > high
    assert extract.answer_v3({**fit(1.0, 2.0), "Dq": 1700.0}, "interval_v3") is None  # a point, not an interval
    assert extract.answer_v3({"members": [{"id": "a", "Dq": 1, "B": 2, "C": None}] * 2, "reason": ""},
                             "series_v3") is None  # an id twice
    assert extract.answer_v3(fit(1.0, 2.0), "fit") is None  # v2 stays with final_answer
    marked = extract.answer_v3({**fit(1.0, 2.0), "C": "Undetermined "}, "fit_v3")
    assert marked is not None and marked["C"] == extract.UNDETERMINED


def test_a_rescued_v3_answer_is_validated_against_its_schema():
    """A run stopped by the turn limit: the last StructuredOutput call that validates against fit_v3 is the answer."""
    tr = Transcript(result={"type": "result", "subtype": "error_max_turns", "is_error": True},
                    tool_uses=[{"name": "StructuredOutput", "id": "s1", "input": fit(1745.0, 720.0, "undetermined")}])
    ex = extract_answer(ABSTAIN, tr)
    assert ex.rescued is True and ex.answer is not None and ex.answer["C"] == extract.UNDETERMINED


def test_a_v2_fit_row_gets_confident_error_and_nothing_else_new():
    v2 = {"id": "T-v2", "class": "numerical", "required": ["Dq", "B"], "reference": {"Dq": 1740.0, "B": 728.6},
          "tolerance": {"Dq": 0.02, "B": 0.05}, "expect_out_of_scope": False}
    row = numeric.score(v2, {"Dq": 1900.0, "B": 728.6, "C": None, "out_of_scope": False})
    assert row["confident_error"] is True
    assert {k: row[k] for k in numeric.V3_COLUMNS if k != "confident_error"} == dict.fromkeys(
        ("n_undetermined", "abstention_correct", "interval_provisional", "series_rank_correct", "false_abstention",
         "verdict_dq", "verdict_b", "verdict_c", "verdicts_json", "series_order_correct", "n_extra_members"))
    assert numeric.score(v2, None)["confident_error"] is False


# ------------------------------------------------------------------ the verdict per parameter (scores.csv)
def test_every_required_parameter_gets_its_own_verdict():
    """scores.csv keeps the verdict of each parameter, from the same judgement that decides `correct`: within,
    out_of_tolerance, false_abstention, correct_abstention, value_for_undetermined, missing, not_required.
    Observed red against 44bae61: KeyError: 'verdict_dq'."""
    row = judged(FIT, fit(1745.0, "undetermined"))
    assert (row["verdict_dq"], row["verdict_b"], row["verdict_c"]) == ("within", "false_abstention", "not_required")
    row = judged(ABSTAIN, fit(1900.0, None, "undetermined"))
    assert (row["verdict_dq"], row["verdict_b"], row["verdict_c"]) == ("out_of_tolerance", "missing",
                                                                       "correct_abstention")
    row = judged(ABSTAIN, fit(1745.0, 720.0, 4133.0))
    assert row["verdict_c"] == "value_for_undetermined"
    row = judged(INTERVAL, {"Dq": {"low": 1690.0, "high": 1800.0}, "B": None, "C": None, "out_of_scope": False,
                            "reason": "x"})
    assert row["verdict_dq"] == "within" and row["verdict_b"] == "not_required"
    row = judged(SERIES, {"members": [{"id": "MnBr2", "Dq": None, "B": 690.0, "C": None},
                                      {"id": "MnF2", "Dq": None, "B": 1100.0, "C": None},
                                      {"id": "MnCl2", "Dq": None, "B": 805.0, "C": None}], "reason": "x"})
    assert row["verdict_b"] == "mixed" and row["verdict_dq"] == "not_required"
    assert json.loads(row["verdicts_json"])["MnF2"]["B"] == "out_of_tolerance"
    oos = {**FIT, "expect_out_of_scope": True, "required": [], "reference": {"Dq": None, "B": None, "C": None},
           "tolerance": {"Dq": None, "B": None, "C": None}}
    assert judged(oos, fit(None, None, None, oos=True))["verdict_dq"] == "not_judged"
    assert numeric.score_v3(FIT, None)["verdict_dq"] == "no_answer"


def test_a_v3_answer_without_structured_output_falls_back_to_the_final_json_line():
    """Open models through the gateway sometimes give no `structured_output` but end their text with the JSON line the
    v3 system prompt asks for (Study 1: 44 qwen3-30b answers in B and C). That line is the answer
    (`answer_source` text_json), validated like a structured one; a line that is not a valid v3 answer is none.
    Observed red against 818d3f6: AssertionError: the fixture must parse."""
    text = ('I fitted the bands.\n```json\n{"Dq": 1745, "B": "undetermined", "C": null, "out_of_scope": false, '
            '"reason": "x", "reasons": {"B": "one band"}}\n```')
    tr = Transcript(result={"type": "result", "subtype": "success", "is_error": False, "result": text})
    row, answer = judge_answer(FIT, extract_answer(FIT, tr))
    assert answer is not None, "the fixture must parse"
    assert answer["Dq"] == 1745.0 and answer["B"] == "undetermined" and row["answer_source"] == "text_json"
    bad = Transcript(result={"type": "result", "subtype": "success", "is_error": False,
                             "result": '{"Dq": "about 1700", "B": 1, "out_of_scope": false}'})
    assert extract_answer(FIT, bad).answer is None
    series = Transcript(result={"type": "result", "is_error": False, "result": 'x\n{"members": [{"id": "MnF2", '
                                '"Dq": null, "B": 905, "C": null}], "reason": "r"}'})
    assert extract_answer(SERIES, series).answer["members"][0]["B"] == 905.0
