"""What the shell scripts are built from: known formulas or the many-electron problem from first principles.

Data: the Python in the shell commands of the 954 runs of condition B, parsed and never run (`scripts.python_pieces`).
A run holds a building block when any piece calls one of the functions listed in `scripts.CALLS` or spells out a matrix
with computed entries. Choosing some of the bands with `combinations` is a search for a foreign band and no determinant
(`scripts.leaves_a_band_out`). Computation: for each block, and for each pair of blocks, the runs that hold it and the
share of them right, per model and for the two groups of `PANELS`. The figure shows the single blocks; the pairs are in
the tables.

Names of functions show what a script calls, not whether it is right.
Falsifier: Gemma and Qwen combine the same blocks as the other four models.
"""

from __future__ import annotations

import itertools
import pathlib
from collections import Counter

from tsbench_explore.data import Study2
from tsbench_explore.record import Result
from tsbench_explore.scripts import INGREDIENTS, ingredients, python_pieces

__all__ = ["by_model", "run"]

PANELS = {
    "Opus, Sonnet, Haiku, DeepSeek": (
        "claude-opus-5-5",
        "claude-sonnet-5-5",
        "claude-haiku-5-5",
        "deepseek-v4.1-flash-1017",
    ),
    "Gemma, Qwen": ("gemma-4-31b-it", "qwen3.6-35b-a3b"),
}
PRINCIPLES = ("determinants", "wigner", "harmonics")


def by_model(runs: list[dict], models: list[str]) -> tuple[list[dict], list[dict], list[dict]]:
    """Runs with a program per building block, per pair of blocks and per way of calculating, for each model.

    Args:
        runs (list[dict]): one row per run with `model`, `right` and `blocks`, the set of its building blocks.
        models (list[str]): model ids in the order of the figure; a block a model never used gets zeros.

    Returns:
        tuple[list[dict], list[dict], list[dict]]: rows per model and block, per model and pair of blocks found in the
        same run, and per model and way (from first principles or not), each with `n_runs` and `n_right`; pairs also
        with `share_right`, ways with `n_with_python`.
    """
    blocks, links, ways = [], [], []
    for m in models:
        own = [r for r in runs if r["model"] == m]
        blocks += [{"model": m, "block": i, **_count([r for r in own if i in r["blocks"]])} for i in INGREDIENTS]
        for a, b in itertools.combinations(INGREDIENTS, 2):
            if s := [r for r in own if {a, b} <= r["blocks"]]:
                n = _count(s)
                links.append({"model": m, "block_1": a, "block_2": b, **n, "share_right": n["n_right"] / n["n_runs"]})
        for p in (True, False):
            s = [r for r in own if bool(r["blocks"] & set(PRINCIPLES)) == p]
            ways.append({"model": m, "from_first_principles": p, **_count(s), "n_with_python": len(own)})
    return blocks, links, ways


def _count(runs: list[dict]) -> dict[str, int]:
    return {"n_runs": len(runs), "n_right": sum(r["right"] for r in runs)}


def run(study: Study2) -> Result:
    from tsbench_explore import theme

    kept, tasks = [], study.tasks()
    group = {m: g for g, members in PANELS.items() for m in members}
    has, right, pairs, pair_right, runs, first = (Counter() for _ in range(6))
    for r in study.rows:
        if r["condition"] != "B":
            continue
        trees = [p.tree for p in python_pieces(study.transcript(r)) if p.tree is not None]
        if not trees:
            continue
        g, ok = group[r["model"]], r["correct"] == "True"
        found = set().union(*(ingredients(t, len(tasks[r["task_id"]]["bands_cm1"] or [])) for t in trees))
        kept.append({"model": r["model"], "right": ok, "blocks": found})
        principle = bool(found & set(PRINCIPLES))
        runs[g] += 1
        first[g, principle, "n"] += 1
        first[g, principle, "right"] += ok
        for i in found:
            has[g, i] += 1
            right[g, i] += ok
        for a, b in itertools.combinations([i for i in INGREDIENTS if i in found], 2):
            pairs[g, a, b] += 1
            pair_right[g, a, b] += ok
    blocks = [
        {"group": g, "block": i, "n_runs": has[g, i], "n_right": right[g, i]} for g in PANELS for i in INGREDIENTS
    ]
    links = [
        {"group": g, "block_1": a, "block_2": b, "n_runs": n, "share_right": pair_right[g, a, b] / n}
        for (g, a, b), n in sorted(pairs.items())
    ]
    ways = [
        {
            "group": g,
            "from_first_principles": p,
            "n_runs": first[g, p, "n"],
            "n_right": first[g, p, "right"],
            "n_with_python": runs[g],
        }
        for g in PANELS
        for p in (True, False)
    ]
    own_blocks, own_links, own_ways = by_model(kept, list(theme.MODELS))
    return Result(
        name="script_circle",
        question="What do the models build their own programs from?",
        tables={
            "blocks.csv": (list(blocks[0]), blocks),
            "pairs.csv": (list(links[0]), links),
            "ways.csv": (list(ways[0]), ways),
            "blocks_by_model.csv": (list(own_blocks[0]), own_blocks),
            "pairs_by_model.csv": (list(own_links[0]), own_links),
            "ways_by_model.csv": (list(own_ways[0]), own_ways),
        },
        figure=figure,
        draws=["blocks_by_model.csv", "ways_by_model.csv"],
        notes=[
            "Models choose their approach per task, so blocks mix with task difficulty.",
            "Pairs of blocks are in the tables, not in the figure.",
        ],
    )


