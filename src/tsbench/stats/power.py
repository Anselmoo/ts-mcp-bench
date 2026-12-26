"""Simulation-based power for choosing N (tasks) and k (repeats).

Design "pooled" (Study 2, the default): the power of one pooled test of the primary family (H1 or H2 of
stats/families.py): the sign-flip permutation test of mean(d_t), d_t the mean over the models of the per-task rate
difference, at alpha 0.05, counted as a success only with a positive mean. Task success probabilities follow a logit
random-effects model, logit p = logit(p_condition) + a_t + e_(t, condition) + f_(t, model) with a_t ~ N(0, task_sd),
e ~ N(0, cond_sd), f ~ N(0, model_sd): tasks differ in difficulty, and the effect of a condition differs between tasks,
so on some tasks the better condition is worse.

Design "cell" (Study 1 legacy): one model, Wilcoxon and McNemar per cell. Each task's success probability under a
condition is drawn from a Beta distribution with the assumed mean and a concentration kappa; both conditions share one
uniform task latent, so every task improves when p_b > p_a (comonotone), which overstates power. Its default alpha,
0.05 / 4, is the Holm worst case of the Study 1 family (three H2 tests and H3).

Assumed effect sizes are inputs. A value estimated from the pilot is an estimate, and the pilot tasks never reappear
in the confirmatory set.

    tsbench stats power --p-a 0.55 --p-b 0.90 [--design pooled|cell] [--out power.csv]
"""
from __future__ import annotations

import argparse
import csv
import pathlib

import numpy as np
from scipy import special, stats

from tsbench.stats.analysis import paired_majority, paired_rates, sign_flip_p


def simulate(n_tasks, k, p_a, p_b, kappa=8.0, alpha=0.05, n_sim=1000, seed=1):
    rng = np.random.default_rng(seed)
    hits_w = hits_m = 0
    for _ in range(n_sim):
        u = rng.uniform(size=n_tasks)  # shared task latent -> pairing
        pa = stats.beta.ppf(u, p_a * kappa, (1 - p_a) * kappa)
        pb = stats.beta.ppf(u, p_b * kappa, (1 - p_b) * kappa)
        ra = rng.binomial(k, pa) / k
        rb = rng.binomial(k, pb) / k
        hits_w += paired_rates(ra, rb) < alpha
        hits_m += paired_majority(ra, rb)[2] < alpha
    return hits_w / n_sim, hits_m / n_sim


def latent_rates(n_tasks: int, probs: dict, rng, n_models: int = 3, task_sd: float = 1.5, cond_sd: float = 0.5,
                 model_sd: float = 0.5) -> dict:
    """{condition: array (n_models, n_tasks)} of success probabilities under the logit random-effects model of the
    module docstring; `probs` maps condition -> mean probability."""
    a = rng.normal(0, task_sd, n_tasks)
    f = rng.normal(0, model_sd, (n_models, n_tasks))
    return {c: special.expit(special.logit(p) + a + rng.normal(0, cond_sd, n_tasks) + f) for c, p in probs.items()}


def simulate_pooled(n_tasks, k, p_a, p_b, n_models=3, task_sd=1.5, cond_sd=0.5, model_sd=0.5, alpha=0.05, n_sim=1000,
                    seed=1, n_sign=2000):
    """Power of the pooled sign-flip test of mean(d_t) (p <= alpha and mean > 0), d_t = mean over the models of
    rate_b - rate_a, under the logit random-effects model; `n_sign` sign vectors per test (2000 keeps the simulation
    fast; the analysis uses 100 000)."""
    rng = np.random.default_rng(seed)
    hits = 0
    for i in range(n_sim):
        lat = latent_rates(n_tasks, {"a": p_a, "b": p_b}, rng, n_models, task_sd, cond_sd, model_sd)
        d = (rng.binomial(k, lat["b"]) - rng.binomial(k, lat["a"])).mean(axis=0) / k
        hits += d.mean() > 0 and sign_flip_p(d, n_sign=n_sign, seed=seed + i) <= alpha
    return hits / n_sim


