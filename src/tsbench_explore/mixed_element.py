"""One wrong matrix element: why simple spectra fail in the shell although a program is written.

A 2 x 2 matrix gives the T1 levels of highest spin (d2, d3, d7, d8). Two coupling schemes are correct:
    weak-field scheme    diagonal -6 Dq and 15 B, coupling 4 Dq
    strong-field scheme  diagonal -8 Dq - 5 B and 2 Dq + 4 B, coupling 6 B
A mixed version takes the diagonal of the first (15 B, or 15 B + 6 Dq) and a coupling of the second kind (6 B or 4 B).

Data: the Python the models wrote in the shell (transcripts; read as text, never run), and the answered Dq and B.
Computation: for every task with three spin-allowed bands, the Dq and B that solve the bands best with each version. An
answer is the solution of a version when Dq and B agree within 1 %. `typed` is what the code of a run holds: a coupling
in B beside a diagonal with 15 B (mixed), a correct block, both, or no such block that this reader finds. The reader was
checked by eye on Sonnet's programs only. In the programs of the other models it takes other code for such a block and
misses correct ones, so `typed` is "not checked" there and no statement uses it.

The claim rests on the recomputed solutions. That runs with the mixed matrix are right less often is an association.

Falsifier: the answers of the other models are solutions of a mixed version as often.
"""

from __future__ import annotations

import ast
import itertools
import pathlib

import numpy as np

from tsbench_explore.data import Study2
from tsbench_explore.error_stages import outcome
from tsbench_explore.reading import number
from tsbench_explore.record import Result

__all__ = ["GROUPS", "VERSIONS", "by_model", "kind", "run", "t1_levels", "typed"]

CASE = "S2-C-K3_fullspectrum-08"
VERSIONS = {"correct": None, "6B, 15B + 6Dq": (6, 1), "6B, 15B": (6, 0), "4B, 15B + 6Dq": (4, 1), "4B, 15B": (4, 0)}
SPIN = {2: "3", 3: "4", 7: "4", 8: "3"}
NEAR = 0.01
SONNET = "claude-sonnet-5-5"  # the only model whose typed matrices are read
UNREAD = "not checked"
GROUPS = {"mixed": ("mixed",), "correct": ("correct", "both"), "not found": ("not found",)}
KINDS = ("right", "wrong", "calculation", "judgment", "none")


def t1_levels(dq: float, b: float, sign: int, version: str = "correct") -> list[float]:
    """The three spin-allowed energies; `sign` is 1 for a T1 ground term from F (d2, d7), -1 for A2 (d3, d8)."""
    mixed = VERSIONS[version]
    low, high = -6 * dq * sign, 15 * b + (6 * dq * sign * mixed[1] if mixed else 0)
    off = mixed[0] * b if mixed else 4 * dq
    mean, half = (low + high) / 2, float(np.hypot((low - high) / 2, off))
    if sign > 0:
        g = mean - half
        return sorted([2 * dq - g, 12 * dq - g, 2 * half])
    return sorted([10 * dq, mean - half + 12 * dq, mean + half + 12 * dq])


def _solve(bands: list[float], sign: int, version: str) -> tuple[float, float, float]:
    """(Dq, B, misfit) of the best solution; of four bands the best three."""
    from scipy.optimize import least_squares

    best = None
    for three in itertools.combinations(sorted(bands), 3):
        for scale, b0 in itertools.product((0.6, 1.0, 1.4), (400, 700, 1000)):
            f = least_squares(lambda x, y=three: np.array(t1_levels(x[0], x[1], sign, version)) - y,
                              [three[0] / (8.5 if sign > 0 else 10) * scale, b0], x_scale=[1000, 700])
            if f.x.min() > 0 and (best is None or f.cost < best[2]):
                best = (float(f.x[0]), float(f.x[1]), float(f.cost))
    return best[0], best[1], float(np.sqrt(2 * best[2] / 3))


