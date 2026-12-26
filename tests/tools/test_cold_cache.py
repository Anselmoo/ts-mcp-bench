"""Unit tests for tools/cold_cache.py: it drops the page cache of the MCP server's files so that a C run starts cold.

Red before the tool existed: "FileNotFoundError: [Errno 2] No such file or directory: '.../tools/cold_cache.py'".
"""
from __future__ import annotations

import importlib.util
import os
import pathlib
import sys

TOOL = pathlib.Path(__file__).resolve().parents[2] / "tools" / "cold_cache.py"
spec = importlib.util.spec_from_file_location("cold_cache", TOOL)
cc = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = cc
spec.loader.exec_module(cc)


def test_every_regular_file_below_the_folders_is_dropped_and_links_are_not_followed(tmp_path, monkeypatch):
    """Each regular file gets posix_fadvise(DONTNEED) once; a symlink is skipped, a missing folder counts nothing."""
    (tmp_path / "a" / "sub").mkdir(parents=True)
    (tmp_path / "a" / "x.py").write_text("x" * 10, encoding="utf-8")
    (tmp_path / "a" / "sub" / "y.so").write_bytes(b"y" * 5)
    outside = tmp_path / "outside.txt"
    outside.write_text("z" * 100, encoding="utf-8")
    (tmp_path / "a" / "link").symlink_to(outside)
    seen: list[int] = []
    monkeypatch.setattr(cc.os, "posix_fadvise", lambda fd, off, n, advice: seen.append(advice))
    files, size = cc.evict([tmp_path / "a", tmp_path / "missing"])
    assert (files, size) == (2, 15)
    assert seen == [os.POSIX_FADV_DONTNEED] * 2


def test_the_default_folders_are_the_venv_its_python_and_the_matplotlib_cache(tmp_path, monkeypatch):
    """What a C run's server start reads: <repo>/.venv, the installation its python links to and the matplotlib cache
    of the runs (TSBENCH_MPLCONFIGDIR here)."""
    prefix = tmp_path / "py" / "cpython-3.14"
    (prefix / "bin").mkdir(parents=True)
    (prefix / "bin" / "python3.14").write_text("", encoding="utf-8")
    venv = tmp_path / "repo" / ".venv"
    (venv / "bin").mkdir(parents=True)
    (venv / "bin" / "python").symlink_to(prefix / "bin" / "python3.14")
    monkeypatch.setenv("TSBENCH_MPLCONFIGDIR", str(tmp_path / "mpl"))
    assert cc.default_folders(tmp_path / "repo") == [venv, prefix, tmp_path / "mpl"]
