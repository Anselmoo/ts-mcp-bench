#!/usr/bin/env python3
"""Get every run of Study 2: join the parts of the archive, unpack it into `runs/study2`, check every file.

    python results/study-2/unpack.py                  # join the parts beside this script, then unpack
    python results/study-2/unpack.py --archive FILE   # unpack an archive in one file
    python results/study-2/unpack.py --pack DIR       # write the archive and its parts from a run folder (needs xz)

Needs Python 3.12 or newer and about 13 GB of free disk. The parts are smaller than 100 MB, the limit of GitHub for
one file; `cat study2-runs.tar.xz.part-*` gives the same archive.
It holds the confirmatory runs, the pilots, the schema and smoke runs and the plans, as recorded except for
placeholders in place of machine paths and the account name (`redact.py`, every change in `REDACTIONS.csv`).
`runs.sha256` holds the sha256 of the archive and of every file in it. Files that exist already are checked, never
overwritten.
"""
from __future__ import annotations

import argparse
import hashlib
import pathlib
import subprocess
import sys
import tarfile
from concurrent.futures import ThreadPoolExecutor

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
RUNS, SUMS = ROOT / "runs" / "study2", HERE / "runs.sha256"
NAME = "study2-runs.tar.xz"
PART_BYTES = 95_000_000


def sha256(path: pathlib.Path) -> str:
    with path.open("rb") as fh:
        return hashlib.file_digest(fh, "sha256").hexdigest()


def sums_of(paths: list[pathlib.Path]) -> list[str]:
    with ThreadPoolExecutor(4) as pool:
        return list(pool.map(sha256, paths))


def files(runs: pathlib.Path) -> list[pathlib.Path]:
    """Everything but the folders `*-sync*`: working copies and logs of the data transfer, no runs of their own."""
    return sorted(p for p in runs.rglob("*") if p.is_file() and p.name != ".DS_Store"
                  and "-sync" not in p.relative_to(runs).parts[0])


def differing(wanted: dict[str, str]) -> list[str]:
    """Listed files that are missing or changed."""
    paths = [ROOT / name for name in wanted]
    there = [p for p in paths if p.is_file()]
    got = dict(zip(there, sums_of(there), strict=True))
    return [name for name, p in zip(wanted, paths, strict=True) if got.get(p) != wanted[name]]


def plain(info: tarfile.TarInfo) -> tarfile.TarInfo:
    """No owner, no time: the same files give the same archive."""
    info.uid = info.gid = info.mtime = 0
    info.uname = info.gname = ""
    info.mode = 0o644
    return info


def parts() -> list[pathlib.Path]:
    return sorted(HERE.glob(f"{NAME}.part-[0-9][0-9]"))


def split(archive: pathlib.Path) -> None:
    for old in parts():
        old.unlink()
    with archive.open("rb") as fh:
        for i, chunk in enumerate(iter(lambda: fh.read(PART_BYTES), b"")):
            (HERE / f"{NAME}.part-{i:02d}").write_bytes(chunk)


def join(archive: pathlib.Path) -> None:
    with archive.open("wb") as out:
        for part in parts():
            out.write(part.read_bytes())


def pack(archive: pathlib.Path, runs: pathlib.Path) -> int:
    """Pack `runs` under the names it gets when it is unpacked."""
    paths = files(runs)
    names = [(RUNS / p.relative_to(runs)).relative_to(ROOT).as_posix() for p in paths]
    with archive.open("wb") as out, subprocess.Popen(["xz", "-6", "-T4", "-c"], stdin=subprocess.PIPE,
                                                     stdout=out) as xz:
        with tarfile.open(fileobj=xz.stdin, mode="w|") as tar:
            for p, name in zip(paths, names, strict=True):
                tar.add(p, name, filter=plain)
        xz.stdin.close()
    if xz.returncode:
        return 1
    split(archive)
    lines = zip(sums_of([archive, *paths]), [NAME, *names], strict=True)
    SUMS.write_text("".join(f"{digest}  {name}\n" for digest, name in lines), encoding="utf-8")
    print(f"{len(paths)} files, {sum(p.stat().st_size for p in paths) / 1e9:.1f} GB, in {archive.name}, "
          f"{archive.stat().st_size / 1e9:.2f} GB")
    return 0


def unpack(archive: pathlib.Path, joined: bool) -> int:
    lines = SUMS.read_text(encoding="utf-8").splitlines()
    wanted = {name: digest for digest, name in (line.split("  ", 1) for line in lines)}
    expected = wanted.pop(NAME)
    if RUNS.exists():
        bad = differing(wanted)
        print(f"{RUNS} exists; " + (f"{len(bad)} files are missing or differ, for example {bad[0]}. Move the folder "
                                    "away and run this again." if bad else f"all {len(wanted)} files are there"))
        return 1 if bad else 0
    if joined:
        join(archive)
    if sha256(archive) != expected:
        print(f"{archive}: sha256 differs from {SUMS.name}; get the parts again", file=sys.stderr)
        return 1
    with tarfile.open(archive) as tar:
        tar.extractall(ROOT, filter="data")
    if joined:
        archive.unlink()
    bad = differing(wanted)
    print(f"{len(bad)} files differ, for example {bad[0]}" if bad else f"{len(wanted)} files unpacked into {RUNS}")
    return 1 if bad else 0


def main() -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    ap.add_argument("--archive", type=pathlib.Path, help=f"path of {NAME} (default: the parts beside this script)")
    ap.add_argument("--pack", type=pathlib.Path, metavar="DIR", help="write archive, parts and runs.sha256 from DIR")
    a = ap.parse_args()
    archive = a.archive or HERE / NAME
    return pack(archive, a.pack) if a.pack else unpack(archive, joined=a.archive is None)


if __name__ == "__main__":
    sys.exit(main())
