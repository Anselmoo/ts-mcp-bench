"""Do the statements of the five main figures hold under other reasonable rules of ours?

Only the rules we chose after the study are varied. The preregistered rules (the 44 tested tasks, H1 to H3, the
strata) and the frozen verdicts and tolerances of the scorer stay as they are: varying them would be a new test or a
rescoring. For the preregistered tests the table repeats the sensitivity analysis that the plan itself ran
(`families.csv`) and adds counts of tasks, without new intervals or p values. Every rule and every criterion below was
written down before any alternative was computed. Every combination is reported, also those under which a statement
fails; the first of each list is the rule of the figure.

Figure 1, typical spectrum (`typical_spectrum`, outcome rule of `error_stages`).
    Statements: (a) few calculation errors with the server: holds when the runs with a calculation error under the
    server reach a quarter of the number without tools at most; (b) judgment errors lead: holds when more runs under the
    server have one than a calculation error.
    Rules: a run with both a calculation and a judgment error counts as calculation, as judgment, or as a group of
    its own ("both", counted in neither); a judgment that the tools do not cover the problem (`SCOPE`) is a judgment
    error or a group of its own; a parameter left empty is a judgment error, or makes the run "no answer";
    answers rejected only for their form are wrong, or are judged by value; all 53 tasks or the 44 tested ones.
    The choice of the spectrum itself is varied as in `typical_spectrum` (36 rules), one row per rule; `first.csv`
    counts how often each spectrum comes first.

Figure 2, effect sizes (`effect_sizes`). Statement: the server beats no tools and the shell in both families.
    Not varied. Holds when the mean difference is above zero. Shown: the frozen sensitivity and secondary rows of the
    plan (estimates by task origin: reused from Study 1 or new), and how many of the 44 tasks have a higher, equal or
    lower share right with the server (descriptive, no test); the same with the answers rejected only for their form
    judged by value; the mean difference with one model left out (descriptive).

Figure 3, task map (`task_map`). Statement: tasks with level names are harder: holds when their share right
    under the server is below that of the others.
    Rules: right means a run, the majority of the three repeats of a model, or all three; both families, or one;
    answers rejected only for their form are wrong, or judged by value; all 53 tasks or the 44 tested ones.
    The drawn diagrams assume C/B = 4.5; with 4.0 and 5.0 the table counts the tasks that change their side of the
    spin crossover.

Figure 4, nickel (`named_levels`), and every spectrum on which the comparison is defined (`other_cases`).
    Statements: on the nickel spectrum, naming goes with right answers: holds when the share right is higher with names;
    on the other spectra, naming is never worse: holds when no spectrum is "lower".
    Rules: a run named the levels when any fit call, its first, or its last carries a name for every band, or when any
    call carries at least one name; right is the verdict, or Dq and B within tolerance, or the verdict with answers
    rejected only for their form judged by value; a spectrum counts when both groups have at least 2, 3 or 5 runs.

Figure 5, two solutions (`second_solution`). Statements: the spectrum of K4-08 has a second solution; no answer that
    matches it, and no run that names both, is scored right: holds for every rule under which a second solution is
    found. Rules: a solution puts all bands within 5, 10 or 20 cm-1; an answer matches a solution within 1, 2, 3, 5 or
    10 % in Dq, B and C; a reason names a value within 0.5, 1 or 2 %.

The rule of each figure must reproduce the numbers of that figure, or the analysis stops.

Falsifier: a statement of a main figure fails under a reasonable rule of this list.
"""

from __future__ import annotations

import itertools
from collections import Counter
from statistics import mean

from tsbench_explore import effect_sizes, other_cases, second_solution, task_map, typical_spectrum
from tsbench_explore.data import CONDITIONS, FAMILIES, Study2
from tsbench_explore.error_stages import outcome
from tsbench_explore.fits import FIT_TOOL
from tsbench_explore.levels import levels
from tsbench_explore.named_levels import TASK as NICKEL
from tsbench_explore.record import Result
from tsbench_explore.rejected_answers import rejected

