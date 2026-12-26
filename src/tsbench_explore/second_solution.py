"""One spectrum with more than one solution: task K4-08, a d7 complex at the spin crossover.

Data: the 54 answers to the task (`dq`, `b`, `c`, `answer_json`). Simulation: a search for every (Dq, B, C) that puts
levels on all four bands within 10 cm-1, their rounding, over Dq 250 to 4000, B 300 to 1400 and C/B 2 to 8, with the
spin classes the prompt states. The key of the benchmark admits C/B from 3 to 6 (`admissible_region` of the task
record), an assumption fixed before the study; the prompt does not state it. Nothing is rescored here.

The search does not depend on lucky starting points. Divided by B, the levels depend on Dq/B and C/B alone. So a grid
over these two ratios, with every B that puts some level on some band, shows every way to assign levels to bands that
comes near the bands (`_assignments`). Each assignment is then fitted on its own (`solutions`).

`second` is the solution outside the window of the key with the smallest miss, `third` the other one. An answer is `key`
or `second` when Dq, B and C all lie within 3 % of that solution, `both` when the run gave no value
but its reasons state Dq, B and C of both within 1 %, else `other`. Post hoc rule.

Falsifier: the search finds only the solution of the key.
"""

from __future__ import annotations

import itertools
import json
import pathlib
import re

import numpy as np

from tsbench_explore.data import CONDITIONS, Study2
from tsbench_explore.levels import levels, match, require_octahedral
from tsbench_explore.record import Result

__all__ = ["run", "solutions"]

TASK = "S2-C-K4_crossover_freeC-08"
WITHIN = 10.0  # cm-1, the step the bands are given in
LIMITS = ((250.0, 4000.0), (300.0, 1400.0), (2.0, 8.0))  # Dq, B, C/B
GRID = (np.geomspace(250 / 1400, 4000 / 300, 130), np.linspace(2, 8, 25))  # Dq/B, C/B
COARSE = 0.06  # an assignment is fitted when some grid point brings every level this close to its band, relatively
NAMES = ("key", "second", "third")


def _assignments(d: int, bands: list[float], same: list[bool]) -> dict[tuple, tuple]:
    """Every assignment of levels to bands that comes near the bands somewhere on `GRID`.

    Args:
        d (int): number of d electrons.
        bands (list[float]): the bands in cm-1.
        same (list[bool]): per band, whether the prompt calls it spin-allowed.

    Returns:
        dict[tuple, tuple]: (ground term, level names in the order of the bands) -> the (Dq, B, C/B) of the grid point
        that brings the levels closest to the bands.
    """
    from scipy.optimize import linear_sum_assignment

    use, best = np.array(bands), {}
    for x, ratio in itertools.product(*GRID):
        ground, found = levels(d, 1000 * x, 1000.0, 1000 * ratio)
        spin = np.array([int(n[0]) for _e, n in found])
        high = np.array([e for e, _n in found]) / 1000
        ok = np.array([(spin == int(ground[0])) if s else (np.abs(spin - int(ground[0])) == 2) for s in same])
        ok &= high > 1e-3
        for b in {round(band / e, 1) for k, band in enumerate(bands) for e in high[ok[k]]}:
            if not LIMITS[1][0] <= b <= LIMITS[1][1]:
                continue
            miss = np.where(ok, np.abs(b * high[None, :] / use[:, None] - 1), 9.0)
            if miss.min(axis=1).max() > COARSE:
                continue
            worst = miss[linear_sum_assignment(miss**2)].max()
            index = linear_sum_assignment(miss**2)[1]
            key = (ground, tuple(found[j][1] for j in index))
            if worst <= COARSE and worst < best.get(key, (9.0,))[0]:
                best[key] = (worst, (x * b, b, ratio))
    return {k: start for k, (_worst, start) in best.items()}


def solutions(d: int, bands: list[float], same: list[bool], within: float = WITHIN) -> list[dict]:
    """Every distinct (Dq, B, C) inside `LIMITS` with all bands within `within` cm-1, by C/B."""
    from scipy.optimize import least_squares

    kept: list[dict] = []
    lower, upper = zip(*LIMITS, strict=True)
    for (ground, names), start in _assignments(d, bands, same).items():

        def off(p, names=names):
            at = {n: e for e, n in levels(d, p[0], p[1], p[1] * p[2])[1]}
            return [at.get(n, 1e5) - b for n, b in zip(names, bands, strict=True)]

        x = np.clip(start, np.array(lower) * 1.0001, np.array(upper) * 0.9999)
        f = least_squares(off, x, x_scale=(1000, 600, 4), max_nfev=200, bounds=(lower, upper))
        worst, (dq, b, r) = float(np.abs(f.fun).max()), map(float, f.x)
        if worst > within or levels(d, dq, b, b * r)[0] != ground:
            continue
        if all(abs(dq - k["Dq"]) > 5 or abs(b - k["B"]) > 5 for k in kept):
            kept.append(
                {
                    "Dq": round(dq, 1),
                    "B": round(b, 1),
                    "C": round(b * r, 1),
                    "c_over_b": round(r, 2),
                    "largest_miss_cm1": round(worst, 1),
                    "ground": ground,
                }
            )
    return sorted(kept, key=lambda k: k["c_over_b"])


