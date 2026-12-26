"""The `ts_fit_spectrum` calls of a transcript, in call order, with what came back.

Status of a call:
    ok            the server returned a fit (`{"result": {...}}` with the fit fields)
    server_error  the server refused or failed and said why (`{"result": {"error": "..."}}`)
    tool_error    the client rejected the call before the server ran it (`is_error` true, e.g. schema validation)
    no_result     the transcript holds no result for the call (the run ended first)
    unparsed      a result came back that is not the JSON the server writes; counted, never guessed at

The misfits of two fits can be compared only when both use the same number of bands: a fit of as many bands as free
parameters is always exact. `uses_every_band` tells the fits of the whole spectrum from those of a part of it.
"""
from __future__ import annotations

import json
from dataclasses import dataclass

from tsbench.score.extract import Transcript
from tsbench_explore.reading import FOREIGN

__all__ = ["FIT_TOOL", "PARAMETERS", "FitCall", "bands_needed", "fit_calls", "uses_every_band"]

FIT_TOOL = "mcp__tanabesugano__ts_fit_spectrum"
PARAMETERS = ("Dq", "B", "C")


@dataclass(frozen=True)
class FitCall:
    index: int            # 0-based position among the fit calls of the run
    call_id: str
    status: str
    result: dict | None   # the fit fields when status is "ok"
    error: str = ""       # the server's message when status is "server_error"
    n_bands: int = 0      # bands sent with the call

    @property
    def ambiguous(self) -> bool:
        """The fit reports more than one acceptable minimum (`minima[*].ambiguous`)."""
        return bool(self.result) and any(m.get("ambiguous") is True for m in self.result.get("minima") or [])

    def determined(self, p: str) -> bool:
        """The returned value of `p` is a result of the fit, not the package default, the caller's input or a
        parameter the bands leave undetermined (tanabesugano 2.1.0, `<p>_source`)."""
        if not self.result or self.result.get(f"{p}_source") != "fitted":
            return False
        return p != "C" or (self.result.get("c_fitted") is True and self.result.get("c_is_default") is not True)


def bands_needed(task: dict) -> int:
    """Bands that belong to the complex: all that the prompt lists, less one when it says that one is foreign."""
    return len(task["bands_cm1"] or []) - (FOREIGN in task["prompt"])


def uses_every_band(fit: FitCall, task: dict) -> bool:
    """The server returned a fit, and the call sent at least the bands that belong to the complex."""
    return bool(fit.result) and fit.n_bands >= bands_needed(task) > 0


def fit_calls(tr: Transcript) -> list[FitCall]:
    results = {r["tool_use_id"]: r for r in tr.tool_results}
    calls: list[FitCall] = []
    for use in tr.tool_uses:
        if use["name"] != FIT_TOOL:
            continue
        uid, i = use["id"], len(calls)
        n = len(use["input"].get("observed_peaks_cm1") or [])
        got = results.get(uid)
        if got is None:
            calls.append(FitCall(i, uid, "no_result", None, n_bands=n))
        elif got["is_error"]:
            calls.append(FitCall(i, uid, "tool_error", None, got["content"][:500], n))
        else:
            try:
                body = json.loads(got["content"])["result"]
            except (json.JSONDecodeError, KeyError, TypeError):
                calls.append(FitCall(i, uid, "unparsed", None, got["content"][:500], n))
                continue
            if isinstance(body, dict) and set(body) == {"error"}:
                calls.append(FitCall(i, uid, "server_error", None, str(body["error"])[:500], n))
            elif isinstance(body, dict) and all(f"fitted_{p}" in body for p in PARAMETERS):
                calls.append(FitCall(i, uid, "ok", body, n_bands=n))
            else:
                calls.append(FitCall(i, uid, "unparsed", None, got["content"][:500], n))
    return calls
