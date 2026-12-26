"""Wrong values that turn a complex into one with another ground state.

Data: Dq, B and C of every run on the spectra near the spin crossover (d4 to d7, scores.csv), the ground term of the
reference. Simulation: the lowest term at the values of each answer, and for the example the two lowest terms over C.
An error is counted where the run stated all three values; `counts.csv` holds the number that did not.

`causes.csv` asks which value brings the other spin state. For each error that changes it, one value at a time is set to
the reference: `n_restored` counts how often this brings the right state back. `n_only_wrong` counts the errors in which
this value alone is out of tolerance. These counts name no cause.

The example is one run on K4-07 that calls the complex high-spin while its own values make it low-spin; there only C is
wrong. The spectrum with solutions on the other side (K4-08) is left out: there the other ground state is no error.

Falsifier: the ground term at the answered values is that of the reference in every calculation error.
"""

from __future__ import annotations

import json
import pathlib

from tsbench_explore.data import CONDITIONS, Study2
from tsbench_explore.error_stages import outcome
from tsbench_explore.levels import levels, require_octahedral
from tsbench_explore.reading import number, signed
from tsbench_explore.record import Result

__all__ = ["by_model", "causes", "run"]

TWO_SOLUTIONS = "S2-C-K4_crossover_freeC-08"  # a low-spin and a high-spin complex fit; see second_solution
CASE = ("S2-C-K4_crossover_freeC-07", "deepseek-v4.1-flash-1017", "A", "1")
PAIR = ("4_T_1#0", "2_E#0")
PARAMETERS = ("Dq", "B", "C")


def _gap(dq: float, b: float, c: float) -> float:
    """Lowest doublet minus lowest quartet of d7, in cm-1."""
    ground, found = levels(7, dq, b, c)
    at = {n: e for e, n in [(0.0, f"{ground}#0"), *found]}
    return at[PAIR[1]] - at[PAIR[0]]


def by_model(runs: list[dict], models: list[str]) -> list[dict]:
    """Calculation errors with a ground term counted per condition and model.

    Args:
        runs (list[dict]): rows of `runs.csv`.
        models (list[str]): model ids in the order of the figure; a model without errors gets zeros.

    Returns:
        list[dict]: one row per condition and model with `n_errors` and, of these, `n_other_spin`.
    """
    out = []
    for c in CONDITIONS:
        for m in models:
            s = [r for r in runs if (r["condition"], r["model"], r["outcome"]) == (c, m, "calculation") and r["ground"]]
            out.append({"condition": c, "model": m, "n_errors": len(s),
                        "n_other_spin": sum(r["other_spin"] for r in s)})
    return out


def causes(runs: list[dict]) -> list[dict]:
    """Per parameter, its part in the errors that change the spin state.

    Args:
        runs (list[dict]): rows of `runs.csv`.

    Returns:
        list[dict]: one row per parameter with `n_other_spin`, the errors that change the spin state, and of these the
        ones where it is out of tolerance (`n_wrong`), alone out of tolerance (`n_only_wrong`), and where its right
        value brings the right state back (`n_restored`).
    """
    hit = [r for r in runs if r["outcome"] == "calculation" and r["other_spin"]]
    return [{"parameter": p, "n_other_spin": len(hit), "n_wrong": sum(p in r["wrong"].split() for r in hit),
             "n_only_wrong": sum(r["wrong"] == p for r in hit), "n_restored": sum(r[f"restored_by_{p}"] for r in hit)}
            for p in PARAMETERS]


