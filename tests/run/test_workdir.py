"""The working folder of a run (Study 2, H-0c, H-0g, H-B1, H-B2, H-C5): its own cwd with a `tmp/` that TMPDIR, TEMP, TMP
and CLAUDE_CODE_TMPDIR name and that the run sees as `/tmp`; an archive with its sha256 after the run; a named outcome
for every run; the per-run sandbox settings; the MCP server's stderr in the folder.

No model call: the commands are small Python scripts, the fake claude, bubblewrap and the local MCP server.
"""
from __future__ import annotations

import json
import pathlib
import subprocess
import sys
import tarfile

import pytest

from tsbench import conditions
from tsbench.conditions import sandbox
from tsbench.core import workdir
from tsbench.run import runner

INIT = {"type": "system", "subtype": "init", "tools": ["StructuredOutput"], "mcp_servers": [], "model": "m"}
RESULT = {"type": "result", "subtype": "success", "is_error": False, "result": "ok", "total_cost_usd": 0}
HAS_BWRAP = workdir.bwrap_usable()


@pytest.fixture
def var_tmp_base(monkeypatch, tmp_path):
    """A run base outside /tmp: with the private /tmp the bind would hide a base below the host's /tmp."""
    import shutil

    base = pathlib.Path("/var/tmp") / f"tsbench-test-{tmp_path.name}"
    monkeypatch.setenv("TSBENCH_RUN_BASE", str(base))
    yield base
    shutil.rmtree(base, ignore_errors=True)


def run_code(tmp_path, code: str, **kw):
    return runner.execute([sys.executable, "-c", code], "", {"PATH": "/usr/bin:/bin"}, tmp_path / "t.jsonl",
                          conditions.get("A"), "m", timeout_s=kw.pop("timeout_s", 30), **kw)


def members(archive: pathlib.Path) -> list[str]:
    with tarfile.open(archive) as tar:
        return sorted(tar.getnames())


# ------------------------------------------------------------------ the folder, its tmp/ and the archive
def test_a_run_gets_its_own_tmp_in_tmpdir_temp_tmp_and_claude_code_tmpdir(tmp_path):
    """Observed red against commit e0c4bf6 (with only core/workdir.py added): AssertionError: assert
    (PosixPath('/tmp') == PosixPath('/var/tmp/tsbench/runs')), the cwd was a mkdtemp below the shared tmp."""
    code = ("import os, json; print(json.dumps({**" + repr(INIT) + ", 'cwd': os.getcwd(), 'tmp': {k: "
            "os.environ.get(k) for k in ('TMPDIR', 'TEMP', 'TMP', 'CLAUDE_CODE_TMPDIR')}}))")
    out = run_code(tmp_path, code)
    cwd = pathlib.Path(out.init["cwd"])
    assert cwd.parent == workdir.runs_root() and cwd.name.startswith(workdir.RUN_PREFIX)
    assert out.init["tmp"] == dict.fromkeys(workdir.TMP_VARS, str(cwd / "tmp"))


def test_the_folder_is_archived_with_its_sha256_and_then_removed(tmp_path):
    """Observed red against commit e0c4bf6 (with only core/workdir.py added): AttributeError: 'Outcome' object
    has no attribute 'workdir'."""
    code = ("import os, json, pathlib; pathlib.Path('a.py').write_text('x'); "
            "pathlib.Path(os.environ['TMPDIR'], 'b.npy').write_text('y'); print(json.dumps(" + repr(INIT) + "))")
    out = run_code(tmp_path, code)
    info = out.workdir
    archive = tmp_path / "t.workdir.tar.gz"
    assert info["path"] == archive.name and archive.is_file()
    assert info["sha256"] == runner.sha256_file(archive) and info["files"] == 2 and info["removed"] is True
    assert members(archive) == ["a.py", "tmp", "tmp/b.npy"]


