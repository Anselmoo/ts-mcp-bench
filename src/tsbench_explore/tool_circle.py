"""Which server tools the models use together, and one run step by step.

Data: every tool call of the 954 runs with the server (transcripts, scores.csv). Computation: for each pair of tools the
runs that used both and the share of them that were right, over all models and per model. Calls to tools that the
server does not offer are counted apart. The example is a run that used exactly the four tools most runs use; it shows
an order of calls and stands for no model.

`server_tools.csv` and `server_tools_by_model.csv` hold every tool by its own name. The names are those that the client
listed at the start of each run with the server; all runs must list the same. The description is the first sentence that
the installed server gives for the tool, and its names must be the recorded ones. The transcripts hold no descriptions.

Falsifier: most runs use the plotting or explaining tools beside the fit.
"""

from __future__ import annotations

import itertools
import pathlib
from collections import Counter
from importlib.metadata import version

from tsbench_explore.data import Study2
from tsbench_explore.record import Result
from tsbench_explore.simulate import tool_descriptions

__all__ = ["TOOLS", "by_model", "run", "server_tools"]

PREFIX = "mcp__tanabesugano__"
TOOLS = {
    "ts_fit_spectrum": "fit a\nspectrum",
    "ts_terms_table_data": "table of\nlevels",
    "ts_compute_app": "levels at\none point",
    "ts_ratio_fit_app": "ratio of\ntwo bands",
    "ts_nephelauxetic": "nephelauxetic\nratio",
    "ts_reverse_fit_app": "reverse\nfit",
    "ts_explain": "explain\na term",
    "other": "plots and\nother tools",
}
MISSING = "No such tool available"
NONE = "no server tool"
CASE = ("gemma-4-31b-it", "S2-C-K2_literature-08", "2")
FEW = 5  # pairs of tools in fewer runs of a model are in the table, not in the figure


def by_model(runs: list[dict], models: list[str]) -> tuple[list[dict], list[dict]]:
    """Runs per tool and per pair of tools, for each model.

    Args:
        runs (list[dict]): one row per run with `model`, `right` and `tools`, the names of its calls in order.
        models (list[str]): model ids in the order of the figure; a tool a model never used gets zeros.

    Returns:
        tuple[list[dict], list[dict]]: one row per model and tool (`NONE` last) with `n_runs`, `n_calls`, `n_right` and
        `n_model`, all runs of the model, and one row per model and pair of tools used in the same run with `n_runs`,
        `n_right` and `share_right`.
    """
    tools: list[dict] = []
    links: list[dict] = []
    for m in models:
        own = [r for r in runs if r["model"] == m]
        for t in TOOLS:
            s = [r for r in own if t in r["tools"]]
            calls = sum(r["tools"].count(t) for r in s)
            tools.append(
                {"model": m, "tool": t, "n_runs": len(s), "n_calls": calls, "n_right": _right(s), "n_model": len(own)}
            )
        idle = [r for r in own if not r["tools"]]
        tools.append(
            {"model": m, "tool": NONE, "n_runs": len(idle), "n_calls": 0, "n_right": _right(idle), "n_model": len(own)}
        )
        for a, b in itertools.combinations(TOOLS, 2):
            s = [r for r in own if a in r["tools"] and b in r["tools"]]
            if s:
                n = {"n_runs": len(s), "n_right": _right(s), "share_right": _right(s) / len(s)}
                links.append({"model": m, "tool_1": a, "tool_2": b, **n})
    return tools, links


def server_tools(listed: list[frozenset[str]], runs: list[dict], models: list[str],
                 described: dict[str, str]) -> tuple[list[dict], list[dict]]:
    """Every tool of the server by its own name: what it returns, and who called it.

    Args:
        listed (list[frozenset[str]]): the tools that the client listed, one set per run.
        runs (list[dict]): one row per run with `model` and `called`, the names of its calls to existing tools.
        models (list[str]): model ids in the order of the figure.
        described (dict[str, str]): name and description of the tools of the installed server.

    Returns:
        tuple[list[dict], list[dict]]: one row per tool, the most called first, with `n_runs_listed`, `n_runs` and
        `n_calls`; and one row per tool and model with `n_runs`, `n_calls` and `n_model`, all runs of the model.

    Raises:
        ValueError: The runs list different tools, one was called that none lists, or the server has other names.
    """
    names = listed[0]
    if set(listed) != {names}:
        raise ValueError(f"the runs list {len(set(listed))} different sets of tools")
    if stray := {t for r in runs for t in r["called"]} - names:
        raise ValueError(f"called and not listed: {sorted(stray)}")
    if set(described) != names:
        raise ValueError(f"the installed server has other tools: {sorted(set(described) ^ names)}")
    n_calls = Counter(t for r in runs for t in r["called"])
    order = sorted(names, key=lambda t: (-n_calls[t], t))
    tools = [{"tool": t, "description": described[t], "description_source": f"tanabesugano {version('tanabesugano')}",
              "n_runs_listed": len(listed), "n_runs": sum(t in r["called"] for r in runs), "n_calls": n_calls[t]}
             for t in order]
    own = {m: [r["called"] for r in runs if r["model"] == m] for m in models}
    return tools, [{"tool": t, "model": m, "n_runs": sum(t in c for c in own[m]),
                    "n_calls": sum(c.count(t) for c in own[m]), "n_model": len(own[m])} for t in order for m in models]


