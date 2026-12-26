"""One typical spectrum without tools, with a shell and with the server, above the outcomes of all runs.

Data: the 54 runs of one task and the outcome of all 2862 runs (scores.csv), the level names each run with the server
sent to `ts_fit_spectrum` and what came back for C (transcripts). Simulation: the levels at Dq, B and C of each answer
(tables of `answer_atlas`), and the fit of the server on the four bands with and without counted level names.

The task is chosen by a rule, after the study: the task whose shares of outcomes in the three conditions lie closest
(Euclidean distance) to those of all runs. `choice.csv` ranks all tasks, also for the 44 tested ones alone.
`rules.csv` and `ranks.csv` repeat the choice under all 36 combinations of: 53 or 44 tasks; four outcomes or right
against the rest; Euclidean, sum or largest difference; runs pooled per condition, per condition and family, or per
condition and model. The second figure shows them, with the runs right of every spectrum that some rule puts first.
The task counts equal levels from 1 ("(2)"), the server from 0 ("#1"). A name counted from 1 is refused ("names no
level"); `name_refused` marks the runs to which that happened before their first fit.

A level that depends on C is not drawn for an answer without C (`answer_atlas.depends_on_c`).

Which name a run sent was its own choice, so name and outcome are associated. What the server returns for a name is
calculated.

Falsifier: a run that sent counted names declines C, or one that sent uncounted names gives it.
"""

from __future__ import annotations

import itertools
import pathlib
from collections import Counter

from tsbench_explore import answer_atlas
from tsbench_explore.data import CONDITIONS, FAMILIES, Study2
from tsbench_explore.error_stages import outcome
from tsbench_explore.fits import FIT_TOOL, fit_calls
from tsbench_explore.record import Result

__all__ = ["by_model", "run"]

TASK = "S2-C-K2_literature-05"
KINDS = ("right", "calculation", "judgment", "none")
DRAWN = ("right", "right_rejected", *KINDS[1:])  # the parts of a bar from left to right


def by_model(n: Counter, models: list[str]) -> list[dict]:
    """Outcomes of all runs per model and condition.

    Args:
        n (Counter): runs by (model, condition, outcome), the outcome one of `DRAWN`.
        models (list[str]): model ids in the order of the figure.

    Returns:
        list[dict]: one row per model, condition and outcome with `n_runs` and `n_all`, the runs of the bar.
    """
    return [
        {"model": m, "condition": c, "outcome": k, "n_runs": n[m, c, k], "n_all": sum(n[m, c, x] for x in DRAWN)}
        for m in models
        for c in CONDITIONS
        for k in DRAWN
    ]


def _distances(rows: list[dict], kind: dict[str, str]) -> dict[str, float]:
    """Task -> distance of its outcome shares per condition from those of all `rows`."""
    n = Counter((r["task_id"], r["condition"], kind[r["run_id"]]) for r in rows)
    ids = sorted({r["task_id"] for r in rows})
    per_task = len(rows) / len(ids) / len(CONDITIONS)
    cells = [(c, k) for c in CONDITIONS for k in KINDS]
    mean = {x: sum(n[t, *x] for t in ids) / len(ids) / per_task for x in cells}
    return {t: sum((n[t, *x] / per_task - mean[x]) ** 2 for x in cells) ** 0.5 for t in ids}


