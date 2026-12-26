"""The drawings of the study design, the second figures of an analysis, and the words the figures use."""
from __future__ import annotations

import hashlib
import itertools
import json
import pathlib
import re

import matplotlib.pyplot as plt
import pytest

from tsbench_explore import (
    ANALYSES,
    answer_atlas,
    back_to_bands,
    drawings,
    lineage,
    named_levels,
    other_spin,
    second_solution,
    strong_and_weak,
    theme,
    typical_spectrum,
    what_fixes_c,
    wrong_matrix,
)
from tsbench_explore.levels import require_octahedral, symbol
from tsbench_explore.record import draw, read_table
from tsbench_explore.shapes import readings

RESULTS = pathlib.Path(__file__).resolve().parents[2] / "results" / "study-2" / "analysis" / "results"
needs_results = pytest.mark.skipif(not RESULTS.is_dir(), reason="needs the delivered results")


def texts(svg: pathlib.Path) -> list[str]:
    """The visible texts of an SVG: its text elements, and the comments in which matplotlib repeats a text with math."""
    found = re.findall(r"<text\b[^>]*>(.*?)</text>|<!-- (.*?) -->", svg.read_text(encoding="utf-8"), flags=re.S)
    return [re.sub(r"<[^>]+>", "", plain or math) for plain, math in found]


def task_file(folder: pathlib.Path, tasks: list[tuple[str, str]]) -> pathlib.Path:
    path = folder / "tasks.jsonl"
    path.write_text("".join(json.dumps({"class": c, "split": s}) + "\n" for c, s in tasks), encoding="utf-8")
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    (folder / "tasks.sha256").write_text(f"{digest}  tasks.jsonl\n", encoding="utf-8")
    return path


def test_the_flow_chart_counts_the_tested_tasks_of_the_study():
    assert drawings.tested_tasks() == {"S1": 18, "S2": 16, "S3": 10}


def test_pilot_tasks_and_untested_classes_are_not_counted(tmp_path):
    tested = [("K1_anchor", "confirmatory"), ("K2_literature", "confirmatory"), ("K4_crossover_freeC", "confirmatory")]
    path = task_file(tmp_path, [*tested, ("K1_anchor", "pilot"), ("K5_undetermined", "confirmatory")])
    assert drawings.tested_tasks(path) == {"S1": 2, "S2": 1, "S3": 0}


def test_a_changed_task_set_is_refused(tmp_path):
    path = task_file(tmp_path, [("K1_anchor", "confirmatory")])
    path.write_text(path.read_text(encoding="utf-8") + "\n", encoding="utf-8")
    with pytest.raises(ValueError, match="tasks.sha256"):
        drawings.tested_tasks(path)


@pytest.fixture(scope="module")
def drawn(tmp_path_factory):
    before = pytest.MonkeyPatch()
    before.setenv("SOURCE_DATE_EPOCH", "0")
    folder = tmp_path_factory.mktemp("drawings")
    drawings.draw_all(folder)
    yield folder
    before.undo()


def test_every_drawing_is_written_and_names_no_analysis(drawn):
    assert {p.name for p in drawn.iterdir()} == {
        f"{name}.{e}" for name in drawings.DRAWINGS for e in ("pdf", "svg", "png", "card.json")}
    assert not {"drawings", *drawings.DRAWINGS} & set(ANALYSES)


def test_the_flow_chart_shows_the_counts(drawn):
    shown = " ".join(texts(drawn / "test_order.svg"))
    assert [shown.count(f"({n} tasks)") for n in (44, 18, 16, 10)] == [2, 1, 1, 1]


