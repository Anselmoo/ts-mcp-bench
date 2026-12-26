"""The working folder of one run: its own cwd with a `tmp/`, a private `/tmp`, and an archive after the run.

Every run gets a fresh folder `<base>/runs/tsbench-run-XXXXXXXX/` with an empty `tmp/` in it. The claude process (and so
the MCP server of C and the sandboxed Bash of B) runs under an outer bubblewrap that binds that `tmp/` over `/tmp`:

    bwrap --dev-bind / / --bind <workdir>/tmp /tmp --chdir <workdir> --die-with-parent -- claude ...

Nothing else of the file system changes, so `/tmp`, `$TMPDIR`, `$TEMP` and `$TMP` all name the run's own `tmp/`: a file
a model writes there is the run's, other runs and other processes on the host cannot see it, and it lands in the
archive. Claude Code's own sandbox (condition B) then gets `/tmp` in `allowWrite`, which is this private one. The base
lies outside `/tmp` (default `/var/tmp/tsbench`, `$TSBENCH_RUN_BASE` overrides), because the bind hides everything below
the host's `/tmp`; the isolated HOME and the config folder of a session live there too.

After the run the folder is archived (`<run stem>.workdir.tar.gz` next to the transcript, sha256 in the sidecar) and
removed. A real run needs a working bubblewrap; a dry run uses it when `$TSBENCH_DRY_PRIVATE_TMP` is not `0` and
bubblewrap works (the test suite sets `0`; the dry-run demonstration does not).
"""
from __future__ import annotations

import hashlib
import os
import pathlib
import stat
import subprocess
import tarfile
import tempfile

BASE_ENV = "TSBENCH_RUN_BASE"
DEFAULT_BASE = "/var/tmp/tsbench"
DRY_PRIVATE_TMP_ENV = "TSBENCH_DRY_PRIVATE_TMP"
HOST_TMP = "/tmp"  # the folder the bubblewrap bind replaces; the run base must not lie inside it
RUN_PREFIX = "tsbench-run-"
ARCHIVE_SUFFIX = ".workdir.tar.gz"
MCP_STDERR_NAME = "mcp-stderr.log"  # condition C: the MCP server's stderr, written by the ts.json wrapper
TMP_VARS = ("TMPDIR", "TEMP", "TMP", "CLAUDE_CODE_TMPDIR")  # CLAUDE_CODE_TMPDIR: where claude puts its own temp files

__all__ = ["ARCHIVE_SUFFIX", "BASE_ENV", "MCP_STDERR_NAME", "RUN_PREFIX", "TMP_VARS", "archive_path_of",
           "archive_workdir", "base_dir", "bwrap_path", "bwrap_usable", "hidden_by_private_tmp", "new_workdir",
           "private_tmp_prefix", "runs_root", "sessions_root", "tmp_env", "use_private_tmp"]


def base_dir(env=None) -> pathlib.Path:
    """`$TSBENCH_RUN_BASE`, else /var/tmp/tsbench (absolute)."""
    env = os.environ if env is None else env
    return pathlib.Path(env.get(BASE_ENV) or DEFAULT_BASE).expanduser().absolute()


def _private_dir(path: pathlib.Path) -> pathlib.Path:
    path.mkdir(parents=True, exist_ok=True)
    path.chmod(0o700)
    return path


def runs_root(env=None) -> pathlib.Path:
    """The parent of every run's working folder; B's sandbox denies reading it (only the own folder is re-opened)."""
    return base_dir(env) / "runs"


def sessions_root(env=None) -> pathlib.Path:
    """The parent of the isolated HOME and config folder of every session."""
    return base_dir(env) / "sessions"


def new_workdir(env=None) -> pathlib.Path:
    """A fresh, empty working folder (mode 0700) with an empty `tmp/` inside."""
    root = _private_dir(runs_root(env))
    wd = pathlib.Path(tempfile.mkdtemp(prefix=RUN_PREFIX, dir=root))
    (wd / "tmp").mkdir()
    return wd


