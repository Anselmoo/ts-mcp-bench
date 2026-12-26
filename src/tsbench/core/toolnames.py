"""Tool names as the transcripts spell them. Claude Code names its shell tool `Bash`, but a model may call it `bash`
(Sonnet did in 15 condition-B runs of Study 1, and in two condition-B runs of the Study 2 pilot and calibration).
claude 2.1.332 does not run such a call: it answers with an error tool_result ("No such tool available: bash. Tool
names are case-sensitive: call Bash instead."). `is_bash` still counts it as a call to the shell tool, so that every
reader of transcripts counts the same attempts; whether a call ran is read from its tool_result
(`tsbench.score.score.calls_that_ran`, the `n_bash_calls_ran` column).
"""
from __future__ import annotations

__all__ = ["BASH", "is_bash"]

BASH = "Bash"


def is_bash(name: object) -> bool:
    """True for the shell tool, whatever its case (`Bash`, `bash`, `BASH`)."""
    return isinstance(name, str) and name.lower() == BASH.lower()
