"""A logistic mixed model of run correctness: the model-based check of the Study 2 hypotheses H1 and H2.

    logit P(correct | task t, cell j) = beta_j + sigma * u_t,   u_t ~ N(0, 1) independent over tasks

A cell j is one (condition, model) pair, so the fixed part is condition x model in full (one mean per cell); the task
has a random intercept. The fit is maximum likelihood with the task integral done by adaptive Gauss-Hermite
quadrature (`N_NODES` nodes centred at the mode of each task's integrand and scaled by its curvature), the optimiser
is BFGS with the analytic gradient, started at beta = 0, log sigma = 0, and the covariance of the estimates is the
inverse of the observed information (a central finite difference of the analytic gradient). A contrast c'beta (for
H1 the mean over the models of beta_(C, m) - beta_(A, m)) is reported on the log-odds scale with its Wald standard
error, 95 % interval and two-sided normal p.

No library of the locked environment fits this model (scipy and numpy only; statsmodels, which offers a variational
Bayes approximation but no maximum-likelihood GLMM, is not a dependency), so the fit is written out here and checked
against direct numerical integration and a synthetic round trip in the tests.

Separation: a cell whose runs are all correct or all wrong has no finite maximum-likelihood estimate. Such a cell is
named in `separated`, and a contrast that uses it is reported as not estimable instead of with an arbitrary large
estimate.
"""
from __future__ import annotations

import numpy as np
from scipy import optimize, special, stats

N_NODES = 25


def _setup(counts: dict, cells: list) -> tuple[list, np.ndarray, np.ndarray]:
    tasks = sorted({t for t, _ in counts})
    s = np.zeros((len(tasks), len(cells)))
    n = np.zeros_like(s)
    ti = {t: i for i, t in enumerate(tasks)}
    ci = {c: j for j, c in enumerate(cells)}
    for (t, c), (k, m) in counts.items():
        if c in ci:
            s[ti[t], ci[c]] += k
            n[ti[t], ci[c]] += m
    return tasks, s, n


