"""The right spectrum, the wrong matrix: formulas without the interaction of levels of the same spin and symmetry.

Data: wrong values of Dq, B and C in all runs on tasks with one spectrum (scores.csv), bands and levels of the reference
(task records), Python of the runs with a shell (transcripts). Simulation: the levels in the limit of a very strong
field (Dq = 1e7 cm-1), where levels of the same spin and symmetry no longer interact; what is left there of B and C,
plus the multiple of Dq, is the formula of the textbooks (low-spin d6: 1T1g = 10Dq - C, 1T2g = 10Dq + 16 B - C).
The formula value of a task solves its
bands with these energies. For C it is also solved band by band at the Dq and B the run itself states.

`repeated.csv` counts the wrong values on which the three repeats of a model agree within 1 %.

A wrong value has the value of the formula when both agree within 1 % and the formula itself is out of tolerance.
`by_chance` compares the same answers with the formulas of the other tasks, scaled to the reference, by the same
two routes. A run has a
program with a matrix when its Python calls an eigenvalue routine; the runs chose this themselves.

Falsifier: the formulas of other tasks are met as often as that of the own task.
"""

from __future__ import annotations

import pathlib

import numpy as np

from tsbench_explore.data import CONDITIONS, Study2
from tsbench_explore.error_stages import outcome
from tsbench_explore.levels import levels, require_octahedral
from tsbench_explore.reading import number, signed
from tsbench_explore.record import Result

__all__ = ["by_model_and_way", "first_order", "run"]

CASE = "S2-C-K6_uncertainty_series-02"
PAIR = ("S2-C-K4_crossover_freeC-06", CASE)  # low-spin d6
STRONG = 1e7
NEAR = 0.01
WRONG = ("out_of_tolerance", "misses_reference", "too_wide")
KINDS = ("right", "formula", "calculation", "judgment", "none")
WAYS = ("no tools", "shell, no matrix", "shell, matrix", "server")


def first_order(d: int, dq: float, b: float, c: float, ground: str, names: list[str]) -> list[float]:
    """Energies above the ground term when levels of one spin and symmetry do not interact."""
    from tsbench_explore.simulate import compute_point

    sign = -1 if dq < 0 else 1
    out = {}
    for term, energies in compute_point(d, sign * STRONG, b, c).items():
        parts = [(round(float(e) / STRONG), float(e)) for e in energies]
        out[str(term)] = sorted(m * abs(dq) + e - m * STRONG for m, e in parts)
    return [out[n.split("#")[0]][int(n.split("#")[1])] - out[ground][0] for n in names]


def _solve(t: dict, fit: dict, bands: list[float], free: list[str], ratio: float | None) -> dict[str, float]:
    """Dq, B (and C) for which the first-order energies meet the bands best."""
    from scipy.optimize import least_squares

    d, start = t["d_count"], [abs(t["reference"][p]) for p in free]

    def off(x):
        v = dict(zip(free, x * start, strict=True))
        c = v.get("C", (ratio or 4.5) * v["B"])
        return np.array(first_order(d, signed(t, v["Dq"]), v["B"], c, fit["ground"], fit["levels"])) - bands

    best = min((least_squares(off, [s] * len(free), bounds=(0.2, 4), diff_step=1e-4) for s in (0.8, 1.0, 1.2)),
               key=lambda f: f.cost)
    return dict(zip(free, (float(x) for x in best.x * start), strict=True))


def _c_by_chance(use: dict, own: str, dq: float, b: float, value: float) -> dict[str, bool]:
    """Per other task: does C band by band, at the same relative Dq and B, give the same relative wrong C?"""
    ref = {i: x[0]["reference"] for i, x in use.items() if "C" in x[3]}
    hit = {}
    for i in (x for x in ref if x != own):
        t, fit, bands, _v = use[i]
        cs = _c_alone(t, fit, bands, *(x / abs(ref[own][p]) * abs(ref[i][p]) for p, x in (("Dq", dq), ("B", b))))
        ratios = [c / ref[i]["C"] for c in cs]
        hit[i] = any(abs(q - 1) > t["tolerance"]["C"] and abs(value / ref[own]["C"] / q - 1) <= NEAR for q in ratios)
    return hit


