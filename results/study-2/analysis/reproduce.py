#!/usr/bin/env python3
"""Regenerate the exploratory Study 2 results, or check the delivered ones (post hoc, not preregistered).

    uv run --locked python results/study-2/analysis/reproduce.py --data runs/study2/confirmatory           # regenerate
    uv run --locked python results/study-2/analysis/reproduce.py --data runs/study2/confirmatory --check   # compare

Refuses to start unless the data files and the package versions are the ones in `pins.toml`. Regenerating writes
`results/<analysis>/` (tables, figure, provenance.json), `results/drawings/` (two drawings of the study design),
`results/claims-report.json`, `results/checksums.sha256` and the chain from data to numbers (`lineage.json`, `lineage.html`, `README.md`) and the bills of materials: of every figure
(`BOM.md`, `bom/`) and of every table of the Supporting Information (`BOM-tables.md`, `bom/tables/`).
`--check` writes nothing; it regenerates into a temporary folder and exits 1 if any output differs from the delivered
one or a claim of `claims.toml` no longer holds.
"""
from __future__ import annotations

import argparse
import hashlib
import os
import pathlib
import sys
import tomllib
from importlib.metadata import version

HERE = pathlib.Path(__file__).resolve().parent


def sha256(path: pathlib.Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def check_pins(data: pathlib.Path, pins: dict) -> list[str]:
    problems = []
    for rel, digest in pins["data"]["sha256"].items():
        path = data / rel
        if not path.is_file():
            problems.append(f"{rel}: missing in {data}")
        elif sha256(path) != digest:
            problems.append(f"{rel}: sha256 differs from pins.toml")
    for package, wanted in pins["packages"].items():
        if version(package) != wanted:
            problems.append(f"{package} {version(package)} installed, pins.toml says {wanted}")
    return problems


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[1])
    ap.add_argument("--data", required=True, help="the Study 2 confirmatory folder")
    ap.add_argument("--check", action="store_true", help="compare with the delivered results; write nothing")
    args = ap.parse_args()
    pins = tomllib.loads((HERE / "pins.toml").read_text(encoding="utf-8"))
    data = pathlib.Path(args.data).resolve()
    problems = check_pins(data, pins)
    if problems:
        print("refused: the inputs are not the pinned ones", *problems, sep="\n  ", file=sys.stderr)
        return 3
    os.environ["SOURCE_DATE_EPOCH"] = str(pins["data"]["source_date_epoch"])
    from tsbench_explore.bom import main as bom
    from tsbench_explore.cli import main as explore
    from tsbench_explore.drawings import main as drawings
    from tsbench_explore.lineage import main as lineage

    results = HERE / "results"
    argv = ["--data", str(data), "--out", str(results), "--claims", str(HERE / "claims.toml")]
    chain = ["--results", str(results), "--claims", str(HERE / "claims.toml"), "--out", str(HERE)]
    parts = ["--results", str(results), "--out", str(HERE), "--data", str(data)]
    design = ["--out", str(results / "drawings")]
    if args.check:
        return max(explore(["check", "all", *argv]), drawings([*design, "--check"]), lineage([*chain, "--check"]),
                   bom([*parts, "--check"]))
    code = max(explore(["run", "all", *argv]), drawings(design), lineage(chain), bom(parts))
    files = sorted(p for p in results.rglob("*") if p.is_file() and p.name != "checksums.sha256")
    (results / "checksums.sha256").write_text(
        "".join(f"{sha256(p)}  {p.relative_to(results).as_posix()}\n" for p in files), encoding="utf-8")
    return code


if __name__ == "__main__":
    sys.exit(main())
