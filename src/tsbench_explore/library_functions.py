"""Which library functions the programs really name, step by step: eigenvalues, fit, angular part.

Data: the Python of the runs with the shell (transcripts), read as text and never run. The base is every run with at
least one program that parses, as in `script_style` and `script_circle`. Rules and their checked error stand in
`library_calls`: 396 resolved names read by eye, none wrong, 2 missed.

`steps.csv` counts the runs per step; a run can show several. The own closed root is a square root of a quadratic form
in the parameters, as for a 2 x 2 block; the polynomial roots of NumPy count there too (one run). An own grid is a loop
over parameter values that keeps the best one without an optimizer. A 3j function of the model's own is no row here:
`script_style` counts it.

`functions.csv` holds every NumPy, SciPy and SymPy function. `missing.csv` lists the NumPy and SciPy names that the
installed versions do not have, the versions that the shell of the study had; `scipy.special.sph_harm` is the common
one, replaced by `sph_harm_y`. The programs may catch the error, so a missing name is no failed run.

`agreement.csv` compares this reading with two others. `script_style` names one source of the angular coefficients per
run, SymPy first; `script_circle` goes by the last part of a name. The three find the same runs but one, a Haiku run
that brings in the spherical harmonics with a text edit, which only `library_calls` follows. `script_style` gives
fewer runs that integrate the orbitals, because it counts a run that also calls SymPy under SymPy only.

Falsifier: the six models use the same functions for each step.
"""

from __future__ import annotations

import pathlib
from collections import Counter
from importlib.metadata import version

from tsbench_explore.data import Study2
from tsbench_explore.library_calls import GRID, ROOT, STEPS, exists, program_trees, steps, uses
from tsbench_explore.record import Result
from tsbench_explore.script_style import angular_source
from tsbench_explore.scripts import ingredients, python_pieces

__all__ = ["ROWS", "run"]

ROWS = {  # drawn, in this order
    "eigvalsh": "eigvalsh", "eigh": "eigh", "general solver (eig, eigvals)": "eig, eigvals",
    ROOT: "own closed root",
    "least_squares": "least_squares", "minimize": "minimize", "fsolve": "fsolve", "brentq": "brentq", "root": "root "
    "(scipy.optimize)",
    "differential_evolution": "differential_evolution", GRID: "own grid",
    "gaunt": "SymPy gaunt", "wigner_3j": "SymPy wigner_3j", "spherical harmonics": "spherical harmonics, integrated",
}
HEADS = {"eigenvalues": "1  Eigenvalues", "fit": "2  Fit of the parameters", "angular part": "3  Angular part"}
CHECKED = ("numpy", "scipy")
PRIVATE = ("__version__", "__file__", "__doc__")


def _agreement(readings: list[dict], models: list[str]) -> list[dict]:
    """Runs that two readings share and that only one of them finds, per model.

    Args:
        readings (list[dict]): per run its `model` and, per comparison, a pair (found here, found there).
        models (list[str]): model ids in the order of the figure.
    """
    out = []
    for name in (k for k in readings[0] if k != "model"):
        for m in models:
            n = Counter(r[name] for r in readings if r["model"] == m)
            out.append({"comparison": name, "model": m, "n_both": n[True, True], "n_only_here": n[True, False],
                        "n_only_there": n[False, True]})
    return out


