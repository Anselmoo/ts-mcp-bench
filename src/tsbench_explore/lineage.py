"""The map from data to numbers: which record each analysis reads, what it computes, which numbers are checked.

    python -m tsbench_explore.lineage --results DIR --claims FILE --out DIR [--check]

Nothing here is drawn by hand except two texts per analysis: its operator in one line (`OPERATORS`) and the names of the
data groups (`GROUPS`). Every edge is read from a record:

    data -> analysis        `columns_read`, `transcript_parts_read` and `files_sha256` of provenance.json, noted by the
                            loader while the analysis ran
    shared step -> analysis the imports between the modules of this package
    analysis -> table       `outputs_sha256` of provenance.json
    table -> figure         `figure_draws_from` of provenance.json: the tables whose rows the figure was handed
    table -> number         claims.toml, which names table, row and column of every number that a text prints

Writes `lineage.json` (the graph), `lineage.html` (the same graph to click through) and `README.md`. `--check` writes
nothing and exits 1 when a delivered file differs from a fresh one.
"""
from __future__ import annotations

import argparse
import ast
import inspect
import json
import pathlib
import re
import sys
import tomllib

from tsbench_explore import ANALYSES, STATUS
from tsbench_explore.drawings import DRAWINGS

__all__ = ["GROUPS", "OPERATORS", "build", "main"]

HERE = pathlib.Path(__file__).resolve().parent

# group id -> (title, what it holds, rule that recognizes a scores.csv column)
GROUPS: dict[str, tuple[str, str, str]] = {
    "design": ("Study design", "model, condition, task, repeat",
               r"model|condition|task_id|k_index|class|family|run_id"),
    "verdicts": ("Verdicts", "right or wrong, per run and per parameter",
                 r"correct|verdict_\w+|verdicts_json|unparseable|result_subtype|outcome|(not_)?evaluable(_reason)?"),
    "answers": ("Answers", "the values and reasons the model gave", r"answer_json|dq|b|c|(dq|b|c)_(low|high)"),
    "reference": ("Reference", "true values and tolerances", r"(ref|tol)_\w+"),
    "usage": ("Usage record", "tokens, turns, number of calls, time",
              r"n_(bash|mcp)_calls\w*|num_turns|(output|thinking|total)_tokens|duration_s|wall_time_s"),
    "shell": ("Shell transcripts", "scripts and their output, condition B", ""),
    "server": ("Server transcripts", "MCP calls and their results, condition C", ""),
    "bare": ("Transcripts without tools", "condition A", ""),
    "tasks": ("Task set v3", "bands, d count, geometry", ""),
    "frozen": ("Preregistered results", "frozen tests and run records", ""),
    "recorded": ("Recorded function tests", "verdicts on single functions, made once in a sandbox", ""),
}
RUNS = "runs/study2/confirmatory"
SCORES = (f"{RUNS}/claude/scores.csv", f"{RUNS}/open/scores.csv")
# group id -> the files behind it, as shown on the page; `*` stands for the parts of a run id
GROUP_FILES: dict[str, tuple[str, ...]] = {
    **dict.fromkeys(("design", "verdicts", "answers", "reference", "usage"), SCORES),
    **{g: (f"{RUNS}/claude/<model>/{c}/medium/<task>-k<n>.jsonl", f"{RUNS}/open/<model>/{c}/medium/<task>-k<n>.jsonl")
       for c, g in (("A", "bare"), ("B", "shell"), ("C", "server"))},
    "tasks": ("src/tsbench/data/tasks/v3/tasks.jsonl", "src/tsbench/data/tasks/v3/references.jsonl"),
    "frozen": (f"{RUNS}/families-claude/families.csv", f"{RUNS}/families-open/families.csv"),
    "recorded": ("results/study-2/analysis/function-tests/verdicts.csv",),
}
TRANSCRIPTS = {"A": "bare", "B": "shell", "C": "server"}

