# ts-mcp-bench

Benchmark of language models on Tanabe-Sugano ligand-field tasks under three tool conditions: no tools, a code
interpreter, and the TanabeSugano MCP server.

This repository holds the TS-MCP benchmark (`tsbench`) and the results obtained with it. Claude models and open-weight
models solve Tanabe–Sugano tasks: they fit Dq, B and C to the band positions of an absorption spectrum and decide which
of these parameters the bands determine. Every task is run under three conditions:

| Condition | The model gets | What it measures |
|---|---|---|
| **A** | no tools | what the model knows by itself |
| **B** | Bash in a sandbox with a fixed Python stack (numpy, scipy, sympy, matplotlib; no `tanabesugano`) | what it computes with a general code interpreter |
| **C** | the `tanabesugano` MCP server, nothing else | what it does with the domain server |

## The study

Six models, three Claude and three open-weight, worked on 53 tasks under the three conditions, three times each. This
gives 2862 runs. The study was preregistered before the first run.

| What | Where |
|---|---|
| Preregistration | [10.5281/zenodo.24841401](https://doi.org/10.5281/zenodo.24841401) |
| Tasks with reference values | `src/tsbench/data/tasks/v3/tasks.jsonl` |
| Results and analysis | `results/study-2/` |
| Code the runs were made with | commit `3785c7e94fbd6bbf8264b1a0a68785b078611806` |

The folder is called `study-2` because the repository also keeps an earlier study with its own task set and
preregistration ([10.5281/zenodo.23889782](https://doi.org/10.5281/zenodo.23889782)). Its results are in
`results/study-1/`. `results/README.md` compares the two.

## Reproduce the results

```bash
python results/study-2/unpack.py                 # unpack the runs and check every file
uv run --locked python results/study-2/analysis/reproduce.py --data runs/study2/confirmatory --check
mkdir check && cd check && python3 ../results/study-2/verify.py ..   # separate check of the main results
```

The second command computes every table and figure again, compares each file with the published one and checks 853
numbers against their tables. The third one recalculates the differences between server and shell and the counts of correct
runs and errors from the recorded scores, without any code of the benchmark. Neither calls a model. The runs need about 13 GB of disk space.
`results/study-2/analysis/README.md` leads from each figure back to its data.

## The pipeline in one picture

Every box names the command and the file or folder it reads or writes.

```mermaid
flowchart LR
  T["<b>task set</b><br/>src/tsbench/data/tasks/<br/>tasks.jsonl · tasks.sha256 · rubric.md"]
  C["<b>conditions A / B / C</b><br/>src/tsbench/data/conditions/<br/>data/prompts/ · data/schemas/"]
  P["<b>tsbench plan build</b><br/>→ plan.jsonl<br/>(plan.sealed.json if confirmatory)"]
  R["<b>tsbench run --plan … --out RUNS</b><br/>→ RUNS/&lt;model&gt;/&lt;condition&gt;/&lt;effort&gt;/&lt;task&gt;-k&lt;i&gt;.jsonl<br/>RUNS/inputs/ · README.md · MANIFEST.json"]
  S["<b>tsbench score --runs RUNS</b><br/>→ RUNS/scores.csv · rates.csv"]
  M["<b>tsbench metrics</b> · <b>tsbench stats families</b><br/>→ RUNS/metrics/*.csv · families.json"]
  F["<b>tsbench figures all --runs RUNS --out FIGS</b><br/>→ accuracy_by_model … code_listing<br/>(.pdf .svg .png .tif + .source.csv + .json)"]
  H["<b>tsbench report …</b><br/>views · gallery · comparison · dashboard · literature · coverage<br/>→ self-contained HTML pages"]
  T --> P
  C --> P
  P --> R
  C --> R
  R --> S
  T --> S
  S --> M
  S --> F
  M --> F
  S --> H
  R --> H
```

What each step guarantees:
- **task set** — generated deterministically (`tsbench tasks generate`), verified by hash (`tsbench tasks verify`).
- **plan** — every run that will be made, frozen with its prompt, model, condition, effort, repetition and the pinned
  environment; its `plan_id` is the hash of the run records.
- **run** — one `claude -p` call per planned run; the transcript is kept verbatim. The run folder also stores the
  **inputs** that made it: `inputs/commands.sh` (the exact commands, key values never written), `inputs/plan.jsonl`,
  `inputs/hashes.json` (task set, prompts, schemas, sandbox settings, B stack, versions) and a `README.md`.
- **score** — the answer of every transcript against the task's reference and tolerance (`scores.csv`), per task
  (`rates.csv`).
- **stats, figures, report** — read the score tables only; they never call a model.

## Quick start (no key, no cost)

```bash
uv sync --extra test --extra lint
uv run tsbench tasks verify                      # counts and hashes of the task set
bash tools/ci/e2e_dry.sh                         # the whole pipeline with the fake claude (pilot tasks) → build/ci/e2e/
tools/render_mock.sh                             # a demo run set made with the fake claude, every figure and page → mock-site/
tools/functional_test.sh --fake                  # the functional test, fake claude → functional-test/SUMMARY.html
uv run tsbench --help                            # every command
```

A real run needs Claude Code, an API key in the environment (`TSMCP_ANTHROPIC_API_KEY`, else `ANTHROPIC_API_KEY`) and, for condition B, the
fixed stack (`tsbench env b-stack`) and a passing sandbox probe (`tsbench env sandbox --probe`). `tsbench doctor` checks
all of it, makes no model call unless you add `--probe --out DIR`, installs nothing and never prints a key value.

## Where to read more

| Page | For |
|---|---|
| `results/README.md` | this study and the earlier one side by side: tasks, runs, checksums and analysis |
| `docs/pipeline.md` | the stages, their files, the hash chain and the CI pipeline |
| `docs/methods.md` | the task record, answer format, runs, run plan and metric definitions |
| `docs/functional-test.md` | the functional test of this repository and how to read its report |
| `src/tsbench/data/tasks/rubric.md` | the task classes, oracles and tolerances |
| `CONTRIBUTING.md` | setup, checks and conventions for changes |

## Licence and citation

Code MIT (`LICENSE`); published data and results CC-BY-4.0. Citation metadata: `CITATION.cff`.

## Availability

The benchmark, its task set, run plans and results follow the FAIR principles: they are findable, accessible,
interoperable and reusable through this repository and its archived releases. Further material is available on
written request to the maintainer.
