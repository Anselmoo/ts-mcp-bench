"""Where the time of a run goes: start of the session, tool, model.

Data: `wall_time_s`, measured by the harness around the whole call, and `duration_s`, measured by the client from its
own start to the end (scores.csv); time stamps of the calls and their results (transcripts).

Two clocks give two answers. `duration_s` begins after the client has started its session. Before that the client starts
and, in condition C, connects to the server; `start.csv` holds how long this takes. For short runs the start can decide
the comparison. The wall time is drawn, because a user waits for the start as well. `by_task.csv` holds both clocks.

`start` = wall time minus duration; `tool` = seconds in which a call was open (`links.tool_seconds`); `model` = the
rest: thinking, writing, reading and waiting for the provider, which cannot be separated. The 9 runs at the time limit
have no duration; their wall time is the limit, and their start is taken as part of the model time.

The condition was set by the design, so the difference between conditions is its effect. The six models run at different
providers, so seconds of two models cannot be compared.

Falsifier: with the server a model needs as long as without tools on half of the tasks.
"""

from __future__ import annotations

import pathlib
from statistics import fmean, median

from tsbench_explore.data import CONDITIONS, Study2
from tsbench_explore.links import NOTE, sign_test, tool_seconds
from tsbench_explore.record import Result

__all__ = ["compare", "run", "split"]

LIMIT_S = 1800.0
CLOCKS = ("wall", "duration")


def split(wall: float, duration: float | None, tool: float) -> dict[str, float]:
    """The three parts of a run in seconds; without a duration the start is 0.

    Raises:
        ValueError: The parts do not fit into the wall time.
    """
    start = wall - duration if duration is not None else 0.0
    model = wall - start - tool
    if min(start, model) < -0.05:
        raise ValueError(f"wall {wall}, duration {duration}, tool {tool}")
    return {"start": max(start, 0.0), "tool": tool, "model": max(model, 0.0)}


def compare(runs: list[dict], models: list[str]) -> list[dict]:
    """Per model, task, clock and other condition: how many times longer a run takes than with the server.

    Args:
        runs (list[dict]): rows of `runs.csv`.
        models (list[str]): model ids in the order of the figure.

    Returns:
        list[dict]: `factor`, the median time of the three repeats over that with the server; above 1 the server is
        faster.
    """
    times: dict[tuple, list[float]] = {}
    for r in runs:
        for clock in CLOCKS:
            times.setdefault((r["model"], r["task_id"], clock, r["condition"]), []).append(r[f"{clock}_s"])
    tasks = sorted({r["task_id"] for r in runs})
    return [{"model": m, "task_id": t, "clock": clock, "against": c,
             "factor": median(times[m, t, clock, c]) / median(times[m, t, clock, "C"])}
            for m in models for clock in CLOCKS for c in "AB" for t in tasks]


def run(study: Study2) -> Result:
    from tsbench_explore import theme

    runs: list[dict] = []
    for r in study.rows:
        late = r["outcome"] == "timeout"
        wall = LIMIT_S if late else float(r["wall_time_s"])
        duration = None if late else float(r["duration_s"])
        tool = tool_seconds(study.transcript(r)) if r["condition"] != "A" else 0.0
        runs.append({k: r[k] for k in ("model", "condition", "task_id", "k_index")}
                    | {"time_limit": late, "wall_s": wall, "duration_s": wall if late else duration}
                    | {f"{k}_s": v for k, v in split(wall, duration, tool).items()})
    models = list(theme.MODELS)
    factors = compare(runs, models)
    parts = [{"model": m, "condition": c, "n_runs": len(s), "n_time_limit": sum(r["time_limit"] for r in s),
              **{f"mean_{k}": fmean(r[f"{k}_s"] for r in s) for k in ("start", "tool", "model", "wall")},
              "tool_share": sum(r["tool_s"] for r in s) / sum(r["wall_s"] for r in s)}
             for m in models for c in CONDITIONS
             for s in [[r for r in runs if (r["model"], r["condition"]) == (m, c)]]]
    start = [{"condition": c, "median_start": median(r["start_s"] for r in runs
                                                     if r["condition"] == c and not r["time_limit"])} for c in
                                                         CONDITIONS]
    summary = [{"model": m, "clock": clock, "against": c, "median_factor": median(s), "n_faster": sum(x > 1 for x in s),
                "n_tasks": len(s), "p": sign_test(sum(x > 1 for x in s), len(s))}
               for m in models for clock in CLOCKS for c in "AB"
               for s in [[f["factor"] for f in factors
                          if (f["model"], f["clock"], f["against"]) == (m, clock, c)]]]
    tables = {"parts.csv": parts, "summary.csv": summary, "start.csv": start, "by_task.csv": factors, "runs.csv": runs}
    return Result(
        name="time_split",
        question="Does the server cost or save time, and where does the time go?",
        tables={k: (list(v[0]), v) for k, v in tables.items()}, figure=figure, draws=["parts.csv", "summary.csv"],
        notes=[NOTE, "The clock is the wall time of the harness; it includes the start of the client and the server."],
    )


