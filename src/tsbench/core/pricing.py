"""The cost of a run that has no result event (a timeout, a run cut by a restart or a crash, a set-aside attempt),
estimated from the usage events of its transcript with the pinned price table. No API call.

The claude CLI reports a run's cost only in its result event. Without one, the transcript still holds:
  * the usage of every API response on its assistant events (input, 5-minute cache write and cache read tokens are
    exact; output tokens are the count at the first streamed block, a small part of the real output),
  * the CLI's `thinking_tokens` events (`estimated_tokens_delta`), which follow the real thinking tokens closely,
  * the visible output itself (text, and the input of each tool call).
The estimate prices input and cache tokens exactly and the output as streamed output + thinking estimate + visible
characters / VISIBLE_CHARS_PER_TOKEN. It is an estimate, never a bill: back-tested on the runs that have a result
event it gives a little less than the reported cost (`docs/methods.md`, section 3.4). A model outside the table (a
gateway model) and a transcript with 1-hour cache writes (no price observed) get no estimate (None).
"""
from __future__ import annotations

import glob
import hashlib
import json
import pathlib
import re

from tsbench.core import resource
from tsbench.core.api_errors import is_context_overflow

__all__ = ["PRICE_TABLE", "PRICE_TABLE_SHA256", "attempt_cost", "attempts_cost", "estimate_cost",
           "estimate_cost_of_transcript", "price_of_usage", "price_table"]

PRICE_TABLE = "prices/claude-list-2026-11.json"
PRICE_TABLE_SHA256 = "6fc13d60e005267d80b822e92911504b9ba065f961f5d9e921dc193aebb0340f"


def price_table() -> dict:
    """The pinned price table; raises ValueError when the file is not the pinned one."""
    raw = resource(PRICE_TABLE).read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    if digest != PRICE_TABLE_SHA256:
        raise ValueError(f"price table {PRICE_TABLE} has sha256 {digest}, pinned {PRICE_TABLE_SHA256}")
    return json.loads(raw.decode("utf-8"))


def price_of_usage(model: str, usage: dict, output_tokens: float | None = None) -> float | None:
    """USD of one API usage record (`input_tokens`, `cache_creation_input_tokens`, `cache_read_input_tokens`,
    `output_tokens`) at the table's prices; `output_tokens` overrides the record's. None for a model outside the table
    or for 1-hour cache writes."""
    prices = price_table()["models"].get(model)
    if prices is None:
        return None
    detail = usage.get("cache_creation") if isinstance(usage.get("cache_creation"), dict) else {}
    if detail.get("ephemeral_1h_input_tokens"):
        return None
    out = usage.get("output_tokens", 0) if output_tokens is None else output_tokens
    return (prices["input"] * (usage.get("input_tokens") or 0)
            + prices["cache_write_5m"] * (usage.get("cache_creation_input_tokens") or 0)
            + prices["cache_read"] * (usage.get("cache_read_input_tokens") or 0)
            + prices["output"] * (out or 0)) / 1e6


def _visible_chars(block: dict) -> int:
    if block.get("type") == "text":
        return len(block.get("text") or "")
    if block.get("type") == "tool_use":
        return len(json.dumps(block.get("input"), ensure_ascii=False))
    return 0