def typed(trees: list[ast.Module]) -> str:
    found = set()
    for node in (x for t in trees for x in ast.walk(t)):
        text = ast.unparse(node) if isinstance(node, ast.List | ast.Call) else ""
        if isinstance(node, ast.List) and len(node.elts) == 2 and all(
                isinstance(q, ast.List) and len(q.elts) == 2 for q in node.elts):
            off = ast.unparse(node.elts[0].elts[1])
            if "15" in text and any(isinstance(y, ast.Name) for y in ast.walk(node)):
                found |= {"mixed"} if "B" in off else {"correct"} if "D" in off else set()
            elif "5 * B" in text and "B" in off:
                found.add("correct")
        elif isinstance(node, ast.Call) and getattr(node.func, "attr", getattr(node.func, "id", "")) == "sqrt":
            if ("7.5 * B" in text and "36 * B" in text) or ("15 * B" in text and "144 * B * B" in text):
                found.add("mixed")
            elif ("225 * B" in text and "100 * D" in text) or ("15 * B" in text and "64 * D" in text):
                found.add("correct")
    return "both" if len(found) == 2 else found.pop() if found else "not found"


def kind(run: dict) -> str:
    """The outcome token of a run's square: right, a wrong solution of a mixed matrix, or the other outcome.

    Args:
        run (dict): a row of `runs.csv` with `outcome` and `solution_of`.

    Returns:
        str: "right" when right, else "wrong" when the answer solves a mixed matrix, else the outcome.
    """
    if run["outcome"] == "right":
        return "right"
    return "wrong" if run["solution_of"] == "mixed" else run["outcome"]


def by_model(runs: list[dict], models: list[str]) -> list[dict]:
    """Per model: how many runs were right, and how many wrong answers solve a mixed matrix.

    `n_wrong_values` and `n_mixed_solution` follow `models.csv`: wrong runs that gave Dq and B, and those of them
    that solve a mixed version.

    Args:
        runs (list[dict]): rows of `runs.csv`.
        models (list[str]): model ids in the order of the figure; a model without runs gets a row of zeros.

    Returns:
        list[dict]: one row per model with `n_runs`, `n_right`, `n_wrong_values` and `n_mixed_solution`.
    """
    out = []
    for m in models:
        mine = [x for x in runs if x["model"] == m]
        wrong = [x for x in mine if x["values"] and x["outcome"] != "right"]
        out.append({"model": m, "n_runs": len(mine),
                    "n_right": sum(x["outcome"] == "right" for x in mine), "n_wrong_values": len(wrong),
                    "n_mixed_solution": sum(x["solution_of"] == "mixed" for x in wrong)})
    return out


def run(study: Study2) -> Result:
    from tsbench_explore import theme
    from tsbench_explore.scripts import python_pieces

    use = {}
    for i, t in sorted(study.tasks().items()):
        labels, spin = t["band_labels"] or [], SPIN.get(t["d_count"], "-")
        if t["answer_schema"] == "series_v3" or not (t["bands_cm1"] and t["geometry"]):
            continue
        bands = [x for x, n in zip(t["bands_cm1"], labels, strict=False)
                 if n in ("allowed", "lowest_allowed") or n.startswith(f"{spin}_")]
        if len(bands) >= 3:
            d = t["d_count"] if t["geometry"] == "Oh" else 10 - t["d_count"]
            use[i] = (1 if d in (2, 7) else -1, bands)
    solved = {(i, v): _solve(bands, sign, v) for i, (sign, bands) in use.items() for v in VERSIONS}
    solutions = [{"task_id": i, "version": v, "Dq": s[0], "B": s[1], "misfit_cm1": s[2]}
                 for (i, v), s in solved.items()]
    runs = []
    for r in study.rows:
        i = r["task_id"]
        if r["condition"] != "B" or i not in use:
            continue
        dq, b = number(r, "Dq"), number(r, "B")
        is_of = [v for v in VERSIONS if dq and b and all(
            abs(x / y - 1) <= NEAR for x, y in zip((dq, b), solved[i, v], strict=False))]
        trees = [p.tree for p in python_pieces(study.transcript(r)) if p.tree]
        runs.append({"run_id": r["run_id"], "model": r["model"], "task_id": i, "k_index": r["k_index"],
                     "outcome": outcome(r), "values": bool(dq and b),
                     "typed": typed(trees) if r["model"] == SONNET else UNREAD,
                     "solution_of": "correct" if "correct" in is_of else "mixed" if is_of else ""})
        runs[-1]["kind"] = kind(runs[-1])
    sonnet = [r for r in runs if "sonnet" in r["model"]]
    counts = [{"typed": k, "n_runs": len(s), "n_right": sum(x["outcome"] == "right" for x in s),
               "n_mixed_solution": sum(x["solution_of"] == "mixed" and x["outcome"] != "right" for x in s),
                             **{f"n_other_{o}": sum(x["outcome"] == o and x["solution_of"] != "mixed" for x in s)
                  for o in ("calculation", "judgment", "none")}}
              for k in ("mixed", "correct", "both", "not found") for s in [[x for x in sonnet if x["typed"] == k]]]
    models = [{"models": n, "n_wrong_values": len(s), "n_mixed_solution": sum(x["solution_of"] == "mixed" for x in s)}
              for n, pick in (("Sonnet", True), ("the other five", False))
              for s in [[x for x in runs if ("sonnet" in x["model"]) == pick and x["values"]
                         and x["outcome"] != "right"]]]
    sign, bands = use[CASE]
    lines = [{"version": v, "dq_over_b": 0.04 * k, **{f"e{j}": e for j, e in
              enumerate(t1_levels(0.04 * k, 1.0, sign, v))}} for v in list(VERSIONS)[:2] for k in range(51)]
    case = []
    for v in list(VERSIONS)[:2]:
        dq, b, miss = solved[CASE, v]
        e = t1_levels(dq, b, sign, v)
        case += [{"version": v, "Dq": dq, "B": b, "misfit_cm1": miss, "level_cm1": x,
                  "band_cm1": min(bands, key=lambda y, z=x: abs(y - z))} for x in e]
    answers = [{"k_index": r["k_index"], "typed": r["typed"], "solution_of": r["solution_of"], "outcome": r["outcome"]}
               for r in sonnet if r["task_id"] == CASE]
    tables = {"solutions.csv": solutions, "runs.csv": runs, "counts.csv": counts, "models.csv": models,
              "by_model.csv": by_model(runs, list(theme.MODELS)), "lines.csv": lines, "case.csv": case,
              "case_runs.csv": answers}
    return Result(
        name="mixed_element", question="Why do runs miss simple spectra although they write a program?",
        tables={k: (list(x[0]), x) for k, x in tables.items()}, figure=figure,
        draws=["runs.csv", "by_model.csv", "lines.csv", "case.csv"],
        notes=["What a program typed is read for Sonnet only."],
    )