@pytest.mark.parametrize(("change", "code", "named"), [
    (None, 0, "identical"),
    ("edit", 1, "test_order.svg"),
    ("remove", 1, "test_order.svg"),
    ("add", 1, "other.svg"),
])
def test_check_finds_a_changed_a_missing_and_an_extra_file(drawn, tmp_path, capsys, change, code, named):
    for p in drawn.iterdir():
        (tmp_path / p.name).write_bytes(p.read_bytes())
    path = tmp_path / "test_order.svg"
    if change == "edit":
        path.write_bytes(path.read_bytes() + b" ")
    elif change == "remove":
        path.unlink()
    elif change == "add":
        (tmp_path / "other.svg").write_text("", encoding="utf-8")
    before = {p.name: p.read_bytes() for p in tmp_path.iterdir()}
    assert drawings.main(["--out", str(tmp_path), "--check"]) == code
    assert capsys.readouterr().out == (f"drawings: {named}\n" if code == 0 else f"drawings: differs: {named}\n")
    assert {p.name: p.read_bytes() for p in tmp_path.iterdir()} == before


def test_the_colors_and_sizes_of_the_schematic_stay_out_of_other_figures(tmp_path):
    card = theme.Card("Who?", "drawing", (("a", "b"), ("c", "d")))
    fig, ax = theme.figure("single", 40)
    ax.axhline(0.5, color=theme.TOKENS["schematic"]["server"])
    ax.text(0, 0, "x", fontsize=theme.TOKENS["schematic"]["text_pt"]["letter"])
    with pytest.raises(ValueError, match="text sizes.*colors that are no token"):
        theme.save(fig, tmp_path / "f", card)
    assert theme.save(fig, tmp_path / "f", card, schematic=True)


@pytest.mark.parametrize(("words", "schematic", "good"), [
    (12, False, True), (13, False, False), (13, True, True), (14, True, False)])
def test_the_longest_text(tmp_path, words, schematic, good):
    fig, ax = theme.figure("single", 40)
    ax.text(0, 0, " ".join(["word"] * words))
    card = theme.Card("Who?", "drawing", (("a", "b"), ("c", "d")))
    if good:
        assert theme.save(fig, tmp_path / "f", card, schematic)
    else:
        with pytest.raises(ValueError, match="sentence in the figure"):
            theme.save(fig, tmp_path / "f", card, schematic)


@pytest.mark.parametrize(("term", "expected"), [
    ("4_T_1#0", r"$^4\mathrm{T}_{1\mathrm{g}}$"), ("2_T_1#1", r"$^2\mathrm{T}_{1\mathrm{g}}$(2)"),
    ("1_E#0", r"$^1\mathrm{E}_{\mathrm{g}}$"), ("3_A_2", r"$^3\mathrm{A}_{2\mathrm{g}}$")])
def test_a_term_of_an_octahedral_complex_carries_a_g(term, expected):
    assert symbol(term, gerade=True) == expected


@needs_results
@pytest.mark.parametrize(("module", "second"), [(strong_and_weak, "spin_told"), (what_fixes_c, "undetermined")])
def test_an_analysis_draws_its_second_figure_from_the_same_tables(tmp_path, module, second):
    name = module.__name__.rsplit(".", 1)[1]
    tables = json.loads((RESULTS / name / "provenance.json").read_text(encoding="utf-8"))["figure_draws_from"]["tables"]
    files = draw(module.figure, tables, RESULTS / name, tmp_path)
    assert {f.split(".")[0] for f in files} == {name, second}
    for stem in (name, second):
        assert texts(tmp_path / f"{stem}.svg") == texts(RESULTS / name / f"{stem}.svg") != []


@needs_results
@pytest.mark.parametrize("name", drawings.DRAWINGS)
def test_the_delivered_drawings_are_the_ones_the_code_draws(drawn, name):
    """Compared by their texts: the shapes of the letters depend on the fonts of the machine."""
    assert texts(drawn / f"{name}.svg") == texts(RESULTS / "drawings" / f"{name}.svg") != []
    delivered = json.loads((RESULTS / "drawings" / f"{name}.card.json").read_text(encoding="utf-8"))
    assert json.loads((drawn / f"{name}.card.json").read_text(encoding="utf-8")) == delivered


