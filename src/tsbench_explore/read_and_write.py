"""Tools move the work from writing to reading.

Data: total and output tokens of all runs with a token count (scores.csv); for one task and one model, the tokens the
model was handed at every step (usage of each message in the transcript). Computation: written = output tokens, read =
total minus output, both as means per run. A model is handed the whole conversation again at every step, so reading adds
up over the steps; cached reading counts in full.

Falsifier: the ratio of read to written tokens does not rise from A to C.
"""

from __future__ import annotations

import pathlib

from tsbench_explore.data import CONDITIONS, Study2
from tsbench_explore.record import Result

__all__ = ["run"]

CASE = ("claude-haiku-5-5", "S2-C-K2_literature-08", "1")
PARTS = ("input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens")


def _steps(events: list[dict]) -> list[int]:
    """Tokens handed to the model at each step; the parts of one message carry the same usage and count once."""
    seen = {}
    for e in events:
        message = e.get("message") or {}
        if e.get("type") == "assistant" and message.get("usage"):
            seen[message.get("id")] = sum(message["usage"].get(p) or 0 for p in PARTS)
    return list(seen.values())


def run(study: Study2) -> Result:
    from tsbench_explore import theme

    rows, case = [], []
    for m in theme.MODELS:
        for c in CONDITIONS:
            s = [r for r in study.rows if (r["model"], r["condition"]) == (m, c) and r["output_tokens"]]
            w = sum(float(r["output_tokens"]) for r in s) / len(s)
            t = sum(float(r["total_tokens"]) for r in s) / len(s)
            rows.append(
                {
                    "model": m,
                    "condition": c,
                    "n_runs": len(s),
                    "n_without_count": sum((r["model"], r["condition"]) == (m, c) for r in study.rows) - len(s),
                    "written": w,
                    "read": t - w,
                    "read_per_written": (t - w) / w,
                    "mean_turns": sum(float(r["num_turns"] or 0) for r in s) / len(s),
                }
            )
    for r in study.rows:
        if (r["model"], r["task_id"], r["k_index"]) == CASE:
            total = 0
            for k, n in enumerate(_steps(study.transcript(r).events), 1):
                total += n
                case.append(
                    {
                        "model": r["model"],
                        "task_id": r["task_id"],
                        "condition": r["condition"],
                        "step": k,
                        "handed": n,
                        "handed_so_far": total,
                    }
                )
    return Result(
        name="read_and_write",
        question="Do tools save tokens or move them?",
        tables={"written.csv": (list(rows[0]), rows), "case.csv": (list(case[0]), case)},
        figure=figure,
        draws=["written.csv", "case.csv"],
        notes=["Cached reading counts in full.",
        "Runs without a token count are left out; they reached the time limit."],
    )


def figure(folder: pathlib.Path, tables: dict[str, list[dict]]) -> list[str]:
    from tsbench_explore import theme
    from tsbench_explore.shapes import condition_paths

    rows, case, note = tables["written.csv"], tables["case.csv"], theme.TEXT["note"]
    fig, (left, ax) = theme.figure("double", 88, 1, 2, width_ratios=[1, 1.9])
    for c in CONDITIONS:
        pts = [r for r in case if r["condition"] == c]
        left.plot([r["step"] for r in pts], [r["handed_so_far"] / 1000 for r in pts], **theme.mark(theme.CONDITIONS[c]))
        end = pts[-1]
        left.annotate(
            theme.CONDITIONS[c]["label"],
            (end["step"], end["handed_so_far"] / 1000),
            (5, -8) if c == "A" else (0, 6),
            textcoords="offset points",
            fontsize=note,
            ha={"A": "left", "B": "right", "C": "center"}[c],
        )
    top = max(r["handed_so_far"] for r in case) / 1000
    left.set(xlabel="Step of the run", ylabel="Tokens read so far (thousands)", ylim=(0, 1.12 * top))
    left.xaxis.get_major_locator().set_params(integer=True)
    model = theme.MODELS[case[0]["model"]]["label"]
    left.set_title(f"One task, one model\n{model} on [NiF$_6$]$^{{4-}}$", fontsize=theme.TEXT["panel"])
    low, high = 1500, 2e5
    for k, x, t in (
        (1, 75000, "read = written"),
        (10, 60000, "10 x written"),
        (100, 2600, "100 x written"),
        (0.1, 75000, "0.1 x written"),
    ):
        ax.plot([low, high], [k * low, k * high], color=theme.COLOR["grid"], lw=theme.LINE["thin"], zorder=0)
        ax.text(x, k * x * 1.15, t, fontsize=note, color=theme.COLOR["muted"], rotation=33, rotation_mode="anchor")
    handles = condition_paths(ax, rows, "written", "read")
    ax.set(
        xscale="log",
        yscale="log",
        xlim=(low, high),
        ylim=(1500, 1.2e6),
        xlabel="Tokens written per run (mean, log scale)",
        ylabel="Tokens read per run (mean, log scale)",
    )
    ax.set_xticks([2000, 5000, 10000, 20000, 50000, 100000], ["2k", "5k", "10k", "20k", "50k", "100k"])
    ax.set_yticks([2000, 10000, 100000, 1000000], ["2k", "10k", "100k", "1M"])
    ax.minorticks_off()
    ax.set_title("All tasks, all models", fontsize=theme.TEXT["panel"])
    fig.legend(handles=handles, loc="outside lower center", ncols=6, frameon=False, fontsize=theme.TEXT["label"])
    card = theme.Card(
        "Do tools save tokens or move them?",
        "running sum of one run beside read against written tokens of all runs",
        (
            ("total tokens as bars", "hide the two parts"),
            ("stacked bars", "the scales of the two parts differ too much"),
        ),
    )
    return theme.finish(fig, folder, "read_and_write", card)