@pytest.mark.parametrize("kind,code,kw", [
    ("result", f"import json; print(json.dumps({INIT!r})); print(json.dumps({RESULT!r}))", {}),
    ("no_result", f"import json; print(json.dumps({INIT!r}))", {}),
    ("timeout", f"import json, time; print(json.dumps({INIT!r}), flush=True); time.sleep(60)", {"timeout_s": 1}),
    ("init_abort", "print('{\"type\": \"assistant\"}')", {}),
    ("api_error", "import json; print(json.dumps(" + repr(INIT) + ")); print(json.dumps(" + repr({
        **RESULT, "is_error": True, "api_error_status": 529, "result": "API Error: overloaded"}) + "))", {}),
])
def test_every_outcome_has_its_name_and_an_archive(tmp_path, kind, code, kw):
    """H-0c: result, no_result, timeout, init_abort, api_error (spawn_failed below), each with an archive.
    Observed red against commit e0c4bf6 (with only core/workdir.py added): AttributeError: 'Outcome' object
    has no attribute 'kind'."""
    out = run_code(tmp_path, code, **kw)
    assert out.kind == kind and runner.outcome_of(out) == kind
    assert (tmp_path / "t.workdir.tar.gz").is_file() and out.workdir["removed"] is True


def test_a_binary_that_cannot_start_is_spawn_failed_and_still_archived(tmp_path):
    out = runner.execute([str(tmp_path / "no-such-claude")], "", {"PATH": "/usr/bin"}, tmp_path / "t.jsonl",
                         conditions.get("A"), "m", timeout_s=30)
    assert out.kind == "spawn_failed" and (tmp_path / "t.workdir.tar.gz").is_file()


def test_a_given_folder_is_made_empty_again_for_each_attempt(tmp_path):
    """A retried run keeps its folder path (the per-run settings name it) but starts with an empty folder.
    Observed red against commit e0c4bf6 (with only core/workdir.py added): AttributeError: 'Outcome' object
    has no attribute 'kind'.
    Observed red against commit e0c4bf6 (with only core/workdir.py added): TypeError: execute() got an
    unexpected keyword argument 'workdir'."""
    wd = workdir.new_workdir()
    (wd / "left-over.txt").write_text("x", encoding="utf-8")
    code = "import os, json; print(json.dumps({**" + repr(INIT) + ", 'ls': sorted(os.listdir('.'))}))"
    out = run_code(tmp_path, code, workdir=wd)
    assert out.init["ls"] == ["tmp"] and not wd.exists()


def test_an_attempt_set_aside_takes_its_archive_along(tmp_path):
    """Observed red against commit e0c4bf6 (with only core/workdir.py added): FileNotFoundError: ...
    T-k1.attempt1.workdir.tar.gz (the archive was not moved aside)."""
    tp = tmp_path / "m" / "A" / "medium" / "T-k1.jsonl"
    tp.parent.mkdir(parents=True)
    tp.write_text("{}\n", encoding="utf-8")
    workdir.archive_path_of(tp).write_bytes(b"archive")
    assert runner.set_attempt_aside(tp) == 1
    assert (tp.parent / "T-k1.attempt1.workdir.tar.gz").read_bytes() == b"archive"
    assert not workdir.archive_path_of(tp).exists()


def test_archive_skips_what_it_cannot_read_and_never_follows_a_link(tmp_path):
    wd = tmp_path / "wd"
    wd.mkdir()
    (wd / "ok.txt").write_text("x", encoding="utf-8")
    (wd / "link").symlink_to("/etc/hostname")
    secret = wd / "unreadable.txt"
    secret.write_text("x", encoding="utf-8")
    secret.chmod(0)
    try:
        info = workdir.archive_workdir(wd, tmp_path / "a.tar.gz")
    finally:
        secret.chmod(0o600)
    with tarfile.open(tmp_path / "a.tar.gz") as tar:
        assert tar.getmember("link").issym()
    import os

    if os.geteuid() != 0:  # root reads any file
        assert info["skipped"] == ["unreadable.txt: PermissionError"]


