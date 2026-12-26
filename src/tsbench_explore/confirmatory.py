"""The preregistered results and the conduct of the study, arranged as tables for the Supporting Information.

Data: the frozen output of `tsbench stats families` (families.csv and families.json of each family), the manifests of
every invocation, the v3 task and reference records, and the last event of the runs that are not evaluable. Every
frozen file is compared with results/study-2/runs.sha256 before it is read.

Computation: none beyond arranging, except `model_refit.csv`. Differences, intervals and rates are multiplied by 100,
and the interval of the mixed model is written on the scale of the odds ratio. No other p value, interval or estimate is
computed anew, and one the frozen analysis does not give stays empty.

`model_refit.csv` is a post hoc refit. The registered fit of the mixed model did not converge for the Claude family,
because its optimizer (BFGS from zero) leaves the region where the likelihood can be computed. The refit minimizes the
same frozen likelihood with L-BFGS-B from three starts, and all three reach the same optimum. The registered outcome
stays in `model_check.csv` as it is.

 The wording of what was
planned follows the deposited protocol (doi:10.5281/zenodo.24841401).

Two things are inferred, and the tables say so: the start of a resumed invocation is the time stamp in the name of the
manifest it moved aside, because `start_time_utc` always holds the start of the first invocation; and in
`deviations.csv` the column `inferred` names what the files do not state themselves.
"""
from __future__ import annotations

import csv
import json
import pathlib
from collections import Counter
from datetime import datetime
from math import exp

from tsbench.stats import glmm
from tsbench_explore.data import CONDITIONS, FAMILIES, Study2, redacted, sha256_file
from tsbench_explore.record import Result

__all__ = ["run"]

REPO = pathlib.Path(__file__).resolve().parents[2]
LITERATURE = REPO / "src" / "tsbench" / "data" / "literature"
SOURCES = pathlib.Path(__file__).with_name("sources.json")
PARAMETERS = ("Dq", "B", "C")

COMPARISONS = {"C-A": "server against no tools", "C-B": "server against shell", "B-A": "shell against no tools"}
STRATA = {"pooled": "all tested tasks", "S1": "S1: anchors and literature spectra",
          "S2": "S2: full spectra and spin crossover", "S3": "S3: intervals and series",
          "K5": "K5: undetermined parameters (descriptive)"}
ANALYSES = {"primary": "primary", "sensitivity: timeouts missing": "sensitivity: timeouts as missing",
            "secondary": "secondary", "secondary: estimate by task origin": "secondary: by task origin"}
ORIGINS = {"reused from Study 1": "reused", "new": "new"}
REFIT = "post hoc refit, the registered fit did not converge"
STOPS = {"quota_exhausted": "quota of the gateway used up", "api_errors": "three API errors in a row"}


def percent(value: str | float | None) -> float | None:
    """A share or a difference of shares times 100; None for an empty cell."""
    return None if value in ("", None) else 100 * float(value)


def _number(cell: str) -> float | None:
    return float(cell) if cell else None


def frozen_json(study: Study2, rel: str) -> dict:
    """The JSON file `rel` of the confirmatory folder, after its sha256 matched results/study-2/runs.sha256, directly or
    through the log of the placeholders (REDACTIONS.csv).

    Args:
        study: The loaded study; the file is added to its inputs, so it appears in the provenance.
        rel: Path relative to the confirmatory folder.

    Raises:
        ValueError: The file is not the listed one.
    """
    listed = (REPO / "results" / "study-2" / "runs.sha256").read_text(encoding="utf-8").splitlines()
    expected = {name: digest for digest, name in (line.split(maxsplit=1) for line in listed if line)}
    got = sha256_file(study.root / rel)
    published = expected.get(f"runs/study2/confirmatory/{rel}")
    if got != published and redacted().get(rel) != (got, published):
        raise ValueError(f"{rel}: differs from runs.sha256")
    study.inputs[rel] = got
    return json.loads((study.root / rel).read_text(encoding="utf-8"))


