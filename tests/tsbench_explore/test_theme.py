"""The figure tokens: distinct, readable, the same in D3, and enforced on every figure."""
from __future__ import annotations

import dataclasses
import itertools
import json
import pathlib
import re

import numpy as np
import pytest

from tsbench_explore import theme
from tsbench_explore.style import contrast

SRC = pathlib.Path(theme.__file__).parent
CARD = theme.Card("Who gains?", "dot plot", (("table", "hides the size"), ("bars", "18 bars")))
FAMILIES = {"models": theme.MODELS, "conditions": theme.CONDITIONS, "outcomes": theme.OUTCOMES}
VISION = {  # Machado et al. 2009, severity 1, on linear RGB
    "normal": np.eye(3),
    "deutan": [[.367322, .860646, -.227968], [.280085, .672501, .047413], [-.011820, .042940, .968881]],
    "protan": [[.152286, 1.052583, -.204868], [.114503, .786281, .099216], [-.003882, -.048116, 1.051998]],
    "tritan": [[1.255528, -.076749, -.178779], [-.078411, .930809, .147602], [.004733, .691367, .303900]],
}


def lab(colour: str, vision) -> np.ndarray:
    v = np.array([int(colour[i:i + 2], 16) for i in (1, 3, 5)]) / 255
    v = np.where(v <= .04045, v / 12.92, ((v + .055) / 1.055) ** 2.4)
    m = np.array([[.4124564, .3575761, .1804375], [.2126729, .7151522, .0721750], [.0193339, .1191920, .9503041]])
    t = m @ np.clip(np.array(vision) @ v, 0, 1) / m.sum(axis=1)
    f = np.where(t > 216 / 24389, np.cbrt(t), (24389 / 27 * t + 16) / 116)
    return np.array([116 * f[1] - 16, 500 * (f[0] - f[1]), 200 * (f[1] - f[2])])


def ciede2000(p, q) -> float:
    (l1, a1, b1), (l2, a2, b2) = p, q
    c = (np.hypot(a1, b1) + np.hypot(a2, b2)) / 2
    g = 1.5 - .5 * np.sqrt(c ** 7 / (c ** 7 + 25. ** 7))
    c1, c2 = np.hypot(a1 * g, b1), np.hypot(a2 * g, b2)
    h1, h2 = (np.degrees(np.arctan2(b, a * g)) % 360 for a, b in ((a1, b1), (a2, b2)))
    dh = (h2 - h1 + 180) % 360 - 180 if c1 * c2 else 0.0
    h = (h1 + dh / 2) % 360 if c1 * c2 else h1 + h2
    lm, cm = (l1 + l2) / 2, (c1 + c2) / 2
    t = (1 - .17 * np.cos(np.radians(h - 30)) + .24 * np.cos(np.radians(2 * h)) + .32 * np.cos(np.radians(3 * h + 6))
         - .2 * np.cos(np.radians(4 * h - 63)))
    x = (l2 - l1) / (1 + .015 * (lm - 50) ** 2 / np.sqrt(20 + (lm - 50) ** 2))
    y = (c2 - c1) / (1 + .045 * cm)
    z = 2 * np.sqrt(c1 * c2) * np.sin(np.radians(dh / 2)) / (1 + .015 * cm * t)
    r = -np.sin(np.radians(60 * np.exp(-((h - 275) / 25) ** 2))) * 2 * np.sqrt(cm ** 7 / (cm ** 7 + 25. ** 7))
    return float(np.sqrt(x * x + y * y + z * z + r * y * z))


def test_color_distance_against_the_published_pair():
    """First test pair of Sharma, Wu and Dalal (2005) for CIEDE2000."""
    assert ciede2000((50, 2.6772, -79.7751), (50, 0, -82.7485)) == pytest.approx(2.0425, abs=5e-5)


@pytest.mark.parametrize("vision", VISION)
@pytest.mark.parametrize("family", FAMILIES)
def test_colors_of_a_family_stay_apart(family, vision):
    labs = {k: lab(t["color"], VISION[vision]) for k, t in FAMILIES[family].items()}
    for a, b in itertools.combinations(labs, 2):
        assert ciede2000(labs[a], labs[b]) >= 15, (a, b)


def test_no_color_has_two_meanings():
    colours = [t["color"] for tokens in FAMILIES.values() for t in tokens.values()] + theme.SHARE
    colours += theme.COLOR.values()
    assert len(colours) == len(set(colours))


@pytest.mark.parametrize("token", [*theme.MODELS.values(), *theme.CONDITIONS.values()], ids=lambda t: t["id"])
def test_marks_and_their_text_are_visible_on_white(token):
    assert contrast(token["color"]) >= 3
    assert contrast(theme.text_color(token)) >= 4.5


def test_share_scale_gets_steadily_darker():
    steps = [contrast(c) for c in theme.SHARE]
    assert steps == sorted(steps) and len(set(steps)) == len(steps)


def test_tokens_name_the_models_and_conditions_of_the_study():
    from tsbench_explore.data import CONDITIONS
    assert list(theme.CONDITIONS) == list(CONDITIONS) and len(theme.MODELS) == 6


def draw(width="single", colour=None, order=None):
    fig, ax = theme.figure(width, 50)
    models = order or list(theme.MODELS)
    for i, m in enumerate(models):
        kw = theme.mark(theme.MODELS[m])
        ax.plot([0, 1], [i, i], **(kw | ({"color": colour} if colour else {})))
    ax.set_yticks(range(len(models)), [theme.MODELS[m]["label"] for m in models])
    ax.set_xlabel("Share right (%)")
    return fig, ax


