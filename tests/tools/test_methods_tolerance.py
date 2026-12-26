"""The tolerance paragraph of docs/methods.md 1.1 states the floors and the band precision exactly as the v3 derivation
(tools/references/derive_v3.py, slots_v3.py) applies them, and which tasks get which floor set.

A preregistration cites that paragraph, so a floor that the code applies but the text omits (the literature floors
were missing) would misstate the tolerance of every literature task.
Red before the fix (3 failed): "AssertionError: the paragraph states no DEFAULT_TOL / LIT_TOL floor set: found {}",
"AssertionError: no synthetic band precision in the paragraph", "AssertionError: the paragraph does not say which
tasks get the literature floors".
"""
from __future__ import annotations

import json
import pathlib
import re
import sys
from collections import Counter

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "references"))
import derive_v3  # noqa: E402
import slots_v3  # noqa: E402

REFERENCES = ROOT / "src" / "tsbench" / "data" / "tasks" / "v3" / "references.jsonl"


def _paragraph() -> str:
    text = (ROOT / "docs" / "methods.md").read_text(encoding="utf-8")
    start = text.index("**Tolerance.**")
    end = text.index("\n\n", start)
    return " ".join(text[start:end].split())


def _floor_sets(par: str) -> dict[str, dict[str, float]]:
    pat = r"\(`(DEFAULT_TOL|LIT_TOL)`\): Dq (\d+(?:\.\d+)?) %, B (\d+(?:\.\d+)?) %, C (\d+(?:\.\d+)?) %"
    return {m[0]: {"Dq": float(m[1]) / 100, "B": float(m[2]) / 100, "C": float(m[3]) / 100}
            for m in re.findall(pat, par)}


def test_the_paragraph_states_both_floor_sets_as_the_code_applies_them():
    found = _floor_sets(_paragraph())
    assert set(found) == {"DEFAULT_TOL", "LIT_TOL"}, \
        f"the paragraph states no DEFAULT_TOL / LIT_TOL floor set: found {found}"
    assert found["DEFAULT_TOL"] == derive_v3.DEFAULT_TOL
    assert found["LIT_TOL"] == derive_v3.LIT_TOL


def test_the_paragraph_states_the_band_precision_rule_as_the_code_applies_it():
    par = _paragraph()
    m = re.search(r"(\d+) cm-1 for a synthetic band \(half the (\d+) cm-1 rounding step\)", par)
    assert m, "no synthetic band precision in the paragraph"
    assert float(m[1]) == slots_v3.SYNTH_PRECISION and float(m[2]) == slots_v3.BAND_ROUND
    m = re.search(r"half the printed step of its source's values, at least (\d+) cm-1", par)
    assert m, "no literature band precision rule in the paragraph"
    assert float(m[1]) == slots_v3.LIT_PRECISION
    assert "stated standard uncertainty" in par


def test_the_paragraph_names_which_tasks_get_the_literature_floors():
    """The counts in the paragraph are the tasks whose record has literature true, and those carry LIT_TOL floors."""
    recs = [json.loads(line) for line in REFERENCES.read_text(encoding="utf-8").splitlines() if line.strip()]
    lit = [r for r in recs if r.get("literature")]
    for r in lit:  # every judged tolerance of a literature task is at least its literature floor
        for p, t in r["tolerance"].items():
            if t is not None:
                assert t >= derive_v3.LIT_TOL[p] - 1e-9, (r["id"], p, t)
    for r in recs:
        if r.get("literature") is False:
            for p, t in r["tolerance"].items():
                if t is not None:
                    assert t >= derive_v3.DEFAULT_TOL[p] - 1e-9, (r["id"], p, t)
    by = Counter((r["split"], r["class"].split("_")[0]) for r in lit)
    par = _paragraph()
    m = re.search(r"literature floors apply to (\d+) tasks: confirmatory (\d+) \(([^)]*)\), pilot (\d+) \(([^)]*)\)",
                  par)
    assert m, "the paragraph does not say which tasks get the literature floors"

    def parse(s: str) -> dict[str, int]:
        return {k: int(v) for k, v in re.findall(r"(K\d) (\d+)", s)}

    conf = {k: v for (split, k), v in by.items() if split == "confirmatory"}
    pilot = {k: v for (split, k), v in by.items() if split == "pilot"}
    assert int(m[1]) == len(lit)
    assert int(m[2]) == sum(conf.values()) and parse(m[3]) == conf
    assert int(m[4]) == sum(pilot.values()) and parse(m[5]) == pilot