def comparison_rows(frozen: list[dict]) -> list[dict]:
    """Every row of families.csv with readable names; differences and intervals in percentage points."""
    out = []
    for r in frozen:
        by_origin = r["scope"] in ORIGINS
        out.append({
            "family": r["family"], "analysis": ANALYSES[r["analysis"]], "test": r["id"],
            "comparison": COMPARISONS[r["contrast"]],
            "tasks": f"{ORIGINS[r['scope']]} tasks" if by_origin else STRATA[r["scope"]],
            "model": "all three" if r["model"] == "pooled" else r["model"], "n_tasks": int(r["n_tasks"]),
            "difference_pp": percent(r["mean_diff"]), "ci_low_pp": percent(r["ci_low"]),
            "ci_high_pp": percent(r["ci_high"]), "p": _number(r["p"]), "p_holm": _number(r["p_holm"]),
            "status": r["status"]})
    return out


def origin_rows(tests: list[dict]) -> list[dict]:
    """H1 and H2 split by the origin of the task, with intervals only, as planned."""
    keep = ("family", "test", "comparison", "tasks", "n_tasks", "difference_pp", "ci_low_pp", "ci_high_pp")
    return [{k: r[k] for k in keep} for r in tests if r["analysis"] == "secondary: by task origin"]


def model_check_rows(family: str, check: dict) -> list[dict]:
    """The logistic mixed model of one family, one row for H1 and one for H2.

    The interval of the odds ratio is the exponential of the frozen interval on the log-odds scale. A model that did
    not converge has empty estimates and the reason as recorded.
    """
    rows = []
    for test, contrast in (("H1", "C-A"), ("H2", "C-B")):
        c = check[test]
        rows.append({
            "family": family, "test": test, "comparison": COMPARISONS[contrast], "n_tasks": check["n_tasks"],
            "n_runs": check["n_runs"], "converged": check["converged"], "log_odds": c["estimate"], "se": c["se"],
            "odds_ratio": c["odds_ratio"], "or_ci_low": None if c["ci_low"] is None else exp(c["ci_low"]),
            "or_ci_high": None if c["ci_high"] is None else exp(c["ci_high"]), "p": c["p"],
            "why_no_estimate": c["reason"]})
    return rows


def refit_rows(family: str, rows: list[dict]) -> list[dict]:
    """The mixed model of `tsbench.stats.glmm` fitted with another optimizer, one row for H1 and one for H2.

    Args:
        family (str): name of the family.
        rows (list[dict]): its runs from scores.csv; those on the tested tasks that are evaluable enter.

    Returns:
        list[dict]: odds ratio with 95 % Wald interval and p, the negative log likelihood, the largest gradient and the
        spread of the likelihood over the starts.

    Raises:
        ValueError: The starts do not reach the same optimum, or the gradient there is not zero.
    """
    import numpy as np
    from scipy import optimize

    counts: dict[tuple, list[int]] = {}
    for r in rows:
        if r["class"] != "K5_undetermined" and r["evaluable"] != "False":
            c = counts.setdefault((r["task_id"], (r["condition"], r["model"])), [0, 0])
            c[0] += r["correct"] == "True"
            c[1] += 1
    models = sorted({m for _t, (_c, m) in counts})
    cells = [(c, m) for c in CONDITIONS for m in models]
    tasks, s, n = glmm._setup(counts, cells)
    logits = np.log((s.sum(axis=0) + 0.5) / (n.sum(axis=0) - s.sum(axis=0) + 0.5))
    starts = (np.zeros(len(cells) + 1), np.append(logits, 0.0),
              np.random.default_rng(1).normal(0, 1, len(cells) + 1))
    found = [optimize.minimize(glmm.neg_loglik, x, args=(s, n), jac=True, method="L-BFGS-B",
                               options={"maxiter": 5000, "ftol": 1e-15, "gtol": 1e-8}) for x in starts]
    best = min(found, key=lambda f: f.fun)
    gradient = float(np.abs(glmm.neg_loglik(best.x, s, n)[1]).max())
    spread = float(max(f.fun for f in found) - best.fun)
    if gradient > 1e-4 or spread > 1e-6:
        raise ValueError(f"{family}: no common optimum, gradient {gradient}, spread {spread}")
    model = {"cells": cells, "beta": best.x[:-1], "cov": np.linalg.inv(glmm._hessian(best.x, s, n)), "separated": [],
             "converged": True}
    out = []
    for test, other in (("H1", "A"), ("H2", "B")):
        weights = {(c, m): sign / len(models) for c, sign in (("C", 1), (other, -1)) for m in models}
        c = glmm.contrast(model, weights)
        out.append({
            "family": family, "test": test, "comparison": COMPARISONS[f"C-{other}"], "n_tasks": len(tasks),
            "n_runs": int(n.sum()), "odds_ratio": c["odds_ratio"], "or_ci_low": exp(c["ci_low"]),
            "or_ci_high": exp(c["ci_high"]), "p": c["p"], "neg_log_likelihood": round(float(best.fun), 6),
            "largest_gradient_below": 1e-4, "n_starts": len(starts), "note": REFIT})
    return out


