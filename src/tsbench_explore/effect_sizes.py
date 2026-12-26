"""How much does the server help? The preregistered tests, and the share right of each model behind them.

Data: the frozen results of `tsbench stats families` (families.csv of each family, read and never recomputed) and
`correct` of the evaluable runs on the 44 tested tasks (class K5 is descriptive and left out, as preregistered).
Computation: the share right of a model is the mean over tasks of right / evaluable runs. The difference of these
shares must reproduce the frozen estimate of every test, or the analysis stops.

The condition is that the server is offered; a run that never calls it counts all the same. `calls.csv` counts such
runs, and `untested.csv` the runs on the 9 descriptive tasks. No test uses either table.

The registered p value comes from 100 000 random sign vectors and compares sums of rounded differences. For H3b of the
Claude models the rounding misses vectors that tie with the observed sum, and p comes out too small. `exact.csv` gives
the exact p of the same test over all sign vectors (`exact_p`). The registered value stands, and no decision changes.

The two families are separate tests with their own alpha; the plan makes no comparison between them. The estimates per
model are secondary and unadjusted.

Falsifier: the intervals of H1 or H2 lie below zero.
"""
from __future__ import annotations

import pathlib
from collections import Counter
from fractions import Fraction
from math import lcm
from statistics import mean

from tsbench_explore.data import CONDITIONS, FAMILIES, Study2
from tsbench_explore.record import Result

__all__ = ["calls", "exact_p", "run", "untested"]

DESCRIPTIVE = "K5_undetermined"
NOT_COVERED = "S2-C-K5_undetermined-02"  # d9; the server covers d2 to d8

STRATA = {"K1_anchor": "S1", "K2_literature": "S1", "K3_fullspectrum": "S2", "K4_crossover_freeC": "S2",
          "K6_uncertainty_series": "S3"}
TESTS = {"H1": (None, "A"), "H2": (None, "B"), "H3a": ("S1", "B"), "H3b": ("S2", "B"), "H3c": ("S3", "B")}


def exact_p(differences: list[Fraction]) -> float:
    """Two-sided exact p of the sign-flip test of a mean difference, over all sign vectors.

    Args:
        differences (list[Fraction]): one difference per task; the sums are exact, so ties count as ties.

    Returns:
        float: the share of the 2^n sign vectors whose sum is at least as far from 0 as the observed one.
    """
    unit = lcm(*(d.denominator for d in differences))
    steps = [int(d * unit) for d in differences]
    sums = Counter({0: 1})
    for x in steps:
        moved: Counter = Counter()
        for total, n in sums.items():
            moved[total + x] += n
            moved[total - x] += n
        sums = moved
    return sum(n for total, n in sums.items() if abs(total) >= abs(sum(steps))) / 2 ** len(steps)


def untested(rows: list[dict], models: list[str]) -> list[dict]:
    """Right runs on the tasks of the class that the plan keeps out of the tests, per model and condition.

    Args:
        rows (list[dict]): rows of scores.csv.
        models (list[str]): model ids in the order of the figure.

    Returns:
        list[dict]: one row per model and condition with `family`, `n_tasks`, `n_runs` and `n_right`.
    """
    out = []
    for m in models:
        for c in CONDITIONS:
            s = [r for r in rows if (r["model"], r["condition"], r["class"]) == (m, c, DESCRIPTIVE)]
            out.append({"family": s[0]["family"], "model": m, "condition": c,
                        "n_tasks": len({r["task_id"] for r in s}), "n_runs": len(s),
                        "n_right": sum(r["correct"] == "True" for r in s),
                        "n_right_K5_02": sum(r["correct"] == "True" and r["task_id"] == NOT_COVERED for r in s)})
    return out


def calls(rows: list[dict], models: list[str]) -> list[dict]:
    """Runs that were offered the server and never called one of its tools, per model.

    Args:
        rows (list[dict]): rows of scores.csv.
        models (list[str]): model ids in the order of the figure.

    Returns:
        list[dict]: one row per model with `n_runs` and `n_without_call` over all tasks, and `n_tested` and
            `n_tested_without_call` over the tasks that the plan tests.
    """
    out = []
    for m in models:
        s = [r for r in rows if (r["model"], r["condition"]) == (m, "C")]
        idle = [r for r in s if not int(r["n_mcp_calls"] or 0)]
        out.append({"family": s[0]["family"], "model": m, "n_runs": len(s), "n_without_call": len(idle),
                    "n_tested": sum(r["class"] != DESCRIPTIVE for r in s),
                    "n_tested_without_call": sum(r["class"] != DESCRIPTIVE for r in idle)})
    return out


