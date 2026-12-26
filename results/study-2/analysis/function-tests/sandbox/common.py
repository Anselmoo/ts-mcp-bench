"""Where the working files go: the folder named by FUNCTION_TESTS_WORK, which must lie outside the repository."""
import os, pathlib
HERE = str(pathlib.Path(__file__).resolve().parent) + "/"
WORK = pathlib.Path(os.environ["FUNCTION_TESTS_WORK"]).resolve()
if pathlib.Path(__file__).resolve().parents[5] in (WORK, *WORK.parents):
    raise SystemExit("FUNCTION_TESTS_WORK lies inside the repository")
WORK.mkdir(parents=True, exist_ok=True)
