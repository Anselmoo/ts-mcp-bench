"""Benchmark task set. `load(split)` is the only sanctioned reader of tasks.jsonl.

    from tsbench.tasks import load
    tasks = load("pilot")                  # task set v2

`version` names the task set the caller expects: "v2" (Study 1) or "v3" (Study 2, `tasks/v3/tasks.jsonl` with its
`tasks.sha256`; its records use the answer schemas `fit_v3`, `interval_v3` and `series_v3`, see
`tsbench.score.numeric.score_v3`).
Anything else is refused. The v3 files are not written yet; until they exist, a v3 load fails with
a message that says so.

Loading checks the file against its tasks.sha256, so a hand-edited or stale task file fails
loudly instead of being scored. Nothing here prints task contents.
"""
from __future__ import annotations

import hashlib
import json
import pathlib

from tsbench.core import resource

TASKS_PATH = resource("tasks/tasks.jsonl")
HASH_PATH = resource("tasks/tasks.sha256")
SPLITS = ("pilot", "confirmatory")
VERSIONS = ("v2", "v3")
DEFAULT_VERSION = "v2"
V3_DIR = "tasks/v3"  # resource id of the Study 2 task set (tasks.jsonl, tasks.sha256)

__all__ = ["DEFAULT_VERSION", "HASH_PATH", "SPLITS", "TASKS_PATH", "VERSIONS", "hash_path", "load", "tasks_path"]


def _check_version(version: str) -> None:
    if version not in VERSIONS:
        raise ValueError(f"version must be one of {VERSIONS}, got {version!r}")


def _v3_file(name: str) -> pathlib.Path:
    try:
        return resource(f"{V3_DIR}/{name}")
    except FileNotFoundError:
        raise ValueError(f"task set v3 is not authored yet: no {V3_DIR}/{name}") from None


def tasks_path(version: str = DEFAULT_VERSION) -> pathlib.Path:
    """tasks.jsonl of a task-set version (v2, v3)."""
    _check_version(version)
    return TASKS_PATH if version == "v2" else _v3_file("tasks.jsonl")


def hash_path(version: str = DEFAULT_VERSION) -> pathlib.Path:
    """tasks.sha256 of a task-set version (v2, v3)."""
    _check_version(version)
    return HASH_PATH if version == "v2" else _v3_file("tasks.sha256")


def _expected_file_hash(version: str) -> str:
    path, tasks = hash_path(version), tasks_path(version)
    for line in path.read_text(encoding="utf-8").splitlines():
        digest, _, name = line.partition("  ")
        if name == tasks.name:
            return digest
    raise ValueError(f"{path} has no entry for {tasks.name}")


def load(split: str, version: str = DEFAULT_VERSION) -> list[dict]:
    """Return the records of one split of a task set (v2 or v3), in file order."""
    if split not in SPLITS:
        raise ValueError(f"split must be one of {SPLITS}, got {split!r}")
    path = tasks_path(version)
    raw = path.read_bytes()
    actual = hashlib.sha256(raw).hexdigest()
    expected = _expected_file_hash(version)
    if actual != expected:
        raise ValueError(f"{path.name} ({version}) does not match its {hash_path(version).name}; "
                         "regenerate or restore it")
    records = [json.loads(line) for line in raw.decode("utf-8").splitlines() if line.strip()]
    if version == "v3":  # every record must have the fields the scorer reads (tsbench.tasks.v3)
        from tsbench.tasks import v3

        bad = [(r.get("id"), v3.record_problems(r)) for r in records]
        bad = [(i, p) for i, p in bad if p]
        if bad:
            raise ValueError(f"{path.name} (v3): {len(bad)} record(s) the scorer cannot judge, first "
                             f"{bad[0][0]!r}: " + "; ".join(bad[0][1]))
    return [r for r in records if r["split"] == split]