def estimate_cost(events: list, model: str) -> dict | None:
    """{usd, basis, table, table_sha256, tokens} for the events of one transcript, or None when no usage can be priced
    (a model outside the table, 1-hour cache writes). One usage per message id (its largest streamed output count);
    each message is priced at its own model when the table has it, else at `model`. 0 USD when no API response
    started (no assistant event and no thinking event)."""
    table = price_table()
    per_msg: dict[str, tuple[str, dict]] = {}
    visible = 0
    thinking = 0
    for ev in events:
        if not isinstance(ev, dict):
            continue
        if ev.get("type") == "system" and ev.get("subtype") == "thinking_tokens":
            delta = ev.get("estimated_tokens_delta")
            thinking += delta if isinstance(delta, (int, float)) else 0
            continue
        if ev.get("type") != "assistant":
            continue
        msg = ev.get("message") if isinstance(ev.get("message"), dict) else {}
        usage = msg.get("usage") if isinstance(msg.get("usage"), dict) else None
        key = msg.get("id") or f"_{len(per_msg)}"
        if usage is not None:
            seen = per_msg.get(key)
            if seen is None or (usage.get("output_tokens") or 0) > (seen[1].get("output_tokens") or 0):
                per_msg[key] = (msg.get("model") if msg.get("model") in table["models"] else model, usage)
        visible += sum(_visible_chars(b) for b in msg.get("content") or [] if isinstance(b, dict))
    out_model = model if model in table["models"] else next((m for m, _ in per_msg.values()), None)
    if out_model is None:
        return None
    usd, streamed = 0.0, 0
    for msg_model, usage in per_msg.values():
        part = price_of_usage(msg_model, usage)
        if part is None:
            return None
        usd += part
        streamed += usage.get("output_tokens") or 0
    # the output beyond the streamed counts, also for a response still thinking when the run was cut (no assistant
    # event yet: its input is not known, so that estimate is a lower bound)
    extra_out = thinking + visible / table["visible_chars_per_output_token"]
    usd += table["models"][out_model]["output"] * extra_out / 1e6
    tokens = {k: sum(u.get(k) or 0 for _, u in per_msg.values())
              for k in ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens")}
    tokens.update(output_streamed=streamed, output_thinking_estimate=thinking, visible_chars=visible,
                  messages=len(per_msg))
    return {"usd": round(usd, 6), "table": table["name"], "table_sha256": PRICE_TABLE_SHA256, "tokens": tokens,
            "basis": "usage events x pinned price table; output = streamed + thinking estimate + visible chars / "
                     f"{table['visible_chars_per_output_token']:g}"}


def read_events(path: pathlib.Path | str) -> list[dict]:
    """The JSON objects of a transcript, one per line; a line that does not parse (a transcript cut mid-line) is
    skipped."""
    events = []
    for line in pathlib.Path(path).read_text(encoding="utf-8", errors="replace").split("\n"):
        try:
            ev = json.loads(line)
        except ValueError:
            continue
        if isinstance(ev, dict):
            events.append(ev)
    return events


def estimate_cost_of_transcript(path: pathlib.Path | str, model: str) -> dict | None:
    """`estimate_cost` of the transcript at `path`; None when it cannot be read."""
    try:
        return estimate_cost(read_events(path), model)
    except OSError:
        return None


def _meta_of(path: pathlib.Path) -> dict:
    try:
        rec = json.loads(path.with_name(path.name[: -len(".jsonl")] + ".meta.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return rec if isinstance(rec, dict) else {}


def _rate_limited(result: dict) -> bool:
    """HTTP 429, as `tsbench.run.runner.is_rate_limited` and `tsbench.score.score.not_evaluable_reason` read it."""
    text = str(result.get("result") or "").lower()
    return str(result.get("api_error_status") or "") == "429" or "rate limit" in text or "(429)" in text


def _paid_api_error(result: dict) -> bool:
    """An error result that ended in an API error other than HTTP 429 (as `tsbench.run.runner.is_api_error`)."""
    if not result.get("is_error") or _rate_limited(result) or is_context_overflow(result):
        return False
    status = result.get("api_error_status")
    return ((isinstance(status, int) and status >= 400) or result.get("terminal_reason") == "api_error"
            or str(result.get("result") or "").startswith("API Error:"))


def attempt_cost(attempt: pathlib.Path | str, model: str) -> float:
    """The money one set-aside attempt (`<stem>.attempt<N>.jsonl`) spent, by the rule of the runner's
    `unfinished_cost`: an attempt with a result event costs its reported cost when that is a paid API error other than
    HTTP 429, else 0 (a 429 is retried at no charge, a zero-cost error has none); an attempt without a result event
    costs what its sidecar (`<stem>.attempt<N>.meta.json`) booked when it is marked `cost_estimated` or above 0 (an
    estimate, or the per-call cap), else the estimate of its transcript at `model` (0 when there is none, a gateway
    model)."""
    attempt = pathlib.Path(attempt)
    try:
        events = read_events(attempt)
    except OSError:
        return 0.0
    last = events[-1] if events else None
    if isinstance(last, dict) and last.get("type") == "result":
        cost = last.get("total_cost_usd")
        return float(cost) if _paid_api_error(last) and isinstance(cost, (int, float)) else 0.0
    meta = _meta_of(attempt)
    booked = meta.get("cost_usd")
    if isinstance(booked, (int, float)) and not isinstance(booked, bool) and (booked > 0 or meta.get("cost_estimated")):
        return float(booked)
    est = estimate_cost(events, model)
    return float(est["usd"]) if est is not None else 0.0


_ATTEMPT = re.compile(r"\.attempt(\d+)\.jsonl$")


def attempts_cost(transcript: pathlib.Path | str, model: str) -> float:
    """The money of every attempt of this run that a retry or a resume set aside beside its transcript
    (`<stem>.attempt<N>.jsonl`, N digits; `attempt_cost` each). 0 when there is none."""
    transcript = pathlib.Path(transcript)
    stem = transcript.name[: -len(".jsonl")]
    total = 0.0
    for p in sorted(transcript.parent.glob(f"{glob.escape(stem)}.attempt*.jsonl")):
        m = _ATTEMPT.search(p.name)
        if m and p.name == f"{stem}.attempt{m.group(1)}.jsonl":
            total += attempt_cost(p, model)
    return total

