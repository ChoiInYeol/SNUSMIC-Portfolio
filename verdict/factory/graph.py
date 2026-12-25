"""The settings of a sweep as a graph: two are neighbours when they differ in one choice.

The grid is a box with one side per axis, so the graph is never written out: a neighbour is one step along a side, and
everything below is array arithmetic over all settings at once.

    region    a setting's gap averaged with its neighbours'. A spike among poor neighbours is worth little.
    parent    the neighbour with the highest region, if higher than its own: change one choice, the one that helps most.
    root      where following parents ends.

The site shows the settings most others climb through, by the gap over all years. That is a picture of the past and no way to choose:
what choosing by the past brings is in factory/windows.py.
"""
from __future__ import annotations

import numpy as np

from verdict.factory.spec import Spec, get

DOTS = 140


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


def draw(spec: Spec, places: np.ndarray, gap: np.ndarray, marked: list[int], dots: int = DOTS) -> list[int]:
    """The settings on the map: the marked ones and those most others climb through, each with its way up, about `dots` in all.

    A parent always has more below it than its child, so a hub's way up is among the hubs before it."""
    tree = climb(spec, gap, places)
    shown: set[int] = set()

    def show(row: int) -> None:
        while row not in shown:
            shown.add(int(row))
            row = tree["parent"][row]
    for row in marked:
        show(row)
    for row in np.argsort(-below(tree["parent"], tree["depth"]), kind="stable"):
        if len(shown) >= dots:
            break
        show(row)
    return sorted(shown)


def nearest(spec: Spec, other: Spec) -> tuple[int, ...]:
    """The setting closest to another file: on each condition what that file says, else the closest number, else what this file says."""
    def place(path: str, values: list, own: int) -> int:
        here, there = (get(file.doc, path) for file in (spec, other))
        there = False if there is None and "." in path else there
        if there == here:
            return own
        if isinstance(there, (int, float)) and not isinstance(there, bool):
            return min(range(len(values)), key=lambda i: abs(values[i] - there))
        return next((i for i, value in enumerate(values) if type(value) is type(there) and value == there), own)
    return tuple(place(path, values, own) for (path, values), own in zip(spec.axes.items(), spec.base()))