def _c_alone(t: dict, fit: dict, bands: list[float], dq: float, b: float) -> list[float]:
    """C from each band by the formula, at a given Dq and B."""
    low, high = (first_order(t["d_count"], signed(t, dq), b, c, fit["ground"], fit["levels"]) for c in (3000.0, 4000.0))
    return [3000 + 1000 * (e - x) / (y - x) for x, y, e in zip(low, high, bands, strict=True) if abs(y - x) > 50]


def by_model_and_way(pair: list[dict], models: list[str]) -> list[dict]:
    """Runs of `pair.csv` counted per way of working and model, ways in `WAYS` order, models in the order given.

    Args:
        pair (list[dict]): one row per run with `way`, `model` and `kind`.
        models (list[str]): model ids in the order of the figure; a model without runs gets rows of zeros.

    Returns:
        list[dict]: one row per way and model with `n_runs` and one `n_<kind>` per kind of `KINDS`.
    """
    return [{"way": w, "model": m, "n_runs": sum((p["way"], p["model"]) == (w, m) for p in pair),
             **{f"n_{k}": sum((p["way"], p["model"], p["kind"]) == (w, m, k) for p in pair) for k in KINDS}}
            for w in WAYS for m in models]


def run(study: Study2) -> Result:
    from tsbench_explore import theme
    from tsbench_explore.scripts import ingredients, python_pieces

    tasks, refs = study.tasks(), study.references()
    require_octahedral(tasks, CASE)
    use, formula = {}, []
    for i, t in sorted(tasks.items()):
        ref, fit = t["reference"] or {}, (refs[i] or {}).get("global") or {}
        if not fit.get("levels") or not (ref.get("Dq") and ref.get("B")):
            continue
        bands, ratio = refs[i]["fitted_bands_cm1"], t["C_given"]
        ratio = float(ratio) if ratio else None
        free = ["Dq", "B"] + (["C"] if ref.get("C") and "C" in t["required"] else [])
        if len(bands) < len(free):
            continue
        v = _solve(t, fit, bands, free, ratio)
        use[i] = (t, fit, bands, v)
        formula += [{"task_id": i, "d": t["d_count"], "parameter": p, "reference": abs(ref[p]), "formula": v[p],
                     "ratio": v[p] / abs(ref[p]), "tolerance": t["tolerance"].get(p),
                     "formula_wrong": t["tolerance"].get(p) is not None
                     and abs(v[p] / abs(ref[p]) - 1) > t["tolerance"][p]} for p in free]
    other = {p: [f for f in formula if f["parameter"] == p and f["formula_wrong"]] for p in ("Dq", "B", "C")}
    values = []
    for r in study.rows:
        if r["task_id"] not in use:
            continue
        t, fit, bands, v = use[r["task_id"]]
        said = {}
        for p in ("Dq", "B", "C"):
            low, high = r[f"{p.lower()}_low"], r[f"{p.lower()}_high"]
            said[p] = number(r, p) or ((abs(float(low)) + abs(float(high))) / 2 if low and high else None)
        for p in v:
            if r[f"verdict_{p.lower()}"] not in WRONG or not said[p]:
                continue
            x, ref = said[p], abs(t["reference"][p])
            tries = [f["formula"] for f in other[p] if f["task_id"] == r["task_id"]]
            if p == "C" and said["Dq"] and said["B"]:
                tol = t["tolerance"]["C"]
                tries += [c for c in _c_alone(t, fit, bands, said["Dq"], said["B"]) if abs(c / ref - 1) > tol]
            rest = {i: False for i, y in use.items() if p in y[3] and i != r["task_id"]}
            rest |= {f["task_id"]: abs(x / ref / f["ratio"] - 1) <= NEAR for f in other[p] if f["task_id"] in rest}
            if p == "C" and said["Dq"] and said["B"]:
                alone = _c_by_chance(use, r["task_id"], said["Dq"], said["B"], x)
                rest = {i: h or alone.get(i, False) for i, h in rest.items()}
            values.append({"run_id": r["run_id"], "model": r["model"], "condition": r["condition"],
                           "task_id": r["task_id"], "parameter": p, "value": x,
                           "is_formula": any(abs(x / y - 1) <= NEAR for y in tries),
                           "by_chance": sum(rest.values()) / len(rest)})
    hit = {v["run_id"] for v in values if v["is_formula"]}
    wrong = {v["run_id"]: v for v in values}
    counts = [{"condition": c, "model": m, "n_runs_wrong_value": len(s), "n_runs_formula": sum(x in hit for x in s),
               "n_values": len(w), "n_values_formula": sum(x["is_formula"] for x in w),
               "n_values_by_chance": sum(x["by_chance"] for x in w)}
              for c in CONDITIONS for m in ("all", *dict.fromkeys(r["model"] for r in study.rows))
              for s in [[k for k, x in wrong.items() if x["condition"] == c and m in ("all", x["model"])]]
              for w in [[x for x in values if x["condition"] == c and m in ("all", x["model"])]]]
    same: dict[tuple, list[dict]] = {}
    for x in values:
        same.setdefault((x["condition"], x["model"], x["task_id"], x["parameter"]), []).append(x)
    steady = [k for k, s in same.items() if len(s) == 3 and max(x["value"] for x in s) <= (1 + NEAR) * min(
        x["value"] for x in s)]
    repeated = [{"condition": c, "n_repeated": len(s), "n_formula": sum(same[k][0]["is_formula"] for k in s)}
                for c in CONDITIONS for s in [[k for k in steady if k[0] == c]]]
    pair = []
    for r in study.rows:
        if r["task_id"] not in PAIR:
            continue
        way = {"A": "no tools", "C": "server"}.get(r["condition"])
        if way is None:
            code = [ingredients(p.tree) for p in python_pieces(study.transcript(r)) if p.tree]
            way = "shell, matrix" if any("eigenvalues" in c for c in code) else "shell, no matrix"
        kind = "right" if r["correct"] == "True" else "formula" if r["run_id"] in hit else outcome(r)
        pair.append({"task_id": r["task_id"], "model": r["model"], "k_index": r["k_index"], "way": way, "kind": kind})
    ways = [{"way": w, "n_runs": sum(p["way"] == w for p in pair),
             **{f"n_{k}": sum((p["way"], p["kind"]) == (w, k) for p in pair) for k in KINDS}}
            for w in WAYS]
    per_model = by_model_and_way(pair, list(theme.MODELS))
    t, fit, bands, v = use[CASE]
    ratio, at = float(t["C_given"]), t["reference"]
    lines = []
    for k in range(41):
        x = 2.2 + 0.05 * k
        full = {n: e for e, n in levels(6, 1000 * x, 1000.0, 1000 * ratio)[1]}
        flat = first_order(6, 1000 * x, 1000.0, 1000 * ratio, fit["ground"], fit["levels"])
        lines += [{"dq_over_b": x, "level": n, "matrix": full[n] / 1000, "formula": e / 1000}
                  for n, e in zip(fit["levels"], flat, strict=True)]
    points = []
    for name, dq, b in (("matrix", at["Dq"], at["B"]), ("formula", v["Dq"], v["B"])):
        full = {n: e for e, n in levels(6, dq, b, ratio * b)[1]}
        points += [{"by": name, "Dq": dq, "B": b, "level": n, "band_cm1": e, "e_over_b": e / b,
                    "back_cm1": full[n], "miss_cm1": full[n] - e} for n, e in zip(fit["levels"], bands, strict=True)]
    tables = {"formula.csv": formula, "values.csv": values, "counts.csv": counts, "pair.csv": pair, "ways.csv": ways,
              "ways_by_model.csv": per_model, "lines.csv": lines, "points.csv": points,
              "repeated.csv": repeated}
    return Result(
        name="wrong_matrix",
        question="Where do wrong values of Dq, B and C come from?",
        tables={k: (list(x[0]), x) for k, x in tables.items()},
        figure=figure,
        draws=["lines.csv", "points.csv", "ways.csv", "ways_by_model.csv", "counts.csv"],
        notes=["The runs with a shell chose their method themselves: association, not cause.",
               "Tasks with a series of complexes are left out."],
        simulation={"function": "tanabesugano.mcp._compute.compute_point",
                    "input": "every task with a reference, once with the full matrices and once at Dq = 1e7 cm-1",
                    "output": "formula.csv, lines.csv, points.csv"},
    )


