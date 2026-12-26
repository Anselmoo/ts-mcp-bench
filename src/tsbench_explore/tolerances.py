"""Every recorded answer judged again with other values of the tolerance.

Data: `answer_json` and the frozen verdicts of scores.csv, the v3 tasks and references, the frozen families.csv.
Computation: the frozen scorer (`numeric.score_v3`) judges each recorded answer five times, each time with the limits
of one entry of `VARIANTS` in the task record. The frozen `families.pooled` then gives H1 and H2 for the tested tasks.

The limit of a parameter follows the rule of `tools/references/derive_v3.py`: the larger of a floor and the propagated
precision of the bands, max(floor, propagated / |value|), rounded to four decimals; a series takes the largest limit of
its members. A variant changes the floors only. Three things stay as registered:

* a Jahn-Teller task keeps its limit, which is the half width of an interval of Dq;
* an answer that is an interval is judged by the reference interval, where the scorer uses no limit;
* which parameters the bands fix. The registered rule for this (M-minima) compares a second minimum with the limit, so
  other floors could change it. `determined.csv` names each parameter for which they would.

No verdict of the study changes. The registered floors must give every frozen verdict and the frozen H1 and H2 again,
otherwise the analysis stops. The other variants were chosen after the results were known.

`propagation.csv` holds the relative error of Dq, B and C that the same errors of the bands cause, one row per fit.

Falsifier: under a variant, H1 or H2 changes its sign.
"""
from __future__ import annotations

import json
import statistics
from collections import Counter, defaultdict
from math import isclose

from tsbench.score.numeric import score_v3
from tsbench.stats.families import family_models, pooled, stratum_of, task_rates
from tsbench_explore.data import CONDITIONS, Study2
from tsbench_explore.error_stages import KINDS, answered, outcome
from tsbench_explore.record import Result

__all__ = ["REGISTERED", "VARIANTS", "limits", "rescore", "run"]

PARAMETERS = ("Dq", "B", "C")
REGISTERED = "registered"
# variant -> floors of (Dq, B, C) for calculated bands and for bands from the literature
VARIANTS: dict[str, tuple[tuple[float, ...], ...]] = {
    REGISTERED: ((0.02, 0.05, 0.10), (0.05, 0.10, 0.15)),
    "reversed": ((0.10, 0.05, 0.02), (0.15, 0.10, 0.05)),
    "2 % for all": ((0.02,) * 3,) * 2,
    "5 % for all": ((0.05,) * 3,) * 2,
    "10 % for all": ((0.10,) * 3,) * 2,
}
VERDICTS = ("verdict_dq", "verdict_b", "verdict_c", "verdicts_json")
TESTS = {"h1": "A", "h2": "B"}


def _fits(reference: dict) -> list[dict]:
    """The oracle fits of a reference record: one per member of a series, else the record itself."""
    return [f for f in reference.get("members") or [reference] if f.get("global")]


def _floors(reference: dict, variant: str) -> dict[str, float]:
    return dict(zip(PARAMETERS, VARIANTS[variant][bool(reference.get("literature"))], strict=True))


def _propagated(fit: dict, p: str) -> float | None:
    """The propagated precision of the bands relative to the value; None for a parameter that the bands leave open."""
    error = fit["propagated_abs_cm1"].get(p)
    return None if error is None or not fit["reference"].get(p) else error / abs(fit["global"][p])


def limits(task: dict, reference: dict, variant: str) -> dict[str, float | None]:
    """The relative limits of a task under a variant.

    Args:
        task (dict): the frozen v3 task record.
        reference (dict): its reference record, with the propagated precision of each fit.
        variant (str): a key of `VARIANTS`.

    Returns:
        dict[str, float | None]: limit per parameter; None where the study judges no value.
    """
    old = task["tolerance"]
    if reference["kind"] == "jahn_teller":
        return dict(old)
    floors = _floors(reference, variant)
    return {p: None if old.get(p) is None else
            round(max(floors[p], *(_propagated(f, p) or 0.0 for f in _fits(reference))), 4) for p in PARAMETERS}


def _judged(row: dict, task: dict) -> dict:
    """The columns that `outcome` reads, from the frozen scorer and the task record given."""
    answer = json.loads(row["answer_json"]) if answered(row) else None
    score = score_v3(task, answer)
    return {k: row[k] for k in ("unparseable", "answer_json", "condition")} | {
        "correct": str(bool(score["correct"])), **{v: score[v] for v in VERDICTS}}


