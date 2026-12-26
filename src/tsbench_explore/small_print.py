"""Where in the server's replies the reference values stood.

Data: every reply of `ts_fit_spectrum` in the runs with the server (transcripts), on tasks whose required parameters
are all determined; verdicts. A reply has a headline (the fitted values), a list of further minima, and warnings that
may name another solution. Computation: whether the reference values, within the tolerance, stood in the headline of
any reply of the run, only below it, or nowhere, or whether no
fit came back at all.

Chance: the same search with the key of another task of the same d count (`by_chance.csv`). The case is one spectrum on
which two runs of one model got the same two replies and answered differently.

Falsifier: the right values are missing from most replies of the wrong runs.
"""

from __future__ import annotations

import pathlib
import re

from tsbench_explore.data import Study2
from tsbench_explore.error_stages import outcome
from tsbench_explore.fits import fit_calls
from tsbench_explore.reading import within
from tsbench_explore.record import Result

__all__ = ["by_model", "place", "run"]

CASE = ("S2-C-K4_crossover_freeC-05", "claude-haiku-5-5")
OTHER = re.compile(r"fitted C = ([\d.]+) gives Dq = ([\d.]+), B = ([\d.]+)")
PLACES = ("headline", "small print", "nowhere", "no fit")


def _solutions(result: dict) -> list[dict]:
    """Every solution below the headline: the listed minima and those named in a warning."""
    named = [dict(zip(("C", "Dq", "B"), map(float, m), strict=True))
             for w in result.get("warnings") or [] for m in OTHER.findall(w)]
    return [{p: m[p] for p in ("Dq", "B", "C")} for m in result.get("minima") or []] + named


def place(task: dict, results: list[dict]) -> str:
    if not results:
        return PLACES[3]
    if any(within(task, {p: x[f"fitted_{p}"] for p in ("Dq", "B", "C")}) for x in results):
        return PLACES[0]
    return PLACES[1] if any(within(task, v) for x in results for v in _solutions(x)) else PLACES[2]


def only_held(task: dict, results: list[dict]) -> bool:
    """The right values stood in a reply, but only with a C that the server held and did not find.

    A reply with a default or given C (`C_source`) lists minima over Dq and B at this C. When that C is right by luck,
    the server did not find it. A minimum with another C comes from a fit of C.
    """
    if "C" not in task["required"]:
        return False
    hits = []
    for x in results:
        held = x["fitted_C"] if x.get("C_source") in ("default", "given") else None
        for v in ({p: x[f"fitted_{p}"] for p in ("Dq", "B", "C")}, *_solutions(x)):
            if within(task, v):
                hits.append(held is not None and abs(v["C"] - held) < 1)
    return bool(hits) and all(hits)


def by_model(runs: list[dict], models: list[str]) -> list[dict]:
    """Runs with the server counted per model and place of the right values.

    Args:
        runs (list[dict]): rows of `runs.csv` with `model`, `place` and `outcome`.
        models (list[str]): model ids in the order of the figure; an empty cell gets zeros.

    Returns:
        list[dict]: one row per model and place (models outer, `PLACES` inner) with `n_runs`, `n_right`, `n_wrong`.
    """
    out = []
    for m in models:
        for k in PLACES:
            s = [x for x in runs if (x["model"], x["place"]) == (m, k)]
            right = sum(x["outcome"] == "right" for x in s)
            out.append({"model": m, "place": k, "n_runs": len(s), "n_right": right, "n_wrong": len(s) - right})
    return out


