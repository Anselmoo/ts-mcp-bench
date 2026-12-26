"""Every answer drawn on its spectrum: what the answered Dq, B and C predict for the observed bands (SI series).

Data: Dq, B, C and the verdicts of every run (scores.csv), the bands (task record) and the level the reference assigns
to each band (reference record). Simulation: the energy of these same levels at the values of each answer. A mark on
the line of a band means that the answer reproduces the band; a mark off the line shows by how much it misses.

A run without a valid answer enters with its last rejected submission, if there is one (`rejected_answers`); it is
hatched, because the study scored it as no answer.

A stated interval enters with its midpoint. When the task asks for C and the answer gives none, a level that
depends on C gets no mark (`depends_on_c`). When the task does not ask for C, the C/B it states is used, else 4.5.
Tetrahedral complexes are computed with -Dq.
Shown: tasks with one d count and one reference Dq and B. The others are listed in `not_shown.csv` with the reason.

A wrong run can have every mark on its line. `reason` says in a few words why it is wrong (`reason_wrong`), and the
panel counts these runs below the strip. `open` names the parameter that the bands leave open, where there is one.

Falsifier: the marks of right answers lie as far from the bands as those of calculation errors.
"""
from __future__ import annotations

import math
import pathlib
import re
from collections import Counter
from statistics import median

from tsbench_explore.data import CONDITIONS, Study2
from tsbench_explore.error_stages import outcome
from tsbench_explore.levels import levels, spread, symbol
from tsbench_explore.record import Result
from tsbench_explore.rejected_answers import rejected

__all__ = ["reason_wrong", "run"]

C_OVER_B = 4.5
PER_PAGE = 8


def _value(row: dict, p: str) -> float | None:
    if row[p]:
        return float(row[p])
    low, high = row[f"{p}_low"], row[f"{p}_high"]
    return (float(low) + float(high)) / 2 if low and high else None


def depends_on_c(d: int, dq: float, b: float, c: float) -> set[str]:
    """Names of the levels that move by more than 1 cm-1 when C changes by 10 %."""
    here, there = ({n: e for e, n in levels(d, dq, b, x)[1]} for x in (c, 1.1 * c))
    return {n for n, e in here.items() if abs(there.get(n, math.inf) - e) > 1}


def _why_not(task: dict, ref: dict) -> str:
    if not task["d_count"]:
        return "no d-d spectrum"
    if not (ref.get("Dq") and ref.get("B")):
        return "no single reference Dq and B"
    return ""


C_REASONS = {
    "value_for_undetermined": "C given though open",
    "false_abstention": "C declined though fixed",
    "missing": "C left out",
    "missing_abstention": "C left out",
}


def reason_wrong(outcome: str, format_rejected: bool, dq: str, b: str, c: str) -> str:
    """Why a run is wrong although its Dq and B are right, in a few words; empty when the marks show the error.

    Args:
        outcome (str): outcome of the run, judged by value when only the format was rejected.
        format_rejected (bool): the submission was refused for its form.
        dq (str): verdict on Dq.
        b (str): verdict on B.
        c (str): verdict on C.

    Returns:
        str: "format rejected" for right values in a refused form; for Dq and B within the tolerance what went wrong
        with C; "interval too wide" for a range around the reference that is too wide; else "".
    """
    if outcome == "right":
        return "format rejected" if format_rejected else ""
    if {dq, b} == {"within"}:
        return C_REASONS.get(c, "")
    return "interval too wide" if "too_wide" in (dq, b) and {dq, b} <= {"within", "too_wide"} else ""


