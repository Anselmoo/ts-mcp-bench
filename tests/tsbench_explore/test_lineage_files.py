"""The overview page names the files behind every box, and these files exist in the repository."""

from __future__ import annotations

import json
import pathlib
import re

import pytest

from tsbench_explore import lineage

ROOT = pathlib.Path(__file__).resolve().parents[2]
GRAPH = ROOT / "results" / "study-2" / "analysis" / "lineage.json"


def test_every_group_names_its_files():
    assert set(lineage.GROUP_FILES) == set(lineage.GROUPS)
    assert all(lineage.GROUP_FILES.values())


@pytest.mark.parametrize(("recorded", "path"), [
    ("claude/scores.csv", "runs/study2/confirmatory/claude/scores.csv"),
    ("tsbench/data/tasks/v3/tasks.jsonl", "src/tsbench/data/tasks/v3/tasks.jsonl"),
    ("tsbench_explore/sources.json", "src/tsbench_explore/sources.json"),
])
def test_a_recorded_file_gets_its_path_in_the_repository(recorded, path):
    assert lineage._path(recorded) == path


@pytest.mark.skipif(not GRAPH.is_file(), reason="needs the delivered results")
def test_the_files_on_the_page_exist():
    graph = json.loads(GRAPH.read_text(encoding="utf-8"))
    named = {f for part in ("groups", "steps", "analyses") for x in graph[part] for f in x["files"]}
    in_git = {f for f in named if f.startswith(("src/", "results/"))}
    assert in_git
    assert [f for f in sorted(in_git) if not (ROOT / f).is_file()] == []
    assert all(re.match(r"(src|results|runs/study2/confirmatory)/", f) for f in named)


def test_the_page_opens_on_an_analysis_that_exists():
    page = (ROOT / "src" / "tsbench_explore" / "lineage.template.html").read_text(encoding="utf-8")
    assert re.search(r"pick\('a','(\w+)'\);", page)[1] in lineage.ANALYSES
