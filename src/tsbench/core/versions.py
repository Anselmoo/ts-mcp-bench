"""The version lock of the harness: `tools/expected-versions.txt` and the frozen claude CLI.

`tools/expected-versions.txt` holds `key value` lines: `claude` (the version string's first word), `claude_sha256`
(sha256 of the resolved claude binary), `python` and `tanabesugano`. `tsbench doctor` reports drift from it as a FAIL
and a real `tsbench run` refuses to start when the claude it would use is not the recorded one, whatever the split
(a dry run uses the fake claude and is not checked).

The claude binary is `$TSBENCH_CLAUDE` when that is set (a frozen copy outside the auto-updated install), else `claude`
on the PATH. A native install points `~/.local/bin/claude` at `~/.local/share/claude/versions/<version>` and moves the
link on every update, so the PATH lookup alone does not freeze anything; the version and sha256 checks do.
"""
from __future__ import annotations

import hashlib
import os
import pathlib
import shutil

REPO_ROOT = pathlib.Path(__file__).resolve().parents[3]
EXPECTED_FILE = REPO_ROOT / "tools" / "expected-versions.txt"
CLAUDE_ENV = "TSBENCH_CLAUDE"

__all__ = ["CLAUDE_ENV", "EXPECTED_FILE", "claude_binary", "claude_drift", "file_sha256", "load_expected",
           "parse_expected"]


def parse_expected(text: str) -> dict[str, str]:
    """`key value   # comment` lines -> {key: value}."""
    out: dict[str, str] = {}
    for line in text.splitlines():
        parts = line.split("#", 1)[0].split()
        if len(parts) >= 2:
            out[parts[0]] = parts[1]
    return out


def load_expected(path: pathlib.Path = EXPECTED_FILE) -> dict[str, str]:
    try:
        return parse_expected(path.read_text(encoding="utf-8"))
    except OSError:
        return {}


def claude_binary(env=None) -> str | None:
    """The absolute path of the claude CLI the harness uses: `$TSBENCH_CLAUDE` (must be an executable file, else None)
    or `claude` on the PATH of `env`; None when there is none."""
    env = os.environ if env is None else env
    pinned = env.get(CLAUDE_ENV)
    if pinned:
        p = pathlib.Path(pinned).expanduser()
        return str(p.absolute()) if p.is_file() and os.access(p, os.X_OK) else None
    found = shutil.which("claude", path=env.get("PATH"))
    return os.path.abspath(found) if found else None


def file_sha256(path: str | os.PathLike) -> str | None:
    """sha256 of the file a path resolves to (a symlink is followed); None when it cannot be read."""
    h = hashlib.sha256()
    try:
        with open(os.path.realpath(path), "rb") as fh:
            for chunk in iter(lambda: fh.read(1 << 20), b""):
                h.update(chunk)
    except OSError:
        return None
    return h.hexdigest()


def claude_drift(version: str | None, binary: str | None, expected: dict[str, str]) -> list[str]:
    """How the claude CLI differs from the lock: [] when its version's first word equals `claude` and the sha256 of
    its binary equals `claude_sha256` (each only when the lock has the key)."""
    problems: list[str] = []
    want_v, want_sha = expected.get("claude"), expected.get("claude_sha256")
    if want_v and (not version or version.split()[0] != want_v):
        problems.append(f"claude version {version!r}, the lock has {want_v}")
    if want_sha:
        have = file_sha256(binary) if binary else None
        if have != want_sha:
            problems.append(f"claude binary sha256 {(have or 'unreadable')[:12]}, the lock has {want_sha[:12]}")
    return problems
