"""Verified, read-only access to the Study 2 confirmatory run folders.

The folder (`runs/study2/confirmatory`, unpacked by `results/study-2/unpack.py`) holds one sub-folder per model
family, `claude` and `open`, each with `MANIFEST.json`, `scores.csv` and one transcript `<run_id>.jsonl` per run.
`load` reads both `scores.csv` files and checks the design of the confirmatory plan (53 tasks, three conditions, k = 3
per cell, three models per family). `Study2.transcript` reads one transcript and refuses it unless its sha256 is the
one MANIFEST.json recorded when the run finished. Nothing is rescored: `correct`, `class` and the per-parameter
verdicts are the frozen columns of `scores.csv`.
"""
from __future__ import annotations

import csv
import functools
import hashlib
import json
import pathlib
from dataclasses import dataclass, field, fields

from tsbench.score.extract import Transcript, read_transcript

__all__ = ["CONDITIONS", "FAMILIES", "DesignError", "Study2", "load", "redacted", "sha256_file"]

FAMILIES = ("claude", "open")
CONDITIONS = ("A", "B", "C")
N_TASKS = 53
N_RUNS_PER_FAMILY = 1431  # 3 models x 3 conditions x 53 tasks x k = 3


class DesignError(RuntimeError):
    """The data on disk are not the confirmatory data this package was written for."""


