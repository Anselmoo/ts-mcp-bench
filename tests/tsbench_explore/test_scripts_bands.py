"""Choosing bands is no determinant; choosing orbitals is."""

from __future__ import annotations

import ast

import pytest

from tsbench_explore.scripts import ingredients


@pytest.mark.parametrize(("code", "found"), [
    ("combinations(range(10), 7)", True),
    ("itertools.combinations(range(nso), N)", True),
    ("combinations(range(5), 2)", True),
    ("combinations(range(5), 3)", False),      # five bands in this task
    ("combinations(bands, 3)", False),
    ("itertools.combinations(sorted(bands_all), 3)", False),
    ("combinations(range(4), 3)", False),
    ("linspace(0, 1)", False),
])
def test_combinations_count_as_determinants_only_for_orbitals(code, found):
    n_bands = 5 if code.endswith("range(5), 3)") else 4
    assert ("determinants" in ingredients(ast.parse(code), n_bands)) is found
