"""The one style of the Study 2 figures, enforced.

How to draw a figure
    1. Fill in a `Card`: the reader's question, the form, and two forms you rejected and why. No question, no figure: a
       number belongs in a sentence and a lookup in a table. The card holds no result; captions are kept elsewhere.
    2. `fig, axs = figure("double", 70, 1, 3)`. There are two widths, one and two columns.
    3. Take every color, marker, size and label from here: `mark(MODELS[m])`, `area(OUTCOMES["right"])`, `share_map()`,
       `COLOR["rule"]`, `TEXT["note"]`. Never write a color in an analysis module; a test refuses it.
    4. `save(fig, stem, card)`. It refuses a figure that breaks a rule and names the rule.

Rules
    - One color, one meaning, in every figure. Models and conditions are marks (points, lines), outcomes are areas with
      a thin outline, a share from 0 to 100 % is the one-hue scale with its color bar.
    - One panel colors one family: models or conditions or outcomes. The other two get an axis or a panel.
    - Gray is text and context (axes, reference lines, regions). It never stands for a model or a condition.
    - Models always run Opus, Sonnet, Haiku, DeepSeek, Gemma, Qwen; conditions A, B, C.
    - Color never works alone: a marker, a position or a label repeats it.

The values are in `tokens.json`. An SVG drawn elsewhere can be held against the same rules:
    python -m tsbench_explore.theme figure.svg
"""
from __future__ import annotations

import dataclasses
import json
import pathlib
import re
import sys

from tsbench.figures.render import save as _save
from tsbench.figures.render import setup

from .style import ink_for

TOKENS = json.loads(pathlib.Path(__file__).with_name("tokens.json").read_text(encoding="utf-8"))
COLOR = {k: v for k, v in TOKENS["neutral"].items() if k != "about"}
MODELS = {t["id"]: t for t in TOKENS["models"]}
CONDITIONS = {t["id"]: t for t in TOKENS["conditions"]}
OUTCOMES = {t["id"]: t for t in TOKENS["outcomes"]}
SHARE = TOKENS["share"]["colors"]
TEXT, LINE, WIDTH_MM = TOKENS["text_pt"], TOKENS["line_pt"], TOKENS["page"]["width_mm"]
MARKER = {"circle": "o", "square": "s", "triangle": "^", "triangle-down": "v", "diamond": "D", "cross": "X"}


STATUS = ("exploratory", "confirmatory")


@dataclasses.dataclass(frozen=True)
class Card:
    """Why the figure exists. `rejected` holds two (form, reason) pairs; a table or a sentence counts as a form.

    The figure keeps labels, keys and short notes at the data and no sentences (`check_text`). `status` is one of
    `STATUS`: only a figure of preregistered tests is "confirmatory"."""

    question: str
    form: str
    rejected: tuple[tuple[str, str], ...]
    status: str = "exploratory"

    def problems(self) -> list[str]:
        out = [f"card: no {k}" for k in ("question", "form") if not getattr(self, k).strip()]
        if self.question.strip() and not self.question.strip().endswith("?"):
            out.append("card: the question is not a question")
        if len(self.rejected) < 2 or not all(form.strip() and why.strip() for form, why in self.rejected):
            out.append("card: name two rejected forms with a reason")
        if self.status not in STATUS:
            out.append(f"card: the status is not one of {', '.join(STATUS)}")
        return out


def figure(width: str, height_mm: float, *args, **kwargs):
    """`plt.subplots(*args, **kwargs)` at a fixed width ("single", "double") with the fixed style."""
    if height_mm > TOKENS["page"]["max_height_mm"]:
        raise ValueError(f"{height_mm} mm is higher than the page allows")
    from matplotlib import _mathtext

    plt, _jfs = setup("neutral")
    _mathtext.SHRINK_FACTOR = TOKENS["exponent"]["scale"]  # no public setting; the default 0.7 gives 4.2 pt
    plt.rcParams.update({
        "font.size": TEXT["label"], "axes.labelsize": TEXT["label"], "axes.titlesize": TEXT["label"],
        "xtick.labelsize": TEXT["note"], "ytick.labelsize": TEXT["note"], "legend.fontsize": TEXT["note"],
        "text.color": COLOR["ink"], "axes.labelcolor": COLOR["ink"], "axes.edgecolor": COLOR["ink"],
        "xtick.color": COLOR["ink"], "ytick.color": COLOR["ink"], "lines.linewidth": LINE["data"],
        "lines.markersize": TOKENS["marker_pt"], "axes.linewidth": LINE["thin"], "hatch.linewidth": LINE["thin"],
        "hatch.color": COLOR["rule"], "axes.prop_cycle": plt.cycler(color=[COLOR["ink"]]),
    })
    size = (WIDTH_MM[width] / 25.4, height_mm / 25.4)
    return plt.subplots(*args, figsize=size, layout="constrained", **kwargs)


