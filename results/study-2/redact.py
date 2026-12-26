#!/usr/bin/env python3
"""Copy the recorded runs for publication and replace machine paths and the account name by placeholders.

    python results/study-2/redact.py --source runs/study2 --out runs/study2-public --rules RULES.json

RULES.json stays outside the repository, because it holds the names it removes: a list of {"name", "pattern",
"replacement"} with regular expressions for bytes, applied in this order. The source is only read. Every changed file
is a row of `REDACTIONS.csv` beside this script: its sha256 before and after and the count per rule. The manifests are
not touched and keep the sha256 of the original transcripts; REDACTIONS.csv leads from one to the other. Packed work
folders (`*.gz`) are copied as they are; one that matches a rule stops the script.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import pathlib
import re
import shutil
import sys
import tarfile

HERE = pathlib.Path(__file__).resolve().parent
LOG = HERE / "REDACTIONS.csv"


def matches_inside(archive: pathlib.Path, rules: list) -> bool:
    """Whether a file name or a file in the packed folder matches a rule."""
    with tarfile.open(archive) as tar:
        for member in tar:
            text = member.name.encode()
            if member.isfile():
                text += b"\n" + tar.extractfile(member).read()
            if any(pattern.search(text) for _, pattern, _ in rules):
                return True
    return False


def main() -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    for name in ("source", "out", "rules"):
        ap.add_argument(f"--{name}", type=pathlib.Path, required=True)
    a = ap.parse_args()
    if a.out.exists():
        print(f"{a.out} exists; move it away first", file=sys.stderr)
        return 1
    rules = [(r["name"], re.compile(r["pattern"].encode()), r["replacement"].encode())
             for r in json.loads(a.rules.read_text(encoding="utf-8"))]
    names, rows, n = sorted({name for name, _, _ in rules}), [], 0
    for path in sorted(p for p in a.source.rglob("*") if p.is_file() and p.name != ".DS_Store"):
        rel = path.relative_to(a.source)
        if "-sync" in rel.parts[0]:
            continue
        target, n = a.out / rel, n + 1
        target.parent.mkdir(parents=True, exist_ok=True)
        if path.suffix == ".gz":
            if matches_inside(path, rules):
                print(f"{rel}: a packed file matches a rule", file=sys.stderr)
                return 1
            shutil.copyfile(path, target)
            continue
        before = after = path.read_bytes()
        count = dict.fromkeys(names, 0)
        for name, pattern, replacement in rules:
            after, k = pattern.subn(replacement, after)
            count[name] += k
        target.write_bytes(after)
        if after != before:
            digests = (hashlib.sha256(x).hexdigest() for x in (before, after))
            rows.append([rel.as_posix(), *digests, *(count[name] for name in names)])
    text = io.StringIO()
    out = csv.writer(text, lineterminator="\n")
    out.writerow(["file", "sha256_original", "sha256_published", *(f"n_{name}" for name in names)])
    out.writerows(rows)
    LOG.write_text(text.getvalue(), encoding="utf-8")
    print(f"{n} files copied, {len(rows)} changed: "
          + ", ".join(f"{name} {sum(r[3 + i] for r in rows)}" for i, name in enumerate(names)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