def figure(folder: pathlib.Path, tables: dict[str, list[dict]]) -> list[str]:
    from matplotlib.patches import Patch

    from tsbench_explore import theme

    note, thin = theme.TEXT["note"], theme.LINE["thin"]
    part = {(r["model"], r["condition"]): r for r in tables["parts.csv"]}
    s = {(r["model"], r["clock"], r["against"]): r for r in tables["summary.csv"]}
    fig, axs = theme.figure("double", 92, 2, 3)
    for ax, (m, token) in zip(axs.ravel(), theme.MODELS.items(), strict=True):
        for y, c in enumerate(CONDITIONS):
            r, left = part[m, c], 0.0
            color = theme.CONDITIONS[c]["color"]
            for k, style in (("start", {"facecolor": theme.COLOR["muted"]}), ("model", {"facecolor": color}),
                             ("tool", {"facecolor": theme.COLOR["paper"], "hatch": "////"})):
                ax.barh(y, r[f"mean_{k}"], left=left, height=0.62, edgecolor=color, linewidth=thin, **style)
                left += r[f"mean_{k}"]
            ax.text(left, y, f"  {left:.0f} s", va="center", fontsize=note)
        ax.set_title(token["label"], fontsize=theme.TEXT["panel"], loc="left")
        ax.text(1, 1.03, f"server faster on {s[m, 'wall', 'A']['n_faster']} of {s[m, 'wall', 'A']['n_tasks']} tasks",
                transform=ax.transAxes, ha="right", va="bottom", fontsize=note)
        ax.set(xlim=(0, 1.18 * max(part[m, c]["mean_wall"] for c in CONDITIONS)), ylim=(2.5, -0.5))
        ax.set_yticks(range(3), ["no tools", "shell", "server"], fontsize=note)
        ax.minorticks_off()
        ax.tick_params(axis="y", length=0)
    fig.supxlabel("Mean wall time of a run (s, own scale per model)", y=0.075, va="bottom",
                  fontsize=theme.TEXT["label"])
    fig.get_layout_engine().set(rect=(0, 0.11, 1, 0.89))  # the strip below holds the legend
    fig.legend([Patch(facecolor=theme.COLOR["muted"]), Patch(facecolor=theme.CONDITIONS["C"]["color"]),
                Patch(facecolor=theme.COLOR["paper"], edgecolor=theme.CONDITIONS["C"]["color"], hatch="////", lw=thin)],
               ["start of client and server", "model", "tool"], loc="lower center", ncols=3, frameon=False,
                   fontsize=note)
    card = theme.Card(
        "Does the server cost or save time, and where does the time go?",
        "three bars per model, split into start, model and tool, each model on its own scale",
        (
            ("one common scale", "invites a comparison of providers"),
            ("time line of single runs", "one run is an anecdote"),
        ),
    )
    return theme.finish(fig, folder, "time_split", card)
