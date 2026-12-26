"""Where the textbook rule "Dq is a tenth of the lowest band" fails, and which models use it all the same.

Data: the answered Dq of every run (scores.csv), the bands and the level of each (reference record), on the tasks whose
ground term is a T1 term with a second T1 term of the same spin above it (octahedral d2 and high-spin d7, tetrahedral
d8). Simulation: lowest spin-allowed transition over 10Dq along Dq/B, for d7.

The rule holds for octahedral d3 and d8, where the ground term A2 has no partner. A T1 ground term lies only 6 Dq below
the barycenter in a weak field, so the lowest band is 8Dq there. The interaction of the two T1 levels (in d7 those of 4F
and 4P) makes the band larger; in a strong field it approaches 10Dq. An answer follows the rule when its Dq is within 1
% of a tenth of the lowest band. That a run lands there does not prove that it reasoned so.

Falsifier: answers without tools lie at the rule no more often than the answers with the server.
"""
from __future__ import annotations

import pathlib

from tsbench_explore.data import CONDITIONS, Study2
from tsbench_explore.levels import levels
from tsbench_explore.record import Result

__all__ = ["on_rule", "run"]

GROUNDS = {(2, "Oh"): "3_T_1", (7, "Oh"): "4_T_1", (8, "Td"): "3_T_1"}
NEAR = 0.01


def on_rule(dq: float, band: float) -> bool:
    return abs(abs(dq) - band / 10) <= NEAR * band / 10


def run(study: Study2) -> Result:
    from tsbench_explore import theme

    refs = study.references()
    tasks, answers = [], []
    for i, t in sorted(study.tasks().items()):
        ref, fit = t["reference"] or {}, refs[i].get("global") or {}
        ground = GROUNDS.get((t["d_count"], t["geometry"]))
        if not ground or t["answer_schema"] != "fit_v3" or not (ref.get("Dq") and ref.get("B")):
            continue
        if fit["ground"] != ground:
            continue                                                                  # low-spin d7
        band = min(b for b, x in zip(refs[i]["fitted_bands_cm1"], fit["levels"], strict=True) if x[0] == ground[0])
        tasks.append({"task_id": i, "d": t["d_count"], "geometry": t["geometry"], "lowest_band_cm1": band,
                      "ref_Dq": ref["Dq"], "ref_B": ref["B"], "dq_over_b": ref["Dq"] / ref["B"],
                      "rule_over_ref": band / 10 / ref["Dq"], "rule_within_tolerance":
                      abs(band / 10 / ref["Dq"] - 1) <= t["tolerance"]["Dq"]})
    by = {t["task_id"]: t for t in tasks}
    for r in study.rows:
        if r["task_id"] in by and r["dq"]:
            t, dq = by[r["task_id"]], abs(float(r["dq"]))
            answers.append({"task_id": r["task_id"], "model": r["model"], "condition": r["condition"],
                            "k_index": r["k_index"], "dq_over_ref": dq / t["ref_Dq"],
                            "undetermined_class": r["class"] == "K5_undetermined",
                            "on_rule": on_rule(dq, t["lowest_band_cm1"]), "right_Dq": r["verdict_dq"] == "within"})
    counts = [{"model": m, "condition": c, "n_answers": len(s), "n_on_rule": sum(a["on_rule"] for a in s),
               "n_right_Dq": sum(a["right_Dq"] for a in s)}
              for m in (*theme.MODELS, "all") for c in CONDITIONS
              for s in [[a for a in answers if a["condition"] == c and m in (a["model"], "all")]]]
    curve = []
    for k in range(121):
        x = 0.02 + 0.03 * k
        ground, found = levels(7, 1000 * x, 1000.0, 4500.0)
        if ground == "4_T_1":
            curve.append({"dq_over_b": x, "band_over_10dq": dict((n, e) for e, n in found)["4_T_2#0"] / (1e4 * x)})
    tables = {"tasks.csv": tasks, "answers.csv": answers, "counts.csv": counts, "curve.csv": curve}
    return Result(
        name="lowest_band",
        question="Do the models use the rule Dq = lowest band / 10 where it does not hold?",
        tables={k: (list(v[0]), v) for k, v in tables.items()},
        figure=figure, draws=["tasks.csv", "answers.csv", "counts.csv", "curve.csv"],
        notes=["Landing on the value of the rule is an observation; the reasoning behind it is not shown."],
        simulation={"function": "tanabesugano.mcp._compute.compute_point",
                    "input": "d7, B = 1000 cm-1, C/B = 4.5, Dq/B 0.02 to 3.62, high-spin side", "output": "curve.csv"},
    )


