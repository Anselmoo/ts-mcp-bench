"""Tests for src/tsbench/analyze/tool_use.py: what the runs did with their tools, read from transcripts and workdir
archives (kinds of Bash commands, Python imports, pip attempts, tool errors, rejected StructuredOutput attempts and
images). Descriptive only: nothing here changes a verdict.

Observed red before the module existed: ImportError: cannot import name 'tool_use' from 'tsbench.analyze'.
"""
from __future__ import annotations

import base64
import hashlib
import io
import json
import tarfile

from analyze_runs import bash, read_csv, res, result, use, write_run

from tsbench.analyze import tool_use
from tsbench.core.workdir import archive_path_of
from tsbench.score.extract import read_transcript

ANSWER = {"Dq": 2044.0, "B": 702.0, "C": None, "out_of_scope": False, "reason": "fit"}
REJECTED = {"Dq": "2044", "B": "702.5", "C": None, "out_of_scope": False, "reason": "fit",
            "extra": {"x": "1e3", "label": "4T2"}}
PNG = b"\x89PNG\r\n\x1a\nfake"
SVG = b"<svg xmlns='http://www.w3.org/2000/svg'/>"
HEREDOC = ("cat > /tmp/w/a.py <<'EOF'\nimport numpy as np\nfrom scipy.optimize import least_squares\n"
           "from . import local\nEOF\npython3 /tmp/w/a.py")
PY_C = 'python3 -c "import sympy, os.path; print(1)"'


def _events():
    return [*bash("t1", HEREDOC, "ok"),
            *bash("t2", PY_C, "1"),
            *bash("t3", "cd /tmp/w && python3 fit.py", "done"),
            *bash("t4", "pip install lmfit", "Exit code 1\nERROR: no network", err=True),
            *bash("t5", "python -m pip install --user lmfit 2>&1 | tail -1", "Successfully installed lmfit"),
            *bash("t6", "ls -la", "total 0"),
            use("m1", "mcp__tanabesugano__ts_plot_png", {"config": "d3"}),
            res("m1", [{"type": "text", "text": "plot"},
                       {"type": "image", "source": {"type": "base64", "media_type": "image/png",
                                                    "data": base64.b64encode(PNG).decode()}}]),
            use("so1", "StructuredOutput", {"Dq": 1}),
            res("so1", "Output does not match required schema: 'B' is a required property", err=True),
            use("so2", "StructuredOutput", REJECTED),
            res("so2", "Output does not match required schema: '2044' is not of type 'number'", err=True),
            *result(ANSWER)]


def _archive(transcript, files: dict[str, bytes]) -> None:
    with tarfile.open(archive_path_of(transcript), "w:gz") as tar:
        for name, data in files.items():
            info = tarfile.TarInfo(name)
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))


def test_one_run(tmp_path):
    path = write_run(tmp_path / "runs", "m/B/medium/P-numerical-01-k1", _events())
    _archive(path, {"fit.py": b"import matplotlib.pyplot as plt\nimport json\nimport helper\n", "helper.py": b"x = 1\n",
                    "out/plot.png": PNG,
                    "fig.svg": SVG, "../evil.png": PNG, "broken.py": b"import lmfit\nthis is not python(\n"})
    got = tool_use.run_row(path, read_transcript(path))
    assert got["n_bash"] == 6
    assert (got["n_python_heredoc"], got["n_python_c"], got["n_python_file"], got["n_shell"]) == (1, 1, 1, 3)
    assert got["imports"] == "json|lmfit|matplotlib|numpy|os|scipy|sympy"
    assert got["imports_heredoc"] == "numpy|scipy" and got["imports_c"] == "os|sympy"
    assert got["imports_archive"] == "json|lmfit|matplotlib" and got["n_py_unparsed"] == 1
    assert got["imports_local"] == "helper" and got["n_py_sources"] == 5
    assert got["n_pip"] == 2 and got["pip_results"] == "failed|ok"
    assert got["pip_output"] == "ERROR: no network || Successfully installed lmfit"
    assert got["n_tool_errors"] == 1 and got["tool_errors"] == "Bash:1"
    assert got["n_structured_calls"] == 3 and got["n_structured_rejected"] == 2
    assert json.loads(got["last_attempt_coerced_json"]) == {
        "Dq": 2044.0, "B": 702.5, "C": None, "out_of_scope": False, "reason": "fit",
        "extra": {"x": 1000.0, "label": "4T2"}}
    images = tool_use.run_images(path, read_transcript(path))
    assert sorted((i["source"], i["name"]) for i in images) == [
        ("archive", "evil.png"), ("archive", "fig.svg"), ("archive", "out_plot.png"),
        ("tool_result", "result_1.png")]
    assert {i["sha256"] for i in images} == {hashlib.sha256(PNG).hexdigest(), hashlib.sha256(SVG).hexdigest()}


