"""The effort a run sends: the requested effort, unless the model has no such level, then the next higher level it
accepts (`argv.effort_used`, `argv.EFFORT_LEVELS_BY_PREFIX`).

DeepSeek V4.1 on the GWDG gateway answered `--effort medium` with HTTP 400 "DeepSeek V4.1 reasoning_effort must be
low, high, xhigh, max, or an integer within [1, 100] in chat_template_kwargs" (run night-deepseek-v4.1-flash-1017-smoke,
1 December 2026), so a plan that requests medium for it must send high.

Red before the fix: AttributeError: module 'tsbench.conditions.argv' has no attribute 'effort_used'; the plan record
had no `effort_used` (KeyError: 'effort_used'); and the runner sent the requested level to DeepSeek V4.1:
AssertionError: assert 'medium' == 'high'.
"""
from __future__ import annotations

import json

import pytest

from tsbench import plan as P
from tsbench.conditions import argv as argv_mod
from tsbench.run import runner
from tsbench.tasks import load

DEEPSEEK, QWEN, GEMMA = "deepseek-v4.1-flash-1017", "qwen3.6-35b-a3b", "gemma-4-31b-it"
CLAUDE = ("claude-haiku-5-5", "claude-sonnet-5-5", "claude-opus-5-5")
SNAPSHOT = {"sha256": "0" * 64, "inputs": {DEEPSEEK: ["text", "image"], QWEN: ["text", "image"],
                                           GEMMA: ["text", "image"]}}


@pytest.mark.parametrize("model,requested,used", [
    (DEEPSEEK, "medium", "high"), ("gwdg-deepseek-v4.1-flash", "medium", "high"),
    (DEEPSEEK, "low", "low"), (DEEPSEEK, "high", "high"), (DEEPSEEK, "max", "max"),
    (QWEN, "medium", "medium"), (GEMMA, "medium", "medium"), (GEMMA, "low", "low"),
    *[(m, e, e) for m in CLAUDE for e in argv_mod.EFFORTS],
])
def test_effort_used_is_the_requested_or_the_next_higher_accepted_level(model, requested, used):
    assert argv_mod.effort_used(model, requested) == used


def test_the_table_names_only_levels_of_the_cli():
    for levels in argv_mod.EFFORT_LEVELS_BY_PREFIX.values():
        assert levels and set(levels) <= set(argv_mod.EFFORTS)


def _gateway_plan(models=(DEEPSEEK, QWEN, GEMMA), effort="medium"):
    spec = {"split": "pilot", "models": list(models), "conditions": ["A", "C"], "efforts": [effort], "k": 1,
            "budget_usd": 5.0, "gateway": True}
    return P.build_plan(load("pilot")[:1], spec, created_utc="2026-12-02T00:00:00+00:00", gateway_models=SNAPSHOT)


def test_a_gateway_plan_records_requested_and_used_effort_per_run_and_in_the_header():
    plan = _gateway_plan()
    for r in plan.runs:
        assert r["effort"] == "medium"  # the requested effort: run id and run folder keep it
        assert r["run_id"].split("/")[2] == "medium"
        want = "high" if r["model"] == DEEPSEEK else "medium"
        # recorded where the rule changes the level; elsewhere absent, so those plan_ids stay as they were
        assert r.get("effort_used", "absent") == ("high" if r["model"] == DEEPSEEK else "absent")
        assert P.effort_used_of(r) == want
        i = r["argv_template"].index("--effort")
        assert r["argv_template"][i + 1] == want
    rule = plan.header["effort_rule"]
    assert rule["used"] == {DEEPSEEK: {"medium": "high"}, QWEN: {"medium": "medium"}, GEMMA: {"medium": "medium"}}
    assert rule["levels"] == {k: list(v) for k, v in argv_mod.EFFORT_LEVELS_BY_PREFIX.items()}
    assert "next higher" in rule["rule"]
    assert f"- effort sent: {DEEPSEEK} medium -> high" in P.render_markdown(plan)
    assert P.validate_lines(plan.text().splitlines()) == []


def test_a_claude_plan_is_unchanged():
    spec = {"split": "pilot", "models": list(CLAUDE), "conditions": ["A"], "efforts": ["medium", "high"], "k": 1,
            "budget_usd": 5.0}
    plan = P.build_plan(load("pilot")[:1], spec, created_utc="2026-12-02T00:00:00+00:00")
    for r in plan.runs:
        assert "effort_used" not in r and P.effort_used_of(r) == r["effort"]
        assert r["argv_template"] == P.argv_template(r["condition"], r["model"], r["effort"], r["max_turns"],
                                                     r["answer_schema"], r["disallowed_tools"])


def test_the_runner_sends_the_used_effort_and_refuses_a_record_without_it(tmp_path, capsys):
    plan = _gateway_plan(models=(DEEPSEEK,))
    path = tmp_path / "plan.jsonl"
    P.write_plan(plan, path, markdown=False)
    assert runner.main(["--plan", str(path), "--out", str(tmp_path / "o"), "--dry-run"]) == 0
    meta = json.loads(next((tmp_path / "o").glob(f"{DEEPSEEK}/A/medium/*.meta.json")).read_text(encoding="utf-8"))
    assert meta["argv"][meta["argv"].index("--effort") + 1] == "high"

    # a record of a plan built before the rule: medium would reach DeepSeek V4.1 and fail with HTTP 400
    old = [dict(r) for r in plan.runs]
    for r in old:
        r.pop("effort_used")
        r["argv_template"] = P.argv_template(r["condition"], r["model"], "medium", r["max_turns"],
                                             r["answer_schema"], r["disallowed_tools"])
    header = {**plan.header, "plan_id": P.plan_id_of(old)}
    header.pop("effort_rule")
    stale = tmp_path / "stale.jsonl"
    stale.write_text(P.serialize(header, old), encoding="utf-8")
    with pytest.raises(runner.Abort):
        runner.main(["--plan", str(stale), "--out", str(tmp_path / "o2"), "--dry-run"])
    assert "effort_used 'medium' in the plan, the effort rule gives 'high'" in capsys.readouterr().err