def sha256_file(path: pathlib.Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def _require(ok: bool, message: str) -> None:
    if not ok:
        raise DesignError(message)


@functools.cache
def redacted() -> dict[str, tuple[str, str]]:
    """Files published with placeholders for machine paths: path -> (sha256 recorded, sha256 published)."""
    log = pathlib.Path(__file__).resolve().parents[2] / "results" / "study-2" / "REDACTIONS.csv"
    with log.open(newline="", encoding="utf-8") as fh:
        return {r["file"].removeprefix("confirmatory/"): (r["sha256_original"], r["sha256_published"])
                for r in csv.DictReader(fh)}


class Row(dict):
    """A scores.csv row that notes which columns are read; copying or iterating the whole row notes "*"."""

    __slots__ = ("reads",)

    def __init__(self, values: dict, reads: set[str]) -> None:
        super().__init__(values)
        self.reads = reads

    def __getitem__(self, key: str) -> str:
        self.reads.add(key)
        return super().__getitem__(key)

    def get(self, key: str, default=None):
        self.reads.add(key)
        return super().get(key, default)

    def __iter__(self):
        self.reads.add("*")
        return super().__iter__()

    def keys(self):
        self.reads.add("*")
        return super().keys()

    def items(self):
        self.reads.add("*")
        return super().items()


_PARTS = frozenset(f.name for f in fields(Transcript)) - {"sha256", "n_bad_lines"}


class NotedTranscript(Transcript):
    """A transcript that notes which of its parts (tool_uses, tool_results, result, ...) are read."""

    def __getattribute__(self, name: str):
        if name in _PARTS:
            object.__getattribute__(self, "reads").add(name)
        return object.__getattribute__(self, name)


@dataclass
class Study2:
    root: pathlib.Path
    rows: list[dict]                                   # scores.csv rows of both families, with "family" added
    manifests: dict[str, dict]
    inputs: dict[str, str] = field(default_factory=dict)  # path relative to root -> sha256, of every file read
    columns_read: set[str] = field(default_factory=set)      # scores.csv columns, noted by Row
    parts_read: set[str] = field(default_factory=set)        # transcript parts, noted by NotedTranscript
    conditions_read: dict[str, set[str]] = field(default_factory=dict)  # condition -> run ids of transcripts opened

    def transcript(self, row: dict) -> Transcript:
        """The parsed transcript of a scores.csv row, after its sha256 matched MANIFEST.json, directly or through the
        log of the placeholders (results/study-2/REDACTIONS.csv)."""
        family, run_id, condition = (dict.__getitem__(row, k) for k in ("family", "run_id", "condition"))
        rel = f"{family}/{run_id}.jsonl"
        expected = self.manifests[family]["transcripts"].get(run_id)
        _require(expected is not None, f"{rel}: not listed in MANIFEST.json")
        tr = read_transcript(self.root / rel)
        same = tr.sha256 == expected or redacted().get(rel) == (expected, tr.sha256)
        _require(same, f"{rel}: sha256 {tr.sha256} differs from MANIFEST.json {expected}")
        self.inputs[rel] = tr.sha256
        self.conditions_read.setdefault(condition, set()).add(run_id)
        tr.reads = self.parts_read
        tr.__class__ = NotedTranscript
        return tr

    def tasks(self) -> dict[str, dict]:
        """The frozen v3 task records (prompt bands, d count, reference), by id, after tasks.sha256 matched."""
        folder = pathlib.Path(__file__).resolve().parents[1] / "tsbench" / "data" / "tasks" / "v3"
        expected = (folder / "tasks.sha256").read_text(encoding="utf-8").split()[0]
        got = sha256_file(folder / "tasks.jsonl")
        _require(got == expected, f"tasks/v3/tasks.jsonl: sha256 {got} differs from tasks.sha256 {expected}")
        self.inputs["tsbench/data/tasks/v3/tasks.jsonl"] = got
        with (folder / "tasks.jsonl").open(encoding="utf-8") as fh:
            records = [json.loads(line) for line in fh if line.strip()]
        ids = {r["task_id"] for r in self.rows}
        out = {r["id"]: r for r in records if r["id"] in ids}
        _require(len(out) == len(ids), f"tasks.jsonl holds {len(out)} of the {len(ids)} task ids in scores.csv")
        return out

    def references(self) -> dict[str, dict]:
        """The frozen v3 reference records (levels, fitted bands) of the task ids in scores.csv, by id."""
        path = pathlib.Path(__file__).resolve().parents[1] / "tsbench" / "data" / "tasks" / "v3" / "references.jsonl"
        self.inputs["tsbench/data/tasks/v3/references.jsonl"] = sha256_file(path)
        with path.open(encoding="utf-8") as fh:
            records = [json.loads(line) for line in fh if line.strip()]
        ids = {r["task_id"] for r in self.rows}
        return {r["id"]: r for r in records if r["id"] in ids}

    def families(self) -> list[dict]:
        """The frozen preregistered tests (`tsbench stats families`) of both families, after each file matched
        results/study-2/runs.sha256."""
        listed = pathlib.Path(__file__).resolve().parents[2] / "results" / "study-2" / "runs.sha256"
        expected = {name: digest for digest, name in
                    (line.split(maxsplit=1) for line in listed.read_text(encoding="utf-8").splitlines() if line)}
        out = []
        for family in FAMILIES:
            rel = f"families-{family}/families.csv"
            got = sha256_file(self.root / rel)
            _require(got == expected.get(f"runs/study2/confirmatory/{rel}"), f"{rel}: differs from runs.sha256")
            self.inputs[rel] = got
            with (self.root / rel).open(newline="", encoding="utf-8") as fh:
                out += [dict(r, family=family) for r in csv.DictReader(fh)]
        return out


def load(root: pathlib.Path | str) -> Study2:
    """Both families of the confirmatory folder `root`, with the design checked."""
    root = pathlib.Path(root).resolve()
    rows: list[dict] = []
    manifests: dict[str, dict] = {}
    inputs: dict[str, str] = {}
    for family in FAMILIES:
        manifest_path, scores_path = root / family / "MANIFEST.json", root / family / "scores.csv"
        _require(manifest_path.is_file() and scores_path.is_file(),
                 f"{root / family}: MANIFEST.json or scores.csv missing")
        manifests[family] = json.loads(manifest_path.read_text(encoding="utf-8"))
        _require(manifests[family].get("split") == "confirmatory", f"{family}: not the confirmatory split")
        _require(manifests[family].get("finished") is True, f"{family}: plan did not finish")
        inputs[f"{family}/MANIFEST.json"] = sha256_file(manifest_path)
        inputs[f"{family}/scores.csv"] = sha256_file(scores_path)
        with scores_path.open(newline="", encoding="utf-8") as fh:
            part = [dict(r, family=family) for r in csv.DictReader(fh)]
        _require(len(part) == N_RUNS_PER_FAMILY, f"{family}: {len(part)} rows, expected {N_RUNS_PER_FAMILY}")
        _require(len({r["model"] for r in part}) == 3, f"{family}: expected three models")
        rows += part
    _require(len({r["task_id"] for r in rows}) == N_TASKS, "task count")
    _require({r["condition"] for r in rows} == set(CONDITIONS), "conditions")
    cells: dict[tuple, set] = {}
    for r in rows:
        cells.setdefault((r["model"], r["condition"], r["task_id"]), set()).add(r["k_index"])
        _require(r["correct"] in ("True", "False"), f"{r['run_id']}: correct is {r['correct']!r}")
        _require(r["run_id"] == f"{r['model']}/{r['condition']}/medium/{r['task_id']}-k{r['k_index']}", r["run_id"])
    _require(all(k == {"1", "2", "3"} for k in cells.values()), "every model x condition x task cell has k = 1, 2, 3")
    study = Study2(root=root, rows=[], manifests=manifests, inputs=inputs)
    study.rows = [Row(r, study.columns_read) for r in rows]
    return study
