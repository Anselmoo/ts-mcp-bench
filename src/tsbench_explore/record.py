"""Writing an analysis (tables, figure, provenance) and checking the claims made on its tables.

Provenance (`<out>/<analysis>/provenance.json`): the sha256 of every input file the analysis read (the MANIFEST.json
and scores.csv of each family; transcripts are counted and were each verified against MANIFEST.json), of every module
of `tsbench_explore`, of every output file, plus the git commit, whether the tree was dirty, and the package versions.
With SOURCE_DATE_EPOCH set, the time stamp and the figure dates come from it, so two runs on the same inputs and code
write the same bytes.

Claims (`claims.toml`): one `[[claim]]` per number that a text about the analysis prints. A claim names its
analysis, table, the row (`where`, every key must match exactly one row), the column, the rendering rule and the string
the text prints:

    [[claim]]
    id = "S2-X05-lost"
    analysis = "tool_to_answer"
    table = "stages.csv"
    where = {model = "all", correct = "False", stage = "fit_adequate_answer_lost"}
    column = "n_runs"
    rule = "integer"            # integer | dp:<n> | percent:<n> (value x 100)
    printed = "0"

Rendering uses Decimal with ROUND_HALF_UP on the csv string, so a claim never depends on float formatting. The sentences
that print the numbers are not part of the repository; a claim checks the number and not what a sentence makes of it.
"""
from __future__ import annotations

import csv
import datetime
import hashlib
import json
import os
import pathlib
import platform
import subprocess
import tomllib
from collections.abc import Callable
from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal

from tsbench_explore import STATUS, simulate
from tsbench_explore.data import Study2, sha256_file

__all__ = ["Result", "check_claims", "render", "write"]

PACKAGE_DIR = pathlib.Path(__file__).resolve().parent
REPO_ROOT = PACKAGE_DIR.parents[1]


@dataclass
class Result:
    name: str
    question: str                                   # one sentence: what the analysis asks
    tables: dict[str, tuple[list[str], list[dict]]]  # file name -> (columns, rows)
    figure: Callable[..., list[str]] | None = None  # draws into the folder, returns the file names
    notes: list[str] = field(default_factory=list)
    draws: list[str] | None = None                  # these delivered tables are read back and are all `figure` gets
    status: str = STATUS
    simulation: dict[str, str] | None = None        # function, input, output: numbers computed, not read from runs


def _cell(v) -> str:
    if v is None:
        return ""
    if isinstance(v, bool):
        return "True" if v else "False"
    if isinstance(v, float):
        return "" if v != v else format(v, ".10g")
    return str(v)


def write_table(path: pathlib.Path, columns: list[str], rows: list[dict]) -> str:
    with path.open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh, lineterminator="\n")
        w.writerow(columns)
        for r in rows:
            w.writerow([_cell(r.get(c)) for c in columns])
    return sha256_file(path)


def _value(cell: str):
    if cell in ("True", "False"):
        return cell == "True"
    for kind in (int, float):
        try:
            return kind(cell)
        except ValueError:
            pass
    return cell or None


def read_table(path: pathlib.Path) -> list[dict]:
    """The rows of a delivered table with numbers and booleans as such; an empty cell is None."""
    with path.open(newline="", encoding="utf-8") as fh:
        return [{k: _value(v) for k, v in r.items()} for r in csv.DictReader(fh)]


def draw(figure: Callable, names: list[str], folder: pathlib.Path, out: pathlib.Path) -> list[str]:
    """Call `figure(out, {table name: rows})` with the delivered tables `names` of `folder` and nothing else."""
    if getattr(figure, "__closure__", None) or figure.__defaults__:
        raise ValueError(f"{figure.__name__}: a figure that names its tables must not carry other data")
    return figure(out, {n: read_table(folder / n) for n in names})


def now_utc() -> str:
    if "SOURCE_DATE_EPOCH" in os.environ:
        t = datetime.datetime.fromtimestamp(int(os.environ["SOURCE_DATE_EPOCH"]), datetime.UTC)
    else:
        t = datetime.datetime.now(datetime.UTC)
    return t.strftime("%Y-%m-%dT%H:%M:%SZ")


ANALYSIS = "results/study-2/analysis"
# what the results are made from; the results themselves change while they are written and do not count as dirty
INPUTS = ("src", "uv.lock", *(f"{ANALYSIS}/{f}" for f in ("claims.toml", "pins.toml", "reproduce.py", "si_tables.py")))


def git_state() -> dict:
    def run(*args: str) -> str:
        return subprocess.run(["git", *args], cwd=REPO_ROOT, capture_output=True, text=True, encoding="utf-8",
                              timeout=30).stdout.strip()
    try:
        return {"commit": run("rev-parse", "HEAD") or None,
                "dirty": bool(run("status", "--porcelain", "--", *INPUTS))}
    except (OSError, subprocess.SubprocessError):
        return {"commit": None, "dirty": None}


def code_hashes() -> dict[str, str]:
    return {p.relative_to(REPO_ROOT).as_posix(): sha256_file(p) for p in sorted(PACKAGE_DIR.glob("*.py"))}


