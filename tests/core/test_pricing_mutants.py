"""Edges of the cost estimate of a run without a result event (tsbench.core.pricing) that test_pricing.py leaves open.

The expected values are computed from the pinned price table's numbers (USD per million tokens; Opus: input 4, 5-minute
cache write 5, cache read 0.2, output 20; Haiku: 0.1, 0.125, 0.01, 0.5; 2 visible characters per output token), not
from the code under test. Each test names the mutants it was seen to fail against (mutmut 3.8.1 names, module prefix
tsbench.core.pricing omitted) with the observed failure.

Surviving mutants without a test, each equivalent:
x_price_table__mutmut_10 ("UTF-8" for "utf-8": the same codec).
x_price_of_usage__mutmut_19, _21 (no default for a missing `output_tokens`, so None instead of 0): the price takes
`out or 0`, so None and 0 give the same price.
x_estimate_cost__mutmut_9 (`type == "system" or subtype == "thinking_tokens"`): a system event that is not a
thinking-tokens event carries no `estimated_tokens_delta` and adds 0, and the CLI emits the subtype only on system
events, so the same events are counted.
x_estimate_cost__mutmut_65, _66 (on a tie of the streamed output counts of one message the later usage replaces the
earlier one): the streamed events of one message repeat its input and cache counts, and the tie means the same output
count, so the kept usage prices the same.
"""
from __future__ import annotations

import json

import pytest

from tsbench.core import pricing

OPUS, HAIKU = "claude-opus-5-5", "claude-haiku-5-5"


def usage(inp=0, write=0, read=0, out=0) -> dict:
    return {"input_tokens": inp, "cache_creation_input_tokens": write, "cache_read_input_tokens": read,
            "output_tokens": out}


def assistant(mid: str, u, *blocks, model=OPUS) -> dict:
    msg = {"id": mid, "usage": u, "content": list(blocks)}
    if model is not None:
        msg["model"] = model
    return {"type": "assistant", "message": msg}


def thinking(delta) -> dict:
    ev = {"type": "system", "subtype": "thinking_tokens"}
    if delta is not None:
        ev["estimated_tokens_delta"] = delta
    return ev


def estimate(events: list, model: str) -> dict:
    est = pricing.estimate_cost(events, model)
    assert est is not None
    return est


# ------------------------------------------------------------------ price_of_usage
def test_the_output_count_can_be_overridden():
    """`output_tokens=1000` prices 1000 output tokens whatever the record says: 20 x 1000 / 1e6 = 0.02 USD.

    Observed red against mutant x_price_of_usage__mutmut_17 (the override ignored): assert 0.0002 == 0.02 ± 1.0e-12.
    """
    assert pricing.price_of_usage(OPUS, usage(out=10), output_tokens=1000) == pytest.approx(0.02, rel=1e-12)


@pytest.mark.parametrize("record,want", [({"cache_read_input_tokens": 1000}, 0.2 * 1000 / 1e6),
                                         ({"input_tokens": 10}, 4.0 * 10 / 1e6)],
                         ids=["only-cache-read", "only-input"])
def test_a_count_the_record_lacks_is_zero(record, want):
    """A usage record that holds only cache reads (or only input) prices nothing for the counts it lacks.

    Observed red against mutant x_price_of_usage__mutmut_24 (a missing output count is 1): assert 0.00022 == 0.0002
    ± 1.0e-12 (only-cache-read) and assert 6e-05 == 4e-05 ± 1.0e-12 (only-input).
    Observed red against mutant x_price_of_usage__mutmut_37 (a missing input count is 1): assert 0.000204 == 0.0002
    ± 1.0e-12, only-cache-read.
    Observed red against mutant x_price_of_usage__mutmut_53 (a missing cache-read count is 1): assert 4.02e-05 ==
    4e-05 ± 1.0e-12, only-input.
    """
    assert pricing.price_of_usage(OPUS, record) == pytest.approx(want, rel=1e-12)


# ------------------------------------------------------------------ estimate_cost
def test_an_event_that_is_no_object_and_a_thinking_delta_that_is_no_number_add_nothing():
    """An event that is no JSON object is skipped (the events after it still count), and a thinking-tokens event
    without a delta adds nothing: Haiku, 10 input tokens and 100 thinking tokens = (0.1 x 10 + 0.5 x 100) / 1e6 =
    51e-6 USD.

    Observed red against mutant x_estimate_cost__mutmut_8 (`break` at an event that is no object): assert 0.0 ==
    5.1e-05 ± 1.0e-12.
    Observed red against mutant x_estimate_cost__mutmut_29 (a delta that is no number is added): TypeError:
    unsupported operand type(s) for +=: 'int' and 'NoneType'.
    Observed red against mutant x_estimate_cost__mutmut_30 (a delta that is no number counts 1): assert 101 == 100
    (the USD rounds to the same 6 decimals).
    """
    events = ["not an object", thinking(None), thinking(100), assistant("m1", usage(10, 0, 0, 0), model=HAIKU)]
    est = estimate(events, HAIKU)
    assert est["usd"] == pytest.approx(51e-6, abs=1e-12)
    assert est["tokens"]["output_thinking_estimate"] == 100


