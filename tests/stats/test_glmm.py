"""The logistic mixed model (task random intercept, condition x model fixed) of tsbench.stats.glmm.

Red before the fix: ModuleNotFoundError: No module named 'tsbench.stats.glmm' (no model-based check of H1/H2 existed,
and the locked environment holds no library that fits it).
"""
from __future__ import annotations

import numpy as np
import pytest
from scipy import integrate, optimize, special, stats

from tsbench.stats import glmm


def quad_loglik(beta, sigma, s, n) -> float:
    """The marginal log likelihood by adaptive quadrature (scipy.integrate.quad around each task's mode, found by
    scipy.optimize): an oracle independent of the Gauss-Hermite code."""
    total = 0.0
    for st, nt in zip(s, n, strict=True):
        def logf(u, st=st, nt=nt):
            eta = beta + sigma * u
            return np.sum(st * eta - nt * np.logaddexp(0, eta)) + stats.norm.logpdf(u)
        top = optimize.minimize_scalar(lambda u, f=logf: -f(u)).x
        peak = logf(top)
        val = integrate.quad(lambda u, f=logf, c=peak: np.exp(f(u) - c), top - 20, top + 20, points=[top],
                             limit=400, epsabs=0, epsrel=1e-12)[0]
        total += np.log(val) + peak
    return total


def simulate(beta, sigma, n_tasks, k, seed):
    rng = np.random.default_rng(seed)
    u = rng.standard_normal(n_tasks)
    counts = {}
    for t in range(n_tasks):
        for j, b in enumerate(beta):
            counts[(f"t{t:03d}", ("C" if j % 2 else "A", f"m{j // 2}"))] = (
                int(rng.binomial(k, special.expit(b + sigma * u[t]))), k)
    return counts


@pytest.mark.parametrize("sigma", [0.3, 1.4, 2.5, 4.0])
def test_the_quadrature_likelihood_agrees_with_direct_integration(sigma):
    rng = np.random.default_rng(1)
    s = rng.integers(0, 4, size=(10, 9)).astype(float)  # nine cells of k = 3 runs per task, as in Study 2
    n = np.full((10, 9), 3.0)
    beta = rng.normal(0, 1.5, 9)
    got = -glmm.neg_loglik(np.append(beta, np.log(sigma)), s, n)[0]
    assert got == pytest.approx(quad_loglik(beta, sigma, s, n), abs=1e-7)


def test_the_gradient_is_the_derivative_of_the_likelihood():
    rng = np.random.default_rng(2)
    s = rng.integers(0, 4, size=(5, 3)).astype(float)
    n = np.full((5, 3), 3.0)
    theta = np.array([0.2, -0.4, 0.9, np.log(1.1)])
    _, g = glmm.neg_loglik(theta, s, n)
    num = [(glmm.neg_loglik(theta + e, s, n)[0] - glmm.neg_loglik(theta - e, s, n)[0]) / 2e-6
           for e in np.eye(4) * 1e-6]
    assert g == pytest.approx(num, abs=1e-4)


def test_a_synthetic_round_trip_recovers_the_cell_means_and_the_task_spread():
    beta = [-0.8, 0.6, 0.0, 1.5, 0.4, 1.0]
    counts = simulate(beta, 1.3, n_tasks=400, k=3, seed=4)
    cells = sorted({c for _, c in counts})
    m = glmm.fit(counts, cells)  # started at beta = 0, log sigma = 0, far from the truth
    assert m["converged"] and not m["separated"]
    truth = {("C" if j % 2 else "A", f"m{j // 2}"): b for j, b in enumerate(beta)}
    se = np.sqrt(np.diag(m["cov"]))
    for i, c in enumerate(cells):
        assert abs(m["beta"][i] - truth[c]) < 3.5 * se[i]
    assert m["sigma"] == pytest.approx(1.3, abs=0.25)
    con = glmm.contrast(m, {(cnd, f"m{i}"): (1 / 3 if cnd == "C" else -1 / 3) for i in range(3) for cnd in "AC"})
    true_con = np.mean([beta[1] - beta[0], beta[3] - beta[2], beta[5] - beta[4]])
    assert con["estimable"] and con["ci_low"] < true_con < con["ci_high"]


def test_a_cell_with_every_run_correct_makes_its_contrast_not_estimable():
    counts = simulate([-0.5, 0.5], 1.0, n_tasks=30, k=3, seed=5)
    counts = {key: ((n, n) if key[1] == ("C", "m0") else v) for key, v in counts.items() for n in [v[1]]}
    cells = sorted({c for _, c in counts})
    m = glmm.fit(counts, cells)
    assert m["separated"] == [("C", "m0")]
    con = glmm.contrast(m, {("C", "m0"): 1.0, ("A", "m0"): -1.0})
    assert not con["estimable"] and "separation" in con["reason"] and con["p"] is None
