"""The version lock and the frozen claude CLI (tsbench.core.versions)."""
from __future__ import annotations

import hashlib
import shutil

from tsbench.core import versions

_REAL_WHICH = shutil.which  # tests/conftest.py blanks shutil.which so that no test finds a real claude


def _exe(path, text="#!/bin/sh\necho '2.1.332 (Claude Code)'\n"):
    path.write_text(text, encoding="utf-8")
    path.chmod(0o755)
    return path


def test_parse_expected_reads_key_value_lines_and_drops_comments():
    assert versions.parse_expected("# c\nclaude 2.1.332  # x\nclaude_sha256 ab\nlonely\n") == {
        "claude": "2.1.332", "claude_sha256": "ab"}


def test_the_lock_records_the_claude_version_and_a_binary_sha256():
    """Observed red against v0.1.0: ImportError: cannot
    import name 'versions' from 'tsbench.core' (the module is new)."""
    lock = versions.load_expected()
    assert lock["claude"] == "2.1.332" and len(lock["claude_sha256"]) == 64 and lock["tanabesugano"] == "2.1.0"


def test_claude_binary_prefers_tsbench_claude(tmp_path, monkeypatch):
    """Observed red against v0.1.0: ImportError:
    cannot import name 'versions' from 'tsbench.core' (the module is new)."""
    monkeypatch.setattr(versions.shutil, "which", _REAL_WHICH)
    frozen = _exe(tmp_path / "claude-frozen")
    other = _exe(tmp_path / "claude")
    assert versions.claude_binary({"TSBENCH_CLAUDE": str(frozen), "PATH": str(tmp_path)}) == str(frozen)
    assert versions.claude_binary({"PATH": str(tmp_path)}) == str(other)


def test_claude_binary_is_none_for_a_tsbench_claude_that_is_not_executable(tmp_path):
    plain = tmp_path / "claude"
    plain.write_text("x", encoding="utf-8")
    assert versions.claude_binary({"TSBENCH_CLAUDE": str(plain), "PATH": ""}) is None
    assert versions.claude_binary({"TSBENCH_CLAUDE": str(tmp_path / "missing"), "PATH": ""}) is None


def test_claude_drift_compares_the_version_and_the_bytes(tmp_path):
    """Observed red against v0.1.0: ImportError: cannot import name 'versions' from 'tsbench.core' (the module is
    new)."""
    exe = _exe(tmp_path / "claude")
    sha = hashlib.sha256(exe.read_bytes()).hexdigest()
    lock = {"claude": "2.1.332", "claude_sha256": sha}
    assert versions.claude_drift("2.1.332 (Claude Code)", str(exe), lock) == []
    assert versions.claude_drift("2.1.333 (Claude Code)", str(exe), lock) == [
        "claude version '2.1.333 (Claude Code)', the lock has 2.1.332"]
    assert versions.claude_drift(None, str(exe), lock) == ["claude version None, the lock has 2.1.332"]
    other = _exe(tmp_path / "claude2", "#!/bin/sh\necho other\n")
    assert versions.claude_drift("2.1.332 (Claude Code)", str(other), lock) == [
        f"claude binary sha256 {hashlib.sha256(other.read_bytes()).hexdigest()[:12]}, the lock has {sha[:12]}"]


def test_claude_drift_follows_a_symlink_to_the_versioned_binary(tmp_path):
    """A native install's ~/.local/bin/claude is a link into versions/<v>; the bytes behind the link count."""
    target = _exe(tmp_path / "2.1.332")
    link = tmp_path / "claude"
    link.symlink_to(target)
    lock = {"claude": "2.1.332", "claude_sha256": hashlib.sha256(target.read_bytes()).hexdigest()}
    assert versions.claude_drift("2.1.332 (Claude Code)", str(link), lock) == []


def test_claude_drift_without_a_lock_is_empty():
    assert versions.claude_drift(None, None, {}) == []
