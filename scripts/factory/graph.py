"""The settings of a sweep as a graph: two are joined when they differ in one choice.

The grid is a box with one side per axis, so the graph is never written out: a neighbour is one step along a side, and
everything below is array arithmetic over all settings at once.

    region    a setting's gap averaged with its neighbours', on the first months only. A spike among poor neighbours is worth little.
    parent    the neighbour with the highest region, if higher than its own: change one choice, the one that helps most.
    root      where following parents ends. All settings that end at one root are a family.
    steps     the number of choices a setting differs in from the strategy marked "start".
    alike     the correlation of its monthly gaps to the index with those of that strategy.

Families are found on the first months alone. The later months and the older years only colour them, so the picture shows whether
climbing towards better settings led anywhere that lasted.
"""
from __future__ import annotations

import hashlib

import numpy as np

from .spec import Spec, text
from .sweep import FOLDER, OLD, SEEN, _gaps


def key(setting: dict) -> str:
    """One name for one setting, whoever asks."""
    return hashlib.sha256(text(setting).encode()).hexdigest()[:12]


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


def draw(spec: Spec, marks: dict[str, dict], leaves: int = 60, seed: int = 7) -> dict:
    """What the site shows: the largest families, evenly drawn settings with their whole way up, and the marked ones."""
    universe = spec.doc["universe"]
    new, old = (dict(np.load(FOLDER / f"{spec.key}-{u}.npz")) for u in (universe, OLD[universe]))
    settings = new["settings"].astype(np.int64)
    shape = tuple(len(v) for v in spec.axes.values())
    places = np.ravel_multi_index(settings.T, shape)
    gaps = _gaps(new)
    cut = int(gaps.shape[1] * SEEN)
    score = {"seen": 1200 * gaps[:, :cut].mean(axis=1), "later": 1200 * gaps[:, cut:].mean(axis=1), "old": 1200 * _gaps(old).mean(axis=1)}
    tree = climb(spec, score["seen"], places)
    size = below(tree["parent"], tree["depth"])
    roots, members = np.unique(tree["root"], return_counts=True)
    order = np.argsort(-members)
    roots, members = roots[order], members[order]
    axes = list(spec.axes.items())
    families = []
    for root, count in zip(roots[:8], members[:8]):
        own = tree["root"] == root
        traits = [{"part": path, "value": value, "share": 100 * float((settings[own, a] == i).mean()), "lift": 100 * float((settings[own, a] == i).mean() - (settings[:, a] == i).mean())}
                  for a, (path, values) in enumerate(axes) for i, value in enumerate(values)]
        families.append({"root": int(root), "size": int(count), "share": 100 * float(count / len(settings)), "traits": sorted((t for t in traits if t["lift"] > 0), key=lambda t: -t["lift"])[:5],
                         **{w: float(s[own].mean()) for w, s in score.items()}})
    back = {tuple(row): k for k, row in enumerate(map(tuple, settings))} if marks else {}
    marked = {}
    for name, setting in marks.items():
        at = tuple(next(i for i, v in enumerate(values) if (isinstance(v, bool), v) == (isinstance(setting[path], bool), setting[path])) for path, values in axes)
        marked[back[at]] = name
    rng = np.random.default_rng(seed)
    shown: set[int] = set(int(r) for r in roots[:8])
    for start in [*marked, *rng.choice(len(settings), leaves, replace=False)]:
        while start not in shown:
            shown.add(int(start))
            start = int(tree["parent"][start])
    rows = sorted(shown, key=lambda k: (int(tree["depth"][k]), k))
    number = {k: n for n, k in enumerate(rows)}
    family = {int(r): n for n, r in enumerate(roots[:8])}
    start = next(k for k, name in marked.items() if name == "start")
    alike = np.corrcoef(gaps[[start, *rows]])[0, 1:]
    nodes = [{"id": key(spec.say(tuple(int(i) for i in settings[k]))), "at": [int(i) for i in settings[k]], "parent": number[int(tree["parent"][k])] if tree["parent"][k] != k else None,
              "family": family.get(int(tree["root"][k])), "depth": int(tree["depth"][k]), "size": int(size[k]), "region": float(tree["region"][k]), "mark": marked.get(k),
              "steps": int((settings[k] != settings[start]).sum()), "alike": float(alike[n]), **{w: float(s[k]) for w, s in score.items()}} for n, k in enumerate(rows)]
    deciles = np.minimum(np.argsort(np.argsort(tree["region"])) * 10 // len(settings), 9)
    return {"settings": len(settings), "links": int(sum(np.isfinite(_moved(_full(places, shape), *s))[tuple(settings.T)].sum() for s in _steps(spec)) // 2), "families_total": int(len(roots)), "average": {w: float(s.mean()) for w, s in score.items()}, "axes": [{"part": p, "values": v} for p, v in axes],
            "families": families, "nodes": nodes,
            # Does a better neighbourhood on the first months mean anything afterwards? Ten equal groups by region, lowest first.
            "deciles": [{w: float(s[deciles == d].mean()) for w, s in score.items()} for d in range(10)]}


def _full(places: np.ndarray, shape: tuple[int, ...]) -> np.ndarray:
    box = np.full(int(np.prod(shape)), np.nan, np.float32)
    box[places] = 0
    return box.reshape(shape)


def near(at: list[list[int]], known: set[tuple[int, int]], most: int = 2, each: int = 2) -> list[tuple[int, int, int]]:
    """The closest other drawn settings of each one, `each` at most, that differ in no more than `most` choices: (a, b, steps)."""
    places = np.array(at)
    steps = (places[:, None] != places[None]).sum(axis=2)
    np.fill_diagonal(steps, 99)
    out = {}
    for a in range(len(places)):
        for b in np.argsort(steps[a], kind="stable")[: each + 2]:
            pair = (min(a, int(b)), max(a, int(b)))
            if steps[a, b] <= most and pair not in known and pair[::-1] not in known and sum(a in p for p in out) < each:
                out[pair] = int(steps[a, b])
    return [(a, b, s) for (a, b), s in out.items()]


def layout(n: int, links: list[tuple[int, int]], sizes: np.ndarray, lengths: np.ndarray, turns: int = 600, seed: int = 7) -> np.ndarray:
    """Places for a drawing, 0 to 1000 each way: joined points pull together, all points push apart. The same input gives the same picture."""
    rng = np.random.default_rng(seed)
    at = rng.normal(0, 200, (n, 2))
    a, b = np.array(links).T
    pull = 1 / np.minimum(np.bincount(np.r_[a, b], minlength=n)[a], np.bincount(np.r_[a, b], minlength=n)[b])
    for turn in range(turns):
        heat = 1 - turn / turns
        apart = at[:, None] - at[None]
        square = (apart ** 2).sum(axis=2) + 25
        move = (apart * (900 * sizes[None, :, None] / square[..., None])).sum(axis=1) - 0.012 * at
        spring = at[b] - at[a]
        length = np.linalg.norm(spring, axis=1, keepdims=True) + 1e-9
        force = spring * (0.5 * pull[:, None] * (length - lengths[:, None]) / length)
        np.add.at(move, a, force)
        np.add.at(move, b, -force)
        step = np.linalg.norm(move, axis=1, keepdims=True) + 1e-9
        at = at + move * np.minimum(1, 40 * heat / step)
    low, high = at.min(axis=0), at.max(axis=0)
    return (at - (low + high) / 2) * (960 / (high - low).max()) + 500


def join(drawn: dict, line: list[dict], trials: dict[str, dict], rounds: list[dict]) -> dict:
    """The grown strategy added to the drawing: each version hangs from the one before it, each failed trial from the version it was tried on."""
    nodes = drawn["nodes"]
    start = next(k for k, v in enumerate(nodes) if v["mark"] == "start")
    place = {line[0]["id"]: start}
    nodes[start]["version"] = 0
    for k, version in enumerate(line[1:], 1):
        place[version["id"]] = len(nodes)
        nodes.append({"id": version["id"], "kind": "version", "parent": place[version["parent"]], "version": k, "path": version["path"], "value": version["value"], "trial": trials[version["trial"]]})
    joined = {r["joined"] for r in rounds}
    for name in dict.fromkeys(t for r in rounds for t in r["tried"] if t not in joined):
        t = trials[name]
        nodes.append({"id": name, "kind": "trial", "parent": place[t["strategy"]], "path": t["path"], "value": t["values"][len(t["values"]) // 2], "trial": t})
    links = [(k, v["parent"]) for k, v in enumerate(nodes) if v.get("parent") is not None]
    drawn["near"] = near([v["at"] for v in nodes if "at" in v], set(links))
    lengths = [60 if nodes[a].get("kind") == "trial" else 26 for a, _ in links] + [26 * steps for _, _, steps in drawn["near"]]
    sizes = np.array([1.6 if v.get("mark") or v.get("kind") == "version" else 1.0 for v in nodes])
    for v, (x, y) in zip(nodes, layout(len(nodes), links + [(a, b) for a, b, _ in drawn["near"]], sizes, np.array(lengths, float))):
        v["x"], v["y"] = round(float(x), 1), round(float(y), 1)
    return drawn
