"""The prompts of Study 2: every text a model was given, and a check that every run was given exactly this text.

    uv run --locked python results/study-2/analysis/prompt_catalog.py --data runs/study2/confirmatory
    uv run --locked python results/study-2/analysis/prompt_catalog.py --data runs/study2/confirmatory --check

The first command writes PROMPTS.md beside this file, the second compares PROMPTS.md with what it would write.
Both first check every run: the harness recorded the SHA-256 of the prompt and of the system prompt it sent and the
command line with the answer schema. These must equal the task, the system prompt and the schema of the repository.
A run that differs stops the script. The descriptions of the tools are sent by the command line program and by the
server; they are not in the catalog, and the versions of both are recorded with the runs. No model is called.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
import sys
from collections import Counter, defaultdict

HERE = pathlib.Path(__file__).resolve().parent
DATA = HERE.parents[2] / "src/tsbench/data"
CONDITIONS = {"A": "no tools", "B": "shell", "C": "MCP server"}
RUNS = 2862


def sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def sources() -> tuple[dict, dict, dict]:
    """(task id: task; hash of a system prompt: (file name, text); file name of a schema: schema)."""
    lines = (DATA / "tasks/v3/tasks.jsonl").read_text(encoding="utf-8").splitlines()
    tasks = {t["id"]: t for t in map(json.loads, lines) if t["split"] == "confirmatory"}
    texts = {p.name: p.read_text(encoding="utf-8") for p in sorted((DATA / "prompts").glob("*.txt"))}
    schemas = {p.name: json.loads(p.read_text(encoding="utf-8")) for p in sorted((DATA / "schemas").glob("*.json"))}
    return tasks, {sha(t): (name, t) for name, t in texts.items()}, schemas


def check(data: pathlib.Path, tasks: dict, systems: dict, schemas: dict) -> tuple[dict, list[str]]:
    """({task id: (system prompt file, schema file)}, one line per difference) over every run below `data`."""
    used, wrong, seen = defaultdict(set), [], Counter()
    for meta in sorted(p for f in ("claude", "open") for p in (data / f).glob("*/[ABC]/*/*.meta.json")):
        run = json.loads(meta.read_text(encoding="utf-8"))
        name, task = run["run_id"], tasks.get(run["task_id"])
        if ".attempt" not in meta.name:  # an attempt that was repeated after a failure is checked but not counted
            seen[run["model"], run["condition"], run["task_id"]] += 1
        if task is None or sha(task["prompt"]) != run["prompt_sha256"]:
            wrong.append(f"{name}: the prompt is not the one of the task set")
        system = systems.get(run["system_prompt_sha256"])
        if system is None:
            wrong.append(f"{name}: the system prompt is not in the repository")
        argv = run["argv"]
        sent = json.loads(argv[argv.index("--json-schema") + 1])
        schema = next((n for n, s in schemas.items() if s == sent), None)
        if schema is None:
            wrong.append(f"{name}: the answer schema is not in the repository")
        used[run["task_id"]].add((system and system[0], schema))
    if sum(seen.values()) != RUNS or set(seen.values()) != {3} or {t for *_, t in seen} != set(tasks):
        wrong.append(f"{sum(seen.values())} runs found, expected {RUNS}: three of every model, condition and task")
    wrong += [f"{t}: runs with different system prompts or schemas" for t, u in used.items() if len(u) != 1]
    return {t: next(iter(u)) for t, u in used.items()}, wrong


def catalog(tasks: dict, systems: dict, used: dict) -> str:
    by_system = defaultdict(list)
    for t in tasks:
        by_system[used[t]].append(t)
    out = [
        "# Prompts of Study 2",
        "",
        "Written by `prompt_catalog.py`; do not edit by hand.",
        "",
        f"All {RUNS} runs were checked against this text: 6 models, 3 conditions, {len(tasks)} tasks, 3 repeats.",
        "A model got one system prompt and one task prompt. Both are the same for every model and in every condition ("
        + ", ".join(f"{c}: {n}" for c, n in CONDITIONS.items())
        + "). The conditions differ only in the tools of the session.",
        "",
        "## System prompts",
    ]
    texts = dict(systems.values())
    for (system, schema), ids in sorted(by_system.items()):
        out += ["", f"### `{system}`", "", f"Answer schema `{schema}`, {len(ids)} tasks.", "", "```text"]
        out += [texts[system].rstrip("\n"), "```"]
    out += ["", "## Task prompts"]
    for t, task in tasks.items():
        out += ["", f"### {t}", "", f"System prompt `{used[t][0]}`, SHA-256 `{sha(task['prompt'])}`.", "", "```text"]
        out += [task["prompt"].rstrip("\n"), "```"]
    return "\n".join(out) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--data", type=pathlib.Path, required=True)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    tasks, systems, schemas = sources()
    used, wrong = check(args.data, tasks, systems, schemas)
    if wrong:
        print("\n".join(wrong[:20]), f"{len(wrong)} differences", sep="\n", file=sys.stderr)
        return 1
    text, target = catalog(tasks, systems, used), HERE / "PROMPTS.md"
    if args.check and (not target.exists() or target.read_text(encoding="utf-8") != text):
        print("PROMPTS.md is not what the runs and the task set give", file=sys.stderr)
        return 1
    if not args.check:
        target.write_text(text, encoding="utf-8")
    print(f"{RUNS} of {RUNS} runs were given the listed prompt, system prompt and answer schema")
    return 0


if __name__ == "__main__":
    sys.exit(main())