__all__ = ["run"]

TESTED = "K5_undetermined"  # the class left out of the tested set
BOTH = ("calculation", "judgment", "own group")
SCOPES = ("judgment", "own group")
EMPTY = ("judgment", "no answer")
FORMS = ("wrong", "by value")
TASKS = (53, 44)
UNITS = ("run", "majority of 3", "all 3")
SCOPE_FAMILIES = ("both", "claude", "open")
NAMED = ("any call", "first call", "last call", "one name in any call")
RIGHT = ("verdict", "Dq and B", "verdict, form by value")
AT_LEAST = (3, 2, 5)
WITHIN = (10.0, 5.0, 20.0)
NEAR = (0.03, 0.01, 0.02, 0.05, 0.10)
SAYS = (0.01, 0.005, 0.02)
RATIOS = (4.5, 4.0, 5.0)


def _cleaned(study: Study2, rows: list[dict], tasks: dict) -> dict[str, dict]:
    """run id -> the row as the frozen scorer judges its last submission, for answers rejected for their form."""
    out = {}
    for r in rows:
        if r["unparseable"] != "True":
            continue
        got = rejected(study, r, tasks[r["task_id"]])
        if got is None or got["answer"] is None:
            continue
        s = got["score"]
        out[r["run_id"]] = {
            "correct": str(bool(s["correct"])),
            "unparseable": "False",
            "condition": r["condition"],
            "answer_json": "{}",
            "verdicts_json": "",
            **{f"verdict_{p}": s[f"verdict_{p}"] for p in ("dq", "b", "c")},
        }
    return out


def _holds(*ok: bool) -> bool:
    return all(ok)


def _figure_1(study: Study2, cleaned: dict) -> list[dict]:
    out = []
    for both, scope, empty, form, n_tasks in itertools.product(BOTH, SCOPES, EMPTY, FORMS, TASKS):
        n = Counter()
        for r in study.rows:
            if n_tasks == 44 and r["class"] == TESTED:
                continue
            row = cleaned.get(r["run_id"], r) if form == "by value" else r
            n[r["condition"], outcome(row, both, scope, empty)] += 1
        rule = f"both: {both}; out of scope: {scope}; missing: {empty}; form: {form}; tasks: {n_tasks}"
        values = {f"calculation_{c}": n[c, "calculation"] for c in CONDITIONS} | {
            "judgment_C": n["C", "judgment"], "both_C": n["C", "both"], "tool_scope_C": n["C", "tool scope"]}
        out += [
            {"figure": 1, "statement": "few calculation errors with the server", "rule": rule,
             "default": (both, scope, empty, form, n_tasks) == (BOTH[0], SCOPES[0], EMPTY[0], FORMS[0], 53),
             **values, "holds": _holds(4 * n["C", "calculation"] <= n["A", "calculation"])},
            {"figure": 1, "statement": "judgment errors lead with the server", "rule": rule,
             "default": (both, scope, empty, form, n_tasks) == (BOTH[0], SCOPES[0], EMPTY[0], FORMS[0], 53),
             **values, "holds": _holds(n["C", "judgment"] > n["C", "calculation"])},
        ]
    return out


def _share(rows: list[dict], right) -> dict[tuple, float]:
    """(model, condition, task) -> share right."""
    cells: dict[tuple, list[bool]] = {}
    for r in rows:
        if r["evaluable"] != "False":
            cells.setdefault((r["model"], r["condition"], r["task_id"]), []).append(right(r))
    return {k: mean(v) for k, v in cells.items()}


