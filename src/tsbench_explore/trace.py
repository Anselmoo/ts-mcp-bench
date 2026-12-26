r"""From the run data to one figure, as text: which data, which simulation, which tables, which figure.

    python -m tsbench_explore.trace <analysis|all> --data runs/study2/confirmatory \
        --results results/study-2/analysis/results

Prints the chain that `provenance.json` records and checks each link on disk: the sha256 of every data file, of every
table and of the figure. Then it draws the figure again from the delivered tables alone and compares it with the
delivered one. Exits 1 when a link is broken. It does not run the analysis again; `cli check` does.
Only analyses whose figure reads its tables back (`Result.draws`) can be traced.
"""
from __future__ import annotations

import argparse
import contextlib
import datetime
import importlib
import json
import os
import pathlib
import sys
import tempfile

from tsbench_explore import ANALYSES
from tsbench_explore.data import sha256_file
from tsbench_explore.record import PACKAGE_DIR, draw, read_table

__all__ = ["TRACED", "main", "trace"]

TRACED = ("task_map", "named_levels", "second_solution", "typical_spectrum", "effect_sizes", "lowest_band",
          "foreign_band", "what_fixes_c", "server_message", "stated_intervals", "outcome_triangle", "cost_of_right",
          "writing_budget", "read_and_write", "class_radar", "task_wheel", "task_models", "script_style",
          "who_confirms", "time_split", "when_it_pays", "after_the_warning", "last_fits", "same_path",
          "library_functions", "t1_block", "repair",
          "error_compass",
          "hard_together",
          "repeats_vs_chance", "precision_target", "misfit_landscape", "tool_circle", "script_circle", "run_strips",
          "pick_the_fit", "how_runs_end", "significant_digits", "without_a_call", "shell_effort", "format_gate",
          "other_cases", "wrong_matrix", "other_spin", "back_to_bands", "strong_and_weak", "small_print",
          "mixed_element", "won_and_lost", "weights",
          "answer_atlas")


@contextlib.contextmanager
def _date(epoch: int):
    before = os.environ.get("SOURCE_DATE_EPOCH")
    os.environ["SOURCE_DATE_EPOCH"] = str(epoch)
    try:
        yield
    finally:
        if before is None:
            del os.environ["SOURCE_DATE_EPOCH"]
        else:
            os.environ["SOURCE_DATE_EPOCH"] = before


def _link(path: pathlib.Path, digest: str) -> tuple[str, bool]:
    found = sha256_file(path) if path.is_file() else None
    state = "ok" if found == digest else "MISSING" if found is None else "CHANGED"
    return f"sha256 {digest[:12]} {state}", state == "ok"


def trace(name: str, data: pathlib.Path, results: pathlib.Path) -> tuple[str, bool]:
    """(the chain as text, every link holds)."""
    folder = results / name
    prov = json.loads((folder / "provenance.json").read_text(encoding="utf-8"))
    source, module = prov["data"], ANALYSES[name].split(":")[0]
    good, lines = [], [name, prov["question"], f"Status: {prov['status']}", "", "DATA"]

    def add(text: str, path: pathlib.Path, digest: str) -> None:
        state, ok = _link(path, digest)
        good.append(ok)
        lines.append(f"  {text}  {state}")

    n = 0
    for rel, digest in source["files_sha256"].items():
        n += 1
        path = (PACKAGE_DIR.parent / rel if rel.startswith("tsbench/")
                else PACKAGE_DIR.parents[1] / rel if rel.startswith("results/") else data / rel)
        add(f"{n}. {rel}", path, digest)
    lines.append(f"     columns read: {', '.join(source['columns_read'])}")
    if source["transcripts_verified"]:
        parts = ", ".join(source["transcript_parts_read"])
        lines.append(f"  {n + 1}. {source['transcripts_verified']} transcripts, each checked against MANIFEST.json "
                     f"when read; parts: {parts}")
    if sim := prov["simulation"]:
        lines += ["", f"SIMULATION (tanabesugano {prov['versions']['tanabesugano']})", f"  {sim['function']}",
                  f"  input:  {sim['input']}", f"  output: {sim['output']}"]
    drawn = prov["figure_draws_from"]["tables"]
    lines += ["", f"TABLES (written by {module})"]
    outputs = prov["outputs_sha256"]
    for file in sorted(f for f in outputs if f.endswith(".csv")):
        rows = len(read_table(folder / file)) if (folder / file).is_file() else 0
        add(f"{file}: {rows} rows{', in the figure' if file in drawn else ''}", folder / file, outputs[file])
    code = prov["code"]["files_sha256"][f"src/{module.replace('.', '/')}.py"]
    lines += ["", "FIGURE"]
    add(f"code: {module}", PACKAGE_DIR / f"{module.rsplit('.', 1)[1]}.py", code)
    for file in sorted(f for f in outputs if f.endswith((".pdf", ".svg", ".png"))):
        add(file, folder / file, outputs[file])
    # an SVG carries its date: draw it again with the date of the record
    when = datetime.datetime.fromisoformat(prov["generated_utc"])
    with tempfile.TemporaryDirectory() as tmp, _date(int(when.timestamp())):
        again = draw(importlib.import_module(module).figure, drawn, folder, pathlib.Path(tmp))
        same = all(sha256_file(pathlib.Path(tmp) / f) == outputs[f] for f in again if f.endswith(".svg"))
    good.append(same)
    lines.append(f"  drawn again from the {len(drawn)} tables alone: {'identical' if same else 'DIFFERENT'}")
    lines += ["", f"{sum(good)} of {len(good)} links hold"]
    return "\n".join(lines), all(good)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m tsbench_explore.trace", description=__doc__.splitlines()[0])
    ap.add_argument("analysis", choices=[*TRACED, "all"])
    ap.add_argument("--data", required=True, type=pathlib.Path)
    ap.add_argument("--results", required=True, type=pathlib.Path)
    args = ap.parse_args(argv)
    ok = True
    for name in TRACED if args.analysis == "all" else [args.analysis]:
        text, good = trace(name, args.data.resolve(), args.results.resolve())
        print(text, end="\n\n")
        ok = ok and good
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