def _says(text: str, value: float, limit: float = 0.01) -> bool:
    return any(abs(float(n) - value) <= limit * value for n in re.findall(r"\d{3,4}(?:\.\d+)?", text))


def reading(row: dict, key: dict, second: dict, near: float = 0.03, says: float = 0.01) -> str:
    v = {"Dq": row["dq"], "B": row["b"], "C": row["c"]}
    if all(v.values()):
        for name, s in (("key", key), ("second", second)):
            if all(abs(float(v[p]) - s[p]) <= near * s[p] for p in v):
                return name
        return "other"
    try:
        reasons = json.loads(row["answer_json"] or "null") or {}
        reasons = reasons.get("reasons") or {}
    except json.JSONDecodeError:
        return "other"
    if not any(v.values()) and all(_says(str(reasons.get(p, "")), s[p], says) for p in v for s in (key, second)):
        return "both"
    return "other"


def run(study: Study2) -> Result:
    tasks = study.tasks()
    require_octahedral(tasks, TASK)
    task = tasks[TASK]
    bands, low, high = sorted(task["bands_cm1"]), *task["admissible_region"]["C_over_B"]
    stated = dict(zip(task["bands_cm1"], task["band_labels"], strict=True))
    same = [stated[b] == "allowed" for b in bands]
    found = [s | {"in_window_of_key": low <= s["c_over_b"] <= high} for s in solutions(task["d_count"], bands, same)]
    (key,) = (s for s in found if s["in_window_of_key"])
    second, third = sorted((s for s in found if not s["in_window_of_key"]), key=lambda s: s["largest_miss_cm1"])
    named = dict(zip(NAMES, (key, second, third), strict=True))
    ladder = []
    for name, s in named.items():
        ground, lv = levels(task["d_count"], s["Dq"], s["B"], s["C"])
        index = match(bands, same, ground, lv)
        ladder += [
            {
                "solution": name,
                "e_cm1": e,
                "term": t,
                "spin_allowed": t[0] == ground[0],
                "band_cm1": bands[index.index(j)] if j in index else None,
            }
            for j, (e, t) in enumerate(lv)
            if abs(int(t[0]) - int(ground[0])) <= 2
        ]
    runs = [
        {
            "model": r["model"],
            "condition": r["condition"],
            "k_index": r["k_index"],
            "answer_Dq": r["dq"],
            "answer_B": r["b"],
            "answer_C": r["c"],
            "correct": r["correct"],
            "reading": reading(r, key, second),
            "third_Dq_and_B": all(
                r[p] and abs(float(r[p]) / third[q] - 1) <= 0.03 for p, q in (("dq", "Dq"), ("b", "B"))
            ),
        }
        for r in study.rows
        if r["task_id"] == TASK
    ]
    counts = [
        {
            "reading": g,
            "n_runs": sum(r["reading"] == g for r in runs),
            **{f"n_{c}": sum(r["reading"] == g and r["condition"] == c for r in runs) for c in CONDITIONS},
            "n_scored_right": sum(r["reading"] == g and r["correct"] == "True" for r in runs),
        }
        for g in ("key", "second", "both", "other")
    ]
    observed = [{"band_cm1": b, "note": "strong" if s else "weak"} for b, s in zip(bands, same, strict=True)]
    others = []
    for i, t in sorted(tasks.items()):
        if t["class"] != "K4_crossover_freeC":
            continue
        labels = dict(zip(t["bands_cm1"], t["band_labels"], strict=True))
        b = sorted(t["bands_cm1"])
        fit = found if i == TASK else solutions(t["d_count"], b, [labels[x] == "allowed" for x in b])
        others.append({"task_id": i, "d": t["d_count"], "n_solutions": len(fit),
                       "c_over_b": " ".join(f"{x['c_over_b']:g}" for x in fit),
                       "B": " ".join(f"{x['B']:g}" for x in fit)})
    drawn = [
        {"solution": n} | {k: s[k] for k in ("Dq", "B", "C", "c_over_b", "largest_miss_cm1", "ground")}
        for n, s in named.items()
    ]
    return Result(
        name="second_solution",
        question="Can one spectrum belong to more than one complex, and did a model notice?",
        tables={
            "solutions.csv": (list(found[0]), found),
            "drawn.csv": (list(drawn[0]), drawn),
            "levels.csv": (list(ladder[0]), ladder),
            "bands.csv": (["band_cm1", "note"], observed),
            "runs.csv": (list(runs[0]), runs),
            "counts.csv": (list(counts[0]), counts),
            "others.csv": (list(others[0]), others),
        },
        figure=figure,
        draws=["runs.csv", "counts.csv", "drawn.csv", "levels.csv", "bands.csv"],
        notes=["The reading of an answer is a post hoc rule; the verdict of the benchmark is unchanged."],
        simulation={
            "function": "tanabesugano.mcp._compute.compute_point, scipy.optimize.least_squares",
            "input": f"the four bands of each task near the spin crossover, "
            f"{len(GRID[0])} x {len(GRID[1])} points of Dq/B and C/B, "
            f"all bands within {WITHIN:.0f} cm-1",
            "output": "solutions.csv, levels.csv",
        },
    )


