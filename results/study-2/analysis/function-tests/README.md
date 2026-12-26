# Tests of single functions from the models' programs

Status: exploratory (post hoc, not preregistered). Recorded once; `reproduce.py` never runs these tests.

`verdicts.csv` holds one row per tested version of a function that a model wrote in the shell (condition B). The analysis
`repair` reads this table and nothing else from here. Its sha256 is in `../pins.toml`; the analysis stops when it differs.

| Column | Meaning |
|---|---|
| `run_id`, `task_id`, `function` | the run and the name of the function in it |
| `version` | `first`, `last`, or `only` when the function never changed; versions between were not tested |
| `kind`, `rests_on` | what the function calculates, and from which coefficients |
| `verdict` | `right`, `right up to a convention`, `right for another ion`, `right, but only nu = 10Dq`, `wrong`, `fails to run`, `placeholder`, `not testable` |
| `raw_verdict`, `share_of_matching_energies`, `detail` | the result of the matcher |
| `checked_by_hand` | the reason where a person set the verdict |

Paths of the machine are cut out of `detail`.

## How a function was tested

1. A function is cut out of the program together with the statements it needs. Whole programs are never run.
2. It runs alone in the sandbox, with at most 20 s and 1.5 GB.
3. Energies are compared at five sets of Dq, B and C with the levels of `tanabesugano` 2.1.0, within 1.1 cm-1. Coupling
   coefficients and Coulomb integrals are compared with `ref.py`, which agrees with `tanabesugano` and with SymPy.
4. About 100 verdicts were read by eye, mostly wrong ones. Three errors of the matcher were found that way and corrected.

A function is `not testable` when it rests on a file or module of the run, uses a forbidden name such as `open`, meets a
limit, or takes arguments that did not fit. A function that only calls another tested one is left out.

## Repeat it

This runs code that language models wrote. The scripts need macOS with `sandbox-exec` and refuse to start without it.
The sandbox blocks the network, new processes, reading the home folder and the repository, and writing anywhere but one
scratch folder. Use a separate Python environment with only NumPy 2.5.4, SciPy 1.18.1 and SymPy 1.14.0 for the functions.

```bash
export FUNCTION_TESTS_WORK=<empty folder outside the repository>
export FUNCTION_TESTS_PYTHON=<python of that separate environment>
cd results/study-2/analysis/function-tests/sandbox
RUN="uv run --locked --project ../../../../.. python -B"

$RUN proof.py       # first: every attempt but the write in the scratch folder must be blocked
(cd ../../../../.. && uv run --locked python -B results/study-2/analysis/function-tests/sandbox/dump.py)
$RUN slicer.py      # cut the functions out
$RUN plan.py        # choose a test from the names of the arguments
$RUN run.py out_c.jsonl coupling6,coupling4,ck,cubic2
$RUN run.py out_v.jsonl coulomb
$RUN run.py out_e.jsonl energy
$RUN match_c.py && $RUN match_v.py && $RUN match_e.py out_e.jsonl
$RUN aggregate.py && $RUN export.py
diff "$FUNCTION_TESTS_WORK/verdicts.csv" ../verdicts.csv
```

`refcheck.py` compares the reference with `tanabesugano`, `refsym.py` with SymPy (run it with an environment that has it).

The recorded run started some functions twice, after errors in the harness were corrected. From its recorded output all
steps but `run.py` were repeated with these files and gave `verdicts.csv` byte for byte. `run.py` was adapted to the
folders above and has not been run since; a function near the time limit can come out differently.
