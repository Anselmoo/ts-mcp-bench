"""The pip shim of venv-B (H-B4) and the uniform turn limit (H-0f), with the plan test of
H-0a: prompt and system prompt are byte-identical across A, B and C for every (task, k).

The shim is exercised in a real, empty venv made with `python -m venv --without-pip` (no package, no network).
"""
from __future__ import annotations

import subprocess
import sys
from collections import defaultdict

import pytest

from tsbench import conditions
from tsbench import plan as plan_mod
from tsbench.conditions import b_stack
from tsbench.tasks import load

PINS = {"numpy": "2.5.4", "scipy": "1.18.1", "sympy": "1.14.0", "matplotlib": "3.11.2"}


@pytest.fixture(scope="module")
def venv(tmp_path_factory):
    v = tmp_path_factory.mktemp("venv-b") / "v"
    subprocess.run([sys.executable, "-m", "venv", "--without-pip", str(v)], check=True, capture_output=True)
    b_stack.install_pip_shim(v, PINS)
    return v


@pytest.mark.parametrize("argv", [["bin/pip", "install", "numpy"], ["bin/pip3", "install", "scipy"],
                                  ["bin/python", "-m", "pip", "install", "sympy"]])
def test_every_pip_entry_point_says_offline_lists_the_stack_and_fails(venv, argv):
    """What a model in B sees when it tries pip. Observed red against commit fb07568, in the fixture:
    AttributeError: module 'tsbench.conditions.b_stack' has no attribute 'install_pip_shim'."""
    r = subprocess.run([str(venv / argv[0]), *argv[1:]], capture_output=True, text=True, encoding="utf-8",
                       timeout=60)
    assert r.returncode == 1 and r.stdout == ""
    assert "offline" in r.stderr and "numpy==2.5.4 scipy==1.18.1 sympy==1.14.0 matplotlib==3.11.2" in r.stderr


def test_the_probe_marker_pipmsg_sees_the_message(venv):
    """The PIPMSG line of the sandbox probe, run with venv-B first on PATH."""
    r = subprocess.run(["sh", "-c", "pip install numpy 2>&1 | grep -q offline; echo rc=$?"], capture_output=True,
                       text=True, encoding="utf-8", env={"PATH": f"{venv / 'bin'}:/usr/bin:/bin"}, timeout=60)
    assert r.stdout.strip() == "rc=0"


def test_validate_names_a_missing_or_changed_shim(venv, tmp_path):
    """Observed red against commit fb07568, in the fixture: AttributeError: module 'tsbench.conditions.b_stack' has
    no attribute 'install_pip_shim'."""
    assert b_stack.pip_shim_problems(venv, PINS) == []
    assert b_stack.pip_shim_problems(venv, {**PINS, "numpy": "2.5.5"}) == [
        "bin/pip differs", "bin/pip3 differs",
        f"{(sorted(venv.glob('lib/python3*/site-packages'))[0] / 'pip' / '__init__.py').relative_to(venv)} differs"]
    bare = tmp_path / "bare"
    subprocess.run([sys.executable, "-m", "venv", "--without-pip", str(bare)], check=True, capture_output=True)
    assert "bin/pip missing" in b_stack.pip_shim_problems(bare, PINS)


def test_the_digest_covers_the_shim_and_stays_the_study_1_digest_without_one(venv):
    """The shim is recorded in the B-stack digest. Observed red against commit fb07568, in the fixture:
    AttributeError: module 'tsbench.conditions.b_stack' has no attribute 'install_pip_shim'."""
    shim = b_stack.pip_shim_sha256(venv, PINS)
    assert b_stack.stack_digest("pins", PINS, shim) != b_stack.stack_digest("pins", PINS)
    assert b_stack.stack_digest("pins", PINS, None) == b_stack.stack_digest("pins", PINS)  # the Study 1 value
    assert b_stack.pip_shim_sha256(venv, {**PINS, "numpy": "2.5.5"}) != shim


def test_describe_reports_the_shim_and_puts_it_into_the_digest(venv, tmp_path):
    pin_file = tmp_path / "b-stack.txt"
    pin_file.write_text("#python-minor: 3.14\n" + "".join(f"{n}=={v}\n" for n, v in PINS.items()), encoding="utf-8")
    info = b_stack.describe(venv, pin_file, "3.14.9", dict(PINS))
    assert info["pip_shim_sha256"] == b_stack.pip_shim_sha256(venv, PINS)
    assert info["digest"] == b_stack.stack_digest(pin_file.read_text(encoding="utf-8"), PINS, info["pip_shim_sha256"])


# ------------------------------------------------------------------ the turn limit and the plan tests H-0a / H-0f
def test_the_turn_limit_is_40_in_every_condition():
    """Study 2. Observed red against commit fb07568: AssertionError: assert {'A': 15, 'B': 40, 'C': 25} ==
    {'A': 40, 'B': 40, 'C': 40}."""
    assert conditions.MAX_TURNS == {"A": 40, "B": 40, "C": 40, "C_named": 40}


def test_a_plan_gives_a_b_and_c_the_same_prompt_system_prompt_and_turn_limit():
    """H-0a and H-0f on a pilot plan of every condition. Observed red against commit fb07568 (H-0f part):
    AssertionError: {15, 25, 40} turn limits in one (task, k) group."""
    spec = {"split": "pilot", "models": ["claude-haiku-5-5"], "conditions": ["A", "B", "C"], "efforts": ["medium"],
            "k": 2, "budget_usd": 5.0}
    plan = plan_mod.build_plan(load("pilot"), spec, created_utc="2026-11-27T00:00:00+00:00", git_commit="x",
                               tasks_sha256="y")
    groups: dict[tuple, list[dict]] = defaultdict(list)
    for r in plan.runs:
        groups[(r["task_id"], r["k"], r["model"], r["effort"])].append(r)
    assert groups and all(len(g) == 3 for g in groups.values())
    for g in groups.values():
        assert len({r["prompt_sha256"] for r in g}) == 1
        assert len({r["system_prompt_sha256"] for r in g}) == 1
        assert {r["max_turns"] for r in g} == {40}, {r["max_turns"] for r in g}
