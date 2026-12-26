"""What a run does after the server first says that more than one solution fits.

Data: calls and replies of the runs with the server on the 44 tested tasks (transcripts), verdicts (scores.csv). A step
is one message of the model with all its calls (`links.steps`). The message is a returned fit with an `ambiguous`
minimum. The first step with such a fit counts, unless one of its fits assigned every band already. A run went on when
it sent another call to the server after this step, and answered at once when it did not.

Runs chose their next step, so this shows no cause. `cells.csv` holds the difference inside one model and task.

Falsifier: inside one model and task, going on and answering have the same share right.
"""

from __future__ import annotations

import pathlib

from tsbench_explore.data import Study2
from tsbench_explore.links import NOTE, Call, cell_test, cells, steps, tested
from tsbench_explore.record import Result

__all__ = ["reaction", "run"]


def reaction(run_steps: list[list[Call]]) -> str:
    """What follows the first reply with an ambiguous fit.

    Args:
        run_steps (list[list[Call]]): `links.steps` of the run.

    Returns:
        str: "went on", "answered", "named before" when a fit of that step had assigned every band, or "no message".
    """
    for k, step in enumerate(run_steps):
        fits = [c for c in step if c.fit and c.fit.result]
        if any(c.fit is not None and c.fit.ambiguous for c in fits):
            if any(c.named for c in fits):
                return "named before"
            return "went on" if k + 1 < len(run_steps) else "answered"
    return "no message"


def run(study: Study2) -> Result:
    from tsbench_explore import theme

    runs, before = [], []
    for r in study.rows:
        if r["condition"] != "C" or not tested(r):
            continue
        what = reaction(steps(study.transcript(r)))
        before.append(what)
        if what in ("went on", "answered"):
            runs.append({"model": r["model"], "task_id": r["task_id"], "k_index": r["k_index"],
                         "went_on": what == "went on", "right": r["correct"] == "True"})
    models = list(theme.MODELS)
    counts = [{"model": m, "went_on": w, "n_runs": len(s), "n_right": sum(s)} for m in models for w in (False, True)
              for s in [[r["right"] for r in runs if (r["model"], r["went_on"]) == (m, w)]]]
    same = cells([r | {"did": r["went_on"]} for r in runs])
    haiku = "claude-haiku-5-5"
    tests = [{"models": name} | cell_test(keep)
             for name, keep in (("all", same), ("only Haiku", [c for c in same if c["model"] == haiku]),
                                ("without Haiku", [c for c in same if c["model"] != haiku]))]
    points = [c | {"difference": float(100 * c["difference"])} for c in same]
    skipped = [{"what": w, "n_runs": before.count(w)} for w in ("went on", "answered", "named before", "no message")]
    tables = {"counts.csv": counts, "tests.csv": tests, "runs.csv": runs, "cells.csv": points, "reactions.csv": skipped}
    return Result(
        name="after_the_warning",
        question="What does a run do after the server says that more than one solution fits, and is it right?",
        tables={k: (list(v[0]), v) for k, v in tables.items()}, figure=figure, draws=["counts.csv"],
        notes=[NOTE, "Association, not cause: the runs chose their next step."],
    )


def figure(folder: pathlib.Path, tables: dict[str, list[dict]]) -> list[str]:
    from matplotlib.patches import Patch

    from tsbench_explore import theme
    from tsbench_explore.shapes import square

    label, note = theme.TEXT["label"], theme.TEXT["note"]
    n = {(r["model"], r["went_on"]): r for r in tables["counts.csv"]}
    fig, ax = theme.figure("double", 72)
    for i, (m, token) in enumerate(theme.MODELS.items()):
        for k, w in enumerate((False, True)):
            r, y = n[m, w], 3.1 * i + 1.2 * k
            kinds = ["right"] * r["n_right"] + ["wrong"] * (r["n_runs"] - r["n_right"])
            for x, kind in enumerate(kinds):
                ax.add_patch(square(x, y, kind))
            ax.text(-0.5, y + 0.44, "went on" if w else "answered at once", ha="right", va="center", fontsize=note)
            ax.text(len(kinds) + 0.4, y + 0.44, f"{r['n_right']} of {r['n_runs']} correct" if kinds else "no run",
                    va="center", fontsize=note)
        ax.text(-7.2, 3.1 * i + 1.04, token["label"], ha="right", va="center", fontsize=label)
    ax.set(xlim=(-11, max(r["n_runs"] for r in n.values()) + 6), ylim=(3.1 * len(theme.MODELS) - 0.6, -0.4),
           aspect="equal")
    ax.axis("off")
    fig.legend([Patch(**theme.area(theme.OUTCOMES[k])) for k in ("right", "wrong")], ["run correct", "run wrong"],
               loc="outside lower center", ncols=2, frameon=False, fontsize=note)
    card = theme.Card(
        "What does a run do after the server says that more than one solution fits, and is it right?",
        "one square per run, two rows per model",
        (
            ("flow diagram with four reactions", "many branches with few runs"),
            ("bars of shares", "hide the number of runs"),
        ),
    )
    return theme.finish(fig, folder, "after_the_warning", card)
