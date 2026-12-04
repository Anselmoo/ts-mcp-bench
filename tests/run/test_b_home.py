"""Condition B's HOME: writable, and kept from one Bash command to the next for the whole run.

The claude CLI runs each Bash command of B under bubblewrap with every denyRead folder behind an empty tmpfs and the
narrower allowRead / allowWrite folders bound back. These tests emulate that mask with plain bwrap, from the run's
own rendered settings, and run two separate commands: one writes a file to ~, the next reads it back.
"""
from __future__ import annotations

import shutil
import subprocess
import sys
import tarfile

import pytest

from tsbench import conditions
from tsbench.conditions import sandbox
from tsbench.core import workdir as workdir_mod
from tsbench.run import runner

BWRAP = shutil.which("bwrap")

DRIVER = r'''
import json, os, pathlib, subprocess, sys
settings = json.loads(pathlib.Path(sys.argv[1]).read_text(encoding="utf-8"))["sandbox"]["filesystem"]
deny = sorted({d for d in settings["denyRead"] if os.path.isdir(d)}, key=lambda d: d.count("/"))
opened = [a for a in settings["allowRead"] + settings["allowWrite"]
          if os.path.isdir(a) and any(a.startswith(d.rstrip("/") + "/") for d in deny)]
def run(cmd):
    argv = ["bwrap", "--dev-bind", "/", "/"]
    for d in deny:
        argv += ["--tmpfs", d]
    for a in sorted(set(opened), key=lambda a: a.count("/")):
        argv += ["--bind", a, a]
    return subprocess.run(argv + ["--", "bash", "-c", cmd], env=os.environ, capture_output=True, text=True)
run('echo kept > "$HOME/persist.txt"')
got = run('cat "$HOME/persist.txt"')
pathlib.Path(os.environ["TMPDIR"], "readback.txt").write_text(got.stdout, encoding="utf-8")
'''


def _bwrap_works() -> bool:
    if not BWRAP:
        return False
    return subprocess.run([BWRAP, "--dev-bind", "/", "/", "--", "true"], capture_output=True).returncode == 0


@pytest.mark.skipif(not _bwrap_works(), reason="bubblewrap is not usable here")
def test_b_home_is_writable_and_kept_between_bash_commands(tmp_path):
    """B's isolated HOME lies inside the run's working folder (<workdir>/home), which the sandbox re-opens for reading
    and writing, so a file written to ~ in one Bash command is there in the next and is archived with the run. Before,
    HOME was the session's home below the sessions root, which B's settings deny: the CLI hides it behind a tmpfs, and
    the write was gone in the next command.
    Observed red against 3bee03c: AssertionError: assert '' == 'kept\n'."""
    wd = workdir_mod.new_workdir()
    sessions = workdir_mod.sessions_root()
    session_home = sessions / "tsbench-home-test"
    (session_home / ".claude").mkdir(parents=True, exist_ok=True)
    out = tmp_path / "runs"
    text = sandbox.run_settings_text(
        sandbox.settings_text(tmp_path / "repo", tmp_path / "real-home", b_venv=None, mpl_dir=tmp_path / "mpl",
                              harness=[]), wd, out=out, config_dir=session_home / ".claude")
    settings = tmp_path / "settings.json"
    settings.write_text(text, encoding="utf-8")
    driver = tmp_path / "driver.py"
    driver.write_text(DRIVER, encoding="utf-8")
    env = {"PATH": "/usr/bin:/bin", "HOME": str(session_home), "CLAUDE_CONFIG_DIR": str(session_home / ".claude")}
    transcript = out / "m" / "B" / "medium" / "T-k1.jsonl"
    outcome = runner.execute([sys.executable, str(driver), str(settings)], "", env, transcript, conditions.get("B"),
                             "m", timeout_s=60, workdir=wd)
    with tarfile.open(transcript.parent / outcome.workdir["path"]) as tar:
        names = tar.getnames()
        readback = tar.extractfile("tmp/readback.txt").read().decode("utf-8")
    assert readback == "kept\n"
    assert "home/persist.txt" in names
    shutil.rmtree(session_home, ignore_errors=True)


def test_only_b_gets_a_home_in_its_working_folder(tmp_path, monkeypatch):
    """A and C keep the session's HOME (C's MCP server keeps its caches there); B's is <workdir>/home.
    Observed red against 3bee03c: AssertionError: ('B', '/s/home')."""
    seen = {}

    class Proc:
        def __init__(self, argv, **kw):
            seen[kw["cwd"]] = kw["env"]["HOME"]
            raise OSError("stop here")

    monkeypatch.setattr(runner.subprocess, "Popen", Proc)
    for key in ("A", "B", "C"):
        wd = workdir_mod.new_workdir()
        runner.execute(["x"], "", {"HOME": "/s/home"}, tmp_path / key / "T-k1.jsonl", conditions.get(key), "m",
                       timeout_s=5, workdir=wd)
        got = seen[str(wd)]
        assert got == (str(wd / "home") if key == "B" else "/s/home"), (key, got)
