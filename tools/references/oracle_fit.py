"""Reference fits of task set v3 with the determinant oracle of TanabeSugano v2.1.0 (and nothing of the package).

The oracle (`src/tanabesugano/test/_determinant_oracle.py` of a TanabeSugano checkout) builds the full d^n Hamiltonian
in all C(10, n) Slater determinants and labels its levels by the octahedral group alone. It is loaded here by file path:
the checkout must be clean and at tag v2.1.0, and the sha256 of the file goes into every record. Nothing of the
installed `tanabesugano` package is imported here (derive_v3.py compares the package with the oracle, never the other
way round).

Conventions. Energies are relative to the lowest level. A tetrahedral d^n ion is the octahedral form with the field
reversed: it is evaluated as d^n with Dq -> -Dq, Dq given as the tetrahedral magnitude. A band is tied to levels by a
rule that says only what the task's prompt states:
  ("level", key, index)  an assigned band: level `index` (0-based, ascending) of block `key` ("4_T_1"),
  ("allowed",)           an unassigned spin-allowed band (multiplicity of the ground level),
  ("forbidden",)         an unassigned spin-forbidden band,
  ("any",)               an unassigned band, spin-allowed or spin-forbidden,
  ("lowest_forbidden",)  an unassigned band that the prompt calls the lowest spin-forbidden band(s): the n bands with
                         this rule go to the n lowest spin-forbidden levels,
  ("lowest_allowed",)    an unassigned spin-allowed band where the prompt states the spin state: the n bands with this
                         rule go to the n lowest spin-allowed levels (the assignment convention of a stated spin state).
Spin-forbidden means |delta(2S+1)| = 2 (delta S = +-1, MAX_DELTA_MULT); a doubly spin-forbidden level is never
matched to a band. Unassigned bands are matched to distinct levels by the optimal (Hungarian) assignment of squared
differences; the estimator is the unweighted least squares over all listed bands. A stated spin state ("high"/"low")
restricts the ground level; no stated spin state leaves both sides open.

Every threshold of the derivation is a constant below; none is set per task.
"""
from __future__ import annotations

import functools
import hashlib
import importlib.util
import itertools
import math
import os
import pathlib
import subprocess
import sys
from dataclasses import dataclass, field, replace

import numpy as np
from scipy import ndimage
from scipy.optimize import least_squares, linear_sum_assignment

ORACLE_ENV = "TSBENCH_ORACLE_CHECKOUT"
ORACLE_REL = "src/tanabesugano/test/_determinant_oracle.py"
ORACLE_TAG = "v2.1.0"

# ---------------------------------------------------------------- thresholds (fixed before any slot is derived)
MAX_DELTA_MULT = 2           # a band may belong to a level with |delta(2S+1)| <= 2 from the ground (delta S = 0, +-1)
GRID = 61                    # nodes per axis of the global search (Dq, B)
GRID_C = 17                  # nodes on the C/B axis when C is free
# The admissible region of a 3d ion, for the grid and the least-squares polish alike (a minimum outside it is no
# answer): Dq (tetrahedral: the magnitude), B and C/B.
DQ_BOX = (250.0, 4000.0)     # cm-1
B_BOX = (350.0, 1300.0)      # cm-1
CB_BOX = (3.0, 6.0)          # C/B
REGION_TEXT = ("fixed a priori for every 3d ion before any slot was derived, and the same for every slot; the search "
               "and the least-squares polish stay inside it, and a minimum outside it is no answer. A modelling "
               "assumption of the reference: a fit that the bands allow only outside it does not count.")


def admissible_region() -> dict:
    """The admissible region as every reference and task record states it."""
    return {"Dq_cm1": list(DQ_BOX), "B_cm1": list(B_BOX), "C_over_B": list(CB_BOX),
            "Dq_tetrahedral": "the magnitude of Dq", "assumption": REGION_TEXT}
