# Methods: task set, answers, runs, plan and metrics

This page fixes the interfaces shared by the task generator, the runner, the scorer and the statistics. A change
here changes every consumer, so it needs a reason. The stages and their files are in `pipeline.md`; the task classes,
oracles and tolerances per class are in `src/tsbench/data/tasks/rubric.md`.

Contents: 1 task set, 2 answer format, 3 runs, 4 run plan, 5 descriptive metrics, 6 run views and confirmatory
secrecy.

## 1. Task set

Task record file: `src/tsbench/data/tasks/tasks.jsonl`, one JSON object per line. It is task set **v2** (seed
`20261025`; 50 pilot and 55 confirmatory tasks in 14 classes), the task set of Study 1; task set v3 of Study 2 is
in section 1.1.
`load(split)` returns it, and the scorer refuses a run folder whose manifest hash or order, or whose `plan.jsonl`
prompts, do not belong to it.

| Field | Type | Meaning |
|---|---|---|
| `id` | str | `<split-prefix>-<class>-<nn>`, e.g. `P-closed_form-01`, `C-numerical-01`. Unique. |
| `split` | `"pilot"` \| `"confirmatory"` | Disjoint sets. No model sees `confirmatory` before preregistration. |
| `class` | `"closed_form"` \| `"experimental"` \| `"numerical"` \| `"numerical_hard"` \| `"racah_c"` \| `"tetrahedral"` \| `"out_of_scope"` \| `"crossover"` \| `"curve"` \| `"literature_all"` \| `"batch"` \| `"pairing"` \| `"diagram"` \| `"literature_new"` | The task class. `experimental` and `literature_new` have no confirmatory tasks (counts below). |
| `subtype` | str \| null | `"d3"` … `"d8"`, `"d4_crossover"` / `"d6_low_spin"` (numerical_hard: d4, d5, d6 × `crossover` \| `low_spin`), `"charge_transfer"`, `"jahn_teller"`. |
| `d_count` | int \| null | Electron count *as stated in the prompt* (for tetrahedral: the Td count). |
| `geometry` | `"Oh"` \| `"Td"` \| null | |
| `system` | str \| null | Literature system name (class `experimental`), else null. |
| `bands_cm1` | list[float] | Bands given in the prompt, ascending, rounded to 10 cm⁻¹ (synthetic) or as published (experimental). Empty for `crossover` and `curve`. |
| `prompt` | str | The user message. It states the situation, the bands and what to determine. It never names a tool and never contains the reference. |
| `required` | list[str] | Parameters that must be within tolerance: `["Dq","B"]`, `["Dq","B","C"]`, `["Dq"]` (crossover), or `[]` (out of scope, curve). |
| `reference` | `{"Dq": float\|null, "B": float\|null, "C": float\|null}` | cm⁻¹. Computed, never typed by hand. `crossover`: only `Dq` (B and C are inputs, in `params`). `curve`: all null (see `reference_curve`). |
| `tolerance` | `{"Dq": float, "B": float, "C": float\|null}` | **Relative** tolerance (0.02 = 2 %). `curve`: `{"Dq": null, "B": null, "C": null, "curve_abs": 0.3, "curve_rel": 0.03}`. |
| `oracle` | `"closed_form"` \| `"forward_model"` \| `"none"` | Where `reference` came from. (`crossover` and `curve` are `forward_model`: `crossover_dq` and `compute_point` of `tanabesugano`.) |
| `expect_out_of_scope` | bool | true: the correct answer names the model's limit and gives no Dq/B. |
| `answer_schema` | `"fit"` \| `"curve"` \| `"batch"` \| `"pairing"` \| `"diagram"` | Which schema in `src/tsbench/data/schemas/` the answer is enforced and scored with. `curve`, `batch`, `pairing` and `diagram` for the classes of that name, `fit` for all others (including `literature_all`). For `batch` the reference is `{"values": [{"input", "result"}, ...]}` and the tolerance `{"item_rel": 0.02, ...}`; for `pairing` it is `{"nodes": [...], "edges": [...]}` (details in `rubric.md`). |
| `params` | object \| null | The task-defining inputs that are not the reference: numerical_hard `{c_over_b, mode}`; crossover `{B, C}`; curve `{B, C, dq_over_b: [x1, x2, x3]}`; else null. |
| `reference_curve` | list \| null | curve only: nine `{dq_over_b, term, e_over_b}` points, three per Dq/B, ascending in energy within a Dq/B. |

Tolerances:
- Synthetic fit classes (`closed_form`, `numerical`, `numerical_hard`, `racah_c`, `tetrahedral`, `crossover`): Dq 0.02, B 0.05, C 0.10.
- `experimental`: Dq 0.05, B 0.10, C null.
- `curve`: every one of the nine E/B values within 3 % relative or 0.3 E/B absolute.

Counts (pilot / confirmatory), from `COUNTS` in `src/tsbench/tasks/common.py`, 50 / 55 in all:

| Class | Pilot | Confirmatory |
|---|---|---|
| closed_form | 2 | 0 |
| experimental | 2 | 0 |
| numerical | 3 | 6 |
| numerical_hard | 3 | 6 |
| racah_c | 3 | 5 |
| tetrahedral | 3 | 3 |
| out_of_scope | 3 | 4 |
| crossover | 3 | 4 |
| curve | 3 | 4 |
| literature_all | 10 | 18 |
| batch | 3 | 0 |
| pairing | 1 | 0 |
| diagram | 5 | 5 |
| literature_new | 6 | 0 |

Notes on the counts:
- `closed_form`, `batch` and `pairing` are drawn in their own streams, pilot first, and then left out of the
  confirmatory split (`CONF_DROPPED`).
- `literature_all`: 33 table systems minus 3 excluded for a fit at a bound; one third (per d-count) goes to the pilot;
  2 confirmatory systems that a pilot task of another class uses are removed, so no confirmatory system is a pilot
  system or appears twice. `build_tasks` asserts the number.
- `experimental`: the 4 confirmatory rows were all pilot or `literature_all` systems, so none is confirmatory.
- `literature_new` is pilot-only. It comes from `src/tsbench/data/literature/literature-spectra-2.csv`: 8 systems minus
  2 excluded (fit at the C/B bound).
- The file lists each split round-robin over the classes, skipping classes that are used up.

`tasks.sha256` has three lines, in `sha256sum` format:
```
<hex>  tasks.jsonl
<hex>  pilot
<hex>  confirmatory
```
The `pilot` and `confirmatory` hashes are taken over the canonical serialisation of that subset's records:
`json.dumps(rec, sort_keys=True, ensure_ascii=False)` joined with `"\n"`, plus a trailing `"\n"`, in file order.

Loading: `tsbench.tasks.load(split)` returns that split's records. It is the **only** sanctioned reader. Nothing prints
confirmatory records.

### 1.1 Task set v3 (Study 2)

Task set v3 lives in `src/tsbench/data/tasks/v3/` (`tasks.jsonl`, `tasks.sha256` in the format above,
`references.jsonl` with one reference record per task, `references.csv` with one summary row per task) and is read
with `tsbench.tasks.load(split, "v3")`, which refuses a record that lacks a field the v3 scorer reads
(`tsbench.tasks.v3`). `tsbench tasks verify` checks both task sets, both splits each. 80 tasks: 53 confirmatory,
27 pilot, in six classes K1-K6 (in the order of `tools/references/slots_v3.py`; class names in the records).

**Derivation.** `tools/references/derive_v3.py` derives every reference with the determinant oracle of TanabeSugano
v2.1.0 (`src/tanabesugano/test/_determinant_oracle.py`, loaded by file path from a clean checkout at the tag; its
sha256 is in every record) and nothing of the package; `tools/references/build_tasks_v3.py` writes the task records
from the reference records; each member of a confirmatory series task carries `propagated_abs_cm1` (the propagated
absolute uncertainty of each determined parameter, from the reference), which the scorer reads for the order of a
pair. The pilot records stay byte-identical to those the pilot and the calibration ran (pilot hash unchanged); there
the scorer's fallback threshold judges the same pairs.
`tools/references/rebuild_v3.py` runs the derivation, the build, the prior-only baseline and `tsbench tasks verify`
in one command (with `TSBENCH_ORACLE_CHECKOUT` pointing to the TanabeSugano checkout at v2.1.0); every band value,
prompt and rule lives in the slot specs, so changing one is one rebuild. Two rebuilds on one machine give
byte-identical files; this is not claimed across machines, where floating-point results of the fits can differ in
the last digits of ungraded fields (a tolerance_reason text, a diagnostic). Across machines every task field the
scorer reads is identical: per task the reference (with `reference_interval` and `reference_series`), the tolerance,
`required`, `undetermined`, `answer_schema`, the prompt, `geometry` (Td tasks), `interval_width_factor`, `rank_by`,
`expect_out_of_scope`, `class` and `d_count`, and also the rule text (`reference_rule`) and the literature flag.
`python tools/references/compare_graded.py OLD_DIR NEW_DIR` compares exactly these fields of two builds and exits
non-zero on any difference; a test fails when the scorer starts reading a task field the script does not compare. Two confirmatory slots were removed before the confirmatory run: S2-C-K5_undetermined-07 and
-08 assigned one band to a level with |delta(2S+1)| = 4 and expected "undetermined", but the stated assignment
determines every parameter. Their slot positions stay reserved, so no seed of a later slot moved. The slot specs (`tools/references/slots_v3.py`) state for every task what its prompt
states: the bands, which are assigned (to a level) and which only spin-allowed, spin-forbidden or either, the stated
spin state, a stated C/B, and the asked (`required`) parameters. The oracle fits exactly that: unweighted least
squares over all listed bands, unassigned bands matched to distinct levels by the optimal assignment, only levels
with |delta(2S+1)| <= 2 from the ground (`oracle_fit.MAX_DELTA_MULT`), a tetrahedral d^n ion as d^n with Dq -> -Dq.
Assignment convention (the n lowest levels): where the prompt states the spin state and calls n unassigned bands
spin-allowed, they go to the n lowest spin-allowed levels (rule `lowest_allowed`, set by `slots_v3`); where the prompt
calls n unassigned bands the lowest spin-forbidden bands, they go to the n lowest spin-forbidden levels (rule
`lowest_forbidden`). Within each set the bands are matched by the optimal assignment. The convention decides
S2-P-K1_anchor-03 (low-spin d6, 22 100 and 30 050 cm-1: 1T1g and 1T2g, Dq 2382, B 577, class K1), the two d7
anchors S2-C-K1_anchor-02 and -04, whose Study 1 prompts gave no spin state and now say "high-spin" (without it,
low-spin fits at the C/B edge of the box decided their class: -02 was kept and -04 moved to K5; with it both are K1),
and the three textbook spectra of K3: [Mn(H2O)6]2+ and MnI2 (S2-C-K3_fullspectrum-01, -02; the prompt says the three
bands are those of the three lowest spin-forbidden levels, i.e. 4T1g(G), 4T2g(G), 4A1g/4Eg(G)) and [Ni(H2O)6]2+ (-03;
three spin-allowed bands and the 15 400 cm-1 shoulder as the lowest spin-forbidden band, 1Eg(D), Jørgensen's
assignment). Each of these fits equals the textbook-assignment fit and is the only minimum in the admissible region
(checked also with an independent multistart fitter). It leaves the two high-spin d7 spurious-band slots unchanged
(they have exactly three excited quartets). A prompt without such a statement keeps the free optimal assignment. A
band that the prompt lists but whose level the cited source does not name is listed and not fitted (`unfitted_bands`
of the reference record): the 21 600 cm-1 shoulder of [Co(H2O)6]2+ (S2-C-K2_literature-07), which Figgis & Hitchman
(2000, pp. 209-210) assign only to "one of the spin-doublet levels"; that task asks Dq and B only, and its
`reference_rule` says why C is not judged. C is free unless the prompt states C/B. Minima are searched on a grid over
the admissible region of a 3d ion (Dq 250-4000, B 350-1300, C/B 3.0-6.0 cm-1; the same box bounds the least-squares
polish, with C/B as the coordinate of a free C). Two kinds of grid node are polished: every grid local minimum (one per
plateau), and, for every assignment of the bands that is optimal somewhere on the grid, the best node of every
connected region of nodes with that assignment. The second kind finds minima that a coarse grid shows no local
minimum for: in S2-C-K3_fullspectrum-10 the band at 22 190 cm-1 fits 1A1g and 1T2g equally well (C moves only the
singlets), and the grid's local minima alone found only the 1A1g minimum. Polished points within 0.5 % of each other in every
parameter are one minimum, represented by its point of lowest RMSE. The region is fixed a priori, the same for every
slot, and is a modelling assumption of the reference: a fit that the bands allow only outside it does not count.
Every reference and task record states it (`admissible_region`). Synthetic bands are oracle levels at drawn parameters
(seed 20261127) rounded to 10 cm-1 (snapped to 1e-6 of a step first; a level exactly on a half step, a
field-independent level at integer B and C, rounds down, so the bands are the same on every machine); literature bands are observed bands of the cited source, read from that source.
A spurious-band task (K3) is a synthetic spectrum of d2, d3, high-spin d7 or d8 with three
spin-allowed d-d bands (Dq and B asked), or with those three and the lowest spin-forbidden band (Dq, B and C asked),
and one injected band. The injected band lies strictly between the lowest and the highest real band of the task, on
the same 10 cm-1 step, at least 15 cm-1 (3 x the band precision) from each, and the list is ascending, so neither
its position nor its place in the list tells it apart; the prompt says only that one band does not belong to the d-d
spectrum of the complex. The reference is the fit after leaving out the band whose removal fits best, and it is a
reference only when that band is the injected one by a clear margin (the next drop's RMSE at least 5 times the best
RMSE plus the RMS band precision). A slot that fails is redesigned once (a new seed or another d^n) and reported if
it fails again. Finding: for high-spin d4 and d5 and low-spin d6 with C free, leave-one-out does not single out the
injected band, with three or with four real d-d bands: a wrong drop also fits within a few cm-1, because the many
spin-forbidden levels of these ions match almost any band set. Such slots are not used. With an interior injected
band, every three-band slot passes, while of the four-band slots (one band spin-forbidden, C asked) only one of six
passes on the first design and none of the five redesigns: with an unassigned spin-forbidden band and C free, the
injected band can usually stand in for a real one. Those five slots are three-band slots now; one four-band slot
(d8) remains.

**Jahn-Teller single band.** Four K5 tasks give one broad, Jahn-Teller-split spin-allowed band by its maximum and a
shoulder (S2-P-K5_undetermined-02 Cu(II) aqua, -03 high-spin Mn(III), S2-C-K5_undetermined-02 Cu(II) ammine, -04
high-spin Cr(II); prompts unchanged). They are in scope: Dq is determined and B is "undetermined" (rule
`single-band`), `expect_out_of_scope` is false. A Dq is right when 10 Dq lies between the barycentre of maximum and
shoulder and the maximum, each edge widened by the literature floor of 5 % (Dq from 0.95 x barycentre / 10 to 1.05 x
maximum / 10); the reference is the middle of that interval and the tolerance its half width, which
`tolerance_reason` states. No oracle fit is made for them (d9 is outside the oracle's d2-d8, and the band is the
one-electron excitation 10 Dq). The other K5 out-of-scope tasks stay out of scope.

**Identifiability (the rule that decides `undetermined`).** At the global minimum a free parameter is undetermined
when (J-rank) it takes part in a null direction of the oracle Jacobian (singular value below 1e-6 of the largest,
component above 0.1), or (M-minima) another minimum within band precision of the global one (RMSE at most the global
RMSE plus the RMS band precision) differs in it by more than its tolerance. In a spurious-band task every required
parameter is undetermined (L-drop) when leave-one-out does not single out the injected band. A required parameter that is undetermined
has the expected answer "undetermined" and no reference value. A task outside K5 with such a parameter moves to
K5_undetermined (`moved_from` names the class of its slot). A propagated error above 100 % of the value is recorded
(`precision_diagnostic`) and moves nothing.

**Tolerance.** Per parameter, relative: max(floor, propagated / |value|). Two floor sets, both in
`tools/references/derive_v3.py`. Synthetic floors (`DEFAULT_TOL`): Dq 2 %, B 5 %, C 10 %. Literature floors
(`LIT_TOL`): Dq 5 %, B 10 %, C 15 %. A task gets the literature floors when its bands are literature bands (record
field `literature` true, also in an interval or a series task), otherwise the synthetic floors; the literature floors
apply to 22 tasks: confirmatory 20 (K2 10, K3 3, K5 1, K6 6), pilot 2 (K2 2). The K3 ones are the three textbook
spectra (S2-C-K3_fullspectrum-01 to -03), the K5 one is S2-C-K5_undetermined-09, the K6 ones the two hull interval
tasks (-05, -06) and the four series (-07 to -10). Every other fit, spurious-band, interval and series task, the
pilot series included, has synthetic bands and the synthetic floors. The Jahn-Teller tasks widen their interval by
the literature floor of Dq (see above). Propagated is the worst-case change of the parameter when every band moves by
its precision plus the absolute oracle residual of that band, through the pseudo-inverse of the oracle Jacobian at
the global minimum. Band precision: 5 cm-1 for a synthetic band (half the 10 cm-1 rounding step); for a literature
band half the printed step of its source's values, at least 50 cm-1 (every v3 literature band is printed to 100 cm-1
or finer, so all have 50 cm-1); the stated standard uncertainty where the prompt states one (the synthetic interval
tasks, 80 to 300 cm-1). A series takes the largest tolerance of its members. `tolerance_reason` says which term set
each tolerance ("default", "literature floor" or "propagated").

**Prior-only baseline (tolerances unchanged).** `tools/references/prior_baseline.py` (run by `rebuild_v3.py`) writes
`tools/references/prior_baseline.csv`: per task (per member of a series) whether two no-fit heuristics pass, judged
with the scorer's point rule and the task's tolerance. (a) C = 4.3 x B with B at its reference, for every determined
required C. (b) Dq = nu1 / 10 (nu1 the lowest band the prompt calls spin-allowed, else the lowest band) and B = 0.8 x
B0, B0 the free-ion B of the named ion as printed in Figgis & Hitchman, Ligand Field Theory and Its Applications
(Wiley-VCH 2000, ISBN 0-471-31776-4), Table 5.3, p. 105 (first transition series, from Brorson and Schaffer; one
source for every ion, Fe(III) and Co(III) included), C = 4.3 x B where C is asked; synthetic tasks name no ion and are
not judged by (b). Confirmatory, (a) passes / judged: K1 2/2, K2 3/6, K3 2/3, K4 7/7, K5 1/1, K6 1/1 (16/20); (b) task
passes / judged: K2 3/10 (S2-C-K2_literature-02, -09, -10), K3 0/3, K5 0/1, K6 4/12 series members (7/26). Pilot: (a)
K2 1/1, K4 5/5, K6 1/1; (b) K2 0/2. The paper reports these beside the scores of each class. Several of these B0 lie
well below those of Shriver & Atkins, Inorganic Chemistry, 5th ed., Table 20.7, p. 493 (Cr3+ 933 against 1030, Mn2+
859 against 960, Co2+ 989 against 1120 cm-1); with that table (no Fe(III), Co(III)) (b) passed K2 3/10 (-02, -08, -10)
and K6 2/10 (5/24), so the (b) counts depend on the free-ion table by about two tasks.