def _rules(study: Study2, kind: dict[str, str]) -> tuple[list[dict], list[dict]]:
    """Every selection rule with its first task, and the rank of every task under every rule."""
    tested = [r for r in study.rows if r["class"] != "K5_undetermined"]
    groups = {"condition": (), "condition, family": ("family",), "condition, model": ("model",)}
    size = {
        "sum": lambda d: sum(map(abs, d)),
        "largest": lambda d: max(map(abs, d)),
        "Euclidean": lambda d: sum(x * x for x in d) ** 0.5,
    }
    step = {"sum": 2.0, "largest": 1.0, "Euclidean": 2**0.5}  # one run with another outcome, in runs
    rules, ranks = [], []
    for (n_tasks, rows), (by, keys), outcomes in itertools.product(
        ((53, study.rows), (44, tested)), groups.items(), ("four", "right or not")
    ):
        n, cells = Counter(), set()
        for r in rows:
            k = kind[r["run_id"]]
            cell = (r["condition"], *(r[x] for x in keys), k if outcomes == "four" else k == "right")
            n[r["task_id"], cell] += 1
            cells.add(cell)
        ids = sorted({r["task_id"] for r in rows})
        per_cell = len(rows) / len(ids) / len({c[:-1] for c in cells})
        mean = {c: sum(n[t, c] for t in ids) / len(ids) for c in cells}
        for measure, f in size.items():
            d = {t: f([(n[t, c] - mean[c]) / per_cell for c in sorted(cells, key=str)]) for t in ids}
            order = _rank(d)
            first = min(order, key=order.get)
            name = f"{n_tasks} tasks; {outcomes}; {by}; {measure}"
            rules.append(
                {
                    "rule": name,
                    "first": first,
                    "distance_first": d[first],
                    "distance_shown": d[TASK],
                    "rank_shown": order[TASK],
                    "within_one_run": d[TASK] - d[first] <= step[measure] / per_cell,
                }
            )
            ranks += [{"rule": name, "task_id": t, "rank": k} for t, k in order.items()]
    return rules, ranks


def _rank(distance: dict[str, float]) -> dict[str, int]:
    return {t: i for i, t in enumerate(sorted(distance, key=distance.get), 1)}


