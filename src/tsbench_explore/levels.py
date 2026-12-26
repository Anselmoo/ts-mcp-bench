"""The simulation step of the diagram figures: ligand-field levels from Dq, B and C, and their match to bands.

Every number comes from `tanabesugano` (the version is recorded in provenance.json). Nothing here reads run data.
"""
from __future__ import annotations

import re

import numpy as np

__all__ = ["RULE", "levels", "match", "require_octahedral", "spread", "symbol"]

# What the reference of the task set assumes too: a band reaches levels whose multiplicity differs by at most 2.
RULE = 2


def levels(d: int, dq: float, b: float, c: float) -> tuple[str, list[tuple[float, str]]]:
    """(ground term, [(energy above it, "4_T_1#0"), ...] by energy) in cm-1; "#0" counts terms of the same spin and "
    "symmetry upwards."""
    from tsbench_explore.simulate import compute_point

    terms = {str(k): sorted(v) for k, v in compute_point(d, dq, b, c).items()}
    zero, ground = min((v[0], k) for k, v in terms.items())
    found = sorted((float(e - zero), f"{k}#{i}") for k, v in terms.items() for i, e in enumerate(v))
    return ground, found


def match(bands: list[float], allowed: list[bool | None], ground: str, found: list[tuple[float, str]]) -> list[int]:
    """Index of the level each band is assigned to: distinct levels, least squares, spin as the task states it."""
    from scipy.optimize import linear_sum_assignment

    m = int(ground[0])
    cost = np.full((len(bands), len(found)), 1e12)
    for i, (band, same) in enumerate(zip(bands, allowed, strict=True)):
        for j, (e, term) in enumerate(found):
            k = int(term[0])
            if e > 1 and abs(k - m) <= RULE and (same is None or same == (k == m)):
                cost[i, j] = (band - e) ** 2
    return [int(j) for j in linear_sum_assignment(cost)[1]]


def require_octahedral(tasks: dict[str, dict], *ids: str) -> None:
    """Stop unless every named task is an octahedral complex, whose terms a figure may then write with the index g.

    A figure reads the delivered tables only, and most of them hold no geometry. So `run` asks the task record here,
    and `figure` calls `symbol` with `gerade=True`.

    Args:
        tasks (dict[str, dict]): the task records by id.
        *ids (str): the tasks whose terms the figure shows.

    Raises:
        ValueError: a task has another geometry, or none.
    """
    for i in ids:
        if tasks[i]["geometry"] != "Oh":
            raise ValueError(f"{i}: not octahedral ({tasks[i]['geometry']}), but the figure writes its terms with a g")


def symbol(term: str, gerade: bool = False) -> str:
    """A term such as "4_T_1#1" as mathtext, with its place among the terms of the same spin and symmetry.

    The first one, "#0", and a term without a count get no number; "#1" ends in (2), as in the tables of the paper.

    Args:
        term (str): the term as `levels` names it.
        gerade (bool): add the index g. It belongs to a complex with a center of inversion (octahedral), not to a
            tetrahedral one.

    Returns:
        str: mathtext, for example "$^4\\mathrm{T}_{1\\mathrm{g}}$(2)".
    """
    a = re.match(r"(\d)_([AET])_?(\d?)(?:#(\d+))?", term)
    place = f"({int(a[4]) + 1})" if a[4] and int(a[4]) else ""
    index = a[3] + (r"\mathrm{g}" if gerade else "")
    return rf"$^{a[1]}\mathrm{{{a[2]}}}" + (f"_{{{index}}}$" if index else "$") + place


def spread(y: list[float], gap: float) -> list[float]:
    """Label heights: `y` (ascending) pushed apart until neighbors are `gap` apart. Layout only."""
    y = list(y)
    for _ in range(400):
        for a in range(len(y) - 1):
            if (d := y[a + 1] - y[a]) < gap:
                y[a] -= (gap - d) / 2
                y[a + 1] += (gap - d) / 2
    return y
