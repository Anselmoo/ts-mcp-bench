"""Text-only gateway models come from a /v1/models snapshot recorded in the plan, not from a hand list.

The snapshot `fixtures/gwdg-v1-models-2026-12-01.json` holds the `input` lists GWDG's /v1/models gave on 2026-12-01
for six models of the gateway set as it stood that day. `gemma-4-31b-it`, in the Study 2 set since 2 December 2026,
is not in it (its input list is the one recorded in the plan header of its run set), so the tests use
`glm-5.3-flash` as the model a snapshot does not list.

Red before the fix (the hand list `TEXT_ONLY_GATEWAY_MODELS` still named qwen3.8-27b, which takes images):
`conditions.disallowed_tools("C", "qwen3.8-27b", True)` returned the image tools: "AssertionError:
['mcp__tanabesugano__ts_plot_png', 'mcp__tanabesugano__ts_emit_png']".
"""
from __future__ import annotations

import hashlib
import json
import pathlib

import pytest

from tsbench import conditions
from tsbench import plan as P
from tsbench.tasks import load

SNAPSHOT = pathlib.Path(__file__).parent / "fixtures" / "gwdg-v1-models-2026-12-01.json"
IMAGE_TOOLS = list(conditions.IMAGE_TOOLS)


def snap() -> dict:
    return conditions.read_gateway_models(SNAPSHOT)


def test_the_snapshot_is_read_with_its_sha256():
    got = snap()
    assert got["sha256"] == hashlib.sha256(SNAPSHOT.read_bytes()).hexdigest()
    assert got["inputs"]["qwen3.8-27b"] == ["text", "image", "video"]
    assert got["inputs"]["qwen3-coder-next"] == ["text"]


@pytest.mark.parametrize("model,blocked", [("qwen3.8-27b", []), ("qwen3.6-35b-a3b", []),
                                           ("deepseek-v4.1-flash-1017", []), ("qwen3.5-397b-a17b", []),
                                           ("qwen3-coder-next", IMAGE_TOOLS),
                                           ("qwen3-30b-a3b-instruct-2507", IMAGE_TOOLS),
                                           ("gwdg-qwen3.8-27b", []), ("gwdg-qwen3-coder-next", IMAGE_TOOLS)])
def test_text_only_iff_the_input_lacks_image(model, blocked):
    inputs = snap()["inputs"]
    assert conditions.disallowed_tools("C", model, True, inputs) == blocked
    assert conditions.disallowed_tools("C_named", model, True, inputs) == blocked
    assert conditions.disallowed_tools("B", model, True, inputs) == []
    assert conditions.disallowed_tools("C", model, False, inputs) == []


def test_a_gateway_c_run_without_a_snapshot_or_a_listed_model_is_refused():
    with pytest.raises(conditions.GatewayModelsError, match="no /v1/models snapshot"):
        conditions.disallowed_tools("C", "qwen3.8-27b", True)
    with pytest.raises(conditions.GatewayModelsError, match="'glm-5.3-flash' is not in the /v1/models snapshot"):
        conditions.disallowed_tools("C", "glm-5.3-flash", True, snap()["inputs"])
    assert conditions.disallowed_tools("A", "anything", True) == []


def _spec(models, conds=("A", "C")):
    return {"split": "pilot", "models": list(models), "conditions": list(conds), "efforts": ["medium"], "k": 1,
            "budget_usd": 1.0, "limit": 1, "gateway": True, "task_set": "v3"}


def _build(models, conds=("A", "C"), gateway_models="snap"):
    tasks = load("pilot", "v3")[:1]
    return P.build_plan(tasks, _spec(models, conds), created_utc="2026-12-01T00:00:00+00:00",
                        gateway_models=snap() if gateway_models == "snap" else gateway_models)