def run(study: Study2) -> Result:
    from tsbench_explore import theme
    from tsbench_explore.simulate import fit_spectrum

    kind = {r["run_id"]: outcome(r) for r in study.rows}
    every = _distances(study.rows, kind)
    tested = _distances([r for r in study.rows if r["class"] != "K5_undetermined"], kind)
    ranks, ranks_tested = _rank(every), _rank(tested)
    choice = [
        {
            "rank": ranks[t],
            "task_id": t,
            "distance": every[t],
            "distance_tested": tested.get(t),
            "rank_tested": ranks_tested.get(t),
        }
        for t in sorted(every, key=every.get)
    ]
    if choice[0]["task_id"] != TASK:
        raise ValueError(f"the most typical task is {choice[0]['task_id']}")

    tasks = study.tasks()
    atlas = {
        name: [r for r in rows if r["task_id"] == TASK]
        for name, (_c, rows) in answer_atlas.run(study).tables.items()
        if name in ("tasks.csv", "bands.csv", "runs.csv", "marks.csv")
    }
    peaks = sorted(tasks[TASK]["bands_cm1"])
    names = [b["level"] for b in atlas["bands.csv"]]
    row = {(r["condition"], r["model"], r["k_index"]): r for r in study.rows if r["task_id"] == TASK}
    runs = []
    for r in atlas["runs.csv"]:
        sent = {"level_sent": None, "C_returned": None, "C_source": None, "name_refused": None}
        if r["condition"] == "C":
            tr = study.transcript(row["C", r["model"], r["k_index"]])
            calls = [u["input"] for u in tr.tool_uses if u["name"] == FIT_TOOL]
            tried = fit_calls(tr)
            fit, call = next(
                (f, i)
                for f, i in zip(tried, calls, strict=True)
                if f.result and len(i["observed_peaks_cm1"]) == len(peaks)
            )
            sent = {
                "level_sent": call["band_labels"][-1],
                "C_returned": fit.result["fitted_C"],
                "C_source": fit.result["C_source"],
                "name_refused": any("names no level" in f.error for f in tried[: fit.index]),
            }
        runs.append(r | sent)
    marks = atlas["marks.csv"]
    with_server = [r for r in runs if r["condition"] == "C"]
    groups = [
        {
            "counted": yes,
            "n_runs": len(s),
            "n_right": sum(r["outcome"] == "right" for r in s),
            "n_told_undetermined": sum(r["C_source"] == "undetermined" for r in s),
            "n_without_C": sum(r["C"] is None for r in s),
            "n_name_refused": sum(r["name_refused"] for r in s),
        }
        for yes in (True, False)
        for s in [[r for r in with_server if ("#" in r["level_sent"]) == yes]]
    ]
    fits = []
    for counted in (True, False):
        f = fit_spectrum(
            tasks[TASK]["d_count"],
            peaks,
            include_spin_forbidden=True,
            fit_c=True,
            band_labels=names if counted else [n.split("#")[0] for n in names],
        )
        low, high = f.c_range or (None, None)
        fits.append(
            {"counted": counted, "Dq": float(f.Dq), "B": float(f.B), "C": float(f.C), "C_low": low, "C_high": high}
        )
    n, per_model = Counter(), Counter()
    for r in study.rows:
        k = kind[r["run_id"]]
        if r["unparseable"] == "True":
            again = answer_atlas._rejected(study, r, tasks[r["task_id"]])
            k = "right_rejected" if again and again[1] == "right" else k
        n[r["family"], r["condition"], k] += 1
        per_model[r["model"], r["condition"], k] += 1
    counts = [
        {
            "family": f,
            "condition": c,
            "outcome": k,
            "n_runs": n[f, c, k],
            "n_all": sum(n[f, c, x] for x in ("right_rejected", *KINDS)),
        }
        for f in FAMILIES
        for c in CONDITIONS
        for k in ("right", "right_rejected", *KINDS[1:])
    ]
    rules, ranks = _rules(study, kind)
    firsts = Counter(r["first"] for r in rules)
    spectra = [
        {
            "task_id": t,
            "system": tasks[t]["system"],
            "d": tasks[t]["d_count"],
            "n_first": firsts[t],
            "n_top_10": sum(r["rank"] <= 10 for r in ranks if r["task_id"] == t),
            **{
                f"n_right_{c}": sum((r["task_id"], r["condition"], r["correct"]) == (t, c, "True") for r in study.rows)
                for c in CONDITIONS
            },
        }
        for t in sorted({TASK, *firsts}, key=lambda t: (-firsts[t], t))
    ]
    tables = {
        "rules.csv": rules,
        "ranks.csv": ranks,
        "spectra.csv": spectra,
        "task.csv": atlas["tasks.csv"],
        "bands.csv": atlas["bands.csv"],
        "runs.csv": runs,
        "marks.csv": marks,
        "groups.csv": groups,
        "fits.csv": fits,
        "counts.csv": counts,
        "counts_by_model.csv": by_model(per_model, list(theme.MODELS)),
        "choice.csv": choice,
    }
    return Result(
        name="typical_spectrum",
        question="Which errors go away with a shell and with the server, and which stay?",
        tables={k: (list(v[0]), v) for k, v in tables.items()},
        figure=figure,
        draws=["task.csv", "bands.csv", "runs.csv", "marks.csv", "counts.csv", "counts_by_model.csv",
               "ranks.csv", "spectra.csv"],
        notes=[
            "The task was chosen by a rule after the study; choice.csv ranks all tasks.",
            "Two runs of Sonnet without tools ended in an API error; they count as no answer here.",
        ],
        simulation={
            "function": "tanabesugano.mcp._compute.compute_point and fit_spectrum",
            "input": f"Dq, B, C of the answers to {TASK}; its four bands with and without counted names",
            "output": "marks.csv, fits.csv",
        },
    )