def rate_rows(family: str, descriptive: dict) -> list[dict]:
    """The descriptive rates of one family: per group, then the run counts over all 53 tasks.

    `accuracy_task_mean_percent` is given for K5 only and the rows over all tasks hold counts only, because the frozen
    analysis reports no more. `n_judged` is the base
    of the false abstentions: runs whose task fixes a parameter.
    """
    task_mean = {(r["model"], r["condition"]): r["mean_task_rate"] for r in descriptive["k5"]}
    rows = [{
        "family": family, "group": STRATA[r["group"]], "model": r["model"], "condition": r["condition"],
        "n_evaluable": r["n_runs"], "n_right": r["n_correct"], "accuracy_percent": percent(r["accuracy"]),
        "accuracy_task_mean_percent": percent(task_mean[r["model"], r["condition"]]) if r["group"] == "K5" else None,
        "n_confident_error": r["n_confident_error"], "confident_error_percent": percent(r["confident_error_rate"]),
        "n_judged": r["n_judged"], "n_false_abstention": r["n_false_abstention"],
        "false_abstention_percent": percent(r["false_abstention_rate"]), "n_timeout": r["n_timeout"],
    } for r in sorted(descriptive["error_rates"], key=lambda r: list(STRATA).index(r["group"]))]
    return rows + [{
        "family": family, "group": "all 53 tasks", "model": r["model"], "condition": r["condition"],
        "n_runs": r["n_runs"], "n_not_evaluable": r["n_not_evaluable"], "n_evaluable": r["n_evaluable"],
        "n_timeout": r["n_timeout"], "timeout_percent": percent(r["timeout_share"])} for r in descriptive["runs"]]


def _bands(values: list[float], labels: list[str] | None) -> str:
    """Bands in the order of the prompt, each with the label the reference fit used."""
    if labels is None:
        return "; ".join(f"{v:g}" for v in values)
    return "; ".join(f"{v:g} ({x})" for v, x in zip(values, labels, strict=True))


def _parameter(task: dict, p: str) -> dict:
    """Reference and accepted range of one parameter.

    A task that asks for an interval is judged by its reference interval, all others by the relative tolerance. A
    series holds one value per member in the cell.
    """
    interval = task.get("reference_interval", {}).get(p, {})
    series = [f"{m['id']}: {m[p]:g}" for m in task.get("reference_series", []) if m[p] is not None]
    return {p: "; ".join(series) or task["reference"][p],
            f"{p}_tolerance_percent": None if interval else percent(task["tolerance"][p]),
            f"{p}_low": interval.get("low"), f"{p}_high": interval.get("high")}


def compilation(study: Study2) -> list[dict]:
    """The rows of the literature tables of the task set: system, bands and the source they record."""
    out = []
    for path in sorted(LITERATURE.glob("*.csv")):
        study.inputs[f"tsbench/data/literature/{path.name}"] = sha256_file(path)
        with path.open(newline="", encoding="utf-8") as fh:
            out += [{"system": r["system"], "bands": {r[f"band{i}_cm-1"] for i in range(1, 5)}, "source": r["source"]}
                    for r in csv.DictReader(fh)]
    return out


