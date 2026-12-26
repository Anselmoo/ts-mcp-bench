#!/usr/bin/env python3
"""Write the tables of the Supporting Information as one Word document (landscape), through pandoc.

    uv run --locked python results/study-2/analysis/si_tables.py OUT.docx [--results DIR] [--texts FILE.toml]

Reads the tables of the analyses `confirmatory`, `other_rules`, `tool_circle`, `script_style` and `tolerances` under
--results, by default the delivered ones, and `links-tested.csv` beside this file. Writes OUT.docx and, beside it,
OUT.md, in which ~x~ is a subscript (write \\~ for a tilde in the texts). No number is typed here: every cell comes from
a csv file and is only rounded.

The repository holds no title, caption or statement. Each table has a key (`TABLES`), and without --texts the key is its
heading. The texts and the order of the document stand in a TOML file outside the repository:

    [tables.<key>]            order, title and caption; `{compiled}` in a caption is filled from the tables
    [statements]              never: what stands where a statement fails under no rule
    [[statements.rows]]       key (as in summary.csv), text, rules, and fails where it does; `{name}` takes a number of
                              `statement_numbers`
    [links]                   number of a link -> its title

`python -m tsbench_explore.bom` writes the bill of every table. It builds each one through `TABLES` and notes which
files and columns are read.
"""
from __future__ import annotations

import argparse
import csv
import pathlib
import re
import subprocess
import tempfile
import tomllib
import zipfile
from collections.abc import Callable
from decimal import ROUND_HALF_UP, Decimal

HERE = pathlib.Path(__file__).resolve().parent
Read = Callable[[str], list[dict[str, str]]]  # name of a source -> its rows
LINKS_TESTED = "links-tested.csv"
MODELS = {"claude-opus-5-5": "Opus 5.5", "claude-sonnet-5-5": "Sonnet 5.5", "claude-haiku-5-5": "Haiku 5.5",
          "deepseek-v4.1-flash-1017": "DeepSeek V4.1 Flash", "gemma-4-31b-it": "Gemma 4 31B",
          "qwen3.6-35b-a3b": "Qwen3.6 35B", "all three": "all three"}
FAMILIES = {"claude": "Claude", "open": "open-weight"}
CONDITIONS = {"A": "no tools", "B": "shell", "C": "server"}
STOPS = {"quota_exhausted": "quota of the gateway used up", "api_errors": "three API errors in a row",
         "none, end of the plan reached": "end of the plan reached"}
NONE = "–"
SUPERSCRIPT = str.maketrans("0123456789", "⁰¹²³⁴⁵⁶⁷⁸⁹")
SUBSCRIPT = str.maketrans("0123456789", "₀₁₂₃₄₅₆₇₈₉")
LABELS = {"allowed": "a", "forbidden": "f", "lowest_allowed": "la", "lowest_forbidden": "lf", "any": "x"}


def source(results: pathlib.Path, name: str) -> pathlib.Path:
    """The file of a source such as `confirmatory/tests.csv`; the list of links stands beside this script."""
    return HERE / name if name == LINKS_TESTED else results / name