def figure(folder: pathlib.Path, tables: dict[str, list[dict]]) -> list[str]:
    from matplotlib.patches import Patch

    from tsbench_explore import theme
    from tsbench_explore.levels import spread, symbol

    task, runs = tables["task.csv"][0], tables["runs.csv"]
    ink, muted, rule, grid, paper = (theme.COLOR[k] for k in ("ink", "muted", "rule", "grid", "paper"))
    label, note, thin = theme.TEXT["label"], theme.TEXT["note"], theme.LINE["thin"]
    fig, (ax, bars) = theme.figure("double", 142, 2, 1, height_ratios=[2.1, 1.1], sharex=True)
    top, gap = task["top_cm1"], 3
    at = {r["x"]: r["x"] + gap * CONDITIONS.index(r["condition"]) for r in runs}
    kind = {r["x"]: r["outcome"] for r in runs}
    block = {c: [at[r["x"]] for r in runs if r["condition"] == c] for c in CONDITIONS}
    octahedral = task["geometry"] == "Oh"
    heights = spread([b["band_cm1"] for b in tables["bands.csv"]], top / 20)
    for b, y in zip(tables["bands.csv"], heights, strict=True):
        same = [x for x in tables["bands.csv"] if x["level"][0] == b["level"][0]]
        name = symbol(b["level"], gerade=octahedral)
        ax.text(-1, y, f"{b['band_cm1']:.0f}  {name}", ha="right", va="center", fontsize=label)
        for xs in block.values():
            ax.plot(
                [xs[0] - 0.5, xs[-1] + 0.5],
                [b["band_cm1"]] * 2,
                color=rule,
                lw=thin,
                ls="-" if len(same) > 1 else (0, (3, 2)),
                zorder=1,
            )
    for m in tables["marks.csv"]:
        x, e, color = at[m["x"]], m["e_cm1"], theme.text_color(theme.OUTCOMES[kind[m["x"]]])
        if e <= top:
            ax.plot(
                [x - 0.42, x + 0.42], [e, e], color=color, lw=2 * theme.LINE["strong"], solid_capstyle="butt", zorder=3
            )
        else:
            ax.plot(x, top, "^", color=color, ms=3, mew=0, zorder=3)
    base = 0.17 * top  # no band lies below: cut off
    strip = base - 0.07 * top
    for r in runs:
        ax.bar(
            at[r["x"]],
            0.055 * top,
            bottom=strip,
            width=1,
            facecolor=theme.OUTCOMES[r["outcome"]]["color"],
            edgecolor=paper,
            linewidth=thin,
            hatch="////" if r["outcome"] == "none" else None,
        )
        if r["level_sent"]:
            counted = "#" in r["level_sent"]
            ax.plot(at[r["x"]], strip - 0.14 * top, "o", ms=3.5, mfc=ink if counted else paper, mec=ink, mew=0.8)
    title = {"A": "No tools", "B": "Shell", "C": "MCP server"}
    for c, xs in block.items():
        middle = (xs[0] + xs[-1]) / 2
        ax.text(middle, 1.1 * top, title[c], ha="center", va="bottom", fontsize=theme.TEXT["panel"])
        ax.text(
            middle,
            1.045 * top,
            f"{task[f'n_right_{c}']} of {len(xs)} runs correct",
            ha="center",
            va="bottom",
            fontsize=note,
        )
        for k, t in enumerate(theme.MODELS.values()):
            if k:
                ax.plot([xs[0] + 3 * k - 0.5] * 2, [base, top], color=grid, lw=thin, zorder=0)
            ax.text(
                xs[0] + 3 * k + 1,
                strip - 0.015 * top,
                t["label"].replace("DeepSeek", "Deep-\nSeek"),
                ha="center",
                va="top",
                fontsize=note,
                color=muted,
                linespacing=1.0,
            )
    ax.text(
        block["C"][0] - 1, strip - 0.14 * top, "name sent for the 19000 band", ha="right", va="center", fontsize=note
    )
    ax.text(
        block["C"][-1] + 0.5,
        strip - 0.185 * top,
        "●  $^2$T$_{1\\mathrm{g}}$(2)     ○  $^2$T$_{1\\mathrm{g}}$: $C$ declined though the bands fix it",
        ha="right",
        va="top",
        fontsize=note,
    )
    ax.text(
        -10.5,
        1.1 * top,
        f"{task['system'].replace('2+', '$^{2+}$')}, $d^{task['d']}$",
        fontsize=theme.TEXT["panel"],
        va="bottom",
    )
    ax.text(-10.5, 1.045 * top, "ground term $^4$T$_{1\\mathrm{g}}$", fontsize=note, va="bottom")
    ax.text(-10.5, 0.985 * top, "given bands (cm$^{-1}$)", fontsize=note, va="bottom")
    ax.set(xlim=(-10.5, block["C"][-1] + 0.6), ylim=(strip - 0.24 * top, 1.18 * top))
    ax.axis("off")
    _key_to_the_lines(ax, strip, top)
    _all_runs(bars, tables["counts_by_model.csv"], block)
    handles = [Patch(**theme.area(t)) for k, t in theme.OUTCOMES.items() if k != "wrong"]
    handles.append(
        Patch(
            facecolor=theme.OUTCOMES["right"]["color"],
            edgecolor=ink,
            linewidth=0,
            hatch="//////",
            label="correct, format rejected",
        )
    )
    fig.legend(
        handles=handles,
        loc="outside lower center",
        ncols=5,
        frameon=False,
        fontsize=note,
    )
    card = theme.Card(
        "Which errors go away with a shell and with the server, and which stay?",
        "one typical spectrum with every answer, above the outcomes of all runs",
        (
            ("stacked bars alone", "do not show what a calculation or a judgment error is"),
            ("three hand-picked examples", "the reader cannot tell whether they are typical"),
        ),
    )
    return theme.finish(fig, folder, "typical_spectrum", card) + _choice(folder, tables)