def task_row(task: dict, reference: dict, literature: list[dict]) -> dict:
    """One task of the confirmatory set.

    Args:
        task: The frozen v3 task record.
        reference: The frozen v3 reference record, which holds the bands of a series by member.
        literature: The result of `compilation`.

    Returns:
        The row. `literature_source` is the text after "observed, " in `band_source` and is empty for every other
        kind of band; `compilation_source` is filled only when a literature table lists the same system with all bands
        of the task.
    """
    kind, _, source = task["band_source"].partition(", ")
    observed = kind == "observed"
    members = reference.get("members", []) if "reference_series" in task else []
    bands = " | ".join(f"{m['id']}: {_bands(m['bands_cm1'], m['band_rules'])}" for m in members)
    same = {r["source"] for r in literature
            if r["system"] == task["system"] and {f"{b:g}" for b in task["bands_cm1"]} <= r["bands"]}
    row = {
        "task_id": task["id"], "class": task["class"], "tested": task["class"] != "K5_undetermined",
        "d_count": task["d_count"], "geometry": task["geometry"], "spin_state": task["spin_state"],
        "system": task["system"] or "; ".join(m["system"] for m in members),
        "bands_cm-1": bands or _bands(task["bands_cm1"], task["band_labels"]),
        "band_uncertainty_cm-1": "; ".join(f"{s:g}" for s in task.get("sigma_cm1") or []),
        "C_over_B_given": task["C_given"], "required": " ".join(task["required"]),
        "undetermined": " ".join(task["undetermined"]), "out_of_scope": task["expect_out_of_scope"]}
    for p in PARAMETERS:
        row |= _parameter(task, p)
    return row | {
        "order_by": task.get("rank_by"), "origin": "reused" if task["study1_id"] else "new",
        "study1_id": task["study1_id"],
        "bands_from": ("observed" if observed else "calculated" if kind.startswith("synthetic")
                       else "generated from a template"),
        "literature_source": source if observed else "", "compilation_source": "; ".join(sorted(same))}


def reference_rows(tasks: list[dict], sources: list[dict]) -> list[dict]:
    """One row per literature source, with the tasks whose observed bands come from it.

    Args:
        tasks: Rows of `task_row`.
        sources: The records of `sources.json`; tasks by short id (`K2-01`), or `compilation` for the paper that
            lists the originals.

    Returns:
        The rows. Raises ValueError when a task with observed bands has no source, or a source names another task.
    """
    observed = {_short(t["task_id"]) for t in tasks if t["bands_from"] == "observed"}
    named = {t for s in sources for t in s["tasks"]} - {"compilation"}
    if observed != named:
        raise ValueError(f"tasks and sources.json disagree on {sorted(observed ^ named)}")
    return [{**s, "authors": "; ".join(s["authors"]), "tasks": " ".join(s["tasks"])} for s in sources]


def _short(task_id: str) -> str:
    return f"{task_id[5:7]}-{task_id[-2:]}"


def _stamp(name: str) -> str:
    """The UTC time in a file name such as MANIFEST.prev-20261206T072822350577Z.json."""
    return datetime.strptime(name.partition("-")[2][:15], "%Y%m%dT%H%M%S").isoformat() + "+00:00"


def invocation_rows(family: str, manifests: list[tuple[str, dict]]) -> list[dict]:
    """One row per invocation of a family.

    Args:
        family: Name of the family.
        manifests: File name and content of the manifests in the order of the invocations, the final one last.

    Returns:
        The rows. `n_executed` counts runs that ended in this invocation, so a run executed again counts in both.
        `counts` holds one `not_run_*` entry per cause; together they are the runs left for the next invocation.
    """
    rows = []
    for i, (name, m) in enumerate(manifests):
        stop, counts = m["stop"] or {}, m["counts"]
        rows.append({
            "family": family, "invocation": i + 1,
            "start_utc": _stamp(manifests[i - 1][0]) if i else m["start_time_utc"],
            "start_inferred_from_file_name": bool(i), "end_utc": m["end_time_utc"],
            "n_executed": counts["done"], "n_rate_limited": counts["rate_limited"],
            "n_left": sum(v for k, v in counts.items() if k.startswith("not_run")),
            "stop_reason": stop.get("reason") or "none, end of the plan reached", "stop_scope": stop.get("scope"),
            "manifest": name})
    return rows


