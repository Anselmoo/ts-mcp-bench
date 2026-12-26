"""Contrast of colors on white, for text that must stay readable (WCAG)."""
from __future__ import annotations

__all__ = ["contrast", "ink_for"]


def _luminance(colour: str) -> float:
    v = [int(colour[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    v = [x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in v]
    return 0.2126 * v[0] + 0.7152 * v[1] + 0.0722 * v[2]


def contrast(a: str, b: str = "#ffffff") -> float:
    """WCAG contrast ratio of two #rrggbb colours."""
    lo, hi = sorted((_luminance(a), _luminance(b)))
    return (hi + 0.05) / (lo + 0.05)


def ink_for(colour: str, ratio: float = 4.5) -> str:
    """The same hue, darkened until text in it reaches `ratio` on white."""
    rgb = [int(colour[i:i + 2], 16) for i in (1, 3, 5)]
    for k in range(101):
        c = "#" + "".join(f"{round(x * (1 - k / 100)):02x}" for x in rgb)
        if contrast(c) >= ratio:
            return c
    return "#000000"