def _key_to_the_lines(ax, strip: float, top: float) -> None:
    """What the thin lines and the short bars of the upper panel stand for, below its left edge.

    Args:
        ax: the axes of the upper panel.
        strip (float): lower edge of the row of outcomes, in cm-1.
        top (float): upper end of the energy axis, in cm-1.
    """
    from tsbench_explore import theme

    note = theme.TEXT["note"]
    y = strip - 0.14 * top
    ax.plot([-10.3, -7.3], [y, y], color=theme.COLOR["rule"], lw=theme.LINE["thin"])
    ax.text(-6.8, y, "band given in the task (dashed: spin-forbidden)", va="center", fontsize=note)
    y = strip - 0.21 * top
    for x in (-9.8, -8.8, -7.8):
        ax.plot([x - 0.42, x + 0.42], [y, y], color=theme.COLOR["ink"], lw=2 * theme.LINE["strong"],
                solid_capstyle="butt")
    ax.text(-6.8, y, "level calculated from the $Dq$, $B$, $C$ of the answer", va="center", fontsize=note)


def _all_runs(bars, rows: list[dict], block: dict[str, list[float]]) -> None:
    """The lower panel: the outcomes of all runs, one bar per model under each condition.

    Args:
        bars: the axes of the panel, which share x with the spectrum above.
        rows (list[dict]): rows of `counts_by_model.csv`.
        block (dict[str, list[float]]): x of the runs of each condition in the panel above.
    """
    from tsbench_explore import theme

    ink, paper, thin = theme.COLOR["ink"], theme.COLOR["paper"], theme.LINE["thin"]
    for y, (m, model) in enumerate(theme.MODELS.items()):
        bars.text(-1, y, model["label"], ha="right", va="center", fontsize=theme.TEXT["label"])
        for c, xs in block.items():
            left = xs[0] - 0.5
            for r in rows:
                if (r["model"], r["condition"]) != (m, c) or not r["n_runs"]:
                    continue
                w, again = len(xs) * r["n_runs"] / r["n_all"], r["outcome"] == "right_rejected"
                bars.barh(
                    y,
                    w,
                    left=left,
                    height=0.74,
                    facecolor=theme.OUTCOMES["right" if again else r["outcome"]]["color"],
                    edgecolor=ink if again else paper,
                    linewidth=0 if again else thin,
                    hatch="//////" if again else "////" if r["outcome"] == "none" else None,
                )
                if r["n_runs"] >= 11 and not again and r["outcome"] != "none":
                    bars.text(left + w / 2, y, r["n_runs"], ha="center", va="center", fontsize=theme.TEXT["note"])
                left += w
    title = f"All 53 tasks: outcomes of {rows[0]['n_all']} runs per bar"
    bars.text(-10.5, -0.75, title, fontsize=theme.TEXT["label"], va="bottom")
    bars.set(ylim=(len(theme.MODELS) - 0.5, -1.4))
    bars.axis("off")