def _rejected(study: Study2, row: dict, task: dict) -> tuple[dict, str] | None:
    """(values by parameter, outcome) of the last submission that the answer format rejected."""
    got = rejected(study, row, task) if row["unparseable"] == "True" else None
    if got is None or got["answer"] is None:
        return None
    values = {}
    for p in ("Dq", "B", "C"):
        v = got["answer"][p]
        values[p.lower()] = (v["low"] + v["high"]) / 2 if isinstance(v, dict) else v if isinstance(v, float) else None
    verdicts = {f"verdict_{p}": got["score"][f"verdict_{p}"] for p in ("dq", "b", "c")}
    judged = verdicts | {"correct": str(bool(got["score"]["correct"])), "unparseable": "False",
                         "condition": row["condition"], "answer_json": "{}", "verdicts_json": ""}
    return values, outcome(judged)


def _short(task_id: str) -> str:
    kind, n = task_id.removeprefix("S2-C-").rsplit("-", 1)
    return f"{kind[:2]}-{n}"


def run(study: Study2) -> Result:
    from tsbench_explore import theme

    tasks, refs = study.tasks(), study.references()
    order = list(theme.MODELS)
    rows: dict[str, list[dict]] = {}
    for r in study.rows:
        rows.setdefault(r["task_id"], []).append(r)
    shown, bands, runs, marks, left_out = [], [], [], [], []
    for i, t in sorted(tasks.items()):
        ref = t["reference"] or {}
        if why := _why_not(t, ref):
            left_out.append({"task_id": i, "task": _short(i), "reason": why})
            continue
        given = t["C_given"]                                                  # a ratio C/B, or C in cm-1
        ratio = ref["C"] / ref["B"] if ref.get("C") else C_OVER_B
        if not ref.get("C") and given:
            ratio = given if given < 20 else given / ref["B"]
        fitted = dict(zip(refs[i]["fitted_bands_cm1"], refs[i]["global"]["levels"], strict=True))
        sign = -1 if t["geometry"] == "Td" else 1
        n = len(shown)
        shown.append({"task_id": i, "task": _short(i), "page": n // PER_PAGE + 1, "place": n % PER_PAGE,
                      "d": t["d_count"], "geometry": t["geometry"], "system": t["system"],
                      "top_cm1": 1.18 * max(t["bands_cm1"]),
                      **{f"n_right_{c}": sum(r["correct"] == "True" and r["condition"] == c for r in rows[i])
                         for c in CONDITIONS}, "open": " ".join(t["undetermined"])})
        bands += [{"task_id": i, "band_cm1": b, "level": fitted.get(b)} for b in sorted(t["bands_cm1"])]
        order_of = sorted(rows[i], key=lambda r: (r["condition"], order.index(r["model"]), int(r["k_index"])))
        for x, r in enumerate(order_of):
            again = _rejected(study, r, t)
            dq, b, c = again[0].values() if again else (_value(r, p) for p in ("dq", "b", "c"))
            found: dict[str, float] = {}
            if dq and b and b > 0:
                at = t["d_count"], sign * abs(dq), b, c or ratio * b
                unknown = depends_on_c(*at) if "C" in t["required"] and not c else set()
                found = {term: e for e, term in levels(*at)[1] if term not in unknown}
            misses = [abs(found[term] - v) for v, term in fitted.items() if term in found]
            kind = again[1] if again else outcome(r)
            verdicts = (r[f"verdict_{p}"] for p in ("dq", "b", "c"))
            why = reason_wrong(kind, again is not None, *verdicts)
            runs.append({"task_id": i, "x": x, "condition": r["condition"], "model": r["model"],
                         "k_index": r["k_index"], "Dq": dq, "B": b, "C": c,
                         "outcome": kind,
                         "format_rejected": again is not None,
                         "largest_miss_cm1": max(misses) if misses else None, "reason": why})
            marks += [{"task_id": i, "x": x, "band_cm1": v, "level": term, "e_cm1": round(found[term], 1)}
                      for v, term in sorted(fitted.items()) if term in found]
    summary = []
    for o in ("right", "calculation", "judgment", "none"):
        sel = [r for r in runs if r["outcome"] == o and not r["format_rejected"]]
        miss = [r["largest_miss_cm1"] for r in sel if r["largest_miss_cm1"] is not None]
        summary.append({"outcome": o, "n_runs": len(sel), "n_with_dq_and_b": len(miss),
                        "median_largest_miss_cm1": median(miss) if miss else None})
    tables = {"tasks.csv": shown, "bands.csv": bands, "runs.csv": runs, "marks.csv": marks, "summary.csv": summary,
              "not_shown.csv": left_out}
    return Result(
        name="answer_atlas",
        question="What do the answers of all runs predict for the bands of their spectrum?",
        tables={name: (list(rows_[0]), rows_) for name, rows_ in tables.items()},
        figure=figure, draws=["tasks.csv", "bands.csv", "runs.csv", "marks.csv"],
        notes=[f"{len(left_out)} of {len(tasks)} tasks have no single d-d reference and are not shown."],
        simulation={"function": "tanabesugano.mcp._compute.compute_point",
                    "input": f"Dq, B, C of {len({(m['task_id'], m['x']) for m in marks})} answers",
                    "output": "marks.csv"},
    )