def rescore(rows: list[dict], tasks: dict[str, dict], references: dict[str, dict], variant: str) -> list[dict]:
    """Every run judged under a variant, in the order of `rows`.

    Returns:
        list[dict]: `correct` and the verdicts as in scores.csv, with `kind` from `error_stages.outcome`.

    Raises:
        ValueError: The registered floors give another verdict than scores.csv.
    """
    changed = {i: t | {"tolerance": limits(t, references[i], variant)} for i, t in tasks.items()}
    out = [_judged(r, changed[r["task_id"]]) for r in rows]
    if variant == REGISTERED:
        other = [r["run_id"] for r, new in zip(rows, out, strict=True)
                 if any(new[k] != r[k] for k in ("correct", *VERDICTS))]
        if other:
            raise ValueError(f"{len(other)} of {len(rows)} runs do not get their frozen verdict, first {other[0]}")
    return [new | {"kind": outcome(new)} for new in out]


def _rates(rows: list[dict], judged: list[dict]) -> dict:
    """The frozen share right per model, condition and task, over the evaluable runs."""
    return task_rates([{"model": r["model"], "condition": r["condition"], "task_id": r["task_id"], "effort": "medium",
                        "k": int(r["k_index"]), "evaluable": r["evaluable"] != "False", "timeout": False,
                        "correct": new["correct"] == "True"} for r, new in zip(rows, judged, strict=True)])


def family_row(variant: str, family: str, models: list[str], tested: list[str], rates: dict) -> dict:
    """H1 and H2 of one family under a variant, with the share right per condition; differences in points."""
    row = {"variant": variant, "family": family, "n_tasks": len(tested)}
    for test, other in TESTS.items():
        t = pooled(rates, models, tested, other)
        if t["dropped"]:
            raise ValueError(f"{variant}, {family}: tasks without a rate: {t['dropped']}")
        row |= {f"{test}_pp": 100 * t["mean_diff"], f"{test}_low_pp": 100 * t["ci_low"],
                f"{test}_high_pp": 100 * t["ci_high"], f"{test}_p": t["p"]}
    return row | {f"right_{c}_percent": 100 * statistics.fmean(rates[m, c, t] for m in models for t in tested)
                  for c in CONDITIONS}


def _same_as_frozen(row: dict, frozen: list[dict]) -> None:
    """Raise ValueError when a row of the registered variant is not the primary H1 and H2 of families.csv."""
    for test in TESTS:
        old = next(r for r in frozen if r["family"] == row["family"] and r["id"] == test.upper()
                   and r["analysis"] == "primary")
        for mine, theirs, scale in (("pp", "mean_diff", 100), ("low_pp", "ci_low", 100), ("high_pp", "ci_high", 100),
                                    ("p", "p", 1)):
            if not isclose(row[f"{test}_{mine}"], scale * float(old[theirs]), rel_tol=1e-6, abs_tol=1e-6):
                raise ValueError(f"{row['family']} {test}: {theirs} is not that of families.csv")


def model_rows(variant: str, rows: list[dict], judged: list[dict], rates: dict, tested: list[str]) -> list[dict]:
    """Share right on the tested tasks (mean of the shares per task) and the kinds of all runs, per model."""
    kinds, right = Counter(), Counter()
    for r, new in zip(rows, judged, strict=True):
        kinds[r["model"], r["condition"], new["kind"]] += 1
    for (m, c, _t), share in rates.items():
        right[m, c] += share if _t in tested else 0
    return [{"variant": variant, "model": m, "condition": c, "n_tasks": len(tested),
             "right_percent": 100 * right[m, c] / len(tested), "n_runs": sum(kinds[m, c, k] for k in KINDS),
             **{f"n_{k}": kinds[m, c, k] for k in KINDS}} for m, c in sorted(right)]


def total_rows(variant: str, rows: list[dict], judged: list[dict]) -> list[dict]:
    """Kinds of all runs per condition, and the runs whose verdict differs from the frozen one."""
    out = []
    for c in CONDITIONS:
        mine = [(r["correct"] == "True", new) for r, new in zip(rows, judged, strict=True) if r["condition"] == c]
        kinds = Counter(new["kind"] for _was, new in mine)
        out.append({"variant": variant, "condition": c, "n_runs": len(mine), **{f"n_{k}": kinds[k] for k in KINDS},
                    "n_newly_right": sum(not was and new["kind"] == "right" for was, new in mine),
                    "n_newly_wrong": sum(was and new["kind"] != "right" for was, new in mine)})
    return out


def limit_rows(tasks: dict[str, dict], references: dict[str, dict]) -> list[dict]:
    """Every limit that judges a value, with its floor; `widened` where the propagated precision is the larger one."""
    out = []
    for variant in VARIANTS:
        for i, task in sorted(tasks.items()):
            kind = references[i]["kind"]
            if task["answer_schema"] == "interval_v3":
                continue
            floors = _floors(references[i], variant)
            out += [{"variant": variant, "task_id": i, "parameter": p, "kind": kind,
                     "literature": bool(references[i].get("literature")), "limit_percent": 100 * limit,
                     "floor_percent": None if kind == "jahn_teller" else 100 * floors[p],
                     "widened": kind != "jahn_teller" and limit > floors[p]}
                    for p, limit in limits(task, references[i], variant).items() if limit is not None]
    return out