def _figure_2(study: Study2, cleaned: dict) -> list[dict]:
    family = {r["model"]: r["family"] for r in study.rows}
    tested = [r for r in study.rows if r["class"] in effect_sizes.STRATA]
    frozen = study.families()
    out = []
    for form in FORMS:
        def right(r, form=form):
            return (cleaned.get(r["run_id"], r) if form == "by value" else r)["correct"] == "True"

        share = _share(tested, right)
        ids = sorted({r["task_id"] for r in tested})
        for f, (name, other) in itertools.product(FAMILIES, (("H1", "A"), ("H2", "B"))):
            members = [m for m in family if family[m] == f]
            per_task = [mean(share[m, "C", t] - share[m, other, t] for m in members) for t in ids]
            pooled = mean(per_task)
            if form == "wrong":
                t = next(x for x in frozen if (x["family"], x["analysis"], x["id"]) == (f, "primary", name))
                if abs(pooled - float(t["mean_diff"])) > 1e-9:
                    raise ValueError(f"{f} {name}: {pooled} differs from families.csv")
            out.append({
                "figure": 2, "statement": f"{f}: server beats {'no tools' if other == 'A' else 'the shell'}",
                "rule": f"form: {form}; left out: none", "default": form == "wrong", "mean_diff": pooled,
                "n_tasks_higher": sum(x > 0 for x in per_task), "n_tasks_equal": sum(x == 0 for x in per_task),
                "n_tasks_lower": sum(x < 0 for x in per_task), "holds": pooled > 0})
            for left_out in members:
                rest = [m for m in members if m != left_out]
                d = mean(mean(share[m, "C", t] - share[m, other, t] for m in rest) for t in ids)
                out.append({
                    "figure": 2, "statement": f"{f}: server beats {'no tools' if other == 'A' else 'the shell'}",
                    "rule": f"form: {form}; left out: {left_out}", "default": False, "mean_diff": d, "holds": d > 0})
    for t in frozen:
        if t["analysis"] != "primary" and t["id"] in ("H1", "H2"):
            origin = f", tasks {t['scope']}" if "origin" in t["analysis"] else ""
            out.append({
                "figure": 2, "statement": f"{t['family']}: server beats "
                f"{'no tools' if t['id'] == 'H1' else 'the shell'}",
                "rule": f"preregistered: {t['analysis']}{origin}", "default": False, "mean_diff": float(t["mean_diff"]),
                "ci_low": float(t["ci_low"]), "ci_high": float(t["ci_high"]), "holds": float(t["mean_diff"]) > 0})
    return out


def _figure_3(study: Study2, cleaned: dict, tasks: dict) -> list[dict]:
    names = {i for i, t in tasks.items() if t["package_210"].get("needs_oracle_assignment")}
    out = []
    for unit, fam, form, n_tasks in itertools.product(UNITS, SCOPE_FAMILIES, FORMS, TASKS):
        cells: dict[tuple, list[bool]] = {}
        for r in study.rows:
            if r["condition"] != "C" or fam not in ("both", r["family"]) or (n_tasks == 44 and r["class"] == TESTED):
                continue
            row = cleaned.get(r["run_id"], r) if form == "by value" else r
            cells.setdefault((r["task_id"], r["model"]), []).append(row["correct"] == "True")
        rights = Counter()
        for (i, _m), v in cells.items():
            units = v if unit == "run" else [sum(v) >= 2] if unit == "majority of 3" else [all(v)]
            rights[i in names, "n"] += len(units)
            rights[i in names, "right"] += sum(units)
        a, b = (rights[x, "right"] / rights[x, "n"] for x in (True, False))
        default = (unit, fam, form, n_tasks) == (UNITS[0], "both", FORMS[0], 53)
        if default and (rights[True, "right"], rights[True, "n"]) != (153, 234):
            raise ValueError("the default rule does not give the 153 of 234 of task_map")
        out.append({
            "figure": 3, "statement": "tasks with level names are harder",
            "rule": f"right: {unit}; family: {fam}; form: {form}; tasks: {n_tasks}", "default": default,
            "n_right_names": rights[True, "right"], "n_names": rights[True, "n"],
            "n_right_other": rights[False, "right"], "n_other": rights[False, "n"],
            "share_names": a, "share_other": b, "holds": a < b})
    side = []
    for ratio in RATIOS:
        low = {}
        for d in range(4, 8):
            high = min(d, 10 - d) + 1
            low[d] = next((x for x in task_map.GRID if int(levels(d, x * 1000, 1000.0, ratio * 1000)[0][0]) != high),
                          None)
        side.append((ratio, low))
    base = dict(side[0][1])
    own = []
    for i, t in sorted(tasks.items()):
        ref = t.get("reference") or {}
        if t["d_count"] in base and ref.get("Dq") and ref.get("B") and ref.get("C") and t["geometry"] == "Oh":
            high = min(t["d_count"], 10 - t["d_count"]) + 1
            ground = [int(levels(t["d_count"], ref["Dq"], ref["B"], q)[0][0]) != high
                      for q in (RATIOS[0] * ref["B"], ref["C"])]
            own += [i] if ground[0] != ground[1] else []
    out.append({
        "figure": 3, "statement": "tasks stay on their side of the crossover",
        "rule": f"diagram C/B: {RATIOS[0]}; task C/B: its own", "default": False, "n_tasks_moved": len(own),
        "moved": " ".join(own), "holds": not own})
    for ratio, low in side:
        moved = []
        for i, t in sorted(tasks.items()):
            ref = t.get("reference") or {}
            if t["d_count"] in base and ref.get("Dq") and ref.get("B") and t["geometry"] == "Oh":
                x = ref["Dq"] / ref["B"]
                if base[t["d_count"]] and low[t["d_count"]] and (x >= base[t["d_count"]]) != (x >= low[t["d_count"]]):
                    moved.append(i)
        out.append({
            "figure": 3, "statement": "tasks stay on their side of the crossover",
            "rule": f"diagram C/B: {ratio}; task C/B: as drawn", "default": ratio == RATIOS[0],
            "n_tasks_moved": len(moved),
            "moved": " ".join(moved), "holds": not moved})
    return out


