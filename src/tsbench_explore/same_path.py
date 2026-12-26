"""Do wrong runs of different models that make similar calls end at the same wrong answer?

Data: calls of the runs with the server (transcripts), answers and verdicts (scores.csv). Computation: every pair of
wrong runs on one task from two different models, both with a readable answer. The answers are the same when every
parameter is left without a value by both or agrees within 2 % (`links.differ`). The similarity of two paths is 1 minus
the edit distance of the two lists of calls over the longer list: once with the names of the tools alone, once with the
kind of reply, the number of bands, naming, a fitted C and a low-spin request as well (`detailed`).

A task counts when it has pairs with the same and pairs with another wrong answer. The test flips the sign of the
difference per task (`effect_sizes.exact_p`).

A link needs a difference of one sign on nearly every task and by both measures.

Falsifier: such a difference shows on new tasks.
"""

from __future__ import annotations

import itertools
import pathlib
from fractions import Fraction
from statistics import fmean

from tsbench_explore.data import Study2
from tsbench_explore.effect_sizes import exact_p
from tsbench_explore.links import NOTE, Call, differ, steps, values
from tsbench_explore.record import Result

__all__ = ["by_task", "path", "run", "similarity"]

SAME = 0.02
MEASURES = ("tools", "detailed")


def path(run_steps: list[list[Call]], detailed: bool) -> list[tuple]:
    """The calls of a run in order, by name or with what matters about a fit.

    Args:
        run_steps (list[list[Call]]): `links.steps` of the run.
        detailed (bool): add to a fit its reply ("refused", "ambiguous" or "clean"), its number of bands, and whether it
            names every band, fits C and asks for low spin.
    """
    out = []
    for c in (c for step in run_steps for c in step):
        if c.fit is None or not detailed:
            out.append((c.tool,))
            continue
        reply = "refused" if not c.fit.result else "ambiguous" if c.fit.ambiguous else "clean"
        fitted = bool(c.fit.result) and c.fit.result.get("c_fitted") is True
        out.append((c.tool, reply, c.fit.n_bands, c.named, fitted, "low" in str(c.input.get("spin_state"))))
    return out


def similarity(a: list, b: list) -> float:
    """1 minus the edit distance of two lists over the length of the longer one; two empty lists are the same."""
    if not a and not b:
        return 1.0
    row = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        new = [i]
        for j, y in enumerate(b, 1):
            new.append(min(row[j] + 1, new[-1] + 1, row[j - 1] + (x != y)))
        row = new
    return 1 - row[-1] / max(len(a), len(b))


def by_task(pairs: list[dict]) -> list[dict]:
    """Pairs and their mean similarity per task, split by the same or another wrong answer.

    Args:
        pairs (list[dict]): rows with `task_id`, `same_answer` and one column per measure of `MEASURES`.

    Returns:
        list[dict]: one row per task with `n_same`, `n_other`, and `<measure>_same` and `<measure>_other`, which are
        None without such a pair.
    """
    out = []
    for t in sorted({p["task_id"] for p in pairs}):
        s = {k: [p for p in pairs if p["task_id"] == t and p["same_answer"] == k] for k in (True, False)}
        out.append({"task_id": t, "n_same": len(s[True]), "n_other": len(s[False]),
                    **{f"{m}_{name}": fmean(p[m] for p in s[k]) if s[k] else None
                       for m in MEASURES for k, name in ((True, "same"), (False, "other"))}})
    return out


def _test(tasks: list[dict], measure: str) -> dict:
    """Difference of the similarity, same minus other wrong answer, over the tasks with both."""
    d = [r[f"{measure}_same"] - r[f"{measure}_other"] for r in tasks if r["n_same"] and r["n_other"]]
    return {"measure": measure, "n_tasks": len(d), "n_higher": sum(x > 0 for x in d), "mean_difference": fmean(d),
            "p": exact_p([Fraction(x).limit_denominator(10**6) for x in d])}