def _boxes(ax, x: float, y: float, low_spin: bool) -> None:
    """Seven d electrons in t2g and eg."""
    from tsbench_explore import theme

    ink, note = theme.COLOR["ink"], theme.TEXT["note"]
    filled = {"t2g": (2, 2, 2) if low_spin else (2, 2, 1), "eg": (1, 0) if low_spin else (1, 1)}
    for (name, n), up, left in zip(filled.items(), (0, 3300), (-0.27, -0.18), strict=True):
        ax.text(x - 0.36, y + up, "t$_{2g}$" if name == "t2g" else "e$_g$", ha="right", va="center", fontsize=note)
        for k, e in enumerate(n):
            at = x + left + 0.18 * k
            ax.plot([at, at + 0.15], [y + up - 1000] * 2, color=ink, lw=theme.LINE["thin"])
            for j in range(e):
                a = at + (0.075 if e == 1 else 0.045 + 0.06 * j)
                ax.plot([a, a], [y + up - 700, y + up + 900], color=ink, lw=theme.LINE["thin"])
                ax.plot(a, y + up + (900 if j == 0 else -700), "^" if j == 0 else "v", color=ink, ms=2.2, mew=0)


def figure(folder: pathlib.Path, tables: dict[str, list[dict]]) -> list[str]:
    from tsbench_explore import theme
    from tsbench_explore.shapes import readings, runs_as_marks

    label, note, panel = (theme.TEXT[k] for k in ("label", "note", "panel"))
    drawn, ladder = tables["drawn.csv"], tables["levels.csv"]
    fig, (ax, bx) = theme.figure("double", 92, 1, 2, width_ratios=[1.6, 1])
    xs = (0.55, 1.65, 2.75)
    bands = [{"band_cm1": b["band_cm1"], "text": f"{b['band_cm1']:.0f} {b['note']}"} for b in tables["bands.csv"]]
    columns = [[r for r in ladder if r["solution"] == s["solution"] and r["band_cm1"]] for s in drawn]
    readings(ax, bands, columns, xs, 34000, gap=0.054, gerade=True)  # wider: a g must not cover the label below
    for x, s in zip(xs, drawn, strict=True):
        low = s["ground"][0] == "2"
        ax.text(x, 37200, {"key": "Key: low spin", "second": "High spin", "third": "High spin"}[s["solution"]],
        ha="center",
                fontsize=panel)
        ax.text(x, 34700, f"within {s['largest_miss_cm1']:.0f} cm$^{{-1}}$", ha="center", fontsize=note)
        _boxes(ax, x, 9000, low)
        ax.text(
            x,
            6200,
            f"$Dq$ {s['Dq']:.0f}, $B$ {s['B']:.0f}\n$C$ {s['C']:.0f}, $C/B$ {s['c_over_b']:.1f}",
            ha="center",
            va="top",
            fontsize=label,
            linespacing=1.4,
        )
    ax.text(-0.9, 41500, "One d$^7$ spectrum, three solutions that fit it (cm$^{-1}$)", fontsize=panel)
    ax.set(xlim=(-0.95, 3.4), ylim=(2600, 43000))
    ax.axis("off")
    n = {c["reading"]: c for c in tables["counts.csv"]}
    text = {
        "key": "Low-spin solution",
        "second": f"High-spin solution, $C/B$ = {drawn[1]['c_over_b']:.1f}",
        "both": "Several solutions, so no single value",
        "other": "None of these",
    }
    bx.text(0, 41500, "What the 54 runs answered", fontsize=panel)
    for y, k in zip((37200, 29700, 22200, 14700), ("key", "both", "second", "other"), strict=True):
        bx.text(0, y, text[k], fontsize=label)
        if k == "other":
            bx.text(0, y - 2500, f"{n[k]['n_runs']} runs: other values, or no value", va="center", fontsize=note)
        else:
            runs_as_marks(bx, 0.03, y - 2500, [r for r in tables["runs.csv"] if r["reading"] == k], 0.052)
        right = n[k]["n_scored_right"] == n[k]["n_runs"]
        bx.text(
            1,
            y - 2500,
            f"{n[k]['n_runs']} scored {'correct' if right else 'wrong'}",
            ha="right",
            va="center",
            fontsize=label,
        )
    bx.set(xlim=(-0.02, 1.02), ylim=(2600, 43000))
    bx.axis("off")
    handles = [bx.plot([], [], ls="none", **theme.mark(t))[0] for t in theme.MODELS.values()]
    fig.legend(handles=handles, loc="outside lower center", ncols=6, frameon=False, fontsize=note)
    card = theme.Card(
        "Can one spectrum belong to more than one complex, and did a model notice?",
        "the three solutions on the bands of the task, beside what the runs answered",
        (
            ("two full ladders", "more than ten levels per side hide the four that matter"),
            ("table of answers", "does not show that all solutions fit"),
        ),
    )
    return theme.finish(fig, folder, "second_solution", card)