def run(study: Study2) -> Result:
    from tsbench_explore import theme

    use = {i: t for i, t in sorted(study.tasks().items())
           if t["answer_schema"] == "fit_v3" and not t["class"].startswith("K5") and t["required"]}
    rows, chance, listed, case = [], [], [], []
    for r in study.rows:
        i = r["task_id"]
        if r["condition"] != "C" or i not in use:
            continue
        t, got = use[i], [f.result for f in fit_calls(study.transcript(r)) if f.result]
        rows.append({"run_id": r["run_id"], "model": r["model"], "task_id": i, "outcome": outcome(r),
                     "place": place(t, got), "only_held_C": only_held(t, got)})
        if rows[-1]["place"] == PLACES[1]:
            for j, o in use.items():
                if j != i and o["d_count"] == t["d_count"] and set(t["required"]) == set(o["required"]):
                    chance.append({"run_id": r["run_id"], "other_task": j, "place": place(o, got)})
        if (i, r["model"]) == CASE and r["k_index"] in "12":
            case.append({"k_index": r["k_index"], "model": r["model"], "Dq": r["dq"], "B": r["b"], "C": r["c"],
                         "correct": r["correct"]})
            if not listed:
                x = next(x for x in got if x["spin_state"] == "high")
                head = {p: x[f"fitted_{p}"] for p in ("Dq", "B", "C")}
                listed = [{"line": 0, **head, "misfit_cm1": x["rmse_cm1"], "right": within(t, head)}]
                for m in x["minima"]:
                    v = {p: m[p] for p in ("Dq", "B", "C")}
                    if abs(v["Dq"] - head["Dq"]) > 0.5 or abs(v["C"] - head["C"]) > 0.5:
                        listed.append({"line": len(listed), **v, "misfit_cm1": m["objective_cm1"],
                                       "right": within(t, v)})
    counts = [{"place": k, "n_runs": len(s), "n_right": sum(x["outcome"] == "right" for x in s),
               "n_wrong": sum(x["outcome"] != "right" for x in s),
               "n_wrong_only_held_C": sum(x["outcome"] != "right" and x["only_held_C"] for x in s)} for k in PLACES
              for s in [[x for x in rows if x["place"] == k]]]
    counts.append({"place": "all", **{k: sum(c[k] for c in counts) for k in counts[0] if k != "place"}})
    by_chance = [{"n_pairs": len(chance), "n_found": sum(x["place"] != PLACES[2] for x in chance)}]
    tables = {"runs.csv": rows, "counts.csv": counts, "by_model.csv": by_model(rows, list(theme.MODELS)),
              "by_chance.csv": by_chance, "reply.csv": listed, "case.csv": case}
    return Result(
        name="small_print", question="When a run with the server was wrong, had the server found the solution?",
        tables={k: (list(x[0]), x) for k, x in tables.items()}, figure=figure,
        draws=["reply.csv", "case.csv", "by_model.csv"],
        notes=["The server itself calls such fits undetermined."],
    )


