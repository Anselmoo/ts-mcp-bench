"""An oracle for the exact Wilcoxon signed-rank p: full enumeration of the sign vectors (shares no code with
tsbench.stats.analysis)."""

from __future__ import annotations

import itertools

import numpy as np
from scipy import stats


def brute_force(d) -> float:
    """Two-sided p by enumerating every sign vector of the nonzero differences (Pratt ranks, midranks): an oracle
    that shares no code with the dynamic programme under test."""
    d = np.round(np.asarray(d, dtype=float), 9)
    ranks = stats.rankdata(np.abs(d))
    nz = d != 0
    r = ranks[nz]
    t = ranks[d > 0].sum()
    sums = [sum(ri for ri, s in zip(r, signs, strict=True) if s) for signs in itertools.product((0, 1), repeat=r.size)]
    lo = np.mean([s <= t + 1e-9 for s in sums])
    hi = np.mean([s >= t - 1e-9 for s in sums])
    return min(1.0, 2 * min(lo, hi))