def finish(fig, folder: pathlib.Path, name: str, card: Card, schematic: bool = False) -> list[str]:
    """`save` as `<folder>/<name>`, then close the figure."""
    import matplotlib.pyplot as plt

    files = save(fig, folder / name, card, schematic)
    plt.close(fig)
    return files


def mark(token: dict) -> dict:
    """Keywords for `ax.plot`: color and marker of a model or a condition."""
    fill = token["color"] if token["filled"] else COLOR["paper"]
    return {"color": token["color"], "marker": MARKER[token["marker"]], "markerfacecolor": fill,
            "markeredgecolor": token["color"], "markeredgewidth": LINE["data"], "label": token["label"]}


def area(token: dict) -> dict:
    """Keywords for `ax.bar`, `ax.barh` or a patch: fill, thin outline and hatch of an outcome."""
    return {"facecolor": token["color"], "edgecolor": COLOR["muted"], "linewidth": LINE["thin"],
            "hatch": "////" if token["hatch"] else None, "label": token["label"]}


def text_color(token: dict) -> str:
    """The token's color, darkened until text in it reads on white (4.5:1)."""
    return ink_for(token["color"])


def share_map():
    """(cmap, norm) for a share from 0 to 1 in six equal steps. Draw its color bar."""
    from matplotlib.colors import BoundaryNorm, ListedColormap

    n = len(SHARE)
    return ListedColormap(SHARE, name="share"), BoundaryNorm([k / n for k in range(n + 1)], n)


def allowed_colors(schematic: bool = False) -> set[str]:
    named = [t["color"] for t in (*MODELS.values(), *CONDITIONS.values(), *OUTCOMES.values())]
    extra = [v for v in TOKENS["schematic"].values() if str(v).startswith("#")] if schematic else []
    return {*COLOR.values(), *SHARE, *named, *map(ink_for, named), *extra}


def check(svg: str, schematic: bool = False) -> list[str]:
    """What an SVG breaks: page size, text size, line weight, font, colors. Empty list: passed.

    Args:
        svg (str): the file as text.
        schematic (bool): also allow the colors and text sizes under "schematic" in `tokens.json`.
    """
    out = []
    head = re.search(r"<svg[^>]*>", svg)
    size = {k: float(v) * (25.4 / 72 if u == "pt" else 1)
            for k, v, u in re.findall(r'\b(width|height)="([\d.]+)(pt|mm)"', head.group() if head else "")}
    if not any(abs(size.get("width", 0) - w) < 0.3 for w in WIDTH_MM.values()):
        out.append(f"width {size.get('width', 0):.1f} mm, not {' or '.join(map(str, WIDTH_MM.values()))}")
    if size.get("height", 0) > TOKENS["page"]["max_height_mm"]:
        out.append(f"height {size['height']:.1f} mm")
    sizes = {float(v) for v in re.findall(r'font(?:-size)?[:=]\s*"?[^;"]*?([\d.]+)p[xt]', svg)}
    text = [*TEXT.values(), *(TOKENS["schematic"]["text_pt"].values() if schematic else ())]
    sizes_ok = [*text, *(v * TOKENS["exponent"]["scale"] for v in text)]
    if odd := sorted(v for v in sizes if not any(abs(v - w) < 0.01 for w in sizes_ok)):
        out.append(f"text sizes {odd}")
    thin = {float(v) for v in re.findall(r'stroke-width[:=]\s*"?([\d.]+)', svg)}
    if thin := sorted(v for v in thin if 0 < v < LINE["thin"]):
        out.append(f"lines under {LINE['thin']} pt: {thin}")
    if re.search(r"font(?:-family)?:(?:[^;\"]*?px)?\s*'?DejaVu", svg):  # first in the list, not the last resort
        out.append("fallback font")
    if odd := sorted({c.lower() for c in re.findall(r"#[0-9a-fA-F]{6}\b", svg)} - allowed_colors(schematic)):
        out.append(f"colors that are no token: {', '.join(odd)}")
    if re.search(r'(?:fill|stroke)[:=]\s*"?(?:rgb|hsl|(?!none|url|inherit|currentColor)[a-z]{3,})', svg):
        out.append("a color that is not written as a token's #rrggbb")
    return out