# what the analysis computes, in one line; the full definition is the docstring of its module
OPERATORS: dict[str, str] = {
    "wrong_matrix": "solve each spectrum once without the interaction of like levels; compare the wrong values with it",
    "other_spin": "ground term at the answered Dq, B and C against that of the reference",
    "back_to_bands": "distance between the bands and the levels at each answer, best assignment the prompt allows",
    "strong_and_weak": "the same fit with and without strong and weak; group the runs by what they passed",
    "small_print": "where the reference values stood in the replies of the server",
    "mixed_element": "read the typed T1 matrix; solve each spectrum with the correct and the mixed versions",
    "other_cases": "the quantity of four hand-picked examples, on every spectrum where it is defined, in two figures",
    "won_and_lost": "difference in right runs between shell and server, split by kind of error and by task class",
    "weights": "right runs with and without each habit, inside one model and task",
    "other_rules": "what each main figure says, checked under every other reasonable rule of ours",
    "outcome_triangle": "shares of right, calculation error and judgment error per model and condition",
    "cost_of_right": "mean output tokens per run, share right, and their ratio",
    "writing_budget": "share of runs right and finished within a number of output tokens",
    "read_and_write": "output tokens against total minus output; running sum of the tokens handed over in one run",
    "class_radar": "share right per model, condition and class of task",
    "task_wheel": "right runs of 18 per task and condition, sorted by d count",
    "task_models": "right runs of 3 per task, condition and model",
    "script_style": "modules imported, lines of code and `if` per 100 lines in the Python of each run",
    "who_confirms": "share right of the answers that agree with an own repeat, or with another model",
    "time_split": "wall time minus client time, seconds with an open call, and the rest; ratio to the server per task",
    "when_it_pays": "gain with the server where two repeats without tools agree or differ, from the third repeat",
    "after_the_warning": "next step after the first ambiguous fit, and the verdict",
    "last_fits": "smallest misfit of each step against the smallest one before it",
    "same_path": "edit distance of the call lists of two wrong runs, by same or other wrong answer",
    "library_functions": "runs whose programs name each library function, by step of the calculation",
    "t1_block": "typed roots and 2 x 2 matrices of the two T1 levels, compared with the two correct ones",
    "repair": "first and last verdict on each function that was wrong at first, from the recorded test",
    "error_compass": "angle of (ln Dq/Dq*, ln B/B*) of every wrong pair, by d count",
    "hard_together": "tasks failed by both models of a pair minus the number expected by chance",
    "repeats_vs_chance": "tasks by number of right repeats against tasks that are all equally hard",
    "precision_target": "spread of three repeats and offset of their median, in tolerances",
    "misfit_landscape": "misfit of the reference assignment on a grid of Dq and B",
    "tool_circle": "runs that used both tools of a pair, and the share of them right",
    "script_circle": "runs whose Python holds each building block, and the share of them right",
    "run_strips": "misfit of every returned fit in order, and the verdict, for 18 runs on one task",
    "pick_the_fit": "whether the answered fit is the one with the smallest misfit, and whether it is right",
    "how_runs_end": "runs by kind of ending; stops by the safeguards of the model provider, from the result event",
    "significant_digits": "digits stated against digits right (-log10 of the relative error) of B, both as medians",
    "without_a_call": "runs with the server that never called it, against the same models and tasks without tools",
    "shell_effort": "share right by number of shell calls, per model",
    "format_gate": "rejected submissions read as numbers and judged by the frozen scorer",
    "lowest_band": "answered Dq over reference Dq; on the rule when within 1 % of a tenth of the lowest band",
    "foreign_band": "fit three of the four bands, each left out once; which of these fits an answer has",
    "what_fixes_c": "smallest misfit over Dq and B at each C, against the answered C",
    "server_message": "count the verdict on each parameter by the last message of the server about it",
    "stated_intervals": "offset and width of each stated interval, in units of the reference interval",
    "typical_spectrum": "outcome mix per task against all runs; levels at each answer; level names sent to the fit",
    "effect_sizes": "preregistered tests read from families.csv; share right per model from the evaluable runs",
    "confirmatory": "the frozen preregistered results, the tasks and the manifests, arranged as tables",
    "rejected_answers": "last rejected submission, text read as numbers, judged by the frozen scorer",
    "tolerances": "the recorded answers judged by the frozen scorer under other limits; H1 and H2 from its verdicts",
    "answer_atlas": "energy of every reference level at the Dq, B and C of each answer, against the observed band",
    "task_map": "place each task at its reference Dq/B; count right runs of 18 per condition",
    "named_levels": "fit the four bands with and without level names; group the runs by what they passed",
    "second_solution": "search every (Dq, B, C) within 10 cm\u207b\u00b9 of all bands; sort the answers by solution",
}

# steps that several analyses share: (module, function) -> what it does
STEPS: dict[str, tuple[str, str]] = {
    "fits.fit_calls": ("Read the fits", "every ts_fit_spectrum call with its status and result"),
    "error_stages.classify": ("Error stage", "answer, number, judgment or tool scope"),
}


def _module(name: str) -> str:
    return ANALYSES[name].split(":")[0].rsplit(".", 1)[1]


def _parse(module: str) -> ast.Module:
    return ast.parse((HERE / f"{module}.py").read_text(encoding="utf-8"))


