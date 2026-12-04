"""Paired tests and intervals of the MCP benchmark.

Unit of analysis: the task. Each (model, condition, task) has k repeated runs. Per task:
  rate     = share of correct runs (k runs)           -> exact Wilcoxon signed-rank (Pratt), paired by task
  majority = rate > 0.5                               -> exact McNemar, paired by task
Multiple comparisons: Holm over the family of primary tests (see hypotheses.py).

The Study 2 primary analysis (families.py, docs/methods.md section 1.2) tests a mean per-task difference with the
paired sign-flip permutation test `sign_flip_p` and reports it with the BCa task-bootstrap interval `bca_interval`.
"""
from __future__ import annotations

from math import comb

import numpy as np
from scipy import stats


def mcnemar_exact(b: int, c: int) -> float:
    """Two-sided exact McNemar p-value from the discordant counts b (A right, B wrong)
    and c (A wrong, B right)."""
    n = b + c
    if n == 0:
        return 1.0
    k = min(b, c)
    tail = sum(comb(n, i) for i in range(k + 1)) / 2**n
    return min(1.0, 2 * tail)


def paired_majority(rates_a: np.ndarray, rates_b: np.ndarray) -> tuple[int, int, float]:
    ma, mb = rates_a > 0.5, rates_b > 0.5
    b = int(np.sum(ma & ~mb))
    c = int(np.sum(~ma & mb))
    return b, c, mcnemar_exact(b, c)


GRID = 9  # differences of per-task rates are rounded to this many decimals before any zero test or ranking


def wilcoxon_exact(d) -> float:
    """Two-sided exact Wilcoxon signed-rank p of the differences `d`, Pratt zero handling, for every n.

    The absolute differences, zeros included, get midranks (Pratt); the statistic is the rank sum T+ of the positive
    differences. Under the null hypothesis each nonzero difference is positive or negative with probability 1/2 given
    the absolute values, so the null distribution of T+ is that of a sum of independent terms 0 or r_i over the
    nonzero differences. It is computed exactly by convolution (midranks are multiples of 1/2, so twice the ranks are
    integers). p = min(1, 2 * min(P(T+ <= t), P(T+ >= t))); 1.0 if there is no nonzero difference.

    scipy's `wilcoxon` is not used: with zeros or ties its method "auto" switches to the normal approximation for
    n > 13 (scipy 1.18.1), and its method "exact" ignores the zeros' ranks (0.963 instead of 0.0625 for 12 zeros and
    five +1/3). Differences are rounded to a fixed grid first: rates are counts / k, and equal differences (k = 3, 5,
    ...) can differ in the last bit, which would decide the zeros and ties by rounding noise."""
    d = np.round(np.asarray(d, dtype=float).ravel(), GRID)
    if d.size == 0 or np.all(d == 0):
        return 1.0
    twice = np.rint(2 * stats.rankdata(np.abs(d))).astype(np.int64)
    r = twice[d != 0]
    t = int(twice[d > 0].sum())
    dist = np.zeros(int(r.sum()) + 1)
    dist[0] = 1.0
    for ri in r:  # each term is 0 or ri (>= 2) with probability 1/2
        dist[ri:] = 0.5 * dist[ri:] + 0.5 * dist[:-ri]
        dist[:ri] *= 0.5
    lower, upper = float(dist[: t + 1].sum()), float(dist[t:].sum())
    return min(1.0, 2 * min(lower, upper))


def paired_rates(rates_a: np.ndarray, rates_b: np.ndarray) -> float:
    """Exact two-sided Wilcoxon signed-rank p (Pratt) of the per-task differences rates_b - rates_a."""
    return wilcoxon_exact(np.asarray(rates_b, dtype=float) - np.asarray(rates_a, dtype=float))


SEED = 20261201     # the preregistered seed of the sign-flip test and of the bootstrap
N_SIGN = 100_000    # random sign vectors of the sign-flip test
N_BOOT = 10_000     # bootstrap resamples of the BCa interval