@needs_results
def test_the_example_is_solved_only_when_the_spin_is_given():
    fits = [r for r in read_table(RESULTS / "strong_and_weak" / "fits.csv") if r["task_id"] == strong_and_weak.CASE]
    assert [(r["sent"], r["right"]) for r in fits] == list(zip(strong_and_weak.SENT, (False, False, True), strict=True))
    assert fits[-1]["n_contradict"] == 0
    shown = [t for t in texts(RESULTS / "strong_and_weak" / "strong_and_weak.svg") if t in ("correct", "incorrect")]
    assert shown[:3] == ["incorrect", "incorrect", "correct"]


def terms_in(svg: pathlib.Path) -> list[str]:
    """The term symbols that `symbol` wrote into a figure, without the number behind a repeated term."""
    return re.findall(r"\$\^\d\\mathrm\{[AET]\}(?:_\{[^$]*\})?\$", " ".join(texts(svg)))


def drawn_again(module, folder: pathlib.Path) -> list[str]:
    """The files that the code of today draws from the delivered tables of an analysis."""
    name = module.__name__.rsplit(".", 1)[1]
    tables = json.loads((RESULTS / name / "provenance.json").read_text(encoding="utf-8"))["figure_draws_from"]["tables"]
    return draw(module.figure, tables, RESULTS / name, folder)


@needs_results
@pytest.mark.parametrize(("module", "n_terms"), [
    (back_to_bands, {"back_to_bands": 4}), (named_levels, {"named_levels": 9}), (other_spin, {"other_spin": 6}),
    (second_solution, {"second_solution": 12}), (strong_and_weak, {"strong_and_weak": 12}),
    (typical_spectrum, {"typical_spectrum": 4}), (what_fixes_c, {"what_fixes_c": 7, "undetermined": 7}),
    (wrong_matrix, {"wrong_matrix": 2})])
def test_the_terms_of_octahedral_complexes_carry_a_g(tmp_path, module, n_terms):
    """Every label that `symbol` writes into these figures, one per level drawn, ends in g."""
    drawn_again(module, tmp_path)
    for stem, n in n_terms.items():
        terms = terms_in(tmp_path / f"{stem}.svg")
        assert len(terms) == n, terms
        assert [t for t in terms if "\\mathrm{g}" not in t] == []


@needs_results
def test_the_atlas_gives_a_g_to_the_octahedral_complexes_only(tmp_path):
    """The tetrahedral tasks are those of the task table, and their labels are the only ones without g."""
    drawn_again(answer_atlas, tmp_path)
    tasks = {t["task_id"]: t for t in read_table(RESULTS / "answer_atlas" / "tasks.csv")}
    bands = [b for b in read_table(RESULTS / "answer_atlas" / "bands.csv") if b["level"]]
    for page in sorted({t["page"] for t in tasks.values()}):
        here = [(b["level"], tasks[b["task_id"]]["geometry"]) for b in bands if tasks[b["task_id"]]["page"] == page]
        expected = [symbol(level.split("#")[0], gerade=geometry == "Oh") for level, geometry in here]
        assert sorted(terms_in(tmp_path / f"answer_atlas_{page}.svg")) == sorted(expected)
    assert {t["geometry"] for t in tasks.values()} == {"Oh", "Td"}


@pytest.mark.parametrize(("geometry", "parts"), [("Oh", 10), ("Td", 14)])
def test_labels_with_a_g_stand_further_apart(geometry, parts):
    """In parts of the panel height; the bands are closer than that and the labels are pushed apart."""
    fig, ax = theme.figure("single", 40)
    bands = [{"band_cm1": e, "level": "3_T_1#0"} for e in (10000.0, 10100.0)]
    runs = [{"x": x, "condition": c, "model": m, "outcome": "right", "format_rejected": False, "reason": ""}
            for x, (c, m) in enumerate(itertools.product("ABC", theme.MODELS))]
    task = {"top_cm1": 14000.0, "geometry": geometry, "task": "K1-01", "d": 2, "system": "", "open": "",
            "n_right_A": 6, "n_right_B": 6, "n_right_C": 6}
    answer_atlas._panel(ax, task, bands, runs, [])
    low, high = (t.get_position()[1] for t in ax.texts[:2])
    plt.close(fig)
    assert high - low == pytest.approx(14000 / parts)


