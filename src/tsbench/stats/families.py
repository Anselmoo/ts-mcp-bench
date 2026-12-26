"""The preregistered analysis of Study 2 (docs/methods.md, section 1.2), from scores.csv. The one primary family.

    tsbench stats families --scores SCORES.csv [SCORES.csv ...] --split confirmatory [--out DIR]
    tsbench stats families --scores ... --pilot [--out DIR]       (pilot split, k 1; pilot data: plumbing only)

Unit: the task. The rate of a task in a cell (model, condition, effort medium) is correct / evaluable runs over its
k = 3 runs. Tested tasks: the tasks of the split whose class is in S1 = K1 + K2, S2 = K3 + K4 or S3 = K6, read from
the task file (the counts are computed and reported, never fixed in code); K5 is descriptive only.
For a comparison of C with X (A or B) the per-task difference is d_t = mean over the models of
rate(C) - rate(X).

Primary family (the three Claude models), fixed sequence at family-wise alpha 0.05:
  H1  C > A on the pooled tested tasks; if H1 is not supported, testing stops.
  H2  C > B on the pooled tested tasks; if H2 is not supported, testing stops.
  H3a-c  C > B within S1, S2 and S3, Holm over these three.
Each test is the two-sided paired sign-flip permutation test of mean(d_t) (`analysis.sign_flip_p`); a rejection is
support only if mean(d_t) > 0. Every test reports mean(d_t) with its 95 % BCa task-bootstrap interval
(`analysis.bca_interval`). A task enters a pooled test only if every model has at least one evaluable run in both
conditions; a dropped task is listed with the test, and the family never shrinks (a test without a task has p = 1).

Secondary (unadjusted, no confirmatory claim): C - A and C - B per model and stratum (exact Wilcoxon signed-rank,
Pratt, `analysis.wilcoxon_exact`), B - A pooled (sign-flip test), the logistic mixed model (`glmm`) with the H1
and H2 contrasts, and the H1 and H2 estimates (mean(d_t) with its BCa interval, no test) separately for the tested
tasks reused from Study 1 (task record field `study1_id` set) and the new ones.
Sensitivity: H1-H3 with timeouts treated as missing instead of wrong. Open-weight models (OPEN_MODELS): the same
H1-H3 sequence as their own family. The families analysed are those whose models the scores hold (`family_models`);
an open-weight run set alone gives the open-weight family alone, with the secondary and exploratory parts over its
models. C_named: exploratory, in no family. Descriptive: K5 accuracy, confident-error and false-abstention rates
(denominator n_judged) per stratum, model and condition, and the timeouts and not-evaluable runs per model and
condition.

Guards (`prepare`), each an error with a message and exit status 2 unless stated:
- model ids: a dated id of a pinned alias (`claude-opus-5-5-20261001`) is mapped to the alias and the mapping is
  reported; any other `claude-*` id is an error, and so is a model of neither family and a family present with
  some but not all three of its models;
- a per-task difference that is not a number (`pooled`) is never tested;
- duplicates: a run (model, condition, effort, task, k) that appears twice is counted once (the first row) and the
  count reported; two rows of one run with different verdicts are an error (for example a file scored before and one
  scored after a rescore);
- complete layers: every task of the split must have a run (evaluable or not) at every k = 1..K in every cell of a
  family, K = `--k` (3); `--accept-missing` (the stopping rule's case: after the one `--resume`) analyses what is
  there and lists the missing runs per cell instead. Runs with k > K are left out and counted;
- K below 3 or the pilot split only with `--pilot`, which labels every output as pilot data, not a result;
- no test with a task: exit status 1, nothing written.
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import pathlib
import platform
import re
import sys
from collections import defaultdict

import numpy as np
import scipy

from tsbench.stats import glmm
from tsbench.stats.analysis import N_BOOT, N_SIGN, SEED, bca_interval, holm, sign_flip_p, wilcoxon_exact

CLAUDE_MODELS = ("claude-haiku-5-5", "claude-sonnet-5-5", "claude-opus-5-5")
OPEN_MODELS = ("qwen3.6-35b-a3b", "gemma-4-31b-it", "deepseek-v4.1-flash-1017")  # preregistered open-weight
STRATA = {"S1": ("K1_anchor", "K2_literature"), "S2": ("K3_fullspectrum", "K4_crossover_freeC"),
          "S3": ("K6_uncertainty_series",)}
DESCRIPTIVE_CLASSES = ("K5_undetermined",)
CONDITIONS = ("A", "B", "C")
EXPLORATORY = "C_named"
ALPHA = 0.05
GROUPS = (*STRATA, "K5")  # the groups of the descriptive tables
PILOT_LABEL = "PILOT DATA: a test of the analysis pipeline, not a result"


class AnalysisError(ValueError):
    """The data do not allow the preregistered analysis (the message says why)."""


def model_alias(model: str, claude=CLAUDE_MODELS) -> str:
    """The pinned alias of a Claude model id (itself, or the alias of a dated id `<alias>-YYYYMMDD`); any other id
    that is no Claude id stays as it is (an open-weight model). Raises AnalysisError for an unknown Claude id."""
    if model in claude or not model.startswith("claude-"):
        return model
    m = re.fullmatch(r"(.+)-(\d{8})", model)
    if m and m.group(1) in claude:
        return m.group(1)
    raise AnalysisError(f"unknown Claude model id {model!r}: neither one of the pinned aliases "
                        f"({', '.join(claude)}) nor a dated id of one (<alias>-YYYYMMDD)")


def family_models(models, claude=CLAUDE_MODELS, open_models=OPEN_MODELS) -> dict:
    """{family: its models} for the families the scores hold, decided by the models present: "claude" when any
    Claude model is there, "open" when any open-weight model is there. A family present needs all of its models;
    a model of neither family is an error. Raises AnalysisError."""
    unknown = [m for m in models if m not in claude and m not in open_models]
    if unknown:
        raise AnalysisError(f"unknown model id {unknown[0]!r}: neither a Claude model ({', '.join(claude)}) nor an "
                            f"open-weight model ({', '.join(open_models)})")
    fams = {}
    for name, title, members in (("claude", "the primary family", claude), ("open", "the open-weight family",
                                                                           open_models)):
        present = [m for m in members if m in models]
        if present and len(present) < len(members):
            raise AnalysisError(f"{title} needs the models {', '.join(members)}; the scores hold "
                                f"{', '.join(models)}")
        if present:
            fams[name] = present if name == "claude" else sorted(present)
    return fams


def prepare(rows: list[dict], task_class: dict, effort: str = "medium", k: int = 3, claude=CLAUDE_MODELS,
            pilot: bool = False, accept_missing: bool = False,
            open_models=OPEN_MODELS) -> tuple[list[dict], dict]:
    """Normalised rows of the split's tasks and the data report {model_ids, duplicates_dropped, runs_beyond_k,
    k_layers, missing_runs}; raises AnalysisError where the module docstring says so."""
    if k < 3 and not pilot:
        raise AnalysisError(f"k = {k} is below the preregistered 3; only pilot data may be analysed so (--pilot)")
    norm = [r for r in normalise(rows) if r["task_id"] in task_class]
    ids: dict = {}
    for r in norm:
        ids.setdefault(r["model"], model_alias(r["model"], claude))
        r["model"] = ids[r["model"]]
    seen: dict = {}
    kept, dups = [], 0
    for r in norm:
        key = (r["model"], r["condition"], r["effort"], r["task_id"], r["k"])
        if key in seen:
            first = seen[key]
            if (first["evaluable"], first["correct"]) != (r["evaluable"], r["correct"]):
                raise AnalysisError(f"run {'/'.join(map(str, key))} appears twice with different verdicts; pass "
                                    "each run set once, scored with one scorer version")
            dups += 1
            continue
        seen[key] = r
        kept.append(r)
    beyond = sum(r["k"] > k for r in kept if r["effort"] == effort)
    models = list(dict.fromkeys(r["model"] for r in kept))
    if not models:  # scores of another split (or none): no model is missing, the split is the wrong one
        raise AnalysisError(f"the scores hold no run of a task of the split ({len(task_class)} tasks in the task "
                            "file); check --split (and --pilot) against the run set and --scores")
    fams = family_models(models, claude, open_models)
    have = {(r["model"], r["condition"], r["effort"], r["task_id"], r["k"]) for r in kept}
    layers, missing = {}, {}
    for fam, ms in fams.items():
        if not ms:
            continue
        cells = [(m, c) for m in ms for c in CONDITIONS]
        layer = 0
        while layer < k and all((m, c, effort, t, layer + 1) in have for m, c in cells for t in task_class):
            layer += 1
        layers[fam] = layer
        for m, c in cells:
            n = sum((m, c, effort, t, i) not in have for t in task_class for i in range(1, k + 1))
            if n:
                missing[f"{m}/{c}"] = n
    if missing and not accept_missing:
        worst = ", ".join(f"{cell} {n}" for cell, n in sorted(missing.items())[:6])
        raise AnalysisError(f"incomplete k layers (complete: {layers}; k = {k}, {len(task_class)} tasks): "
                            f"{sum(missing.values())} planned runs have no row ({worst}"
                            f"{', ...' if len(missing) > 6 else ''}); after the one --resume pass --accept-missing")
    report = {"model_ids": {m: a for m, a in ids.items() if m != a}, "duplicates_dropped": dups,
              "runs_beyond_k": beyond, "k_layers": layers, "missing_runs": missing, "family_models": fams}
    return kept, report


def _truth(v) -> bool:
    return v is True or str(v).strip().lower() in ("true", "1")


def _maybe(v) -> bool | None:
    """True / False, or None for an empty cell (a CSV row) or None."""
    if v is None or (isinstance(v, float) and math.isnan(v)) or str(v).strip() == "":
        return None
    return _truth(v)


def stratum_of(cls: str) -> str | None:
    return next((s for s, classes in STRATA.items() if cls in classes), None)


def group_of(cls: str) -> str:
    """S1, S2, S3, K5, or the class itself."""
    return stratum_of(cls) or ("K5" if cls in DESCRIPTIVE_CLASSES else cls)


def normalise(rows: list[dict]) -> list[dict]:
    """The columns the analysis reads, by name, from scores.csv rows (strings) or typed rows. A missing optional
    column takes its neutral value: `has_result` True, `rescued` False, `false_abstention` None. A timeout is an
    evaluable run without a result event and without a rescued answer."""
    out = []
    for r in rows:
        evaluable = _maybe(r.get("evaluable"))
        evaluable = True if evaluable is None else evaluable
        has_result = _maybe(r.get("has_result"))
        timeout = evaluable and has_result is False and not _truth(r.get("rescued"))
        mcp = r.get("n_mcp_calls")
        effort = str(r.get("effort") or "medium")
        out.append({"model": str(r["model"]), "condition": str(r["condition"]),
                    "effort": effort, "effort_used": str(r.get("effort_used") or effort), "task_id": str(r["task_id"]),
                    "k": int(float(r.get("k_index") or r.get("k") or 1)), "evaluable": evaluable,
                    "correct": _truth(r.get("correct")), "timeout": bool(timeout),
                    "false_abstention": _maybe(r.get("false_abstention")),
                    "confident_error": _truth(r.get("confident_error")),
                    "n_mcp_calls": float(mcp) if mcp not in (None, "") else None})
    return out


def task_rates(rows: list[dict], effort: str = "medium", k_max: int | None = None,
               timeouts_missing: bool = False) -> dict:
    """{(model, condition, task): rate} over the evaluable runs of the effort with k <= k_max; with
    `timeouts_missing` a timeout counts as missing instead of wrong. A task without such a run has no rate."""
    acc: dict = defaultdict(lambda: [0, 0])
    for r in rows:
        if r["effort"] != effort or not r["evaluable"] or (k_max is not None and r["k"] > k_max):
            continue
        if timeouts_missing and r["timeout"]:
            continue
        a = acc[(r["model"], r["condition"], r["task_id"])]
        a[0] += r["correct"]
        a[1] += 1
    return {key: ok / n for key, (ok, n) in acc.items() if n}


def pooled(rates: dict, models, tasks, x: str, y: str = "C", n_sign: int = N_SIGN, n_boot: int = N_BOOT) -> dict:
    """The pooled comparison y - x over `tasks` (sorted by id): d_t = mean over `models` of rate(y) - rate(x), the
    sign-flip p and the BCa interval of mean(d_t). A task without an evaluable run in either condition for some model
    is dropped and listed with the cells it lacks."""
    used, dropped, d = [], [], []
    for t in sorted(tasks):
        lacking = [f"{m}/{c}" for m in models for c in (x, y) if (m, c, t) not in rates]
        if lacking:
            dropped.append({"task_id": t, "lacking": lacking})
            continue
        dt = float(np.mean([rates[(m, y, t)] - rates[(m, x, t)] for m in models])) if models else math.nan
        if not math.isfinite(dt):
            raise AnalysisError(f"the difference {y} - {x} of task {t} is not a number (models: "
                                f"{', '.join(models) or 'none'}); a test is never run on it")
        used.append(t)
        d.append(dt)
    ci = bca_interval(d, n_boot=n_boot)
    return {"contrast": f"{y}-{x}", "n_tasks": len(used), "tasks": used, "dropped": dropped,
            "mean_diff": float(np.mean(d)) if d else None, "ci_low": ci["low"], "ci_high": ci["high"],
            "ci_method": ci["method"], "p": sign_flip_p(d, n_sign=n_sign)}


def gatekeeping(rates: dict, models, task_class: dict, n_sign: int = N_SIGN, n_boot: int = N_BOOT) -> list[dict]:
    """H1, H2, H3a-c in the fixed sequence. Every test is computed and reported; `status` says what it may claim:
    "supported" (rejected at its level with mean > 0), "not supported", or "not reached" (an earlier gate was not
    passed: no claim, whatever its p)."""
    tested = sorted(t for t, c in task_class.items() if stratum_of(c))
    h1 = {"id": "H1", "scope": "pooled", **pooled(rates, models, tested, "A", n_sign=n_sign, n_boot=n_boot)}
    h2 = {"id": "H2", "scope": "pooled", **pooled(rates, models, tested, "B", n_sign=n_sign, n_boot=n_boot)}
    h3 = [{"id": f"H3{'abc'[i]}", "scope": s,
           **pooled(rates, models, [t for t in tested if stratum_of(task_class[t]) == s], "B", n_sign=n_sign,
                    n_boot=n_boot)}
          for i, s in enumerate(STRATA)]
    for r, adj in zip(h3, holm([r["p"] for r in h3]), strict=True):
        r["p_holm"] = adj
    gate = True
    for r in (h1, h2):
        r["level"] = ALPHA
        r["status"] = _status(gate, r["p"], r["mean_diff"])
        gate = r["status"] == "supported"
    for r in h3:
        r["level"] = ALPHA
        r["status"] = _status(gate, r["p_holm"], r["mean_diff"])
    return [h1, h2, *h3]


def _status(reached: bool, p: float, mean: float | None) -> str:
    if not reached:
        return "not reached"
    return "supported" if p <= ALPHA and mean is not None and mean > 0 else "not supported"


def per_model(rates: dict, models, task_class: dict, n_boot: int = N_BOOT) -> list[dict]:
    """Secondary: C - A and C - B per model and stratum, exact Wilcoxon signed-rank (Pratt) on the per-task rate
    differences of the tasks with a rate in both cells; mean difference with its BCa interval; unadjusted."""
    out = []
    for s, classes in STRATA.items():
        tasks = sorted(t for t, c in task_class.items() if c in classes)
        for m in models:
            for x in ("A", "B"):
                common = [t for t in tasks if (m, x, t) in rates and (m, "C", t) in rates]
                d = [rates[(m, "C", t)] - rates[(m, x, t)] for t in common]
                ci = bca_interval(d, n_boot=n_boot)
                out.append({"stratum": s, "model": m, "contrast": f"C-{x}", "n_tasks": len(common),
                            "mean_diff": float(np.mean(d)) if d else None, "ci_low": ci["low"], "ci_high": ci["high"],
                            "ci_method": ci["method"], "p": wilcoxon_exact(d), "test": "exact Wilcoxon (Pratt)"})
    return out


def by_origin(rates: dict, models, task_class: dict, reused: set, n_boot: int = N_BOOT) -> list[dict]:
    """Secondary: the H1 (C - A) and H2 (C - B) estimates, mean(d_t) with its BCa interval, separately for the tested
    tasks reused from Study 1 and the new tested tasks. Estimates only: no test, in no family."""
    tested = sorted(t for t, c in task_class.items() if stratum_of(c))
    out = []
    for origin, tasks in (("reused from Study 1", [t for t in tested if t in reused]),
                          ("new", [t for t in tested if t not in reused])):
        for hid, x in (("H1", "A"), ("H2", "B")):
            r = pooled(rates, models, tasks, x, n_sign=1, n_boot=n_boot)
            r.pop("p")
            out.append({"id": hid, "scope": origin, **r})
    return out


def model_check(rows: list[dict], models, task_class: dict, effort: str, k_max: int | None) -> dict:
    """Secondary: the logistic mixed model over the evaluable runs of the tested tasks, conditions A, B, C, with the
    H1 (C - A) and H2 (C - B) contrasts averaged over the models, on the log-odds scale."""
    counts: dict = defaultdict(lambda: [0, 0])
    for r in rows:
        if (r["effort"] != effort or not r["evaluable"] or r["model"] not in models or r["condition"] not in CONDITIONS
                or not stratum_of(task_class.get(r["task_id"], "")) or (k_max is not None and r["k"] > k_max)):
            continue
        c = counts[(r["task_id"], (r["condition"], r["model"]))]
        c[0] += r["correct"]
        c[1] += 1
    if not counts:
        return {"fitted": False, "reason": "no evaluable run of a tested task"}
    cells = [(c, m) for c in CONDITIONS for m in models]
    fit = glmm.fit({k: tuple(v) for k, v in counts.items()}, cells)
    out = {"fitted": True, "n_tasks": fit["n_tasks"], "n_runs": fit["n_runs"], "sigma_task": fit["sigma"],
           "converged": fit["converged"], "separated": ["/".join(c) for c in fit["separated"]],
           "scale": "log-odds"}
    for name, x in (("H1", "A"), ("H2", "B")):
        w = {**{("C", m): 1 / len(models) for m in models}, **{(x, m): -1 / len(models) for m in models}}
        out[name] = glmm.contrast(fit, w)
    return out


def c_named(rates: dict, rows: list[dict], models, n_sign: int = N_SIGN, n_boot: int = N_BOOT) -> list[dict]:
    """Exploratory: C_named - C per model on the tasks with C_named runs, and the share of C_named and C runs with at
    least one MCP call. In no family; its comparison with C is confounded with time."""
    out = []
    for m in models:
        tasks = sorted({t for (mm, c, t) in rates if mm == m and c == EXPLORATORY})
        if not tasks:
            continue
        res = pooled(rates, [m], tasks, "C", EXPLORATORY, n_sign=n_sign, n_boot=n_boot)
        share = {}
        for cond in ("C", EXPLORATORY):
            calls = [r["n_mcp_calls"] for r in rows if r["model"] == m and r["condition"] == cond
                     and r["task_id"] in tasks and r["evaluable"] and r["n_mcp_calls"] is not None]
            share[cond] = (sum(v > 0 for v in calls) / len(calls)) if calls else None
        out.append({"model": m, **res, "mcp_share_C": share["C"], "mcp_share_C_named": share[EXPLORATORY]})
    return out


def effort_sent(rows: list[dict], effort: str, k_max: int | None = None) -> dict:
    """{model: the level(s) its runs at the requested `effort` passed to --effort ("," between several)}. The effort
    rule may raise a requested level a model does not accept (DeepSeek V4.1: medium -> high); the analysis still
    groups by the requested level, the design factor, and reports the level sent beside it."""
    sent: dict = defaultdict(set)
    for r in rows:
        if r["effort"] == effort and (k_max is None or r["k"] <= k_max):
            sent[r["model"]].add(r["effort_used"])
    return {m: ",".join(sorted(v)) for m, v in sorted(sent.items())}


def effort_lines(out: dict) -> list[str]:
    """One line per model whose runs sent another level than the requested one."""
    effort = out["data"]["effort"]
    return [f"effort sent: {m} {effort} -> {used}" for m, used in out["data"]["effort_used"].items()]


def _sent_text(out: dict, models) -> str:
    """The `effort_used` cell of a row about `models`: the requested level where every one of them sent it, else
    `model: level` for each model that sent another ("; " between them)."""
    effort, sent = out["data"]["effort"], out["data"]["effort_sent"]
    other = [f"{m}: {sent[m]}" for m in models if sent.get(m, effort) != effort]
    return "; ".join(other) or effort


def descriptive(rows: list[dict], task_class: dict, effort: str, k_max: int | None) -> dict:
    """K5 accuracy; confident-error and false-abstention rates per group (S1, S2, S3, K5), model and condition;
    timeouts and not-evaluable runs per model and condition. Rates of runs: the confident-error rate over the
    evaluable runs, the false-abstention rate over n_judged (the evaluable runs on a task with a determined
    parameter: `false_abstention` not empty), None where the denominator is 0."""
    sel = [r for r in rows if r["effort"] == effort and r["task_id"] in task_class
           and (k_max is None or r["k"] <= k_max)]
    err: dict = defaultdict(lambda: {"n_runs": 0, "n_confident_error": 0, "n_judged": 0, "n_false_abstention": 0,
                                     "n_timeout": 0, "n_correct": 0})
    load: dict = defaultdict(lambda: {"n_runs": 0, "n_not_evaluable": 0, "n_evaluable": 0, "n_timeout": 0})
    k5_tasks: dict = defaultdict(lambda: [0, 0])
    for r in sel:
        g = group_of(task_class[r["task_id"]])
        lc = load[(r["model"], r["condition"])]
        lc["n_runs"] += 1
        if not r["evaluable"]:
            lc["n_not_evaluable"] += 1
            continue
        lc["n_evaluable"] += 1
        lc["n_timeout"] += r["timeout"]
        e = err[(g, r["model"], r["condition"])]
        e["n_runs"] += 1
        e["n_correct"] += r["correct"]
        e["n_confident_error"] += r["confident_error"]
        e["n_timeout"] += r["timeout"]
        if r["false_abstention"] is not None:
            e["n_judged"] += 1
            e["n_false_abstention"] += r["false_abstention"]
        if g == "K5":
            t = k5_tasks[(r["model"], r["condition"], r["task_id"])]
            t[0] += r["correct"]
            t[1] += 1
    sent = effort_sent(rows, effort, k_max)
    error_rates = []
    for (g, m, c), e in sorted(err.items()):
        error_rates.append({"group": g, "model": m, "condition": c, "effort": effort,
                            "effort_used": sent.get(m, effort), **e,
                            "accuracy": e["n_correct"] / e["n_runs"],
                            "confident_error_rate": e["n_confident_error"] / e["n_runs"],
                            "false_abstention_rate": (e["n_false_abstention"] / e["n_judged"]) if e["n_judged"]
                            else None})
    k5 = []
    for m, c in sorted({(m, c) for (m, c, _) in k5_tasks}):
        per = [ok / n for (mm, cc, _), (ok, n) in sorted(k5_tasks.items()) if (mm, cc) == (m, c)]
        e = err[("K5", m, c)]
        k5.append({"model": m, "condition": c, "effort": effort, "effort_used": sent.get(m, effort),
                   "n_tasks": len(per), "mean_task_rate": float(np.mean(per)),
                   "n_runs": e["n_runs"], "n_correct": e["n_correct"]})
    timeouts = [{"model": m, "condition": c, "effort": effort, "effort_used": sent.get(m, effort), **v,
                 "timeout_share": (v["n_timeout"] / v["n_evaluable"])
                 if v["n_evaluable"] else None} for (m, c), v in sorted(load.items())]
    return {"k5": k5, "error_rates": error_rates, "runs": timeouts}


def analyse(rows: list[dict], task_class: dict, effort: str = "medium", k: int = 3, claude=CLAUDE_MODELS,
            n_sign: int = N_SIGN, n_boot: int = N_BOOT, pilot: bool = False, accept_missing: bool = False,
            reused: set | None = None, open_models=OPEN_MODELS) -> dict:
    """The whole preregistered analysis; see the module docstring. `rows`: scores.csv rows; `task_class`: task id ->
    class of the task set of the run set (the split analysed); `reused`: the ids of the tasks reused from Study 1
    (record field `study1_id`)."""
    rows, data = prepare(rows, task_class, effort, k, claude, pilot, accept_missing, open_models)
    members = data["family_models"]
    rates = task_rates(rows, effort, k)
    rates_tm = task_rates(rows, effort, k, timeouts_missing=True)
    fams = {f: {"models": ms, "tests": gatekeeping(rates, ms, task_class, n_sign, n_boot)} for f, ms in members.items()}
    sens = {f: {"models": ms, "tests": gatekeeping(rates_tm, ms, task_class, n_sign, n_boot)}
            for f, ms in members.items()}
    # the secondary and exploratory parts belong to the Claude family; an open-weight run set analysed alone gets
    # them for its own models
    sec_family = "claude" if "claude" in members else "open"
    sec_models = members[sec_family]
    tested = sorted(t for t, c in task_class.items() if stratum_of(c))
    secondary = {"family": sec_family, "models": sec_models,
                 "per_model": per_model(rates, sec_models, task_class, n_boot),
                 "b_minus_a": {"id": "B-A", "scope": "pooled",
                               **pooled(rates, sec_models, tested, "A", "B", n_sign=n_sign, n_boot=n_boot)},
                 "by_origin": by_origin(rates, sec_models, task_class, reused or set(), n_boot),
                 "model_check": model_check(rows, sec_models, task_class, effort, k)}
    counts = {s: sum(stratum_of(c) == s for c in task_class.values()) for s in STRATA}
    sent = effort_sent(rows, effort, k)
    data["effort"], data["effort_sent"] = effort, sent
    data["effort_used"] = {m: v for m, v in sent.items() if v != effort}
    data["tasks"] = {**counts, "tested": sum(counts.values()),
                     "K5": sum(c in DESCRIPTIVE_CLASSES for c in task_class.values()),
                     "tested_reused": sum(bool(stratum_of(c)) and t in (reused or set())
                                          for t, c in task_class.items())}
    return {"pilot": pilot, "label": PILOT_LABEL if pilot else "", "data": data,
            "families": fams, "sensitivity": sens, "secondary": secondary,
            "exploratory": {"c_named": c_named(rates, rows, sec_models, n_sign, n_boot)},
            "descriptive": descriptive(rows, task_class, effort, k)}


def n_tests(out: dict) -> int:
    """The tests that had at least one task."""
    return sum(t["n_tasks"] > 0 for fam in out["families"].values() for t in fam["tests"])


CSV_COLUMNS = ["analysis", "family", "id", "scope", "model", "effort", "effort_used", "contrast", "n_tasks",
               "n_dropped", "mean_diff", "ci_low", "ci_high", "ci_method", "p", "p_holm", "status"]


def table(out: dict) -> list[dict]:
    """Every test as one CSV row. `effort` is the requested level; `effort_used` the level sent (`_sent_text`) by the
    row's model, or by the models a pooled row covers."""
    rows = []
    claude = out["secondary"]["models"]
    for analysis, block in (("primary", out["families"]), ("sensitivity: timeouts missing", out["sensitivity"])):
        for fam, f in block.items():
            for t in f["tests"]:
                rows.append({"analysis": analysis, "family": fam, "model": "pooled", "n_dropped": len(t["dropped"]),
                             "effort_used": _sent_text(out, f["models"]), **t})
    for t in out["secondary"]["per_model"]:
        rows.append({"analysis": "secondary", "family": "", "id": "", "scope": t["stratum"], **t})
    for t in out["secondary"]["by_origin"]:
        rows.append({"analysis": "secondary: estimate by task origin", "family": "", "model": "pooled",
                     "n_dropped": len(t["dropped"]), **t})
    ba = out["secondary"]["b_minus_a"]
    rows.append({"analysis": "secondary", "family": "", "model": "pooled", "n_dropped": len(ba["dropped"]), **ba})
    for r in rows:
        r["effort"] = out["data"]["effort"]
        if "effort_used" not in r:
            r["effort_used"] = _sent_text(out, claude if r["model"] == "pooled" else [r["model"]])
    for t in out["exploratory"]["c_named"]:
        rows.append({"analysis": "exploratory", "family": "", "id": "C_named", "scope": "C_named tasks",
                     "n_dropped": len(t["dropped"]), **t})
    return [{c: r.get(c, "") for c in CSV_COLUMNS} for r in rows]


