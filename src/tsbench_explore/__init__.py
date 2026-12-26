"""Exploratory analyses of the Study 2 confirmatory runs (post hoc, not preregistered).

    python -m tsbench_explore.cli run <analysis|all> --data <confirmatory folder> --out <folder>
    python -m tsbench_explore.cli check --data <confirmatory folder> --out <folder>

Kept apart from the preregistered analysis (`tsbench stats families`): nothing here changes a verdict, a score or a
preregistered test. The confirmatory run folders are only read. Every transcript is opened through `data.Study2`, which
compares its sha256 with the folder's MANIFEST.json before it is used; the verdicts are the frozen columns of
`scores.csv`. Each analysis writes tables (`.csv`), at most one figure (PDF, SVG, PNG with pinned dates, drawn with the
vendored Figura style) and a provenance record (`provenance.json`: the sha256 of every input, every output and every
module of this package, the columns and transcript parts it read, the tables its figure draws, the git commit and the
package versions). `lineage` turns these records into the map from data to numbers. `claims.toml` in the delivery
folder names every number that a text prints, the table cell it comes from and the string it must render to;
`check` recomputes everything and compares.
"""
from __future__ import annotations

__all__ = ["ANALYSES", "STATUS"]

STATUS = "exploratory (post hoc, not preregistered)"

# analysis name -> "module:function" returning an `record.Result`
ANALYSES: dict[str, str] = {
    "task_map": "tsbench_explore.task_map:run",
    "named_levels": "tsbench_explore.named_levels:run",
    "second_solution": "tsbench_explore.second_solution:run",
    "typical_spectrum": "tsbench_explore.typical_spectrum:run",
    "effect_sizes": "tsbench_explore.effect_sizes:run",
    "lowest_band": "tsbench_explore.lowest_band:run",
    "foreign_band": "tsbench_explore.foreign_band:run",
    "what_fixes_c": "tsbench_explore.what_fixes_c:run",
    "server_message": "tsbench_explore.server_message:run",
    "stated_intervals": "tsbench_explore.stated_intervals:run",
    "outcome_triangle": "tsbench_explore.outcome_triangle:run",
    "cost_of_right": "tsbench_explore.cost_of_right:run",
    "writing_budget": "tsbench_explore.writing_budget:run",
    "read_and_write": "tsbench_explore.read_and_write:run",
    "class_radar": "tsbench_explore.class_radar:run",
    "task_wheel": "tsbench_explore.task_wheel:run",
    "task_models": "tsbench_explore.task_models:run",
    "script_style": "tsbench_explore.script_style:run",
    "who_confirms": "tsbench_explore.who_confirms:run",
    "time_split": "tsbench_explore.time_split:run",
    "when_it_pays": "tsbench_explore.when_it_pays:run",
    "after_the_warning": "tsbench_explore.after_the_warning:run",
    "last_fits": "tsbench_explore.last_fits:run",
    "same_path": "tsbench_explore.same_path:run",
    "library_functions": "tsbench_explore.library_functions:run",
    "t1_block": "tsbench_explore.t1_block:run",
    "repair": "tsbench_explore.repair:run",
    "error_compass": "tsbench_explore.error_compass:run",
    "hard_together": "tsbench_explore.hard_together:run",
    "repeats_vs_chance": "tsbench_explore.repeats_vs_chance:run",
    "precision_target": "tsbench_explore.precision_target:run",
    "misfit_landscape": "tsbench_explore.misfit_landscape:run",
    "tool_circle": "tsbench_explore.tool_circle:run",
    "script_circle": "tsbench_explore.script_circle:run",
    "run_strips": "tsbench_explore.run_strips:run",
    "pick_the_fit": "tsbench_explore.pick_the_fit:run",
    "how_runs_end": "tsbench_explore.how_runs_end:run",
    "significant_digits": "tsbench_explore.significant_digits:run",
    "without_a_call": "tsbench_explore.without_a_call:run",
    "shell_effort": "tsbench_explore.shell_effort:run",
    "format_gate": "tsbench_explore.format_gate:run",
    "wrong_matrix": "tsbench_explore.wrong_matrix:run",
    "other_spin": "tsbench_explore.other_spin:run",
    "back_to_bands": "tsbench_explore.back_to_bands:run",
    "strong_and_weak": "tsbench_explore.strong_and_weak:run",
    "small_print": "tsbench_explore.small_print:run",
    "mixed_element": "tsbench_explore.mixed_element:run",
    "other_cases": "tsbench_explore.other_cases:run",
    "won_and_lost": "tsbench_explore.won_and_lost:run",
    "weights": "tsbench_explore.weights:run",
    "confirmatory": "tsbench_explore.confirmatory:run",
    "rejected_answers": "tsbench_explore.rejected_answers:run",
    "other_rules": "tsbench_explore.other_rules:run",
    "tolerances": "tsbench_explore.tolerances:run",
    "answer_atlas": "tsbench_explore.answer_atlas:run",
}