def test_an_assistant_event_without_a_message_object_or_usage_object_is_skipped():
    """A transcript is untrusted: an assistant event whose message is no object, or whose usage is no object, is not
    priced and does not break the estimate. Only m1 (10 Opus input tokens) is priced: 40e-6 USD.

    Observed red against mutant x_estimate_cost__mutmut_41 (any message taken): AttributeError: 'str' object has no
    attribute 'get'.
    Observed red against mutant x_estimate_cost__mutmut_47 (any usage taken): AttributeError: 'str' object has no
    attribute 'get'.
    """
    events = [{"type": "assistant", "message": "not an object"}, assistant("m0", "n/a"),
              assistant("m1", usage(10, 0, 0, 0))]
    est = estimate(events, OPUS)
    assert est["usd"] == pytest.approx(40e-6, abs=1e-12) and est["tokens"]["messages"] == 1


def test_the_largest_streamed_output_count_of_a_message_wins_also_when_it_comes_first():
    """m1 streams 9 output tokens, then a smaller 3: the usage with 9 is kept (9 x 20 / 1e6 = 180e-6 USD).

    Observed red against mutants x_estimate_cost__mutmut_57, x_estimate_cost__mutmut_58 (no earlier usage seen),
    x_estimate_cost__mutmut_67 (`or 0` -> `and 0` on the earlier count), x_estimate_cost__mutmut_68,
    x_estimate_cost__mutmut_70, x_estimate_cost__mutmut_71 (another key read for the earlier count): assert 3 == 9.
    """
    est = estimate([assistant("m1", usage(0, 0, 0, 9)), assistant("m1", usage(0, 0, 0, 3))], OPUS)
    assert est["tokens"]["output_streamed"] == 9
    assert est["usd"] == pytest.approx(180e-6, abs=1e-12)


def test_a_first_streamed_count_of_zero_is_replaced_by_one():
    """m1 streams 0 output tokens, then 1: the usage with 1 is kept.

    Observed red against mutant x_estimate_cost__mutmut_72 (an earlier count of 0 read as 1): assert 0 == 1.
    """
    est = estimate([assistant("m1", usage(0, 0, 0, 0)), assistant("m1", usage(0, 0, 0, 1))], OPUS)
    assert est["tokens"]["output_streamed"] == 1


def test_each_message_is_priced_at_its_own_model_when_the_table_has_it():
    """1000 input tokens of a Haiku message (0.1 x 1000) and 1000 of a message of a model outside the table, priced at
    the folder's model Opus (4 x 1000): 4100e-6 USD.

    Observed red against mutants x_estimate_cost__mutmut_74 (always the folder's model), x_estimate_cost__mutmut_79,
    x_estimate_cost__mutmut_80, x_estimate_cost__mutmut_81 (another key read for the message's model): assert
    0.008 == 0.0041.
    Observed red against mutants x_estimate_cost__mutmut_75 (always the message's model) and
    x_estimate_cost__mutmut_82 (`not in`): the estimate is None (assert None is not None).
    """
    events = [assistant("m1", usage(1000, 0, 0, 0), model=HAIKU),
              assistant("m2", usage(1000, 0, 0, 0), model="gateway-model")]
    assert estimate(events, OPUS)["usd"] == pytest.approx(4100e-6, abs=1e-12)