def run(study: Study2) -> Result:
    from tsbench_explore import theme

    tasks, refs = study.tasks(), study.references()
    require_octahedral(tasks, CASE[0])
    runs, case = [], []
    for r in study.rows:
        t = tasks[r["task_id"]]
        if r["class"] != "K4_crossover_freeC" or r["task_id"] == TWO_SOLUTIONS:
            continue
        v = [number(r, p) for p in ("Dq", "B", "C")]
        ground = levels(t["d_count"], signed(t, v[0]), v[1], v[2])[0] if all(v) else ""
        ref = refs[r["task_id"]]["global"]["ground"]
        fixed = {}
        for k, p in enumerate(PARAMETERS):
            x = [*v[:k], abs(t["reference"][p]), *v[k + 1 :]]
            fixed[f"restored_by_{p}"] = (
                levels(t["d_count"], signed(t, x[0]), x[1], x[2])[0][0] == ref[0] if ground else None)
        runs.append({"run_id": r["run_id"], "model": r["model"], "condition": r["condition"], "task_id": r["task_id"],
                     "outcome": outcome(r), "ground": ground, "ground_reference": ref,
                     "other_spin": ground[0] != ref[0] if ground else None, **fixed,
                     "wrong": " ".join(p for p in PARAMETERS if r[f"verdict_{p.lower()}"] == "out_of_tolerance")})
        if (r["task_id"], r["model"], r["condition"], r["k_index"]) == CASE:
            case = [{"by": "reference", **{p: t["reference"][p] for p in ("Dq", "B", "C")}},
                    {"by": "answer", "Dq": v[0], "B": v[1], "C": v[2]}]
            says = json.loads(r["answer_json"]).get("reason") or ""
    for x in case:
        x["doublet_above_quartet_cm1"] = _gap(x["Dq"], x["B"], x["C"])
    counts = [{"condition": c, "n_errors": len(s), "n_other_spin": sum(x["other_spin"] for x in s),
               "n_right": sum(x["condition"] == c and x["outcome"] == "right" for x in runs),
               "n_without_a_value": sum(
                   x["condition"] == c and x["outcome"] == "calculation" and not x["ground"] for x in runs),
               "n_other_spin_not_c_alone": sum(x["other_spin"] and x["wrong"] != "C" for x in s)}
              for c in CONDITIONS
              for s in [[x for x in runs if x["condition"] == c and x["outcome"] == "calculation" and x["ground"]]]]
    lines = [{"by": x["by"], "C": 2400 + 100 * k, "gap_cm1": _gap(x["Dq"], x["B"], 2400 + 100 * k)}
             for x in case for k in range(18)]
    said = [{"run": "/".join(CASE), "reason": says}]
    tables = {"runs.csv": runs, "case.csv": case, "lines.csv": lines, "counts.csv": counts, "said.csv": said,
              "by_model.csv": by_model(runs, list(theme.MODELS)), "causes.csv": causes(runs)}
    return Result(
        name="other_spin", question="Do wrong values change the spin state of the complex?",
        tables={k: (list(x[0]), x) for k, x in tables.items()}, figure=figure,
        draws=["case.csv", "lines.csv", "counts.csv", "by_model.csv"],
        notes=["The model of every answer stands in runs.csv.",
               "K4-08 is left out: its bands also belong to a high-spin complex."],
        simulation={"function": "tanabesugano.mcp._compute.compute_point",
                    "input": "Dq, B, C of every answer on the spectra near the crossover",
                    "output": "runs.csv, case.csv, lines.csv"},
    )