def _right(runs: list[dict]) -> int:
    return sum(r["right"] for r in runs)


def run(study: Study2) -> Result:
    from tsbench_explore import theme

    use, right, pairs, pair_right, calls, unknown = (Counter() for _ in range(6))
    case: list[dict] = []
    n_none, runs, listed = 0, [], []
    for r in study.rows:
        if r["condition"] != "C":
            continue
        tr = study.transcript(r)
        missing = {x["tool_use_id"] for x in tr.tool_results if MISSING in x["content"][:200]}
        listed.append(frozenset(t.removeprefix(PREFIX) for t in (tr.init or {})["tools"] if t.startswith(PREFIX)))
        names, called = [], []
        for u in tr.tool_uses:
            if u["id"] in missing:
                unknown[u["name"]] += 1
            elif u["name"].startswith(PREFIX):
                name = u["name"].removeprefix(PREFIX)
                called.append(name)
                names.append(name if name in TOOLS else "other")
        ok = r["correct"] == "True"
        runs.append({"model": r["model"], "right": ok, "tools": names, "called": called})
        calls.update(names)
        n_none += not names
        for t in set(names):
            use[t] += 1
            right[t] += ok
        for p in itertools.combinations([t for t in TOOLS if t in names], 2):
            pairs[p] += 1
            pair_right[p] += ok
        if (r["model"], r["task_id"], r["k_index"]) == CASE:
            case = [
                {"step": k, "tool": t, "model": r["model"], "task_id": r["task_id"], "right": ok}
                for k, t in enumerate(names, 1)
            ]
    tools: list[dict] = [{"tool": t, "n_runs": use[t], "n_calls": calls[t], "n_right": right[t]} for t in TOOLS]
    tools.append({"tool": NONE, "n_runs": n_none, "n_calls": 0, "n_right": None})
    if {r["tool"] for r in case} != {t for t, _n in use.most_common(4)}:
        raise ValueError(f"the example does not use the four tools of most runs: {use.most_common(4)}")
    links = [
        {"tool_1": a, "tool_2": b, "n_runs": n, "n_right": pair_right[a, b], "share_right": pair_right[a, b] / n}
        for (a, b), n in sorted(pairs.items())
    ]
    odd = [{"name": k, "n_calls": v} for k, v in sorted(unknown.items())]
    tools_by_model, pairs_by_model = by_model(runs, list(theme.MODELS))
    every, every_by_model = server_tools(listed, runs, list(theme.MODELS), tool_descriptions())
    return Result(
        name="tool_circle",
        question="Which server tools do the models use, and which together?",
        tables={
            "tools.csv": (list(tools[0]), tools),
            "pairs.csv": (list(links[0]), links),
            "case.csv": (list(case[0]), case),
            "unknown_names.csv": (list(odd[0]), odd),
            "tools_by_model.csv": (list(tools_by_model[0]), tools_by_model),
            "pairs_by_model.csv": (list(pairs_by_model[0]), pairs_by_model),
            "server_tools.csv": (list(every[0]), every),
            "server_tools_by_model.csv": (list(every_by_model[0]), every_by_model),
        },
        figure=figure,
        draws=["case.csv", "tools_by_model.csv", "pairs_by_model.csv"],
        notes=["A tool of the app family returns the same numbers as its data twin."],
    )