def run(study: Study2) -> Result:
    from tsbench_explore import theme

    base, shown, named, readings = Counter(), Counter(), Counter(), []
    for r in study.rows:
        if r["condition"] != "B":
            continue
        tr = study.transcript(r)
        if not (trees := program_trees(tr)):
            continue
        m, found = r["model"], uses(trees)
        base[m] += 1
        here = steps(trees, found)
        shown.update((m, s) for s in here)
        named.update((m, p) for p in {u.path for u in found} if not p.startswith("method."))
        plain = [p.tree for p in python_pieces(tr) if p.tree]
        sympy = any(u.path.startswith("sympy.physics") and u.path.rsplit(".", 1)[-1]
                    in ("gaunt", "real_gaunt", "wigner_3j", "wigner_6j", "clebsch_gordan", "CG") for u in found)
        blocks = set().union(*(ingredients(t) for t in plain))
        solver = any(STEPS[s] == "eigenvalues" and s != ROOT for s in here)
        readings.append({"model": m, "script_style: SymPy's Wigner or Gaunt": (sympy, angular_source(plain) == "sympy"),
                         "script_circle: Wigner or Gaunt": (sympy, "wigner" in blocks),
                         "script_circle: spherical harmonics": ("spherical harmonics" in here, "harmonics" in blocks),
                         "script_circle: eigenvalues": (solver, "eigenvalues" in blocks)})
    models = list(theme.MODELS)
    counts = [{"group": g, "step": s, "drawn": s in ROWS, "model": m, "n_runs": shown[m, s], "n_with_program": base[m],
               "share": shown[m, s] / base[m]} for s, g in STEPS.items() for m in models]
    paths = sorted({p for _m, p in named}, key=lambda p: (-sum(named[m, p] for m in models), p))
    functions = [{"function": p, "model": m, "n_runs": named[m, p], "n_with_program": base[m]}
                 for p in paths if p.split(".")[0] in (*CHECKED, "sympy") and "." in p for m in models]
    gone = [p for p in paths if p.startswith(tuple(f"{x}." for x in CHECKED)) and not p.endswith(PRIVATE)
            and not exists(p)]
    missing = [{"function": p, "library": (x := p.split(".")[0]), "installed": version(x), "model": m,
                "n_runs": named[m, p], "n_with_program": base[m]} for p in gone for m in models]
    tables = {"steps.csv": counts, "missing.csv": missing, "functions.csv": functions,
              "agreement.csv": _agreement(readings, models)}
    return Result(
        name="library_functions",
        question="Which library functions do the programs use?",
        tables={k: (list(v[0]), v) for k, v in tables.items()}, figure=figure, draws=["steps.csv"],
        notes=["Names in the text of the programs; a name is no proof that the line ran.",
               "Resolver checked by eye: 396 names, 0 wrong, 2 missed.",
               "script_style and script_circle find the same runs except one Haiku run whose spherical harmonics stand "
               "in a text edit; script_style counts each run once, SymPy first, so its row of integrated orbitals is "
               "smaller."],
    )


def figure(folder: pathlib.Path, tables: dict[str, list[dict]]) -> list[str]:
    from matplotlib.cm import ScalarMappable
    from matplotlib.patches import Rectangle

    from tsbench_explore import theme

    label, note, panel = (theme.TEXT[k] for k in ("label", "note", "panel"))
    names = {m: t["label"] for m, t in theme.MODELS.items()}
    n = {(r["step"], r["model"]): r for r in tables["steps.csv"]}
    cmap, norm = theme.share_map()
    fig, ax = theme.figure("double", 122)
    y, at, last = 0.0, {}, None
    for s in ROWS:
        g = n[s, next(iter(names))]["group"]
        if g != last:
            y += 1.15 if last else 0
            ax.text(-0.5, y - 0.72, HEADS[g], va="center", fontsize=panel)
            last = g
        at[s] = y
        y += 1
    for s, y in at.items():
        for x, m in enumerate(names):
            v = n[s, m]["share"]
            ax.add_patch(Rectangle((x - 0.5, y - 0.5), 1, 1, facecolor=cmap(norm(v)), edgecolor=theme.COLOR["paper"],
                                   linewidth=theme.LINE["data"]))
            ax.text(x, y, n[s, m]["n_runs"], ha="center", va="center", fontsize=label,
                    color=theme.COLOR["paper" if v > 0.6 else "ink"])
    ax.set(xlim=(-0.5, len(names) - 0.5), ylim=(max(at.values()) + 0.5, -1.2))
    ax.set_yticks(list(at.values()), [ROWS[s] for s in at], fontsize=label)
    ax.set_xticks(range(len(names)), [f"{t}\n{n['eigh', m]['n_with_program']} runs" for m, t in names.items()],
                  fontsize=label)
    ax.tick_params(axis="both", which="both", length=0, labeltop=True, labelbottom=False)
    ax.spines[:].set_visible(False)
    bar = fig.colorbar(ScalarMappable(norm, cmap), ax=ax, aspect=24, pad=0.01)
    bar.set_ticks([0, 0.5, 1], labels=["0", "50 %", "100 %"])
    bar.set_label("Share of the runs with a program", fontsize=note)
    card = theme.Card(
        "Which library functions do the programs use?",
        "one row per function and one column per model, grouped by the step of the calculation",
        (
            ("one bar chart per library", "hides which step a function serves"),
            ("list of all functions", "holds more than two hundred names"),
        ),
    )
    return theme.finish(fig, folder, "library_functions", card)
