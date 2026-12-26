"""Shared pytest fixtures for the benchmark test suite."""
from __future__ import annotations

import os
import pathlib

import demo_runs
import pytest

from tsbench.conditions.sandbox import CACHE_ENV_VARS
from tsbench.run import runner

_RUN_BASE: str | None = None


def pytest_configure(config):
    """Study 2 working folders (tsbench.core.workdir): every test process and every `tsbench` subprocess it starts uses
    a private run base, never the host's /var/tmp/tsbench, and dry runs go without the bubblewrap /tmp unless a test
    turns it on (TSBENCH_DRY_PRIVATE_TMP)."""
    global _RUN_BASE
    import tempfile

    _RUN_BASE = tempfile.mkdtemp(prefix="tsbench-test-runbase-")
    os.environ["TSBENCH_RUN_BASE"] = _RUN_BASE
    os.environ["TSBENCH_DRY_PRIVATE_TMP"] = "0"


def pytest_unconfigure(config):
    import shutil

    if _RUN_BASE:
        shutil.rmtree(_RUN_BASE, ignore_errors=True)


PROVIDER_KEYS = ("TSMCP_ANTHROPIC_API_KEY", "ANTHROPIC_API_KEY", "ANTHROPIC_BASE_URL", "ANTHROPIC_AUTH_TOKEN",
                 "GWDG_API_KEY", "GWDG_AI_API_KEY")


@pytest.fixture(autouse=True)
def isolated_env(monkeypatch):
    """No provider keys, no key file setting and no FAKE_* switches leak in; tests never find a real `claude`."""
    for name in (*PROVIDER_KEYS, "TSBENCH_KEY_FILE", "TSBENCH_CLAUDE"):  # TSBENCH_CLAUDE: a frozen claude copy
        monkeypatch.delenv(name, raising=False)
    for name in list(os.environ):
        if name.startswith("FAKE_"):
            monkeypatch.delenv(name)
    for name in CACHE_ENV_VARS:  # the sandbox settings name these folders; the setup-uv action sets UV_CACHE_DIR
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(runner.shutil, "which", lambda *a, **k: None)


REAL_TREE_STATUS = runner.tree_status


@pytest.fixture(autouse=True)
def clean_tree(monkeypatch):
    """A confirmatory run refuses a dirty working tree. The tests must not depend on the state of the checkout they run
    in, so the tree reads as clean unless a test says otherwise (it patches `runner.tree_status` itself)."""
    monkeypatch.setattr(runner, "tree_status", lambda repo=None: [])


@pytest.fixture
def real_tree_status():
    """`runner.tree_status` as the module defines it (the autouse fixture `clean_tree` replaces it)."""
    return REAL_TREE_STATUS


@pytest.fixture(scope="session")
def demo_runs_root(tmp_path_factory) -> pathlib.Path:
    """The demo run set (fake claude, see tests/demo_runs.py), built once per test process. Read only: a test that
    writes into run sets (scores, views, pages) works on a copy (`shutil.copytree`)."""
    return demo_runs.build(tmp_path_factory.mktemp("demo") / "runs")