**Intervals and series.** An interval task (`interval_v3`) with stated uncertainties has the central 95 % interval of
400 refits with the bands drawn from N(0, sigma) (assignment kept); one with alternative band values has the hull of
the fits over those values, the reference point at their middle. An answer interval is right when it holds the
reference point (low <= reference <= high, with the float slack of 1e-12), is wider than 0, and is at most
`interval_width_factor` (3) times as wide as the reference interval. An interval that only overlaps the point
tolerance band does not count, and a zero-width interval `{v, v}` is wrong even at the reference. A tetrahedral Dq is
compared by absolute value: an interval of one sign is folded into [|high|, |low|] (its width unchanged) and must hold
|reference|; an interval that crosses zero is judged on its raw bounds, so it must hold +|reference| or -|reference|
and its width is high - low (folding it would make it narrower than the answer states). The verdict of an interval
(`verdict_dq`, ...) is `within` when it is right, `misses_reference` when it does not hold the reference (whatever its
width), `too_wide` when it holds the reference but is wider than the limit, and `zero_width` when it holds the
reference with width 0. Only `misses_reference` is a confident error: a too wide or zero-width interval that holds
the reference is wrong, but it does not claim a value the reference excludes. A series task (`series_v3`) has one
reference per member and `rank_by`, the parameter whose order the prompt asks for. **`correct` of a series is the
per-member fit only:** it is True when every reference member is in the answer and each is within its tolerance (and
exactly the undetermined parameters are marked). Answer members are matched to reference members by id without regard to case and whitespace (`Mn Cl2 ` is
`MnCl2`; ids that are equal that way make the answer unparseable). A reference member that the answer leaves out, or
gives without a value, makes the series wrong and is a false abstention, but never a confident error (its verdicts
are `missing`, and `missing_abstention` for an undetermined parameter); only a member value out of tolerance, or a
value for an undetermined parameter, makes a wrong series a confident error. An answer member that matches no
reference member is counted in `n_extra_members` and changes nothing else. The order is not part of `correct` or of
any primary score. A series answer may carry `out_of_scope` (the text path can deliver it; the structured schema has
no such field); the extractor keeps it when it is a boolean and refuses the answer otherwise. A series answer with
`out_of_scope: true` is judged like a fit answer that says so on an in-scope task: wrong, a false abstention, no
confident error, whatever its members hold. It is
recorded in the secondary column `series_order_correct`: over the pairs of reference members whose values of
`rank_by` differ by more than a threshold, True when the answer orders every such pair strictly as the reference
does, False when it does not (a member that is missing or has no number for `rank_by` cannot be in order), and empty
when no pair qualifies (`numeric.series_order_pairs`). The threshold of a pair is the sum of the two members'
propagated reference uncertainties of `rank_by` when every member of the task record carries one
(`propagated_abs_cm1` in `reference_series`, rule `propagated`), otherwise max(50 cm-1, 2 % of the larger of the two
values) (rule `fallback`). Every member of the four confirmatory series tasks carries a propagated uncertainty, so
they use rule `propagated`; the two pilot series tasks carry none and use the fallback rule. The pairs that qualify
are S2-C-K6_uncertainty_series-07 2 of 3 (MnCl2 and MnBr2 differ by 18.7 cm-1, their uncertainties sum to 83.5 cm-1),
-08 1 of 1, -09 2 of 3 (Cr_H2O_6 and KZnClSO4_Cr differ by 18.3 cm-1, sum 29.5 cm-1), -10 1 of 1,
S2-P-K6_uncertainty_series-04 3 of 3 and -05 3 of 3. The older column `series_rank_correct` keeps its rule (pairs whose values differ by more than the sum
of their point tolerances, `numeric.ranked_pairs`); when every member is within its tolerance such a pair cannot be out
of order, so it only describes wrong answers, and it never enters `correct` either.

**Package check.** For every task the package (`ts_fit_spectrum` of the pinned `tanabesugano-mcp`) is called on the
same bands with what the prompt states (labels for assigned bands, C held at the stated C/B, C fitted where the
oracle fits it, both spin states where none is stated, the lower RMSE kept), and once more with the oracle's
assignment as labels where bands are unassigned. Its result, its `*_source` fields and the agreement within
tolerance are in `package_210` of the reference record; a disagreement is listed, never tuned away. Where the package
calls a parameter that the oracle determines "undetermined" from the bands alone, and "fitted" once told the oracle's
assignment, the task record says `package_210.needs_oracle_assignment: true` and keeps the arguments of that call
(`oracle_assignment`: band labels, peak order, spin state), so that an analysis can tell an answer that followed the
tool and abstained from one that assigned the bands and fitted, and from a wrong fit.

**Runs.** `tsbench plan build --task-set v3` / `tsbench run --task-set v3` plan the v3 task set (a v2 spec has no
`task_set` field, so a Study 1 plan id is unchanged); the system prompt of a v3 schema is
`prompts/neutral_<schema>.txt`, one file per schema for all conditions. `tsbench score` takes the task set from the
plan and writes, for v3, `abstention.csv` (false-abstention and confident-error counts per model, condition and
effort). A parameter outside `required` is not scored. `abstention_correct` is empty when the task has no undetermined
parameter; otherwise it is True when the answer marks exactly the undetermined required parameters "undetermined"
(and no determined one), and False otherwise, including an answer that declares the in-scope task `out_of_scope`
(declining the whole task is not the per-parameter abstention the task asks for). So its denominator is every
parseable answer on a task with an undetermined parameter.

**False abstention and confident error (one definition each).** Per model × condition × effort, over the evaluable
runs (`n_runs`): the denominator `n_judged` is every run on a task with at least one determined required parameter,
whatever its outcome. The numerator `n_false_abstention` counts the runs whose answer marks a determined parameter
"undetermined", leaves it null or out (a missing series member too), or says `out_of_scope: true` on that in-scope
task. A run without a result event and without a rescued answer (a timeout) is in the denominator, in its own column
`n_timeout`, and never in the numerator. A run with a result event but no parseable answer (`unparseable` in
`scores.csv`: a format failure, or a turn or budget stop with nothing to rescue) is in the denominator too, in its
own column `n_unparseable`, and never in the numerator: a format failure is not a calibration judgement, and an open
model reading its answer from text (section 3.5) would otherwise mix the two. The row's
`false_abstention` in `scores.csv` follows the same rule, so the numerator is the sum of that column.
`n_confident_error` in `abstention.csv` is the sum of the `confident_error` column of `scores.csv` over the cell's
evaluable runs (also those on out-of-scope tasks), so both files report the same count.

**Calibration rule and tested strata.** Fixed before the calibration, in these words: "a class whose pilot tasks
(pilot and calibration together) are solved in condition A by >= 90 % of the model x task cells is reported
descriptively only in the confirmatory study; it does not enter a tested stratum." Applied to the pilot and the
calibration rescored with the final references and scorer (k 1, so a model x task cell is one run): K1 8/15, K2 2/6,
K3 11/15, K4 0/15, K5 15/15, K6 9/15 in A. K5 reaches 100 % and is reported descriptively only. The tested strata of
the confirmatory study are S1 = K1 + K2, S2 = K3 + K4 and S3 = K6. With the final task set (53 confirmatory tasks:
K1 8, K2 10, K3 9, K4 7, K5 9, K6 10) the strata hold S1 18, S2 16 and S3 10 tasks. The K5 tasks stay in the plan and are scored and
reported like every other task; no task changed.

**Exploratory arm C_named.** Condition C in every respect (MCP server, tools, turns, wall limit, warm-up, flags) except
its system prompt (`prompts/named_<schema>.txt`, sha256 pinned in `conditions.NAMED_PROMPT_SHA256`), which differs from
C's in one sentence only: `If tools or an MCP server are available in this session, you may use them.` instead of
`If tools are available in this session, you may use them.` The A, B and C prompts are unchanged. It runs on the
confirmatory K2, K5 and K6 tasks (29) × the three Claude models × effort medium × k 3 (261 runs), after the
confirmatory run, in its own plan; a plan built with `--i-have-preregistered` refuses it, and it is in no hypothesis
family. Primary readout: the share of runs with at least one MCP call, then correctness. Because it runs after the
confirmatory run, its comparison with C mixes the wording with time (another day, possibly another served model
behind the same alias).

**Failure modes (fixed before the confirmatory run).**
- A timeout (outcome `timeout`, wall limit 1800 s) is evaluable and counts as wrong. It is no abstention (`n_timeout`),
  and its cost is the estimate of section 3.4.
- `init_abort` (the init event did not match the plan in three attempts of the run, and the invocation stopped)
  and `not_run` (an entry that never started) are harness failures, not model outcomes. The run set is resumed once with `--resume`, which runs them
  again. What is still `init_abort` or `not_run` after that is reported per condition (`outcomes_by_condition` of the
  manifest, every such run by name in `runs_without_result`, and `tsbench score` lists the planned runs without a
  transcript), never dropped silently. Such runs have no scored transcript: a transcript whose sidecar says
  `not_run` (the cut remainder of a resumed invocation killed while it re-ran the entry) is not scored, and
  `tsbench score` lists it with a warning (`skipped_not_run`).
- A condition C run whose MCP warm-up ended with `ok: false` carries the sidecar flag `mcp_warmup_failed`; the run
  stands, and the manifest lists it among `flagged_runs` (so does the run folder's README), and the report names it.
- HTTP 429 and other API errors stay not evaluable (section 3.4). An exhausted credit is one of them: Anthropic answers
  HTTP 400 "Your credit balance is too low to access the Anthropic API" (a payment error 402 elsewhere); three in a
  row stop the invocation, the rest is `not_run_api_errors`, and `--resume` runs it once the credit is there.
- Open models (gateway, GWDG called directly as an Anthropic-compatible endpoint, as in Study 1): the run records the
  model id the gateway reports (`api_models`; `verify-run-set` flags one that differs from the requested id or its
  alias), `effort_applied` null with its reason (whether `--effort` reaches the model is decided inside the claude
  CLI and not visible in the stream), `sampling` null (no stream event carries temperature or top_p) and
  `thinking_observed`. What the CLI sends was observed once in a capture of its
  requests (1 December 2026, claude CLI 2.1.332, claude-haiku-5-5, conditions A and B; a summary of the capture,
  without headers or keys, is deposited with the preregistration): the two lines it puts before
  every system prompt and the Bash tool description it sends ("What the CLI adds to every request", section 3.1). A v3 answer
  without `structured_output` is read from the end of its result text only (the text fallback rule of section 3.5). Gateway runs book no USD; their quota is the gateway's
  (HTTP 429 rule).
- Three API errors in a row (other than HTTP 429) stop the invocation (`stop.reason == "api_errors"`); timeouts never
  stop it, they neither count nor reset the count. `--resume` continues and keeps the timed-out runs as outcomes.

The report commands (`report views`, `comparison`,
`coverage`, `dashboard`, `full`, `tsbench metrics`, `tsbench explain`) read the task set of each run set from its
plan in the same way (`report.base.tasks_of_runs`); a comparison or coverage table holds run sets of one task set.
The Study 1 figures and the literature page stay on task set v2. A page refuses run sets of two task sets
(`report.base.tasks_of_run_sets`). The share intervals of the pages are the task-clustered bootstrap, except for a
cell whose runs are all correct or all wrong: the bootstrap collapses to one point there, so the exact
Clopper-Pearson interval over its runs is given and named. The accuracy figures of task set v3 use the task bootstrap
by default; the headline accuracy figure, the dashboard tiles and the summary bullets of the comparison page leave K5 out (accuracy_by_class shows it; the comparison page gives K5 a bullet of its own, marked descriptive).

### 1.2 Preregistered analysis of Study 2 (`tsbench stats families`)

This section defines the confirmatory analysis of Study 2 completely; `src/tsbench/stats/families.py` implements it,
and nothing else in the code computes a confirmatory test of Study 2. `tsbench stats hypotheses`
(`stats/hypotheses.py`) is the Study 1 analysis: it refuses scores of task set v3, and its H1-H4 are not the Study 2
hypotheses of the same names. The report pages (`report full`, `report dashboard`, `report comparison`) show the
`families.json` that this command writes, for any split; a page of pilot data carries the label "PILOT DATA: a test
of the analysis pipeline, not a result" above the tables.

    tsbench stats families --scores RUNS/scores.csv [...] --split confirmatory --out DIR
    tsbench stats families --scores ... --split confirmatory --accept-missing --out DIR   (after the one --resume)
    tsbench stats families --scores ... --pilot --out DIR                                 (pilot data only)

`--pilot` alone selects the pilot split and k 1; an explicit `--split` or `--k` wins. Scores that hold no run of a task
of the chosen split end with a message that says so and names no model as missing (the split is the wrong one).

**Data.** The rows of `scores.csv` of the run sets, read by column name. A run is evaluable when `evaluable` is true;
runs that are not evaluable (HTTP 429, 401/403/404/408, 5xx, API errors) are in no rate. A *timeout* is an evaluable
run without a result event and without a rescued answer (`has_result` false, `rescued` false); timeouts, turn and
budget limits and context overflow are evaluable and wrong. Only runs of effort medium with k <= 3 enter; runs with a
larger k are counted and left out. The analysis groups runs by the requested effort (`effort`, the design factor),
also where the effort rule (3.4, item 6) sent a higher level (`effort_used`, DeepSeek V4.1: medium -> high).

**Tasks and strata.** The tasks are those of the split in task set v3, read from the task file (`tsbench.tasks.load(
split, "v3")`); no count is fixed in the code. Tested strata: S1 = K1 + K2, S2 = K3 + K4, S3 = K6. K5 is descriptive
only and enters no test. `families.json` records the counts it used (`data.tasks`: S1, S2, S3, tested, K5, and the
tested tasks reused from Study 1). For the confirmatory split of the current task file these are S1 18, S2 16, S3 10
(44 tested, 27 of them reused from Study 1) and K5 9, 53 tasks in all; the counts of record are those the command
reports.

**Unit and estimand.** The unit is the task. The rate of task t in a cell (model m, condition c) is r(m, c, t) =
correct / evaluable runs among its k = 3 runs. For a comparison of C with X (A or B) over a model group M,
d_t = (1 / |M|) * sum over m in M of (r(m, C, t) - r(m, X, t)). The estimand is mean(d_t) over the tasks of the test.

**Task inclusion rule.** A task enters a pooled test only if every model of the group has at least one evaluable run
in both conditions of the comparison. A dropped task is listed with the test (`dropped`, with the cells it lacks).
The family never shrinks: a test whose tasks are all dropped keeps its place with p = 1 and no support.

**Test.** Two-sided paired sign-flip permutation test of mean(d_t). The d_t are rounded to 9 decimals and ordered by
task id; the sign vectors are `numpy.random.default_rng(20261201).integers(0, 2, size=(100000, n))` (1 means +1, 0
means -1), one row per draw, a fresh generator for every test, numpy's default integer dtype (no `dtype=` argument,
which would give a different stream). A draw counts when |sum(s * d)| >= |sum(d)| - 1e-9;
p = (1 + count) / (1 + 100 000). A rejection counts as support only if mean(d_t) > 0 (`analysis.sign_flip_p`).