def formula(system: str) -> str:
    """"[Ni(H2O)6]2+" as mathtext: a charge at the end is raised, a count after a letter or bracket lowered."""
    charge = re.search(r"\d*[+−]$", system)
    body = system[:charge.start()] if charge else system
    body = re.sub(r"(?<=[A-Za-z)])\d+", lambda m: f"$_{{{m[0]}}}$", body)
    return body + (f"$^{{{charge[0].replace('−', '-')}}}$" if charge else "")


def _reasons(runs: list[dict]) -> list[tuple[str, str, Counter]]:
    """The reasons of one panel as (reason, outcome that colors it, runs per condition), the most frequent first.

    Args:
        runs (list[dict]): rows of `runs.csv` of one task.
    """
    count: dict[tuple[str, str], Counter] = {}
    for r in runs:
        if r["reason"]:
            count.setdefault((r["reason"], r["outcome"]), Counter())[r["condition"]] += 1
    return [(*k, n) for k, n in sorted(count.items(), key=lambda x: (-x[1].total(), x[0]))]


def _panel(ax, task: dict, bands: list[dict], runs: list[dict], marks: list[dict]) -> None:
    from tsbench_explore import theme

    ink, rule, muted, grid = (theme.COLOR[k] for k in ("ink", "rule", "muted", "grid"))
    note, thin, top = theme.TEXT["note"], theme.LINE["thin"], task["top_cm1"]
    gap = 1.5                                                                 # between two conditions, in columns
    at = {r["x"]: r["x"] + gap * CONDITIONS.index(r["condition"]) for r in runs}
    for b in bands:
        ax.plot([-0.5, max(at.values()) + 0.5], [b["band_cm1"]] * 2, color=rule, lw=thin,
                ls="-" if b["level"] else (0, (2, 2)), zorder=1)
    octahedral = task["geometry"] == "Oh"
    apart = top / (10 if octahedral else 14)  # wider: a g must not touch the label below
    for b, y in zip(bands, spread([b["band_cm1"] for b in bands], apart), strict=True):
        name = symbol(b["level"], gerade=octahedral) if b["level"] else "(–)"
        ax.text(-1.2, y, f"{b['band_cm1']:.0f} {name}", ha="right", va="center", fontsize=note)
    color = {k: theme.text_color(t) for k, t in theme.OUTCOMES.items()}
    kind = {r["x"]: r["outcome"] for r in runs}
    for m in marks:
        x, e = at[m["x"]], m["e_cm1"]
        if e <= top:
            ax.plot([x - 0.42, x + 0.42], [e, e], color=color[kind[m["x"]]], lw=theme.LINE["strong"],
                    solid_capstyle="butt", zorder=3)
        else:
            ax.plot(x, top, "^", color=color[kind[m["x"]]], ms=2, mew=0, zorder=3)
    for r in runs:
        ax.bar(at[r["x"]], top * 0.07, bottom=-top * 0.12, width=1, facecolor=theme.OUTCOMES[r["outcome"]]["color"],
               edgecolor=ink, linewidth=0, hatch="//////" if r["format_rejected"] else None)
    for c in CONDITIONS:
        xs = [at[r["x"]] for r in runs if r["condition"] == c]
        ax.text(sum(xs) / len(xs), top * 1.04, f"{ {'A': 'no tools', 'B': 'shell', 'C': 'server'}[c]} "
                f"{task[f'n_right_{c}']}/{len(xs)}", ha="center", va="bottom", fontsize=note)
        for k, model in enumerate(theme.MODELS):
            mine = [at[r["x"]] for r in runs if r["condition"] == c and r["model"] == model]
            if k:
                ax.plot([mine[0] - 0.5] * 2, [0, top], color=grid, lw=thin, zorder=0)
            ax.text(sum(mine) / len(mine), -top * 0.145, theme.MODELS[model]["label"][0], ha="center", va="top",
                    fontsize=note, color=muted)
    what = f"{task['task']}, $d^{task['d']}$"
    what += f", {formula(task['system'])}" if task["system"] else ""
    what += ", tetrahedral" if task["geometry"] == "Td" else ""
    what += f", ${task['open']}$ open" if task["open"] else ""
    ax.text(-11, top * 1.16, what, fontsize=theme.TEXT["label"], va="bottom", color=ink)
    for k, (text, kind_of, n) in enumerate(_reasons(runs)):
        where = ", ".join(f"{n[c]} {name}" for c, name in (("A", "no tools"), ("B", "shell"), ("C", "server")) if n[c])
        ax.text(-0.5, -top * (0.225 + 0.068 * k), f"{text}: {where}", va="top", fontsize=note,
                color=ink if kind_of == "right" else color[kind_of])
    ax.set(xlim=(-11, max(at.values()) + 0.6), ylim=(-top * 0.43, top * 1.24))
    ax.axis("off")