def figure(folder: pathlib.Path, tables: dict[str, list[dict]]) -> list[str]:
    from matplotlib.cm import ScalarMappable

    from tsbench_explore import theme

    fig, axs = theme.figure("double", 108, 2, 4, width_ratios=[0.72, 1, 1, 1])
    for a in axs[:, 0]:
        a.remove()
    case = tables["case.csv"]
    _steps(fig.add_subplot(axs[0, 0].get_gridspec()[:, 0]), case)
    used = {(r["model"], r["tool"]): r["n_runs"] for r in tables["tools_by_model.csv"]}
    links = {m: [r for r in tables["pairs_by_model.csv"] if r["model"] == m] for m in theme.MODELS}
    cmap, norm = theme.share_map()
    for ax, (m, token) in zip(axs[:, 1:].flat, theme.MODELS.items(), strict=True):
        _circle(ax, {t: used[m, t] for t in TOOLS}, [r for r in links[m] if r["n_runs"] >= FEW])
        ax.set_title(token["label"], fontsize=theme.TEXT["panel"], pad=12)
        ax.text(
            0.5,
            1.02,
            f"no server tool: {used[m, NONE]} runs",
            transform=ax.transAxes,
            ha="center",
            va="bottom",
            fontsize=theme.TEXT["note"],
        )
    bar = fig.colorbar(
        ScalarMappable(norm, cmap), ax=axs[:, 1:], orientation="horizontal", shrink=0.45, aspect=28, pad=0.02
    )
    bar.set_ticks([0, 0.5, 1], labels=["0", "50 %", "100 %"])
    bar.set_label("Share of correct runs", fontsize=theme.TEXT["note"])
    card = theme.Card(
        "Which server tools do the models use, and which together?",
        "one circle of tools per model with a line per pair, beside one run step by step",
        (
            ("bars of calls", "do not show what is used together"),
            ("one circle for all models", "hides the single model"),
        ),
    )
    return theme.finish(fig, folder, "tool_circle", card)


def _steps(ax, case: list[dict]) -> None:
    """The calls of one run from top to bottom, its outcome last.

    Args:
        ax: the axes of the panel.
        case (list[dict]): rows of `case.csv`, one per call.
    """
    from tsbench_explore import theme

    ok = case[-1]["right"]
    steps = [*(TOOLS[r["tool"]].replace("\n", " ") for r in case), f"answer: {'correct' if ok else 'wrong'}"]
    for k, t in enumerate(steps):
        last = k == len(steps) - 1
        fill = theme.OUTCOMES["right" if ok else "wrong"]["color"] if last else theme.COLOR["region"]
        box = {"facecolor": fill, "edgecolor": theme.COLOR["rule"], "linewidth": theme.LINE["thin"]}
        ax.text(
            0.5, -k, t, ha="center", va="center", fontsize=theme.TEXT["label"], bbox=box | {"boxstyle": "round,pad=0.4"}
        )
        if not last:
            arrow = {"arrowstyle": "->", "color": theme.COLOR["ink"], "lw": theme.LINE["thin"]}
            ax.annotate("", (0.5, -k - 0.72), (0.5, -k - 0.28), arrowprops=arrow)
    ax.set(xlim=(0, 1), ylim=(-len(steps) + 0.2, 0.8))
    ax.axis("off")
    ax.set_title(
        f"One run of {theme.MODELS[case[0]['model']]['label']}\non [NiF$_6$]$^{{4-}}$", fontsize=theme.TEXT["panel"]
    )


def _circle(ax, sizes: dict[str, int], links: list[dict]) -> None:
    """The tools of one model at fixed places on a circle and a curved line per pair used in the same run.

    Args:
        ax: the axes of the panel.
        sizes (dict[str, int]): runs per tool, in the order of `TOOLS`; a tool without runs is an open point.
        links (list[dict]): rows of `pairs_by_model.csv` to draw; the scale of the widths is the same for all models.
    """
    import math

    from matplotlib.patches import PathPatch
    from matplotlib.path import Path

    from tsbench_explore import theme

    cmap, norm = theme.share_map()
    at = {
        t: (math.cos(a), math.sin(a)) for k, t in enumerate(sizes) for a in [math.pi / 2 - 2 * math.pi * k / len(sizes)]
    }
    for r in sorted(links, key=lambda r: -r["n_runs"]):
        p, q = at[r["tool_1"]], at[r["tool_2"]]
        path = Path([p, ((p[0] + q[0]) * 0.25, (p[1] + q[1]) * 0.25), q], [1, 3, 3])
        width = theme.LINE["thin"] + r["n_runs"] / 20
        for color, lw in ((theme.COLOR["rule"], width + 2 * theme.LINE["thin"]), (cmap(norm(r["share_right"])), width)):
            ax.add_patch(PathPatch(path, fill=False, edgecolor=color, linewidth=lw, capstyle="butt", zorder=2))
    for t, n in sizes.items():
        x, y = at[t]
        fill = theme.COLOR["ink"] if n else theme.COLOR["paper"]
        ax.plot(
            x, y, "o", ms=2.5 + 0.6 * math.sqrt(n), mfc=fill, mec=theme.COLOR["ink"], mew=theme.LINE["thin"], zorder=3
        )
        ax.text(
            1.26 * x,
            1.26 * y,
            f"{TOOLS[t]}: {n}",
            fontsize=theme.TEXT["note"],
            linespacing=1.1,
            color=theme.COLOR["ink" if n else "muted"],
            ha="center" if abs(x) < 0.2 else "left" if x > 0 else "right",
            va="bottom" if y > 0.8 else "top" if y < -0.8 else "center",
        )
    ax.set(xlim=(-2.25, 2.25), ylim=(-1.75, 1.7), aspect="equal")
    ax.axis("off")
