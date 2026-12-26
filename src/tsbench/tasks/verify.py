"""`tsbench tasks verify`: check both task sets against their hash files; print counts and hashes, never content.

Task set v2 (Study 1, frozen) always; task set v3 (Study 2) once it is authored, its lines named `v3/...`. Exit code 0
if every file hash and every split hash matches its `tasks.sha256`, 1 otherwise.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from collections import Counter

from tsbench.tasks import HASH_PATH, SPLITS, TASKS_PATH


def _v3_files():
    """(tasks.jsonl, tasks.sha256) of task set v3, or None while it is not authored."""
    from tsbench.tasks import hash_path, tasks_path
    try:
        return tasks_path("v3"), hash_path("v3")
    except ValueError:
        return None


V3_FILES = _v3_files()


def split_hashes(tasks_file=None) -> dict[str, str]:
    """sha256 of every split as `tasks.sha256` defines it: `json.dumps(rec, sort_keys=True, ensure_ascii=False)` of each
    record of the split, joined with newlines plus a trailing newline, in file order."""
    tasks_file = TASKS_PATH if tasks_file is None else tasks_file
    records = [json.loads(ln) for ln in tasks_file.read_text(encoding="utf-8").splitlines()]
    out = {}
    for split in SPLITS:
        text = "\n".join(json.dumps(r, sort_keys=True, ensure_ascii=False) for r in records if r["split"] == split)
        out[split] = hashlib.sha256((text + "\n").encode("utf-8")).hexdigest()
    return out


def _check(prefix: str, tasks_file, hash_file) -> bool:
    want = {name: digest
            for digest, name in (ln.split("  ") for ln in hash_file.read_text(encoding="utf-8").splitlines())}
    got = {"tasks.jsonl": hashlib.sha256(tasks_file.read_bytes()).hexdigest(), **split_hashes(tasks_file)}
    counts = Counter(json.loads(ln)["split"] for ln in tasks_file.read_text(encoding="utf-8").splitlines())
    ok = True
    for name in ("tasks.jsonl", *SPLITS):
        same = got[name] == want.get(name)
        ok &= same
        n = sum(counts.values()) if name == "tasks.jsonl" else counts[name]
        print(f"{'OK  ' if same else 'FAIL'} {prefix + name:13s} {n:4d} records  sha256 {got[name]}")
    return ok


def main(argv: list[str] | None = None) -> int:
    argparse.ArgumentParser(prog="tsbench tasks verify", description=__doc__.splitlines()[0]).parse_args(argv)
    ok = _check("", TASKS_PATH, HASH_PATH)
    if V3_FILES is not None:
        ok &= _check("v3/", *V3_FILES)
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
