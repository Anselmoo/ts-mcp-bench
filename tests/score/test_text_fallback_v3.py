"""The text fallback of a v3 answer (`extract.answer_v3_from_text`), used when a run has no `structured_output`: only
the final answer counts. The last non-empty line (after a trailing code fence is stripped) is read, or a final fenced
block that holds exactly one JSON object; anything else is unparseable. `extract.count_json_lines` counts the lines
of the text that parse as a JSON object (`n_json_lines` in scores.csv)."""
from __future__ import annotations

import json

from tsbench.score import extract

RIGHT = {"Dq": 1740.0, "B": 728.6, "C": None, "out_of_scope": False, "reason": "fit"}
WRONG = {"Dq": 2100.0, "B": 600.0, "C": None, "out_of_scope": False, "reason": "draft"}


def line(obj) -> str:
    return json.dumps(obj)


def test_a_final_line_that_is_no_valid_answer_is_unparseable_even_after_a_valid_draft():
    """A wrong draft line, then a final line with Dq "1750 cm-1": the final line is not a valid answer, so the answer
    is unparseable; the draft is not scored.

    Red before the fix: assert {'Dq': 2100.0, 'B': 600.0, 'C': None, 'out_of_scope': False, ...} is None.
    """
    text = "\n".join([line(WRONG), "Correction:", line({**RIGHT, "Dq": "1750 cm-1"})])
    assert extract.answer_v3_from_text(text, "fit_v3") is None


def test_a_json_draft_followed_by_prose_is_unparseable():
    """A right JSON line followed by a prose correction: the final line is prose, so the answer is unparseable.

    Red before the fix: assert {'Dq': 1740.0, 'B': 728.6, 'C': None, 'out_of_scope': False, ...} is None.
    """
    text = line(RIGHT) + "\nOn reflection Dq is closer to 1900 cm-1."
    assert extract.answer_v3_from_text(text, "fit_v3") is None


def test_the_last_line_is_read_inside_a_trailing_fence():
    """```json / the answer line / ```: the fence is stripped and the last line read."""
    text = "Reasoning.\n```json\n" + line(RIGHT) + "\n```\n"
    assert extract.answer_v3_from_text(text, "fit_v3")["Dq"] == 1740.0


def test_a_final_fenced_block_with_one_pretty_printed_object_is_read():
    """A final fenced block that holds one JSON object over several lines is the answer.

    Red before the fix: assert None is not None.
    """
    text = "Reasoning.\n```json\n" + json.dumps(RIGHT, indent=2) + "\n```"
    got = extract.answer_v3_from_text(text, "fit_v3")
    assert got is not None
    assert got["Dq"] == 1740.0


def test_a_pretty_printed_object_outside_a_fence_is_unparseable():
    """Several lines of JSON without a fence: the last line is "}", no answer."""
    assert extract.answer_v3_from_text(json.dumps(RIGHT, indent=2), "fit_v3") is None


def test_a_fenced_block_with_two_objects_is_unparseable_unless_its_last_line_is_one():
    """Two pretty-printed objects in the final block are no single object, and the last line is "}": unparseable."""
    text = "```\n" + json.dumps(WRONG, indent=2) + "\n" + json.dumps(RIGHT, indent=2) + "\n```"
    assert extract.answer_v3_from_text(text, "fit_v3") is None


def test_json_after_a_label_on_the_same_line_is_unparseable():
    """"Final answer: {...}" is not a JSON line."""
    assert extract.answer_v3_from_text("Final answer: " + line(RIGHT), "fit_v3") is None


def test_count_json_lines():
    """Two lines parse as JSON objects (a list and a number do not count).

    Red before the fix: AttributeError: module 'tsbench.score.extract' has no attribute 'count_json_lines'.
    """
    text = "\n".join([line(WRONG), "[1, 2]", "42", "prose", "```json", line(RIGHT), "```"])
    assert extract.count_json_lines(text) == 2
    assert extract.count_json_lines(None) == 0


def test_scores_csv_has_n_json_lines(tmp_path):
    """The row of a run with a result event counts the JSON lines of its result text; without one it is empty.

    Red before the fix: KeyError: 'n_json_lines'.
    """
    from tsbench.score import score as score_mod

    task = {"id": "T-fit", "class": "K1_anchor", "answer_schema": "fit_v3", "split": "pilot", "prompt": "x",
            "d_count": 3, "bands_cm1": [17400.0, 24600.0], "tolerance_reason": "fixture", "oracle_sha256": "0" * 64,
            "band_source": "fixture", "expect_out_of_scope": False, "geometry": "Oh", "required": ["Dq", "B"],
            "undetermined": [], "reference": {"Dq": 1740.0, "B": 728.6, "C": None},
            "tolerance": {"Dq": 0.02, "B": 0.05, "C": None}}
    path = tmp_path / "m" / "A" / "medium" / "T-fit-k1.jsonl"
    path.parent.mkdir(parents=True)
    result = {"type": "result", "subtype": "success", "is_error": False, "total_cost_usd": 0.0,
              "result": line(WRONG) + "\n" + line(RIGHT)}
    path.write_text(json.dumps(result) + "\n", encoding="utf-8")
    row, answer = score_mod.score_row(task, extract.read_transcript(path), path)
    assert row["n_json_lines"] == 2 and answer["Dq"] == 1740.0 and row["answer_source"] == "text_json"
    path.write_text("", encoding="utf-8")
    row, _ = score_mod.score_row(task, extract.read_transcript(path), path)
    assert row["n_json_lines"] is None
