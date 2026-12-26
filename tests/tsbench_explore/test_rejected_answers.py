"""Rejected submissions are read as the scorer reads text, and only the last one counts."""
from __future__ import annotations

import json
import pathlib
from types import SimpleNamespace

import pytest

import tsbench
from tsbench_explore import rejected_answers

TASKS = pathlib.Path(tsbench.__file__).parent / "data" / "tasks" / "v3" / "tasks.jsonl"
TASK = next(t for t in map(json.loads, TASKS.read_text(encoding="utf-8").splitlines())
            if t["id"] == "S2-C-K6_uncertainty_series-01")                      # reference: Dq 2151, B 617


@pytest.mark.parametrize(("value", "expected"), [
    ('"undetermined"', "undetermined"), ("None", None), ("", None), (12, 12), ({"low": " 7 ", "high": "8"},
                                                                               {"low": "7", "high": "8"}),
])
def test_repair(value, expected):
    assert rejected_answers._repair(value) == expected


def judge(*inputs):
    uses = [{"name": rejected_answers.TOOL, "input": i} for i in inputs]
    study = SimpleNamespace(transcript=lambda row: SimpleNamespace(tool_uses=uses))
    return rejected_answers.rejected(study, {}, TASK)


def submission(dq):
    return {"Dq": dq, "B": {"low": "497", "high": "737"}, "C": "None", "out_of_scope": False, "reason": ""}


def test_numbers_as_text_are_judged_by_value():
    good, bad = submission({"low": "2092", "high": "2210"}), submission({"low": "1500", "high": "1600"})
    assert judge(bad, good)["score"]["correct"] is True
    assert judge(good, bad)["score"]["correct"] is False
    assert judge(good)["text_in"] == "Dq B C"
    assert judge() is None