def test_the_token_counts_of_the_estimate():
    """The `tokens` record sums one usage per message (m1: its larger streamed count), the thinking estimate and the
    visible characters; m3 has 0 output and 0 cache tokens.

    Observed red against mutants x_estimate_cost__mutmut_105 (streamed starts at 1), x_estimate_cost__mutmut_114
    (`=`), x_estimate_cost__mutmut_115 (`-=`), x_estimate_cost__mutmut_116 (`and 0`), x_estimate_cost__mutmut_117,
    x_estimate_cost__mutmut_118, x_estimate_cost__mutmut_119 (another key), x_estimate_cost__mutmut_120 (a count of 0
    read as 1): {'output_streamed': 15}, 0, -14, 0, 0, 0, 0, 15 != {'output_streamed': 14}.
    Observed red against mutants x_estimate_cost__mutmut_137 (`and 0`), x_estimate_cost__mutmut_138 (another key),
    x_estimate_cost__mutmut_139 (a count of 0 read as 1), x_estimate_cost__mutmut_140 to x_estimate_cost__mutmut_145
    (renamed keys), x_estimate_cost__mutmut_146, x_estimate_cost__mutmut_148, x_estimate_cost__mutmut_150,
    x_estimate_cost__mutmut_152 (a field None or left out): AssertionError: assert {...} == {...}, differing items
    (KeyError: 'output_streamed' in other tests for mutmut_150).
    """
    events = [thinking(100), thinking(50),
              assistant("m1", usage(4, 1000, 0, 3)),
              assistant("m1", usage(4, 1000, 0, 9), {"type": "text", "text": "x" * 40}),
              assistant("m2", usage(2, 200, 1000, 5), {"type": "tool_use", "name": "Bash", "input": {"c": "ls"}}),
              assistant("m3", usage(7, 0, 0, 0))]
    est = estimate(events, OPUS)
    assert est["tokens"] == {"input_tokens": 13, "cache_creation_input_tokens": 1200, "cache_read_input_tokens": 1000,
                             "output_streamed": 14, "output_thinking_estimate": 150,
                             "visible_chars": 40 + len(json.dumps({"c": "ls"})), "messages": 3}


def test_a_large_estimate_is_exact_to_the_micro_dollar():
    """100000 Opus thinking tokens: 20 x 100000 / 1e6 = 2.0 USD exactly, after rounding to 6 decimals.

    Observed red against mutant x_estimate_cost__mutmut_134 (divided by 1000001): assert 1.999998 == 2.0.
    """
    assert estimate([thinking(100000)], OPUS)["usd"] == 2.0


def test_the_estimate_names_its_table_and_its_basis():
    """The record a sidecar keeps names the table and how the output was counted.

    Observed red against mutants x_estimate_cost__mutmut_161, x_estimate_cost__mutmut_162 (the `table` key renamed):
    KeyError: 'table'.
    Observed red against mutants x_estimate_cost__mutmut_169, x_estimate_cost__mutmut_170 (the `basis` key renamed):
    KeyError: 'basis'.
    Observed red against mutants x_estimate_cost__mutmut_171, x_estimate_cost__mutmut_172 (the basis text changed):
    AssertionError: assert 'XXusage even...e chars / XX2' == 'usage events...ble chars / 2' (and the upper-case text
    for mutmut_172).
    """
    est = estimate([], OPUS)
    assert est["table"] == "claude-list-2026-11" and est["table_sha256"] == pricing.PRICE_TABLE_SHA256
    assert est["basis"] == ("usage events x pinned price table; output = streamed + thinking estimate + visible chars "
                            "/ 2")


# ------------------------------------------------------------------ read_events
def test_a_transcript_with_a_byte_that_is_no_utf8_is_still_read(tmp_path):
    """A transcript cut inside a multi-byte character holds a byte that is no UTF-8: it is replaced, not fatal.

    Observed red against mutants x_read_events__mutmut_4, x_read_events__mutmut_6 (strict decoding):
    UnicodeDecodeError: 'utf-8' codec can't decode byte 0xff in position 225: invalid start byte.
    Observed red against mutants x_read_events__mutmut_10, x_read_events__mutmut_11 (an unknown error handler):
    LookupError: unknown error handler name 'XXreplaceXX' (or 'REPLACE').
    """
    p = tmp_path / "t.jsonl"
    p.write_bytes(json.dumps(assistant("m1", usage(10, 0, 0, 0))).encode() + b"\n" + b'{"type": "x", "t": "\xff"}\n')
    assert [e["type"] for e in pricing.read_events(p)] == ["assistant", "x"]
    assert pricing.estimate_cost_of_transcript(p, OPUS)["usd"] == pytest.approx(40e-6, abs=1e-12)


def test_a_line_that_does_not_parse_in_the_middle_skips_only_itself(tmp_path):
    """Only the bad line is skipped; the events after it count.

    Observed red against mutant x_read_events__mutmut_15 (`break` at a bad line): AssertionError: assert ['a'] ==
    ['a', 'b'].
    """
    p = tmp_path / "t.jsonl"
    p.write_text('{"type": "a"}\nnot json\n{"type": "b"}\n', encoding="utf-8")
    assert [e["type"] for e in pricing.read_events(p)] == ["a", "b"]
