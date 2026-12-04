"""The preregistration guard shared by every command that touches the confirmatory split.

`--i-have-preregistered` must be a DOI and nothing else: the whole value matches `10.<4-9 digits>/<suffix>` with no
space in the suffix. A value that only contains a DOI ("see 10.1234/x", "doi:10.1234/x") is refused.
"""
from __future__ import annotations

import re

__all__ = ["DOI_RE", "is_doi"]

DOI_RE = re.compile(r"10\.\d{4,9}/\S+")


def is_doi(value: str | None) -> bool:
    """True when the whole of `value` is DOI-shaped (fullmatch, not a search inside the value)."""
    return bool(value) and DOI_RE.fullmatch(value) is not None