def figure(folder: pathlib.Path, tables: dict[str, list[dict]]) -> list[str]:
    from matplotlib.cm import ScalarMappable

    from tsbench_explore import theme

    fig, ax = theme.figure("double", 116)
    ways = {(r["model"], r["from_first_principles"]): r for r in tables["ways_by_model.csv"]}
    _matrix(ax, tables["blocks_by_model.csv"], {m: ways[m, True]["n_with_python"] for m in theme.MODELS})
    cmap, norm = theme.share_map()
    bar = fig.colorbar(ScalarMappable(norm, cmap), ax=ax, orientation="horizontal", shrink=0.35, aspect=30, pad=0.01)
    bar.set_ticks([0, 0.5, 1], labels=["0", "50 %", "100 %"])
    bar.set_label("Share of correct runs", fontsize=theme.TEXT["note"])
    card = theme.Card(
        "What do the models build their own programs from?",
        "dot matrix of building blocks and models",
        (
            ("circle of blocks with a chord per pair", "the chords cross and cannot be followed"),
            ("one column for four models", "hides the single model"),
        ),
    )
    return theme.finish(fig, folder, "script_circle", card)


def _matrix(ax, blocks: list[dict], programs: dict[str, int]) -> None:
    """One row per building block, one column per model; the blocks of a first-principles calculation stand apart.

    Args:
        ax: the axes.
        blocks (list[dict]): rows of `blocks_by_model.csv`.
        programs (dict[str, int]): runs with a program per model, for the head of its column.
    """
    from tsbench_explore import theme

    cmap, norm = theme.share_map()
    note, label, panel = (theme.TEXT[k] for k in ("note", "label", "panel"))
    rows = sorted(INGREDIENTS, key=lambda i: i not in PRINCIPLES)
    at = {i: k + 0.9 * (i not in PRINCIPLES) for k, i in enumerate(rows)}
    columns = {m: k for k, m in enumerate(theme.MODELS)}
    for i, y in at.items():
        ax.plot([-0.35, len(columns) - 0.4], [y, y], color=theme.COLOR["grid"], lw=theme.LINE["thin"], zorder=0)
        ax.text(-0.5, y, INGREDIENTS[i].replace("\n", " "), ha="right", va="center", fontsize=label,
                fontweight="bold" if i in PRINCIPLES else "normal")
    for r in blocks:
        x, y, n = columns[r["model"]], at[r["block"]], r["n_runs"]
        if not n:
            ax.plot(x, y, ".", color=theme.COLOR["rule"], ms=2)
            continue
        size = 1.45 * n**0.5
        ax.plot(x, y, "o", ms=size, color=cmap(norm(r["n_right"] / n)), mec=theme.COLOR["rule"],
                mew=theme.LINE["thin"])
        ax.annotate(n, (x, y), (size / 2 + 2, 0), textcoords="offset points", va="center", fontsize=note,
                    bbox={"facecolor": theme.COLOR["paper"], "edgecolor": "none", "pad": 0.3})
    for m, x in columns.items():
        ax.text(x, -1.5, theme.MODELS[m]["label"], ha="center", va="bottom", fontsize=panel)
        ax.text(x, -1.4, f"{programs[m]} runs with\na program", ha="center", va="top", fontsize=note, linespacing=1.2)
    ax.text(-1.95, at[PRINCIPLES[0]] - 0.7, "From first principles", va="center", fontsize=note)
    ax.text(-1.95, min(y for i, y in at.items() if i not in PRINCIPLES) - 0.7, "Other blocks", va="center",
            fontsize=note)
    ax.set(xlim=(-2, len(columns) - 0.35), ylim=(max(at.values()) + 0.6, -2))
    ax.axis("off")
