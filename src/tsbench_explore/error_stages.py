"""What kind of mistake is a run? The one rule every analysis of this package uses (`outcome`).

Unit: one run of the confirmatory set. The kind follows from the frozen per-parameter verdicts of scores.csv (Dq, B,
C), so nothing is rescored:

    right        `correct` is True
    none         no answer: no recorded result, an answer the format never accepted, or no answer object
    calculation  a parameter is `out_of_tolerance`, `misses_reference`, `too_wide` or `zero_width`
    judgment     the run answered, but a parameter is declined although the bands fix it (`false_abstention`), given
                 although they leave it open (`value_for_undetermined`), called out of scope (`out_of_scope_answer`) or
                 left empty (`missing`, `missing_abstention`), or the task is out of scope and the answer does not
                 say so (`not_judged`)

A series has one verdict per member; `mixed` stands for members that differ and is read member by member
(`verdicts_json`). A run with a calculation and a judgment error counts as a calculation error unless `both` says
otherwise; `other_rules` varies this and the two other choices.

`classify` gives all stages of a wrong run. A judgment error of the server condition whose stated reason says that the
tools do not cover the problem (regular expression `SCOPE`, case-insensitive) is its own stage there, `tool_scope`.
"""

from __future__ import annotations

import json
import re

__all__ = ["CALCULATION", "EMPTY", "JUDGMENT", "KINDS", "SCOPE", "STAGES", "answered", "classify", "outcome",
"verdicts"]

KINDS = ("right", "calculation", "judgment", "none")
STAGES = ("numerical", "interpretation", "tool_scope", "answer")
CALCULATION = frozenset({"out_of_tolerance", "misses_reference", "too_wide", "zero_width"})
EMPTY = frozenset({"missing", "missing_abstention"})
JUDGMENT = EMPTY | {"false_abstention", "value_for_undetermined", "out_of_scope_answer", "not_judged"}
FINE = frozenset({"within", "correct_abstention", "not_required", ""})
SCOPE = re.compile(
    r"(not supported|tools? (do|does) not|tools? (only )?(cover|support)|supported only"
    r"|outside the tool|not covered by the tool|available (analysis )?tools)",
    re.I,
)


def _answer(row: dict) -> dict | None:
    """The parsed answer object of a run, or None when there is none."""
    try:
        answer = json.loads(row["answer_json"])
    except (json.JSONDecodeError, TypeError):
        return None
    return answer if isinstance(answer, dict) else None


def answered(row: dict) -> bool:
    """The run ended with an answer that the format accepted."""
    return row["unparseable"] != "True" and _answer(row) is not None


def reason(answer_json: str) -> str:
    """The reasons an answer states, as one text; empty without an answer object."""
    answer = _answer({"answer_json": answer_json}) or {}
    return " ".join([str(answer.get("reason") or ""), *(str(v) for v in (answer.get("reasons") or {}).values())])


def verdicts(row: dict) -> set[str]:
    """The verdicts on Dq, B and C; `mixed` is replaced by the verdicts of the members of the series.

    Raises:
        ValueError: A verdict that this module does not know.
    """
    found = set()
    for p in ("dq", "b", "c"):
        v = row[f"verdict_{p}"]
        if v == "mixed":
            found |= {m[q] for m in json.loads(row["verdicts_json"]).values() for q in m if q.lower() == p}
        else:
            found.add(v)
    if unknown := found - CALCULATION - JUDGMENT - FINE - {"no_answer"}:
        raise ValueError(f"unknown verdicts: {', '.join(sorted(unknown))}")
    return found


def classify(row: dict) -> list[str]:
    """All stages of a wrong run in the order of `STAGES`; `["answer"]` when it gave no answer.

    Raises:
        ValueError: The run answered and no verdict says what is wrong.
    """
    if not answered(row):
        return ["answer"]
    found, out = verdicts(row), []
    if found & CALCULATION:
        out.append("numerical")
    if found & JUDGMENT:
        scope = row["condition"] == "C" and SCOPE.search(reason(row["answer_json"]))
        out.append("tool_scope" if scope else "interpretation")
    if not out:
        raise ValueError(f"no verdict explains why the run is wrong: {sorted(found)}")
    return out


def outcome(row: dict, both: str = "calculation", scope: str = "judgment", empty: str = "judgment") -> str:
    """The kind of a run, one of `KINDS` under the defaults.

    Args:
        row (dict): a row of scores.csv, or the verdicts of a rejected submission in the same columns.
        both (str): kind of a run with a calculation and a judgment error: "calculation", "judgment" or "own group",
            which gives "both".
        scope (str): "own group" gives "tool scope" for a judgment that the tools do not cover the problem.
        empty (str): "no answer" gives "none" for an answer that leaves a parameter empty.

    Returns:
        str: "right", "calculation", "judgment" or "none", or one of the two groups above.
    """
    if row["correct"] == "True":
        return "right"
    if empty == "no answer" and verdicts(row) & EMPTY:
        return "none"
    stages = classify(row)
    if stages == ["answer"]:
        return "none"
    if len(stages) == 2:
        return {"calculation": "calculation", "judgment": "judgment", "own group": "both"}[both]
    if stages == ["numerical"]:
        return "calculation"
    return "tool scope" if stages == ["tool_scope"] and scope == "own group" else "judgment"
