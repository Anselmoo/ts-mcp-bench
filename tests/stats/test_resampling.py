"""The two resampling primitives of the Study 2 primary analysis: the paired sign-flip permutation test of a mean
per-task difference, and the BCa task-bootstrap interval of that mean.

Red before the fix: AttributeError: module 'tsbench.stats.analysis' has no attribute 'sign_flip_p' (and
'bca_interval') and no attribute 'SEED'; the only interval of a mean difference was the percentile bootstrap.
"""
from __future__ import annotations

import itertools

import numpy as np
import pytest
from scipy import stats

from tsbench.stats import analysis


def exact_sign_flip(d) -> float:
    """Full enumeration of the 2**n sign vectors: an oracle sharing no code with the Monte Carlo test."""
    d = np.asarray(d, dtype=float)
    obs = abs(d.sum())
    sums = [abs(np.dot(s, d)) for s in itertools.product((-1, 1), repeat=d.size)]
    return float(np.mean([s >= obs - 1e-9 for s in sums]))


def test_the_seed_and_the_count_are_the_preregistered_ones():
    assert analysis.SEED == 20261201
    assert analysis.N_SIGN == 100_000 and analysis.N_BOOT == 10_000


@pytest.mark.parametrize("d", [[1 / 3] * 6, [1 / 3, 2 / 3, -1 / 3, 0, 1, 1 / 3, 0, 2 / 9, -1 / 9, 4 / 9],
                               [0.1, -0.2, 0.3, 0.05, -0.05, 0.0, 0.4, 0.2]])
def test_the_monte_carlo_p_agrees_with_full_enumeration(d):
    exact = exact_sign_flip(d)
    p = analysis.sign_flip_p(d)
    se = np.sqrt(exact * (1 - exact) / analysis.N_SIGN)
    assert abs(p - exact) <= 4 * se + 2 / analysis.N_SIGN


def test_p_is_one_plus_count_over_one_plus_draws_and_never_zero():
    d = [1.0] * 30  # no sign vector but the identity and its mirror reaches |mean|: p is (1 + ~0) / (1 + B)
    p = analysis.sign_flip_p(d)
    assert p >= 1 / (1 + analysis.N_SIGN) and p < 1e-3
    assert analysis.sign_flip_p([0.0, 0.0, 0.0]) == 1.0
    assert analysis.sign_flip_p([]) == 1.0


def test_the_p_is_reproducible_and_depends_on_the_seed_only_through_the_monte_carlo_error():
    d = [1 / 3, 2 / 3, -1 / 3, 0, 1, 1 / 3, 0, 2 / 9, -1 / 9, 4 / 9, 0, 1 / 9]
    assert analysis.sign_flip_p(d) == analysis.sign_flip_p(list(d))
    assert analysis.sign_flip_p(d, seed=1) == pytest.approx(analysis.sign_flip_p(d), abs=0.005)


def test_bca_matches_scipy_bca_on_skewed_data():
    rng = np.random.default_rng(3)
    d = rng.exponential(0.2, 40) - 0.1
    got = analysis.bca_interval(d)
    ref = stats.bootstrap((d,), np.mean, n_resamples=10_000, method="BCa", random_state=np.random.default_rng(9))
    assert got["method"] == "BCa"
    assert got["low"] == pytest.approx(ref.confidence_interval.low, abs=0.006)
    assert got["high"] == pytest.approx(ref.confidence_interval.high, abs=0.006)
    assert got["low"] < float(np.mean(d)) < got["high"]


def test_bca_is_asymmetric_where_the_data_are():
    d = np.array([1 / 3] * 10 + [-1 / 3])
    got = analysis.bca_interval(d)
    m = d.mean()
    assert got["low"] < m <= got["high"] <= 1 / 3
    assert (m - got["low"]) > (got["high"] - m)


def test_a_constant_difference_has_a_degenerate_interval_that_says_so():
    got = analysis.bca_interval([0.0] * 8)
    assert got == {"low": 0.0, "high": 0.0, "method": "degenerate: every task has the same difference"}
    assert analysis.bca_interval([]) == {"low": None, "high": None, "method": "no task"}


def test_the_p_is_the_one_the_recipe_in_methods_md_reproduces():
    """docs/methods.md gives the sign vectors as a literal numpy call; evaluating that call and the stated counting
    rule must give the code's p to the last digit, or a reader cannot reproduce a published p.

    Red before the fix: AssertionError: assert 0.10741892581074189 == ((1 + 10615) / (1 + 100000))
    (the code drew the signs with dtype=np.int8, a different random stream from the documented default-dtype call)."""
    import re
    from pathlib import Path

    text = (Path(__file__).resolve().parents[2] / "docs" / "methods.md").read_text(encoding="utf-8")
    recipe = re.search(r"`(numpy\.random\.default_rng\(20261201\)\.integers\(0, 2, size=\(100000, n\)\))`", text)
    assert recipe, "methods.md no longer states the sign-vector call"
    d = np.round(np.array([1 / 3, 2 / 3, -1 / 3, 0, 1, 1 / 3, 0, 2 / 9, -1 / 9, 4 / 9, 0, 1 / 9, -2 / 9, 1 / 3, 0,
                           -1 / 3, 1 / 9, 0]), 9)
    signs = eval(recipe.group(1), {"numpy": np}, {"n": d.size}) * 2 - 1  # noqa: S307 - the documented recipe itself
    count = int(np.sum(np.abs(signs @ d) >= abs(d.sum()) - 1e-9))
    assert analysis.sign_flip_p(d) == (1 + count) / (1 + 100_000)
