"""Contrast helpers."""
from __future__ import annotations

import pytest

from tsbench_explore import style


def test_contrast_of_black_and_white():
    assert style.contrast("#000000") == pytest.approx(21)


@pytest.mark.parametrize("colour", ["#7aa3d6", "#ffd17a", "#44c8f5"])
def test_ink_is_readable_on_white(colour):
    assert style.contrast(style.ink_for(colour)) >= 4.5
