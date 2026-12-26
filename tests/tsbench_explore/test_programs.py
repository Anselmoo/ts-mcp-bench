"""What the programs of the models hold: edits followed, names resolved, typed T1 blocks, and the recorded tests."""

from __future__ import annotations

import ast
import pathlib

import pytest

from tsbench_explore import repair, script_style, t1_block
from tsbench_explore.library_calls import GRID, ROOT, exists, own_grid, own_root, steps, uses
from tsbench_explore.program_edits import Unknown, sed, states

REPO = pathlib.Path(__file__).resolve().parents[2]


def _paths(*sources: str) -> set[str]:
    return {u.path for u in uses([ast.parse(s) for s in sources])}


@pytest.mark.parametrize(("script", "expected"), [
    ("s/a/x/", "xa\nb\nc\n"), ("s/a/x/g", "xx\nb\nc\n"), ("2d", "aa\nc\n"), ("$d", "aa\nb\n"), ("2,3d", "aa\n"),
    ("/b/,$s/^/-/", "aa\n-b\n-c\n"), ("2i new", "aa\nnew\nb\nc\n"), ("2a new", "aa\nb\nnew\nc\n"), ("2c new",
        "aa\nnew\nc\n"),
    (r"s/\(a\)a/\1&/", "aaa\nb\nc\n"), ("s/(a)/x/", "aa\nb\nc\n"),
])
def test_sed_follows_the_commands_the_runs_use(script, expected):
    assert sed(script, "aa\nb\nc\n") == expected


def test_sed_extended_and_unknown():
    assert sed("s/(a)a/<\\1>/", "aa", extended=True) == "<a>"
    with pytest.raises(Unknown):
        sed("y/a/b/", "aa")


def test_states_follow_a_file_through_its_edits():
    shell = ["cat > fit.py <<'EOF'\nx = 1\nEOF\npython3 fit.py", "sed -i 's/1/2/' fit.py && python3 fit.py",
             "cp fit.py b.py", "python3 - <<'EOF'\ns = open('b.py').read()\ns = s.replace('2', '3')\n"
             "open('b.py', 'w').write(s)\nEOF"]
    got = [(s.source, s.edited) for s in states(shell)]
    assert got[0] == ("x = 1\n", False)
    assert got[1] == ("x = 2\n", True)
    assert got[-1] == ("x = 3\n", True)


def test_states_leave_a_file_when_the_edit_is_not_understood():
    shell = ["cat > a.py <<'E'\nx = 1\nE", "sed -i 'y/1/2/' a.py", "sed -n '1p' a.py"]
    assert [s.edited for s in states(shell)] == [False]


def test_names_are_resolved_through_imports_and_assignments():
    assert "numpy.linalg.eigvalsh" in _paths("import numpy as np\nnp.linalg.eigvalsh(h)")
    assert "numpy.linalg.eigvalsh" in _paths("import numpy as np\nf = np.linalg.eigvalsh\nf(h)")
    assert "scipy.optimize.least_squares" in _paths("from scipy.optimize import least_squares as ls\nls(f, x)")
    assert "sympy.physics.wigner.gaunt" in _paths("from sympy.physics.wigner import *\ngaunt(1, 1, 0, 0, 0, 0)")
    assert "sympy.physics.wigner.gaunt" in _paths("__import__('sympy').physics.wigner.gaunt(1, 1, 0, 0, 0, 0)")
    assert "numpy.linalg.eigh" in _paths("import numpy as np", "np.linalg.eigh(h)")  # imported in another piece


def test_a_function_of_the_model_is_its_own():
    assert not _paths("from sympy.physics.wigner import gaunt\ndef gaunt(a): return a\ngaunt(1)")
    assert _paths("def f(np):\n    return np.sqrt(2)") == {"method.sqrt"}  # an unknown object


@pytest.mark.parametrize(("source", "expected"), [
    ("sqrt(225*B**2 + 180*B*Dq + 100*Dq**2)", True), ("r = 225*B*B + 100*Dq*Dq\nnp.sqrt(r)", True),
    ("(B**2 + Dq**2) ** 0.5", True), ("sqrt(b**2 - 4*a*c)", False), ("sqrt(2 * B)", False),
    ("sqrt(np.sum(B**2) + Dq)", False), ("sqrt(B**2 + 4)", False)])
def test_own_root_is_a_quadratic_form_in_two_parameters(source, expected):
    assert own_root(ast.parse(source)) is expected


@pytest.mark.parametrize(("source", "expected"), [
    ("for dq in np.arange(1, 9):\n    if e(dq) < best:\n        best = e(dq)", True),
    ("for dq in np.arange(1, 9):\n    r = minimize(f, dq)\n    if r.fun < best: best = r.fun", False),
    ("for k in range(3):\n    if k < best: best = k", False),
    ("min(e(d) for d in np.linspace(0, 1))", True), ("min(e(d) for d in bands)", False)])
def test_own_grid_keeps_the_best_without_an_optimizer(source, expected):
    assert own_grid(ast.parse(source)) is expected


