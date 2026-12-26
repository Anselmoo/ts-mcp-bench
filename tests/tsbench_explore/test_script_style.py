"""What a run programs, counted on transcripts written by hand."""

from __future__ import annotations

import ast
from collections import Counter

import pytest

from tsbench.score.extract import Transcript
from tsbench_explore import script_style, trace
from tsbench_explore.script_style import (
    angular_source,
    by_model,
    code_lines,
    failure,
    installs,
    style,
    sympy_use,
    uniform,
    within_repeats,
)

FIT = """import numpy as np, math
from scipy.optimize import least_squares
from fit import levels   # the run's own file
# a comment

def f(x):
    if x > 0:
        return 1
    elif x < 0:
        return -1
    return 0 if x else 2
"""


def transcript(*calls: tuple[str, str], name: str = "Bash") -> Transcript:
    """One shell call per (command, reply)."""
    tr = Transcript()
    for k, (command, reply) in enumerate(calls):
        tr.tool_uses.append({"name": name, "input": {"command": command}, "id": str(k)})
        tr.tool_results.append({"tool_use_id": str(k), "content": reply, "is_error": False})
    return tr


def heredoc(body: str, name: str = "run.py") -> str:
    return f"cat > {name} <<'EOF'\n{body}EOF\npython3 {name}"


@pytest.mark.parametrize(("source", "n"), [("", 0), ("\n  \n", 0), ("# x\n   # y\n", 0), ("x = 1  # y\n\n#z\ny = 2",
    2)])
def test_blank_and_comment_lines_are_no_code(source, n):
    assert code_lines(source) == n


def test_a_run_adds_up_its_pieces_and_a_script_sent_twice_counts_twice():
    got = style(transcript((heredoc(FIT, "fit.py"), ""), (heredoc(FIT, "fit.py"), ""), ("python3 -c 'import sympy'",
        "")))
    assert (got["n_pieces"], got["n_unparsed"], got["lines"], got["longest"]) == (3, 0, 19, 9)
    assert (got["constructs"]["if"], got["constructs"]["elif"]) == (4, 2)  # a conditional expression is an if
    assert got["statements"] == 2 * 9 + 1


def test_a_module_of_the_run_is_no_library():
    got = style(transcript((heredoc(FIT, "fit.py"), ""), (heredoc("from . import x\nimport os.path\n"), "")))
    standard = "standard library"
    assert got["modules"] == {"fit": "own", "math": standard, "numpy": "package", "os": standard, "scipy": "package"}


def test_a_piece_that_does_not_parse_has_lines_but_no_branches():
    got = style(transcript((heredoc("if x:\n"), ""), (heredoc("y = 1\n"), "")))
    assert (got["n_unparsed"], got["lines"], got["lines_parsed"], got["constructs"]["if"]) == (1, 2, 1, 0)


@pytest.mark.parametrize("tr", [transcript(("ls -l", "")), transcript((heredoc("if x:\n"), "")),
                                transcript((heredoc(FIT), ""), name="mcp__x")])
def test_a_run_without_readable_python_has_no_style(tr):
    assert style(tr) is None


LIST = "Installed: numpy==2.5.4 scipy==1.18.1 sympy==1.14.0"
NO = "pip: offline and fixed; packages cannot be installed, upgraded or downloaded.\n" + LIST


@pytest.mark.parametrize(("command", "reply", "expected"), [
    ("pip install numpy scipy -q 2>&1 | tail -1", LIST, ("numpy scipy", True, "list only")),
    ("python3 -m pip install -q sympy && echo ok", NO, ("sympy", True, "refused")),
    ("pip install pyscf numpy", NO, ("pyscf numpy", False, "refused")),
    ("pip3 install x", "Successfully installed x-1.0", ("x", False, "other")),
])
def test_an_install_is_read_with_its_reply(command, reply, expected):
    (got,) = installs(transcript((command, reply)))
    assert (got["packages"], got["preinstalled"], got["reply"]) == expected


def test_listing_packages_is_no_install():
    assert installs(transcript(("pip list; pip show numpy", LIST), (heredoc(FIT), ""))) == []


