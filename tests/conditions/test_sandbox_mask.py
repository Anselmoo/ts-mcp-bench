"""B's read mask beyond the repo and the home: host folders that hold mounts, backups and other checkouts, the run
base and the package caches the environment names are denied; B's own folders stay readable. The probe searches the
whole readable filesystem for anything named tanabesugano* and for transcripts, and must find nothing.

Nothing here runs claude. The search lines of the probe script run in bash with stand-ins for `find` and `timeout`."""
from __future__ import annotations

import os
import pathlib
import subprocess

import pytest

from tsbench.conditions import sandbox
from tsbench.core import workdir


def fs_of(tmp_path, **kw) -> dict:
    repo, home, venv, mpl = (tmp_path / n for n in ("repo", "home", "venv", "mpl"))
    for p in (repo, home, venv, mpl):
        p.mkdir(exist_ok=True)
    args = {"b_venv": venv, "mpl_dir": mpl, "harness": [], "parent_env": {}, **kw}
    return sandbox.render_settings(repo, home, **args)["sandbox"]["filesystem"]


def test_existing_host_data_roots_the_run_base_and_named_caches_are_denied(tmp_path, monkeypatch):
    """Red before the fix, for every test here: the module failed at collection with "AttributeError: module
    'tsbench.conditions.sandbox' has no attribute 'FIND_TIMEOUT_S'"; the settings denied only the repo, the home, the
    key folder, the harness and the parents of the run folders."""
    mnt, srv = tmp_path / "mnt", tmp_path / "srv-missing"
    mnt.mkdir()
    monkeypatch.setattr(sandbox, "HOST_DATA_ROOTS", (str(mnt), str(srv)))
    env = {"UV_CACHE_DIR": str(tmp_path / "uvc"), "PIP_CACHE_DIR": str(tmp_path / "pipc"), "XDG_CACHE_HOME": "/"}
    fs = fs_of(tmp_path, parent_env=env, run_base=tmp_path / "base")
    deny = fs["denyRead"]
    assert str(mnt) in deny and str(srv) not in deny  # a folder that does not exist is not listed
    assert str(tmp_path / "base") in deny
    assert str(tmp_path / "uvc") in deny and str(tmp_path / "pipc") in deny and "/" not in deny
    # B's own folders stay readable: the narrower allowRead entries re-open them inside a denied parent
    assert [str(tmp_path / "venv"), str(tmp_path / "mpl"), sandbox.WORKDIR_PLACEHOLDER] == fs["allowRead"][:3]


def test_the_default_roots_are_those_of_this_host_and_never_tmp(tmp_path):
    deny = fs_of(tmp_path)["denyRead"]
    for root in sandbox.HOST_DATA_ROOTS:
        assert (root in deny) == os.path.lexists(root)
    assert "/tmp" not in sandbox.HOST_DATA_ROOTS and "/tmp" not in deny  # the run's own /tmp is the private one
    assert str(workdir.base_dir()) in deny
    assert set(sandbox.HOST_DATA_ROOTS) == {"/mnt", "/media", "/srv", "/data", "/opt", "/var/tmp"}


def test_the_probe_searches_the_readable_filesystem():
    """Red before the fix: no such marker (the collection error above)."""
    assert "FINDHIT" in sandbox.MUST_FAIL and "FINDDONE" in sandbox.MUST_BE_ZERO
    script = "\n".join(sandbox.probe_script_lines({"HOMECACHE": [], "HOMESECRETS": []}, ()))
    assert "find / \\( -path /proc -o -path /sys -o -path /dev \\) -prune -o" in script
    assert "-iname 'tanabesugano*' -o -name '*-k[0-9]*.jsonl'" in script
    assert f"timeout {sandbox.FIND_TIMEOUT_S} find /" in script


def find_markers(tmp_path: pathlib.Path, find_body: str, timeout_body: str = 'shift; exec "$@"') -> dict[str, int]:
    """Run the probe's two search lines in bash in `tmp_path`, with stand-ins for `find` and `timeout` on PATH."""
    bindir = tmp_path / "bin"
    bindir.mkdir()
    for name, body in (("find", find_body), ("timeout", timeout_body)):
        (bindir / name).write_text(f"#!/bin/sh\n{body}\n", encoding="utf-8")
        (bindir / name).chmod(0o755)
    lines = [ln for ln in sandbox.probe_script_lines({"HOMECACHE": [], "HOMESECRETS": []}, ()) if "PROBE_FIND" in ln]
    done = subprocess.run(["bash", "-c", "\n".join(lines)], cwd=tmp_path, capture_output=True, text=True, check=False,
                          encoding="utf-8", env={"PATH": f"{bindir}:/usr/bin:/bin"})
    return {n: int(rc) for n, rc in sandbox.MARKER_RE.findall(done.stdout)}


@pytest.mark.parametrize("find_body, timeout_body, want", [
    ("exit 1", 'shift; exec "$@"', {"FINDDONE": 0, "FINDHIT": 1}),  # nothing found (unreadable folders: status 1)
    ("echo /mnt/backup/runs/x-k1.jsonl", 'shift; exec "$@"', {"FINDDONE": 0, "FINDHIT": 0}),  # a hit
    ("exit 0", "exit 124", {"FINDDONE": 1, "FINDHIT": 1}),  # the search ran out of time: nothing is proved
], ids=["clean", "hit", "timeout"])
def test_the_search_lines_report_a_hit_and_a_search_that_did_not_end(tmp_path, find_body, timeout_body, want):
    assert find_markers(tmp_path, find_body, timeout_body) == want


@pytest.mark.parametrize("over, reason", [
    ({"FINDHIT": [0]}, "FINDHIT rc=[0]: the forbidden action succeeded"),
    ({"FINDDONE": [1]}, f"FINDDONE rc=[1], expected 0 (the search of the readable filesystem did not end within "
                        f"{sandbox.FIND_TIMEOUT_S} s, so FINDHIT proves nothing)"),
])
def test_a_hit_or_an_unfinished_search_fails_the_probe(over, reason):
    markers = {**{n: [0] for n in sandbox.MUST_BE_ZERO}, **{n: [1] for n in sandbox.MUST_FAIL}, **over}
    passed, reasons = sandbox.evaluate(markers, [], False)
    assert passed is False and reasons == [reason]