def test_the_plan_records_the_snapshot_and_decides_the_tools_from_it():
    plan = _build(["qwen3.8-27b", "qwen3-coder-next"])
    assert plan.header["gateway_models"] == {"sha256": snap()["sha256"],
                                             "inputs": {"qwen3.8-27b": ["text", "image", "video"],
                                                        "qwen3-coder-next": ["text"]}}
    blocked = {(r["model"], r["condition"]): r["disallowed_tools"] for r in plan.runs}
    assert blocked == {("qwen3.8-27b", "A"): [], ("qwen3.8-27b", "C"): [],
                       ("qwen3-coder-next", "A"): [], ("qwen3-coder-next", "C"): IMAGE_TOOLS}
    assert P.validate_lines(plan.text().splitlines()) == []


def test_a_gateway_plan_refuses_a_model_missing_from_the_snapshot_and_c_without_one():
    with pytest.raises(P.PlanError, match="'glm-5.3-flash' is not in the /v1/models snapshot"):
        _build(["qwen3.8-27b", "glm-5.3-flash"], conds=("A",))
    with pytest.raises(P.PlanError, match="needs --gateway-models FILE"):
        _build(["qwen3.8-27b"], gateway_models=None)
    assert "gateway_models" not in _build(["qwen3.8-27b"], conds=("A", "B"), gateway_models=None).header


def test_a_direct_plan_records_no_snapshot():
    tasks = load("pilot", "v3")[:1]
    plan = P.build_plan(tasks, {**_spec(["claude-haiku-5-5"]), "gateway": False}, gateway_models=snap())
    assert "gateway_models" not in plan.header
    assert all(r["disallowed_tools"] == [] for r in plan.runs)


def test_the_snapshot_must_have_the_gwdg_shape(tmp_path):
    bad = tmp_path / "m.json"
    for text in ("[]", "{}", '{"data": {}}', "not json"):
        bad.write_text(text, encoding="utf-8")
        with pytest.raises(conditions.GatewayModelsError, match="not a /v1/models snapshot"):
            conditions.read_gateway_models(bad)


def test_an_entry_without_input_refuses_only_a_plan_that_uses_that_model(tmp_path):
    """GWDG may list a model without an `input` list (an embedding model, say). That entry makes the model unusable for
    a plan, not the whole snapshot: every other model is read, and a plan naming the entry's model is refused.

    Red before the fix: tsbench.conditions.GatewayModelsError: .../m.json: an entry without a string `id` and a list
    `input`: {'id': 'e5-mistral-7b-instruct'}"""
    path = tmp_path / "m.json"
    path.write_text(json.dumps({"data": [{"id": "qwen3.6-35b-a3b", "input": ["text", "image"]},
                                         {"id": "e5-mistral-7b-instruct"},
                                         {"id": "odd-model", "input": "text"},
                                         {"no_id": True}, "junk",
                                         {"id": "qwen3-coder-next", "input": ["text"]}]}), encoding="utf-8")
    got = conditions.read_gateway_models(path)
    assert got["sha256"] == hashlib.sha256(path.read_bytes()).hexdigest()
    assert conditions.model_inputs("qwen3.6-35b-a3b", got["inputs"]) == ["text", "image"]
    assert conditions.disallowed_tools("C", "qwen3-coder-next", True, got["inputs"]) == IMAGE_TOOLS
    for model in ("e5-mistral-7b-instruct", "odd-model"):
        with pytest.raises(conditions.GatewayModelsError, match=f"'{model}' has no `input` list"):
            conditions.model_inputs(model, got["inputs"])
    plan = _build(["qwen3.6-35b-a3b", "qwen3-coder-next"], gateway_models=got)
    assert plan.header["gateway_models"]["inputs"] == {"qwen3.6-35b-a3b": ["text", "image"],
                                                       "qwen3-coder-next": ["text"]}
    with pytest.raises(P.PlanError, match="'e5-mistral-7b-instruct' has no `input` list"):
        _build(["qwen3.6-35b-a3b", "e5-mistral-7b-instruct"], conds=("A",), gateway_models=got)


def test_every_litellm_alias_is_mapped():
    text = (pathlib.Path(__file__).resolve().parents[2] / "contrib" / "gateway" / "litellm.yaml").read_text(
        encoding="utf-8")
    import re
    aliases = dict(re.findall(r"model_name:\s*(\S+)\s+litellm_params:\s+model:\s*openai/(\S+)", text))
    assert aliases == conditions.GATEWAY_ALIASES