def versions() -> dict[str, str]:
    from importlib.metadata import version

    import matplotlib
    import numpy
    return {"python": platform.python_version(), "numpy": numpy.__version__, "matplotlib": matplotlib.__version__,
            "tsbench": version("tsbench"), "tanabesugano": version("tanabesugano"), "scipy": version("scipy")}


def _is_transcript(rel: str) -> bool:
    return rel.endswith(".jsonl") and not rel.startswith("tsbench/")   # tasks.jsonl is the task set


def draws_from(result: Result) -> dict[str, list[str]]:
    """What the figure is handed: `tables`, the delivered tables whose rows it gets (the same objects, compared by
    identity), and `other`, any further data. Column orders and name lists (plain strings) are not data."""
    if result.figure is None:
        return {"tables": [], "other": []}
    if result.draws is not None:
        return {"tables": sorted(result.draws), "other": []}
    cells = zip(result.figure.__code__.co_freevars, result.figure.__closure__ or (), strict=True)
    tables, other = [], []
    for name, cell in cells:
        value = cell.cell_contents
        hits = [t for t, (_cols, rows) in result.tables.items() if rows is value]
        if hits:
            tables += hits
        elif not callable(value) and not (isinstance(value, list) and all(isinstance(v, str) for v in value)):
            other.append(name)
    return {"tables": sorted(tables), "other": sorted(other)}


def write(result: Result, study: Study2, out: pathlib.Path) -> dict:
    """Write the tables, the figure and provenance.json of `result` into `out/<name>/`; return the provenance."""
    folder = out / result.name
    folder.mkdir(parents=True, exist_ok=True)
    outputs = {name: write_table(folder / name, cols, rows) for name, (cols, rows) in result.tables.items()}
    if bool(result.simulation) != bool(simulate.summary()):
        raise ValueError(f"{result.name}: the declared simulation and the logged calls disagree")
    if result.figure is not None:
        drawn = (result.figure(folder) if result.draws is None
                 else draw(result.figure, result.draws, folder, folder))
        for name in drawn:
            outputs[name] = sha256_file(folder / name)
    transcripts = sorted(k for k in study.inputs if _is_transcript(k))
    digest = hashlib.sha256("".join(f"{study.inputs[k]}  {k}\n" for k in transcripts).encode()).hexdigest()
    doc = {
        "analysis": result.name,
        "question": result.question,
        "status": result.status,
        "data": {
            "folder": study.root.name,
            "files_sha256": {k: v for k, v in sorted(study.inputs.items()) if not _is_transcript(k)},
            "transcripts_verified": len(transcripts),
            "transcripts_list_sha256": digest,
            "transcripts_sha256": {k: study.inputs[k] for k in transcripts},
            "transcripts_per_condition": {c: len(v) for c, v in sorted(study.conditions_read.items())},
            "transcript_parts_read": sorted(study.parts_read),
            "columns_read": sorted(study.columns_read),
            "data_commit": {f: m.get("git_commit") for f, m in study.manifests.items()},
            "tanabesugano": {f: m.get("tanabesugano_version") for f, m in study.manifests.items()},
        },
        "code": {"git": git_state(), "files_sha256": code_hashes()},
        "versions": versions(),
        "simulation": result.simulation,
        "simulation_calls": simulate.summary(),
        "figure_draws_from": draws_from(result),
        "outputs_sha256": dict(sorted(outputs.items())),
        "notes": result.notes,
        "generated_utc": now_utc(),
    }
    (folder / "provenance.json").write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    return doc


def render(raw: str, rule: str) -> str:
    """The string printed for the csv value `raw` under `rule`."""
    value = Decimal(raw)
    kind, _, digits = rule.partition(":")
    if kind == "integer":
        if value != value.to_integral_value():
            raise ValueError(f"{raw} is not an integer")
        return str(int(value))
    if kind in ("dp", "percent"):
        if kind == "percent":
            value *= 100
        return str(value.quantize(Decimal(1).scaleb(-int(digits)), rounding=ROUND_HALF_UP))
    raise ValueError(f"unknown rule {rule!r}")


def check_claims(claims_file: pathlib.Path, out: pathlib.Path) -> list[dict]:
    """One report entry per claim of `claims_file`, evaluated on the tables in `out`."""
    claims = tomllib.loads(claims_file.read_text(encoding="utf-8")).get("claim", [])
    report = []
    for c in claims:
        entry = {k: c.get(k) for k in ("id", "analysis", "table", "where", "column", "rule", "printed")}
        path = out / c["analysis"] / c["table"]
        if not path.is_file():
            report.append(entry | {"ok": False, "error": f"{path.name}: missing"})
            continue
        with path.open(newline="", encoding="utf-8") as fh:
            hits = [r for r in csv.DictReader(fh) if all(r.get(k) == str(v) for k, v in c["where"].items())]
        entry["table_sha256"] = sha256_file(path)
        if len(hits) != 1:
            report.append(entry | {"ok": False, "error": f"{len(hits)} rows match `where`, expected 1"})
            continue
        raw = hits[0][c["column"]]
        try:
            rendered = render(raw, c["rule"])
        except (ArithmeticError, ValueError) as exc:
            report.append(entry | {"observed": raw, "ok": False, "error": str(exc)})
            continue
        report.append(entry | {"observed": raw, "rendered": rendered, "ok": rendered == c["printed"]})
    return report
