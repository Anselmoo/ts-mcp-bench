"""H-C4: a default value the tool hands back is not a tool result (`analyze/provenance.py`). Only a value whose
`<param>_source` is `fitted` counts as `fit_copied` (tool credit); `default` and `given` are `tool_default` /
`tool_given`; `undetermined` is its own class `tool_undetermined`. A tanabesugano 2.0.0 result has no `<param>_source`
and keeps the Study 1 reading (`fit_copied`).

The fit results are the 2.1.0 answer for d3 17400 / 24600 cm-1 (live call, 27 Nov 2026: Dq 1740.0, B 728.57,
C 4133 with `C_source = "default"`), cut to the fields the analysis reads.
"""
from __future__ import annotations

import json

from analyze_runs import mcp, result, write_run

from tsbench.analyze import provenance
from tsbench.score.extract import read_transcript
from tsbench.tasks import load

FIT_210 = {"fitted_Dq": 1740.0, "fitted_B": 728.57, "fitted_C": 4133.0, "Dq_source": "fitted", "B_source": "fitted",
           "C_source": "default"}


def origins(tmp_path, fit_body: dict, answer: dict) -> dict:
    task = load("pilot")[0]
    path = write_run(tmp_path, f"m/C/medium/{task['id']}-k1", [
        *mcp("f", "ts_fit_spectrum", {"d_count": 3, "observed_peaks_cm1": [17400, 24600]},
             json.dumps({"result": fit_body})), *result(answer)])
    rows = provenance.numbers_of(path, read_transcript(path), task, "C")
    return {r["path"]: (provenance.origin(r), r["fit_source"]) for r in rows if r["path"] in ("Dq", "B", "C")}


def test_the_default_c_of_a_fit_is_no_tool_result(tmp_path):
    """The fixture "default value presented as a tool result". Observed red against commit 526033b:
    KeyError: 'fit_source' (and C was `fit_copied`, i.e. credited as a fit result)."""
    got = origins(tmp_path, FIT_210, {"Dq": 1740.0, "B": 728.57, "C": 4133.0, "out_of_scope": False, "reason": "x"})
    assert got == {"Dq": ("fit_copied", "fitted"), "B": ("fit_copied", "fitted"), "C": ("tool_default", "default")}


def test_an_undetermined_and_a_given_value_are_their_own_classes(tmp_path):
    body = {**FIT_210, "Dq_source": "undetermined", "B_source": "undetermined", "C_source": "given"}
    got = origins(tmp_path, body, {"Dq": 1740.0, "B": 728.57, "C": 4133.0, "out_of_scope": False, "reason": "x"})
    assert got == {"Dq": ("tool_undetermined", "undetermined"), "B": ("tool_undetermined", "undetermined"),
                   "C": ("tool_given", "given")}


def test_a_2_0_0_result_without_sources_keeps_the_study_1_reading(tmp_path):
    body = {k: v for k, v in FIT_210.items() if not k.endswith("_source")}
    got = origins(tmp_path, body, {"Dq": 1740.0, "B": 728.57, "C": 4133.0, "out_of_scope": False, "reason": "x"})
    assert got == {"Dq": ("fit_copied", "fitted"), "B": ("fit_copied", "fitted"), "C": ("fit_copied", "fitted")}


def test_a_changed_value_names_the_source_of_the_last_fit(tmp_path):
    got = origins(tmp_path, FIT_210, {"Dq": 1700.0, "B": 728.57, "C": None, "out_of_scope": False, "reason": "x"})
    assert got["Dq"][1] == "fitted" and got["Dq"][0] in ("fit_changed", "fit_other_tool")