def tmp_env(workdir: pathlib.Path) -> dict[str, str]:
    """TMPDIR, TEMP, TMP and CLAUDE_CODE_TMPDIR of a run: its own `tmp/`."""
    return dict.fromkeys(TMP_VARS, str(pathlib.Path(workdir) / "tmp"))


BWRAP_CANDIDATES = ("/usr/bin/bwrap", "/bin/bwrap", "/usr/local/bin/bwrap")


def bwrap_path() -> str | None:
    """The system bubblewrap, by fixed path only (a PATH lookup could be redirected)."""
    return next((p for p in BWRAP_CANDIDATES if os.path.isfile(p) and os.access(p, os.X_OK)), None)


def bwrap_usable(bwrap: str | None = None) -> bool:
    """True when an unprivileged `bwrap --dev-bind / / true` runs on this host (user namespaces allowed)."""
    bwrap = bwrap or bwrap_path()
    if not bwrap:
        return False
    try:
        return subprocess.run([bwrap, "--dev-bind", "/", "/", "true"], capture_output=True, timeout=30,
                              check=False).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def use_private_tmp(dry_run: bool, env=None) -> bool:
    """Whether runs get the private /tmp: always for a real run, for a dry run unless `$TSBENCH_DRY_PRIVATE_TMP=0` or
    bubblewrap does not work."""
    env = os.environ if env is None else env
    if dry_run and env.get(DRY_PRIVATE_TMP_ENV) == "0":
        return False
    return True if not dry_run else bwrap_usable()


def private_tmp_prefix(workdir: pathlib.Path, bwrap: str) -> list[str]:
    """The argv prefix that runs the rest of the command with `<workdir>/tmp` as `/tmp` and `<workdir>` as cwd."""
    wd = str(pathlib.Path(workdir))
    return [bwrap, "--dev-bind", "/", "/", "--bind", f"{wd}/tmp", "/tmp", "--chdir", wd, "--die-with-parent", "--"]


def hidden_by_private_tmp(paths: dict) -> list[str]:
    """`name path` of every given path (None is skipped) that lies below the host's /tmp (HOST_TMP): the bind of the
    private /tmp hides it from claude, the MCP server and B's Bash. Symlinks are resolved."""
    host = pathlib.Path(HOST_TMP).resolve()
    out = []
    for name, path in paths.items():
        if path and pathlib.Path(os.path.realpath(path)).is_relative_to(host):
            out.append(f"{name} {path}")
    return out


def archive_path_of(transcript: pathlib.Path) -> pathlib.Path:
    """`<run stem>.workdir.tar.gz` next to the transcript."""
    transcript = pathlib.Path(transcript)
    return transcript.with_name(transcript.name[: -len(".jsonl")] + ARCHIVE_SUFFIX)


def archive_workdir(workdir: pathlib.Path, dest: pathlib.Path) -> dict:
    """Write every entry below `workdir` into the gzip tar `dest` (paths relative to the folder; symlinks are stored as
    links and never followed; an entry that cannot be read is listed in `skipped`, the rest goes on). Returns
    {path, sha256, bytes, files, skipped}. `path` is the file name of the archive."""
    workdir, dest = pathlib.Path(workdir), pathlib.Path(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    files, skipped = 0, []
    with tarfile.open(dest, "w:gz", format=tarfile.PAX_FORMAT) as tar:
        for root, dirs, names in os.walk(workdir, followlinks=False):
            dirs.sort()
            for name in sorted(dirs) + sorted(names):
                path = pathlib.Path(root) / name
                rel = path.relative_to(workdir).as_posix()
                try:
                    tar.add(path, arcname=rel, recursive=False)
                except OSError as e:
                    skipped.append(f"{rel}: {type(e).__name__}")
                    continue
                try:
                    if stat.S_ISREG(os.lstat(path).st_mode):
                        files += 1
                except OSError:
                    pass
    data = dest.read_bytes()
    return {"path": dest.name, "sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data), "files": files,
            "skipped": skipped}