def _figure_4(study: Study2, cleaned: dict, tasks: dict) -> list[dict]:
    runs = []
    for r in study.rows:
        bands = tasks[r["task_id"]].get("bands_cm1")
        if r["condition"] != "C" or not bands:
            continue
        calls = [u["input"].get("band_labels") or [] for u in study.transcript(r).tool_uses if u["name"] == FIT_TOOL]
        if not calls:
            continue
        full = [len(c) == len(bands) and all(c) for c in calls]
        again = cleaned.get(r["run_id"])
        runs.append({
            "task_id": r["task_id"],
            "named": {"any call": any(full), "first call": full[0], "last call": full[-1],
                      "one name in any call": any(any(c) for c in calls)},
            "right": {"verdict": r["correct"] == "True",
                      "Dq and B": r["verdict_dq"] == r["verdict_b"] == "within",
                      "verdict, form by value": (again or r)["correct"] == "True"}})
    reference = {(g["task_id"], g["n_yes"], g["n_yes_right"], g["n_no"], g["n_no_right"])
                 for g in other_cases._groups(study, tasks)[0] if g["what"] == "names"}
    out = []
    for named, right, at_least in itertools.product(NAMED, RIGHT, AT_LEAST):
        n = Counter()
        for x in runs:
            n[x["task_id"], x["named"][named], "n"] += 1
            n[x["task_id"], x["named"][named], "right"] += x["right"][right]
        spectra = []
        for i in sorted({x["task_id"] for x in runs}):
            yes, no = ((n[i, v, "right"], n[i, v, "n"]) for v in (True, False))
            if min(yes[1], no[1]) >= at_least:
                spectra.append((i, yes, no, other_cases.direction(yes, no)))
        default = (named, right, at_least) == (NAMED[0], RIGHT[0], AT_LEAST[0])
        if default and {(i, y[1], y[0], z[1], z[0]) for i, y, z, _ in spectra} != reference:
            raise ValueError("the default rule does not give the groups of other_cases")
        rule = f"named: {named}; right: {right}; runs per group: at least {at_least}"
        nickel = next(((y, z) for i, y, z, _ in spectra if i == NICKEL), None)
        if nickel is None:
            y, z = ((n[NICKEL, v, "right"], n[NICKEL, v, "n"]) for v in (True, False))
        else:
            y, z = nickel
        kinds = Counter(d for *_, d in spectra)
        if default and (y, z) != ((9, 9), (0, 9)):
            raise ValueError("the default rule does not give the 9 of 9 and 0 of 9 of named_levels")
        out += [
            {"figure": 4, "statement": "nickel: naming goes with right answers", "rule": rule,
             "default": default, "n_right_named": y[0], "n_named": y[1], "n_right_unnamed": z[0], "n_unnamed": z[1],
             "holds": y[1] > 0 and z[1] > 0 and y[0] * z[1] > z[0] * y[1]},
            {"figure": 4, "statement": "other spectra: naming is never worse", "rule": rule,
             "default": default, "n_spectra": len(spectra), "n_higher": kinds["higher"], "n_equal": kinds["equal"],
             "n_lower": kinds["lower"], "holds": kinds["lower"] == 0},
        ]
    return out