def _falsifier(doc: str) -> list[str]:
    """The falsifiers a module docstring states, one string each."""
    found = re.findall(r"^Falsifier: (.+?)(?=\n\n|\n[A-Z]|\Z)", doc, re.M | re.S)
    return [" ".join(f.split()) for f in found]


def _steps(module: str) -> list[str]:
    tree = _parse(module)
    names = {f"{module}.{n.name}" for n in tree.body if isinstance(n, ast.FunctionDef) and n.name != "run"}
    names |= {f"{n.module.rsplit('.', 1)[1]}.{a.name}" for n in ast.walk(tree)
              if isinstance(n, ast.ImportFrom) and (n.module or "").startswith("tsbench_explore.") for a in n.names}
    return [s for s in STEPS if s in names]


def _groups(data: dict) -> tuple[list[str], list[str]]:
    """The data groups an analysis read, and the columns no group recognizes."""
    found, unknown = set(), []
    for column in data["columns_read"]:
        hits = [g for g, (_t, _d, rule) in GROUPS.items() if rule and re.fullmatch(rule, column)]
        found.update(hits)
        if len(hits) != 1:
            unknown.append(column)
    found.update(TRANSCRIPTS[c] for c in data["transcripts_per_condition"])
    if any(f.endswith("tasks.jsonl") for f in data["files_sha256"]):
        found.add("tasks")
    if any(f.startswith("families-") for f in data["files_sha256"]):
        found.add("frozen")
    if any("/function-tests/" in f for f in data["files_sha256"]):
        found.add("recorded")
    return [g for g in GROUPS if g in found], unknown


def _path(recorded: str) -> str:
    """The path in the repository of a file named in `provenance.json`."""
    if recorded.startswith("results/"):
        return recorded
    return f"src/{recorded}" if recorded.startswith("tsbench") else f"{RUNS}/{recorded}"


def build(results: pathlib.Path, claims: pathlib.Path) -> dict:
    """The graph as plain data; raises ValueError when a record does not fit the map."""
    numbers: dict[str, list[dict]] = {}
    for c in tomllib.loads(claims.read_text(encoding="utf-8"))["claim"]:
        row = ", ".join(f"{k} = {v}" for k, v in c["where"].items())
        numbers.setdefault(c["analysis"], []).append(
            {"id": c["id"], "printed": c["printed"], "table": c["table"], "row": row,
             "column": c["column"], "rule": c["rule"]})
    analyses = []
    for name in ANALYSES:
        prov = json.loads((results / name / "provenance.json").read_text(encoding="utf-8"))
        groups, unknown = _groups(prov["data"])
        if unknown:
            raise ValueError(f"{name}: columns in no data group or in several: {', '.join(unknown)}")
        if prov["figure_draws_from"]["other"]:
            raise ValueError(f"{name}: figure draws data that is in no table: {prov['figure_draws_from']['other']}")
        outputs = prov["outputs_sha256"]
        module = _module(name)
        analyses.append({
            "name": name, "question": prov["question"], "operator": OPERATORS[name],
            "falsifiers": _falsifier(inspect.cleandoc(ast.get_docstring(_parse(module)) or "")),
            "groups": groups, "steps": _steps(module), "columns": prov["data"]["columns_read"],
            "transcripts": prov["data"]["transcripts_per_condition"], "parts": prov["data"]["transcript_parts_read"],
            "files": [_path(f) for f in sorted(prov["data"]["files_sha256"])],
            "module": f"src/tsbench_explore/{module}.py",
            "module_sha256": prov["code"]["files_sha256"][f"src/tsbench_explore/{module}.py"],
            "figures": sorted((f for f in outputs if f.endswith(".png")), key=lambda f: (f != f"{name}.png", f)),
            "figure_tables": prov["figure_draws_from"]["tables"],
            "tables": {f: h for f, h in outputs.items() if f.endswith(".csv")},
            "numbers": numbers.pop(name, []), "notes": prov["notes"]})
    if numbers:
        raise ValueError(f"claims.toml names unknown analyses: {', '.join(numbers)}")
    return {"status": STATUS,
            "data": {"files": {k: v for k, v in sorted(prov["data"]["files_sha256"].items()) if "/MANIFEST" in k
                               or "/scores" in k},
                     "commit": prov["data"]["data_commit"], "tanabesugano": prov["data"]["tanabesugano"]},
            "groups": [{"id": g, "title": t, "holds": h, "files": list(GROUP_FILES[g])}
                       for g, (t, h, _r) in GROUPS.items()
                       if any(g in a["groups"] for a in analyses)],
            "steps": [{"id": s, "title": t, "does": d, "files": [f"src/tsbench_explore/{s.split('.')[0]}.py"]}
                      for s, (t, d) in STEPS.items()
                      if any(s in a["steps"] for a in analyses)],
            "analyses": analyses}