def read(path: pathlib.Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def number(cell: str, digits: int = 1, signed: bool = False) -> str:
    """The cell rounded half up, as `record.render` rounds the numbers of the text; a dash for an empty cell.

    Works on the decimal string, writes a true minus sign and never "-0.0".
    """
    if not cell:
        return NONE
    value = Decimal(cell).quantize(Decimal(1).scaleb(-digits), rounding=ROUND_HALF_UP)
    sign = "" if not value else "−" if value < 0 else "+" if signed else ""
    return f"{sign}{abs(value)}"


def p_value(cell: str) -> str:
    if not cell:
        return NONE
    p = float(cell)
    return "< 0.0001" if p < 0.0001 else number(cell, 4 if p < 0.001 else 3)


def interval(row: dict[str, str], low: str, high: str, digits: int = 1) -> str:
    return f"{number(row[low], digits)} to {number(row[high], digits)}" if row[low] else NONE


def level(label: str, gerade: bool = False) -> str:
    """The label of a band: 4_T_1#1 as ⁴T₁(2), a rule such as lowest_forbidden as its short form in `LABELS`.

    Args:
        label (str): the label as the task set holds it.
        gerade (bool): the complex is octahedral, so the term carries the index g: ⁴T~1g~(2). Unicode has no
            subscript g, so the whole index is then a subscript of pandoc.

    Returns:
        str: the label in pandoc's Markdown.
    """
    if label in LABELS:
        return LABELS[label]
    spin, symbol, rest = (label.split("_", 2) + [""])[:3] if label.count("_") > 1 else (*label.split("_"), "")
    if rest:
        index, _, n = rest.partition("#")
    else:
        symbol, _, n = symbol.partition("#")
        index = ""
    nth = f"({int(n) + 1})" if int(n) else ""
    place = f"~{index}g~" if gerade else index.translate(SUBSCRIPT)
    return f"{spin.translate(SUPERSCRIPT)}{symbol}{place}{nth}"


def table(columns: dict[str, int], rows: list[list[str]]) -> str:
    """A pandoc pipe table; the numbers in `columns` are the relative widths, negative for a right-aligned column."""
    rule = "|" + "|".join("-" * (abs(w) - 1) + (":" if w < 0 else "-") for w in columns.values()) + "|"
    lines = ["| " + " | ".join(columns) + " |", rule]
    for r in rows:
        if len(r) != len(columns):
            raise ValueError(f"{len(r)} cells for {len(columns)} columns: {r}")
        lines.append("| " + " | ".join(c.replace("|", "/") for c in r) + " |")
    return "\n".join(lines)


def tests(rows: list[dict[str, str]]) -> str:
    return table({"Family": 10, "Analysis": 22, "Test": 6, "Comparison": 22, "Tasks": 30, "n": -5,
                  "Difference (pp)": -12, "95 % interval (pp)": -16, "p": -10, "p (Holm)": -10, "Result": 14},
                 [[FAMILIES[r["family"]], r["analysis"], r["test"], r["comparison"], r["tasks"], r["n_tasks"],
                   number(r["difference_pp"], signed=True), interval(r, "ci_low_pp", "ci_high_pp"), p_value(r["p"]),
                   p_value(r["p_holm"]), r["status"] or NONE] for r in rows])


def secondary(rows: list[dict[str, str]]) -> str:
    return table({"Family": 10, "Model": 18, "Comparison": 24, "Tasks": 34, "n": -5, "Difference (pp)": -14,
                  "95 % interval (pp)": -18, "p": -10},
                 [[FAMILIES[r["family"]], MODELS[r["model"]], r["comparison"], r["tasks"], r["n_tasks"],
                   number(r["difference_pp"], signed=True), interval(r, "ci_low_pp", "ci_high_pp"), p_value(r["p"])]
                  for r in rows])


def origin(rows: list[dict[str, str]]) -> str:
    return table({"Family": 12, "Test": 8, "Comparison": 26, "Tasks": 16, "n": -6, "Difference (pp)": -16,
                  "95 % interval (pp)": -20},
                 [[FAMILIES[r["family"]], r["test"], r["comparison"], r["tasks"], r["n_tasks"],
                   number(r["difference_pp"], signed=True), interval(r, "ci_low_pp", "ci_high_pp")] for r in rows])


def model_check(rows: list[dict[str, str]]) -> str:
    return table({"Family": 12, "Test": 8, "Comparison": 26, "Tasks": -7, "Runs": -7, "Converged": 11,
                  "Odds ratio": -12, "95 % interval": -16, "p": -10, "Why no estimate": 26},
                 [[FAMILIES[r["family"]], r["test"], r["comparison"], r["n_tasks"], r["n_runs"],
                   "yes" if r["converged"] == "True" else "no", number(r["odds_ratio"], 0),
                   interval(r, "or_ci_low", "or_ci_high", 0), p_value(r["p"]), r["why_no_estimate"] or NONE]
                  for r in rows])


def rates(rows: list[dict[str, str]]) -> str:
    return table({"Group": 30, "Model": 18, "Condition": 10, "Runs": -6, "Right": -7, "Right (%)": -9,
                  "Confident errors": -10, "(%)": -7, "Judged for abstention": -11, "False abstentions": -11,
                  "(% of judged)": -9, "Timeouts": -9},
                 [[r["group"], MODELS[r["model"]], CONDITIONS[r["condition"]], r["n_evaluable"], r["n_right"],
                   number(r["accuracy_percent"]), r["n_confident_error"], number(r["confident_error_percent"]),
                   r["n_judged"], r["n_false_abstention"], number(r["false_abstention_percent"]), r["n_timeout"]]
                  for r in rows])


def run_counts(rows: list[dict[str, str]]) -> str:
    return table({"Family": 12, "Model": 22, "Condition": 12, "Runs": -8, "Not evaluable": -12, "Evaluable": -10,
                  "Timeouts": -10, "Timeouts (% of evaluable)": -16},
                 [[FAMILIES[r["family"]], MODELS[r["model"]], CONDITIONS[r["condition"]], r["n_runs"],
                   r["n_not_evaluable"], r["n_evaluable"], r["n_timeout"], number(r["timeout_percent"])]
                  for r in rows])


def _reference(r: dict[str, str], p: str) -> str:
    """Reference with tolerance or interval in whole cm-1; one value per member for a series."""
    if p in r["undetermined"].split():
        return "undetermined"
    if not r[p]:
        return NONE
    if ":" in r[p]:
        value = "; ".join(number(v.split(": ")[1], 0) for v in r[p].split("; "))
    else:
        value = number(r[p], 0)
    if r[f"{p}_low"]:
        return f"{value} [{interval(r, f'{p}_low', f'{p}_high', 0)}]"
    return f"{value} ± {float(r[f'{p}_tolerance_percent']):.2g} %"


def _bands(r: dict[str, str]) -> str:
    text = re.sub(r"\(([^()]+)\)", lambda m: level(m[1], gerade=r["geometry"] == "Oh"), r["bands_cm-1"])
    if r["band_uncertainty_cm-1"]:
        sigma = r["band_uncertainty_cm-1"].split("; ")
        parts = [b.split(" ", 1) for b in text.split("; ")]
        text = "; ".join(f"{v} ± {s} {x}" for (v, x), s in zip(parts, sigma, strict=True))
    return re.sub(r"\w+: ", "", text).replace(" | ", " / ")


def tasks(rows: list[dict[str, str]]) -> str:
    out = []
    for r in rows:
        ion = f"d{r['d_count'].translate(SUPERSCRIPT)} {r['geometry']} {r['spin_state']}" if r["d_count"] else NONE
        asked = "out of scope" if r["out_of_scope"] == "True" else r["required"].replace(" ", ", ")
        given = f"; C/B = {r['C_over_B_given']} given" if r["C_over_B_given"] else ""
        source = r["literature_source"] + (" ᵃ" if r["compilation_source"] else "")
        out.append([re.sub(r"S2-C-(K\d)_\w+-", r"\1-", r["task_id"]), r["class"][:2], ion.strip(),
                    r["system"] or NONE, _bands(r), asked + given, *(_reference(r, p) for p in ("Dq", "B", "C")),
                    r["origin"], r["bands_from"], source])
    return table({"Task": 7, "Class": 6, "Ion": 9, "System": 16, "Bands (cm⁻¹)": 34, "Asked": 13, "Dq (cm⁻¹)": 15,
                  "B (cm⁻¹)": 15, "C (cm⁻¹)": 14, "Origin": 8, "Bands from": 11, "Source": 32}, out)


def conduct(rows: list[dict[str, str]]) -> str:
    return table({"Family": 11, "Model id, sent and reported": 26, "Effort asked / sent": 12, "Planned": -9,
                  "Present": -9, "Evaluable": -10, "Timeouts": -9, "Reruns: API error": -10,
                  "Reruns: rate limit": -10, "Invocations of the family": -12, "Why not evaluable": 36},
                 [[FAMILIES[r["family"]],
                   r["model"] if r["model"] == r["model_id_reported"] else f"{r['model']} / {r['model_id_reported']}",
                   f"{r['effort_requested']} / {r['effort_sent']}", r["n_planned"], r["n_present"], r["n_evaluable"],
                   r["n_timeout"], r["n_rerun_api_error"], r["n_rerun_rate_limited"], r["n_invocations_of_family"],
                   r["why_not_evaluable"] or NONE] for r in rows])


def versions(rows: list[dict[str, str]]) -> str:
    """One row per version; the models of a family share it, or the table is refused."""
    names = {"claude_cli": "claude CLI", "tanabesugano": "tanabesugano (server)", "python": "Python of the harness",
             "shell_python": "Python in the shell", "shell_numpy": "numpy in the shell",
             "shell_scipy": "scipy in the shell", "shell_sympy": "sympy in the shell",
             "shell_matplotlib": "matplotlib in the shell", "code_commit": "commit of the benchmark code",
             "n_pin_drift": "differences from the pinned versions"}
    out = []
    for key, name in names.items():
        found = {f: {r[key] for r in rows if r["family"] == f} for f in FAMILIES}
        if any(len(v) != 1 for v in found.values()):
            raise ValueError(f"{key}: several values in one family")
        out.append([name, *(v.pop() for v in found.values())])
    return table({"Item": 36, "Claude family": 44, "Open-weight family": 44}, out)


def invocations(rows: list[dict[str, str]]) -> str:
    def time(cell: str) -> str:
        return cell[:16].replace("T", " ")

    return table({"Family": 12, "No.": -5, "Start (UTC)": 20, "End (UTC)": 18, "Runs executed": -10,
                  "Rate limited": -10, "Runs left": -10, "Why it ended": 34},
                 [[FAMILIES[r["family"]], r["invocation"],
                   time(r["start_utc"]) + (" ᵇ" if r["start_inferred_from_file_name"] == "True" else ""),
                   time(r["end_utc"]), r["n_executed"], r["n_rate_limited"], r["n_left"],
                   STOPS.get(r["stop_reason"], r["stop_reason"]) + (f" ({r['stop_scope']})" if r["stop_scope"] else "")]
                  for r in rows])


def deviations(rows: list[dict[str, str]]) -> str:
    return table({"Item": 16, "Section": 8, "Protocol": 26, "What happened": 32, "Reason": 24, "Date decided": 16,
                  "Shown by": 18, "Inferred by us": 20},
                 [[r["item"], r["protocol_section"], r["protocol"], r["what_happened"], r["reason"],
                   r["date_decided"], r["source"], r["inferred"] or NONE] for r in rows])


def links(rows: list[dict[str, str]], titles: dict[str, str]) -> str:
    """One row per question with every relation tested for it; without `titles` a question is its number.

    Raises:
        ValueError: `titles` leaves out a question.
    """
    found: dict[str, list[str]] = {}
    for r in rows:
        found.setdefault(r["link"], []).append(r["relation"])
    if titles and set(titles) != set(found):
        raise ValueError(f"{LINKS_TESTED} and the texts disagree on {sorted(set(titles) ^ set(found))}")
    return table({"Question": 22, "Tested": 8, "Relations": 70},
                 [[titles.get(k, k), str(len(found[k])), "; ".join(found[k])] for k in titles or found])


def statement_numbers(read: Read) -> dict[str, dict[str, str]]:
    """Numbers that explain where a statement fails: its key in summary.csv -> name -> value."""
    sonnet = next(r for r in read("other_rules/figure_2.csv") if r["statement"] == "claude: server beats the shell"
                  and r["rule"] == "form: wrong; left out: claude-sonnet-5-5")
    moved = next(r for r in read("other_rules/figure_3.csv")
                 if r["rule"] == "diagram C/B: 4.5; task C/B: its own")
    first = {r["task_id"]: r["n_first"] for r in read("other_rules/first.csv")}
    return {
        "AgCl:Co2+ is the typical spectrum": {"first_K2_05": first["S2-C-K2_literature-05"],
                                              "first_K2_04": first["S2-C-K2_literature-04"]},
        "claude: server beats the shell": {
            "without_sonnet_pp": number(str(100 * float(sonnet["mean_diff"])), signed=True)},
        "tasks stay on their side of the crossover": {
            "n_moved": moved["n_tasks_moved"], "moved": ", ".join(m[5:7] + m[-3:] for m in moved["moved"].split())}}


def _statement_rows(summary: dict[str, dict[str, str]], texts: dict) -> list[dict[str, str]]:
    """The statements in the order of the document: `key`, `text`, `rules` and `fails`.

    Raises:
        ValueError: The texts and summary.csv name different statements.
    """
    if not texts:
        return [{"key": k, "text": k} for k in summary]
    rows = texts["statements"]["rows"]
    if {r["key"] for r in rows} != set(summary):
        raise ValueError("the statements of the texts are not those of summary.csv")
    return rows


def statements(read: Read, texts: dict) -> str:
    """The cross-check of the statements of the main figures under other rules.

    Raises:
        ValueError: A text says that a statement fails under none and it does, or the other way round.
    """
    summary, numbers = {r["statement"]: r for r in read("other_rules/summary.csv")}, statement_numbers(read)
    rows = []
    for s in _statement_rows(summary, texts):
        r, mine = summary[s["key"]], numbers.get(s["key"], {})
        held = [f"{r['n_hold']} of {r['n_rules']}", "yes" if r["holds_by_default"] == "True" else "no"]
        if not texts:
            rows.append([r["figure"], s["text"], *held, "; ".join(f"{k} = {v}" for k, v in mine.items()) or NONE])
            continue
        if ("fails" not in s) != (r["n_hold"] == r["n_rules"]):
            raise ValueError(f"{s['key']}: holds under {r['n_hold']} of {r['n_rules']} rules")
        rows.append([r["figure"], s["text"], s["rules"], *held,
                     s["fails"].format_map(mine) if "fails" in s else texts["statements"]["never"]])
    head = {"Fig.": 5, "Statement": 32, "Rules varied": 50, "Holds under": 10,
            "Holds with the rule of the figure": 12, "Where it fails": 40}
    if not texts:
        head = {"Fig.": 5, "Statement": 50, "Holds under": 10, "Holds with the rule of the figure": 12, "Numbers": 50}
    return table(head, rows)


def choices(read: Read, texts: dict) -> str:
    """For each statement that some rule breaks, the choices whose options differ, with the rules that hold."""
    summary, rows = {r["statement"]: r for r in read("other_rules/summary.csv")}, []
    options = read("other_rules/choices.csv")
    for s in _statement_rows(summary, texts):
        r = summary[s["key"]]
        mine = [c for c in options if c["statement"] == s["key"] and r["n_hold"] != r["n_rules"]]
        for choice in dict.fromkeys(c["choice"] for c in mine):
            these = [c for c in mine if c["choice"] == choice]
            if len({c["n_hold"] for c in these}) > 1 or len(these) == 1:
                rows.append([r["figure"], s["text"], choice,
                             "; ".join(f"{c['option']}: {c['n_hold']} / {c['n_rules']}" for c in these)])
    return table({"Fig.": 5, "Statement": 44, "Choice": 16, "Option: holds / rules": 70}, rows)


def tools(read: Read) -> str:
    """Every tool of the server with the runs that called it per model; the head gives the runs of a model."""
    cells = {(r["tool"], r["model"]): r for r in read("tool_circle/server_tools_by_model.csv")}
    size = {m: {r["n_model"] for (_t, k), r in cells.items() if k == m} for m in {k for _t, k in cells}}
    models = [m for m in MODELS if m in size]
    if any(len(n) != 1 for n in size.values()):
        raise ValueError("a model has several numbers of runs")
    head = {"Tool": 27, "What it returns": 62, **{f"{MODELS[m]} (of {min(size[m])})": -10 for m in models}, "Calls": -7}
    return table(head, [[r["tool"], r["description"], *(cells[r["tool"], m]["n_runs"] for m in models), r["n_calls"]]
                        for r in read("tool_circle/server_tools.csv")])


ANGULAR = {"sympy": "SymPy's Wigner or Gaunt", "own": "own 3j function, without SymPy",
           "integrals": "orbitals integrated", "none": "none recognized"}


def program_statistics(read: Read) -> str:
    """How the models program: one row per quantity with its base, one column per model.

    Raises:
        ValueError: The models have different numbers of runs, so that one base does not fit a row.
    """
    def by(name: str, **where: str) -> dict[str, dict[str, str]]:
        return {r["model"]: r for r in read(f"script_style/{name}.csv") if all(r[k] == v for k, v in where.items())}

    per, style, same, failed = (by(n) for n in ("by_model", "style", "uniform", "failed_calls"))
    models = [m for m in MODELS if m in per]
    if len(size := {r["n_runs"] for r in per.values()}) != 1:
        raise ValueError(f"different numbers of runs: {size}")
    every, some = f"{size.pop()} runs with the shell", "runs with a program"
    rows = [("Runs with a program", every, lambda m: per[m]["n_with_program"])]
    for library in ("numpy", "scipy", "sympy"):
        own = by("libraries", library=library)
        rows.append((f"Import of {library}", some, lambda m, own=own: own[m]["n_runs"]))
    rows += [(f"Angular coefficients: {name}", f"{some}, each once", lambda m, k=k: per[m][f"n_angular_{k}"])
             for k, name in ANGULAR.items()]
    rows += [
        ("Lines of code, median", some, lambda m: number(per[m]["median_lines"])),
        ("Lines of the longest program, median", some, lambda m: number(per[m]["median_longest"])),
        ("if and elif per 100 lines, median", some, lambda m: number(per[m]["median_if_per_100_lines"])),
        ("Comment lines (% of code and comment lines)", "programs that parse",
         lambda m: f"{style[m]['n_comment_lines']} ({number(str(100 * Decimal(style[m]['comment_share'])))})"),
        ("Same of numpy, scipy, sympy in all repeats", "tasks with three programs",
         lambda m: f"{same[m]['n_same']} of {same[m]['n_tasks']}"),
        ("Failed shell calls", "shell calls", lambda m: f"{failed[m]['n_failed']} of {failed[m]['n_calls']}"),
        ("Runs with an install attempt", every, lambda m: per[m]["n_runs_install"])]
    return table({"Quantity": 44, "Base": 30, **{MODELS[m]: -14 for m in models}},
                 [[name, base, *(cell(m) for m in models)] for name, base, cell in rows])


def tolerances(read: Read) -> str:
    """Two tables: one row per variant with its tests and counts, then one row per model with its shares.

    A cell with slashes holds one number per parameter (limits) or one per condition (counts, shares).

    Raises:
        ValueError: The conditions have different numbers of runs, so that one head does not fit a column.
    """
    tests = {(r["variant"], r["family"]): r for r in read("tolerances/by_family.csv")}
    totals = {(r["variant"], r["condition"]): r for r in read("tolerances/totals.csv")}
    shares = {(r["variant"], r["model"], r["condition"]): r["right_percent"] for r in read("tolerances/by_model.csv")}
    variants = read("tolerances/variants.csv")

    def limits(r: dict[str, str], bands: str) -> str:
        return " / ".join(r[f"{p}_{bands}_percent"] for p in ("Dq", "B", "C"))

    def test(variant: str, family: str, name: str) -> str:
        r = tests[variant, family]
        return (f"{number(r[f'{name}_pp'], signed=True)} ({interval(r, f'{name}_low_pp', f'{name}_high_pp')}); "
                f"{p_value(r[f'{name}_p'])}")

    def runs(variant: str, kind: str) -> str:
        return " / ".join(totals[variant, c][f"n_{kind}"] for c in CONDITIONS)

    size = {r["n_runs"] for r in totals.values()}
    if len(size) != 1:
        raise ValueError(f"the conditions have different numbers of runs: {size}")
    head = {"Limits": 13, "Calculated bands (%)": 12, "Literature bands (%)": 12,
            **{f"{name.upper()}, {FAMILIES[f]} (pp); p": 24 for f in FAMILIES for name in ("h1", "h2")},
            "Calculation errors": 15, "Judgment errors": 15, f"Runs right (of {size.pop()} each)": 16}
    first = table(head, [[r["variant"], limits(r, "calculated"), limits(r, "literature"),
                          *(test(r["variant"], f, name) for f in FAMILIES for name in ("h1", "h2")),
                          *(runs(r["variant"], k) for k in ("calculation", "judgment", "right"))] for r in variants])
    models = [m for m in MODELS if any(k[1] == m for k in shares)]
    second = table({"Right (%), tested tasks": 24, **{r["variant"]: 22 for r in variants}},
                   [[MODELS[m], *(" / ".join(number(shares[r["variant"], m, c]) for c in CONDITIONS)
                                  for r in variants)] for m in models])
    return f"{first}\n\n{second}"


ALL_TASKS = "all 53 tasks"
# key of a table -> how it is built from its sources and the texts (an empty dict without a file)
TABLES: dict[str, Callable[[Read, dict], str]] = {
    "tests": lambda read, _t: tests([r for r in read("confirmatory/tests.csv")
                                     if not r["analysis"].startswith("secondary")]),
    "secondary": lambda read, _t: secondary([r for r in read("confirmatory/tests.csv")
                                             if r["analysis"] == "secondary"]),
    "origin": lambda read, _t: origin(read("confirmatory/origin.csv")),
    "model_check": lambda read, _t: model_check(read("confirmatory/model_check.csv")),
    "rates": lambda read, _t: rates([r for r in read("confirmatory/rates.csv") if r["group"] != ALL_TASKS]),
    "run_counts": lambda read, _t: run_counts([r for r in read("confirmatory/rates.csv") if r["group"] == ALL_TASKS]),
    "tasks": lambda read, _t: tasks(read("confirmatory/tasks.csv")),
    "references": lambda read, _t: references(read("confirmatory/references.csv")),
    "conduct": lambda read, _t: conduct(read("confirmatory/conduct.csv")),
    "versions": lambda read, _t: versions(read("confirmatory/conduct.csv")),
    "invocations": lambda read, _t: invocations(read("confirmatory/invocations.csv")),
    "deviations": lambda read, _t: deviations(read("confirmatory/deviations.csv")),
    "statements": statements,
    "choices": choices,
    "tools": lambda read, _t: tools(read),
    "links": lambda read, texts: links(read(LINKS_TESTED), texts.get("links", {})),
    "program_statistics": lambda read, _t: program_statistics(read),
    "tolerances": lambda read, _t: tolerances(read),
}
# only the tests of H1 to H3 are confirmatory; the tables without an entry are records or other planned output
STATUS = {"tests": "confirmatory", "statements": "exploratory", "choices": "exploratory", "links": "exploratory",
          "tools": "exploratory", "program_statistics": "exploratory",
          "tolerances": "exploratory"}


def document(results: pathlib.Path, texts: dict | None = None) -> str:
    """The Markdown text: a heading and a table per key, with the texts also a caption between them.

    Args:
        results (pathlib.Path): the folder with one subfolder per analysis.
        texts (dict | None): the content of the TOML file; its `order` numbers the tables S1, S2, ...

    Raises:
        ValueError: The texts leave out a table, name another one, or number them with a gap.
    """
    def rows(name: str) -> list[dict[str, str]]:
        return read(source(results, name))

    if not texts:
        return "\n".join(f"## {key}\n\n{build(rows, {})}\n" for key, build in TABLES.items())
    own = texts["tables"]
    order = sorted(own, key=lambda k: own[k]["order"])
    if set(own) != set(TABLES) or [own[k]["order"] for k in order] != list(range(1, len(TABLES) + 1)):
        raise ValueError(f"the texts must name and number these tables: {', '.join(TABLES)}")
    fill = {"compiled": "; ".join(sorted({r["compilation_source"] for r in rows("confirmatory/tasks.csv")} - {""}))}
    return "\n".join(f"## Table S{own[k]['order']}. {own[k]['title']}\n\n{own[k]['caption'].format_map(fill)}\n\n"
                     f"{TABLES[k](rows, texts)}\n" for k in order)


def reference_document(path: pathlib.Path) -> None:
    """pandoc's own reference document, turned to A4 landscape with small table text and lines between the rows."""
    default = path.with_name("default.docx")
    default.write_bytes(subprocess.run(["pandoc", "--print-default-data-file", "reference.docx"], check=True,
                                       capture_output=True).stdout)
    page = ('<w:sectPr><w:pgSz w:w="16838" w:h="11906" w:orient="landscape"/><w:pgMar w:top="850" w:right="850" '
            'w:bottom="850" w:left="850" w:header="400" w:footer="400" w:gutter="0"/></w:sectPr>')
    lines = "".join(f'<w:{side} w:val="single" w:sz="4" w:space="0" w:color="BFBFBF"/>'
                    for side in ("top", "bottom", "insideH"))
    with zipfile.ZipFile(default) as old, zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as new:
        for name in old.namelist():
            data = old.read(name)
            if name == "word/document.xml":
                text, n = re.subn(r"<w:sectPr.*?</w:sectPr>|<w:sectPr\s*/>", page, data.decode(), flags=re.S)
                data = (text if n else text.replace("</w:body>", page + "</w:body>")).encode()
            elif name == "word/styles.xml":
                data = _small_tables(data.decode(), lines).encode()
            new.writestr(name, data)


def _small_tables(styles: str, lines: str) -> str:
    """The style sheet with 7 pt text in `Compact` (pandoc's style for table cells) and row lines in `Table`.

    `Table` also asks Word not to break a row across pages.
    """
    compact = ('<w:style w:type="paragraph" w:customStyle="1" w:styleId="Compact"><w:name w:val="Compact"/>'
               '<w:basedOn w:val="BodyText"/><w:qFormat/><w:pPr>'
               '<w:spacing w:before="20" w:after="20"/></w:pPr>'
               '<w:rPr><w:sz w:val="14"/><w:szCs w:val="14"/></w:rPr></w:style>')
    table_style = ('<w:style w:type="table" w:default="1" w:customStyle="1" w:styleId="Table"><w:name w:val="Table"/>'
                   f'<w:qFormat/><w:tblPr><w:tblInd w:w="0" w:type="dxa"/><w:tblBorders>{lines}</w:tblBorders>'
                   '<w:tblCellMar><w:top w:w="0" w:type="dxa"/><w:left w:w="60" w:type="dxa"/>'
                   '<w:bottom w:w="0" w:type="dxa"/><w:right w:w="60" w:type="dxa"/></w:tblCellMar></w:tblPr>'
                   '<w:trPr><w:cantSplit/></w:trPr>'
                   '<w:tblStylePr w:type="firstRow"><w:rPr><w:b/></w:rPr></w:tblStylePr></w:style>')
    for style_id, xml in (("Compact", compact), ("Table", table_style)):
        styles, n = re.subn(rf'<w:style [^>]*w:styleId="{style_id}".*?</w:style>', lambda _m, x=xml: x, styles,
                            flags=re.S)
        if n != 1:
            raise ValueError(f"pandoc's reference document holds {n} styles {style_id}")
    return styles


def references(rows: list[dict[str, str]]) -> str:
    out = []
    for r in rows:
        place = " ".join(x for x in (r["journal"], r["year"] + ("," if r["volume"] else ""), r["volume"]) if x)
        place += f", {r['pages']}" if r["pages"] else ""
        used = "all compiled spectra" if r["tasks"] == "compilation" else r["tasks"].replace(" ", ", ")
        out.append([r["authors"], r["title"], place, r["doi"] or NONE, used])
    return table({"Authors": 34, "Title": 60, "Published in": 30, "DOI": 30, "Tasks": 18}, out)


def ris(rows: list[dict[str, str]]) -> str:
    """The sources as RIS, to import into EndNote."""
    out = []
    for r in rows:
        article = bool(r["doi"])
        out += ["TY  - JOUR" if article else "TY  - BOOK", *(f"AU  - {a}" for a in r["authors"].split("; ")),
                f"TI  - {r['title']}", f"{'JO' if article else 'PB'}  - {r['journal']}", f"PY  - {r['year']}"]
        first, _, last = r["pages"].partition("-")
        out += [f"{k}  - {v}" for k, v in (("VL", r["volume"]), ("SP", first), ("EP", last), ("DO", r["doi"])) if v]
        out += [f"N1  - Study 2 tasks: {r['tasks']}", "ER  - ", ""]
    return "\n".join(out)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("out", type=pathlib.Path, help="the Word file to write; the Markdown goes beside it")
    ap.add_argument("--results", type=pathlib.Path, default=HERE / "results")
    ap.add_argument("--texts", type=pathlib.Path, help="TOML file with titles, captions and statements")
    args = ap.parse_args(argv)
    text = args.out.with_suffix(".md")
    texts = tomllib.loads(args.texts.read_text(encoding="utf-8")) if args.texts else {}
    text.write_text(document(args.results, texts), encoding="utf-8")
    with tempfile.TemporaryDirectory() as tmp:
        reference = pathlib.Path(tmp) / "reference.docx"
        reference_document(reference)
        subprocess.run(["pandoc", "--from", "markdown-tex_math_dollars-citations-superscript-strikeout",
                        str(text), "--reference-doc", str(reference), "-o", str(args.out)], check=True)
    sources = args.out.with_name(f"{args.out.stem}-sources.ris")
    sources.write_text(ris(read(source(args.results, "confirmatory/references.csv"))), encoding="utf-8")
    print(f"{args.out}\n{text}\n{sources}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