def run(study: Study2) -> Result:
    from tsbench_explore import theme

    records, groups = study.tasks(), {}
    for r in study.rows:
        if r["condition"] != "C" or r["correct"] == "True":
            continue
        answer = values(r, records[r["task_id"]])
        if answer is None:
            continue
        walked = steps(study.transcript(r))
        groups.setdefault(r["task_id"], []).append(
            {"model": r["model"], "k_index": r["k_index"], "values": answer, "tools": path(walked, False),
             "detailed": path(walked, True)})
    pairs = [{"task_id": t, "model_1": a["model"], "k_1": a["k_index"], "model_2": b["model"], "k_2": b["k_index"],
              "same_answer": not differ(a["values"], b["values"], records[t], SAME),
              **{m: similarity(a[m], b[m]) for m in MEASURES}}
             for t, s in sorted(groups.items()) for a, b in itertools.combinations(s, 2) if a["model"] != b["model"]]
    tasks = by_task(pairs)
    for r in tasks:
        r |= {k: records[r["task_id"]][v] for k, v in (("d", "d_count"), ("system", "system"))}
    models = list(theme.MODELS)
    per_model = [{"model": m, "n_pairs": len(s), "n_same_answer": sum(p["same_answer"] for p in s)}
                 for m in (*models, "all") for s in [[p for p in pairs if m in (p["model_1"], p["model_2"], "all")]]]
    tables = {"tasks.csv": tasks, "tests.csv": [_test(tasks, m) for m in MEASURES], "pairs.csv": pairs,
              "by_model.csv": per_model}
    return Result(
        name="same_path",
        question="Do similar calls of different models lead to the same wrong answer?",
        tables={k: (list(v[0]), v) for k, v in tables.items()}, figure=figure,
        draws=["tasks.csv"],
        notes=[NOTE],
    )


def figure(folder: pathlib.Path, tables: dict[str, list[dict]]) -> list[str]:
    from tsbench_explore import theme
    from tsbench_explore.answer_atlas import formula

    ink, paper, note, label = (*(theme.COLOR[k] for k in ("ink", "paper")), theme.TEXT["note"], theme.TEXT["label"])
    rows = sorted((r for r in tables["tasks.csv"] if r["n_same"] and r["n_other"]),
                  key=lambda r: r["tools_same"] - r["tools_other"])
    fig, axs = theme.figure("double", 98, 1, 2, sharey=True)
    for ax, m, title in zip(axs, MEASURES, ("1  By the names of the tools", "2  By the details of every call"),
                            strict=True):
        for y, r in enumerate(rows):
            x = {k: r[f"{m}_{k}"] for k in ("same", "other")}
            apart = 0.16 if abs(x["same"] - x["other"]) < 0.01 else 0  # two dots on one place stay visible
            ax.plot(list(x.values()), [y, y], color=theme.COLOR["rule"], lw=theme.LINE["thin"], zorder=1)
            for k, fill in (("other", paper), ("same", ink)):
                ax.plot(x[k], y + apart * (1 if k == "same" else -1), "o", ms=2.2 + 0.75 * r[f"n_{k}"] ** 0.5,
                    mfc=fill, mec=ink, mew=0.8, zorder=2,
                        clip_on=False)
            if m == MEASURES[0]:
                ax.text(1.1, y, f"{r['n_same']} and {r['n_other']}", va="center", fontsize=note)
        ax.set(xlim=(-0.05, 1.05), ylim=(len(rows) - 0.4, -0.6), xticks=[0, 0.5, 1])
        ax.set_xlabel("Similarity of the two paths", fontsize=label)
        ax.set_title(title, fontsize=theme.TEXT["panel"], loc="left")
        ax.minorticks_off()
        ax.tick_params(axis="y", length=0)
        ax.grid(axis="y", color=theme.COLOR["grid"], lw=theme.LINE["thin"])
    axs[0].text(1.1, -0.75, "pairs", fontsize=note, va="bottom")
    names = [(f"{formula(r['system'])}, d$^{r['d']}$" if r["system"] else f"calculated, d$^{r['d']}$")
             + f" ({r['task_id'][5:7]}-{r['task_id'][-2:]})" for r in rows]
    axs[0].set_yticks(range(len(rows)), names, fontsize=note)
    handles = [axs[0].plot([], [], "o", ms=5, mfc=f, mec=ink, mew=0.8)[0] for f in (ink, paper)]
    fig.legend(handles, ["pairs with the same wrong answer", "pairs with different wrong answers"],
               loc="outside lower center", ncols=2, frameon=False, fontsize=note)
    card = theme.Card(
        "Do similar calls of different models lead to the same wrong answer?",
        "two dots per task, similarity of paths behind the same and behind other wrong answers",
        (
            ("network of runs", "too many lines to follow"),
            ("matrix of pairs of models", "cells with few pairs"),
        ),
    )
    return theme.finish(fig, folder, "same_path", card)
