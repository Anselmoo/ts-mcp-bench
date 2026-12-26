"""What the server says about a parameter, and what the run then answers.

Data: every parameter asked for in the runs with the server, except in the series tasks: the `<p>_source` of the last
fit that returned values (transcripts) and the frozen verdict on this parameter (scores.csv). Computation: counts.

The rows separate parameters that the bands determine, by the reference of the task set, from those they do not. The
server uses another rule than the reference, so its message can differ from it. A parameter left empty counts with the
declined ones (`error_stages`); `n_empty` gives their number. The message and the answer are
associated; hard spectra bring both. `by_model.csv` holds the same counts per model.

Falsifier: after the message "undetermined" runs decline a determined parameter no more often than after "fitted".
"""
from __future__ import annotations

import pathlib
from collections import Counter

from tsbench_explore.data import Study2
from tsbench_explore.error_stages import CALCULATION, EMPTY, JUDGMENT, KINDS
from tsbench_explore.fits import fit_calls
from tsbench_explore.record import Result

__all__ = ["by_model", "run"]

MESSAGES = {"fitted": "fitted", "held": "held at a default or given value", "undetermined": "undetermined",
            "no fit": "no fit returned"}
ANSWERS = {"within": "right", "correct_abstention": "right", "no_answer": "none",
           **dict.fromkeys(CALCULATION, "calculation"), **dict.fromkeys(JUDGMENT, "judgment")}
FEW = 5  # a cell with fewer determined parameters gets its count and no bar


def by_model(rows: list[dict], models: list[str]) -> list[dict]:
    """Parameters counted per truth, model and last message of the server.

    Args:
        rows (list[dict]): rows of `parameters.csv` with `determined`, `model`, `message` and `answer`.
        models (list[str]): model ids in the order of the figure; an empty cell gets zeros.

    Returns:
        list[dict]: one row per `determined` (True first), model and message with `n` and one `n_<kind>` per answer of
        `KINDS`.
    """
    n = Counter((r["determined"], r["model"], r["message"], r["answer"]) for r in rows)
    return [{"determined": d, "model": m, "message": g, "n": sum(n[d, m, g, k] for k in KINDS),
             **{f"n_{k}": n[d, m, g, k] for k in KINDS}}
            for d in (True, False) for m in models for g in MESSAGES]


def run(study: Study2) -> Result:
    from tsbench_explore import theme

    tasks = study.tasks()
    rows = []
    for r in study.rows:
        t = tasks[r["task_id"]]
        if r["condition"] != "C" or t["answer_schema"] == "series_v3" or not t["required"]:
            continue
        fits = [f for f in fit_calls(study.transcript(r)) if f.result]
        for p in t["required"]:
            source = fits[-1].result.get(f"{p}_source") if fits else "no fit"
            rows.append({"model": r["model"], "task_id": r["task_id"], "k_index": r["k_index"], "parameter": p,
                         "determined": p not in t["undetermined"],
                         "message": "held" if source in ("default", "given") else source,
                         "run_id": r["run_id"], "verdict": r[f"verdict_{p.lower()}"], "answer":
                         ANSWERS[r[f"verdict_{p.lower()}"]]})
    n = Counter((r["determined"], r["message"], r["answer"]) for r in rows)
    counts = [{"determined": d, "message": m, "answer": a, "n": n[d, m, a],
               "n_message": sum(n[d, m, x] for x in KINDS),
               "n_empty": sum((r["determined"], r["message"], r["answer"]) == (d, m, a) and r["verdict"] in EMPTY
                              for r in rows),
               "n_runs": len({r["run_id"] for r in rows if (r["determined"], r["message"]) == (d, m)})}
              for d in (True, False) for m in MESSAGES for a in KINDS]
    per_model = by_model(rows, list(theme.MODELS))
    return Result(
        name="server_message",
        question="Do the runs follow what the server says about a parameter?",
        tables={"parameters.csv": (list(rows[0]), rows), "counts.csv": (list(counts[0]), counts),
                "by_model.csv": (list(per_model[0]), per_model)},
        figure=figure, draws=["by_model.csv"],
        notes=["Association: the spectrum influences both the message and the answer.",
               "Several parameters of one run are counted one by one."],
    )


