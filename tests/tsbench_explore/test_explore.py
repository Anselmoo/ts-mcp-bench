"""Tests for src/tsbench_explore: fit calls of a transcript, the stage of a run, rendering and checking claims."""
from __future__ import annotations

import json

import pytest

from tsbench.score.extract import Transcript
from tsbench_explore import error_stages, record
from tsbench_explore.fits import FIT_TOOL, FitCall, fit_calls

FIT = {"fitted_Dq": 1000.0, "fitted_B": 800.0, "fitted_C": 3200.0, "Dq_source": "fitted", "B_source": "fitted",
       "C_source": "default", "c_fitted": False, "c_is_default": True, "Dq_convention": "Oh",
       "rmse_cm1": 0.0, "minima": [{"ambiguous": False}]}


def ok(**fields) -> FitCall:
    return FitCall(0, "x", "ok", FIT | fields)


# ------------------------------------------------------------------------------------------------------ fit calls
def transcript(*pairs) -> Transcript:
    tr = Transcript()
    for i, (content, is_error) in enumerate(pairs):
        tr.tool_uses.append({"name": FIT_TOOL, "input": {}, "id": f"t{i}"})
        if content is not None:
            tr.tool_results.append({"tool_use_id": f"t{i}", "content": content, "is_error": is_error})
    tr.tool_uses.append({"name": "Bash", "input": {}, "id": "other"})
    return tr


def test_fit_calls_status_of_each_answer_kind():
    tr = transcript((json.dumps({"result": FIT}), False), (json.dumps({"result": {"error": "no level"}}), False),
                    ("schema rejected", True), ("not json", False), (None, False))
    calls = fit_calls(tr)
    assert [c.status for c in calls] == ["ok", "server_error", "tool_error", "unparsed", "no_result"]
    assert calls[1].error == "no level" and calls[0].result == FIT


def test_determined_needs_fitted_source_and_for_c_a_real_fit():
    f = ok()
    assert f.determined("Dq") and f.determined("B") and not f.determined("C")
    assert ok(C_source="fitted", c_fitted=True, c_is_default=False).determined("C")
    assert not ok(C_source="fitted", c_fitted=True, c_is_default=True).determined("C")


def test_ambiguous_reads_the_minima():
    assert ok(minima=[{"ambiguous": False}, {"ambiguous": True}]).ambiguous
    assert not ok().ambiguous and not FitCall(0, "x", "server_error", None).ambiguous


# -------------------------------------------------------------------------------------------------------- claims
@pytest.mark.parametrize(("raw", "rule", "out"), [
    ("169", "integer", "169"), ("0.4852071006", "percent:0", "49"), ("0.125", "dp:2", "0.13"),
    ("0.115", "dp:2", "0.12"), ("0.1108280255", "percent:1", "11.1"),
])
def test_render_rounds_half_up(raw, rule, out):
    assert record.render(raw, rule) == out


def test_render_refuses_a_fraction_as_integer():
    with pytest.raises(ValueError):
        record.render("1.5", "integer")


def test_check_claims(tmp_path):
    (tmp_path / "a").mkdir()
    (tmp_path / "a" / "t.csv").write_text("k,n\nx,3\ny,4\ny,5\n", encoding="utf-8")
    claims = tmp_path / "claims.toml"
    claims.write_text(
        '[[claim]]\nid="ok"\n'
        'analysis="a"\ntable="t.csv"\nwhere={k="x"}\ncolumn="n"\nrule="integer"\nprinted="3"\n'
        '[[claim]]\nid="wrong"\n'
        'analysis="a"\ntable="t.csv"\nwhere={k="x"}\ncolumn="n"\nrule="integer"\nprinted="4"\n'
        '[[claim]]\nid="two"\nanalysis="a"\ntable="t.csv"\nwhere={k="y"}\ncolumn="n"\nrule="integer"\nprinted="4"\n'
        '[[claim]]\nid="gone"\nanalysis="a"\ntable="u.csv"\nwhere={k="x"}\ncolumn="n"\nrule="integer"\nprinted="3"\n',
        encoding="utf-8")
    report = {c["id"]: c for c in record.check_claims(claims, tmp_path)}
    assert report["ok"]["ok"] and report["ok"]["table_sha256"]
    assert not report["wrong"]["ok"] and report["wrong"]["rendered"] == "3"
    assert not report["two"]["ok"] and "2 rows" in report["two"]["error"]
    assert not report["gone"]["ok"] and "missing" in report["gone"]["error"]


# ---------------------------------------------------------------------------------------------------- error stages
def stage_row(**kw) -> dict:
    return {"verdict_dq": "within", "verdict_b": "within", "verdict_c": "not_required", "unparseable": "False",
            "condition": "C", "answer_json": "{}", "correct": "False", "verdicts_json": ""} | kw


@pytest.mark.parametrize(("kw", "stages"), [
    ({"unparseable": "True"}, ["answer"]),
    ({"verdict_dq": "no_answer", "answer_json": ""}, ["answer"]),
    ({"verdict_dq": "missing", "verdict_b": "missing"}, ["interpretation"]),
    ({"verdict_dq": "not_judged"}, ["interpretation"]),
    ({"verdict_b": "out_of_tolerance", "verdict_c": "missing"}, ["numerical", "interpretation"]),
    ({"verdict_b": "out_of_tolerance", "verdict_c": "value_for_undetermined"}, ["numerical", "interpretation"]),
    ({"verdict_dq": "out_of_scope_answer", "answer_json": '{"reason": "The tools do not support d9."}'},
     ["tool_scope"]),
    ({"verdict_dq": "out_of_scope_answer", "condition": "A",
      "answer_json": '{"reason": "The tools do not support d9."}'}, ["interpretation"]),
])
def test_error_stage_precedence(kw, stages):
    assert error_stages.classify(stage_row(**kw)) == stages


def series(*verdicts: str) -> dict:
    """A run on a series whose members have these verdicts on B."""
    members = {str(k): {"Dq": "within", "B": v} for k, v in enumerate(verdicts)}
    return stage_row(verdict_b="mixed", verdicts_json=json.dumps(members))


@pytest.mark.parametrize(("row", "kind"), [
    (stage_row(correct="True", unparseable="True"), "right"),
    (stage_row(unparseable="True"), "none"),
    (stage_row(answer_json="null", verdict_b="missing"), "none"),
    (stage_row(answer_json="", verdict_dq="no_answer"), "none"),
    (stage_row(verdict_dq="missing", verdict_b="missing"), "judgment"),
    (stage_row(verdict_c="missing_abstention"), "judgment"),
    (stage_row(verdict_dq="zero_width"), "calculation"),
    (stage_row(verdict_dq="misses_reference", verdict_b="false_abstention"), "calculation"),
    (series("within", "false_abstention"), "judgment"),
    (series("within", "out_of_tolerance"), "calculation"),
    (series("false_abstention", "out_of_tolerance"), "calculation"),
])
def test_kind_of_a_run(row, kind):
    """Decision table: right, then no answer, then a calculation error, then a judgment error."""
    assert error_stages.outcome(row) == kind


def test_a_run_whose_verdicts_do_not_explain_it_is_refused():
    with pytest.raises(ValueError, match="no verdict explains"):
        error_stages.outcome(stage_row())
    with pytest.raises(ValueError, match="unknown verdicts"):
        error_stages.outcome(stage_row(verdict_b="new_word"))