def _failure(study: Study2, row: dict) -> str:
    """Why a run is not evaluable: the recorded reason and what its last event says, without links and ids."""
    last = study.transcript(row).result
    if last is None:
        return row["not_evaluable_reason"]
    said = last["result"].splitlines()[0].split(" (")[0]
    return f"{row['not_evaluable_reason']}: {said} (stop reason: {last['stop_reason']})"


def conduct_rows(study: Study2, family: str, summary: dict, failures: dict[str, str]) -> list[dict]:
    """One row per model: runs, reruns by cause, invocations, model ids and pinned versions.

    Args:
        study: The loaded study.
        family: Name of the family.
        summary: families.json of the family.
        failures: Reason per run id of the runs that are not evaluable.
    """
    m = study.manifests[family]
    n_invocations = 1 + len(list((study.root / family).glob("MANIFEST.prev-*.json")))
    rows = []
    for model in m["models_requested"]:
        runs = [r for r in study.rows if r["model"] == model]
        counted = [r for r in summary["descriptive"]["runs"] if r["model"] == model]
        reruns = sum((Counter(c) for c in m["reruns"].get(model, {}).values()), Counter())
        reported = {i for ids in m["reported_models"][model].values() for i in ids}
        bad = Counter(failures[r["run_id"]] for r in runs if r["evaluable"] == "False")
        rows.append({
            "family": family, "model": model, "n_planned": m["counts"]["planned"] // len(m["models_requested"]),
            "n_present": len(runs), "n_evaluable": sum(r["n_evaluable"] for r in counted),
            "n_not_evaluable": sum(bad.values()),
            "why_not_evaluable": "; ".join(f"{n} x {why}" for why, n in bad.items()),
            "n_timeout": sum(r["n_timeout"] for r in counted), "n_rerun_api_error": reruns.pop("api_error", 0),
            "n_rerun_rate_limited": reruns.pop("rate_limited", 0), "n_rerun_other": sum(reruns.values()),
            "n_invocations_of_family": n_invocations, "model_id_reported": " ".join(sorted(reported)),
            "effort_requested": summary["data"]["effort"], "effort_sent": summary["data"]["effort_sent"][model],
            "claude_cli": m["claude_version"]["real"].split()[0], "tanabesugano": m["tanabesugano_version"],
            "python": m["python_version"].split()[0], "shell_python": m["b_stack"]["python"],
            **{f"shell_{p}": m["b_stack"]["packages"][p] for p in ("numpy", "scipy", "sympy", "matplotlib")},
            "code_commit": m["git_commit"], "n_pin_drift": len(m["pin_drift"])})
    return rows