# ------------------------------------------------------------------ the private /tmp (bubblewrap)
@pytest.mark.skipif(not HAS_BWRAP, reason="bubblewrap cannot create a user namespace here")
def test_with_bubblewrap_the_run_sees_its_tmp_as_tmp_and_the_file_lands_in_the_archive(tmp_path, var_tmp_base):
    """H-B1/H-B2: a write to /tmp lands in the run's own folder, and the host /tmp is not visible.
    Observed red against commit e0c4bf6 (with only core/workdir.py added): TypeError: execute() got an
    unexpected keyword argument 'bwrap'.
    Observed red against commit e0c4bf6 (with only core/workdir.py added): ImportError: cannot import name
    'workdir' from 'tsbench.core' (the module is new; this test covers it alone)."""
    code = ("import os, json, pathlib; pathlib.Path('/tmp/scratch.py').write_text('x'); "
            "print(json.dumps({**" + repr(INIT) + ", 'tmp': sorted(os.listdir('/tmp'))}))")
    out = run_code(tmp_path, code, bwrap=workdir.bwrap_path())
    assert out.init["tmp"] == ["scratch.py"]  # nothing of the host's /tmp
    assert "tmp/scratch.py" in members(tmp_path / "t.workdir.tar.gz") and out.workdir["private_tmp"] is True


@pytest.mark.skipif(not HAS_BWRAP, reason="bubblewrap cannot create a user namespace here")
def test_a_dry_run_with_the_private_tmp_archives_what_the_fake_writes(tmp_path, monkeypatch, var_tmp_base):
    """Dry run: FAKE_WRITE_HOOK writes into the cwd and $TMPDIR and names the B tool call `bash`; both files are in the
    archive and the sidecar names the outcome.
    Observed red against commit e0c4bf6 (with only core/workdir.py added): KeyError: 'outcome'."""
    monkeypatch.setenv("TSBENCH_DRY_PRIVATE_TMP", "1")
    monkeypatch.setenv("FAKE_WRITE_HOOK", "1")
    out = var_tmp_base / "out"  # not below the host /tmp, which the private /tmp hides
    rc = runner.main(["--split", "pilot", "--models", "claude-haiku-5-5", "--conditions", "B", "--effort",
                      "medium", "--k", "1", "--budget-usd", "1", "--limit", "1", "--out", str(out), "--dry-run"])
    assert rc == 0
    (meta_path,) = out.glob("*/B/*/*.meta.json")
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    assert meta["outcome"] == "result" and meta["private_tmp"] is True
    archive = meta_path.with_name(meta_path.name.replace(".meta.json", workdir.ARCHIVE_SUFFIX))
    assert meta["workdir_archive"]["sha256"] == runner.sha256_file(archive)
    assert {"fake_cwd.txt", "tmp/fake_tmpdir.txt"} <= set(members(archive))


def test_a_real_session_refuses_a_host_without_bubblewrap(monkeypatch, tmp_path, capsys):
    """Observed red against commit e0c4bf6 (with only core/workdir.py added): AttributeError: module
    'tsbench.run.runner' has no attribute 'workdir_mod' (no private /tmp at all)."""
    claude = tmp_path / "claude"
    claude.write_text("#!/bin/sh\necho '2.1.99 (Claude Code)'\n", encoding="utf-8")
    claude.chmod(0o755)
    monkeypatch.setattr(runner.versions, "load_expected", lambda path=None: {"claude": "2.1.99"})
    monkeypatch.setattr(runner, "find_mcp_command", lambda repo: str(claude))
    monkeypatch.setattr(runner.workdir_mod, "bwrap_path", lambda: None)
    (tmp_path / "home").mkdir()
    with pytest.raises(SystemExit):
        runner.Session.create(dry_run=False, gateway=False, need_b=False,
                              parent_env={"PATH": "/usr/bin", "HOME": str(tmp_path / "home"),
                                          "TSBENCH_CLAUDE": str(claude), "TSMCP_ANTHROPIC_API_KEY": "sk-not-a-key"})
    assert "bubblewrap (bwrap) is missing" in capsys.readouterr().err