@pytest.mark.parametrize(("geometry", "good"), [("Oh", True), ("Td", False), (None, False)])
def test_only_an_octahedral_task_may_be_drawn_with_a_g(geometry, good):
    tasks = {"a": {"geometry": "Oh"}, "b": {"geometry": geometry}}
    require_octahedral(tasks, "a")
    if good:
        require_octahedral(tasks, "a", "b")
    else:
        with pytest.raises(ValueError, match=f"b: .*{geometry}"):
            require_octahedral(tasks, "a", "b")


@pytest.mark.parametrize("module", [back_to_bands, named_levels, other_spin, second_solution, strong_and_weak,
                                    what_fixes_c, wrong_matrix], ids=lambda m: m.__name__.rsplit(".", 1)[1])
def test_an_analysis_refuses_a_tetrahedral_example(module):
    """The figures write the g of their example without looking it up, so `run` must stop at another geometry."""
    records = [json.loads(line) for line in drawings.TASKS.read_text(encoding="utf-8").splitlines() if line.strip()]
    tasks = {t["id"]: t | {"geometry": "Td"} for t in records}
    study = type("S", (), {"rows": [], "tasks": lambda _: tasks, "references": lambda _: {}})()
    with pytest.raises(ValueError, match="not octahedral"):
        module.run(study)


@needs_results
def test_a_level_below_its_band_has_a_true_minus_sign():
    shown = " ".join(texts(RESULTS / "back_to_bands" / "back_to_bands.svg"))
    below = [r for r in read_table(RESULTS / "back_to_bands" / "example.csv") if r["miss_cm1"] < 0]
    assert below
    assert all(f"−{-r['miss_cm1']:.0f}" in shown for r in below)
    assert not re.search(r"  -\d", shown)


@pytest.mark.parametrize("gerade", [False, True])
def test_only_an_octahedral_complex_gets_the_g_in_the_shared_level_scheme(gerade):
    fig, ax = theme.figure("single", 40)
    level = {"band_cm1": 100.0, "e_cm1": 101.0, "term": "3_T_1#1"}
    readings(ax, [{"band_cm1": 100.0, "text": "100"}], [[level]], [0.5], 200, **({"gerade": True} if gerade else {}))
    assert [t.get_text() for t in ax.texts] == ["100", symbol("3_T_1#1", gerade)]


@needs_results
def test_figures_say_correct_and_not_right():
    """"(right)" names the axis on the right side; everywhere else the word would stand for a correct answer."""
    found = {p.name: hits for p in sorted(RESULTS.rglob("*.svg"))
             if (hits := [t for t in texts(p) if re.search(r"(?<![\\(])\b[Rr]ight\b", t)])}
    assert found == {}


@needs_results
def test_the_page_shows_every_figure_and_the_main_one_first():
    graph = lineage.build(RESULTS, RESULTS.parent / "claims.toml")
    shown = {a["name"]: a["figures"] for a in graph["analyses"]}
    assert shown["strong_and_weak"] == ["strong_and_weak.png", "spin_told.png"]
    assert shown["what_fixes_c"] == ["what_fixes_c.png", "undetermined.png"]
    assert shown["answer_atlas"] == [f"answer_atlas_{k}.png" for k in range(1, 7)]
    assert shown["confirmatory"] == []
    text = lineage.readme(graph)
    assert "- Figures: `results/strong_and_weak/strong_and_weak.png`, `results/strong_and_weak/spin_told.png`" in text
    assert all(f"`results/drawings/{name}.png`" in text for name in drawings.DRAWINGS)