def deviation_rows(invocations: list[dict], checks: list[dict], summaries: dict[str, dict],
                   failures: dict[str, str], refits: list[dict]) -> list[dict]:
    """What the protocol fixed and what happened, for the four points where the two differ or a result is missing.

    Raises:
        ValueError: The data do not show what a row states (an arm C_named, a converged Claude model).
    """
    if any(s["exploratory"]["c_named"] for s in summaries.values()):
        raise ValueError("families.json holds an arm C_named")
    claude = next(r for r in checks if r["family"] == "claude")
    if claude["converged"]:
        raise ValueError("the model check of the Claude family converged")
    again = "; ".join(f"{r['test']} odds ratio {r['odds_ratio']:.1f} [{r['or_ci_low']:.1f}, {r['or_ci_high']:.1f}], "
                      + (f"p = {r['p']:.3f}" if r["p"] >= 0.001 else "p < 0.001") for r in refits)
    per_family = {f: [r for r in invocations if r["family"] == f] for f in FAMILIES}
    opened = per_family["open"]
    stops = Counter(r["stop_reason"] for r in opened if r["stop_reason"] in STOPS)
    columns = ("item", "protocol_section", "protocol", "what_happened", "reason", "date_decided", "source", "inferred")
    rows = [
        ("Exploratory arm C_named", "8",
         "After the confirmatory runs, condition C again with one changed sentence in the system prompt: 29 tasks, "
         "three Claude models, three repeats, 261 runs. It belongs to no hypothesis.",
         "Not run. The run planner does not accept this arm, which was noticed on 2026-12-22, after the main results "
         "were known. The frozen analysis holds no result for it.",
         "to be decided by the author", "to be decided by the author", "families.json: exploratory.c_named is empty",
         "That the arm was not run follows from the absence of runs and results."),
        ("Resumes of the open-weight family", "7",
         "Each run set is resumed once.",
         f"The open-weight family was resumed {len(opened) - 1} times, the Claude family "
         f"{len(per_family['claude']) - 1} time. No planned run was left out.",
         "Ends of the interrupted invocations: " + "; ".join(f"{n} x {STOPS[k]}" for k, n in stops.items()) + ".",
         f"not recorded in the manifests; the second resume started {opened[2]['start_utc'][:10]}",
         "MANIFEST.json and MANIFEST.prev-*.json of both families",
         "That the stops are the reason for the further resumes; the start of each resume (from file names)."),
        ("Model-based check of H1 and H2, Claude family", "5",
         "A logistic mixed model per family as a secondary, model-based check of H1 and H2.",
         f"The fit for the Claude family ({claude['n_runs']} runs, {claude['n_tasks']} tasks) gives no estimate; the "
         f"fit for the open-weight family converged. Post hoc refit, the registered fit did not converge: {again}.",
         f"{claude['why_no_estimate']}; the refit minimizes the same likelihood with another optimizer",
         "no decision; outcome of the planned analysis",
         "families.json: secondary.model_check; model_refit.csv", ""),
        ("Runs that are not evaluable", "7",
         "Runs that end in an API error are not evaluable; what is missing after the resume is listed.",
         f"{len(failures)} runs of the Claude family stayed without an answer after the resume: "
         + ", ".join(sorted(failures)) + ".",
         "; ".join(sorted(set(failures.values()))), "no decision; rule of the protocol",
         "scores.csv and the last event of the transcripts", ""),
    ]
    return [dict(zip(columns, r, strict=True)) for r in rows]


def _table(rows: list[dict]) -> tuple[list[str], list[dict]]:
    return list(dict.fromkeys(k for r in rows for k in r)), rows


def run(study: Study2) -> Result:
    tests = comparison_rows(study.families())
    summaries = {f: frozen_json(study, f"families-{f}/families.json") for f in FAMILIES}
    checks = [r for f in FAMILIES for r in model_check_rows(f, summaries[f]["secondary"]["model_check"])]
    refits = refit_rows("claude", [r for r in study.rows if r["family"] == "claude"])
    invocations = []
    for f in FAMILIES:
        earlier = sorted(p.name for p in (study.root / f).glob("MANIFEST.prev-*.json"))
        read = [(name, frozen_json(study, f"{f}/{name}")) for name in (*earlier, "MANIFEST.json")]
        invocations += invocation_rows(f, read)
    failures = {r["run_id"]: _failure(study, r) for r in study.rows if r["evaluable"] == "False"}
    references, literature = study.references(), compilation(study)
    tasks = [task_row(t, references[i], literature) for i, t in sorted(study.tasks().items())]
    study.inputs["tsbench_explore/sources.json"] = sha256_file(SOURCES)
    sources = json.loads(SOURCES.read_text(encoding="utf-8"))["sources"]
    tables = {
        "tests.csv": tests,
        "model_check.csv": checks,
        "model_refit.csv": refits,
        "origin.csv": origin_rows(tests),
        "rates.csv": [r for f in FAMILIES for r in rate_rows(f, summaries[f]["descriptive"])],
        "tasks.csv": tasks,
        "references.csv": reference_rows(tasks, sources),
        "conduct.csv": [r for f in FAMILIES for r in conduct_rows(study, f, summaries[f], failures)],
        "invocations.csv": invocations,
        "deviations.csv": deviation_rows(invocations, checks, summaries, failures, refits),
    }
    return Result(
        name="confirmatory",
        question="What did the preregistered analysis give, on which tasks, and how were the runs conducted?",
        tables={name: _table(rows) for name, rows in tables.items()},
        status="preregistered results, read from the frozen files and arranged; model_refit.csv is a post hoc refit",
        notes=["Differences, intervals and rates are the frozen values times 100.",
               "Reason and date of the arm that was not run are left to the author."],
    )
