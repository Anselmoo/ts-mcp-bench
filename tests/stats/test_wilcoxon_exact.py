"""The Wilcoxon signed-rank p of the per-task rate differences is exact for every n (Pratt zeros, midranks).

Red before the fix (scipy 1.18.1, `stats.wilcoxon(d, zero_method="pratt")` with method "auto"): for 12 zeros and five
differences of +1/3 `paired_rates` returned 0.025347318677468252, the normal approximation, where the exact
conditional p is 2 / 2**5 = 0.0625; and `analysis.wilcoxon_exact` did not exist (ImportError).
"""

from __future__ import annotations

import numpy as np
import pytest
from scipy import stats
from wilcoxon_oracle import brute_force

from tsbench.stats import analysis


def test_twelve_zeros_and_five_thirds_give_the_exact_p_not_the_normal_approximation():
    d = np.array([0.0] * 12 + [1 / 3] * 5)
    assert analysis.paired_rates(np.zeros(17), d) == pytest.approx(0.0625)


def test_the_p_does_not_depend_on_n_crossing_thirteen():
    # ten tasks at +1/3: the same evidence with 0 and with 7 tied zeros gives the same exact p, 2 / 2**10
    assert analysis.wilcoxon_exact([1 / 3] * 10) == pytest.approx(2 / 2**10)
    assert analysis.wilcoxon_exact([0.0] * 7 + [1 / 3] * 10) == pytest.approx(2 / 2**10)


@pytest.mark.parametrize("seed", range(6))
def test_matches_full_enumeration_with_ties_and_zeros(seed):
    rng = np.random.default_rng(seed)
    d = rng.integers(-3, 4, size=14) / 3
    if np.all(d == 0):
        d[0] = 1 / 3
    assert analysis.wilcoxon_exact(d) == pytest.approx(brute_force(d), abs=1e-12)


def test_matches_scipy_exact_where_scipy_is_exact_no_ties_no_zeros():
    d = np.array([0.11, -0.52, 0.93, 1.24, 0.35, 1.76, -0.07, 2.18, 0.69, 1.4])
    assert analysis.wilcoxon_exact(d) == pytest.approx(stats.wilcoxon(d, method="exact").pvalue, abs=1e-12)


def test_all_zero_and_empty_give_one():
    assert analysis.wilcoxon_exact([0.0, 0.0]) == 1.0
    assert analysis.wilcoxon_exact([]) == 1.0
