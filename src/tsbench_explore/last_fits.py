"""Do the last fits of a run still lower the misfit?

Data: the fits returned to the runs with the server on the tested tasks with one spectrum (transcripts, task records).
Fits that can be compared use exactly the bands of the complex and more bands than free parameters (Dq, B, and C when it
was fitted); a fit with as many parameters as bands is always exact. The 7 tasks with a foreign band are left out, since
there the models leave out each band in turn. A step is one message of the model (`links.steps`) with its smallest
misfit, at least 0.1 cm-1. A step lowers or raises the misfit when it lies more than 10 % below or above the smallest
one of all steps before.

`right.csv` compares runs of one model on one task by whether their last step lowered the misfit.

Falsifier: inside one model and task, a last step that lowers the misfit goes with right answers.
"""

from __future__ import annotations

import pathlib
from collections import Counter

from tsbench_explore.data import Study2
from tsbench_explore.fits import bands_needed
from tsbench_explore.links import NOTE, Call, cell_test, cells, steps, tested
from tsbench_explore.reading import FOREIGN
from tsbench_explore.record import Result
from tsbench_explore.weights import stratified

__all__ = ["change", "misfits", "run"]

FLOOR = 0.1  # cm-1
CHANGES = ("lower", "same", "higher")


def misfits(run_steps: list[list[Call]], n_bands: int) -> list[float]:
    """The smallest misfit of every step with a fit that can be compared.

    Args:
        run_steps (list[list[Call]]): `links.steps` of the run.
        n_bands (int): bands that belong to the complex.

    Returns:
        list[float]: one misfit per such step in cm-1, in order.
    """
    out = []
    for step in run_steps:
        found = [c.fit.result["rmse_cm1"] for c in step
                 if c.fit and c.fit.result and c.fit.n_bands == n_bands > 2 + (c.fit.result.get("c_fitted") is True)]
        if found := [x for x in found if x is not None]:
            out.append(max(min(found), FLOOR))
    return out


def change(misfit: float, before: list[float]) -> str:
    """A step against the smallest misfit of the steps before: "lower", "same", "higher", or "first"."""
    if not before:
        return "first"
    best = min(before)
    return "lower" if misfit < 0.9 * best else "higher" if misfit > 1.1 * best else "same"


def run(study: Study2) -> Result:
    from tsbench_explore import theme

    tasks, rows, last = study.tasks(), [], []
    for r in study.rows:
        t = tasks[r["task_id"]]
        if r["condition"] != "C" or not tested(r) or t["answer_schema"] == "series_v3" or FOREIGN in t["prompt"]:
            continue
        found = misfits(steps(study.transcript(r)), bands_needed(t))
        who = {k: r[k] for k in ("model", "task_id", "k_index")} | {"right": r["correct"] == "True"}
        rows += [who | {"step": k + 1, "n_steps": len(found), "misfit_cm1": x, "change": change(x, found[:k])}
                 for k, x in enumerate(found)]
        if len(found) > 1:
            last.append(who | {"did": change(found[-1], found[:-1]) == "lower"})
    models = list(theme.MODELS)
    n: Counter = Counter((r["model"], "second" if r["step"] == 2 else "third or later", r["change"]) for r in rows
                if r["step"] > 1)
    n.update((r["model"], "last", r["change"]) for r in rows if r["step"] == r["n_steps"] > 1)
    for (_, place, c), k in list(n.items()):
        n["all", place, c] += k
    summary = [{"model": m, "place": p, "n_steps": sum(n[m, p, c] for c in CHANGES),
                **{f"n_{c}": n[m, p, c] for c in CHANGES}} for m in (*models, "all") for p in ("second",
                    "third or later",
                    "last")]
    difference, informative = stratified(last)
    link = [{"n_runs": len(last), "n_last_lower": sum(r["did"] for r in last), "difference": difference,
             "n_informative": informative} | cell_test(cells(last))]
    runs = [{"model": m, "n_runs": len({(r["task_id"], r["k_index"]) for r in s}),
             "n_runs_one_step": sum(r["n_steps"] == 1 for r in s)}
            for m in models for s in [[r for r in rows if r["model"] == m]]]
    tables = {"steps.csv": rows, "summary.csv": summary, "right.csv": link, "runs.csv": runs}
    return Result(
        name="last_fits",
        question="Do the last fits of a run still lower the misfit, and does that go with a right answer?",
        tables={k: (list(v[0]), v) for k, v in tables.items()}, figure=figure,
        draws=["runs.csv", "steps.csv", "summary.csv"],
        notes=[NOTE, "Compared inside one model and task."],
    )


def figure(folder: pathlib.Path, tables: dict[str, list[dict]]) -> list[str]:
    from tsbench_explore import theme

    note = theme.TEXT["note"]
    color = {k: theme.text_color(theme.OUTCOMES["right" if k else "wrong"]) for k in (True, False)}
    n = {(r["model"], r["place"]): r for r in tables["summary.csv"]}
    single = {r["model"]: r for r in tables["runs.csv"]}
    fig, axs = theme.figure("double", 106, 2, 3, sharey=True)
    top = max(r["step"] for r in tables["steps.csv"])
    for ax, m in zip(axs.ravel(), theme.MODELS, strict=True):
        lines: dict[tuple, list[dict]] = {}
        for r in (r for r in tables["steps.csv"] if r["model"] == m):
            lines.setdefault((r["task_id"], r["k_index"]), []).append(r)
        for s in sorted(lines.values(), key=len):
            x, y = [r["step"] for r in s], [r["misfit_cm1"] for r in s]
            ax.plot(x, y, "o-", color=color[s[0]["right"]], lw=theme.LINE["thin"], ms=1.8, mew=0, alpha=0.75)
        last = n[m, "last"]
        ax.set_title(theme.MODELS[m]["label"], fontsize=theme.TEXT["panel"], loc="left")
        head = (f"last step lower: {last['n_lower']} of {last['n_steps']}\n"
                f"one step only: {single[m]['n_runs_one_step']} of {single[m]['n_runs']}")
        ax.text(1, 1.03, head, transform=ax.transAxes, ha="right", va="bottom", fontsize=note, linespacing=1.2)
        ax.set(yscale="log", xlim=(0.6, top + 0.4), ylim=(0.06, 3e4), xticks=range(1, top + 1, 2))
        ax.set_yticks([0.1, 1, 10, 100, 1000, 10000])
        ax.xaxis.minorticks_off()
    fig.supylabel("Smallest misfit of the step (cm$^{-1}$, log scale)", fontsize=theme.TEXT["label"])
    fig.supxlabel("Step of the run with a fit of all bands", y=0.075, va="bottom", fontsize=theme.TEXT["label"])
    fig.get_layout_engine().set(rect=(0, 0.1, 1, 0.9))  # the strip below holds the legend
    fig.legend([axs[0, 0].plot([], [], "o-", color=color[k], lw=1, ms=3)[0] for k in (True, False)],
               ["run correct", "run wrong"], loc="lower center", ncols=2, frameon=False, fontsize=note)
    card = theme.Card(
        "Do the last fits of a run still lower the misfit, and does that go with a right answer?",
        "misfit over the steps, one line per run and one panel per model",
        (
            ("mean misfit per step", "long runs are on other tasks"),
            ("bars of the shares", "hide the number of steps"),
        ),
    )
    return theme.finish(fig, folder, "last_fits", card)
