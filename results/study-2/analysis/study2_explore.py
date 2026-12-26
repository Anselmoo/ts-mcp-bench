# %% [markdown]
# # Study 2: exploratory analyses (post hoc, not preregistered)
#
# Runs one analysis after the other and shows its question, the definition from its module, and its tables. All
# computation lives in `tsbench_explore`; this file only shows. Whole:
# `uv run --locked python results/study-2/analysis/study2_explore.py runs/study2/confirmatory`,
# or cell by cell in an editor that understands `# %%`.

# %%
import importlib
import pathlib
import sys

from tsbench_explore import ANALYSES, STATUS
from tsbench_explore.data import load

study = load(pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else "runs/study2/confirmatory"))
print(STATUS)


def show(name: str, rows: int = 8) -> None:
    """Question, definition and the first rows of every table of one analysis."""
    module, func = ANALYSES[name].split(":")
    module = importlib.import_module(module)
    result = getattr(module, func)(study)
    print(f"\n## {name}\n{result.question}\n\n{module.__doc__}")
    for table, (columns, data) in result.tables.items():
        print(f"{table} ({len(data)} rows)", "  ".join(columns), sep="\n")
        for row in data[:rows]:
            print("  ".join(str(row[c]) for c in columns))


# %%
for name in ANALYSES:
    show(name)