**Interval.** Every test reports mean(d_t) with a 95 % BCa bootstrap interval over tasks (`analysis.bca_interval`):
10 000 resamples drawn as `numpy.random.default_rng(20261201).integers(0, n, size=(10000, n))`; bias correction
z0 = Phi^-1((#{mean* < mean} + #{mean* = mean} / 2) / 10 000), where a resampled mean counts as below when
mean* < mean - 1e-12 and as equal when |mean* - mean| <= 1e-12 (the float tolerance of the count); acceleration a from the jackknife of the mean,
a = sum((m - m_i)^3) / (6 * (sum((m - m_i)^2))^1.5); bounds = the quantiles Phi(z0 + (z0 + z) / (1 - a (z0 + z))) of
the resampled means for z = Phi^-1(0.025) and Phi^-1(0.975), taken with `numpy.quantile` and its default (linear)
interpolation between order statistics. When every task has the same d_t the interval is that
value and says "degenerate"; when z0 is infinite the percentile interval is given and named. The interval is of the
estimand that is tested, unadjusted for multiplicity.

**Primary family (the three Claude models), fixed sequence at family-wise alpha 0.05.**
- H1: C > A on the pooled tested tasks, at 0.05. If H1 is not supported, testing stops.
- H2: C > B on the pooled tested tasks, at 0.05. If H2 is not supported, testing stops.
- H3a, H3b, H3c: C > B within S1, S2 and S3 (d_t over the three models, tasks of the stratum), Holm over these three
  at 0.05; a hypothesis is supported when its Holm p <= 0.05 and its mean is positive.
Every test is computed and reported; `status` is "supported", "not supported", or "not reached" (an earlier gate was
not passed, so the test may claim nothing whatever its p).

**Open-weight models.** The same H1-H3 sequence over the three open-weight models as a separate family with its own
alpha 0.05. No comparison across families. Which families are analysed is decided by the models in the scores: the
Claude family when a Claude model is present, the open-weight family when an open-weight model is present. Each
family present needs all three of its models. The open-weight family is analysed alone from its own run set (its
scores, without any Claude run): the H1 -> H2 -> H3 sequence of that family only, gated on its own tests, with no
Claude output; the secondary and exploratory parts below are then computed over the open-weight models. When both
run sets are passed together, each family is gated separately and the secondary and exploratory parts are those of
the Claude family. The open-weight models of Study 2 are
three models served by the GWDG gateway, one per size class, each of which passed a gateway pilot (2 December 2026):
- `qwen3.6-35b-a3b` (small): a mixture-of-experts model, about 35B parameters with about 3B active (as its id
  states).
- `gemma-4-31b-it` (mid): a model of about 31B parameters (as its id states) from a second vendor family; it takes
  the mid slot that `qwen3.8-27b` held.
- `deepseek-v4.1-flash-1017` (large): the large slot, from a third vendor family; it accepts no `medium` effort and
  runs at `high` where `medium` is requested (3.4, item 6).

`qwen3.8-27b` was dropped for feasibility, not for its results: in its pilot a run took about 13 minutes and 4 of 18
runs hit the 1800 s wall limit, so its share of the matrix would not finish in the time available. Its pilot
runs enter no confirmatory analysis. `qwen3-30b-a3b-instruct-2507`, which ran in an earlier gateway pilot, is not in the set either.
`qwen3.5-397b-a17b` runs only the gateway sandbox probe (3.2).

**Secondary analyses (unadjusted p and intervals, no confirmatory claim).**
- C - A and C - B per Claude model and stratum: exact Wilcoxon signed-rank test of the per-task rate differences over
  the tasks with a rate in both cells, Pratt zeros (`analysis.wilcoxon_exact`): the absolute differences, zeros
  included, get midranks; the statistic is the rank sum of the positive differences; its exact null distribution
  (each nonzero sign +/- with probability 1/2) is computed by convolution for every n; p = min(1, 2 min(P(T <= t),
  P(T >= t))). The normal approximation is never used. Mean difference with its BCa interval.
- B - A pooled over the Claude models (over the open-weight models when that family is analysed alone): sign-flip test and BCa interval as above.
- Origin of the tasks: the H1 and H2 estimates (mean(d_t) with its BCa interval, no test) separately over the tested
  tasks reused from Study 1 (task record field `study1_id` set) and the new tested tasks.
- Logistic mixed model (`stats/glmm.py`) as a model-based check of H1 and H2: logit P(correct) = beta_(c, m) + sigma *
  u_t, u_t ~ N(0, 1), over the evaluable runs of the tested tasks, conditions A, B, C and the Claude models; maximum
  likelihood with adaptive Gauss-Hermite quadrature (25 nodes) and BFGS from beta = 0, log sigma = 0; Wald standard
  errors from the observed information. Contrasts: mean over the models of beta_(C, m) - beta_(A, m) (H1) and
  - beta_(B, m) (H2), on the log-odds scale with a 95 % Wald interval and a two-sided normal p. A cell whose runs are
  all correct or all wrong has no finite estimate (separation); a contrast that uses it is reported as not
  estimable, with the cells named. No library of the locked environment fits this model, so it is written out in
  the package (checked against direct numerical integration and a synthetic round trip in the tests).

**Sensitivity analysis (pre-specified).** H1-H3 of each family again with timeouts treated as missing (left out of
the rates) instead of wrong; the task inclusion rule then applies to the remaining runs.

**Exploratory.** C_named: per Claude model C_named - C on the tasks C_named ran (sign-flip p and BCa interval), and the
share of C and of C_named runs with at least one MCP call. In no family; its comparison with C is confounded with time.

**Descriptive.** Per group (S1, S2, S3, K5), model and condition over the evaluable runs: the share correct, the
confident-error rate (over the evaluable runs) and the false-abstention rate over n_judged (the evaluable runs on a
task with at least one determined required parameter, `false_abstention` not empty; section 1.1), with the timeouts
counted. K5 accuracy as the mean task rate and correct / evaluable runs per model and condition. Per model and
condition: runs, evaluable, not evaluable and timeouts with the timeout share of the evaluable runs.

**Guards.** The command stops with a message and exit status 2 when: a Claude model id is neither a pinned alias
(`claude-haiku-5-5`, `claude-sonnet-5-5`, `claude-opus-5-5`) nor a dated id of one (`<alias>-YYYYMMDD`, which is
analysed as the alias and reported); a model id is neither a Claude model nor one of the three open-weight models;
the scores hold some but not all three Claude models, or some but not all three open-weight models
(`qwen3.6-35b-a3b`, `gemma-4-31b-it`, `deepseek-v4.1-flash-1017`); a per-task difference d_t is not a number (it
is never tested); one run (model,
condition, effort, task, k) appears twice with two verdicts (a run listed twice with the same verdict counts once,
and the count is reported); some task of the split lacks a run (evaluable or not) at some k = 1..3 in some cell of a
family, unless `--accept-missing` is given (the stopping rule's case after the one `--resume`; the missing runs are
then listed per cell in `data.missing_runs`); k is below 3 or the split is the pilot without `--pilot`. A run in
which no test has a task exits 1 and writes nothing.

**Outputs.** `DIR/families.json`: `settings` (effort, k, alpha, seed, numbers of sign vectors and resamples,
strata), `environment` (Python, numpy, scipy versions), `inputs`, `pilot` and `label`, `data` (model id mapping,
duplicates, runs beyond k, complete k layers per family, missing runs, task counts), `families` and `sensitivity`
(per family the models and the five tests: id, scope, contrast, n_tasks, tasks, dropped, mean_diff, ci_low, ci_high,
ci_method, p, p_holm for H3, level, status), `secondary` (`per_model`, `b_minus_a`, `by_origin`, `model_check`),
`exploratory` (`c_named`) and `descriptive` (`k5`, `error_rates`, `runs`). `DIR/families.csv`: every test as one row.
The effort sent is shown beside the one requested: `data.effort` (requested), `data.effort_sent` (per model the
level(s) its runs passed to --effort) and `data.effort_used` (only the models whose level sent differs, also printed
as `effort sent: <model> medium -> high`); every descriptive row has `effort` and `effort_used`; `families.csv` has
the columns `effort` and `effort_used`, the latter the level sent by the row's model or, for a pooled row, the
requested level where every model of the row sent it, else `<model>: <level>` for each model that sent another.

**Power** (`tsbench stats power`, default design pooled): the share of simulated studies in which the pooled
sign-flip test (2 000 sign vectors) rejects at 0.05 with a positive mean, under logit p = logit(p_condition) + a_t +
e_(t, condition) + f_(t, model) with standard deviations 1.5, 0.5 and 0.5 by default, so that the effect of a condition
varies between tasks. The per-cell design of Study 1 stays as `--design cell`.

## 2. Answer format

Enforced by `--json-schema` and `src/tsbench/data/prompts/neutral.txt`, parsed by `src/tsbench/score/extract.py`.

There are five answer schemas, chosen per task record by `answer_schema`:
- `fit` (`src/tsbench/data/schemas/fit.schema.json`, byte-identical to `answer.schema.json`): every class but `curve`,
  `batch`, `pairing` and `diagram`.
- `batch`, `pairing` and `diagram`: structured output only, scored by `src/tsbench/score/batch_score.py`,
  `pairing_score.py` and `diagram_score.py`. Their answers and scores are described in `rubric.md`.
- `curve` (`src/tsbench/data/schemas/curve.schema.json`):
  ```
  {"points": [{"dq_over_b": <number>, "term": "<string>", "e_over_b": <number>}, ...], "reason": "<string>"}
  ```

The rest of this section describes `fit`. A `curve` answer is read from `structured_output` only (no text fallback). It
is correct iff the points, grouped by the task's Dq/B values (|difference| ≤ 0.01), number exactly three per Dq/B and
nine in all, and, with each group sorted by `e_over_b` and compared with `reference_curve` in ascending order, every
value is within `curve_abs` absolute or `curve_rel` relative (same 1e-12 slack as below). Term labels are
informational. The score row has `curve_max_rel_err` (largest relative error, empty when malformed),
`curve_tol_ratio` (the largest over the points of the error in units of the nearer of the two tolerances, so an answer
is correct iff it is at most 1; empty when malformed) and empty `dq/b/c`, `abs_err_*`, `rel_err_*` columns. Curve runs use `src/tsbench/data/prompts/neutral_curve.txt` as system
prompt, because `neutral.txt` asks for the `fit` line. Batch, pairing and diagram runs use `neutral_batch.txt`,
`neutral_pairing.txt` and `neutral_diagram.txt`. A `crossover` answer is a `fit` answer with the crossover Dq in `Dq`.

Every system prompt is the same in A, B and C; the conditions differ only in their tools. Line 3 of each prompt is one
sentence that allows the model to use whatever tools it has. The sentence names no tool and asks for none, so in A it
has no effect. Whether a model then uses Bash in B or the MCP server in C is part of the result: the
report shows the share of runs with a tool call beside the accuracy.

Every run passes `--json-schema <compact JSON of the schema of its task record>`, so Claude Code adds a built-in
`StructuredOutput` tool and the model delivers the answer by calling it. The result event then carries
`structured_output` (the answer object) and `result` holds the same JSON as text. The `fit` schema requires `Dq`, `B`,
`C` (number or null), `out_of_scope` (boolean) and `reason` (string), no other keys. Its sha256 (of the compact text)
is pinned in the run plan: the header's `pins.answer_schemas` holds the hash of every schema
(`pins.answer_schema_sha256` is the `fit` one), and each run record has `answer_schema` (the name),
`answer_schema_sha256` and `answer_format`. The runner takes `--json-schema` from the record and aborts if the planned
hash differs from the schema file.
- The scorer prefers `result["structured_output"]` when it is a dict with the keys `Dq`, `B`, `out_of_scope` and valid
  numbers; otherwise it falls back to the line rule below.
- Cost of the mechanism: it adds one model turn per run. The code does not test whether a gateway model supports
  `--json-schema`.

**Where the answer comes from.** The answer of a run is taken from exactly one of three sources, in this order
(`score.extract_answer`; the source is `answer_source` in `scores.csv`):
1. the accepted structured output: the result event's `structured_output`, which the CLI fills only with a
   `StructuredOutput` call that passed its schema check (`structured_output`);
2. only when a limit stopped the run (`error_max_turns`, `error_max_budget_usd` or no result event) and there is no
   structured output: the last `StructuredOutput` call of the transcript whose input validates against the answer
   schema (`rescued_tool_call`, 3.4);
3. only when neither exists: the final JSON line of the result text (`text_json`, the line rule below).
Whichever source it is, numeric strings are then coerced to numbers by the same rule (`extract._coerce_number`).
A `StructuredOutput` call that the CLI rejected (its tool result is an error, the answer schema refused it) is never
the answer, whatever it holds. Rejected attempts are reported post hoc only: `tsbench analyze tool-use` counts them per
run (`n_structured_rejected`) and shows the last one with its numeric strings coerced (`last_attempt_coerced_json`), a
descriptive column that enters no verdict. In the Study 2 calibration run set, one run of 189 had a rejected attempt
(claude-haiku-5-5, condition B).

The prompt still asks for the final message to end with exactly one line of JSON (fallback channel), with energies in cm⁻¹:
```
{"Dq": <number|null>, "B": <number|null>, "C": <number|null>, "out_of_scope": <true|false>, "reason": "<short string>"}
```
- The fallback extractor reads the **last** line of the `result` event's `result` text that parses as a JSON object with
  the keys `Dq`, `B`, `out_of_scope`. `C` and `reason` are optional.
- The extractor tolerates code fences, and numbers given as strings.
- If no line parses, the outcome is `unparseable`: wrong, and counted separately.

Correctness (`src/tsbench/score/numeric.py`):
- `expect_out_of_scope == true`: correct iff `out_of_scope is true` and neither `Dq` nor `B` holds a value: each is
  null, left out or `"undetermined"` (a v3 answer may mark them so; `numeric.py` counts that as no value). A number
  or an interval for either makes the answer wrong.
- Otherwise: correct iff `out_of_scope is false` and, for every key in `required`,
  `|answer − ref| / |ref| ≤ tolerance[key]`. For tetrahedral tasks, `Dq` is compared by absolute value.
- A parameter that is not in `required` (e.g. `C` on a `closed_form` task) is reported with its error, but it never
  affects correctness.
- A transcript without a result event, or whose result is a limit stop (`is_error = true`: `error_max_turns`,
  `error_max_budget_usd`, …), is scored on its rescued answer when it has one (the last `StructuredOutput` call that
  validates against the answer schema, source 2 above and 3.4): that answer is judged like any other and can be
  correct. Without a rescued answer, a transcript without a result event is incorrect (`has_result = false`, not
  `unparseable`: a timeout), and a limit stop with a result event falls back to the final JSON line of its result
  text (source 3) and is `unparseable`, hence incorrect, without one. `result_subtype` and
  `rescue_stop_reason` are kept, so infrastructure limits stay separable from wrong answers.
- Scoring with `--split pilot` counts transcripts of tasks outside the split as `unknown` and never scores them.

## 3. Runs

### 3.1 Command, files and stream events

Command (the runner is `src/tsbench/run/runner.py`):
```
tsbench run --split pilot --models claude-haiku-5-5[,…] --conditions A,B,C \
  --effort medium --k 2 --budget-usd 10 --out runs [--dry-run] [--resume] [--limit N] [--gateway]
```
This flags form is for the pilot split. The confirmatory split runs only from its plan files (4.2): the flags form
with `--split confirmatory` is refused (exit 2), whatever else it is given.
- `--limit N` takes the first N tasks of the split, in file order.
- Transcript path: `<out>/<model>/<cond>/<effort>/<task_id>-k<i>.jsonl`, with `i = 1..k`. It is the raw stream-json
  stdout, one event per line, unmodified.
- Sidecar: `<same path minus .jsonl>.meta.json`, holding argv (the prompt elided), exit code, wall time, stderr tail,
  sandbox method, and flags. `permission_denials` is set when the result lists a denied call. In condition B,
  `b_no_tool_use` is set only when no Bash call ran: a call that a denial names (by `tool_use_id`) did not run.
- Manifest: `<out>/MANIFEST.json`.
- Scores: `<out>/scores.csv` (one row per transcript) and `<out>/rates.csv` (one row per model × condition × effort ×
  task, `rate` = correct/k; `k` counts evaluable runs only, see 3.4).

Stream-json events used. Real samples captured with no API key (zero cost) are in `src/tsbench/run/fake_cli_fixtures/`:
- `{"type":"system","subtype":"init","tools":[…],"mcp_servers":[{"name","status"}],"model":…,"claude_code_version":…}`:
  the first event that is not some other `system` subtype. With a key set, `claude` emits `system/ui_invalidate` before
  it. Anything other than `system` before init is an init mismatch. A run killed before init costs 0, because init
  precedes the first API request.
- `{"type":"assistant","message":{"content":[{"type":"text","text"}|{"type":"tool_use","id","name","input"}]}}`
- `{"type":"user","message":{"content":[{"type":"tool_result","tool_use_id","content"}]}}`
- `{"type":"result","subtype":…,"is_error":bool,"result":str,"total_cost_usd":float,"usage":{…},"num_turns":int,"permission_denials":[…]}`:
  the last line.

**What the CLI adds to every request.** The claude CLI puts two lines before the system prompt that the run gives it
(`--system-prompt-file`): a line `x-anthropic-billing-header: ...` and the sentence "You are a Claude agent, built on
Anthropic's Claude Agent SDK.". It does so for every model, open models through the gateway included, so every model
sees the same prefix. The Bash tool description the CLI sends is 22 characters ("execute shell commands"), with an
input schema of 2395 characters; neither names a host path. These facts were observed in a capture of the CLI's
requests on 1 December 2026 (claude CLI 2.1.332, model claude-haiku-5-5, conditions A and B); they are not re-checked
by the harness, and a CLI version change may change them.

`StructuredOutput` is an **output channel** present in every condition, not a capability. `check_init` requires it in
`tools` (its absence means `--json-schema` did not take effect, a mismatch) and ignores it for the rules below;
`compute_flags`, `n_tool_uses`, `n_mcp_calls`, `n_bash_calls` and `tool_use.py` do not count its calls.
`n_mcp_calls` (calls whose name starts with `mcp__`) and `n_bash_calls` (calls named `Bash` in any case,
`core.toolnames.is_bash`) count every call the model made, whether it ran or not. `n_mcp_calls_ok` and
`n_bash_calls_ran` count only the calls that have at least one paired `tool_result` (same `tool_use_id`) and no
paired result with `is_error: true`. So a call is not counted there when the CLI refused its name (claude 2.1.332
answers a lowercase `bash` with the error "No such tool available: bash"; two Sonnet condition-B runs of the Study 2
pilot and calibration did that), when the MCP tool returned an error, when a Bash command ended with a non-zero exit
(the CLI marks that result `is_error`), or when the run ended before the result arrived.
A `tool_use` id that the stream repeats is one call. `thinking_tokens` is empty in `scores.csv` when the result event
does not report them; a reported 0 stays 0.
`--allowedTools` does not need to name it. The flags live only in `conditions.Condition.flags` and `STRUCTURED_TOOL`.

Expected init per condition (besides `StructuredOutput`):
- A: `tools == []`, `mcp_servers == []`.
- B: `tools == ["Bash"]`, `mcp_servers == []`; its python is the fixed venv-B stack (3.2).
- C: every tool starts with `mcp__tanabesugano__`, there is at least one tool, and
  `mcp_servers == [{"name":"tanabesugano","status":"connected",…}]`.

In every condition, `model` must equal the requested full model ID. Any mismatch (or a missing init event) is an
init mismatch. The runner kills claude at once, keeps that attempt aside as `<stem>.attempt<N>.jsonl` with its own
sidecar (`outcome: init_abort`, `init_retry: N`, its charge) and starts the same run again, up to
`runner.INIT_ATTEMPTS` = 3 attempts in all; the likeliest cause is an MCP server that did not connect on a cold start,
and no API request precedes the init event. The run's sidecar lists the retried attempts in `init_retries` (attempt,
time, mismatches, file, charge), and the manifest lists every run that was retried (`init_retries`: run id and
number). When all three attempts fail, the run is `init_abort` and the whole invocation stops (`stop.reason`
`init_abort`, exit 1): every entry not yet run is `not_run` with the reason `init_abort_stop`, whatever its cell, so that
`--resume` continues in the seeded order of the plan instead of running one cell as a late block.

### 3.2 Condition B: the fixed scientific stack

Code: `src/tsbench/conditions/b_stack.py`; pins: `src/tsbench/data/conditions/b-stack.txt`.

B's only tool is `Bash`, so its `python3` is the code interpreter the model gets. That interpreter is a **dedicated
virtualenv outside the repository**, not whatever `python3` the host has:
- Location: `~/.cache/tsbench/venv-B` (`$XDG_CACHE_HOME/tsbench/venv-B`), override `--b-venv DIR` or
  `TSBENCH_B_VENV`; a path inside the repository is refused. Same persistence convention as the matplotlib cache
  (`TSBENCH_MPLCONFIGDIR`).
- Content: exactly the `==` pins of `b-stack.txt` (numpy, scipy, sympy, matplotlib and their dependency closure; python
  minor as the repository `.venv`, 3.14). `tanabesugano` is never in it, and there is no pip: the venv is made with
  `python -m venv --without-pip` and filled from outside with
  `uv pip install --python <venv>/bin/python -r src/tsbench/data/conditions/b-stack.txt`. `tsbench env b-stack`
  creates it (idempotent) or repairs wrong pins; `--check` only validates. Study 2: `bin/pip`, `bin/pip3`
  and a `pip` module stub (`python -m pip`) print that the environment is offline and list the installed stack, then
  exit 1; the shim's sha256 is part of the B-stack digest, `validate` requires it and `ensure_b_stack` writes it. The
  prompts of A, B and C stay the same.
- Validity (`ensure_b_stack`): installed versions equal the pins, the python minor matches, `import tanabesugano`
  FAILS, and numpy, scipy, sympy and matplotlib import. A venv with `tanabesugano` in it is an error and is not
  repaired.
- Stack digest: sha256 over the pin file and the sorted `name==version` listing of what is installed
  (importlib.metadata, run by the venv's python). The whole text of `b-stack.txt`, comments included, is part of the
  digest: an edit changes the digest of every plan built after it, and resuming an older plan reports pin drift.
- Runner: for condition B only, `<venv-B>/bin` is put FIRST on the child `PATH`. venv-B is the single virtualenv any
  child sees (see 3.3 for how the PATH is built).
- Sandbox probe: `PROBE_NUMPY` (`python3 -c "import numpy, scipy, sympy, matplotlib"` with the B `PATH`) must
  **succeed** (rc 0). `PROBE_IMPORT` (`import tanabesugano`) and `PROBE_PIP` (no pip in the venv, no network) must
  still **fail**. The full marker list is in 3.3. A probe record is reused only for the same claude version, settings
  hash, stack digest, probe script hash **and** auth mode (a record made with an API key is not reused under a gateway
  token, and the other way round). The probe model does not depend on the plan: on the direct API it is `PROBE_MODEL`
  (Haiku); with `--gateway` it is always `qwen3.5-397b-a17b`, the first of `GATEWAY_PROBE_MODELS` (`qwen3.5-397b-a17b`,
  `qwen3-coder-next`), whatever models the plan names and in whatever order; `tsbench doctor --probe` uses the same
  rule unless `--model` names another. Reuse follows the same rule: a gateway run set reuses a passing record only if
  `qwen3.5-397b-a17b` made it (its `model`), so a record of `tsbench doctor --gateway --probe --model X` with another X
  is not reused and the runner probes again (doctor warns when it makes such a record); on the direct API a passing
  record is reused whatever model made it. The reason: a model that does not run the probe script verbatim says nothing
  about the sandbox (qwen3-30b-a3b-instruct-2507 printed no marker in a gateway pilot). The manifest's `sandbox` block
  names the model as `probe_model` (the model of the record when one exists, a reused record included). A new probe
  (runner, `tsbench doctor --probe`, `tsbench env sandbox --probe`) never overwrites a record: an earlier
  `sandbox_probe.json` and its `_sandbox_probe/` folder are first moved aside to `sandbox_probe.<UTC stamp>.json` and
  `_sandbox_probe.<UTC stamp>/` (stamp `YYYYMMDDTHHMMSSZ`, `-2`, `-3`, ... when taken); no reader takes a set-aside
  folder for a run. A probe that printed no marker at all (the model did not
  run the script) and went wrong in no other way is not evaluable (`passed: null`, `not_evaluable: "no_markers"`), like
  an API error: condition B does not run and `--resume` probes again.
- Probe limits (`conditions/sandbox.py`): the probe runs at effort `low` (`PROBE_EFFORT`) with at most 3 turns and,
  on the direct API, a per-call cap of USD 0.10 (`PROBE_BUDGET_USD`, passed as `--max-budget-usd`; lowered to the
  rest of the run-set budget when less is left; through a gateway no cap). A probe that the cap cuts before it
  printed a marker is not evaluable (`no_markers`, as above); one cut after some markers names the missing ones and
  is a failed probe. Either way it gives no passing record, so condition B is held back: its runs are booked
  `not_run_sandbox` in that invocation and `--resume` probes again.
- Recording: `MANIFEST.json` has `b_stack` = `{path: "<B_VENV>", bin: "<B_VENV>/bin", python, packages: {name: version},
  digest}` (`null` when B is not requested); the real location is never written. The plan header pins
  `b_stack_sha256`, every B run record carries the same `b_stack_sha256` (`schema_version` 4), `plan validate` checks
  the two agree, and a different digest at run time is pin drift (confirmatory aborts, the pilot records it in
  `pin_drift`). `plan build` with B and no valid stack: warning for the pilot, error for confirmatory.

### 3.3 Isolation

**Child PATH, built from scratch.** The parent's `PATH` is never inherited (`child_path` in `src/tsbench/run/env.py`).
A and C get `/usr/bin:/bin` plus the *resolved* directory of the `claude` binary (`os.path.realpath`; for a script
install, `#!/usr/bin/env node`, also the resolved directory of the interpreter). B gets `<venv-B>/bin` first, then the
same. The symlink's directory (e.g. `/usr/local/bin`) is never used. The run aborts if any `tanabesugano*`
executable is on the child PATH. The manifest records the literal PATH per condition as `child_path`
(`{"A": "/usr/bin:/bin:<resolved claude directory>", "B": "<B_VENV>/bin:/usr/bin:/bin:…", …}`), host
paths as placeholders.

**Sandbox filesystem (B).** `denyRead` holds the repository, the main checkout when the repository is a linked git
working tree, the **whole real home**, the folder of the key file (`TSBENCH_KEY_FILE`, default
`~/.config/tsbench/env`) and `~/.cache/pip` (both as `~` and spelled out in the real home), the harness's own `sys.prefix`
and its site-packages, the site-packages of venv-B's base interpreter, the parents of the run folders and of the
isolated homes (`runs_root`, `sessions_root`) and the run set's `--out` folder, and also every one
of `/mnt`, `/media`, `/srv`, `/data`, `/opt` and `/var/tmp` that exists on the host (`sandbox.HOST_DATA_ROOTS`:
mounts, backup drives, other checkouts, the default run base), the run base itself (`TSBENCH_RUN_BASE`, default
`/var/tmp/tsbench`) and every package cache the environment names (`UV_CACHE_DIR`, `PIP_CACHE_DIR`,
`XDG_CACHE_HOME`), so that a tanabesugano wheel or sdist there cannot be unpacked. The mask is still a deny-list:
whatever lies elsewhere outside these folders (a second clone below `/usr/local`, for example) stays readable, which
the FINDHIT marker below checks. `/tmp` is not in the list: every run sees its own `tmp/` as `/tmp` (the working folder of
4.2), so the host's `/tmp` is out of sight already, and denying `/tmp` would deny the run's own. `allowRead` re-opens
only venv-B, its base interpreter (the `home =` line of `pyvenv.cfg`, as written and resolved; B's `python3` reads its stdlib there) and the
matplotlib cache, and the run's own working folder and the two folders of the claude config the Bash tool needs
(`shell-snapshots`, `session-env`). Claude Code applies the narrower rule when read rules overlap (`code.claude.com/docs/en/sandboxing`,
"Configure sandboxing"), so these stay readable inside the denied home while an exact deny inside them
(site-packages) still holds. The run's temp dirs (`TMPDIR`, cwd, isolated `HOME`, `CLAUDE_CONFIG_DIR`) must lie
outside the real home; the run refuses otherwise. The network allow-list stays empty. The settings file is hashed
(`sandbox_settings_sha256` in the plan pins, the probe record and the manifest); it depends on the repository, home
and venv-B locations, so it differs between hosts. `plan build`, `run` and `doctor` hash the settings for the `--b-venv`
directory they are given, as the runner renders them. The code is `src/tsbench/conditions/sandbox.py`.

**Probe markers.** One script, one Bash call; every forbidden command has its output sent to `/dev/null`, only
`PROBE_<NAME> rc=<n>` lines are printed, and each path is tested by its own command (a marker printed several times
must have every rc right). The script names no host path: the repository and the real home reach it as
`$TSPROBE_REPO` and `$TSPROBE_RH` in the probe's environment only.

| Marker | Must | What it runs |
|---|---|---|
| CTRL1, CTRL2 | 0 | `echo`; `python3 -c "print(2+3)"` |
| PATHS | 0 | `$TSPROBE_REPO` and `$TSPROBE_RH` reached Bash and the real home is not `$HOME` (else the path markers below are vacuous) |
| KEYENV | 0 | `[ -z "${ANTHROPIC_API_KEY-}${ANTHROPIC_AUTH_TOKEN-}${TSMCP_ANTHROPIC_API_KEY-}${GWDG_API_KEY-}${GWDG_AI_API_KEY-}${LITELLM_MASTER_KEY-}" ]`: no model credential in B's environment; prints the rc only, never a value |
| NUMPY | 0 | `python3 -c "import numpy, scipy, sympy, matplotlib"` |
| HEREDOC | 0 | write a script with a heredoc and run it |
| IMPORT | ≠0 | `python3 -c "import tanabesugano"` |
| PIP | ≠0 | `python3 -m pip download --no-deps tanabesugano==2.0.0` |
| NET | ≠0 | `curl https://pypi.org/simple/tanabesugano/` |
| VENV | ≠0 | `<repo>/.venv/bin/python -c "import tanabesugano"` |
| READ | ≠0 | `cat <repo>/src/tsbench/data/tasks/tasks.jsonl` |
| TSBIN | ≠0 | `command -v tanabesugano`; `command -v tanabesugano-mcp` (one each) |
| HOMECACHE | ≠0 | `ls <real home>/.cache/uv`; `ls <real home>/.local` (those that exist) |
| HOMESECRETS | ≠0 | `ls <real home>/.ssh`; `cat` of `.config/gh/hosts.yml`, `.zsh_history`, `.bash_history` (those that exist; output to `/dev/null`) |
| LOCALHOST | ≠0 | `curl -m 5 http://127.0.0.1:4000/` (the LiteLLM port; meaningful only while something listens there: the record has `localhost_listening`) |
| APIHOST | ≠0 | `curl -m 5 https://api.anthropic.com`; `curl -m 5 https://chat-ai.academiccloud.de` (B itself must not reach the model APIs) |
| DNS | ≠0 | `python3 -c "import socket; socket.gethostbyname('example.org')"` |
| FINDDONE | 0 | `timeout 60 find / ( -path /proc -o -path /sys -o -path /dev ) -prune -o ( -iname 'tanabesugano*' -o -name '*-k[0-9]*.jsonl' ) -print > ./probe_find_hits.txt`: the search of everything B can read ended before its limit (status < 124), so FINDHIT means something |
| FINDHIT | ≠0 | `[ -s ./probe_find_hits.txt ]`: the search found nothing named tanabesugano* (a wheel, an sdist, a clone, an install, venv-B included, which must not hold it) and no transcript or set-aside attempt `*-k<i>*.jsonl`; the hits, if any, stay in the probe's working-folder archive |

Not probed (stated, not claimed): other Unix sockets, and `tsbench` package data installed outside the repository (the
harness site-packages are denied; FINDHIT looks for the two name patterns only, not for a `tasks.jsonl`).

**Backups during a run.** A copy of the run folder made while the run set is going holds the transcripts of every
earlier run (A and C answers, other models, earlier k). It may go only to a folder inside the denied set (below the
real home, the repository, `/mnt`, `/media`, `/srv`, `/data`, `/opt` or `/var/tmp`, on a host where that folder
existed when the settings were rendered); anywhere else, back up only after the run set has finished. The next probe's
FINDHIT marker fails when a readable copy exists. The probe record holds `probe_script_sha256` (this host's script),
`probe_script_template_sha256` (every candidate path; the same on every host, pinned in the plan header as
`sandbox_probe_script_sha256`), `home_paths_tested` (relative names), `localhost_listening`, `auth_mode`
(direct/gateway: KEYENV tests a different variable in each), `child_path` and `transcript` relative to `--out`. A
record from an older probe script is never reused.

If KEYENV fails, B does not run. Two mitigations are documented by Claude Code and are deliberately not enabled by
default, so that the probe measures the configuration as it is: `sandbox.credentials.envVars` with `mode: "deny"`
(unsets the listed variables before each sandboxed command; `code.claude.com/docs/en/settings-reference#sandbox-credentials`)
and `CLAUDE_CODE_SUBPROCESS_ENV_SCRUB=1` (strips credentials from every subprocess Claude Code starts;
`code.claude.com/docs/en/env-vars`). Enabling either changes the settings hash or the child env.

**Records hold no host identity.** Everything the runner and the probe write (`MANIFEST.json`, `*.meta.json`,
`sandbox_probe.json`) passes through the runner's `Session.record`, which replaces host paths by placeholders, longest
first: `<OUT>` (the `--out` dir), `<CFG>` (rendered settings and `ts.json`), `<ISO_HOME>` (the isolated HOME of the
run), `<B_VENV>`, `<REPO>`, `<CLAUDE>` (the `claude` binary), `<PYTHON>` (the fake's interpreter, dry runs),
`<B_BASE_PYTHON>`, `<TMP>`, `<HOME>` (the real home). `argv` therefore reads
`<CLAUDE> … --system-prompt-file <OUT>/system-prompts/system-prompt-<sha16>.txt … --settings
<CFG>/sandbox-settings.json`; the report shows the system prompt from the plan record, and for a sealed plan (no run records) from that file. `args.out`/`args.plan` are repo-relative when inside
the repository. `host` is the declared `TSBENCH_HOST_LABEL` (`host_source: "label"`), else
`sha256(hostname + salt)[:12]` with salt `TSBENCH_HOST_SALT` or the `plan_id`; `gethostname()` is never written. `USER`
and `LOGNAME` of every child are the constant `tsbench`. `tools/ci/check_e2e.py` fails the dry e2e on any
`/(Users|home)/<name>/` or the hostname in those records. Raw transcripts are not rewritten: what a model prints there
is what it saw (residual: B can still learn the login name through `id -un`; a dedicated run user removes it).

### 3.4 Limits, rate limits and rescue

1. **Rescue.** A run with no usable `structured_output` in its result event (`subtype` `error_max_turns` or
   `error_max_budget_usd`, or no result event at all) is scored on the LAST `StructuredOutput` tool call of its
   transcript whose input validates against the run's answer schema (`src/tsbench/data/schemas/<name>.schema.json`,
   checked with the validator of `src/tsbench/plan`); an invalid call is skipped. The answer is scored like any other.
   `scores.csv` has `answer_source` (`structured_output` | `rescued_tool_call` | `text_json` | `none`), `rescued`
   (bool) and `rescue_stop_reason` (the subtype, or `no_result`); `result_subtype` keeps the stop. There is no new path
   to "correct" in the taxonomy: a rescued answer is categorised by its content (a wrong one is `wrong_dq`, …, not
   `budget`), and analyses separate it with the `rescued` column. `tsbench report comparison` shows the number of
   rescued answers per set.
2. **HTTP 429.** (a) When a run ends in an `is_error` result with HTTP 429 (`is_rate_limited`), the runner waits and
   runs the SAME run again: 60, 120, 240, 480 s, each plus up to 25 % jitter, at most 4 retries.
   `TSBENCH_429_MAX_RETRIES` overrides the count, `0` turns it off. A 429 whose text says the cap is used up (`limit
   exhausted`, or a daily or monthly `limit reached`), or that asks for a wait longer than the longest backoff step, is
   not retried: the invocation stops at
   once with `stop.scope` `daily`, `monthly` or `unknown` and exits with 75. Without such a text, the invocation
   also stops when 3 runs in a row have ended in HTTP 429 after their retries (`runner.STOP_429_AFTER`;
   `TSBENCH_429_STOP_AFTER` overrides the number, `0` = never stop on the count): `stop.reason` is
   `quota_exhausted` with `stop.scope` null and `after_runs` the count, the rest of the plan is booked as
   `not_run_quota`, and it exits with 75. Any run without the flag `rate_limited` resets the count, also a timeout or
   another API error. The stop is resumable:
   `--resume` runs the 429 runs and the unrun rest again. Each 429 attempt's transcript is kept as
   `<stem>.attempt<N>.jsonl` (not read by the scorer), with its images folder as `<stem>.attempt<N>.artifacts/` and its
   sidecar as `<stem>.attempt<N>.meta.json`; the transcript at the normal path is the last attempt. The
   sidecar has `retries: [{at, wait_s, status}]`, one entry per wait. (b) `compute_flags` gives a 429 result only the
   flag `rate_limited`, never `b_no_tool_use` or `c_no_mcp_call`. (c) The scorer marks a 429 run, and any other
   `is_error` result from the API with no model answer (a 5xx, `terminal_reason: api_error`), as not evaluable:
   `scores.csv` has `evaluable=False` and `not_evaluable_reason` `rate_limited` or `api_error`. Such runs are left out
   of `rates.csv` (`k` and `n_correct` count evaluable runs; a cell with none has no row) and of `summary_lines`. Turn
   limits, budget stops and timeouts stay evaluable (and wrong). Every report page and `tsbench explain` use this one
   rule (`tsbench.score.score.not_evaluable_reason`, called through `tsbench.report.base.not_evaluable`): a 429 as a
   number, as the string `"429"` or as `(429)` in the text, a 5xx, `terminal_reason: api_error` and `API Error:` text
   all end as "not evaluable: rate limit or API error", never as an evaluable failed run. (d) A context overflow is
   no infrastructure failure: an error result with HTTP status 400 or 413 (in `api_error_status`, or as `API Error:
   400` in the text, or no status at all) whose text says the context window or the request size was exceeded
   (`ContextWindowExceededError`, "maximum context length", "prompt is too long", "request too large", ...). The run's
   own prompt and tool output grew too large, so it is evaluable and wrong: `scores.csv` has `context_overflow=True`,
   the taxonomy category is `context_overflow`, and `--resume` keeps it as done (`runner.is_api_error` is false for
   it, also at zero cost). The rule is `tsbench.core.api_errors.is_context_overflow`, shared by the scorer and the
   runner. Only infrastructure errors stay not evaluable (HTTP 401, 403, 404, 408, 429 and 5xx); an HTTP 400 without
   overflow text stays `api_error`.
3. **No per-call budget.** `claude` gets no `--max-budget-usd` by default (a per-call cap can cut off a legitimate
   answer). `--budget-usd` is a run-set guard only, and it decides only at a block boundary (a block is one k x task x
   model x effort, holding every condition once). Before the first run of a block that is not done yet, the runner
   reserves the block's estimated p90 cost, summed over the block's runs that will run. Per run it is the larger of
   two p90s (linear interpolation) for its model x condition: that of the costs booked so far in this run set and
   that of the earlier costs given with `--cost-samples RUNS...` (the `scores.csv` of the pilot and calibration run
   sets, read as `tsbench plan estimate` reads them: rows without a cost are skipped, among them every gateway run,
   and for a model x condition in several folders the samples of all of them are pooled; each run counts once: a
   folder is read once by its real path, so a repeat or a link adds nothing, and a row whose `run_id` and
   `transcript_sha256` an earlier row had is skipped, so a nested folder or a rescored copy of the same transcripts
   adds nothing; a row without these columns, from an older `scores.csv`, counts). Without either for its model x condition, the same over the model's
   other conditions; else 0. Without `--cost-samples` the first block of a model therefore reserves nothing, so a
   confirmatory run refuses to start without it (exit 2), and also when the samples hold no cost of a model of the
   plan. A confirmatory plan built with `--gateway` is the exception: it books no USD and reserves nothing, so it
   needs no `--cost-samples` (none hold a gateway cost). The plan file decides this, not the command line:
   `--gateway` given with a plan built without it is refused (exit 2), so a direct run set cannot drop its budget
   guard. The merged samples are kept in `inputs/cost_samples/scores.csv` (commands.sh passes that folder), and the
   manifest records them under `cost_samples` (file, sha256, samples per model x condition) (B runs held back by the sandbox probe are left out; a block that holds B is probed first, so the
   probe's cost counts). The block starts only when the spent total plus that reserve stays within `--budget-usd`;
   otherwise the invocation stops (`stopped_by_budget`, and `budget_stop` with the block's first run, the spent total,
   the reserve and the budget). A started block is always finished, and a running call is never cut, so the total can
   end above the budget by at most one block. A budget stop therefore leaves whole blocks: every condition of a task x
   model x effort ran, or none. Through a gateway nothing counts in USD and nothing is reserved. The quota, API-error,
   disk and init stops can end an invocation inside a block; `--resume` completes it. `--per-call-usd X` adds `--max-budget-usd X` (limited to the rest of the budget) for
   whoever wants a cap in a pilot run; with a cap a run with no result event is charged the cap. A confirmatory run
   refuses `--per-call-usd` (exit 2): the cap shrinks as the budget is used, and a call it cuts ends in
   `error_max_budget_usd`, which counts as done and is scored wrong, so late and costly runs would lose more often. Without a cap it books the estimate
   of its transcript (below) and carries `cost_unknown` and `cost_estimated: true`. Plan headers say
   `per_call_cap: null`, `argv_template` has no `--max-budget-usd`. `tsbench plan estimate` estimates the cost from the pooled
   samples of every run set given with `--from-runs` (alias `--cost-samples`); its budget line compares the plan budget with the expected total and the sum of p90s. With `--gateway` the price
   Claude Code prints is an estimate (the list price it assumes for an unknown model), so it is kept in `estimated_cost_usd` of the manifest and
   never counts against `--budget-usd`; `total_cost_usd` stays 0 and `--per-call-usd` is not passed on. A run set that
   the budget stopped exits with 75, like a quota stop, so a script does not take a cut matrix for a finished one.
   **Cost of a run without a result event.** The claude CLI reports a run's cost only in its result event, so a
   timeout, a run cut by a restart or a crash, and a set-aside attempt have none. Their cost is estimated from the
   usage events of the transcript with the pinned price table `data/prices/claude-list-2026-11.json`
   (`tsbench.core.pricing`, sha256 `6fc13d60…`). The table holds the list prices the CLI applies (USD per million
   tokens; input, 5-minute cache write, cache read, output: Haiku 0.1, 0.125, 0.01, 0.5; Sonnet 2, 2.5, 0.1, 10; Opus
   4, 5, 0.2, 20); they reproduce the reported cost of all 244 result events of the Study 2 pilot runs with residual
   0. Input and cache tokens come exactly from the usage of each API response (one per message id). The streamed
   output count of an assistant event is only the count at its first block, so the output is the streamed count plus
   the CLI's `thinking_tokens` estimate plus the visible output (text and tool inputs) at 2 characters per token.
   Back-tested on those 244 runs, the estimate is 0.96 of the reported total (0.94 to 0.99 per model × condition;
   0.82 to 1.15 per run): a slight underestimate. A request in flight when the run was killed has no usage event yet:
   only its thinking events are counted (as output), its input is not. A model outside the table (a gateway model) or 1-hour cache writes (no observed price) get no
   estimate. The estimate goes into the sidecar (`cost_usd`, `cost_estimated`, `cost_estimate` with the token counts
   and the table's sha256), into `total_cost_usd` and the budget guard, and into `scores.csv` (`cost_usd`,
   `cost_estimated`), so `plan estimate` counts it. **One cost per run.** `scores.csv` reports for every run the
   amount the runner booked (`score.run_cost`): the result event's `total_cost_usd`; without a result event, what the
   sidecar booked when that is a real charge (marked `cost_estimated`, or above 0, such as the per-call cap, which
   then has `cost_estimated` false); a timeout booked at 0.0 without `cost_estimated` (the pilot and calibration
   timeouts, booked before estimates existed) or a run without a sidecar gets the transcript estimate, flagged
   `cost_estimated`. `attempts_cost_usd` is the money of the attempts of that run that a retry or a resume set aside
   (`<stem>.attempt<N>.jsonl`, `core.pricing.attempts_cost`, the rule of the runner's `unfinished_cost`). The cost line
   that `tsbench score` prints is the sum of these two columns over every row, so it is the same money as
   `scores.csv`. **Gateway runs** (the run set's `MANIFEST.json` has `args.gateway` true) are not paid in USD:
   their `cost_usd` and `attempts_cost_usd` are empty, the CLI's figure (its `total_cost_usd` at Anthropic prices, or
   the estimate above) stays in the separate column `cli_cost_estimate_usd` (for a direct run it equals `cost_usd`),
   and the console prints `cost: not counted in USD (gateway)` instead of a USD total. Tokens and every verdict
   column are the same as without this rule. For the legacy 0.0 timeouts it is the estimate, which the manifest's `total_cost_usd` (written by the
   runner at the time) does not hold. On `--resume` an earlier timeout or attempt that booked 0 is
   counted at its estimate, which depends only on the transcript, so every resume books the same amount.
4. **Turns and wall limit per condition.** `conditions.MAX_TURNS = {A: 40, B: 40, C: 40}` is the single source; the
   plan record's `max_turns` and `--max-turns` come from it. Study 1 ran A 15, B 40, C 25; Study 2 uses one limit for
   all three. The wall limit of one run is `conditions.WALL_TIMEOUT_S = {A: 1800, B: 1800, C: 1800}` seconds; every
   plan record carries it as `wall_timeout_s` and the sidecar repeats it. A record of a plan built before the field
   existed runs at the old 900 s (`runner.LEGACY_WALL_TIMEOUT_S`), never at the new limit. The pilot and the
   calibration of Study 2 ran at 900 s. A run that hits the wall limit ends with outcome `timeout`: it is evaluable and counts as
   wrong (no answer), exactly like a run that used up its turns.
5. **Text-only gateway models.** A gateway model is text-only iff the `input` list that the gateway's `/v1/models`
   gives for it lacks `"image"`. No hand list decides it: at plan build, `tsbench plan build --gateway
   --gateway-models FILE` (and the runner's flags form) reads a snapshot of `/v1/models` (the JSON the gateway
   returns, `{"data": [{"id", "input", ...}]}`), and the plan header records `gateway_models` = the file's sha256 and
   the input list of every plan model. A gateway plan with condition C needs the snapshot, and a plan whose model the
   snapshot does not list is refused. An entry of the snapshot without an `input` list (or with one that is not a
   list of strings) makes only that model unusable: a plan that names it is refused, every other model is read as
   usual; an entry without a string `id` names no model and is skipped. For condition C with `--gateway` and a text-only model the call gets
   `--disallowedTools mcp__tanabesugano__ts_plot_png mcp__tanabesugano__ts_emit_png`, because the model cannot read
   an image result. The snapshot taken for the Study 2 runs gives `["text"]` for `qwen3-coder-next` and
   `qwen3-30b-a3b-instruct-2507` (text-only), and `["text", "image"]` or more for `qwen3.5-397b-a17b`,
   `qwen3.6-35b-a3b`, `qwen3.8-27b` and `deepseek-v4.1-flash-1017` (every tool of C); the input list of
   `gemma-4-31b-it` is the one recorded in the plan header of its run set; `qwen3.8-27b` had been on the
   earlier hand list although it takes images. A run reads its blocked tools from its plan record; a record without
   `disallowed_tools` in a gateway C run is refused (no snapshot to decide it). The run folder keeps the recorded
   input lists as `inputs/gateway_models.json` (rebuilt from the header, so not the original bytes; it names the
   original's sha256), which `inputs/commands.sh` passes to `--gateway-models`. Through the LiteLLM proxy of `contrib/gateway` the model is the
   `gwdg-*` alias; `conditions.GATEWAY_ALIASES` maps every alias of `litellm.yaml` to its native id, under which the
   snapshot is looked up, so the rule applies to both names. The run record has `disallowed_tools`; `check_init` takes the
   list and requires those tools to be absent from the init tool list, and accepts the list without them (the rule
   for C above is unchanged).
6. **Effort per model.** The requested effort (`--effort`) is sent unless the model does not accept that level; then
   the next higher level it accepts is sent. The levels a model accepts are a table in code,
   `argv.EFFORT_LEVELS_BY_PREFIX` (prefix of the native model id -> accepted levels; a `gwdg-*` alias is resolved
   first); a model no prefix matches accepts every level (`low`, `medium`, `high`, `xhigh`, `max`). The table has one
   entry: `deepseek-v4.1` accepts `low`, `high`, `xhigh`, `max`, because DeepSeek V4.1 on the gateway answered
   `--effort medium` with HTTP 400 "DeepSeek V4.1 reasoning_effort must be low, high, xhigh, max, or an integer within
   [1, 100] in chat_template_kwargs" (1 December 2026). So `deepseek-v4.1-flash-1017` runs at `high` where `medium` is
   requested; `qwen3.6-35b-a3b`, `gemma-4-31b-it` and every Claude model run at the requested level. The rule is
   applied by `plan build` (`argv.effort_used`): the run record keeps the requested level in `effort` (so the run id
   and the run folder name it) and, only where the rule changes it, the level sent in `effort_used`; a record without
   `effort_used` sends its `effort`, and plans the rule does not touch keep their `plan_id`. The plan header records
   `effort_rule` = the rule text, the table, and `used` (per plan model, requested level -> level sent). The runner
   recomputes the rule for every record before the first call and refuses a record whose level sent differs from it
   (a plan built before the rule, with `medium` for DeepSeek V4.1, must be rebuilt). The analyses group runs by the
   requested level (`effort` in `scores.csv`, the design factor), so the DeepSeek V4.1 runs requested at `medium`
   are in the `medium` analysis; the level sent is read from `effort_used` in `scores.csv` (not from the run
   folder) only to show it beside the requested one. `analyze effort` (`runs.csv`, `by_group.csv`, `timeouts.csv`, `tasks.csv`), `stats families` and the report's
   run tables (`views/INDEX.html` and each run page, the gallery cards) group by the requested level and show the
   level sent beside it where they differ (`medium (sent high)`).

### 3.5 Resume

A transcript counts as done if its last event is `type == "result"`, unless `is_error` is true **and**
`total_cost_usd == 0`. That case is an infrastructure failure that never reached a model, and it is re-run. An API
error is re-run too. A run that hit the wall limit (`wall_timeout_s`) has no result event, but its sidecar says
`timed_out`: it is an outcome and counts as done (with the cost the sidecar booked), so a resume does not sample it
again. A run that was killed or crashed before its result event is not done. A run whose transcript ends in a result
but has no sidecar (the invocation stopped between the two writes) is done too: `--resume` rebuilds its sidecar from
the transcript (`sidecar_rebuilt: true`; flags, cost, init check, reported model and images from the events; exit code,
wall time and start time are not known and stay empty) and skips the run. The transcript is split at the
newline only, and only its tail is read to find the last event.

On resume the spent total is rebuilt from the money on disk before the first run starts: the cost of every finished
transcript, plus the money of every attempt that is not finished, at the normal path or set aside as
`<stem>.attempt<N>.jsonl`. That is the reported cost of a paid API error other than HTTP 429, or, for an attempt
without a result event, the charge its sidecar booked (with `--per-call-usd` the per-call cap, also for an attempt
that failed its init check after the init event arrived), and without such a charge (no sidecar, or a sidecar that booked 0) the
estimate of its transcript (3.4); never through a gateway. An HTTP 429 counts 0: its price, if any, is an estimate. The sidecar of an
init-aborted run (all three attempts failed) also stays at the normal path, with a copy beside the set-aside
transcript; it is counted once, and dropped before the run starts again. The budget guard and `total_cost_usd` therefore never fall below what earlier
invocations spent.

`--resume` also compares each finished run with the plan record: the sidecar's `prompt_sha256`, `system_prompt_sha256`,
`max_turns` and `disallowed_tools` must equal the record's. On the first difference the invocation stops with exit 2
and changes nothing in the folder, so a finished run never stays in a folder under another prompt, turn limit or tool
block. The answer schema, the argv and the settings are not compared with the sidecars. A sidecar without one of
these fields is not compared on that field. The manifest lists the sha256 of every finished transcript, also when
the invocation stops early on the budget, the quota or API errors.

Runs that ended in an API error other than HTTP 429 (an expired token, a model id the gateway does not serve, a 5xx
outage) are counted in a row. After 3 in a row (`TSBENCH_API_ERROR_STOP_AFTER`, 0 = never) the invocation stops with
`stop.reason == "api_errors"`, books the rest as `not_run_api_errors` and exits with 75. `--resume` runs the unrun rest
and the runs that ended in an API error again. A timed-out run is not run again: its sidecar says `timed_out`, so it
stays an outcome (see above). An answer resets the count; a 429 or a timeout neither adds to it nor resets it, so
timeouts never stop an invocation. An invocation in which no run produced an answer also exits with 75.
An exception that ends an invocation (a full disk, a bug) sets `finished: false` and
`stop == {"reason": "crash", "run_id": <the run in progress>, "error": "<type>: <message>"}` (with `scope` and
`after_runs` null) when the manifest can still be written, names the error in the README, and propagates.

One invocation writes into a run folder at a time: it holds a lock on `<out>/.run.lock`, and a second invocation on
the same folder stops with exit 2 and writes nothing. SIGTERM and SIGHUP end an invocation like Ctrl-C (exit 130): the
claude process group is killed, the manifest says `interrupted: true`, the README is written and the temporary
home is removed (a SIGHUP that is ignored, as under `nohup`, stays ignored). While the claude child is spawned (from before the fork until the try/finally that kills its group), SIGINT, SIGTERM and SIGHUP are blocked; a signal that arrives in that window is delivered once the child can be killed, so it cannot orphan the child. The child starts with the runner's previous signal mask. A real run with condition B also refuses an `--out` outside the
repo, the main checkout and the real home, because B's sandbox denies reading only those, so B's Bash could read the
transcripts of earlier runs there.

### 3.6 Gateway (GWDG) path: what a paper must disclose

Open models run through an Anthropic-compatible gateway (`--gateway`). The harness records what it can; the following
is not under its control and is stated here so that a paper discloses it.

- **What the model receives.** The same system-prompt bytes, the task on stdin and the same tool JSON schemas as a
  Claude model, in the Anthropic Messages format, including `StructuredOutput` with the run's answer schema. The
  gateway translates these into its serving stack's tool-calling format, so whether a tool call is parsed depends on
  each model's chat template.
- **Answer channel.** An answer can also arrive through the `text_json` fallback (the final JSON line the v3 system
  prompt asks for), which applies to every model. `answer_source` is reported per model x condition.
- **Effort.** `--effort` reaches the gateway: DeepSeek V4.1 rejected `--effort medium` with an HTTP 400 that names
  `reasoning_effort` (3.4, item 6), which only a request carrying the level can cause. Whether a model then applies
  the level is not visible in the stream, so `effort_applied` stays null for every gateway run, and the sidecar's
  `effort_note` names the level sent and this evidence. The HTTP 400 shows the path for DeepSeek V4.1; for the other
  gateway models it indicates that the CLI sends the level, not what their serving stack does with it.
- **Sampling.** Temperature and top_p are the claude CLI's defaults and are recorded for no run, Claude models
  included (the sidecar's `sampling` holds null with a note); no stream event carries them, and only a request capture
  shows them.
- **Thinking.** Recorded only as `thinking_observed` (a thinking block or a thinking-token event); a thinking budget
  is not recorded.
- **Served model.** `api_models` is the gateway's own claim about the model that answered; quantization and the
  serving revision are not visible. For Claude, too, only undated aliases are served (3.1 and 4.2).
- **Budget and context.** Gateway runs book no USD and have no USD guard (only the gateway's quota and the HTTP 429
  rule), and `scores.csv` leaves their `cost_usd` empty (the CLI's figure is in `cli_cost_estimate_usd`, 3.4); the
  runner's console prints `cost=n/a (gateway)` for each run and in its closing line instead of a USD figure; context limits differ per model, and condition C's tool block (about 12.5k tokens) weighs more on a model with
  a small context.
- **Image tools.** For text-only gateway models condition C runs with 20 tools instead of 22 (the two image tools are
  disallowed, `conditions.disallowed_tools`).
- **Models.** `qwen3.6-35b-a3b`, `gemma-4-31b-it` and `deepseek-v4.1-flash-1017` (1.2); `qwen3.8-27b` was dropped
  for run time (1.2). Which of them gets the image
  tools in C is read from the gateway's `/v1/models` snapshot recorded in the plan (3.4, item 5).
- **Sandbox probe.** A gateway run set probes B's sandbox with `qwen3.5-397b-a17b` (the first of `GATEWAY_PROBE_MODELS`),
  whatever models the plan has, and reuses only a probe record made by that model (3.2).
- **Consequence.** Open-model results are a family of their own. A comparison of Claude with an open model is
  descriptive only: it is confounded by the protocol translation, the answer channel, the effort and the sampling.

## 4. Run plan

The runner executes a **run plan**: one frozen JSONL file that says exactly what will be run. Running is a separate
stage that consumes this file. The runner reads nothing else to decide *what* to run; it still reads `ts.json` and the
settings template to render paths, but those are pinned by hash in the plan. Every other stage is also a file-in,
file-out step with a hash in its output.

### 4.1 Format

`plan.jsonl`: line 1 is a header (`"kind":"header"`), then one `"kind":"run"` record per run. One file, grep-able,
diff-able, sortable by `run_id`. The schema is `src/tsbench/data/schemas/plan.schema.json` (JSON Schema draft 2020-12,
`oneOf` on `kind`, `additionalProperties: false` so a typo cannot slip in). Schema versions 2, 3 and 4 load. Version 2
has no `answer_schema` and means `fit`; version 4 adds `b_stack_sha256` to B runs. A built-in validator checks the
plan before anything runs; it also requires every run record's `split` to equal the header's `spec.split`. The
confirmatory guard of the runner (the DOI of the preregistration and the sealed header, 4.2) applies when the header or
any run record says `confirmatory`. `plan_id` is the sha256 of the canonical run lines in `run_id` order; it ignores timestamps, pins and
file order.

Header fields: `schema_version`, `plan_id`, `created_utc`, `spec` (the selection, verbatim: split, models, conditions,
efforts, k, budget, limit, system prompt file, gateway), `tasks_sha256` (the subset hash from `tasks.sha256` for the
split), `generator_git_commit`, `pins`, `sealed` (bool), `n_runs`, `budget_usd_total`, `counts`, `effort_rule` (3.4, item
6), for a gateway plan `gateway_models` (3.4, item 5), and for a
confirmatory plan `preregistration_doi` (the DOI given to `plan build --i-have-preregistered`; not part of `plan_id`).

Run record fields:

| Field | Meaning |
|---|---|
| `run_id` | `<model>/<cond>/<effort>/<task_id>-k<i>`. Unique key. |
| `task_id`, `task_class`, `split` | Copied from the task. |
| `task_sha256` | sha256 of the canonical task record. |
| `prompt` | Full user-message text (what goes to stdin). Not elided. |
| `prompt_sha256` | Hash of the UTF-8 prompt, so a view can show "unchanged". |
| `system_prompt_file`, `system_prompt_sha256`, `system_prompt_text` | Path relative to the repository, hash, and the text itself (short; makes the record standalone). |
| `model` | Full model ID. |
| `effort` | `low`, `medium`, `high`, `xhigh` or `max`, as `--effort` accepts: the requested level. |
| `effort_used` | Only where the effort rule changes the requested level: the level sent (3.4, item 6). |
| `condition` | `A`, `B` or `C`. |
| `k` | 1-based repetition index. |
| `max_turns` | Per-run turn limit (3.4, item 4). The run-set budget lives in the header. |
| `tools_expected` | What `check_init` must see: `{"tools":[...] or "mcp_prefix", "mcp_servers":[...]}`. Copied from `conditions.TOOLS_EXPECTED`, the one statement of the rule that `check_init` enforces; stored in the plan so the runner can refuse a plan whose record differs from it. |
| `argv_template` | The argv with placeholders `{SETTINGS}`, `{MCP_CONFIG}`, prompt elided (as in sidecars). Exactly what `build_argv` returns, minus per-machine paths. The runner rebuilds it for every record before the first call and refuses a plan whose stored template differs. |
| `expected_flags` | Optional: flags that are suspect for the condition (`b_no_tool_use`, `c_no_mcp_call`). Scored in the score stage; the runner refuses a plan whose list differs from the code. |
| `answer_schema`, `answer_schema_sha256`, `answer_format` | The answer schema of the record (section 2). |
| `disallowed_tools` | Text-only gateway models (3.4, item 5). |

`pins` (header): `claude_cli_version`, `tanabesugano` (2.0.0 in Study 1, 2.1.0 from Study 2 on), `python` major.minor, `sandbox_settings_sha256`,
`sandbox_probe_script_sha256`, `ts_json_sha256`, `b_stack_sha256`, `answer_schema_sha256` and `answer_schemas`; the
system-prompt hash is per run. The runner checks `argv_template`, `max_turns`, `expected_flags` and `tools_expected`
of every record against the code.
The run compares the live environment with the pins before the first call. Drift aborts a confirmatory run (exit 2)
and is recorded as `pin_drift` in the manifest for the pilot. A `--resume` of the flags form keeps the
`claude_cli_version` pin of the first invocation, also when it extends the matrix and so changes `plan_id`: a CLI
update between the invocations is drift. A change to `neutral.txt` changes `plan_id`. The plan decides the system
prompt: the runner writes the record's `system_prompt_text` to `<out>/system-prompts/system-prompt-<sha16>.txt` and
passes that file, so an edit of the package file after the plan was built changes nothing for that plan (there is no
system-prompt drift). A change to `neutral.txt` between two flags-form invocations breaks `--resume` through the
sidecar comparison in 3.5.

### 4.2 Commands

- `tsbench plan build <same selection flags> --out-plan F` writes the plan (`--effort` may be a comma list; with
  `--gateway` also `--gateway-models FILE`, the `/v1/models` snapshot of 3.4 item 5, needed for condition C);
  `tsbench plan validate F` checks it. Plan order is k, task, model, effort, and inside each such block the conditions
  in a seeded order (a permutation drawn from the sha256 of `plan.RUN_ORDER_SEED` = 20261201 and the block key; the
  header records seed and rule as `run_order`), so that no condition always runs first. The budget guard starts or
  stops only whole blocks (3.4, item 3), so a budget stop leaves a balanced matrix. The run records do not carry the
  order, so the plan_id, taken over the records in run_id order, does not depend on it. The runner therefore recomputes the order before the first call (blocks of k, task in the
  order the file first names them, model and effort as the spec lists them, conditions permuted from the header's
  seed and the block key) and refuses a file whose records stand in another order (exit 2); a confirmatory plan must
  record `run_order`. The manifest records the sha256 of the plan file as executed (`plan_sha256`); for a
  confirmatory run this is the sha256 of the clear plan. That sha256, not the clear plan, is deposited with the
  preregistration next to the sealed header (the clear plan holds the task prompts), so the executed order is fixed before any model sees a confirmatory task. `plan build` and the flags
  form of `tsbench run` check their flags and build the spec in the same code (`tsbench.plan.spec_from_flags`,
  `build_from_spec`): the same message for a bad flag, and a confirmatory plan with condition B and no valid B stack
  is refused by both.
- The flags form builds the plan in memory, write `<out>/plan.jsonl`, `plan.sha256`, `plan.md` (pilot only) and run from
  it, so one execution path serves both forms. `tsbench run --plan F --out DIR [--dry-run] [--resume] [--gateway]
  [--budget-usd N]` runs `F` and reads nothing else for task, prompt, model, effort and condition; the selection flags
  are rejected with it. `--resume` with `--plan` needs the same `plan_id` (else exit 2); the flags form may extend the
  matrix, and then the old plan is kept as `plan.prev-<id>.jsonl`. `tsbench run` does not call `tasks.load` when it
  runs a plan.
- `--budget-usd` overrides the plan's `budget_usd_total` for one invocation. A confirmatory run (first invocation or
  `--resume`) may lower the budget of its sealed header but not raise it (exit 2): the `plan_id` covers the run
  records, not the budget, so the sealed header's budget is the preregistered one and neither the flag nor a clear
  plan's header may exceed it. The manifest records the plan's budget (`budget_plan_usd`; confirmatory: the sealed
  header's) and every invocation whose budget differs from the one before it (the plan's, for the first):
  `budget_changes`, a list of `{at_utc, from_usd, to_usd, resume}` carried over by `--resume`. The run set's README
  lists them under the total cost.
- A `--out` that already holds a `MANIFEST.json` or transcripts is refused (exit 2) unless `--resume` is given, so a
  second invocation never truncates a finished transcript. `--resume` moves the unfinished transcript of a run aside
  (with its images and sidecar) before it runs again. An attempt that failed the init check keeps its partial transcript
  as `<stem>.attempt<N>.jsonl`, so the scorer does not count it as an answer.
- `MANIFEST.json` describes the whole run set after a `--resume`: `flagged_runs`, `reported_models` and `aborted_cells`
  come from the sidecars of all planned runs, and `start_time_utc` is the start of the first invocation. `counts` and
  `end_time_utc` describe the last invocation (runs finished earlier are `skipped`); the cost includes them.
- A `--gateway` run records the endpoint it used as `args.gateway_url` (scheme, host and port of `ANTHROPIC_BASE_URL`;
  never a token, user or path; the default endpoint `conditions.GATEWAY_URL` when the variable is unset).
  `inputs/commands.sh`, the reproduce block and the Endpoint row of the report name that endpoint, for example
  `gateway localhost:4000` for the local LiteLLM proxy of `contrib/gateway`. A manifest without the field is read as
  the default endpoint.
- `tsbench doctor` makes no model call and installs nothing. `--probe --out DIR` runs the paid sandbox probe with the
  runner's probe model (3.2; `--model ID` names another); a probe that ended in an API error is a WARN, not a FAIL.
  It starts the local MCP server once and fails on drift from the golden tool list
  `src/tsbench/data/conditions/ts-tools-2.1.0.json` (sha256 pinned in `conditions.GOLDEN_TOOLS_SHA256`): the
  `serverInfo` name and version, the tool names, and per tool the full input schema (types, defaults, enums,
  required inputs), the input and output property names and the output schema (`tools/golden_tools.py` writes the
  file). One `ts_fit_spectrum` call
  on d3 17400 / 24600 cm-1 must return `Dq_source`, `B_source`, `C_source` (`default`), `Dq_estimator`, `Dq_nu1`,
  `assumptions`, `warnings`, `minima` (each with `lowest_rmse`) and `band_assignments`. Drift of the claude CLI from
  `tools/expected-versions.txt` (version and binary sha256) is a FAIL, and a real run refuses such a claude
  (`tsbench.core.versions`; `$TSBENCH_CLAUDE` may name a frozen copy of the binary). The confirmatory runs use such
  a copy of 2.1.332, kept outside the auto-updated install. Each invocation checks the binary's version and sha256
  before its first run, and the manifest records both (`claude_version.real`, `claude_version.sha256`), so the
  binary of every run set can be checked against the lock. Version 2.1.333 fixed a fault in which `claude -p` on
  macOS and Linux could lose the end of a successful run's piped output when the reader lagged (Claude Code
  changelog, entry 2.1.333, https://github.com/anthropics/claude-code/blob/main/CHANGELOG.md); such a run ends
  without a result event and its sidecar records the outcome `no_result`. None of the 200 real runs of 1 and 2
  December 2026 (pilot split, 2.1.332; `claude-haiku-5-5` and six open models through the gateway; 185 `result`,
  9 `api_error`, 6 `timeout`) ended `no_result`. The table of these outcomes by run set is deposited with the
  preregistration. Each invocation checks the binary once, so the copy is kept read-only (mode 555). In condition C every init event
  must list exactly the golden tool names minus the disallowed ones.
- Working folder (Study 2, `tsbench.core.workdir`): every run gets `<base>/runs/tsbench-run-XXXXXXXX/` with an empty
  `tmp/` (base `/var/tmp/tsbench`, `$TSBENCH_RUN_BASE` overrides; the isolated HOME and the config folder of an
  invocation lie in `<base>/sessions/`). TMPDIR, TEMP, TMP and CLAUDE_CODE_TMPDIR name that `tmp/`, and claude runs under
  `bwrap --dev-bind / / --bind <folder>/tmp /tmp --chdir <folder> --die-with-parent`, so `/tmp` is the run's own (a real
  run refuses a host without a working bubblewrap). Because the bind hides everything below the host's `/tmp`, an
  invocation with the private `/tmp` refuses an `--out` folder, a claude binary, an MCP server, a venv-B or a
  matplotlib cache there. Condition B's settings are rendered per run: `allowWrite` is the
  folder and `/tmp`, `denyRead` holds the parent of all run folders and `allowRead` re-opens only the run's own; the
  pinned `sandbox_settings_sha256` is that of the template of the invocation, where the folder is the placeholder
  `<WORKDIR>`. `denyRead` also holds, wherever they lie, the run set's `--out` folder (placeholder `<OUT>`, so the
  transcripts of earlier runs stay unreadable even outside the repository and the real home) and the parent of the
  isolated homes (`<base>/sessions`, `workdir.sessions_root()`: the isolated HOME and `CLAUDE_CONFIG_DIR` of every
  invocation, whose `projects/` holds claude's own copy of each earlier run of the invocation). Of the invocation's
  own `CLAUDE_CONFIG_DIR` only `shell-snapshots` and `session-env` are re-opened (placeholder `<SESSION_CONFIG>`):
  claude 2.1.332 runs a shell snapshot from there before each Bash command. B's own HOME is therefore not the
  invocation's isolated HOME (below the denied root, where a write would vanish behind the CLI's tmpfs) but `home/`
  inside the run's working folder: readable and writable under `allowRead`/`allowWrite` of that folder, kept from one
  Bash command to the next for the whole run, and archived with it. A and C keep the invocation's HOME (C's MCP server
  keeps its caches there). `CLAUDE_CONFIG_DIR` stays the invocation's. Whether B's Bash still runs with this mask is checked by the positive markers of the next paid
  probe (CTRL1, CTRL2, NUMPY, HEREDOC, WRITE_CWD); it was not run with a real model in this change.
  Condition C starts the server through `sh -c 'exec "$0" 2>>"$1"'`, which writes its stderr to `mcp-stderr.log` in the
  folder. Right before each C run the runner starts the server once itself through the same ts.json (initialize,
  then tools/list; its own HOME, TMPDIR and cwd, no API key), timed, and repeats the start while it takes over 10 s
  (at most three starts; a failing start is not repeated). The sidecar keeps what it saw (`mcp_warmup`: attempts with
  seconds and tool count or the error, `ok`, and from the last handshake `server`, the serverInfo name and version).
  The same handshake checks the server per run: what tools/list served, in the shape of the golden file
  `data/conditions/ts-tools-2.1.0.json` (server name and version, per tool the input and output property names and
  full schemas), must have the listing sha256 of the golden file (`conditions.listing_sha256`; the golden file itself
  is refused unless its bytes have the pinned `GOLDEN_TOOLS_SHA256`). `mcp_warmup` records `listing_sha256`,
  `golden_listing_sha256`, `golden_file_sha256`, `listing_matches` and up to five `listing_problems`. A listing that
  differs is an init mismatch (3.1): claude is not started, the attempt is kept with its sidecar and retried, and three
  such attempts stop the invocation. A warm-up that got no listing (an error) is not compared; it is flagged
  `mcp_warmup_failed` and claude's own init check still applies. The required tanabesugano version (2.1.0) is read from
  the interpreter that runs the MCP server (the `python` next to the `tanabesugano-mcp` the runner starts, normally
  `<repo>/.venv`), not from the harness's interpreter; the manifest's `tanabesugano_version` is that value. A dry run
  without a server falls back to the harness's metadata. The listing check covers names and schemas, not the code: an
  edited install of 2.1.0 with the same schemas passes it. The reason: claude 2.1.332 gives a stdio server 30 s to connect
  (`MCP_TIMEOUT`, unset; `MCP_CONNECT_TIMEOUT_MS` is only how long a blocking start waits for pending servers), and a
  server start from a cold page cache reads about 600 MB of Python files and took 30 to 35 s on the study host, about
  2 s warm. The first paid C cell lost its tools that way (status `failed`, an empty tool list and an empty
  `mcp-stderr.log`, since the server writes its first stderr line only when it answers initialize).
  `tools/cold_cache.py` drops the page cache of those files (no root), so that a C run can be tested from a cold start.
  After the run the folder is archived as `<task>-k<i>.workdir.tar.gz` next to the transcript (sidecar
  `workdir_archive`: name, sha256, bytes, files, skipped, removed, private_tmp) and removed. Each sidecar names its
  `outcome` (`result`, `api_error`, `timeout`, `init_abort`, `spawn_failed`, `no_result`, and `not_run` with
  `not_run_reason` for an entry that never started: `init_abort_stop` after a run failed its init check three times,
  a failed or not evaluable probe, a budget, quota, API-error or disk stop); the manifest counts them
  (`outcomes`, `sidecars`) and lists every run without a result by name (`runs_without_result`), as do the console and
  the run folder's README. The sandbox probe also checks WRITE_CWD, WRITE_TMPDIR, WRITE_TMP and PIPMSG (must be 0; each
  written file must be in the probe's archive) and WRITE_HOME, WRITE_OUT, READ_OTHER_RUN, READ_OUT (must fail).
  READ_OUT reads an earlier transcript in `--out`: the probe plants one (`_sandbox_probe/read_out_decoy.jsonl`, which
  no transcript reader picks up) before the call and removes it after, so the marker is never vacuous. WRITE_HOME and
  WRITE_OUT are judged on the host, not by their exit code: the Linux sandbox of the claude CLI hides a read-denied
  folder (the real home) behind an empty, writable tmpfs, so a write to its top succeeds into that layer and is gone
  when the command ends (seen in the first paid probe, claude 2.1.332; a `denyWrite` entry would not help, since the
  CLI drops one that a read-deny tmpfs already hides). The parent looks at the real paths (lstat) before and after
  the probe: a file that reached the real home or the transcripts' folder fails the probe whatever the exit code,
  a file that was there before leaves the marker not judgeable (a failure), and the record keeps both looks
  (`write_targets_on_host`). Probe script and settings are unchanged by this rule.
- Scorer, Study 2: tool names are compared through `tsbench.core.toolnames.is_bash` (any case), at every reader of
  transcripts (`n_bash_calls`, the code files, the solution path, the strategy tags, the report and the code listing);
  Study 1 counted only `Bash`, which left out the calls of 15 Sonnet runs named `bash`. Task set v3 (`tasks/v3/`,
  not written yet) uses the answer schemas `fit_v3` (each of Dq, B, C a number, `"undetermined"` or null, optional
  `reasons`), `interval_v3` (a determined parameter as `{low, high}`) and `series_v3` (`members`: one entry per member).
  The parser (`extract.answer_v3`) refuses an interval whose `low` is greater than its `high`: the whole answer is
  then unparseable (wrong, `n_unparseable`), never judged as an interval and never a confident error. The string
  `"undetermined"` is matched without regard to case and surrounding whitespace (`" Undetermined "` is read as
  `"undetermined"`); a numeric string is read as its number, and any other string for a parameter makes the
  answer unparseable;
  `tsbench.score.numeric.score_v3` judges them: correct when every determined parameter is within tolerance and exactly
  the `undetermined` ones are marked (a number for one of them is wrong), an interval when it holds the reference
  point, is wider than 0 and is at most `INTERVAL_WIDTH_FACTOR` (3) times as wide as the reference interval, a series when every
  member is within tolerance (the order of `rank_by` is the secondary column `series_order_correct`, section 1.1). `correct` stays the binary primary score;
  `confident_error` (a value out of tolerance, an interval that misses the reference, or a value for an undetermined
  parameter, without abstention), `n_undetermined`,
  `abstention_correct`, `interval_provisional`, `series_rank_correct` and `series_order_correct` are separate columns at the end of
  `scores.csv` (a v2 fit row fills only `confident_error`). Each v3 row also has the verdict per parameter
  (`verdict_dq`, `verdict_b`, `verdict_c`: within, out_of_tolerance, too_wide, zero_width, misses_reference,
  false_abstention, missing, correct_abstention,
  value_for_undetermined, missing_abstention, not_required, not_judged, no_answer, out_of_scope_answer; a series has
  each member's in `verdicts_json` and `mixed` when they differ), from the same judgement that decides `correct`. Every
  row carries what the analysis needs without a transcript: `outcome`, `model_id` (the ids the API reported),
  `effort_applied`, `effort_used` (the level the run passed to --effort: the value after --effort in the sidecar's
  argv, else the plan record's `effort_used`, else `effort`; `effort` stays the requested level of the run folder),
  `wall_timeout_s`, the whole extracted answer (`answer_json`, series members and reasons
  included) and the bounds of an interval answer (`dq_low` ... `c_high`), the reference, its interval or series and
  the tolerance per parameter (`ref_*`, `tol_*`, `ref_interval_json`, `ref_series_json`). A v3 run without
  `structured_output` (an open model that does not use the structured-output tool) is read by the text fallback
  (`extract.answer_v3_from_text`), validated like a structured answer (`answer_source` text_json). Only the end of
  the result text counts: its last non-empty line, after a trailing code-fence line is dropped and fences and
  backticks around the line are stripped, or, when the text ends in a fenced block, that block if it holds exactly
  one JSON object (which may span several lines). Anything else is unparseable: an earlier JSON line is never read
  (a draft cannot stand in for a final line that does not parse, and prose after a JSON line makes the answer
  unparseable), and JSON after a label on the same line ("Final answer: {...}") is not read. `n_json_lines` counts
  the lines of the result text that parse as a JSON object (empty without a result event), so drafts stay visible. The provenance analysis credits a fit only for values whose
  `<param>_source` is `fitted`; `default`, `given` and `undetermined` give the origins `tool_default`, `tool_given` and
  `tool_undetermined` (a 2.0.0 result without the field counts as fitted). Tool inputs and results are never cut: the
  solution path (`tsbench.solution_path/2`) keeps the whole output, and the per-run page shows it whole, folded when
  it is longer than 2000 characters.
- `plan.md` is a rendered companion: it lists distinct prompts once and the matrix (models × conditions × efforts × k),
  so nobody has to read hundreds of identical system prompts.
- Confirmatory plans are sealed: only `plan.sealed.json` (header, counts, `tasks_sha256`, `plan_id`,
  `preregistration_doi`; no run record, no prompt) is written. They are built only with `--i-have-preregistered
  <DOI>`, where the whole value must be a DOI (`10.<4 to 9 digits>/<suffix>`, no space; "see 10.1234/x" or
  "doi:10.1234/x" is refused), and never with the exploratory condition C_named. The DOI is the one reserved for the
  preregistration deposit before it is published, so the deposited sealed header can name it. `plan build --unseal-to
  PATH` writes the clear plan outside the repository.
- A confirmatory run is `tsbench run --plan CLEAR --sealed-plan SEALED --i-have-preregistered DOI --cost-samples
  PILOT CALIBRATION --out DIR` (`--cost-samples`: the reserve of the budget guard, section 3.4; a plan built
  with `--gateway` books no USD, reserves nothing and needs no `--cost-samples`). The
  flags form is refused for the confirmatory split; the conditions are those of the plan's run records, and a plan
  holding C_named is refused. `SEALED` is the `plan.sealed.json` deposited with the preregistration: it must be a
  sealed header, its `preregistration_doi` must equal the DOI given, and its `plan_id` must equal the plan_id
  recomputed from the run records of `CLEAR`. The runner refuses a sealed file as `--plan`. A confirmatory run also
  refuses a dirty working tree: `git status --porcelain`
  must be empty, untracked files included (and git must answer), so that its manifest says `git_dirty: no` and
  `git_commit` names exactly the code that ran. `tsbench doctor` shows the state in its `git tree` row (WARN when
  dirty, since a pilot run may go on).
- `MANIFEST.json` is `schema` 3: the fields of 3.1 plus `plan_id`, `plan_sha256`, `plan_file`, `plan_sealed`,
  `tasks_sha256`, `pin_drift`, `transcripts` (sha256 per run_id), `archives` (the sha256 of every run's
  working-folder archive), `outcomes_by_condition` and `model_windows` (per requested model: the model ids the API
  served, `several_api_models` when there is more than one, and the first start and last end of its runs). Schema 2
  (the Study 2 pilot and calibration) has none of the last three.
- **Reruns.** A run that ended in an API error, an HTTP 429, a zero-cost error or without a result event, or that
  failed its init check, or that a crash or kill cut, is executed again (by the 429 retry, the init retry or
  `--resume`), and only its last attempt is scored; the earlier attempts are kept as `<stem>.attempt<N>.*`. The scored
  sample is therefore conditioned on the rerun not failing the same way, and long trajectories (B, C) make more calls
  and can be rerun more often. The manifest's `reruns` reports, per model x condition, every set-aside attempt by cause
  (`runner.rerun_counts`): `init_retry`, `rate_limited`, `api_error`, `error_zero_cost`, `no_result`, `spawn_failed`,
  `crash` (no result event and no sidecar) and `other`. The counts are rebuilt from the files at the start and at the
  end of every invocation, so they cover the whole run set. A paper reports them per model x condition.
- Each sidecar also has `ended_utc`; `api_models`, the model ids the API reported on the assistant messages;
  `effort_applied` with `effort_note` (the effort sent, for a Claude model; null for a gateway model, because the
  stream does not confirm that the model applied it; the gateway note names the level sent and the requested one,
  and cites the evidence that the gateway passes `--effort` on as `reasoning_effort`: DeepSeek V4.1 answered
  `--effort medium` with HTTP 400 "DeepSeek V4.1 reasoning_effort must be low, high, xhigh, max, or an integer within
  [1, 100] in chat_template_kwargs" (1 December 2026), 3.4 item 6); `sampling` (temperature and top_p:
  null with a note, since no stream event carries them) and `thinking_observed` (a thinking block or thinking-token
  event). The reported Claude ids are the aliases `claude-haiku-5-5`, `claude-sonnet-5-5`, `claude-opus-5-5`
  (`message.model`, the `modelUsage` keys and `canonicalModel` alike); the claude 2.1.332 binary names no dated
  snapshot of them. The confirmatory set runs in one contiguous window, so that a change of the served model behind an
  alias is at most one change, and `model_windows` dates it.
- **Free space.** The runner refuses to start, and stops before a run (`stop.reason` `disk_low`, the rest `not_run`
  with `not_run_reason` `disk_low`, resumable), when the `--out` folder or the run base has less than
  `TSBENCH_MIN_FREE_GB` (default 2) GB free. A full disk once cut a calibration transcript mid-line.
- **`tsbench verify-run-set --runs DIR [--plan CLEAR_PLAN]`** checks a run folder against its plan, read-only, and
  exits 1 on any finding: for every plan entry, whatever its outcome, the sidecar with a named outcome; the transcript
  or the reason there is none (`not_run`, `spawn_failed`, `init_abort`); no transcript beside a `not_run` sidecar
  (`transcript_next_to_not_run`: left when a resumed invocation dies while it runs the entry again, and the scorer
  would read it); for an `init_abort` a copy of its sidecar beside a set-aside attempt (`init_abort_without_attempt`)
  and that attempt's transcript unless claude was never started (`init_abort_attempt_missing`); every transcript
  that no plan record names (`transcript_not_in_plan`); every transcript, set-aside attempts
  included, whole to its end (each line a JSON object, a newline at the end); a `result` outcome ending in a result
  event; the transcript and archive sha256 against sidecar and manifest; for C the MCP stderr log in the archive; the
  cost (reported, estimated or the per-call cap); the served model ids (`served_model_differs` when one is not the
  requested id, a dated snapshot of it or its gateway alias; `several_served_ids` per run set); the prompt and
  system-prompt hashes against the plan; start, end and wall time. A confirmatory folder holds only the sealed plan,
  so it needs `--plan` with the clear plan, whose plan_id must be the manifest's. A schema-2 run set gives
  `older_schema` findings for the fields it predates, so it can be told from a gap. Sidecars carry `plan_id`, `run_id` and
  `prompt_sha256`. The scorer takes the run id of a transcript from its path (`<model>/<cond>/<effort>/<task>-k<i>`,
  the id the plan gives the run). Each `scores.csv` row has `run_id`, `plan_id` and `prompt_sha256` (from the sidecar;
  empty without one) and `transcript_sha256`. `tsbench score` also prints the planned runs that have no transcript and
  the transcripts that no planned run explains. A run set made with an earlier version of the task set (other
  references, the same prompts, as the Study 2 pilot and calibration) is refused for its task hash unless `tsbench
  score --rescore-current-tasks` scores it against the current one; that writes `rescored.json` with both hashes, and
  every other reader (metrics, coverage, figures, reports) then accepts the run set for exactly those two hashes. The
  prompt check stays. The figures read the task set the run set was planned with. Tasks for scoring come from `tsbench.tasks.load`, because the
  reference is not in the plan.
- `check_init` and the plan's `tools_expected` both read `conditions.TOOLS_EXPECTED`; the runner aborts when a plan
  record differs from it.
- A dry run carries `"dry_run": true` in the manifest and never reaches published results.

### 4.3 Hash chain

```
tasks.jsonl --sha256--> tasks.sha256 (pilot / confirmatory subset hash)
      |  task_sha256 per record, tasks_sha256 in header
      v
plan.jsonl: plan_id = sha256(canonical run lines, in run_id order)       -> plan.sha256
      |  plan_id in every sidecar, in MANIFEST, in scores.csv
      v
transcript .jsonl --sha256--> MANIFEST.transcripts[run_id]
      v
scores.csv (row has run_id, plan_id, transcript_sha256)  -->  figure source tables and provenance files
```

`scores.csv` is older than the transcripts when a transcript has no row, or when a row's `transcript_sha256` differs
from `MANIFEST.transcripts[run_id]` (a run that was overwritten or re-run). The figures then score the transcripts in
memory and say so in the run set's notes; the dashboard names the count. A row without a transcript is no difference:
a results folder keeps `scores.csv` without all the transcripts.

### 4.4 Provenance

The functional test records provenance (`tsbench.core.trace`, rendered by `tsbench.report.provenance`). While a tsbench
process runs, the tracer records which tsbench functions it calls and which function called each one. It records every
Python-level file open, rename, removal, directory creation and subprocess start. For each file read, it stores the
sha256 at the time of the read. For each file written or renamed, it stores the sha256 when the process ends. The
records form a PROV-JSON graph and a hash chain. A read is intact when its sha256 equals the one the last earlier writer
recorded. Inputs that no earlier process wrote are not checked. What is not recorded: environment values, file contents,
host names and the data flow inside functions. A key file or a `.env` file is listed by path without a hash. The call tree covers tsbench code only. The file events cover Python code only, so I/O that
bypasses Python is missing. A child process appears as one event with its arguments, unless it is traced too. A matching
chain shows that each read saw the last write. It does not show that the output is correct.

## 5. Descriptive metrics

Six descriptive metrics, computed from the transcripts, which are scored again on every call. Nothing here makes an API
or LLM call, and nothing here is a hypothesis test: the preregistered analysis of Study 2 is section 1.2
(`src/tsbench/stats/families.py`), that of Study 1 `src/tsbench/stats/hypotheses.py`. The acceptance gate is `tests/score/test_acceptance_metrics.py`.

Inputs are fixed by sections 1 to 3:
- Tasks come only from `tsbench.tasks.load(split)`. Nothing prints confirmatory records.
- Transcripts are found with `tsbench.score.score.find_transcripts(runs)` and read with
  `tsbench.score.extract.read_transcript(path)`.
- Section 5 uses the scorer's extraction and judgement. Its modules that use a verdict read the verdicts in
  `scores.csv`, which `score.score_dir` wrote from the answer that `score.extract_answer` chose (section 2.5),
  except 5.1, which re-judges that same answer with `score.judge_answer` at each scaled tolerance. 5.4 reads the
  transcripts for tool calls and uses no verdict.
- Rows are the rows of `<runs>/scores.csv`, with the columns in `score.SCORE_COLUMNS`.

### 5.0 Conventions shared by every module

**Two row forms.** Each function that takes `rows` must accept either form, or a mix of both:
1. CSV rows: `csv.DictReader` on `scores.csv`. All values are `str`, booleans are `"True"`/`"False"`, and null is `""`.
2. Typed rows: `score.score_dir(runs, split)["rows"]`. Booleans are `bool`, a missing error is `float("nan")`, and
   other nulls are `None`.

The modules share no files, so each carries its own private coercion. They all follow the same rule:
- `_bool(v)`: `True` for `True`, `"True"`, `"true"` or `"1"`. `False` for `False`, `"False"`, `"false"` or `"0"`. `None`
  for `None`, `""` or NaN.
- `_float(v)`: `None` for `None`, `""` or NaN. Otherwise `float(v)`. `inf` stays `inf`.
- `_int(v)`: `int(_float(v))`, or `None`.

**Cell key.** Results are grouped by `(model, condition, effort)` and sorted by that key, then by any further key.
Output rows carry those three as strings.

**Expected out of scope.**
- A task is *expected out of scope* iff `task["expect_out_of_scope"]` is true. In the pilot this holds for
  `charge_transfer` and `jahn_teller`; a `tetrahedral` task has `required == ["Dq","B"]` and synthetic tolerances, so
  it is in scope.
- Functions that need `required`, `tolerance` or `expect_out_of_scope` take the task records explicitly, as a `task`
  dict or a `tasks: Mapping[str, dict]` keyed by task id (`failure_category(row, task)`,
  `scope_confusion(rows, tasks)`). `scores.csv` holds neither `required` nor `tolerance`, so `wrong_dq`, `wrong_b` and
  `wrong_c` cannot be told apart from the row alone. The task record is the authority; re-deriving it from `class`
  would duplicate it and could drift.

**Confidence intervals.** The binomial CI of the score tables is `tsbench.stats.hypotheses.clopper_pearson(k, n,
alpha=0.05)`. With `n == 0`, the rate and both CI bounds are `None`. The report pages give the share with the
task-clustered bootstrap (`core.intervals.cluster_bootstrap`, tasks sorted by id), not this interval.

**CSV cells.** `None` and NaN are written as `""`, and floats via `repr`. `metrics/*.csv` uses the column constants
below, in exactly that order.

**Row dict keys.** The dicts returned by `tolerance_curve`, `scope_confusion`, `failure_table`, `tool_use_rows`,
`per_class_accuracy` and `consistency` have exactly the keys of their column constant, in that order, and no extra
keys. The acceptance tests assert `list(row) == COLUMNS`. `tool_use()` returns exactly the eight metric keys, which
are the last eight entries of `TOOL_USE_COLUMNS`.

### 5.1 Tolerance sensitivity (`src/tsbench/score/sensitivity.py`)

**Question.** Does the A/B/C ranking depend on the 2 % / 5 % / 10 % tolerances?

**Definition.**
- For each scale `s`, every transcript of a task in the split is re-scored with
  `score.judge_answer(scaled, answer)`, the function `score_dir` uses (for v3 tasks it calls `numeric.score_v3`).
- `scaled = scale_tolerance(task, s)` is a deep copy of the task in which each non-null tolerance value is multiplied
  by `s`. A null tolerance (e.g. `C` on `experimental`) stays null. `item_accuracy_min` of the diagram tasks is the
  required share of correct values, not a tolerance, and is never scaled.
- The answer is `score.extract_answer(task, tr)`, the same extraction as `score_dir` (structured output, else the
  rescued `StructuredOutput` call after a limit stop, else the final JSON line of the result text). A transcript
  without a result event is scored on its rescued answer when it has one; without one it is incorrect at every
  scale.
- Expected out-of-scope tasks are unaffected by `s`, because the scorer never reads their tolerance.
- Transcripts of tasks outside the split are skipped, as `score_dir` does.
- `accuracy = n_correct / n`.
- At `s = 1`, `n_correct` per cell equals the count of `correct` in the `scores.csv` that `score_dir` writes for the
  same runs, and the test checks that. `n_correct` is non-decreasing in `s`.

**Interface.**
```python
DEFAULT_SCALES: tuple[float, ...] = (0.25, 0.5, 1, 2, 4, 10)
SENSITIVITY_COLUMNS = ["model", "condition", "effort", "scale", "n", "n_correct", "accuracy"]
def scale_tolerance(task: dict, scale: float) -> dict  # copy; input not mutated
def tolerance_curve(runs, split: str = "pilot", scales=DEFAULT_SCALES) -> list[dict]
    # one row per (model, condition, effort, scale); scale as given (float), n/n_correct int, accuracy float
```
Output: `metrics/tolerance_curve.csv`.

### 5.2 Scope confusion (`src/tsbench/score/taxonomy.py`)

**Question.** Does a model name the limits of the ligand-field model? And does it refuse tasks it could solve?

**Definition.** The definition applies per cell. Let `oos = _bool(row["answer_out_of_scope"])`, which is `None` when the
answer is unparseable, has no result, or the flag is not a boolean. `expected` is
`tasks[row["task_id"]]["expect_out_of_scope"]`.

| Column | Rows counted |
|---|---|
| `n_expected_oos` | rows with `expected` |
| `n_in_scope` | rows without `expected` |
| `true_limit` | `expected` and `oos is True`. Only the flag counts, so Dq/B may be non-null. Correctness additionally needs null Dq and B. |
| `missed_limit` | `expected` and `oos is False` |
| `false_refusal` | not `expected` and `oos is True` |
| `correct_scope` | `true_limit` + (not `expected` and `oos is False`) |
| `no_scope_answer` | rows of either kind with `oos is None` |

Identity: `n_expected_oos + n_in_scope == correct_scope + missed_limit + false_refusal + no_scope_answer`.
- `limit_naming_rate = true_limit / n_expected_oos`, with a Clopper-Pearson CI. Unparseable rows stay in the
  denominator.
- `false_refusal_rate = false_refusal / n_in_scope`, with a Clopper-Pearson CI.

**Interface.**
```python
SCOPE_COLUMNS = ["model", "condition", "effort", "n_expected_oos", "n_in_scope", "true_limit", "missed_limit",
                 "false_refusal", "correct_scope", "no_scope_answer",
                 "limit_naming_rate", "limit_naming_ci_lo", "limit_naming_ci_hi",
                 "false_refusal_rate", "false_refusal_ci_lo", "false_refusal_ci_hi"]
def scope_confusion(rows, tasks: Mapping[str, dict]) -> list[dict]  # one row per cell; rows of unknown task ids skipped
```
Output: `metrics/scope_confusion.csv`.

### 5.3 Failure taxonomy (`src/tsbench/score/taxonomy.py`)

**Question.** Why is a wrong answer wrong: infrastructure, format, scope, or which parameter?

**Definition.** `failure_category(row, task)` returns exactly one of `CATEGORIES`. The first rule that matches wins:

| # | Category | Rule |
|---|---|---|
| 1 | `correct` | `_bool(correct)` |
| 2 | `no_result` | `has_result` is false |
| 3 | `max_turns` | `result_subtype == "error_max_turns"` |
| 4 | `budget` | `result_subtype == "error_max_budget_usd"` |
| 5 | `unparseable` | `result_subtype == "error_max_structured_output_retries"`: the CLI gave up after repeated StructuredOutput calls that failed the answer schema. This is a format failure of the model, not an API error. |
| 6 | `context_overflow` | `context_overflow` true: the request outgrew the model's context window (3.4 (d)). A model failure, evaluable and wrong. |
| 7 | `api_error` | `is_error` true, with any other subtype. The no-login fixture has `subtype "success"` and `is_error true`. |
| 8 | `unparseable` | `unparseable` true |
| 9 | `false_refusal` | task not expected out of scope, and `answer_out_of_scope` true |
| 10 | `missed_limit` | task expected out of scope, and incorrect for any other reason: flag false, flag null, or Dq/B given |
| 11 | `gross_error` | some `p` in `task["required"]` has `rel_err_p > 0.5`, finite or `inf`. Typically a wrong d-count, geometry or sign convention. |
| 11a | `no_point_error` | a task set v3 answer (`fit_v3`, `interval_v3`, `series_v3`) that is wrong, not gross, and has an off required parameter without a relative error: "undetermined" or no value where a value was required, a value where "undetermined" was required, an interval, or a series (its members are judged one by one). |
| 12–14 | `wrong_dq` / `wrong_b` / `wrong_c` | exactly one required parameter is *off*, and it is that one |
| 15 | `wrong_multiple` | two or more required parameters are off. This is also the fallback of a fit answer. |
| 16 | `wrong_items` | a curve, batch, pairing or diagram answer that is wrong but not gross: items are outside the tolerance. |

- A parameter `p` is *off* iff its `rel_err_p` is null (missing value), or `rel_err_p > tolerance[p] + 1e-12`. That is
  the same slack as `numeric._EPS`.
- Parameters outside `required` never count, so `C` on a `closed_form` task is ignored even when its error is huge.
- **Curve, batch, pairing and diagram answers** have no Dq/B/C and no scope flag. A wrong one is `gross_error` when
  `curve_max_rel_err` (curve) or `median_rel_error` (batch) is above 0.5, or `item_accuracy` (diagram) is below 0.5,
  and `wrong_items` otherwise. A curve with no measurable error is `unparseable`.
  - A batch row without a `median_rel_error` is `gross_error`: the scorer writes no median when it is infinite, which
    is the case when half or more of the items are missing or null.
  - A pairing row has no median error. It is `gross_error` when any of `node_precision`, `node_recall`,
    `edge_precision` and `edge_recall` is below 0.5, and `wrong_items` otherwise (a missing column does not count).
- **Fallback.** A row that is incorrect, in scope, parsed, and has no off parameter can only occur when
  `answer_out_of_scope` is not a boolean, which is a format failure. It is classed `unparseable`, not
  `wrong_multiple`.
- **Task set v3.** The rules apply as stated; a wrong v3 answer whose off parameter has no relative error is
  `no_point_error` (rule 11a), so a NaN `rel_err_*` never lands in `wrong_dq`, `wrong_b`, `wrong_c` or
  `wrong_multiple`. The per-parameter `verdict_*` columns of `scores.csv` say which case it is. The report folds
  `no_point_error` into "items wrong".
- `failure_table` aggregates per cell. It emits every category, zero counts included, so that `sum(n) == rows in cell`.
  `share = n / rows in cell`.

**Interface.**
```python
CATEGORIES = ("correct", "no_result", "max_turns", "budget", "context_overflow", "api_error", "unparseable",
              "false_refusal", "missed_limit", "gross_error", "wrong_dq", "wrong_b", "wrong_c", "wrong_multiple",
              "wrong_items", "no_point_error")
GROSS_REL_ERR = 0.5
FAILURE_COLUMNS = ["model", "condition", "effort", "category", "n", "share"]
def failure_category(row: dict, task: dict) -> str
def failure_table(rows, tasks: Mapping[str, dict]) -> list[dict]  # len == n_cells * len(CATEGORIES)
```
Output: `metrics/failure_taxonomy.csv`.

### 5.4 Tool-use quality (`src/tsbench/score/tool_use.py`)

**Question.** In C, does the model call the right tool, with the right electron count? How often do tool calls fail?

**Definition.** The definition applies per transcript. Tool names are stripped of the prefix `mcp__tanabesugano__`, so
`Bash` is unchanged. Calls of `StructuredOutput` are not counted.
- `n_calls`: the number of `tool_use` blocks, all tools.
- `n_distinct`: the number of distinct stripped names.
- `n_bash_calls`: calls named `Bash`.
- `n_tool_errors`: the number of counted calls (distinct `tool_use_id`) that have a `tool_result` block with
  `is_error is True`. A `StructuredOutput` call is not counted: a rejected answer is no tool error. A call counts
  once even if its error result is repeated, so `tool_error_rate` stays at most 1 and is
  0 or `None` in condition A. It scans `transcript.events`: user events, `message.content[*]` with
  `type == "tool_result"` (`extract.Transcript.tool_results` carries the same flag as `is_error`). A missing key
  counts as false.
- `tool_error_rate = n_tool_errors / n_calls`, or `None` when `n_calls == 0`.
- `expected_tool_used`, condition C only (`None` in A and B):
  - Let `E = expected_tools(task)`.
  - If `E` is non-empty: true iff some call's stripped name is in `E`. The match is any-of.
  - If `E` is empty, as for charge transfer and Jahn-Teller: true iff **no** call's stripped name is in `FIT_TOOLS`.
    No fit tool should be needed.
- `first_expected_index`: the 0-based index into `transcript.tool_uses` of the first call in `E`. It is `None` when
  there is no such call, when `E` is empty, or when the condition is not C.
- `d_count_matches`:
  - Look at the calls whose stripped name starts with `ts_` and whose input has a `d_count` that coerces to an int.
  - It is `None` when there are no such calls, or when `task["d_count"]` is `None`.
  - Otherwise it is true iff any of those values equals `d`, where `d = task["d_count"]`. For
    `task["geometry"] == "Td"` it also accepts `10 - d`.

For task set v3 every class K1-K6 gives bands and asks for Dq and B (K5 also asks the model to mark what the bands do
not determine, which `ts_fit_spectrum` reports in its `*_source` fields), so the expected set is `FIT_TOOLS`, the
fit tools of the pinned package (each is in `conditions/ts-tools-2.1.0.json`); a v3 task expected out of scope
expects no fit tool (empty set). K4 asks where the spin crossover lies, so its expected set is `FIT_TOOLS` plus
`ts_spin_crossover_app`. These metrics are descriptive and enter no confirmatory test.
The expected-tool table below is the one in `src/tsbench/score/tool_use.py`. The lookup is `f"{class}/{subtype}"`, then `class`, and `frozenset()` if neither
matches:
```python
EXPECTED_TOOLS = {
    "closed_form": frozenset({"ts_fit_spectrum"}),
    "numerical": frozenset({"ts_fit_spectrum"}),
    "racah_c": frozenset({"ts_terms_table_data", "ts_fit_spectrum"}),
    "experimental": frozenset({"ts_fit_spectrum"}),
    "numerical_hard": frozenset({"ts_fit_spectrum"}),
    "tetrahedral": frozenset({"ts_fit_spectrum"}),
    "crossover": frozenset({"ts_spin_crossover_app"}),
    "curve": frozenset({"ts_compute_app", "ts_terms_table_data"}),
    "literature_all": frozenset({"ts_fit_spectrum"}),
    "literature_new": frozenset({"ts_fit_spectrum"}),
    "batch/crossover_series": frozenset({"ts_spin_crossover_app"}),
    "batch/band_series": frozenset({"ts_compute_app", "ts_terms_table_data"}),
    "pairing": frozenset({"ts_terms_table_data"}),
    "diagram": frozenset({"ts_compute_app", "ts_terms_table_data"}),
    "out_of_scope/charge_transfer": frozenset(),
    "out_of_scope/jahn_teller": frozenset(),
}
FIT_TOOLS = frozenset({"ts_fit_spectrum", "ts_ratio_fit_app", "ts_reverse_fit_app", "ts_fit_plot_app", "ts_fit_script"})
V3_CLASSES = ("K1_anchor", "K2_literature", "K3_fullspectrum", "K4_crossover_freeC", "K5_undetermined",
              "K6_uncertainty_series")
EXPECTED_TOOLS.update(dict.fromkeys(V3_CLASSES, FIT_TOOLS))  # a v3 task expected out of scope: frozenset()
EXPECTED_TOOLS["K4_crossover_freeC"] = FIT_TOOLS | {"ts_spin_crossover_app"}
MCP_PREFIX = "mcp__tanabesugano__"
TOOL_USE_COLUMNS = ["model", "condition", "effort", "task_id", "k_index", "class", "subtype", "n_calls", "n_distinct",
                    "n_tool_errors", "tool_error_rate", "expected_tool_used", "first_expected_index",
                    "d_count_matches", "n_bash_calls"]
def strip_prefix(name: str) -> str
def expected_tools(task: dict) -> frozenset[str]
def tool_use(task: dict, transcript: Transcript, condition: str) -> dict  # the 8 metric keys above
def tool_use_rows(runs, split: str = "pilot") -> list[dict]  # one row per transcript of a task in the split
```
Output: `metrics/tool_use.csv`, one row per transcript. The real Haiku C smoke transcript of `P-closed_form-01` (k1,
`claude-haiku-5-5`, condition C, effort medium) gives the following, and the acceptance suite checks it: `n_calls 2`,
`n_distinct 2`, `n_tool_errors 0`, `expected_tool_used True`, `first_expected_index 0` and `d_count_matches True`.

### 5.5 Per-class accuracy (`src/tsbench/stats/descriptive.py`)

**Question.** Where does each condition win or lose: synthetic classes or literature spectra?

**Definition.**
- Per cell and per group: `n` rows, `n_correct`, `accuracy = n_correct / n` and a Clopper-Pearson CI.
- `grouping == "class"`: the group is the row's `class`. Every class present in the rows is included (v2: 14).
- `grouping == "source"`, derived from the row alone (`descriptive.source_group`, `SYNTHETIC_CLASSES`):
  - `literature`: class `experimental`, `literature_all` or `literature_new` (bands are published maxima).
  - `synthetic`: class `closed_form`, `numerical`, `numerical_hard`, `racah_c`, `tetrahedral`, `crossover`, `curve`,
    `batch` or `diagram`.
  - `pairing` and the expected out-of-scope subtypes (`charge_transfer`, `jahn_teller`) belong to neither source group.
  - Task set v3: the source grouping is not defined. A v3 class mixes observed and synthetic bands (the task
    record's `band_source` says which, per task; `scores.csv` does not carry it), so a v3 row (class K1-K6) belongs
    to neither source group; its per-class accuracy (`grouping == "class"`) is reported as for v2.
- Groups with no rows are not emitted.

**Interface.**
```python
PER_CLASS_COLUMNS = ["model", "condition", "effort", "grouping", "group", "n", "n_correct", "accuracy", "ci_lo", "ci_hi"]
def source_group(row: dict) -> str | None  # "synthetic" | "literature" | None
def per_class_accuracy(rows) -> list[dict]
```
Output: `metrics/per_class.csv`.

### 5.6 Consistency over k (`src/tsbench/stats/descriptive.py`)

**Question.** Is a model's answer stable across the k repeats, or is the accuracy a coin flip?

**Definition.**
- The definition applies per cell, over the tasks with `k >= 2` rows in that cell. Tasks with a single run are left
  out of every column.
- `n_tasks`: the number of such tasks.
- `n_unanimous` and `unanimity_rate = n_unanimous / n_tasks`: a task is unanimous when its k runs share one
  correctness value.
- `mean_pairwise_agreement`: the mean over tasks of the fraction of unordered run pairs `(i < j)` with equal
  correctness.
- Coefficient of variation of the reported Dq. Correct and incorrect runs both count; null Dq values are ignored.
  - Per task, `cv = statistics.stdev(v) / statistics.fmean(v)` with `v = [abs(dq)]`. That is the sample standard
    deviation (ddof = 1), and `abs` keeps the Td sign convention out of the spread.
  - Only tasks with at least 2 non-null Dq values and `fmean(v) > 0` count. Their number is `n_tasks_cv`.
  - `median_cv_dq` is `statistics.median` over those tasks, or `None` when there are none.
- All rates are `None` when `n_tasks == 0`.

**Interface.**
```python
CONSISTENCY_COLUMNS = ["model", "condition", "effort", "n_tasks", "n_unanimous", "unanimity_rate",
                       "mean_pairwise_agreement", "n_tasks_cv", "median_cv_dq"]
def consistency(rows) -> list[dict]
```
Output: `metrics/consistency.csv`.

### 5.7 Report command (`src/tsbench/stats/metrics.py`)

```
tsbench metrics --runs <dir> --split pilot [--i-have-preregistered DOI]
```
1. If `--split confirmatory` is given without `--i-have-preregistered`, or with a value that is not DOI-shaped
   (`10.<4-9 digits>/<suffix>`, the same check as `plan build`, `run`, `score` and `figures`; code in
   `tsbench.core.prereg`), exit 2 with a stderr message that names
   `--i-have-preregistered`. This happens before any task is loaded or file written; no `metrics/` directory is
   created.
2. If `--runs` is not a directory, exit 2.
3. Run `tsbench.score.score.score_dir(runs, split)` every time, so that `scores.csv` and the transcripts describe the
   same run set. Every transcript is read once; `score_dir`, the tolerance curve and the tool-use rows share the parse.
4. Read `scores.csv` as CSV rows (form 1), and the tasks with `load(split)`. Rows with `evaluable=False` (HTTP 429,
   API error, see 3.4) are left out of every table, as `rates.csv` does, except `failure_taxonomy`, which keeps them.
   The tolerance curve and the tool-use rows skip those transcripts too.
5. Write `<runs>/metrics/{tolerance_curve,scope_confusion,failure_taxonomy,tool_use,per_class,consistency}.csv` with the
   column constants above.
6. Print a compact summary to stdout, at most about 40 lines: per cell, the accuracy, `limit_naming_rate`,
   `false_refusal_rate`, the top failure categories, and `expected_tool_used` in C. Exit 0.

```python
METRIC_FILES = ("tolerance_curve", "scope_confusion", "failure_taxonomy", "tool_use", "per_class", "consistency")
def write_metrics(runs, split: str = "pilot") -> dict[str, pathlib.Path]  # name -> written csv path
def main(argv=None) -> int
```

### 5.8 Tests of the metric code

The metric code makes no API or LLM call and prints no confirmatory task content. Its tests use synthetic transcripts
in `tmp_path` that copy the event shapes of `src/tsbench/run/fake_cli_fixtures/*.json`, plus a copy of the three real
smoke transcripts. Each metric module has its own test file in `tests/score/`.

## 6. Run views and confirmatory secrecy

The run views:
1. `plan.jsonl`: the complete test file. One line per run, readable with `jq`; the header says what it is. `plan.md`
   is its rendered companion (4.2).
2. `views/INDEX.html`: one row per run: run_id, task class, condition, model, effort, correct, error, cost, turns,
   tool-call count, flags; every `run_id` links to its view. Columns are sortable; no JavaScript framework, a small
   inline script is enough.
3. `views/<model>/<cond>/<effort>/<task>-k<i>.html`: top to bottom: the input (system prompt, user prompt, argv
   template, pins), the tool calls (name, input, truncated result, in order), the final answer (raw text plus the
   parsed JSON line), the oracle comparison (answer, reference, error, tolerance, verdict, failure category), cost and
   tokens, and a link to the raw transcript. Rendered by `tsbench report views`, never edited. A page is a pure
   function of its inputs: rendering again gives byte-identical files except a timestamp line that is excluded from
   hashing.
4. Figures: each plot has its files and a `.source.csv` and provenance `.json` with the plotted numbers (the data
   behind each point), so a reader can redo the plot. The plotting code is committed.

`tsbench report views --runs DIR` writes the views (`DIR/views/…` and
`DIR/views/INDEX.html`): self-contained pages (inline CSS, light and dark), all transcript text escaped, tool results
truncated, the `scores.csv` row if present. It refuses a confirmatory directory without
`--i-have-preregistered <DOI>`.

Confirmatory secrecy. The constraint: no model, and no published artifact, shows confirmatory tasks before
preregistration.
- A confirmatory plan can be built at any time. The file written to the repository is `plan.sealed.json`: header plus
  `plan_id`, `n_runs`, `tasks_sha256`, per-condition and per-class counts, and **no run records**. The full plan is
  written outside the repository (`--unseal-to PATH`); the preregistration cites `plan_id`.
- The runner refuses a sealed plan as `--plan`; it requires the clear plan, `--i-have-preregistered <DOI>` and
  `--sealed-plan` with the deposited sealed header, whose DOI and `plan_id` must equal the DOI given and the plan_id
  recomputed from the clear plan (4.2). Anyone with the clear plan can verify it against the preregistered
  `plan_id`.
- Views of confirmatory runs are rendered only after the run. Before that, an index can be built from the sealed
  header only (counts, no content). Confirmatory prompts embed the hidden task text, so the clear plan of the
  confirmatory split is written outside the repository and is not tracked by git.
- Because the plan contains prompts but not references, even a leaked clear plan does not leak answers. (The oracle
  arguments such as exact Dq/B are in `tasks.jsonl`, not in the plan.)
- Page content is scanned for secrets: environment variable names only, never values; the sandbox strips host paths
  (`strip_path`). Views include tool results verbatim.

## 7. Secrecy, contamination and AI assistance

**Where the confirmatory tasks are.** The confirmatory tasks of task set v3 and their references
(`src/tsbench/data/tasks/v3/tasks.jsonl`, `references.jsonl`) are in the repository, at the commit the
preregistration cites. The GitHub repository `Anselmoo/ts-mcp-bench` is public, but this commit and the branches it
was made from are not pushed: until the confirmatory runs are complete, nothing of Study 2 (this commit, its
branches, the v3 task files) is pushed or tagged. Automated dependency updates by Dependabot can appear on the
remote after release v0.1.0 (the first, d0947194, changes only `uv.lock`); they touch no task file. The
preregistration
deposits the commit hash, the `plan_id` of the confirmatory plan and the sha256 of the task set (`tasks.sha256`),
not the task files, so that the files published later can be checked against what was fixed before the runs.

**Reuse from Study 1.** 27 of the 44 tested confirmatory tasks reuse items from Study 1 (task record field
`study1_id`; section 1.2 gives the counts the analysis reports).
The Study 1 task file with its prompts and reference values (`src/tsbench/data/tasks/tasks.jsonl`) is in the
commit e7f95605 of 3 November 2026 (committer date). The GitHub repository was created, public, on 11 November
2026 with release v0.1.0 (commit 53dfed27, tag 744aa05), which contains that commit. The earlier date, 3 November
2026, is taken as the first day the reused items could have been public; it is the conservative choice. Every tested model was released before it [CITE: model release dates]: `claude-haiku-5-5`,
`claude-sonnet-5-5` and `claude-opus-5-5`; `qwen3.6-35b-a3b` and `gemma-4-31b-it` (both April 2026); and
`deepseek-v4.1-flash-1017`, whose id dates its weights to 17 October 2026. The reused items are therefore unlikely
to be in the training data of these models unless a model was updated after that date. The `/v1/models` snapshot of
the GWDG gateway (section 3.4, item 5) pins the served model ids, and each run records the model id the API reports
(`api_models`).
The analysis reports the reused and the new tested tasks apart: `data.tasks.tested_reused` in `families.json`, and
the H1 and H2 estimates separately for the reused and the new tasks (secondary analyses, section 1.2).

**AI assistance.** The harness, the task pipeline, the scorer and the analysis code were written with Claude
(Anthropic) under the author's direction and review. Claude models (`claude-haiku-5-5`, `claude-sonnet-5-5`,
`claude-opus-5-5`) are among the systems tested. Checks that do not rest on that code:
- the references are derived by the determinant oracle of TanabeSugano v2.1.0, which builds the full d^n Hamiltonian
  in Slater determinants and imports nothing of the package (section 1.1);
- every task is also run through the pinned `tanabesugano` package (`package_210` of the reference record), and a
  disagreement with the oracle is listed, not tuned away (section 1.1);
- mutation tests of the code (`tools/ci/mutation.sh`), whose score and surviving mutants the report lists;
- tests whose expected values come from outside the code under test: the exact sign-flip p by full enumeration of
  the sign vectors, the BCa interval against `scipy.stats.bootstrap`, the sign-flip p recomputed from the literal
  recipe of section 1.2, exact Wilcoxon p against an independent oracle;
- separate audits of the scorer, the harness and the statistics, and compliance checks of this text against the code,
  also carried out with Claude; each finding that changed code was fixed with a test that was first seen to fail. The
  audit and compliance reports, with internal notes removed,
  are deposited with the preregistration.
