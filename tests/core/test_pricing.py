"""The pinned price table and the cost estimate of a run without a result event (tsbench.core.pricing)."""
from __future__ import annotations

import hashlib
import json

import pytest

from tsbench.core import pricing, resource


def usd(est: dict | None) -> float:
    """The USD of a cost estimate that must exist."""
    assert est is not None
    return float(est["usd"])

OPUS, HAIKU = "claude-opus-5-5", "claude-haiku-5-5"


def usage(inp=0, write=0, read=0, out=0, write_1h=0) -> dict:
    return {"input_tokens": inp, "cache_creation_input_tokens": write + write_1h, "cache_read_input_tokens": read,
            "output_tokens": out, "cache_creation": {"ephemeral_5m_input_tokens": write,
                                                     "ephemeral_1h_input_tokens": write_1h}}


def assistant(mid: str, u: dict, *blocks, model=OPUS) -> dict:
    return {"type": "assistant", "message": {"id": mid, "model": model, "usage": u, "content": list(blocks)}}


def thinking(delta: int) -> dict:
    return {"type": "system", "subtype": "thinking_tokens", "estimated_tokens_delta": delta}


def test_the_price_table_is_pinned_and_reproduces_a_reported_cost_exactly():
    """A result event of the calibration (Opus B): 8 input, 3613 cache-write, 1895 cache-read and 1908 output tokens,
    total_cost_usd 0.056636. The table gives the same number."""
    raw = resource(pricing.PRICE_TABLE).read_bytes()
    assert hashlib.sha256(raw).hexdigest() == pricing.PRICE_TABLE_SHA256
    assert pricing.price_of_usage(OPUS, usage(8, 3613, 1895, 1908)) == pytest.approx(0.056636, abs=1e-12)
    assert set(pricing.price_table()["models"]) == {"claude-haiku-5-5", "claude-sonnet-5-5", "claude-opus-5-5"}


def test_a_changed_price_table_is_refused(monkeypatch):
    monkeypatch.setattr(pricing, "PRICE_TABLE_SHA256", "0" * 64)
    with pytest.raises(ValueError, match="pinned"):
        pricing.price_table()


def test_the_estimate_takes_one_usage_per_message_and_adds_thinking_and_visible_output():
    """Two streamed events of one message count once (the larger output count), input and cache tokens exactly; the
    output adds the thinking estimate and the visible characters / 2."""
    events = [
        {"type": "system", "subtype": "init"},
        thinking(100), thinking(50),
        assistant("m1", usage(4, 1000, 0, 3), {"type": "thinking", "thinking": ""}),
        assistant("m1", usage(4, 1000, 0, 9), {"type": "text", "text": "x" * 40}),
        assistant("m2", usage(2, 200, 1000, 5), {"type": "tool_use", "name": "Bash", "input": {"command": "ls"}}),
        {"type": "user", "message": {"content": []}},
    ]
    est = pricing.estimate_cost(events, OPUS)
    visible = 40 + len(json.dumps({"command": "ls"}))
    out = 9 + 5 + 150 + visible / 2
    want = (4.0 * 6 + 5.0 * 1200 + 0.2 * 1000 + 20.0 * out) / 1e6
    assert est["usd"] == pytest.approx(want, abs=1e-6)
    assert est["tokens"]["messages"] == 2 and est["tokens"]["output_thinking_estimate"] == 150
    assert est["table_sha256"] == pricing.PRICE_TABLE_SHA256


def test_no_api_response_costs_nothing_and_an_unpriced_run_gets_no_estimate():
    assert usd(pricing.estimate_cost([{"type": "system", "subtype": "init"}], HAIKU)) == 0.0
    assert pricing.estimate_cost([assistant("m", usage(1, 1, 1, 1), model="gwdg-x")], "gwdg-x") is None
    assert pricing.estimate_cost([assistant("m", usage(1, 0, 0, 1, write_1h=10))], OPUS) is None


def test_a_transcript_cut_mid_line_is_estimated_from_its_whole_lines(tmp_path):
    p = tmp_path / "t.jsonl"
    whole = json.dumps(assistant("m1", usage(10, 0, 0, 0)))
    p.write_text(whole + "\n" + whole[:30], encoding="utf-8")
    assert usd(pricing.estimate_cost_of_transcript(p, OPUS)) == pytest.approx(4.0 * 10 / 1e6)
    assert pricing.estimate_cost_of_transcript(tmp_path / "missing.jsonl", OPUS) is None


def test_a_run_cut_inside_its_first_response_counts_its_thinking():
    """A run cut while the first response was still thinking has thinking_tokens events and no assistant event (two
    set-aside calibration attempts). Its thinking is priced as output; its input is not known (a lower bound).
    Observed red against 59d70c3: assert 0.0 == 0.005 ± 5.0e-09."""
    events = [{"type": "system", "subtype": "init"}, thinking(6000), thinking(4000)]
    assert usd(pricing.estimate_cost(events, HAIKU)) == pytest.approx(0.5 * 10000 / 1e6)