def sign_flip_p(d, n_sign: int = N_SIGN, seed: int = SEED) -> float:
    """Two-sided paired sign-flip permutation p of the mean of the per-task differences `d`.

    The differences are rounded to the grid (`GRID`) in the order given (the caller sorts the tasks by id). The sign
    vectors are `numpy.random.default_rng(seed).integers(0, 2, size=(n_sign, n))` (default dtype, one call), 1 meaning
    +1 and 0 meaning -1, one row per draw; a draw counts when |sum(s * d)| >= |sum(d)| (to within 1e-9).
    p = (1 + count) / (1 + n_sign), so p is never 0. 1.0 without a task or when every difference is zero."""
    d = np.round(np.asarray(d, dtype=float).ravel(), GRID)
    if d.size == 0 or np.all(d == 0):
        return 1.0
    # One call with numpy's default integer dtype: exactly the documented stream (a dtype= argument draws a different
    # one). The draw is one int64 matrix (about 35 MB at 100 000 x 44); the sums are taken in row blocks of it.
    bits = np.random.default_rng(seed).integers(0, 2, size=(n_sign, d.size))
    obs = abs(d.sum()) - 1e-9
    count = 0
    for start in range(0, n_sign, 20_000):
        signs = bits[start:start + 20_000] * 2 - 1
        count += int(np.sum(np.abs(signs @ d) >= obs))
    return (1 + count) / (1 + n_sign)


def bca_interval(d, n_boot: int = N_BOOT, alpha: float = 0.05, seed: int = SEED) -> dict:
    """The BCa bootstrap interval of the mean of the per-task differences `d`, resampling tasks.

    Resamples: `numpy.random.default_rng(seed).integers(0, n, size=(n_boot, n))`, one row of task indices per resample.
    Bias correction z0 = Phi^-1((#{mean* < mean} + #{mean* == mean} / 2) / n_boot), "<" and "==" to within 1e-12;
    acceleration from the jackknife of the mean, a = sum((m - m_i)^3) / (6 * sum((m - m_i)^2)^1.5) (0 if every
    jackknife mean is equal). The bounds are the quantiles Phi(z0 + (z0 + z) / (1 - a (z0 + z))) of the resampled
    means for z = Phi^-1(alpha / 2) and Phi^-1(1 - alpha / 2), by `numpy.quantile` with its default linear
    interpolation. Returns {low, high, method}: method "BCa"; "degenerate: every task has the same difference" with
    low = high = that difference (no resample can differ; the interval says so rather than pretending a width);
    "percentile" if z0 is infinite (the estimate lies outside every resample); "no task"."""
    d = np.round(np.asarray(d, dtype=float).ravel(), GRID)
    n = d.size
    if n == 0:
        return {"low": None, "high": None, "method": "no task"}
    m = float(d.mean())
    if np.all(d == d[0]):
        return {"low": m, "high": m, "method": "degenerate: every task has the same difference"}
    rng = np.random.default_rng(seed)
    boots = d[rng.integers(0, n, size=(n_boot, n))].mean(axis=1)
    below = np.sum(boots < m - 1e-12) + 0.5 * np.sum(np.abs(boots - m) <= 1e-12)
    prop = below / n_boot
    lo_q, hi_q = alpha / 2, 1 - alpha / 2
    if 0 < prop < 1:
        z0 = stats.norm.ppf(prop)
        jack = (d.sum() - d) / (n - 1)
        dev = jack.mean() - jack
        den = 6 * float(np.sum(dev**2)) ** 1.5
        a = float(np.sum(dev**3)) / den if den > 0 else 0.0
        qs = []
        for q in (lo_q, hi_q):
            z = stats.norm.ppf(q)
            qs.append(float(stats.norm.cdf(z0 + (z0 + z) / (1 - a * (z0 + z)))))
        lo_q, hi_q, method = qs[0], qs[1], "BCa"
    else:
        method = "percentile"
    return {"low": float(np.quantile(boots, lo_q)), "high": float(np.quantile(boots, hi_q)), "method": method}


def holm(pvalues: list[float]) -> list[float]:
    m = len(pvalues)
    order = np.argsort(pvalues)
    adj = np.empty(m)
    running = 0.0
    for rank, i in enumerate(order):
        running = max(running, (m - rank) * pvalues[i])
        adj[i] = min(1.0, running)
    return adj.tolist()


def bootstrap_ci(rates_a, rates_b, n_boot=5000, alpha=0.05, seed=0):
    """Percentile CI of the mean paired difference in per-task success rate."""
    rng = np.random.default_rng(seed)
    d = np.asarray(rates_b) - np.asarray(rates_a)
    idx = rng.integers(0, len(d), size=(n_boot, len(d)))
    means = d[idx].mean(axis=1)
    return float(np.quantile(means, alpha / 2)), float(np.quantile(means, 1 - alpha / 2))