@pytest.mark.parametrize("width", ["single", "double"])
def test_a_figure_from_tokens_passes(tmp_path, width):
    fig, _ = draw(width)
    names = theme.save(fig, tmp_path / "f", CARD)
    assert sorted(names) == sorted(p.name for p in tmp_path.iterdir())
    assert json.loads((tmp_path / "f.card.json").read_text(encoding="utf-8"))["question"] == "Who gains?"


def test_outcome_bars_and_share_map_pass(tmp_path):
    fig, axs = theme.figure("double", 60, 1, 2)
    for i, t in enumerate(theme.OUTCOMES.values()):
        axs[0].bar(i, 1, **theme.area(t))
    cmap, norm = theme.share_map()
    fig.colorbar(axs[1].pcolormesh(np.linspace(0, 1, 12).reshape(3, 4), cmap=cmap, norm=norm), ax=axs[1])
    assert theme.save(fig, tmp_path / "f", CARD)


def spoil_color(ax):
    ax.axhline(2, color="#ff0000")


def spoil_name(ax):
    ax.axhline(2, color="red")


def spoil_size(ax):
    ax.text(0, 0, "x", fontsize=5.5)


def spoil_line(ax):
    ax.axhline(2, color=theme.COLOR["rule"], lw=0.2)


def spoil_font(ax):
    ax.text(0, 0, "x", fontfamily="DejaVu Sans")


def spoil_family(ax):
    ax.plot([0, 1], [2, 3], **theme.mark(theme.CONDITIONS["A"]))


@pytest.mark.parametrize("spoil, message", [
    (spoil_color, "#ff0000"), (spoil_name, "#ff0000"), (spoil_size, "text sizes"), (spoil_line, "lines under"),
    (spoil_font, "fallback font"),
    (spoil_family, "models and conditions")])
def test_a_broken_rule_is_refused_and_leaves_no_file(tmp_path, spoil, message):
    fig, ax = draw()
    spoil(ax)
    with pytest.raises(ValueError, match=message):
        theme.save(fig, tmp_path / "f", CARD)
    assert not list(tmp_path.iterdir())


def test_wrong_model_order_is_refused(tmp_path):
    fig, _ = draw(order=[*list(theme.MODELS)[1:], next(iter(theme.MODELS))])
    with pytest.raises(ValueError, match="models out of order"):
        theme.save(fig, tmp_path / "f", CARD)


def test_wrong_width_is_refused(tmp_path):
    fig, _ = draw()
    fig.set_figwidth(177.8 / 25.4)
    with pytest.raises(ValueError, match="width 177.8 mm"):
        theme.save(fig, tmp_path / "f", CARD)


@pytest.mark.parametrize("card", [
    theme.Card("", "a", CARD.rejected), theme.Card("Tokens per run", "a", CARD.rejected),
    theme.Card("Who?", "a", CARD.rejected[:1])])
def test_a_figure_without_a_question_is_refused(tmp_path, card):
    fig, _ = draw()
    with pytest.raises(ValueError, match="card:"):
        theme.save(fig, tmp_path / "f", card)


@pytest.mark.parametrize("path", sorted(SRC.glob("*.py")), ids=lambda p: p.stem)
def test_no_module_names_its_own_colors(path):
    if path.stem in {"style", "theme"}:
        pytest.skip("defines the style")
    text = path.read_text(encoding="utf-8")
    assert not re.findall(r"#[0-9a-fA-F]{6}\b|rcParams|figsize|from \.style|import style", text)


def test_command_line_reports_a_foreign_svg(tmp_path, capsys):
    svg = tmp_path / "x.svg"
    svg.write_text('<svg width="171mm" height="60mm"><path style="fill: red"/></svg>', encoding="utf-8")
    assert theme.main([str(svg)]) == 1
    assert "not written as a token" in capsys.readouterr().out


def test_a_figure_holds_no_sentences():
    import matplotlib.pyplot as plt

    fig, ax = plt.subplots()
    ax.text(0, 0, "Dashed: the band left out. Right columns: answers of that fit.")
    ax.text(0, 1, "C = 3616 cm$^{-1}$")
    assert len(theme.check_text(fig)) == 1
    plt.close(fig)


def test_a_card_keeps_the_question_the_form_and_the_status_and_no_result(tmp_path):
    fig, _ = draw()
    files = theme.save(fig, tmp_path / "f", dataclasses.replace(CARD, status="confirmatory"))
    card = json.loads((tmp_path / "f.card.json").read_text(encoding="utf-8"))
    assert set(card) == {"question", "form", "rejected", "status"}
    assert card["status"] == "confirmatory"
    assert sorted(p.name for p in tmp_path.iterdir()) == sorted(files)
    assert not [f for f in files if f.endswith(".txt")]


def test_clip_paths_get_names_that_do_not_depend_on_hashes():
    def svg(a, b):
        return f'<g clip-path="url(#{a})"/><g clip-path="url(#{b})"/><clipPath id="{a}"/><clipPath id="{b}"/>'

    one, two = svg("pb6b5065616", "p0123456789"), svg("pf94f71d63f", "pabcdefabcd")
    assert theme.number_clips(one) == theme.number_clips(two) == svg("clip1", "clip2")


def test_a_card_is_exploratory_unless_it_says_otherwise_and_an_unknown_status_is_refused(tmp_path):
    assert CARD.status == "exploratory"
    fig, _ = draw()
    with pytest.raises(ValueError, match="card: the status is not one of"):
        theme.save(fig, tmp_path / "f", dataclasses.replace(CARD, status="secondary"))
    assert not list(tmp_path.iterdir())