def test_steps_of_a_run():
    trees = [ast.parse("import numpy as np\nfrom scipy.optimize import root\nnp.linalg.eig(h)\nroot(f, x)\n"
                       "np.linalg.solve(a, b)\nsqrt(B**2 + Dq**2)")]
    assert steps(trees, uses(trees)) == {"general solver (eig, eigvals)", "root", ROOT}
    assert GRID not in steps(trees, [])


def test_exists_asks_the_installed_library():
    assert exists("scipy.special.sph_harm_y")
    assert not exists("scipy.special.sph_harm")
    assert not exists("no_such_library.f")


RIGHT_ROOT = "sqrt(225*B**2 + 180*B*Dq + 100*Dq**2)"


@pytest.mark.parametrize(("source", "right", "scheme"), [
    (RIGHT_ROOT, True, "root"), ("sqrt(225*B**2 - 180*B*Dq + 100*Dq**2)", True, "root"),
    ("sqrt((15*B + 6*Dq)**2 + 64*Dq**2)", True, "root"), ("sqrt((7.5*B + 3*Dq)**2 + 16*Dq**2)", True, "root"),
    ("sqrt(225*B**2 + 18*B*D + D**2)", True, "root"),  # D is 10Dq
    ("sqrt((15*B + 6*Dq)**2 + 144*B**2)", False, "root"), ("sqrt(225*B**2 + 181*B*Dq + 100*Dq**2)", False, "root"),
    ("[[-6*Dq, 4*Dq], [4*Dq, 15*B]]", True, "weak field"),
    ("[[-8*Dq - 5*B, 6*B], [6*B, 2*Dq + 4*B]]", True, "strong field"),
    ("[[-6*Dq, 6*B], [6*B, 15*B]]", False, t1_block.MIXED), ("[[-6*Dq, 4*Dq], [4*Dq, 14*B]]", False, "other")])
def test_typed_forms_are_judged_by_their_coefficients(source, right, scheme):
    (form,) = t1_block.forms(ast.parse(source))
    assert (form.right, form.scheme) == (right, scheme)


def test_forms_follow_assignments_and_skip_what_is_no_arithmetic():
    source = "def e(Dq, B):\n    d = 15*B + 6*Dq\n    s = d**2 + 64*Dq**2\n    return sqrt(s)"
    (form,) = t1_block.forms(ast.parse(source))
    assert form.right
    assert t1_block.forms(ast.parse("sqrt(f(B)**2 + Dq**2)\nsqrt(B**2 + 4)\n[[1, 2], [3, 4]]")) == []


def test_group_of_a_run():
    good, bad = (t1_block.forms(ast.parse(s)) for s in (RIGHT_ROOT, "sqrt(B**2 + Dq**2)"))
    assert [t1_block.group(x) for x in (good, good + bad, bad, [])] == [*t1_block.GROUPS, ""]


@pytest.mark.parametrize(("last", "expected"), [
    ("right", 0), ("right up to a convention", 0), ("wrong", 1), ("fails to run", 1), ("right for another ion", 1),
    ("not testable", 2), (None, 3)])
def test_ending_of_a_wrong_function(last, expected):
    assert repair.ending(last) == repair.ENDS[expected]


def test_endings_count_changed_and_unchanged_functions():
    rows = [{"run_id": "r", "function": f, "version": v, "verdict": x, "model": "m"} for f, v, x in (
        ("a", "first", "wrong"), ("a", "last", "right"), ("b", "only", "wrong"), ("c", "only", "right"),
        ("d", "first", "right"), ("d", "last", "wrong"), ("e", "first", "wrong"))]
    assert dict(repair.endings(rows, "wrong")) == {("m", "corrected"): 1, ("m", "never changed"): 1}


def test_the_recorded_table_is_the_pinned_one(tmp_path):
    rows = repair.recorded()
    assert len({(r["run_id"], r["function"], r["version"]) for r in rows}) == len(rows)
    for rel in (repair.RECORDED, repair.PINS):
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / rel).write_bytes((REPO / rel).read_bytes())
    with (tmp_path / repair.RECORDED).open("a", encoding="utf-8") as fh:
        fh.write("x\n")
    with pytest.raises(ValueError, match="pins.toml"):
        repair.recorded(tmp_path)


def test_no_path_of_a_machine_in_the_recorded_files():
    folder = (REPO / repair.RECORDED).parent
    for file in (p for p in folder.rglob("*") if p.is_file()):
        text = file.read_text(encoding="utf-8")
        assert not any(x in text for x in ("/Users/", "/home/", "/private/", "scratchpad")), file


@pytest.mark.parametrize(("body", "expected"), [
    ("return factorial(a)", True),
    ("from sympy.physics.wigner import wigner_3j\n    return wigner_3j(a, b, c, d, e, f)", False)])
def test_an_own_3j_function_does_not_hand_over_to_sympy(body, expected):
    tree = ast.parse("from sympy.physics.wigner import gaunt\ngaunt(1, 1, 0, 0, 0, 0)\n"
                     f"def three_j(a, b, c, d, e, f):\n    {body}")
    assert script_style.defines_3j([tree]) is expected