def _figure_5(study: Study2, tasks: dict) -> list[dict]:
    task = tasks[second_solution.TASK]
    bands, low, high = sorted(task["bands_cm1"]), *task["admissible_region"]["C_over_B"]
    stated = dict(zip(task["bands_cm1"], task["band_labels"], strict=True))
    same = [stated[b] == "allowed" for b in bands]
    rows = [r for r in study.rows if r["task_id"] == second_solution.TASK]
    out = []
    for within in WITHIN:
        found = second_solution.solutions(task["d_count"], bands, same, within)
        key = [s for s in found if low <= s["c_over_b"] <= high]
        rest = [s for s in found if not low <= s["c_over_b"] <= high]
        for near, says in itertools.product(NEAR, SAYS):
            rule = f"bands within: {within:g} cm-1; match within: {100 * near:g} %; reasons within: {100 * says:g} %"
            default = (within, near, says) == (WITHIN[0], NEAR[0], SAYS[0])
            if len(key) != 1 or not rest:
                out.append({"figure": 5, "statement": "K4-08: second solution, never right",
                            "rule": rule, "default": default, "n_solutions": len(found), "holds": False})
                continue
            second = min(rest, key=lambda s: s["largest_miss_cm1"])
            n = Counter()
            for r in rows:
                g = second_solution.reading(r, key[0], second, near, says)
                n[g] += 1
                n[g, "right"] += r["correct"] == "True"
            if default and [n[g] for g in ("key", "second", "both", "other")] != [13, 1, 3, 37]:
                raise ValueError("the default rule does not give the readings of second_solution")
            out.append({
                "figure": 5, "statement": "K4-08: second solution, never right", "rule": rule,
                "default": default, "n_solutions": len(found), "c_over_b_second": second["c_over_b"],
                **{f"n_{g}": n[g] for g in ("key", "second", "both", "other")},
                "n_right_key": n["key", "right"], "n_right_second_or_both": n["second", "right"] + n["both", "right"],
                "holds": n["second", "right"] + n["both", "right"] == 0})
    return out


CHOICE = "53 tasks; four; condition; Euclidean"  # the rule of the figure (typical_spectrum, docstring)


def _choice(study: Study2) -> list[dict]:
    """The 36 selection rules of `typical_spectrum`, one row each: holds when AgCl:Co2+ comes first."""
    kind = {r["run_id"]: outcome(r) for r in study.rows}
    rules, _ranks = typical_spectrum._rules(study, kind)
    out = []
    for r in rules:
        n_tasks, outcomes, pooled, distance = r["rule"].split("; ")
        out.append({
            "figure": 1, "statement": "AgCl:Co2+ is the typical spectrum",
            "rule": f"tasks: {n_tasks.split()[0]}; outcomes: {outcomes}; pooled per: {pooled}; distance: {distance}",
            "default": r["rule"] == CHOICE, "first": r["first"], "rank_shown": r["rank_shown"],
            "holds": r["first"] == typical_spectrum.TASK})
    if not next(r for r in out if r["default"])["holds"]:
        raise ValueError("the rule of the figure no longer puts AgCl:Co2+ first")
    return out