def run(study: Study2) -> Result:
    from tsbench_explore import theme

    stratum = {r["task_id"]: STRATA[r["class"]] for r in study.rows if r["class"] in STRATA}
    cells: dict[tuple, list[bool]] = {}
    for r in study.rows:
        if r["task_id"] in stratum and r["evaluable"] != "False":
            cells.setdefault((r["model"], r["condition"], r["task_id"]), []).append(r["correct"] == "True")
    rate = {k: mean(v) for k, v in cells.items()}
    family = {r["model"]: r["family"] for r in study.rows}

    def share(model: str, condition: str, part: str | None = None) -> float:
        return mean(rate[model, condition, t] for t, s in stratum.items() if part in (None, s))

    shares = [{"family": family[m], "model": m, "condition": c, "n_tasks": len(stratum),
               "n_evaluable": sum(len(v) for k, v in cells.items() if k[:2] == (m, c)), "share_right": share(m, c)}
              for m in theme.MODELS for c in CONDITIONS]
    frozen = study.families()
    tests, models, exact = [], [], []

    def difference(task: str, members: list[str], other: str) -> Fraction:
        """Mean over the models of the share right with the server minus that of the other condition."""
        own = [cells[m, c, task] for m in members for c in ("C", other)]
        shares = [Fraction(sum(v), len(v)) for v in own]
        return sum(shares[::2], Fraction(0)) / len(members) - sum(shares[1::2], Fraction(0)) / len(members)

    for f in FAMILIES:
        members = [m for m in theme.MODELS if family[m] == f]
        for name, (part, other) in TESTS.items():
            t = next(r for r in frozen if (r["family"], r["analysis"], r["id"]) == (f, "primary", name))
            again = mean(share(m, "C", part) - share(m, other, part) for m in members)
            if abs(again - float(t["mean_diff"])) > 1e-9:
                raise ValueError(f"{f} {name}: {again} from scores.csv, {t['mean_diff']} in families.csv")
            tests.append({"family": f, "test": name, "contrast": t["contrast"], "n_tasks": int(t["n_tasks"]),
                          **{k: float(t[k]) for k in ("mean_diff", "ci_low", "ci_high", "p")},
                          "p_holm": float(t["p_holm"]) if t["p_holm"] else None, "status": t["status"]})
            p = exact_p([difference(i, members, other) for i, s in stratum.items() if part in (None, s)])
            exact.append({"family": f, "test": name, "p_registered": float(t["p"]), "p_exact": p,
                          "differs": abs(p - float(t["p"])) > 0.01})
            single = {r["model"]: float(r["mean_diff"]) for r in frozen
                      if part and (r["analysis"], r["scope"], r["contrast"]) == ("secondary", part, "C-B")}
            models += [{"family": f, "test": name, "model": m, "mean_diff": single[m]} for m in members if part]
    return Result(
        name="effect_sizes",
        question="How much does the server help, and whom?",
        tables={"tests.csv": (list(tests[0]), tests), "models.csv": (list(models[0]), models),
                "shares.csv": (list(shares[0]), shares),
                **{name: (list(rows[0]), rows) for name, rows in (
                    ("untested.csv", untested(study.rows, list(theme.MODELS))),
                    ("exact.csv", exact), ("calls.csv", calls(study.rows, list(theme.MODELS))))}},
        figure=figure, draws=["tests.csv", "models.csv", "shares.csv", "exact.csv"],
        status="preregistered tests, read from families.csv; the shares and the estimates per model are descriptive",
        notes=["Two runs of Sonnet without tools ended in an API error and are not evaluable, as preregistered.",
               "The plan makes no comparison between the two families."],
    )


ROWS = {"H1": "Server against no tools\nall tasks", "H2": "Server against shell\nall tasks",
        "H3a": "anchors and\nliterature spectra", "H3b": "full spectra,\nspin crossover", "H3c": "intervals,\nseries"}


def _p(p: float) -> str:
    return "$p$ < 0.0001" if p < 0.0001 else f"$p$ = {p:.4f}" if p < 0.001 else f"$p$ = {p:.3f}"