def readme(graph: dict) -> str:
    titles = {g["id"]: g["title"] for g in graph["groups"]}
    n = sum(len(a["numbers"]) for a in graph["analyses"])
    lines = [
        "# Study 2, exploratory analyses", "",
        "<!-- Generated by `python -m tsbench_explore.lineage`. Do not edit by hand. -->", "",
        f"Status: {graph['status']}.", "",
        "The run data are the complete recorded files of Study 2, in one archive stored in parts. The first command "
        "joins them, unpacks them into `runs/study2` and checks every file against `runs.sha256`. The code in "
        "`src/tsbench_explore` reads them and writes one folder per analysis under `results/`, with the tables, the "
        "figure and a record of what was read.", "",
        "```bash", "python results/study-2/unpack.py",
        "uv run --locked python results/study-2/analysis/reproduce.py "
        "--data runs/study2/confirmatory --check", "```", "",
        "The second command computes everything again, compares every file with the delivered one and checks "
        f"the {n} numbers in `claims.toml`.", "",
        "## From a number back to the data", "",
        "1. `claims.toml` names the table, the row and the column behind the number.",
        "2. `results/<analysis>/provenance.json` holds the sha256 of that table, the columns and transcripts the "
        "analysis read, the tables the figure draws, and the sha256 of the code.",
        "3. `MANIFEST.json` in the data folder holds the sha256 of every transcript. The loader refuses a transcript "
        "that differs.", "",
        "`PROMPTS.md` lists every prompt of the study; `prompt_catalog.py --data runs/study2/confirmatory --check` "
        "compares it with what each of the 2862 runs was given.", "",
        "`lineage.html` shows the same chain as a map to click through; pointing at a box lists its files. "
        "For the figures drawn in a Tanabe-Sugano or "
        "level diagram, one command prints the chain (data, simulation, tables, figure), checks every sha256 and draws "
        "the figure again from its tables alone:", "",
        "```bash", "uv run --locked python -m tsbench_explore.trace all \\",
        "    --data runs/study2/confirmatory --results results/study-2/analysis/results", "```", "",
        "## Figures", ""]
    for a in graph["analyses"]:
        lines += [f"### {a['name']}", "", a["question"], "",
                  f"- Data: {', '.join(titles[g] for g in a['groups'])}",
                  f"- Computation: {a['operator']} (`{a['module']}`)",
                  *([f"- Figure{'s' if len(a['figures']) > 1 else ''}: "
                     + ", ".join(f"`results/{a['name']}/{f}`" for f in a["figures"]) + ", drawn from "
                     + ", ".join(f"`{t}`" for t in a["figure_tables"])] if a["figures"] else []),
                  *([f"- Would be refuted by: {' '.join(a['falsifiers'])}"] if a["falsifiers"] else []),
                  f"- Numbers in `claims.toml`: {len(a['numbers'])}", ""]
    lines += ["## Drawings of the study design", "",
              "They rest on no run and belong to no analysis. `src/tsbench_explore/drawings.py` draws them; "
              "`reproduce.py` runs and checks it too.", "",
              *(f"- `results/drawings/{name}.png`, made from: {source}"
                for name, (_draw, source) in DRAWINGS.items()), ""]
    return "\n".join(lines)


def render(results: pathlib.Path, claims: pathlib.Path) -> dict[str, str]:
    graph = build(results, claims)
    page = (HERE / "lineage.template.html").read_text(encoding="utf-8")
    inline = json.dumps(graph, ensure_ascii=False).replace("</", "<\\/")
    return {"lineage.json": json.dumps(graph, indent=1, ensure_ascii=False) + "\n",
            "lineage.html": page.replace("/*GRAPH*/null", inline), "README.md": readme(graph)}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m tsbench_explore.lineage", description=__doc__.splitlines()[0])
    ap.add_argument("--results", required=True, type=pathlib.Path)
    ap.add_argument("--claims", required=True, type=pathlib.Path)
    ap.add_argument("--out", required=True, type=pathlib.Path)
    ap.add_argument("--check", action="store_true", help="compare with the delivered files; write nothing")
    args = ap.parse_args(argv)
    files = render(args.results, args.claims)
    if args.check:
        stale = [n for n, text in files.items() if not (args.out / n).is_file()
                 or (args.out / n).read_text(encoding="utf-8") != text]
        print(f"lineage: {'current' if not stale else 'differs: ' + ', '.join(stale)}")
        return 1 if stale else 0
    for name, text in files.items():
        (args.out / name).write_text(text, encoding="utf-8")
    print(f"lineage: {', '.join(files)} in {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