MAX_SEEDS = 80               # grid local minima (one per plateau, best first) polished by least squares
PLATEAU_ABS = 1e-9           # cm-1: neighbours within this RMSE count as equal (a plateau, not a slope)
DISTINCT_REL = 0.005         # two minima closer than 0.5 % in every parameter are one minimum
RANK_RTOL = 1e-6             # singular values below RANK_RTOL * the largest count as zero (Jacobian rank)
NULL_COMPONENT = 0.1         # a parameter takes part in a null direction when its component exceeds this
MC_DRAWS = 400               # Monte Carlo draws for a reference interval from stated band uncertainties
INTERVAL_COVERAGE = 0.95     # central coverage of such an interval
PARAMS = ("Dq", "B", "C")


# ---------------------------------------------------------------- the oracle
@dataclass(frozen=True)
class Oracle:
    module: object
    path: pathlib.Path
    sha256: str
    checkout_commit: str


def oracle_checkout(env=None) -> pathlib.Path:
    """$TSBENCH_ORACLE_CHECKOUT, else a TanabeSugano checkout next to this repository."""
    env = os.environ if env is None else env
    if env.get(ORACLE_ENV):
        return pathlib.Path(env[ORACLE_ENV])
    return pathlib.Path(__file__).resolve().parents[2].parent / "TanabeSugano"