def figure(folder: pathlib.Path, tables: dict[str, list[dict]]) -> list[str]:
    from tsbench_explore import theme

    ink, muted, rule, grid, paper = (theme.COLOR[k] for k in ("ink", "muted", "rule", "grid", "paper"))
    label, note, thin = theme.TEXT["label"], theme.TEXT["note"], theme.LINE["thin"]
    fig, axs = theme.figure("double", 120, 2, 2, sharey="row", height_ratios=[1, 2.3])
    noted = {(r["family"], r["test"]): r for r in tables["exact.csv"] if r["differs"]}
    for k, (f, title) in enumerate((("claude", "Claude models"), ("open", "Open-weight models"))):
        top, ax = axs[0, k], axs[1, k]
        mine = [m for m in theme.MODELS if any(r["model"] == m and r["family"] == f for r in tables["shares.csv"])]
        for y, m in enumerate(mine):
            at = {r["condition"]: 100 * r["share_right"] for r in tables["shares.csv"] if r["model"] == m}
            top.plot([min(at.values()), max(at.values())], [y, y], color=grid, lw=theme.LINE["strong"], zorder=1)
            for c, x in at.items():
                top.plot(x, y, ls="none", **(theme.mark(theme.CONDITIONS[c]) | {"label": "_"}), zorder=3, clip_on=False)
            top.text(-3, y, theme.MODELS[m]["label"], ha="right", va="center", fontsize=label)
        top.set(xlim=(0, 100), ylim=(2.5, -0.5), yticks=[], xlabel="Correct runs on the 44 tested tasks (%)")
        top.set_title(title, fontsize=theme.TEXT["panel"])
        ax.axvline(0, color=rule, lw=thin, zorder=1)
        for y, t in enumerate(r for r in tables["tests.csv"] if r["family"] == f):
            low, x, high = (100 * t[c] for c in ("ci_low", "mean_diff", "ci_high"))
            yes = t["status"] == "supported"
            ax.plot([low, high], [y, y], color=ink, lw=theme.LINE["strong"], solid_capstyle="butt", zorder=2)
            ax.plot(x, y, "o", ms=5, mfc=ink if yes else paper, mec=ink, mew=1, zorder=3)
            ax.text(103, y - 0.02, f"{x:+.0f} [{round(low) + 0:.0f}, {high:.0f}]\n".replace("-", "−")
                    + f"{_p(t['p_holm'] if t['p_holm'] is not None else t['p'])}"
                    + (" *" if (f, t["test"]) in noted else ""),
                    va="center", fontsize=note, linespacing=1.35, color=ink if yes else muted)
            for r in tables["models.csv"]:
                if (r["family"], r["test"]) == (f, t["test"]):
                    ax.plot(100 * r["mean_diff"], y + 0.3, ls="none",
                            **(theme.mark(theme.MODELS[r["model"]]) | {"label": "_", "markersize": 3}), zorder=3)
            if k == 0:
                ax.text(-37, y, f"{t['test']}  {ROWS[t['test']]} ({t['n_tasks']})", ha="right", va="center",
                        fontsize=note, linespacing=1.35)
        ax.axhline(1.5, color=grid, lw=thin)
        if k == 0:
            ax.text(-37, 1.53, "Server against shell, by kind of task:", ha="right", va="top", fontsize=note)
        ax.set(xlim=(-35, 100), ylim=(4.6, -0.5), yticks=[], xlabel="Gain with the server (percentage points)")
        for a in (top, ax):
            a.spines["left"].set_visible(False)
            a.tick_params(axis="y", which="both", left=False)
    handles = [axs[0, 0].plot([], [], ls="none", **theme.mark(t))[0] for t in theme.CONDITIONS.values()]
    axs[0, 1].legend(handles=handles, loc="upper left", frameon=False, fontsize=note)
    handles = [axs[1, 0].plot([], [], ls="none", **(theme.mark(t) | {"markersize": 3}))[0]
               for t in theme.MODELS.values()]
    fig.legend(handles=handles, loc="outside lower center", ncols=6, frameon=False, fontsize=note)
    card = theme.Card(
        "How much does the server help, and whom?",
        "share right per model above the preregistered tests, one column per family",
        (
            ("bars per condition", "hide the size and the interval of the effect"),
            ("table of p values", "hides the level each model starts from"),
        ),
        status="confirmatory",
    )
    files = theme.save(fig, folder / "effect_sizes", card)
    __import__("matplotlib.pyplot").pyplot.close(fig)
    return files