# ------------------------------------------------------------------ sandbox settings of one run
def test_the_run_settings_write_only_its_folder_and_tmp_and_hide_the_other_runs():
    """H-B1/H-B2.
    Observed red against commit e0c4bf6 (with only core/workdir.py added): KeyError: 'allowWrite'."""
    session_text = sandbox.settings_text()
    fs = json.loads(session_text)["sandbox"]["filesystem"]
    assert fs["allowWrite"] == [sandbox.WORKDIR_PLACEHOLDER, "/tmp"]
    wd = workdir.runs_root() / "tsbench-run-abc"
    run = json.loads(sandbox.run_settings_text(session_text, wd))["sandbox"]["filesystem"]
    assert run["allowWrite"] == [str(wd), "/tmp"]
    assert str(workdir.runs_root()) in run["denyRead"] and run["allowRead"][-1] == str(wd)
    assert sandbox.WORKDIR_PLACEHOLDER not in json.dumps(run)


def test_the_session_settings_hash_does_not_depend_on_the_run():
    """The plan pin and the probe reuse key stay one value for every run of a session.
    Observed red against commit e0c4bf6 (with only core/workdir.py added): AttributeError: module
    'tsbench.conditions.sandbox' has no attribute 'run_settings_text'."""
    assert sandbox.settings_sha256() == sandbox.settings_sha256()
    text = sandbox.settings_text()
    assert sandbox.run_settings_text(text, "/x/a") != sandbox.run_settings_text(text, "/x/b")


# ------------------------------------------------------------------ the MCP server's stderr (C)
@pytest.mark.skipif(runner.find_mcp_command(runner.REPO_ROOT) is None, reason="tanabesugano-mcp not installed")
def test_the_ts_json_wrapper_writes_the_server_stderr_into_the_run_folder(tmp_path):
    """H-C5: the rendered command starts the real local server; its banner goes to <workdir>/mcp-stderr.log.
    Observed red against commit e0c4bf6 (with only core/workdir.py added): TypeError: render_ts_json() got
    an unexpected keyword argument 'stderr_log'."""
    log = tmp_path / workdir.MCP_STDERR_NAME
    command = runner.find_mcp_command(runner.REPO_ROOT)
    assert command is not None
    cfg = runner.render_ts_json(command, stderr_log=str(log))
    srv = cfg["mcpServers"]["tanabesugano"]
    subprocess.run([srv["command"], *srv["args"]], input=b"", capture_output=True, timeout=120, check=False,
                   env={"PATH": "/usr/bin:/bin", "HOME": str(tmp_path), "MPLCONFIGDIR": str(tmp_path)})
    assert log.is_file() and log.stat().st_size > 0


def test_run_files_point_the_mcp_wrapper_at_the_run_folder(tmp_path):
    session = runner.Session.create(dry_run=True, gateway=False, need_b=False)
    try:
        wd = workdir.new_workdir()
        files = session.run_files(wd)
        ts = json.loads(files["ts_json_path"].read_text(encoding="utf-8"))
        assert ts["mcpServers"]["tanabesugano"]["args"][-1] == str(wd / workdir.MCP_STDERR_NAME)
        settings = json.loads(files["settings_path"].read_text(encoding="utf-8"))
        assert settings["sandbox"]["filesystem"]["allowWrite"] == [str(wd), "/tmp"]
        assert files["settings_sha256"] != session.settings_sha256
    finally:
        session.close()


