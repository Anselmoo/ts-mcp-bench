"""The exploratory arm C_named: condition C with a system prompt that names the MCP server in one sentence.

Observed red against 8266c36: ValueError: unknown condition 'C_named'; choose from ['A', 'B', 'C', 'C_named'].
"""
from __future__ import annotations

import hashlib

import pytest

from tsbench import conditions
from tsbench import plan as P
from tsbench.core import resource
from tsbench.tasks import load

SENTENCE_C = "If tools are available in this session, you may use them."
SENTENCE_NAMED = "If tools or an MCP server are available in this session, you may use them."
# the A/B/C system prompts stay byte-identical (their sha256 as of 44bae61)
ABC_PROMPTS = {"fit_v3": "bf364f64feab44e47c55bc24e00a8e4c2be42625cf42c80e2087365552067343",
               "interval_v3": "990190ebe41adbeddfe8298e1d759054803cc7b79ab2364ae95dbf68140ab017",
               "series_v3": "8f0ce1c5cf9f71acd22e997d7cf49edb8ca169f0b5934d6ba8b2dbdc9bf35224"}


def sha(rel: str) -> str:
    return hashlib.sha256(resource(rel).read_bytes()).hexdigest()


def test_c_named_is_condition_c_in_everything_but_its_system_prompt():
    c, n = conditions.get("C"), conditions.get("C_named")
    assert (n.uses_mcp, n.uses_settings, n.tools) == (c.uses_mcp, c.uses_settings, c.tools)
    assert conditions.tools_expected("C_named") == conditions.tools_expected("C")
    assert conditions.max_turns("C_named") == conditions.max_turns("C")
    assert conditions.wall_timeout_s("C_named") == conditions.wall_timeout_s("C")
    assert conditions.EXPLORATORY_CONDITIONS == ("C_named",)


@pytest.mark.parametrize("schema", ["fit_v3", "interval_v3", "series_v3"])
def test_its_prompt_differs_from_c_only_in_the_sentence_and_both_are_pinned(schema):
    neutral = resource(f"prompts/neutral_{schema}.txt").read_text(encoding="utf-8")
    named = resource(f"prompts/named_{schema}.txt").read_text(encoding="utf-8")
    assert neutral.count(SENTENCE_C) == 1 and named == neutral.replace(SENTENCE_C, SENTENCE_NAMED)
    assert sha(f"prompts/neutral_{schema}.txt") == ABC_PROMPTS[schema]
    assert sha(f"prompts/named_{schema}.txt") == conditions.NAMED_PROMPT_SHA256[schema]


def test_a_plan_runs_c_named_with_its_own_prompt_and_the_abc_plan_id_does_not_change():
    spec = {"split": "pilot", "models": ["claude-haiku-5-5", "claude-opus-5-5"], "conditions": ["A", "B", "C"],
            "efforts": ["medium"], "k": 3, "budget_usd": 1.0, "limit": None, "task_set": "v3"}
    pins = {**P.live_pins(None)}
    pins.pop("b_stack_sha256", None)
    abc = P.build_plan(load("pilot", "v3"), spec, pins=pins)
    assert abc.plan_id == "99700ed1841c27feccf50c5fc4218e7a29bfeebfd00f05bf43472f6f266890c2"  # as before C_named
    named = P.build_plan(load("pilot", "v3")[:2], {**spec, "conditions": ["C_named"]}, pins=pins)
    for r in named.runs:
        assert r["system_prompt_file"].startswith("prompts/named_")
        assert r["system_prompt_sha256"] == conditions.NAMED_PROMPT_SHA256[r["answer_schema"]]
        assert r["expected_flags"] == ["c_no_mcp_call"] and r["tools_expected"] == conditions.tools_expected("C")
    assert P.validate_lines(named.text().splitlines()) == []


def test_a_preregistered_plan_refuses_c_named():
    with pytest.raises(P.PlanError, match="C_named"):
        P.require_preregistration("confirmatory", "10.5281/zenodo.1234567", conditions=["A", "C_named"])
    P.require_preregistration("confirmatory", "10.5281/zenodo.1234567", conditions=["A", "B", "C"])


def test_a_c_named_run_is_flagged_scored_and_traced_like_a_c_run(tmp_path):
    """The run flags (`c_no_mcp_call`) and the tool-use metric (expected tool) treat C_named as an MCP condition, and
    `plan build --i-have-preregistered` refuses it.
    Observed red against 8266c36: AssertionError: assert [] == ['c_no_mcp_call']."""
    from tsbench.plan import __main__ as plan_cli
    from tsbench.run import runner

    events = [{"type": "system", "subtype": "init"}, {"type": "result", "is_error": False}]
    flags_c, _ = runner.compute_flags("C", events, events[-1])
    flags_n, _ = runner.compute_flags("C_named", events, events[-1])
    assert flags_n == flags_c == ["c_no_mcp_call"]
    rc = plan_cli.main(["build", "--split", "confirmatory", "--task-set", "v3", "--models", "claude-haiku-5-5",
                        "--conditions", "C_named", "--effort", "medium", "--k", "1", "--budget-usd", "1",
                        "--i-have-preregistered", "10.5281/zenodo.1234567", "--out-plan", str(tmp_path / "p.json")])
    assert rc == 2 and not (tmp_path / "p.json").exists()


def test_the_flags_form_takes_c_named_in_any_case():
    """`--conditions` is matched against the condition keys without regard to case (a, b, c were always accepted).
    Observed red against 3123482: tsbench.plan.PlanError: unknown condition 'C_NAMED'; choose from ['A', 'B', 'C',
    'C_named']."""
    spec = P.spec_from_flags(split="pilot", models="claude-haiku-5-5", conditions="a,c_NAMED", efforts="medium", k=1,
                             budget_usd=1.0, task_set="v3")
    assert spec["conditions"] == ["A", "C_named"]
