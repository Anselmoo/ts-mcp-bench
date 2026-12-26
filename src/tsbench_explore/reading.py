"""From an answer back to the spectrum: the levels at its Dq, B and C, and the best way to read the bands with them.

A tetrahedral complex enters the simulation with a negative Dq. A band may reach levels whose multiplicity differs by at
most 2. What the prompt says about a band (a level name, spin-allowed, spin-forbidden) limits the levels it may take.
"""

from __future__ import annotations

import math

import numpy as np

from tsbench_explore.levels import RULE, levels

__all__ = ["FOREIGN", "Reading", "best_reading", "number", "signed", "spin_words", "within"]

FOREIGN = "does not belong"  # the prompt of the tasks with a band of something else
WORDS = {"allowed": True, "lowest_allowed": True, "forbidden": False, "lowest_forbidden": False, "any": None}
Reading = tuple[float, list[tuple[float, float, str]]]  # misfit, [(band, level energy, level name)]


def number(row: dict, p: str) -> float | None:
    """The stated value of a parameter, or None. The sign of Dq is a convention and dropped."""
    return abs(float(v)) if (v := row[p.lower()]) not in ("", None) else None


def signed(task: dict, dq: float) -> float:
    return -abs(dq) if task["geometry"] == "Td" else abs(dq)


def spin_words(task: dict) -> dict[float, bool] | None:
    """Band -> spin-allowed or not, when the prompt says only this and names at least one spin-forbidden band."""
    said = [WORDS.get(x) for x in task["band_labels"] or []]
    if None in said or False not in said:
        return None
    return dict(zip(task["bands_cm1"], said, strict=True))


def _fits(label: str, ground: str, level: str) -> bool:
    m, k = int(ground[0]), int(level[0])
    if abs(k - m) > RULE:
        return False
    same = WORDS.get(label, label)
    return level == same if isinstance(same, str) else same is None or same == (k == m)


def best_reading(task: dict, dq: float, b: float, c: float) -> Reading | None:
    """The reading with the smallest root mean square distance, over all the prompt allows; None when there is none."""
    from scipy.optimize import linear_sum_assignment

    ground, found = levels(task["d_count"], signed(task, dq), b, c)
    found = [x for x in found if x[0] > 1]
    bands, labels = list(task["bands_cm1"]), list(task["band_labels"])
    skip = range(len(bands)) if FOREIGN in task["prompt"] else (None,)
    best = None
    for out in skip:
        use = [(x, n) for k, (x, n) in enumerate(zip(bands, labels, strict=True)) if k != out]
        cost = np.array([[(x - e) ** 2 if _fits(n, ground, level) else 1e12 for e, level in found] for x, n in use])
        i, j = linear_sum_assignment(cost)
        if len(i) < len(use) or cost[i, j].max() >= 1e12:
            continue
        misfit = math.sqrt(cost[i, j].mean())
        if best is None or misfit < best[0]:
            best = (misfit, [(x, *found[k]) for (x, _n), k in zip(use, j, strict=True)])
    return best


def within(task: dict, values: dict[str, float]) -> bool:
    """Every parameter the task requires has the reference value within its tolerance."""
    ref, tol = task["reference"], task["tolerance"]
    return all(values.get(p) and abs(abs(values[p]) / abs(ref[p]) - 1) <= tol[p] for p in task["required"])
