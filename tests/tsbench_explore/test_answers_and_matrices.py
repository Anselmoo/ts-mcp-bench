"""The physics and the text reading behind the figures that go from an answer back to its cause."""

from __future__ import annotations

import ast

import pytest

from tsbench_explore import mixed_element, reading, small_print, strong_and_weak
from tsbench_explore.levels import levels
from tsbench_explore.wrong_matrix import first_order


def test_formulas_without_mixing_are_those_of_the_textbooks():
    dq, b, c = 2000.0, 700.0, 3000.0
    one, two = first_order(6, dq, b, c, "1_A_1", ["1_T_1#0", "1_T_2#0"])
    assert one == pytest.approx(10 * dq - c, abs=1)
    assert two == pytest.approx(10 * dq + 16 * b - c, abs=1)
    assert first_order(3, dq, b, c, "4_A_2", ["2_E#0"])[0] == pytest.approx(9 * b + 3 * c, abs=1)


@pytest.mark.parametrize(("d", "sign", "spin"), [(2, 1, "3"), (7, 1, "4"), (3, -1, "4"), (8, -1, "3")])
def test_correct_block_gives_the_levels_of_the_full_matrix(d, sign, spin):
    _ground, found = levels(d, 900.0, 800.0, 3600.0)
    full = [e for e, n in found if n[0] == spin and e > 1]
    assert mixed_element.t1_levels(900.0, 800.0, sign) == pytest.approx(full[:3], rel=1e-3)


def test_mixed_block_splits_the_free_ion_terms_too_far():
    low, _mid, high = mixed_element.t1_levels(0.0, 1.0, 1, "6B, 15B + 6Dq")
    assert high == pytest.approx((15**2 + 12**2) ** 0.5) and low > 0


@pytest.mark.parametrize(
    ("code", "kind"),
    [
        ("m = [[-6*Dq, 6*B], [6*B, 15*B + 6*Dq]]", "mixed"),
        ("m = [[-6*Dq, 4*Dq], [4*Dq, 15*B]]", "correct"),
        ("m = [[-8*Dq - 5*B, 6*B], [6*B, 2*Dq + 4*B]]", "correct"),
        ("m = [[-6*Dq, 6*B], [6*B, 15*B]]\nn = [[-6*Dq, 4*Dq], [4*Dq, 15*B]]", "both"),
        ("x = 1", "not found"),
    ],
)
def test_reading_of_the_typed_matrix(code, kind):
    assert mixed_element.typed([ast.parse(code)]) == kind


TASK = {
    "d_count": 7, "geometry": "Oh", "bands_cm1": [14600.0, 24690.0, 15330.0, 19430.0], "prompt": "",
    "band_labels": ["allowed", "allowed", "forbidden", "forbidden"], "required": ["Dq", "B", "C"],
    "reference": {"Dq": 1601.12, "B": 766.69, "C": 3615.76}, "tolerance": {"Dq": 0.02, "B": 0.05, "C": 0.1},
}


def test_reference_values_reproduce_the_bands_and_others_do_not():
    assert reading.best_reading(TASK, 1601.12, 766.69, 3615.76)[0] < 2
    assert reading.best_reading(TASK, 1601.12, 900.0, 3615.76)[0] > 500


@pytest.mark.parametrize(
    ("names", "expected"),
    [
        (["4_T_2", "4_T_1", "2_T_2", "2_T_1"], True),
        ([["4_T_2", "4_A_2"], ["4_T_1"], ["2_E"], ["2_T_1"]], True),
        (["2_T_2", "4_T_1", "2_T_2", "2_T_1"], False),
        (["4_T_2", "4_T_1", None, None], False),
        (None, False),
    ],
)
def test_when_a_call_tells_the_spin(names, expected):
    call = {"observed_peaks_cm1": TASK["bands_cm1"], "band_labels": names}
    assert strong_and_weak.told(TASK, call, "high") is expected


def test_place_of_the_right_values():
    right = {"Dq": 1601.0, "B": 767.0, "C": 3616.0}
    head = {f"fitted_{p}": v for p, v in right.items()}
    off = {"fitted_Dq": 997.0, "fitted_B": 234.0, "fitted_C": 4499.0}
    warning = "a fitted C = 3616 gives Dq = 1601, B = 767 cm^-1 and fits these bands"
    assert small_print.place(TASK, [off, head]) == "headline"
    assert small_print.place(TASK, [off | {"minima": [right]}]) == "small print"
    assert small_print.place(TASK, [off | {"warnings": [warning]}]) == "small print"
    assert small_print.place(TASK, [off]) == "nowhere"
    assert small_print.place(TASK, []) == "no fit"
