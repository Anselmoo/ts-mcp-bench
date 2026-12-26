"""`report coverage` on folders where it finds no run fails loudly instead of writing an empty page.

Red before the fix: on an empty folder `main` wrote the page and printed "0 cells, 0 without an evaluable run, 0 runs
missing to k = 3" with exit status 0 ("assert 0 == 1").
"""
from __future__ import annotations

from tsbench.report import coverage


def test_no_run_found_is_an_error_and_nothing_is_written(tmp_path, capsys):
    out = tmp_path / "cov.html"
    (tmp_path / "runs").mkdir()
    assert coverage.main(["--runs", str(tmp_path / "runs"), "--out", str(out)]) == 1
    assert "no run of effort medium found" in capsys.readouterr().err and not out.exists()