def figure(folder: pathlib.Path, tables: dict[str, list[dict]]) -> list[str]:
    from matplotlib.patches import Patch

    from tsbench_explore import theme

    by: dict[str, dict[str, list[dict]]] = {}
    for name in ("bands.csv", "runs.csv", "marks.csv"):
        for r in tables[name]:
            by.setdefault(r["task_id"], {}).setdefault(name, []).append(r)
    files = []
    for page in sorted({t["page"] for t in tables["tasks.csv"]}):
        here = [t for t in tables["tasks.csv"] if t["page"] == page]
        lines = (len(here) + 1) // 2
        fig, axs = theme.figure("double", 55 * lines + 11, lines, 2, squeeze=False)
        for ax in axs.ravel()[len(here):]:
            ax.axis("off")
        for ax, t in zip(axs.ravel(), here, strict=False):
            _panel(ax, t, *(by[t["task_id"]].get(f"{n}.csv", []) for n in ("bands", "runs", "marks")))
        handles = [Patch(**(theme.area(t) | {"hatch": None})) for k, t in theme.OUTCOMES.items() if k != "wrong"]
        handles.append(Patch(facecolor=theme.COLOR["paper"], edgecolor=theme.COLOR["muted"],
                             linewidth=theme.LINE["thin"], hatch="//////",
                             label="format rejected"))
        fig.legend(handles=handles, loc="outside lower center", ncols=5, frameon=False)
        card = theme.Card(
            "What do the answers predict for the bands of their spectrum?",
            "one panel per task, one column per run, energy as in the spectrum",
            (
                ("table of Dq, B and C", "does not show which band is missed"),
                ("Tanabe-Sugano diagram per task", "54 answers overlap at the same Dq/B"),
            ),
        )
        files += theme.save(fig, folder / f"answer_atlas_{page}", card)
        __import__("matplotlib.pyplot").pyplot.close(fig)
    return files