def figure(folder: pathlib.Path, tables: dict[str, list[dict]]) -> list[str]:
    from matplotlib.patches import Patch

    from tsbench_explore import theme

    label, note, ink = theme.TEXT["label"], theme.TEXT["note"], theme.COLOR["ink"]
    bad = theme.text_color(theme.OUTCOMES["wrong"])
    fig, axs = theme.figure("double", 126, 2, 2, width_ratios=[1.15, 1], height_ratios=[1.4, 1])
    ax, bx = axs[0]
    for a in axs[1]:
        a.remove()
    cx = fig.add_subplot(axs[0, 0].get_gridspec()[1, :])
    for v, color, style in (("correct", ink, "-"), ("6B, 15B + 6Dq", bad, (0, (4, 2)))):
        rows = [r for r in tables["lines.csv"] if r["version"] == v]
        for e in ("e0", "e1", "e2"):
            ax.plot([r["dq_over_b"] for r in rows], [r[e] for r in rows], color=color, ls=style, lw=theme.LINE["data"])
        c = [r for r in tables["case.csv"] if r["version"] == v]
        x, b = c[0]["Dq"] / c[0]["B"], c[0]["B"]
        ax.plot([x] * 3, [r["level_cm1"] / b for r in c], "o-", color=color, ms=4, lw=theme.LINE["thin"])
        ax.text(x, max(r["level_cm1"] for r in c) / b + 2, f"{'correct' if v == 'correct' else 'mixed'}\n$B$ = {b:.0f}",
                ha="center", va="bottom", fontsize=label, color=color)
    ax.set(xlim=(0, 2), ylim=(0, 52), xlabel="$Dq/B$", ylabel="$E/B$")
    ax.set_title("1  Same d$^7$ bands, two matrices", fontsize=label, loc="left")
    per = [(theme.MODELS[r["model"]]["label"], r) for r in tables["by_model.csv"]]
    most = next(p for p in per if p[1]["model"] == SONNET)
    blocks = ((8.6, "weak-field scheme, correct", ("$-6Dq$", "$4Dq$", "$15B$"), ink),
              (5.3, "strong-field scheme, correct", ("$-8Dq-5B$", "$6B$", "$2Dq+4B$"), ink),
              (2.0, f"typed by {most[0]}, mixed", ("$-6Dq$", "$6B$", "$15B+6Dq$"), bad))
    for y, title, (a, o, d), color in blocks:
        bx.text(5, y + 1.05, title, ha="center", va="bottom", fontsize=label, color=color)
        for x, yy, s, c in ((2.6, y + 0.4, a, ink), (7.2, y + 0.4, o, color), (2.6, y - 0.6, o, color),
                            (7.2, y - 0.6, d, ink)):
            bx.text(x, yy, s, ha="center", va="center", fontsize=label, color=c)
        for x, w in ((0.2, 0.25), (9.8, -0.25)):
            bx.plot([x + w, x, x, x + w], [y + 0.9, y + 0.9, y - 1.1, y - 1.1], color=ink, lw=theme.LINE["data"])
    bx.set(xlim=(0, 10), ylim=(0.2, 10.8))
    bx.axis("off")
    bx.set_title("2  The matrix of the two T$_{1(g)}$ levels", fontsize=label, loc="left")
    _runs_per_model(cx, tables["runs.csv"], tables["by_model.csv"])
    fig.legend([Patch(**theme.area(theme.OUTCOMES[k])) for k in KINDS],
               ["correct", "solution of a mixed matrix", "other calculation error", "judgment error", "no answer"],
               loc="outside lower center", ncols=5, frameon=False, fontsize=note)
    card = theme.Card(
        "Why do runs miss simple spectra although they write a program?",
        "the bands on both diagrams, the matrices side by side, all runs per model by what they typed",
        (
            ("chord of script parts", "hides the element"),
            ("bars per kind of script", "cannot tell right from wrong"),
        ),
    )
    return theme.finish(fig, folder, "mixed_element", card)