def determined_rows(tasks: dict[str, dict], references: dict[str, dict], classes: dict[str, str]) -> list[dict]:
    """Parameters that the rule M-minima would call open or fixed differently under the floors of a variant.

    A parameter is open when a second minimum that fits the bands as well differs in it by more than its limit.
    """
    out = []
    for variant in VARIANTS:
        for i, task in sorted(tasks.items()):
            floors = _floors(references[i], variant)
            for f in _fits(references[i]):
                for p in task["required"]:
                    if f["propagated_abs_cm1"].get(p) is None or not f["rival_minima"]:
                        continue
                    value = f["global"][p]
                    limit = max(floors[p], f["propagated_abs_cm1"][p] / abs(value))
                    away = max(abs(r[p] - value) / abs(value) for r in f["rival_minima"])
                    if (away > limit) != (p in f["undetermined_all"]):
                        out.append({"variant": variant, "task_id": i, "parameter": p,
                                    "tested": stratum_of(classes[i]) is not None, "second_minimum_percent": 100 * away,
                                    "limit_percent": 100 * limit, "fixed_in_the_study": p not in f["undetermined_all"]})
    return out


def propagation_rows(references: dict[str, dict]) -> list[dict]:
    """Relative error of each parameter for the same errors of the bands, one row per fit that fixes Dq and B or C."""
    out = []
    for i, reference in sorted(references.items()):
        for f in _fits(reference):
            e = {p: error for p in PARAMETERS if (error := _propagated(f, p)) is not None}
            if "Dq" not in e or len(e) == 1:
                continue
            out.append({"task_id": i, "member": f["id"] if "members" in reference else None,
                        "kind": reference["kind"], "literature": bool(reference.get("literature")),
                        **{f"{p}_error_percent": 100 * e[p] if p in e else None for p in PARAMETERS},
                        **{f"{p}_over_Dq": e[p] / e["Dq"] if p in e else None for p in ("B", "C")}})
    return out


def propagation_summary(rows: list[dict]) -> list[dict]:
    """Median and range of B/Dq and C/Dq over three sets of fits: all, those that fix all three parameters, and of these
    the ones of tasks with one value per parameter (no interval, no series)."""
    three = [r for r in rows if None not in (r["B_over_Dq"], r["C_over_Dq"])]
    single = [r for r in three if r["kind"] in ("fit", "spurious")]
    out = []
    for fits, sel in (("all", rows), ("Dq, B and C fixed", three), ("Dq, B and C fixed, one value each", single)):
        for p in ("B", "C"):
            x = [r[f"{p}_over_Dq"] for r in sel if r[f"{p}_over_Dq"] is not None]
            out.append({"fits": fits, "ratio": f"{p}/Dq", "n_fits": len(x), "median": statistics.median(x),
                        "smallest": min(x), "largest": max(x), "n_above_1": sum(v > 1 for v in x)})
    return out


def run(study: Study2) -> Result:
    tasks, references = study.tasks(), study.references()
    classes = {r["task_id"]: r["class"] for r in study.rows}
    tested = sorted(t for t, c in classes.items() if stratum_of(c))
    families = family_models(sorted({r["model"] for r in study.rows}))
    frozen, tables = study.families(), defaultdict(list)
    for variant, (calculated, literature) in VARIANTS.items():
        judged = rescore(study.rows, tasks, references, variant)
        rates = _rates(study.rows, judged)
        tables["variants"].append({"variant": variant, **{
            f"{p}_{name}_percent": 100 * v for name, floors in (("calculated", calculated), ("literature", literature))
            for p, v in zip(PARAMETERS, floors, strict=True)}})
        for family, models in families.items():
            row = family_row(variant, family, models, tested, rates)
            if variant == REGISTERED:
                _same_as_frozen(row, frozen)
            tables["by_family"].append(row)
        tables["by_model"] += model_rows(variant, study.rows, judged, rates, tested)
        tables["totals"] += total_rows(variant, study.rows, judged)
    tables["limits"] = limit_rows(tasks, references)
    tables["determined"] = determined_rows(tasks, references, classes)
    tables["propagation"] = propagation_rows(references)
    tables["propagation_summary"] = propagation_summary(tables["propagation"])
    return Result(
        name="tolerances",
        question="Do the results depend on the limits for Dq, B and C?",
        tables={f"{k}.csv": (list(rows[0]), rows) for k, rows in tables.items()},
        notes=["The verdicts of the study are unchanged.", "Post hoc: the variants were chosen after the results."],
    )