def test_the_numbers_per_model_pool_lines_and_take_medians_over_runs():
    row = {"model": "a", "k_index": "1", "n_pieces": 1, "n_unparsed": 0, "angular": "own", "sympy_use": "import only",
           "defines_3j": True}
    runs = [row | {"task_id": "t", "lines": 29, "longest": 29, "lines_parsed": 29, "statements": 20, "n_if": 0,
                   "if_per_100_lines": 0.0},
            row | {"task_id": "u", "lines": 30, "longest": 21, "lines_parsed": 21, "statements": 30, "n_if": 5,
                   "if_per_100_lines": 23.8}]
    asked = [{"model": "a", "task_id": "t", "k_index": "1"}] * 2
    a, b = by_model(runs, asked, Counter(a=3, b=3), ["a", "b"])
    assert (a["n_runs"], a["n_with_program"], a["n_short"], a["n_runs_install"]) == (3, 2, 1, 1)
    assert (a["median_lines"], a["median_longest"], a["median_n_if"]) == (29.5, 25, 2.5)
    assert (a["n_angular_own"], a["n_angular_sympy"], a["n_sympy_import"], a["n_sympy_symbolic"]) == (2, 0, 2, 0)
    assert (a["n_defines_3j"], b["n_defines_3j"]) == (2, 0)
    assert (a["if_per_100_lines"], a["if_per_100_statements"]) == (10, 10)
    assert (b["n_with_program"], b["median_lines"], b["if_per_100_lines"]) == (0, None, None)


def test_the_figure_takes_nothing_but_tables():
    assert script_style.figure.__closure__ is None and not script_style.figure.__defaults__
    assert "script_style" in trace.TRACED


OWN = """from math import factorial as f
def tj(j1, j2, j3, m1, m2, m3):
    return f(j1 + j2 - j3) / f(j1 + j2 + j3 + 1)
"""


@pytest.mark.parametrize(("pieces", "source", "use"), [
    (["from sympy.physics.wigner import gaunt as g\ng(2, 2, 2, 0, 0, 0)"], "sympy", "angular coefficients"),
    (["from sympy.physics.wigner import gaunt", "__import__('sympy').physics.wigner.wigner_3j(2, 2, 2, 0, 0, 0)"],
     "sympy", "angular coefficients"),
    (["from sympy.physics.wigner import gaunt\nleggauss(8)"], "integrals", "import only"),  # imported, never called
    ([OWN], "own", ""),
    ([OWN, "import sympy\nprint(sympy.__version__)"], "own", "import only"),
    (["def Y(l, m, th, ph):\n    return factorial(l) * lpmv(m, l, th)"], "integrals", ""),
    (["def wigner_3j(a, b):\n    return 0\nimport sympy as sp\nx = sp.symbols('x')\nwigner_3j(1, 2)"], "none",
     "symbolic algebra"),
    (["e = (225 * B**2 - 180 * B * D + 100 * D**2) ** 0.5"], "none", ""),
])
def test_source_of_the_angular_coefficients_and_use_of_sympy(pieces, source, use):
    """Decision table: SymPy called, then an own 3j function, then an integral over the sphere, then none."""
    trees = [ast.parse(p) for p in pieces]
    assert angular_source(trees) == source
    assert sympy_use(trees, source) == use


@pytest.mark.parametrize(("content", "why"), [
    ("Exit code 1\nTraceback (most recent call last):\n  File x\nValueError: y", "Python exception"),
    ("Exit code 1\n  File \"<stdin>\", line 3\n    x\nSyntaxError: invalid syntax", "Python exception"),
    ("Exit code 143\nCommand timed out after 2m 0s", "time limit"),
    ("Exit code 1\nmkdir: cannot create directory '/w'", "other"),
    ("<tool_use_error>Error: No such tool available: bash.</tool_use_error>", "other"),
])
def test_why_a_shell_call_failed(content, why):
    assert failure(content) == why


def _run(task: str, k: int, right: bool, **more) -> dict:
    base = {"numpy": True, "scipy": True, "sympy": False, "angular": "none", "failed_call": False, "lines": k,
            "longest": k, "if_per_100_lines": 0.0, "comment_share": 0.0}
    return base | {"model": "a", "task_id": task, "k_index": str(k), "right": right} | more


def test_only_tasks_with_three_programs_are_compared_for_uniform_imports():
    runs = [*(_run("same", k, True) for k in (1, 2, 3)), *(_run("two", k, True) for k in (1, 2)),
            *(_run("mixed", k, True, sympy=k == 3) for k in (1, 2, 3))]
    assert uniform(runs, ["a", "b"]) == [{"model": "a", "n_tasks": 2, "n_same": 1},
                                         {"model": "b", "n_tasks": 0, "n_same": 0}]


def test_features_are_compared_among_repeats_only():
    runs = [_run("t", 1, False), _run("t", 2, True, sympy=True), _run("t", 3, True), _run("u", 1, True, sympy=True)]
    rows = {(r["factor"], r["model"]): r for r in within_repeats(runs, ["a"])}
    assert len(rows) == 2 * len(script_style.FEATURES)
    imports = rows["imports sympy", "all"]
    assert (imports["n_strata"], imports["n_informative"], imports["difference"]) == (1, 3, pytest.approx(50))
    longer = rows["more lines than its repeats", "a"]  # the run at the median is left out
    assert (longer["n_strata"], longer["n_informative"], longer["difference"]) == (1, 2, pytest.approx(100))
    assert rows["a shell call failed", "all"]["difference"] is None