def check_axes(fig) -> list[str]:
    """What an SVG no longer shows: two color families in one panel, and models or conditions out of order."""
    from matplotlib.colors import to_hex, to_rgba_array

    out = []
    families = {"models": MODELS, "conditions": CONDITIONS, "outcomes": OUTCOMES}
    for k, ax in enumerate(fig.axes):
        used = set()
        for artist in (*ax.lines, *ax.patches, *ax.collections):
            for name in ("get_color", "get_facecolor", "get_edgecolor"):
                value = getattr(artist, name, lambda: None)()
                if value is not None:
                    used |= {to_hex(c) for c in to_rgba_array(value)}
        found = [f for f, tokens in families.items() if used & {t["color"] for t in tokens.values()}]
        if len(found) > 1:
            out.append(f"panel {k + 1} colors {' and '.join(found)}")
        for axis in (ax.xaxis, ax.yaxis):
            names = [t.get_text() for t in axis.get_ticklabels()]
            for f in ("models", "conditions"):
                order = [t["label"] for t in families[f].values()]
                places = [order.index(n) for n in names if n in order]
                n = len(set(places)) or 1  # one block per condition is allowed
                blocks = [places[at:at + n] for at in range(0, len(places), n)]
                if any(b not in (sorted(b), sorted(b, reverse=True)) for b in blocks):
                    out.append(f"panel {k + 1}: {f} out of order")
    return out


WORDS = 12  # a text in the figure longer than this, or with two sentences, does not belong in the figure


def check_text(fig, limit: int = WORDS) -> list[str]:
    """Sentences in the figure: a text of more than `limit` words, or one with two sentences."""
    import re

    from matplotlib.text import Text

    out = []
    for t in fig.findobj(Text):
        words = re.sub(r"\$[^$]*\$", "x", t.get_text()).split()
        if len(words) > limit or re.search(r"[a-z)]\.\s+[A-Z]", " ".join(words)):
            out.append(f"sentence in the figure: {' '.join(words)[:60]!r}")
    return out


def number_clips(svg: str) -> str:
    """Clip paths named clip1, clip2, ... in order of appearance.

    Matplotlib names them by a hash of unrounded coordinates. Their last digit depends on what the process drew
    before, so the same picture got other names."""
    import re

    names: dict[str, str] = {}
    return re.sub(r"\bp[0-9a-f]{10}\b(?=[\")])", lambda m: names.setdefault(m[0], f"clip{len(names) + 1}"), svg)


def save(fig, stem: pathlib.Path, card: Card, schematic: bool = False) -> list[str]:
    """Write pdf, svg, png and the card (json); the file names. Raises when a rule is broken.

    Args:
        fig: the figure.
        stem (pathlib.Path): path of the files without a suffix.
        card (Card): why the figure exists.
        schematic (bool): a drawing without data, which may also use the "schematic" part of `tokens.json`.

    Returns:
        list[str]: names of the files written.

    Raises:
        ValueError: the figure or its card breaks a rule; no file is left.
    """
    _save(fig, str(stem), raster=False)
    svg = stem.with_suffix(".svg")
    svg.write_text(number_clips(svg.read_text(encoding="utf-8")), encoding="utf-8")
    limit = TOKENS["schematic"]["words"] if schematic else WORDS
    if problems := (card.problems() + check_axes(fig) + check_text(fig, limit)
                    + check(svg.read_text(encoding="utf-8"), schematic)):
        for suffix in (".svg", ".pdf"):
            stem.with_suffix(suffix).unlink()
        raise ValueError(f"{stem.name}: " + "; ".join(problems))
    fig.savefig(stem.with_suffix(".png"), dpi=600, metadata={"Software": None})
    body = json.dumps(dataclasses.asdict(card), indent=2, ensure_ascii=False) + "\n"
    stem.with_suffix(".card.json").write_text(body, encoding="utf-8")
    return [f"{stem.name}.{e}" for e in ("pdf", "svg", "png", "card.json")]


def main(paths: list[str]) -> int:
    bad = 0
    for p in paths:
        problems = check(pathlib.Path(p).read_text(encoding="utf-8"))
        bad += bool(problems)
        print(f"{p}: {'; '.join(problems) or 'ok'}")
    return int(bad > 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
