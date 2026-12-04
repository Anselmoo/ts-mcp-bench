#!/usr/bin/env python3
"""Drop the page cache of the files a condition C server start reads, so that the next C run starts cold.

    uv run --frozen python tools/cold_cache.py [FOLDER ...]

Without arguments: <repo>/.venv, the Python installation its interpreter links to and the matplotlib cache of the
runs (TSBENCH_MPLCONFIGDIR, else ~/.cache/tsbench/matplotlib). Each regular file gets
posix_fadvise(POSIX_FADV_DONTNEED), which needs no root and changes no file; symlinks are not followed. A C run
right after it shows whether the runner's warm-up (tsbench.run.mcp_warm) brings the server under claude's 30 s
connect limit from a cold page cache: from a cold cache the server takes 30 to 35 s to answer initialize, warm
about 2 s. Linux only. No model call.
"""
from __future__ import annotations

import os
import pathlib
import stat
import sys

from tsbench.conditions import b_stack

REPO = pathlib.Path(__file__).resolve().parents[1]


def default_folders(repo: pathlib.Path = REPO) -> list[pathlib.Path]:
    venv = pathlib.Path(repo) / ".venv"
    python = (venv / "bin" / "python").resolve()
    return [venv, python.parents[1], b_stack.mpl_dir(os.environ)]


def evict(folders: list[pathlib.Path]) -> tuple[int, int]:
    """(files, bytes) whose page cache was dropped."""
    files = size = 0
    for folder in folders:
        for dirpath, _dirs, names in os.walk(folder):
            for name in names:
                try:
                    fd = os.open(os.path.join(dirpath, name), os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
                except OSError:
                    continue
                try:
                    st = os.fstat(fd)
                    if not stat.S_ISREG(st.st_mode):
                        continue
                    os.posix_fadvise(fd, 0, 0, os.POSIX_FADV_DONTNEED)
                    files, size = files + 1, size + st.st_size
                finally:
                    os.close(fd)
    return files, size


def main(argv: list[str]) -> int:
    folders = [pathlib.Path(a) for a in argv] or default_folders()
    files, size = evict(folders)
    print(f"page cache dropped for {files} files ({size / 1e6:.0f} MB) below: " + ", ".join(map(str, folders)))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