def figure(folder: pathlib.Path, tables: dict[str, list[dict]]) -> list[str]:
    from matplotlib.patches import Patch

    from tsbench_explore import theme
    from tsbench_explore.levels import symbol

    ink, rule = (theme.COLOR[k] for k in ("ink", "rule"))
    label, note, panel = (theme.TEXT[k] for k in ("label", "note", "panel"))
    bad = theme.text_color(theme.OUTCOMES["wrong"])
    fig, (ax, bx, cx) = theme.figure("double", 80, 1, 3, width_ratios=[0.95, 0.62, 1.6])
    for n in dict.fromkeys(r["level"] for r in tables["lines.csv"]):
        rows = [r for r in tables["lines.csv"] if r["level"] == n]
        x = [r["dq_over_b"] for r in rows]
        ax.plot(x, [r["matrix"] for r in rows], color=ink, lw=theme.LINE["data"])
        ax.plot(x, [r["formula"] for r in rows], color=bad, lw=theme.LINE["data"], ls=(0, (4, 2)))
        ax.text(x[-1] + 0.05, rows[-1]["matrix"], symbol(n, gerade=True), va="center", fontsize=label)
    for by, color, dx in (("matrix", ink, -0.05), ("formula", bad, 0.05)):
        two = [p for p in tables["points.csv"] if p["by"] == by]
        at = two[0]["Dq"] / two[0]["B"]
        ax.plot([at] * 2, [p["e_over_b"] for p in two], "o-", color=color, ms=4, lw=theme.LINE["thin"])
        ax.text(at + dx, 42.5 if by == "matrix" else 24.5, f"{by}\n$B$ = {two[0]['B']:.0f}", color=color, ha="center",
                va="bottom" if by == "matrix" else "top", fontsize=label, linespacing=1.3)
    ax.set(xlim=(2.2, 4.5), ylim=(16, 56), xlabel="$Dq/B$", ylabel="$E/B$")
    ax.set_title("1  The two bands on the diagram", fontsize=label, loc="left")
    back = [p for p in tables["points.csv"] if p["by"] == "formula"]
    for p in back:
        bx.plot([0, 1], [p["band_cm1"]] * 2, color=ink, lw=theme.LINE["strong"])
        bx.plot([1.6, 2.6], [p["back_cm1"]] * 2, color=bad, lw=theme.LINE["strong"])
        bx.plot([1, 1.6], [p["band_cm1"], p["back_cm1"]], color=rule, lw=theme.LINE["thin"])
        up = 1 if p["miss_cm1"] > 0 else -1
        bx.text(2.1, p["back_cm1"] + up * 220, f"{p['miss_cm1']:+.0f}", ha="center", fontsize=label,
                va="bottom" if up > 0 else "top", color=bad)
        bx.text(0.5, p["band_cm1"] - up * 220, f"{p['band_cm1']:.0f}", ha="center", fontsize=label,
                va="top" if up > 0 else "bottom")
    bx.set(xlim=(-0.2, 2.8), ylim=(16600, 29000), yticks=[])
    bx.set_xticks([0.5, 2.1], ["bands\n(cm$^{-1}$)", "levels at the\nformula values"])
    bx.tick_params(axis="both", which="both", length=0)
    bx.spines[["left", "bottom"]].set_visible(False)
    bx.set_title("2  Back to the levels", fontsize=label, loc="left")
    kinds = {k: "wrong" if k == "formula" else k for k in KINDS}
    _runs_per_model(cx, tables, kinds)
    handles = [ax.plot([], [], color=ink)[0], ax.plot([], [], color=bad, ls=(0, (4, 2)))[0],
               *(Patch(**theme.area(theme.OUTCOMES[t])) for t in kinds.values())]
    fig.legend(handles, ["full matrix", "formula without interaction", "correct", "value of the formula",
                         "other calculation error", "judgment error", "no answer"],
               loc="outside lower center", ncols=4, frameon=False, fontsize=note)
    card = theme.Card(
        "Where do wrong values of Dq, B and C come from?",
        "the diagram with both ways to calculate, the levels at the wrong answer, all runs per model and way",
        (
            ("answered against right B", "hides the cause"),
            ("bars per formula", "lose the spectrum"),
        ),
    )
    return theme.finish(fig, folder, "wrong_matrix", card)