def test_a_run_without_rejections_has_an_empty_last_attempt(tmp_path):
    path = write_run(tmp_path / "runs", "m/A/medium/P-numerical-01-k1", [*result(ANSWER)])
    got = tool_use.run_row(path, read_transcript(path))
    assert got["n_structured_rejected"] == 0 and got["last_attempt_coerced_json"] == ""
    assert got["n_bash"] == 0 and got["imports"] == "" and got["n_images"] == 0


def test_main_over_two_run_sets_writes_the_tables_and_the_images(tmp_path, capsys):
    a = write_run(tmp_path / "set1", "m/B/medium/P-numerical-01-k1", _events())
    _archive(a, {"plot.png": PNG})
    write_run(tmp_path / "set2", "m/C/medium/P-numerical-01-k1", [*result(ANSWER)])
    out = tmp_path / "out"
    assert tool_use.main(["--runs", str(tmp_path / "set1"), str(tmp_path / "set2"), "--out", str(out)]) == 0
    rows = read_csv(out / "tool_use.csv")
    assert [(r["run_set"], r["run_id"]) for r in rows] == [("set1", "m/B/medium/P-numerical-01-k1"),
                                                         ("set2", "m/C/medium/P-numerical-01-k1")]
    assert rows[0]["n_images"] == "2" and rows[0]["correct"] in ("True", "False")
    imgs = read_csv(out / "images.csv")
    assert len(imgs) == 2
    for i in imgs:
        data = (out / i["file"]).read_bytes()
        assert hashlib.sha256(data).hexdigest() == i["sha256"]
        assert i["file"].startswith("images/set1/m/B/medium/P-numerical-01-k1/")
    mods = {(r["condition"], r["module"]): r for r in read_csv(out / "imports.csv")}
    assert mods[("B", "numpy")]["n_runs"] == "1"
    assert (out / "README.md").is_file()
    printed = capsys.readouterr().out
    assert "runs: 2" in printed and "B runs importing numpy 1, scipy 1, sympy 1" in printed


def test_out_inside_runs_is_refused(tmp_path):
    import pytest

    (tmp_path / "runs").mkdir()
    with pytest.raises(SystemExit):
        tool_use.main(["--runs", str(tmp_path / "runs"), "--out", str(tmp_path / "runs" / "x")])


def test_a_corrupt_archive_is_flagged_not_read_as_zero_imports(tmp_path):
    """A truncated or unreadable workdir archive sets `archive_ok` False and names the error, instead of reporting the
    imports it could not read as none. A sound archive is `archive_ok` True; a run without one leaves it empty.

    Red before the fix: KeyError: 'archive_ok'"""
    events = [*bash("t1", "python3 fit.py", "done"), *result(ANSWER)]
    sound = write_run(tmp_path / "runs", "m/B/medium/P-numerical-01-k1", events)
    _archive(sound, {"fit.py": b"import numpy\n" + b"x = 1\n" * 4000, "z.py": b"import scipy\n"})
    got = tool_use.run_row(sound, read_transcript(sound))
    assert got["archive"] is True and got["archive_ok"] is True and got["archive_error"] == ""
    assert got["imports_archive"] == "numpy|scipy"

    cut = write_run(tmp_path / "runs", "m/B/medium/P-numerical-02-k1", events)
    data = archive_path_of(sound).read_bytes()
    archive_path_of(cut).write_bytes(data[: len(data) // 2])
    got = tool_use.run_row(cut, read_transcript(cut))
    assert got["archive"] is True and got["archive_ok"] is False and got["archive_error"]

    junk = write_run(tmp_path / "runs", "m/B/medium/P-numerical-03-k1", events)
    archive_path_of(junk).write_bytes(b"not a gzip file at all")
    got = tool_use.run_row(junk, read_transcript(junk))
    assert got["archive_ok"] is False and got["imports_archive"] == "" and got["archive_error"]

    none = write_run(tmp_path / "runs", "m/B/medium/P-numerical-04-k1", events)
    got = tool_use.run_row(none, read_transcript(none))
    assert got["archive"] is False and got["archive_ok"] is None and got["archive_error"] == ""
    assert {"archive_ok", "archive_error"} <= set(tool_use.COLUMNS)