def _runs_per_model(cx, runs: list[dict], per_model: list[dict]) -> None:
    """Panel 3: Sonnet's runs in three groups by what the code typed, the other models ungrouped, then the counts.

    Squares run right, mixed solution, other calculation error, judgment error, no answer, in two rows per model.

    Args:
        cx: the axes of the panel.
        runs (list[dict]): rows of `runs.csv` with `model`, `typed` and `kind`.
        per_model (list[dict]): rows of `by_model.csv`.
    """
    import math

    from tsbench_explore import theme
    from tsbench_explore.shapes import square

    note, label = theme.TEXT["note"], theme.TEXT["label"]
    head = {"mixed": "mixed matrix typed", "correct": "correct matrix (or both)", "not found": "no matrix recognized"}
    models = [SONNET, *(m for m in theme.MODELS if m != SONNET)]
    names = [theme.MODELS[m]["label"] for m in models]
    rows, at, y, end = {r["model"]: r for r in per_model}, [], 0.0, 0.0
    for m in models:
        groups = list(GROUPS.values()) if m == SONNET else [(UNREAD,)]
        x = 0.0
        for g, title in zip(groups, head.values(), strict=False):
            kinds = sorted((r["kind"] for r in runs if r["model"] == m and r["typed"] in g), key=KINDS.index)
            wide = math.ceil(len(kinds) / 2)
            if m == SONNET:
                cx.text(x, y - 0.3, title, fontsize=note, va="bottom")
            for k, o in enumerate(kinds):
                cx.add_patch(square(x + k % wide, y + k // wide, o))
            x += max(wide, 11) + 1.2
        end = max(end, x)
        at.append(y + 0.94)
        y += 3.6 if m == SONNET else 2.7
    cx.text(-0.2, at[1] - 1.4, "other models, all runs", fontsize=note, va="bottom")
    cx.text(end, -0.3, "solve a mixed matrix,\nof wrong answers with\nboth $Dq$ and $B$", fontsize=note, va="bottom",
            linespacing=1.2)
    for m, y_m in zip(models, at, strict=True):
        cx.text(end, y_m, f"{rows[m]['n_mixed_solution']} of {rows[m]['n_wrong_values']}", fontsize=label, va="center")
    for name, y_m in zip(names, at, strict=True):
        cx.text(-0.6, y_m, name, ha="right", va="center", fontsize=label)
    cx.set(xlim=(-5, end + 9), ylim=(y - 0.6, -3.4), aspect="equal")
    cx.axis("off")
    cx.set_title("3  All models with the shell, three-band spectra", fontsize=label, loc="left")