def _jsonable(x):
    if isinstance(x, dict):
        return {str(k): _jsonable(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [_jsonable(v) for v in x]
    if isinstance(x, np.ndarray):
        return _jsonable(x.tolist())
    if isinstance(x, (np.floating, float)):
        return None if not math.isfinite(float(x)) else float(x)
    if isinstance(x, np.integer):
        return int(x)
    return x


def _line(fam: str, t: dict) -> str:
    mean = "   n/a" if t["mean_diff"] is None else f"{t['mean_diff']:+.3f}"
    ci = "" if t["ci_low"] is None else f" [{t['ci_low']:+.3f}, {t['ci_high']:+.3f}]"
    holm_p = f" p_holm={t['p_holm']:.4g}" if "p_holm" in t else ""
    return (f"{fam:<7}{t['id']:<5}{t['scope']:<7}{t['contrast']:<5}n={t['n_tasks']:<3}dropped={len(t['dropped']):<3}"
            f"mean={mean}{ci} p={t['p']:.4g}{holm_p}  {t['status']}")


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """The options. `--pilot` alone selects the pilot split and k 1; `--split` and `--k` given explicitly win."""
    ap = argparse.ArgumentParser(prog="tsbench stats families", description=__doc__.splitlines()[0])
    ap.add_argument("--scores", nargs="+", required=True)
    ap.add_argument("--split", default=None, choices=["pilot", "confirmatory"],
                    help="task split (default: confirmatory; pilot with --pilot)")
    ap.add_argument("--effort", default="medium")
    ap.add_argument("--k", type=int, default=None,
                    help="planned runs per task and cell (default: the preregistered 3; 1 with --pilot)")
    ap.add_argument("--pilot", action="store_true",
                    help="pilot data (k below 3, the pilot split): every output is labelled as no result; selects "
                         "--split pilot --k 1 unless they are given")
    ap.add_argument("--accept-missing", action="store_true", dest="accept_missing",
                    help="after the one --resume of the stopping rule: analyse incomplete k layers and list the "
                         "missing runs per cell")
    ap.add_argument("--out", default=None, help="folder for families.json and families.csv")
    a = ap.parse_args(argv)
    if a.split is None:
        a.split = "pilot" if a.pilot else "confirmatory"
    if a.k is None:
        a.k = 1 if a.pilot else 3
    if a.split == "pilot" and not a.pilot:
        ap.error("the pilot split is analysed only with --pilot (its output is labelled as no result)")
    return a


def main(argv: list[str] | None = None) -> int:
    from tsbench.tasks import load

    a = parse_args(argv)
    rows = [r for p in a.scores for r in csv.DictReader(open(p, newline="", encoding="utf-8"))]
    records = load(a.split, "v3")
    task_class = {t["id"]: t["class"] for t in records}
    reused = {t["id"] for t in records if t.get("study1_id")}
    try:
        out = analyse(rows, task_class, a.effort, a.k, pilot=a.pilot, accept_missing=a.accept_missing,
                      reused=reused)
    except AnalysisError as exc:
        print(f"tsbench stats families: {exc}", file=sys.stderr)
        return 2
    if a.pilot:
        print(PILOT_LABEL)
    print("tasks (from the task file): " + ", ".join(f"{k} {v}" for k, v in out["data"]["tasks"].items()))
    for cell, n in sorted(out["data"]["missing_runs"].items()):
        print(f"missing runs {cell}: {n}", file=sys.stderr)
    for old, new in out["data"]["model_ids"].items():
        print(f"model id {old} analysed as {new}", file=sys.stderr)
    if out["data"]["duplicates_dropped"]:
        print(f"{out['data']['duplicates_dropped']} repeated run row(s) counted once", file=sys.stderr)
    for line in effort_lines(out):
        print(line)
    for fam, f in out["families"].items():
        for t in f["tests"]:
            print(_line(fam, t))
    if not n_tests(out):
        print("no test had a task: nothing to report; check --scores, --split, --effort and the model ids",
              file=sys.stderr)
        return 1
    out = {"analysis": "Study 2 primary family (fixed sequence H1, H2, H3a-c)", "split": a.split,
           "settings": {"effort": a.effort, "k": a.k, "alpha": ALPHA, "seed": SEED, "n_sign": N_SIGN, "n_boot": N_BOOT,
                        "strata": {s: list(c) for s, c in STRATA.items()}, "descriptive": list(DESCRIPTIVE_CLASSES),
                        "task_set": "v3"},
           "environment": {"python": platform.python_version(), "numpy": np.__version__, "scipy": scipy.__version__},
           "inputs": [str(p) for p in a.scores], **out}
    if a.out:
        d = pathlib.Path(a.out)
        d.mkdir(parents=True, exist_ok=True)
        (d / "families.json").write_text(json.dumps(_jsonable(out), indent=1, allow_nan=False) + "\n",
                                         encoding="utf-8")
        with open(d / "families.csv", "w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=CSV_COLUMNS)
            w.writeheader()
            w.writerows(table(out))
    return 0
