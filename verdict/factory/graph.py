"""The settings of a sweep as a graph: two are neighbours when they differ in one choice.

The grid is a box with one side per axis, so the graph is never written out: a neighbour is one step along a side, and
everything below is array arithmetic over all settings at once.

    region    a setting's gap averaged with its neighbours', on the first months only. A spike among poor neighbours is worth little.
    parent    the neighbour with the highest region, if higher than its own: change one choice, the one that helps most.
    root      where following parents ends.

The site shows the settings most others climb through. They are found on the first months alone, so the later months and the older
years show whether climbing towards better settings led anywhere that lasted.
"""
from __future__ import annotations

import numpy as np

from verdict.factory.spec import Spec
from verdict.factory.study import SEEN
from verdict.factory.sweep import OLD, kept, monthly_gaps


def _steps(spec: Spec) -> list[tuple[int, int, bool]]:
    """(axis, shift, wraps): numbers move one place, words and switches to any other value."""
    out = []
    for axis, values in enumerate(spec.axes.values()):
        n = len(values)
        ordered = n > 2 and all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in values)
        out += [(axis, 1, False), (axis, -1, False)] if ordered else [(axis, k, True) for k in range(1, n)]
    return out


def _moved(box: np.ndarray, axis: int, shift: int, wraps: bool) -> np.ndarray:
    """The value of the neighbour `shift` places up that axis; NaN past the end."""
    out = np.roll(box, -shift, axis)
    if not wraps:
        edge = [slice(None)] * box.ndim
        edge[axis] = slice(-shift, None) if shift > 0 else slice(None, -shift)
        out[tuple(edge)] = np.nan
    return out


def climb(spec: Spec, values: np.ndarray, places: np.ndarray) -> dict[str, np.ndarray]:
    """region, parent, root and depth of every setting. `places`: where each setting lies in the full box."""
    shape = tuple(len(v) for v in spec.axes.values())
    box = np.full(int(np.prod(shape)), np.nan, np.float32)
    box[places] = values
    box = box.reshape(shape)
    steps, total, count = _steps(spec), np.nan_to_num(box), np.isfinite(box).astype(np.float32)
    for step in steps:
        near = _moved(box, *step)
        total, count = total + np.nan_to_num(near), count + np.isfinite(near)
    region = np.where(np.isfinite(box), total / np.maximum(count, 1), np.nan).astype(np.float32)
    best, parent = region.copy(), np.arange(box.size, dtype=np.int64).reshape(shape)
    where = parent.astype(np.float64)
    for step in steps:
        near = np.nan_to_num(_moved(region, *step), nan=-np.inf)
        better = near > best
        best, parent = np.where(better, near, best), np.where(better, _moved(where, *step), parent)
    parent = np.nan_to_num(parent).astype(np.int64).ravel()
    root, depth = parent.copy(), (parent != np.arange(len(parent))).astype(np.int32)
    while not np.array_equal(root, root[root]):
        depth, root = depth + depth[root], root[root]
    back = np.full(box.size, -1, np.int64)
    back[places] = np.arange(len(places))
    return {"region": region.ravel()[places], "parent": back[parent[places]], "root": back[root[places]], "depth": depth[places]}


def below(parent: np.ndarray, depth: np.ndarray) -> np.ndarray:
    """How many settings climb through each one, itself included."""
    size = np.ones(len(parent), np.int64)
    for level in range(int(depth.max()), 0, -1):
        rows = np.flatnonzero(depth == level)
        np.add.at(size, parent[rows], size[rows])
    return size


def draw(spec: Spec, marks: dict[str, dict], hubs: int = 120) -> dict:
    """What the site shows: the settings most others climb through, and the marked ones, each with its way up.

    A parent always has more below it than its child, so the largest hubs have their way up among them already."""
    universe = spec.doc["universe"]
    new, old = (kept(spec, u) for u in (universe, OLD[universe]))
    settings = new["settings"].astype(np.int64)
    gaps = monthly_gaps(new)
    cut = int(gaps.shape[1] * SEEN)
    score = {"seen": 1200 * gaps[:, :cut].mean(axis=1), "later": 1200 * gaps[:, cut:].mean(axis=1), "old": 1200 * monthly_gaps(old).mean(axis=1)}
    axes = list(spec.axes.items())
    tree = climb(spec, score["seen"], np.ravel_multi_index(settings.T, tuple(len(values) for _, values in axes)))
    marked = {}
    for name, setting in marks.items():
        at = [next(i for i, v in enumerate(values) if (isinstance(v, bool), v) == (isinstance(setting[path], bool), setting[path])) for path, values in axes]
        marked[int(np.flatnonzero((settings == at).all(axis=1))[0])] = name
    shown: set[int] = set()
    for start in [*marked, *np.argsort(-below(tree["parent"], tree["depth"]), kind="stable")[:hubs]]:
        while start not in shown:
            shown.add(int(start))
            start = int(tree["parent"][start])
    # Does a better neighbourhood on the first months mean anything afterwards? Ten equal groups by region, lowest first.
    tenth = np.minimum(np.argsort(np.argsort(tree["region"])) * 10 // len(settings), 9)
    return {"settings": len(settings), "average": {w: float(s.mean()) for w, s in score.items()}, "axes": [{"part": p, "values": v} for p, v in axes],
            "combos": [{"at": [int(i) for i in settings[k]], "mark": marked.get(k), **{w: float(s[k]) for w, s in score.items()}} for k in sorted(shown)],
            "deciles": [{w: float(s[tenth == d].mean()) for w, s in score.items()} for d in range(10)]}