def figure(folder: pathlib.Path, tables: dict[str, list[dict]]) -> list[str]:
    from matplotlib.patches import Patch

    from tsbench_explore import theme

    label, note, panel = theme.TEXT["label"], theme.TEXT["note"], theme.TEXT["panel"]
    good, rule = theme.text_color(theme.OUTCOMES["right"]), theme.COLOR["rule"]
    fig, axs = theme.figure("double", 92, 2, 2, width_ratios=[1.15, 1], height_ratios=[0.3, 1])
    for a in axs[:, 0]:
        a.remove()
    ax, (bx, cx) = fig.add_subplot(axs[0, 1].get_gridspec()[:, 0]), axs[:, 1]
    for r in tables["reply.csv"]:
        y = -r["line"] - (0.8 if r["line"] else 0)
        color = good if r["right"] else theme.COLOR["ink"] if r["line"] == 0 else rule
        ax.plot([1, r["misfit_cm1"]], [y] * 2, color=color, lw=theme.LINE["thin"])
        ax.plot(r["misfit_cm1"], y, "o", ms=6 if r["right"] or r["line"] == 0 else 3.5, color=color)
        ax.text(0.8, y, f"{r['Dq']:.0f}   {r['B']:.0f}   {r['C']:.0f}", ha="right", va="center",
                fontsize=label if r["right"] or r["line"] == 0 else note,
                color=color if r["right"] or r["line"] == 0 else theme.COLOR["muted"])
    ax.text(0.8, 1.0, "$Dq$    $B$    $C$", ha="right", va="center", fontsize=label)
    ax.text(2e4, 0, "headline", va="center", fontsize=label)
    hit = next(r for r in tables["reply.csv"] if r["right"])
    ax.text(hit["misfit_cm1"] * 1.7, -hit["line"] - 0.8, "correct values", va="center", fontsize=label, color=good)
    ax.set_xscale("log")
    ax.set(xlim=(1, 1.5e4), ylim=(-len(tables["reply.csv"]) - 0.6, 1.8), yticks=[],
           xlabel="Misfit of the solution (cm$^{-1}$, log scale)")
    ax.spines["left"].set_visible(False)
    ax.set_title("1  One reply of the server, line by line", fontsize=panel, loc="left")
    case = tables["case.csv"]
    who = theme.MODELS[case[0]["model"]]["label"]
    for y, r in zip((1.0, 0.0), case, strict=True):
        ok = str(r["correct"]) == "True"
        text = (f"$Dq$ {float(r['Dq']):.0f}, $B$ {float(r['B']):.0f}, $C$ {float(r['C']):.0f}: correct" if r["Dq"]
                else "“undetermined”: wrong")
        bx.plot(0.25, y, "o", ms=6, color=theme.OUTCOMES["right" if ok else "judgment"]["color"],
                mec=theme.COLOR["muted"], mew=theme.LINE["thin"])
        bx.text(0.7, y, text, va="center", fontsize=label)
    bx.set(xlim=(0, 10), ylim=(-0.6, 1.6))
    bx.axis("off")
    bx.set_title(f"2  {who} got this reply in {len(case)} runs", fontsize=panel, loc="left")
    _places_per_model(cx, tables["by_model.csv"])
    fig.legend([Patch(**theme.area(theme.OUTCOMES["right"])),
                Patch(facecolor=theme.COLOR["region"], edgecolor=theme.COLOR["muted"], lw=theme.LINE["thin"]),
                Patch(**theme.area(theme.OUTCOMES["judgment"]))],
               ["correct", "incorrect", "judgment error"], loc="outside lower center", ncols=3, frameon=False,
               fontsize=note)
    card = theme.Card(
        "When a run with the server was wrong, had the server found the solution?",
        "one reply as a list of solutions, two answers to it, and per model the runs by the place of the right values",
        (
            ("Sankey", "hides the reply"),
            ("histogram of ranks", "loses the headline"),
        ),
    )
    return theme.finish(fig, folder, "small_print", card)


def _places_per_model(cx, per_model: list[dict]) -> None:
    """Panel 3: one row per model, one bar per place, the blue part the share of runs right, labelled k of n.

    Args:
        cx: the axes of the panel.
        per_model (list[dict]): rows of `by_model.csv`.
    """
    from tsbench_explore import theme

    note = theme.TEXT["note"]
    cells = {(r["model"], r["place"]): r for r in per_model}
    head = {"headline": "in a\nheadline", "small print": "only\nbelow it", "nowhere": "in no\nreply",
            "no fit": "no fit\nreturned"}
    wide, gap = 1.9, 2.8
    for j, k in enumerate(PLACES):
        x = j * (wide + gap)
        cx.text(x, -0.55, head[k], va="bottom", fontsize=note, linespacing=1.2)
        for i, m in enumerate(theme.MODELS):
            r = cells[m, k]
            if not r["n_runs"]:
                cx.text(x + wide / 2, i, "–", ha="center", va="center", fontsize=note)
                continue
            share = r["n_right"] / r["n_runs"]
            cx.barh(i, wide * share, 0.66, left=x, **theme.area(theme.OUTCOMES["right"]) | {"label": "_"})
            cx.barh(i, wide * (1 - share), 0.66, left=x + wide * share, color=theme.COLOR["region"],
                    edgecolor=theme.COLOR["muted"], lw=theme.LINE["thin"])
            cx.text(x + wide + 0.15, i, f"{r['n_right']} of {r['n_runs']}", va="center", fontsize=note)
    cx.set_yticks(range(len(theme.MODELS)), [t["label"] for t in theme.MODELS.values()])
    cx.set_xticks([])
    cx.tick_params(axis="both", which="both", length=0)
    cx.spines[:].set_visible(False)
    cx.grid(False)
    cx.set(xlim=(-0.1, len(PLACES) * (wide + gap) - 0.6), ylim=(len(theme.MODELS) - 0.5, -1.9))
    cx.set_title("3  Where the correct values stood", fontsize=theme.TEXT["panel"], loc="left")