def _choices(parts: dict[str, list[dict]]) -> list[dict]:
    """For every statement, every choice and every option: the rules with that option, and how many hold.

    The grid of Steegen et al. (2016) in numbers: a choice decides a statement when its options differ in n_hold."""
    out = []
    for rows in parts.values():
        for s in dict.fromkeys(r["statement"] for r in rows):
            sel = [r for r in rows if r["statement"] == s]
            named = [dict(p.split(": ", 1) for p in r["rule"].split("; ")) for r in sel]
            for choice in dict.fromkeys(k for n in named for k in n):
                for option in dict.fromkeys(n[choice] for n in named if choice in n):
                    hit = [r for r, n in zip(sel, named, strict=True) if n.get(choice) == option]
                    out.append({"figure": sel[0]["figure"], "statement": s, "choice": choice, "option": option,
                                "n_rules": len(hit), "n_hold": sum(r["holds"] for r in hit)})
    return out


def _distinct(rows: list[dict]) -> list[bool]:
    """One entry per different outcome of the rules of a statement: whether it holds.

    Two rules that give the same numbers are one test, not two: no Claude answer with a tool was rejected for its form,
    so judging such answers by value repeats the rule of the figure.
    """
    skip = {"figure", "statement", "rule", "default", "holds"}
    seen = {tuple(sorted((k, round(v, 9) if isinstance(v, float) else v) for k, v in r.items()
                         if k not in skip and not k.startswith(("n_tasks_", "ci_")))): r["holds"] for r in rows}
    return list(seen.values())


COLUMNS = ["figure", "statement", "rule", "default", "holds"]


def run(study: Study2) -> Result:
    tasks = study.tasks()
    cleaned = _cleaned(study, study.rows, tasks)
    parts = {
        "figure_1.csv": _figure_1(study, cleaned) + _choice(study),
        "figure_2.csv": _figure_2(study, cleaned),
        "figure_3.csv": _figure_3(study, cleaned, tasks),
        "figure_4.csv": _figure_4(study, cleaned, tasks),
        "figure_5.csv": _figure_5(study, tasks),
    }
    summary = []
    for rows in parts.values():
        for s in dict.fromkeys(r["statement"] for r in rows):
            sel = [r for r in rows if r["statement"] == s]
            summary.append({"figure": sel[0]["figure"], "statement": s, "n_rules": len(sel),
                            "n_hold": sum(r["holds"] for r in sel),
                            "n_distinct": len(d := _distinct(sel)), "n_distinct_hold": sum(d),
                            "holds_by_default": next((r["holds"] for r in sel if r["default"]), None),
                            "fails_under": " | ".join(r["rule"] for r in sel if not r["holds"])[:2000]})
    tables = {k: (COLUMNS + sorted({c for r in v for c in r} - set(COLUMNS)), v) for k, v in parts.items()}
    tables["summary.csv"] = (list(summary[0]), summary)
    first = Counter(r["first"] for r in parts["figure_1.csv"] if "first" in r)
    tables["first.csv"] = (["task_id", "n_first"], [{"task_id": t, "n_first": n} for t, n in sorted(first.items())])
    choices = _choices(parts)
    tables["choices.csv"] = (list(choices[0]), choices)
    return Result(
        name="other_rules",
        question="Do the statements of the five main figures hold under other reasonable rules of ours?",
        tables=tables,
        notes=["Preregistered tests are not recomputed; their sensitivity rows are read from families.csv.",
               "The verdicts of the study are unchanged; 'form: by value' reads the rejected answers as in "
               "rejected_answers."],
        simulation={
            "function": "tanabesugano.mcp._compute.compute_point, scipy.optimize.least_squares",
            "input": f"spin crossover of d4 to d7 at C/B {', '.join(map(str, RATIOS))}; the four bands of K4-08 "
                     f"within {', '.join(f'{w:g}' for w in WITHIN)} cm-1",
            "output": "figure_3.csv, figure_5.csv",
        },
    )