def figure(folder: pathlib.Path, tables: dict[str, list[dict]]) -> list[str]:
    from tsbench_explore import theme
    from tsbench_explore.levels import symbol
    from tsbench_explore.shapes import square

    label, note = theme.TEXT["label"], theme.TEXT["note"]
    good, bad = (theme.text_color(theme.OUTCOMES[k]) for k in ("right", "wrong"))
    color = {"reference": good, "answer": bad}
    fig, (ax, bx, cx) = theme.figure("double", 104, 1, 3, width_ratios=[1.2, 0.75, 1.15])
    ax.axhspan(-5000, 0, color=theme.COLOR["region"], lw=0)
    ax.axhline(0, color=theme.COLOR["rule"], lw=theme.LINE["thin"])
    for x in tables["case.csv"]:
        rows = [r for r in tables["lines.csv"] if r["by"] == x["by"]]
        ax.plot([r["C"] for r in rows], [r["gap_cm1"] for r in rows], color=color[x["by"]], lw=theme.LINE["data"])
        ax.plot(x["C"], x["doublet_above_quartet_cm1"], "o", ms=6, color=color[x["by"]])
        up = x["by"] == "reference"
        ax.annotate(f"{x['by']}\n$C$ = {x['C']:.0f}", (x["C"], x["doublet_above_quartet_cm1"]), (0, 9 if up else -9),
                    textcoords="offset points", ha="right" if up else "left", va="bottom" if up else "top",
                    fontsize=label, color=color[x["by"]])
    ax.text(4080, 200, "high spin", fontsize=note, ha="right", va="bottom")
    ax.text(4080, -200, "low spin", fontsize=note, ha="right", va="top")
    ax.set(xlim=(2400, 4100), ylim=(-5000, 5000), xlabel="$C$ (cm$^{-1}$)",
           ylabel=f"{symbol(PAIR[1], gerade=True)} above {symbol(PAIR[0], gerade=True)} (cm$^{{-1}}$)")
    ax.set_title("1  A smaller $C$ crosses the border", fontsize=label, loc="left")
    for k, x in enumerate(tables["case.csv"]):
        e = {PAIR[0]: max(0, -x["doublet_above_quartet_cm1"]), PAIR[1]: max(0, x["doublet_above_quartet_cm1"])}
        for n, y in e.items():
            bx.plot([k, k + 0.55], [y] * 2, color=color[x["by"]], lw=2 * theme.LINE["strong"], solid_capstyle="butt")
            bx.text(k + 0.62, y, symbol(n, gerade=True), va="center", fontsize=label)
        bx.text(k + 0.27, -500, "high spin" if x["doublet_above_quartet_cm1"] > 0 else "low spin", ha="center",
                va="top", fontsize=label)
        bx.text(k + 0.27, -900, x["by"], ha="center", va="top", fontsize=note)
        bx.text(k + 0.27, max(e.values()) + 90, f"{max(e.values()):.0f}", ha="center", va="bottom", fontsize=note)
    bx.set(xlim=(-0.1, 1.95), ylim=(-1300, 4200))
    bx.axis("off")
    bx.set_title("2  The two lowest terms", fontsize=label, loc="left")
    names = {"A": "no tools", "B": "shell", "C": "server"}
    y = 0.0
    for r in tables["counts.csv"]:
        cx.text(0, y - 0.3, f"{names[r['condition']]}:  {r['n_other_spin']} of {r['n_errors']} change the ground state",
                fontsize=note, va="bottom")
        for m in (m for m in tables["by_model.csv"] if m["condition"] == r["condition"]):
            cx.text(-0.5, y + 0.44, theme.MODELS[m["model"]]["label"], ha="right", va="center", fontsize=note)
            for k in range(m["n_errors"]):
                cx.add_patch(square(k, y, "wrong" if k < m["n_other_spin"] else "calculation"))
            text = f"{m['n_other_spin']} of {m['n_errors']}" if m["n_errors"] else "0"
            cx.text(m["n_errors"] + (0.3 if m["n_errors"] else 0), y + 0.44, text, va="center", fontsize=note)
            y += 1.15
        y += 1.9
    cx.set(xlim=(-4.6, 17), ylim=(y - 1.9, -1.4), aspect="equal")
    cx.axis("off")
    cx.set_title("3  Calculation errors near the crossover", fontsize=label, loc="left")
    from matplotlib.patches import Patch

    fig.legend([Patch(facecolor=theme.OUTCOMES[t]["color"]) for t in ("wrong", "calculation")],
               ["wrong values, other ground state", "wrong values, correct ground state"], loc="outside lower center",
               ncols=2, frameon=False, fontsize=note)
    card = theme.Card(
        "Do wrong values change the spin state of the complex?",
        "the energy between the two lowest terms over C, the terms of one answer, all such errors",
        (
            ("bars of the error in C", "hide the spin state"),
            ("full diagram", "hides the crossing"),
        ),
    )
    return theme.finish(fig, folder, "other_spin", card)