def _modes(beta: np.ndarray, sigma: float, s: np.ndarray, n: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Per task the mode of h(u) = log P(data | u) - u^2 / 2 (Newton; h is concave) and the scale 1 / sqrt(-h'')."""
    u = np.zeros(s.shape[0])
    for _ in range(100):
        p = special.expit(beta[None, :] + sigma * u[:, None])
        g = sigma * np.sum(s - n * p, axis=1) - u
        h2 = -(sigma**2) * np.sum(n * p * (1 - p), axis=1) - 1.0
        step = g / h2
        u = u - step
        if np.max(np.abs(step)) < 1e-12:
            break
    p = special.expit(beta[None, :] + sigma * u[:, None])
    h2 = -(sigma**2) * np.sum(n * p * (1 - p), axis=1) - 1.0
    return u, 1.0 / np.sqrt(-h2)


def neg_loglik(theta: np.ndarray, s: np.ndarray, n: np.ndarray, n_nodes: int = N_NODES) -> tuple[float, np.ndarray]:
    """The negative marginal log likelihood (binomial constants left out) and its gradient in theta = (beta, log
    sigma). `s`, `n`: successes and trials, tasks x cells. The nodes of each task are placed at its mode and held
    fixed for the gradient (the derivative of the placement is of the order of the quadrature error)."""
    beta, log_sigma = theta[:-1], theta[-1]
    sigma = np.exp(log_sigma)
    x, w = np.polynomial.hermite.hermgauss(n_nodes)
    mode, scale = _modes(beta, sigma, s, n)
    u = mode[:, None] + np.sqrt(2.0) * scale[:, None] * x[None, :]             # tasks x nodes
    # int f(u) phi(u) du = sum_q w_q sqrt(2) scale f(u_q) phi(u_q) exp(x_q^2)
    logw = (np.log(w)[None, :] + x[None, :] ** 2 + np.log(np.sqrt(2.0) * scale)[:, None]
            - 0.5 * np.log(2 * np.pi) - u**2 / 2)
    eta = beta[None, :, None] + sigma * u[:, None, :]                          # tasks x cells x nodes
    ll = np.sum(s[:, :, None] * eta - n[:, :, None] * np.logaddexp(0.0, eta), axis=1)  # tasks x nodes
    lt = special.logsumexp(ll + logw, axis=1)
    post = np.exp(ll + logw - lt[:, None])                                      # posterior node weights per task
    resid = s[:, :, None] - n[:, :, None] * special.expit(eta)                 # tasks x cells x nodes
    g_beta = np.einsum("tq,tjq->j", post, resid)
    g_ls = float(np.einsum("tq,tjq,tq->", post, resid, u)) * sigma
    return -float(lt.sum()), -np.append(g_beta, g_ls)


def _hessian(theta: np.ndarray, s: np.ndarray, n: np.ndarray, h: float = 1e-4) -> np.ndarray:
    k = theta.size
    out = np.empty((k, k))
    for i in range(k):
        e = np.zeros(k)
        e[i] = h
        out[i] = (neg_loglik(theta + e, s, n)[1] - neg_loglik(theta - e, s, n)[1]) / (2 * h)
    return (out + out.T) / 2


def fit(counts: dict, cells: list) -> dict:
    """Fit the model to `counts` {(task, cell): (n_correct, n_runs)} over the cells in `cells` (in that order).
    Returns {cells, beta, sigma, cov, converged, gradient_max, separated, n_tasks, n_runs, loglik}; `converged` means
    the largest absolute gradient component at the estimate is below 1e-3; `cov` is None when the information matrix
    is singular."""
    tasks, s, n = _setup(counts, cells)
    tot_s, tot_n = s.sum(axis=0), n.sum(axis=0)
    separated = [c for c, a, b in zip(cells, tot_s, tot_n, strict=True) if b > 0 and (a == 0 or a == b)]
    theta0 = np.zeros(len(cells) + 1)
    res = optimize.minimize(neg_loglik, theta0, args=(s, n), jac=True, method="BFGS",
                            options={"gtol": 1e-6, "maxiter": 2000})
    # BFGS may stop on "precision loss" at the optimum (the node placement moves with theta); the criterion is the
    # gradient itself
    grad_max = float(np.max(np.abs(neg_loglik(res.x, s, n)[1])))
    try:
        cov = np.linalg.inv(_hessian(res.x, s, n))
        cov = None if not np.all(np.isfinite(cov)) or np.any(np.diag(cov) <= 0) else cov
    except np.linalg.LinAlgError:
        cov = None
    return {"cells": list(cells), "beta": res.x[:-1].tolist(), "sigma": float(np.exp(res.x[-1])), "cov": cov,
            "converged": grad_max < 1e-3, "gradient_max": grad_max, "separated": separated, "n_tasks": len(tasks),
            "n_runs": int(tot_n.sum()),
            "loglik": -float(res.fun)}


def contrast(model: dict, weights: dict, alpha: float = 0.05) -> dict:
    """A linear contrast sum_j weights[cell_j] * beta_j: {estimate, se, ci_low, ci_high, z, p, odds_ratio,
    estimable, reason}. Not estimable when a cell it uses is separated or missing, or when the covariance is
    singular."""
    cells = model["cells"]
    missing = [c for c in weights if c not in cells]
    sep = [c for c in weights if c in model["separated"] and weights[c] != 0]
    if missing or sep or model["cov"] is None or not model["converged"]:
        reason = ("cells without runs: " + ", ".join("/".join(c) for c in missing) if missing else
                  "separation (every run correct or every run wrong) in " + ", ".join("/".join(c) for c in sep)
                  if sep else "the fit did not converge" if not model["converged"] else "singular information")
        return {"estimable": False, "reason": reason, "estimate": None, "se": None, "ci_low": None, "ci_high": None,
                "z": None, "p": None, "odds_ratio": None}
    c = np.array([weights.get(cell, 0.0) for cell in cells])
    est = float(c @ np.asarray(model["beta"]))
    se = float(np.sqrt(c @ np.asarray(model["cov"])[:-1, :-1] @ c))
    z = est / se
    q = stats.norm.ppf(1 - alpha / 2)
    return {"estimable": True, "reason": "", "estimate": est, "se": se, "ci_low": est - q * se,
            "ci_high": est + q * se, "z": z, "p": float(2 * stats.norm.sf(abs(z))), "odds_ratio": float(np.exp(est))}