def simulate_difference_in_differences(n_tasks, k, hi_b, hi_c, lo_b, lo_c, rho=0.5, kappa=8.0, alpha=0.0125,
                                       n_sim=1000, seed=1):
    """Power of H3: one-sample Wilcoxon (Pratt) of the per-task DiD (hi_B - lo_B) - (hi_C - lo_C), success iff p < alpha
    and mean DiD > 0. Per model the B and C probabilities share a task latent (Beta with the given means, kappa); the
    two models' latents are correlated by `rho` (Gaussian copula). `hi` is the larger model (Opus), `lo` the smaller."""
    from tsbench.stats.hypotheses import wilcoxon_zero
    rng = np.random.default_rng(seed)
    hits = 0
    for _ in range(n_sim):
        z_hi = rng.standard_normal(n_tasks)
        z_lo = rho * z_hi + np.sqrt(1 - rho ** 2) * rng.standard_normal(n_tasks)
        u_hi, u_lo = stats.norm.cdf(z_hi), stats.norm.cdf(z_lo)
        r = {}
        for name, u, mean in (("hb", u_hi, hi_b), ("hc", u_hi, hi_c), ("lb", u_lo, lo_b), ("lc", u_lo, lo_c)):
            r[name] = rng.binomial(k, stats.beta.ppf(u, mean * kappa, (1 - mean) * kappa)) / k
        d = (r["hb"] - r["lb"]) - (r["hc"] - r["lc"])
        hits += wilcoxon_zero(d) < alpha and d.mean() > 0
    return hits / n_sim


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--p-a", type=float, required=True, help="mean success, baseline condition")
    ap.add_argument("--p-b", type=float, required=True, help="mean success, MCP condition")
    ap.add_argument("--design", choices=("pooled", "cell"), default="pooled",
                    help="pooled (Study 2): one pooled test of the primary family at alpha 0.05; cell (Study 1 "
                         "legacy): Wilcoxon and McNemar of one model")
    ap.add_argument("--kappa", type=float, default=8.0, help="design cell: Beta concentration of the task rates")
    ap.add_argument("--task-sd", type=float, default=1.5, dest="task_sd", help="design pooled: task logit sd")
    ap.add_argument("--cond-sd", type=float, default=0.5, dest="cond_sd",
                    help="design pooled: task x condition logit sd")
    ap.add_argument("--model-sd", type=float, default=0.5, dest="model_sd",
                    help="design pooled: task x model logit sd")
    ap.add_argument("--models", type=int, default=3, help="design pooled: models averaged in d_t")
    ap.add_argument("--alpha", type=float, default=None,
                    help="per-test alpha; default 0.05 for the design pooled (the level of H1 and H2), and for the "
                         "design cell 0.05 / (models + 1) = 0.0125, the Holm worst case of the Study 1 family")
    ap.add_argument("--n-sim", type=int, default=1000)
    ap.add_argument("--n-tasks", default="20,30,40,60", dest="n_tasks", help="comma list of N")
    ap.add_argument("--k", default="1,3,5", help="comma list of k")
    ap.add_argument("--out", default="power.csv", help="output CSV file (default: power.csv)")
    a = ap.parse_args(argv)
    if a.alpha is None and a.design == "pooled":
        a.alpha = 0.05
    if a.alpha is None:
        from tsbench.stats.hypotheses import MODELS
        a.alpha = 0.05 / (len(MODELS) + 1)
    rows = []
    for n in (int(x) for x in a.n_tasks.split(",")):
        for k in (int(x) for x in a.k.split(",")):
            if a.design == "pooled":
                pw = simulate_pooled(n, k, a.p_a, a.p_b, a.models, a.task_sd, a.cond_sd, a.model_sd, a.alpha,
                                     a.n_sim)
                rows.append({"n_tasks": n, "k": k, "p_a": a.p_a, "p_b": a.p_b, "models": a.models,
                             "task_sd": a.task_sd, "cond_sd": a.cond_sd, "model_sd": a.model_sd,
                             "alpha": round(a.alpha, 4), "power_pooled_sign_flip": pw})
                print(rows[-1])
                continue
            pw, pm = simulate(n, k, a.p_a, a.p_b, a.kappa, a.alpha, a.n_sim)
            rows.append({"n_tasks": n, "k": k, "p_a": a.p_a, "p_b": a.p_b, "kappa": a.kappa,
                         "alpha": round(a.alpha, 4), "power_wilcoxon": pw, "power_mcnemar": pm})
            print(rows[-1])
    out = pathlib.Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