def _runs_per_model(cx, tables: dict[str, list[dict]], kinds: dict[str, str]) -> list[dict]:
    """Panels 3 and 4: one row per model, one column of squares per way, then the formula count over all spectra.

    Args:
        cx: the axes of the panel.
        tables (dict[str, list[dict]]): the delivered tables; reads `ways.csv`, `ways_by_model.csv`, `counts.csv`.
        kinds (dict[str, str]): kind of run to the outcome token that colors its square, in drawing order.

    Returns:
        list[dict]: the condition A rows of `counts.csv` of the models with wrong values, the highest share on the
        formula first.
    """
    from tsbench_explore import theme
    from tsbench_explore.shapes import square

    note, label = theme.TEXT["note"], theme.TEXT["label"]
    rows = {(r["way"], r["model"]): r for r in tables["ways_by_model.csv"]}
    alone = {r["model"]: r for r in tables["counts.csv"] if r["condition"] == "A"}
    step, gap = 1.25, 7.6
    head = {"no tools": "no tools", "shell, no matrix": "shell,\nno matrix", "shell, matrix": "shell,\nmatrix",
            "server": "server"}
    for j, w in enumerate(tables["ways.csv"]):
        cx.text(gap * j, -0.35, f"{head[w['way']]}\n{w['n_right']}/{w['n_runs']} correct", fontsize=note,
                va="bottom", linespacing=1.2)
        for i, m in enumerate(theme.MODELS):
            r, k = rows[w["way"], m], 0
            for kind, token in kinds.items():
                for _ in range(r[f"n_{kind}"]):
                    cx.add_patch(square(gap * j + k, step * i, token))
                    k += 1
    end = gap * len(tables["ways.csv"]) + 0.4
    cx.plot([end - 0.8] * 2, [-4.2, step * len(theme.MODELS) - 0.4], color=theme.COLOR["grid"], lw=theme.LINE["thin"])
    cx.text(end, -0.35, "wrong values\non the formula,\nno tools", fontsize=note, va="bottom", linespacing=1.2)
    for i, m in enumerate(theme.MODELS):
        a = alone[m]
        cx.text(end, step * i + 0.44, f"{a['n_values_formula']} of {a['n_values']}", fontsize=label, va="center")
    cx.set_yticks([step * i + 0.44 for i in range(len(theme.MODELS))],
                  [t["label"] for t in theme.MODELS.values()])
    cx.set_xticks([])
    cx.tick_params(axis="both", which="both", length=0)
    cx.spines[:].set_visible(False)
    cx.grid(False)
    cx.set(xlim=(-0.2, end + 5.4), ylim=(step * len(theme.MODELS) + 0.1, -7), aspect="equal")
    cx.text(-0.2, -5.4, "3  All runs on two low-spin d$^6$ spectra", fontsize=label, va="bottom")
    cx.text(end, -5.4, "4  All spectra", fontsize=label, va="bottom")
    shown = [alone[m] for m in theme.MODELS if alone[m]["n_values"]]
    return sorted(shown, key=lambda a: -a["n_values_formula"] / a["n_values"])