def _choice(folder: pathlib.Path, tables: dict[str, list[dict]]) -> list[str]:
    from tsbench_explore import theme
    from tsbench_explore.answer_atlas import formula

    label, note, ink, grid = theme.TEXT["label"], theme.TEXT["note"], theme.COLOR["ink"], theme.COLOR["grid"]
    rows = tables["spectra.csv"]
    shown = next(r for r in rows if r["task_id"] == TASK)
    fig, ax = theme.figure("double", 18 + 8 * len(rows))
    for y, r in enumerate(rows):
        bold = "bold" if r is shown else "normal"
        ranks = sorted(k["rank"] for k in tables["ranks.csv"] if k["task_id"] == r["task_id"])
        seen = Counter()
        ax.plot([1, 53], [y, y], color=grid, lw=theme.LINE["thin"], zorder=0)
        for k in ranks:
            up = seen[k] // 2 + 1 if seen[k] % 2 else -(seen[k] // 2)
            ax.plot(k, y + up * 0.075, "o", ms=2.2, mew=0.5, mec=ink, mfc=ink if r is shown else "none")
            seen[k] += 1
        what = formula(r["system"]) if r["system"] else "calculated"
        name = f"{r['task_id'][5:7]}-{r['task_id'][-2:]}  {what}, d$^{r['d']}$"
        ax.text(-1, y, name, ha="right", va="center", fontsize=label, fontweight=bold)
        ax.text(57, y, r["n_first"], ha="center", va="center", fontsize=label)
        for x, c in zip((64, 68, 72), CONDITIONS, strict=True):
            ax.text(x, y, r[f"n_right_{c}"], ha="center", va="center", fontsize=label)
    n = {
        c: sum(r["n_runs"] for r in tables["counts.csv"] if (r["condition"], r["outcome"]) == (c, "right"))
        for c in CONDITIONS
    }
    y = len(rows)
    ax.text(62, y, "mean of all 53", ha="right", va="center", fontsize=note)
    for x, c, name in zip((64, 68, 72), CONDITIONS, ("no\ntools", "shell", "server"), strict=True):
        ax.text(x, y, f"{n[c] / 53:.1f}", ha="center", va="center", fontsize=note)
        ax.text(x, -0.75, name, ha="center", va="bottom", fontsize=note, linespacing=1.0)
    ax.text(57, -0.75, "times\nfirst", ha="center", va="bottom", fontsize=note, linespacing=1.0)
    ax.text(68, -1.65, "correct runs of 18", ha="center", va="bottom", fontsize=note)
    ax.set(xlim=(-1, 74), ylim=(len(rows) + 0.4, -2.0), xticks=[1, 10, 20, 30, 40, 53], yticks=[])
    ax.set_xlabel("Rank of the spectrum under each rule", loc="left")
    ax.spines[["left", "top", "right"]].set_visible(False)
    ax.spines["bottom"].set_bounds(1, 53)
    ax.tick_params(axis="x", which="minor", length=0)
    card = theme.Card(
        "Would another rule have chosen another typical spectrum?",
        "ranks of every spectrum that some rule puts first, beside its right runs",
        (
            ("one rule named in the text", "shows no other candidate"),
            ("matrix of 36 rules and 53 spectra", "most of its cells do not matter"),
        ),
    )
    return theme.finish(fig, folder, "typical_spectrum_b", card)