@functools.cache
def load_oracle(checkout: str | None = None) -> Oracle:
    """The oracle module of a clean TanabeSugano checkout at ORACLE_TAG, loaded by file path. Raises RuntimeError."""
    root = pathlib.Path(checkout) if checkout else oracle_checkout()
    path = root / ORACLE_REL
    if not path.is_file():
        raise RuntimeError(f"no oracle at {path}; set {ORACLE_ENV} to a TanabeSugano checkout")

    def git(*a: str) -> str:
        return subprocess.run(["git", "-C", str(root), *a], capture_output=True, text=True, encoding="utf-8",
                              check=True).stdout.strip()

    tag = git("describe", "--tags", "--exact-match")
    if tag != ORACLE_TAG:
        raise RuntimeError(f"the oracle checkout is at {tag!r}, not {ORACLE_TAG}")
    if git("status", "--porcelain", "--", ORACLE_REL):
        raise RuntimeError("the oracle file has local changes")
    spec = importlib.util.spec_from_file_location("tsbench_reference_oracle", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module  # its dataclasses look the module up by name
    spec.loader.exec_module(module)
    return Oracle(module, path, hashlib.sha256(path.read_bytes()).hexdigest(), git("rev-parse", "HEAD"))


def levels(n: int, dq: float, b: float, c: float) -> dict[str, np.ndarray]:
    """{key: ascending energies above the lowest level} at one point; `dq` signed (negative = tetrahedral)."""
    blocks = load_oracle().module.blocks(n)  # type: ignore[attr-defined]
    raw = {blk.key: np.sort(blk.levels(dq, b, c)) for blk in blocks}
    ground = min(float(v.min()) for v in raw.values())
    return {k: v - ground for k, v in raw.items()}


def ground_key(table: dict[str, np.ndarray]) -> str:
    return min(table, key=lambda k: float(table[k].min()))


def multiplicity(key: str) -> int:
    return int(key.split("_", 1)[0])


def spin_side(table: dict[str, np.ndarray]) -> str:
    """"high" when the ground level has the largest multiplicity of the configuration, else "low"."""
    top = max(multiplicity(k) for k in table)
    return "high" if multiplicity(ground_key(table)) == top else "low"


# ---------------------------------------------------------------- assignment
Rule = tuple
BIG = 1e18


def _fits(rule: Rule, dm: int) -> bool:
    kind = rule[0]
    return ((kind == "allowed" and dm == 0) or (kind == "forbidden" and dm == MAX_DELTA_MULT)
            or (kind == "any" and dm <= MAX_DELTA_MULT))


def assign(table: dict[str, np.ndarray], bands: np.ndarray, rules: list[Rule],
           spin: str | None) -> tuple[np.ndarray, list[tuple[str, int]]] | None:
    """(computed energy per band, (key, index) per band), or None when the point is on the wrong side of a stated
    spin state or a rule has no admissible level."""
    if spin is not None and spin_side(table) != spin:
        return None
    g = ground_key(table)
    gm = multiplicity(g)
    calc = np.full(len(bands), np.nan)
    ids: list[tuple[str, int] | None] = [None] * len(bands)
    used: set[tuple[str, int]] = set()
    for i, rule in enumerate(rules):
        if rule[0] == "level":
            key, idx = rule[1], rule[2]
            if key not in table or idx >= len(table[key]) or abs(multiplicity(key) - gm) > MAX_DELTA_MULT:
                return None
            calc[i], ids[i] = table[key][idx], (key, idx)
            used.add((key, idx))
    free_idx = [i for i, r in enumerate(rules)
                if r[0] in ("allowed", "forbidden", "any", "lowest_allowed", "lowest_forbidden")]
    if free_idx:
        cands3 = [(float(e), (k, j), abs(multiplicity(k) - gm)) for k, v in table.items() for j, e in enumerate(v)
                  if (k, j) != (g, 0) and (k, j) not in used]
        if len(cands3) < len(free_idx):
            return None
        lowest = {}  # rule -> the n lowest levels of its multiplicity, n = the number of bands with that rule
        for kind, want in (("lowest_allowed", 0), ("lowest_forbidden", MAX_DELTA_MULT)):
            n_lowest = sum(rules[i][0] == kind for i in free_idx)
            lowest[kind] = set(sorted((c for c, (_, _, dm) in enumerate(cands3) if dm == want),
                                      key=lambda c: cands3[c][0])[:n_lowest])
            if len(lowest[kind]) < n_lowest:
                return None
        cost = np.full((len(free_idx), len(cands3)), BIG)
        for r, i in enumerate(free_idx):
            for cidx, (e, _, dm) in enumerate(cands3):
                if (cidx in lowest[rules[i][0]]) if rules[i][0] in lowest else _fits(rules[i], dm):
                    cost[r, cidx] = (bands[i] - e) ** 2
        rows, cols = linear_sum_assignment(cost)
        if any(cost[r, cidx] >= BIG for r, cidx in zip(rows, cols, strict=True)):
            return None
        for r, cidx in zip(rows, cols, strict=True):
            calc[free_idx[r]], ids[free_idx[r]] = cands3[cidx][0], cands3[cidx][1]
    return calc, [i for i in ids if i is not None]


# ---------------------------------------------------------------- the model of one task
@dataclass(frozen=True)
class Model:
    """What is fitted: d count, geometry, bands with their rules, which of Dq, B, C are free, the fixed values, the
    stated spin state."""
    n: int
    geometry: str                 # "Oh" | "Td" (Td: dq = -Dq)
    bands: tuple[float, ...]
    rules: tuple[Rule, ...]
    free: tuple[str, ...]         # subset of ("Dq", "B", "C"), in this order
    fixed: dict = field(default_factory=dict)   # {"C": value} or {"C_over_B": ratio}
    spin: str | None = None

    def point(self, x) -> tuple[float, float, float]:
        vals = dict(zip(self.free, (float(v) for v in x), strict=True))
        dq = vals["Dq"] if "Dq" in vals else float(self.fixed["Dq"])
        b = vals["B"] if "B" in vals else float(self.fixed["B"])
        if "C" in vals:
            c = vals["C"]
        elif "C" in self.fixed:
            c = float(self.fixed["C"])
        else:
            c = float(self.fixed["C_over_B"]) * b
        return (-dq if self.geometry == "Td" else dq), b, c

    def computed(self, x) -> tuple[np.ndarray, list[tuple[str, int]]] | None:
        """Energies and levels of the bands at x under the rules (None: no admissible assignment there)."""
        table = levels(self.n, *self.point(x))
        return assign(table, np.asarray(self.bands, float), list(self.rules), self.spin)

    def energies(self, x, ids) -> np.ndarray:
        """Energies at x of the levels `ids` (an assignment held fixed)."""
        table = levels(self.n, *self.point(x))
        return np.array([table[k][j] for k, j in ids])

    def bounds(self) -> tuple[np.ndarray, np.ndarray]:
        """Bounds in the search coordinates (`to_search`): Dq, B and, for a free C, C/B."""
        box = {"Dq": DQ_BOX, "B": B_BOX, "C": CB_BOX}
        return np.array([box[p][0] for p in self.free]), np.array([box[p][1] for p in self.free])

    def _b(self, vals: dict) -> float:
        return vals["B"] if "B" in vals else float(self.fixed["B"])

    def to_search(self, x) -> np.ndarray:
        """(Dq, B, C) -> (Dq, B, C/B) for the free parameters: the admissible region is a box there."""
        vals = dict(zip(self.free, (float(v) for v in x), strict=True))
        if "C" in vals:
            vals["C"] = vals["C"] / self._b(vals)
        return np.array([vals[p] for p in self.free])

    def from_search(self, y) -> tuple[float, ...]:
        vals = dict(zip(self.free, (float(v) for v in y), strict=True))
        if "C" in vals:
            vals["C"] = vals["C"] * self._b(vals)
        return tuple(vals[p] for p in self.free)


def rmse(model: Model, x) -> float:
    got = model.computed(x)
    if got is None:
        return math.inf
    return float(np.sqrt(np.mean((got[0] - np.asarray(model.bands)) ** 2)))


@dataclass(frozen=True)
class Minimum:
    x: tuple[float, ...]
    rmse_cm1: float
    ids: tuple[tuple[str, int], ...]
    ground: str
    side: str

    def values(self, model: Model) -> dict[str, float]:
        return dict(zip(model.free, self.x, strict=True))

    def as_dict(self, model: Model) -> dict:
        return {**{p: round(v, 4) for p, v in self.values(model).items()}, "rmse_cm1": round(self.rmse_cm1, 4),
                "levels": [f"{k}#{j}" for k, j in self.ids], "ground": self.ground, "spin_side": self.side}


def _axes(model: Model) -> list[np.ndarray]:
    box = {"Dq": (DQ_BOX, GRID), "B": (B_BOX, GRID), "C": (CB_BOX, GRID_C)}
    return [np.linspace(*box[p][0], box[p][1]) for p in model.free]


def _node(model: Model, axes: list[np.ndarray], idx: tuple[int, ...]) -> tuple[float, ...]:
    vals = {p: float(axes[k][i]) for k, (p, i) in enumerate(zip(model.free, idx, strict=True))}
    if "C" in vals:  # the C axis is C/B
        vals["C"] = vals["C"] * vals.get("B", float(model.fixed.get("B", 1.0)))
    return tuple(vals[p] for p in model.free)


def grid_seeds(model: Model) -> tuple[list[tuple[float, ...]], int]:
    """The seeds of the search, best first, and the number of grid plateaus.

    Two kinds of seed. (1) The grid's local minima, one per plateau: a node no worse than any of its 3^k - 1
    neighbours; connected local-minimum nodes form one plateau, whose best node is kept (at most MAX_SEEDS). (2) Every
    assignment the grid visits: the nodes where the optimal assignment of the bands is the same form regions
    (connected through their 3^k - 1 neighbours), and the best node of every region is a seed. A minimum whose
    assignment the grid meets anywhere is therefore polished from inside its own assignment, also when a coarse grid
    shows no local minimum there (two levels that only C moves, for instance: a tie in RMSE that the grid's local
    minima alone missed). The seeds of (2) that are already seeds of (1) are not repeated."""
    axes = _axes(model)
    shape = tuple(len(a) for a in axes)
    vals = np.full(shape, np.inf)
    region = np.full(shape, -1, dtype=int)  # index of the node's assignment in `keys`, -1 without one
    keys: dict[tuple, int] = {}
    target = np.asarray(model.bands, float)
    for idx in np.ndindex(*shape):
        got = model.computed(_node(model, axes, idx))
        if got is None:
            continue
        vals[idx] = float(np.sqrt(np.mean((got[0] - target) ** 2)))
        region[idx] = keys.setdefault(tuple(got[1]), len(keys))
    padded = np.pad(vals, 1, constant_values=np.inf)
    is_min = np.isfinite(vals)
    for off in itertools.product((-1, 0, 1), repeat=len(shape)):
        if any(off):
            sl = tuple(slice(1 + o, 1 + o + n) for o, n in zip(off, shape, strict=True))
            is_min &= vals <= padded[sl] + PLATEAU_ABS
    structure = np.ones((3,) * len(shape))

    def best_of_regions(mask: np.ndarray) -> list[tuple[float, tuple[int, ...]]]:
        labels, count = ndimage.label(mask, structure=structure)
        out = []
        for lab in range(1, count + 1):
            members = [tuple(int(v) for v in m) for m in np.argwhere(labels == lab)]
            best = min(members, key=lambda ix: (vals[ix], ix))
            out.append((float(vals[best]), best))
        return out

    plateaus = sorted(best_of_regions(is_min))
    count = len(plateaus)
    chosen = [ix for _, ix in plateaus[:MAX_SEEDS]]
    seen = set(chosen)
    by_assignment = sorted(s for a in range(len(keys)) for s in best_of_regions(region == a))
    chosen += [ix for _, ix in by_assignment if ix not in seen]
    return [_node(model, axes, ix) for ix in chosen], count


def polish(model: Model, x0) -> Minimum | None:
    """Least squares from x0 with the assignment of x0, re-assigned until it no longer changes (at most 5 rounds)."""
    lo, hi = model.bounds()
    y = np.clip(model.to_search(x0), lo + 1e-9, hi - 1e-9)
    target = np.asarray(model.bands, float)
    for _ in range(5):
        x = model.from_search(y)
        got = model.computed(x)
        if got is None:
            return None
        ids = got[1]
        fit = least_squares(lambda v, ids=ids: model.energies(model.from_search(v), ids) - target, y,
                            bounds=(lo, hi), xtol=1e-12, ftol=1e-12, gtol=1e-12)
        y = np.clip(fit.x, lo + 1e-9, hi - 1e-9)
        x = model.from_search(y)
        again = model.computed(x)
        if again is None:
            return None
        if again[1] == ids:
            table = levels(model.n, *model.point(x))
            return Minimum(tuple(float(v) for v in x), rmse(model, x), tuple(ids), ground_key(table), spin_side(table))
    return None


def search(model: Model) -> tuple[list[Minimum], int]:
    """(every distinct minimum, ascending RMSE; number of grid plateaus): every seed of `grid_seeds` polished (the
    grid's local minima first, then the best node of every region of one assignment). Points within DISTINCT_REL in
    every parameter are one minimum, represented by its point of lowest RMSE."""
    seeds, count = grid_seeds(model)
    found: list[Minimum] = []
    for s in seeds:
        m = polish(model, s)
        if m is None:
            continue
        same = [k for k, f in enumerate(found)
                if all(abs(a - b) <= DISTINCT_REL * max(abs(b), 1.0) for a, b in zip(m.x, f.x, strict=True))]
        if not same:
            found.append(m)
        elif m.rmse_cm1 < found[same[0]].rmse_cm1:  # one minimum: keep its better point, whatever came first
            found[same[0]] = m
    found.sort(key=lambda m: (round(m.rmse_cm1, 6), m.x))
    return found, count


# ---------------------------------------------------------------- identifiability and tolerances
def jacobian(model: Model, m: Minimum, h_rel: float = 1e-5) -> np.ndarray:
    """d(computed band)/d(parameter) at the minimum, with its assignment, by central differences."""
    x = np.asarray(m.x, float)
    cols = []
    for k in range(len(x)):
        h = h_rel * max(abs(x[k]), 1.0)
        up, dn = x.copy(), x.copy()
        up[k] += h
        dn[k] -= h
        cols.append((model.energies(up, m.ids) - model.energies(dn, m.ids)) / (2 * h))
    return np.column_stack(cols)


@dataclass
class Identifiability:
    singular_values: list[float]
    rank: int
    null_params: list[str]            # parameters in a null direction of the Jacobian
    band_error_cm1: list[float]       # per band: its precision plus |oracle residual|
    propagated_abs: dict[str, float]  # worst-case parameter change from those band errors (inf: in a null direction)
    undetermined: dict[str, str]      # parameter -> "J-rank" | "M-minima"
    rival_minima: list[int]           # indices (into the minima) within band precision of the global one
    precision_diagnostic: list[str]   # determined, but propagated error above 100 % of the value (moves nothing)


def identifiability(model: Model, minima: list[Minimum], precision, tol_of) -> Identifiability:
    """Which free parameters the bands determine at the global minimum.

    J-rank: the parameter takes part in a null direction of the Jacobian. M-minima: another minimum within band
    precision of the global one (RMSE at most the global RMSE plus the RMS band precision) differs in it by more than
    its tolerance (`tol_of(param, value, propagated_abs)`, relative)."""
    g = minima[0]
    jac = jacobian(model, g)
    s, vt = np.linalg.svd(jac, full_matrices=True)[1:]
    smax = float(s.max()) if s.size else 0.0
    rank = int(np.sum(s > RANK_RTOL * smax)) if smax > 0 else 0
    null_params: list[str] = []
    for row in vt[rank:]:
        null_params += [p for p, comp in zip(model.free, row, strict=True)
                        if abs(comp) > NULL_COMPONENT and p not in null_params]
    residual = np.abs(model.energies(g.x, g.ids) - np.asarray(model.bands))
    precision = np.asarray(precision, float)
    err = precision + residual
    pinv = np.linalg.pinv(jac, rcond=RANK_RTOL)
    propagated = {p: (math.inf if p in null_params else float(np.abs(pinv[k]) @ err))
                  for k, p in enumerate(model.free)}
    undetermined = {p: "J-rank" for p in null_params}
    gvals = g.values(model)
    rms_precision = float(np.sqrt(np.mean(precision ** 2)))
    rivals = [i for i, o in enumerate(minima[1:], 1) if o.rmse_cm1 <= g.rmse_cm1 + rms_precision]
    for i in rivals:
        ovals = minima[i].values(model)
        for p in model.free:
            if p not in undetermined and abs(ovals[p] - gvals[p]) > tol_of(p, gvals[p], propagated[p]) * abs(gvals[p]):
                undetermined[p] = "M-minima"
    diag = [p for p in model.free if p not in undetermined and abs(gvals[p]) > 0
            and propagated[p] / abs(gvals[p]) > 1.0]
    return Identifiability([float(v) for v in s], rank, null_params, [float(e) for e in err], propagated,
                           undetermined, rivals, diag)


def refit(model: Model, g: Minimum, bands) -> np.ndarray:
    """The least-squares point for other bands with the assignment of `g` kept, started at `g`."""
    trial = replace(model, bands=tuple(float(b) for b in bands))
    lo, hi = model.bounds()
    y0 = np.clip(model.to_search(g.x), lo + 1e-9, hi - 1e-9)
    fit = least_squares(lambda v: trial.energies(trial.from_search(v), g.ids) - np.asarray(trial.bands),
                        y0, bounds=(lo, hi), xtol=1e-12, ftol=1e-12, gtol=1e-12)
    return np.array(model.from_search(fit.x))


def interval_mc(model: Model, g: Minimum, sigma, rng: np.random.Generator) -> dict[str, dict]:
    """The central INTERVAL_COVERAGE interval of every free parameter when the bands move by N(0, sigma)."""
    base = np.asarray(model.bands, float)
    arr = np.array([refit(model, g, base + rng.normal(0.0, sigma)) for _ in range(MC_DRAWS)])
    lo_q, hi_q = (1 - INTERVAL_COVERAGE) / 2, 1 - (1 - INTERVAL_COVERAGE) / 2
    return {p: {"low": float(np.quantile(arr[:, k], lo_q)), "high": float(np.quantile(arr[:, k], hi_q))}
            for k, p in enumerate(model.free)}


def excited(n: int, geometry: str, dq: float, b: float, c: float) -> list[tuple[float, str, int, int]]:
    """(energy, key, index, |delta(2S+1)|) of every level but the ground, ascending: the forward model of a synthetic
    task."""
    table = levels(n, -dq if geometry == "Td" else dq, b, c)
    g = ground_key(table)
    gm = multiplicity(g)
    out = [(float(e), k, j, abs(multiplicity(k) - gm)) for k, v in table.items() for j, e in enumerate(v)
           if (k, j) != (g, 0)]
    return sorted(out)