# ------------------------------------------------------------------ the manifest lists every run without a result
def test_the_manifest_names_every_run_without_a_result(tmp_path, monkeypatch):
    """H-0c: FAKE_NO_RESULT and FAKE_STOP give no result / a result; the manifest counts the outcomes and lists the
    runs without a result by name.
    Observed red against commit e0c4bf6 (with only core/workdir.py added): AttributeError: 'Session' object
    has no attribute 'run_files'.
    Observed red against commit e0c4bf6 (with only core/workdir.py added): KeyError: 'outcomes'."""
    monkeypatch.setenv("FAKE_NO_RESULT", "1")
    monkeypatch.setenv("TSBENCH_API_ERROR_STOP_AFTER", "0")
    out = tmp_path / "runs"
    rc = runner.main(["--split", "pilot", "--models", "claude-haiku-5-5", "--conditions", "A", "--effort", "medium",
                      "--k", "1", "--budget-usd", "1", "--limit", "2", "--out", str(out), "--dry-run"])
    assert rc == runner.EX_TEMPFAIL  # nothing was answered
    m = json.loads((out / "MANIFEST.json").read_text(encoding="utf-8"))
    assert m["outcomes"] == {"no_result": 2} and m["sidecars"] == 2
    assert [r["outcome"] for r in m["runs_without_result"]] == ["no_result", "no_result"]
    assert all(r["run_id"].startswith("claude-haiku-5-5/A/medium/") for r in m["runs_without_result"])
    readme = (out / "README.md").read_text(encoding="utf-8")
    assert "- outcomes of the 2 runs with a sidecar: no_result 2" in readme
    assert all(f"  - without result: `{r['run_id']}` (no_result)" in readme for r in m["runs_without_result"])


def test_settings_only_prints_the_settings_of_one_run(tmp_path, capsys):
    """The settings of one run: `tsbench env sandbox --settings-only --workdir DIR`. Observed red against commit
    af358e6: SystemExit: 2 (unrecognized arguments: --workdir)."""
    from tsbench.run import sandbox_probe

    wd = workdir.runs_root() / "tsbench-run-example"
    assert sandbox_probe.main(["--settings-only", "--workdir", str(wd)]) == 0
    fs = json.loads(capsys.readouterr().out)["sandbox"]["filesystem"]
    assert fs["allowWrite"] == [str(wd), "/tmp"] and fs["allowRead"][-1] == str(wd)
    assert str(workdir.runs_root()) in fs["denyRead"]
    assert sandbox_probe.main(["--settings-only"]) == 0
    assert sandbox.WORKDIR_PLACEHOLDER in capsys.readouterr().out


# ------------------------------------------------------------------ paths the private /tmp would hide
def test_hidden_by_private_tmp_names_the_paths_below_the_host_tmp(tmp_path, monkeypatch):
    """Found in a dry run: a FAKE_429_STATE file below the host /tmp was invisible to the fake claude under the
    private /tmp. Observed red against cc9bfb2: AttributeError: module 'tsbench.core.workdir' has no attribute
    'hidden_by_private_tmp'."""
    monkeypatch.setattr(workdir, "HOST_TMP", str(tmp_path / "tmp"))
    (tmp_path / "tmp" / "x").mkdir(parents=True)
    assert workdir.hidden_by_private_tmp({"out": tmp_path / "tmp" / "x", "venv": tmp_path / "v", "none": None}) == [
        f"out {tmp_path / 'tmp' / 'x'}"]


def test_a_run_with_the_private_tmp_refuses_an_out_folder_below_the_host_tmp(tmp_path, monkeypatch, var_tmp_base,
                                                                            capsys):
    """claude reads the system prompt from <out>/system-prompts/: below the host /tmp it would not see the file.
    Observed red against cc9bfb2: Failed: DID NOT RAISE SystemExit (the run went ahead)."""
    if not HAS_BWRAP:
        pytest.skip("bubblewrap cannot create a user namespace here")
    monkeypatch.setenv("TSBENCH_DRY_PRIVATE_TMP", "1")
    monkeypatch.setattr(workdir, "HOST_TMP", str(tmp_path.parent))
    with pytest.raises(SystemExit):
        runner.main(["--split", "pilot", "--models", "claude-haiku-5-5", "--conditions", "A", "--effort", "medium",
                     "--k", "1", "--budget-usd", "1", "--limit", "1", "--out", str(tmp_path / "runs"), "--dry-run"])
    assert "below /tmp, which every run sees replaced by its private /tmp" in capsys.readouterr().err