def figure(folder: pathlib.Path, tables: dict[str, list[dict]]) -> list[str]:
    from matplotlib.patches import Patch

    from tsbench_explore import theme

    fig, (ax, bx) = theme.figure("double", 112, 2, 1, height_ratios=[1, 1])
    rows = {(r["determined"], r["model"], r["message"]): r for r in tables["by_model.csv"]}
    _determined(ax, {k[1:]: r for k, r in rows.items() if k[0]})
    _open(bx, {k[1:]: r for k, r in rows.items() if not k[0]})
    for x in (ax, bx):
        x.set_xticks([])
        x.tick_params(axis="both", which="both", length=0)
        x.spines[:].set_visible(False)
        x.grid(False)
    fig.legend(handles=[Patch(**theme.area(theme.OUTCOMES[k])) for k in KINDS], loc="outside lower center", ncols=4,
               frameon=False, fontsize=theme.TEXT["note"])
    card = theme.Card(
        "Do the runs follow what the server says about a parameter?",
        "rows for the models and columns for the messages, a bar of the answers where the bands decide, a square per "
        "parameter where they do not",
        (
            ("flows over all models", "hide the single model"),
            ("table of verdicts", "does not order the messages"),
        ),
    )
    return theme.finish(fig, folder, "server_message", card)


def _determined(ax, cells: dict[tuple[str, str], dict]) -> None:
    """Panel 1: per model and message a bar split by answer, labelled declined of all.

    Args:
        ax: the axes of the panel.
        cells (dict[tuple[str, str], dict]): rows of `by_model.csv` with a determined parameter, by model and message.
    """
    from tsbench_explore import theme

    note, wide, gap = theme.TEXT["note"], 3.0, 1.9
    for j, (g, name) in enumerate(MESSAGES.items()):
        x = j * (wide + gap)
        ax.text(x, -0.6, name.replace(" or", "\nor"), va="bottom", fontsize=theme.TEXT["label"], linespacing=1.2)
        ax.text(x + wide + 0.1, -0.6, "declined\nor empty", va="bottom", fontsize=note, color=theme.COLOR["muted"])
        for i, m in enumerate(theme.MODELS):
            r, left = cells[m, g], x
            if r["n"]:
                ax.text(x + wide + 0.1, i, f"{r['n_judgment']} of {r['n']}", va="center", fontsize=note)
            else:
                ax.text(x + wide / 2, i, "–", ha="center", va="center", fontsize=note)
            for k in KINDS if r["n"] >= FEW else ():
                w = wide * r[f"n_{k}"] / r["n"]
                if w:
                    ax.barh(i, w, 0.7, left=left, **theme.area(theme.OUTCOMES[k]) | {"label": "_"})
                left += w
    ax.set_yticks(range(len(theme.MODELS)), [t["label"] for t in theme.MODELS.values()])
    ax.set(xlim=(-0.1, len(MESSAGES) * (wide + gap) - 0.4), ylim=(len(theme.MODELS) - 0.5, -1.7))
    ax.set_title(f"1  The bands determine the parameter ({sum(r['n'] for r in cells.values())})",
                 fontsize=theme.TEXT["panel"], loc="left")


def _open(bx, cells: dict[tuple[str, str], dict]) -> None:
    """Panel 2: per model and message one square per parameter, in the color of its answer.

    Args:
        bx: the axes of the panel.
        cells (dict[tuple[str, str], dict]): rows of `by_model.csv` with an open parameter, by model and message.
    """
    from tsbench_explore import theme
    from tsbench_explore.shapes import square

    step, x = 1.25, 0.0
    for g, name in MESSAGES.items():
        bx.text(x, -0.4, name.replace(" or", "\nor"), va="bottom", fontsize=theme.TEXT["label"], linespacing=1.2)
        for i, m in enumerate(theme.MODELS):
            kinds = [k for k in KINDS for _ in range(cells[m, g][f"n_{k}"])]
            for at, k in enumerate(kinds):
                bx.add_patch(square(x + at, step * i, k))
            if not kinds:
                bx.text(x + 0.44, step * i + 0.44, "–", ha="center", va="center", fontsize=theme.TEXT["note"])
        x += max(8, *(cells[m, g]["n"] for m in theme.MODELS)) + 3
    bx.set_yticks([step * i + 0.44 for i in range(len(theme.MODELS))], [t["label"] for t in theme.MODELS.values()])
    bx.set(xlim=(-0.3, x - 2), ylim=(step * len(theme.MODELS), -3), aspect="equal", anchor="W")
    bx.set_title(f"2  The bands leave the parameter open ({sum(r['n'] for r in cells.values())})",
                 fontsize=theme.TEXT["panel"], loc="left")
