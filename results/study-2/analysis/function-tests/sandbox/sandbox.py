"""The command that starts a file of this folder inside the sandbox; run.py and proof use the same one."""
import os, pathlib, subprocess
from common import HERE, WORK
PY = pathlib.Path(os.environ["FUNCTION_TESTS_PYTHON"])   # python of an environment with numpy, scipy and sympy only
SCRATCH = WORK / "sandbox-tmp"

def command(file, *args):
    """Refuses to start without the macOS sandbox: a function of a model must never run outside it."""
    if not pathlib.Path("/usr/bin/sandbox-exec").exists():
        raise SystemExit("needs sandbox-exec of macOS")
    SCRATCH.mkdir(parents=True, exist_ok=True)
    base = subprocess.run([str(PY), "-I", "-c", "import sys; print(sys.base_prefix)"], capture_output=True, text=True,
                          check=True).stdout.strip()
    named = dict(SCRATCH=SCRATCH, HOME=pathlib.Path.home(), REPO=pathlib.Path(HERE).parents[4], BASE=base,
                 PYTHON=PY.absolute().parents[1], WORKER=pathlib.Path(HERE) / file)
    given = [x for k, v in named.items() for x in ("-D", f"{k}={pathlib.Path(v).resolve()}")]
    return ["/usr/bin/sandbox-exec", *given, "-f", HERE + "profile.sb", str(PY), "-I", "-B", HERE + file, *args]