def figure(folder: pathlib.Path, tables: dict[str, list[dict]]) -> list[str]:
    from tsbench_explore import theme

    ink, muted, rule, grid, region = (theme.COLOR[k] for k in ("ink", "muted", "rule", "grid", "region"))
    label, note, thin = theme.TEXT["label"], theme.TEXT["note"], theme.LINE["thin"]
    fig, (ax, bx) = theme.figure("double", 78, 1, 2, sharey=True, width_ratios=[1, 2.6])
    low, high = (f(t["rule_over_ref"] for t in tables["tasks.csv"]) for f in (min, max))
    for a in (ax, bx):
        a.axhspan(low, high, color=region, lw=0, zorder=0)
        a.axhline(1, color=ink, lw=thin, zorder=1)
    ax.plot([r["dq_over_b"] for r in tables["curve.csv"]], [r["band_over_10dq"] for r in tables["curve.csv"]],
            color=ink, lw=theme.LINE["data"])
    ax.plot([t["dq_over_b"] for t in tables["tasks.csv"]], [t["rule_over_ref"] for t in tables["tasks.csv"]], "o",
            ms=3.5, mfc=theme.COLOR["paper"], mec=ink, mew=0.8)
    ax.text(3.75, 1.012, "octahedral d$^3$, d$^8$: lowest band = 10$Dq$", fontsize=note, va="bottom", ha="right")
    ax.text(1.5, 0.80, "d$^2$, d$^7$, tetrahedral d$^8$", fontsize=note, va="top")
    ax.set(xlim=(0, 3.8), ylim=(0.42, 1.45), xlabel="$Dq/B$")
    ax.set_ylabel("Lowest band divided by 10$Dq$  (left)\nAnswered $Dq$ / correct $Dq$  (right)")
    color = {True: theme.text_color(theme.OUTCOMES["right"]), False: theme.text_color(theme.OUTCOMES["calculation"])}
    get = {(r["model"], r["condition"]): r for r in tables["counts.csv"]}
    ticks = []
    for k, c in enumerate(CONDITIONS):
        for j, m in enumerate(theme.MODELS):
            x = 8 * k + j
            mine = sorted((a for a in tables["answers.csv"] if (a["model"], a["condition"]) == (m, c)),
                          key=lambda a: (a["task_id"], a["k_index"]))
            for n, a in enumerate(mine):
                y, at = a["dq_over_ref"], x - 0.36 + 0.72 * n / max(len(mine) - 1, 1)
                shown = min(max(y, 0.56), 1.44)
                bx.plot(at, shown, "o" if y == shown else "^" if y > shown else "v", ms=1.8, mew=0,
                        color=color[a["right_Dq"]], zorder=3)
            r = get[m, c]
            bx.text(x, 0.435, f"{r['n_on_rule']}\n/{r['n_answers']}", ha="center", va="bottom", fontsize=note,
                    linespacing=1.0, color=ink if r["n_on_rule"] else muted)
            ticks.append((x, theme.MODELS[m]["label"]))
        r = get["all", c]
        bx.text(8 * k + 2.5, 1.47, {"A": "No tools", "B": "Shell", "C": "MCP server"}[c], ha="center", va="bottom",
                fontsize=theme.TEXT["panel"])
        bx.text(8 * k + 2.5, 1.415, f"{r['n_on_rule']} of {r['n_answers']} answers on the rule", ha="center", va="top",
                fontsize=note, bbox={"facecolor": theme.COLOR["paper"], "edgecolor": "none", "pad": 1}, zorder=4)
        if k:
            bx.axvline(8 * k - 1.5, color=grid, lw=thin)
    bx.text(-0.9, high + 0.008, "$Dq$ = lowest band / 10", fontsize=note, va="bottom", color=rule)
    bx.set(xlim=(-1.0, 22))
    bx.set_xticks(*zip(*ticks, strict=True), rotation=90)
    bx.tick_params(axis="x", which="both", length=0)
    bx.tick_params(axis="y", which="both", left=False)
    bx.spines["left"].set_visible(False)
    handles = [bx.plot([], [], "o", ms=3, mew=0, color=color[v])[0] for v in (True, False)]
    fig.legend(handles, ["$Dq$ within tolerance", "$Dq$ wrong"], loc="outside lower center", ncols=2, frameon=False,
               fontsize=label)
    card = theme.Card(
        "Do the models use the rule Dq = lowest band / 10 where it does not hold?",
        "the curve that breaks the rule beside all answers, on one shared axis",
        (
            ("bars of the share on the rule", "do not show why the rule fails"),
            ("Tanabe-Sugano diagram", "E/B hides the ratio to 10Dq"),
        ),
    )
    files = theme.save(fig, folder / "lowest_band", card)
    __import__("matplotlib.pyplot").pyplot.close(fig)
    return files
