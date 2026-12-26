"""What the six analyses of links across the data share: comparing two answers, the steps of a run, tests over tasks.

The links were searched after the study: 58 relations were tested, so a single one would need p < 0.05 / 58. None has a
true replication, because all tasks were read side by side. `NOTE` says so in the record of every analysis.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime
from fractions import Fraction
from math import comb

from tsbench.score.extract import STRUCTURED_TOOL, Transcript
from tsbench_explore.effect_sizes import exact_p
from tsbench_explore.fits import FitCall, fit_calls

__all__ = ["FEW_PAIRS", "NOTE", "THRESHOLD", "Call", "cell_test", "cells", "differ", "share_interval",
           "sign_test", "steps", "tested", "tool_seconds", "values"]

N_TESTED = 58
THRESHOLD = 0.05 / N_TESTED
NOTE = (f"{N_TESTED} links across the data were tested after the study; the threshold for one of them is 0.05 / "
        f"{N_TESTED} = {THRESHOLD:.5f}. None has a true replication, because both halves of the tasks were read side "
        "by side.")
DEFAULT_TOLERANCE = 0.05  # where the key gives none for a parameter
FEW_PAIRS = 30
Values = dict[tuple[str, str], float | None]


def tested(row: dict) -> bool:
    """The run is on one of the 44 tasks that the preregistered plan tests."""
    return row["class"] != "K5_undetermined"


def values(row: dict, task: dict) -> Values | None:
    """What an answer states for every parameter the task asks for.

    Args:
        row (dict): the run with `answer_json`.
        task (dict): the task record.

    Returns:
        Values | None: (member of a series or "", parameter) -> size of the value, the middle of an interval, or None
        where the answer gives no number; None when the run has no answer object.
    """
    try:
        answer = json.loads(row["answer_json"])
    except (json.JSONDecodeError, TypeError):
        return None
    if not isinstance(answer, dict):
        return None
    out: Values = {}
    for member in answer.get("members") or [answer]:
        name = str(member.get("id", "")).lower().replace(" ", "")
        for p in task["required"]:
            v = member.get(p)
            v = (v["low"] + v["high"]) / 2 if isinstance(v, dict) else v
            out[name, p] = abs(v) if isinstance(v, int | float) and not isinstance(v, bool) else None
    return out


def differ(a: Values | None, b: Values | None, task: dict, tolerance: float | None = None) -> bool:
    """Two answers differ: one states a parameter that the other does not, or two values are too far apart.

    Args:
        a (Values | None): `values` of one run.
        b (Values | None): `values` of the other; an answer that cannot be read differs from every answer.
        task (dict): the task record; its tolerance per parameter is used, or 5 % where it has none.
        tolerance (float | None): one relative tolerance for all parameters instead.

    Returns:
        bool: whether the answers differ. The reference values play no part.
    """
    if a is None or b is None or set(a) != set(b):
        return True
    for (member, p), x in a.items():
        y = b[member, p]
        near = tolerance or (task["tolerance"] or {}).get(p) or DEFAULT_TOLERANCE
        if x is None or y is None:
            if x is not y:
                return True
        elif abs(x - y) > near * max(x, y):
            return True
    return False


@dataclass(frozen=True)
class Call:
    """One call to a tool of the server."""

    tool: str
    input: dict
    fit: FitCall | None  # for ts_fit_spectrum

    @property
    def named(self) -> bool:
        """The call gives a level name such as 4_T_1 for every band."""
        peaks, names = (self.input.get(k) for k in ("observed_peaks_cm1", "band_labels"))
        peaks, names = (x if isinstance(x, list) else [] for x in (peaks, names))
        return bool(peaks) and sum(bool(n) and "_" in str(n) for n in names) >= len(peaks)


def steps(tr: Transcript) -> list[list[Call]]:
    """The calls of a run without the answer tool, grouped by the message that sent them.

    Calls of one message are sent together, so their order means nothing.
    """
    fits = {f.call_id: f for f in fit_calls(tr)}
    known = {u["id"]: u for u in tr.tool_uses if u["name"] != STRUCTURED_TOOL}
    out: list[list[Call]] = []
    current = None
    for event in tr.events:
        if event.get("type") != "assistant":
            continue
        message = event.get("message") or {}
        content = message.get("content")
        for block in content if isinstance(content, list) else []:
            use = known.pop(block.get("id"), None) if block.get("type") == "tool_use" else None
            if use is None:
                continue
            if message.get("id") != current or not out:
                out.append([])
                current = message.get("id")
            out[-1].append(Call(use["name"].split("__")[-1], use["input"] or {}, fits.get(use["id"])))
    return out


def _seconds(event: dict) -> float | None:
    at = event.get("timestamp")
    return datetime.fromisoformat(at).timestamp() if at else None


def tool_seconds(tr: Transcript) -> float:
    """Seconds in which at least one tool call was open, from the call to its result, without the answer tool."""
    opened: dict[str, float] = {}
    spans = []
    for event in tr.events:
        if event.get("type") not in ("assistant", "user"):
            continue
        content, at = (event.get("message") or {}).get("content"), _seconds(event)
        for block in content if isinstance(content, list) else []:
            if at is None:
                continue
            if block.get("type") == "tool_use" and block.get("name") != STRUCTURED_TOOL:
                opened.setdefault(block["id"], at)
            elif block.get("type") == "tool_result" and block.get("tool_use_id") in opened:
                spans.append((opened[block["tool_use_id"]], at))
    total, end = 0.0, float("-inf")
    for start, stop in sorted(spans):
        total += max(0.0, stop - max(start, end))
        end = max(end, stop)
    return total


def cells(runs: list[dict]) -> list[dict]:
    """Share right of runs that did something minus that of the others, for each model and task with both.

    Args:
        runs (list[dict]): runs with `model`, `task_id`, `right` and `did`.

    Returns:
        list[dict]: `model`, `task_id`, `n_runs` and `difference`, an exact share.
    """
    groups: dict[tuple, dict[bool, list[bool]]] = {}
    for r in runs:
        groups.setdefault((r["model"], r["task_id"]), {True: [], False: []})[r["did"]].append(r["right"])
    return [{"model": m, "task_id": t, "n_runs": len(g[True]) + len(g[False]),
             "difference": Fraction(sum(g[True]), len(g[True])) - Fraction(sum(g[False]), len(g[False]))}
            for (m, t), g in sorted(groups.items()) if g[True] and g[False]]


def cell_test(found: list[dict]) -> dict:
    """Counts of `cells` and the exact sign-flip p over tasks; the cells of one task flip together.

    Returns:
        dict: `n_cells`, `n_better`, `n_worse` and `p`.
    """
    by_task: dict[str, Fraction] = {}
    for c in found:
        by_task[c["task_id"]] = by_task.get(c["task_id"], Fraction(0)) + c["difference"]
    return {"n_cells": len(found), "n_better": sum(c["difference"] > 0 for c in found),
            "n_worse": sum(c["difference"] < 0 for c in found), "p": exact_p(list(by_task.values()))}


def sign_test(k: int, n: int) -> float:
    """Two-sided exact p of k successes in n fair tries."""
    tail = sum(comb(n, i) for i in range(min(k, n - k) + 1)) / 2**n
    return min(1.0, 2 * tail)


def share_interval(groups: tuple[dict[str, list[bool]], dict[str, list[bool]]], tasks: list[str],
                   n_draws: int = 2000) -> tuple[float, float] | None:
    """95 % bootstrap interval of the difference of two shares, drawing tasks with their runs.

    Args:
        groups (tuple[dict[str, list[bool]], dict[str, list[bool]]]): for each of the two groups the outcomes per task.
        tasks (list[str]): all tasks that can be drawn; one may be missing in a group.
        n_draws (int): number of draws, with a fixed seed.

    Returns:
        tuple[float, float] | None: the limits of first minus second, None when a group is empty.
    """
    import numpy as np

    if not all(groups):
        return None
    right, size = (np.array([[f(g.get(t, [])) for t in tasks] for g in groups], float) for f in (sum, len))
    rng = np.random.default_rng(1)
    weight = np.array([np.bincount(rng.integers(0, len(tasks), len(tasks)), minlength=len(tasks))
                       for _ in range(n_draws)]).T
    n = size @ weight
    keep = (n > 0).all(axis=0)
    a, b = (right @ weight)[:, keep] / n[:, keep]
    low, high = np.percentile(a - b, [2.5, 97.5])
    return float(low), float(high)
