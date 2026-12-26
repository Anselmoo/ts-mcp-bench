"""`python -m tsbench_explore.cli`: run the exploratory analyses, or check a delivered folder against a fresh run.

    python -m tsbench_explore.cli run <analysis|all> --data DIR --out DIR [--claims FILE] [--jobs N]
    python -m tsbench_explore.cli check --data DIR --out DIR [--claims FILE] [--jobs N]

`run` writes `<out>/<analysis>/` and, with --claims, `<out>/claims-report.json`. `check` runs every analysis into a
temporary folder, compares each output's sha256, the data read and the simulation calls with the delivered
`<out>/<analysis>/provenance.json`, evaluates the claims, writes nothing into `--out` and exits 1 on any difference.
`--out` must not lie inside `--data`.
"""
from __future__ import annotations

import argparse
import importlib
import json
import pathlib
import sys
import tempfile
from concurrent.futures import ProcessPoolExecutor
from itertools import repeat
from multiprocessing import get_context

from tsbench_explore import ANALYSES, simulate
from tsbench_explore.data import load
from tsbench_explore.record import check_claims, write

__all__ = ["main"]


def _analyses(name: str) -> list[str]:
    if name == "all":
        return list(ANALYSES)
    if name not in ANALYSES:
        raise SystemExit(f"unknown analysis {name!r}; known: {', '.join(ANALYSES)}, all")
    return [name]


def _build_one(name: str, data: pathlib.Path, out: pathlib.Path) -> dict:
    study = load(data)
    simulate.reset()                                     # a worker process runs several analyses
    module, func = ANALYSES[name].split(":")
    return write(getattr(importlib.import_module(module), func)(study), study, out)


def build(names: list[str], data: pathlib.Path, out: pathlib.Path, jobs: int = 1) -> dict[str, dict]:
    """Run the analyses, up to `jobs` at a time in processes of their own; none reads another one's output."""
    provenance = {}
    with ProcessPoolExecutor(max_workers=min(jobs, len(names)), mp_context=get_context("spawn")) as pool:
        done = pool.map(_build_one, names, repeat(data), repeat(out))
        for name, prov in zip(names, done, strict=True):
            provenance[name] = prov
            print(f"{name}: {len(prov['outputs_sha256'])} files in {out / name}")
    return provenance


def _report(claims: pathlib.Path | None, out: pathlib.Path) -> list[dict]:
    if claims is None:
        return []
    report = check_claims(claims, out)
    failed = [c for c in report if not c["ok"]]
    print(f"claims: {len(report) - len(failed)} of {len(report)} hold")
    for c in failed:
        print(f"  FAIL {c['id']}: printed {c.get('printed')!r}, data {c.get('rendered', c.get('error'))!r}")
    return report


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m tsbench_explore.cli",
                                 description="Run the exploratory Study 2 analyses, or check a delivered folder.")
    ap.add_argument("action", choices=["run", "check"])
    ap.add_argument("analysis", nargs="?", default="all")
    ap.add_argument("--data", required=True, help="the Study 2 confirmatory folder (read only)")
    ap.add_argument("--out", required=True, help="delivery folder of the results")
    ap.add_argument("--claims", default=None, help="claims.toml to check against the tables")
    ap.add_argument("--jobs", type=int, default=4, help="analyses run at the same time (default 4)")
    args = ap.parse_args(argv)
    data, out = pathlib.Path(args.data).resolve(), pathlib.Path(args.out).resolve()
    if out == data or data in out.parents:
        raise SystemExit("--out must not lie inside --data (run folders stay read only)")
    claims = pathlib.Path(args.claims).resolve() if args.claims else None
    names = _analyses(args.analysis)
    if args.action == "run":
        build(names, data, out, args.jobs)
        report = _report(claims, out)
        if claims is not None:
            (out / "claims-report.json").write_text(json.dumps(report, indent=1, ensure_ascii=False) + "\n",
                                                    encoding="utf-8")
        return 1 if any(not c["ok"] for c in report) else 0
    with tempfile.TemporaryDirectory() as tmp:
        fresh = build(names, data, pathlib.Path(tmp), args.jobs)
        diffs = []
        for name, prov in fresh.items():
            path = out / name / "provenance.json"
            if not path.is_file():
                diffs.append(f"{name}: no delivered provenance.json")
                continue
            record = json.loads(path.read_text(encoding="utf-8"))
            delivered = record["outputs_sha256"]
            if record.get("simulation_calls") != prov["simulation_calls"]:
                diffs.append(f"{name}: other simulation calls than delivered")
            if record["data"] != prov["data"]:
                diffs.append(f"{name}: other data read than delivered")
            for file, digest in sorted(prov["outputs_sha256"].items()):
                if delivered.get(file) != digest:
                    diffs.append(f"{name}/{file}: differs from the delivered file")
            on_disk = {p.name for p in (out / name).iterdir()} - {"provenance.json"}
            diffs += [f"{name}/{f}: delivered, not produced" for f in sorted(on_disk - set(prov["outputs_sha256"]))]
        report = _report(claims, pathlib.Path(tmp))
    for d in diffs:
        print(f"  DIFF {d}")
    print(f"outputs: {'identical' if not diffs else f'{len(diffs)} differences'}")
    return 1 if diffs or any(not c["ok"] for c in report) else 0


if __name__ == "__main__":
    sys.exit(main())
