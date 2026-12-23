"""The strategy files' judgements and the grown strategy, for the lab page."""
from __future__ import annotations

import json
import re
import tomllib

from verdict import lake
from verdict.factory import spec
from verdict.site.catalog import FACTORY_PARTS, GOALS, SIGNAL_AXES, SIGNAL_TAGS
from verdict.site.page import SCHEMA_VERSION, num

FACTORY_LISTS = {"combo-reports": "REPORTS", "combo-kospi200": "KOSPI200", "combo-kosdaq150": "KOSDAQ150"}


def build_factory(found: dict) -> dict:
    """What each part was worth in the three combination spaces, and every strategy file's verdict."""
    rows = {r["key"]: r for r in found["strategies"]}
    effects: dict[tuple[str, str], dict] = {}
    for key, pool in FACTORY_LISTS.items():
        for path, (group, names) in FACTORY_PARTS.items():
            own = [p for p in rows[key]["parts"] if p["part"] == path]
            if not own:
                continue
            # A switch is measured against being off, a choice against the average of its choices.
            off = next((p for p in own if p["value"] is False), None) if path.startswith("filters.") else None
            for p in own:
                name = names.get(str(p["value"]))
                if name is None or p is off:
                    continue
                gap = {w: p[w] - (off[w] if off else sum(q[w] for q in own) / len(own)) for w in ("seen", "later")}
                effects.setdefault((group, name), {})[pool] = {w: num(v, 1) for w, v in gap.items()}
    strategies = [{
        "key": r["key"], "name": spec.load(r["key"]).doc["name"], "source": re.sub(r" ?\([\w/]+\.py\)", "", r["source"]), "idea": r["idea"], "universe": r["universe"], "start": r["start"], "cut": r["cut"], "tried": r["tried"], "made": r["made"],
        **{f"{w}_{k}": num(r["choice"][w][k], 1) for w in ("all", "later") for k in ("cagr", "index_cagr", "mdd", "gap", "timing", "list", "pick")},
        "gates": {k: None if g["value"] is None else g["passed"] for k, g in r["gates"].items()},
    } for r in found["strategies"] if (spec.FOLDER / f"{r['key']}.toml").exists()]
    strategies.sort(key=lambda s: (s["made"] is not None, -sum(v is True for v in s["gates"].values()), -s["later_gap"]))
    return {"schema_version": SCHEMA_VERSION, "as_of": max(r["end"] for r in found["strategies"]), "tried": found["tried"], "space": sum(rows[k]["space"] for k in FACTORY_LISTS),
            "effects": [{"group": group, "name": name, "lists": lists} for (group, name), lists in effects.items()], "strategies": strategies}


def build_growth(graph: dict, growth: dict, signals: dict, patterns: dict, trials: list[dict]) -> dict:
    """The report strategy's family tree: every way its signals combine, what was tried on it, and how each broad group behaved."""
    windows = ("seen", "later", "old")
    ideas = tomllib.loads((lake.ROOT / "strategies" / "growth" / f"{growth['key']}.toml").read_text(encoding="utf-8"))["idea"]
    names = {(i["path"], json.dumps(i["values"])): i["label"] for i in ideas}

    def called(path: str, values: list) -> str:
        if (path, json.dumps(values)) in names:
            return names[path, json.dumps(values)]
        axis, words = SIGNAL_AXES[path]
        return f"{axis}: {words.get(str(values[0]), values[0])}"

    def tag(t: dict) -> str:
        path, value = t["part"], str(t["value"])
        axis, words = SIGNAL_AXES[path]
        return SIGNAL_TAGS[path][value] if path in SIGNAL_TAGS else f"{axis} {words[value]}" if path in ("bio", "tech", "industry", "consumer") else words[value]
    nodes = []
    for n in graph["nodes"]:
        own = {"x": n["x"], "y": n["y"], "r": n["r"], "parent": n["parent"], "kind": n.get("kind") or n["mark"] or "setting"}
        if "trial" in n:
            own |= {"name": called(n["trial"]["path"], n["trial"]["values"]), **{w: num(n["trial"][w], 1) for w in windows}, "t": num(n["trial"]["t"], 1)}
        else:
            own |= {"at": n["at"], "size": n["size"], "steps": n["steps"], "alike": num(n["alike"], 2), **{w: num(n[w], 1) for w in windows}}
        nodes.append(own)

    def row(name: str, stand: dict, key: str) -> dict:
        return {"key": key, "name": name, **{w: {k: num(stand[w][k], 1) for k in ("cagr", "index_cagr", "mdd", "index_mdd", "gap", "timing", "list", "pick")} for w in ("all", *windows)}}
    grown = growth["line"][-1]
    latest = trials[-1].get("engine", 1), trials[-1].get("panel")
    trials = [t for t in trials if (t.get("engine", 1), t.get("panel")) == latest]  # what older engines or data said stays on record only
    return {
        "schema_version": SCHEMA_VERSION, "as_of": growth["data"], "since": grown["since"], "settings": graph["settings"], "links": graph["links"], "families_total": graph["families_total"],
        "runs": signals["tests"] + sum(t["settings"] for t in trials), "periods": signals["periods"], "average": {w: num(graph["average"][w], 1) for w in windows}, "agree": {k: num(v, 2) for k, v in signals["agree"].items()},
        "axes": [{"name": SIGNAL_AXES[a["part"]][0], "values": [SIGNAL_AXES[a["part"]][1][str(v)] for v in a["values"]]} for a in graph["axes"]], "nodes": nodes, "bridges": graph["bridges"],
        "families": [{"root": next(k for k, n in enumerate(graph["nodes"]) if n["parent"] is None and n["family"] == place), "share": num(f["share"], 0), "tags": [tag(t) for t in f["traits"][:3]]} for place, f in enumerate(graph["families"])],
        "covered": num(graph["covered"], 0),
        "deciles": [{w: num(d[w], 1) for w in windows} for d in graph["deciles"]],
        "goals": [{"name": GOALS[g["metric"], g["window"]], "need": g["value"], "now": None if g["now"] is None else num(g["now"], 1), "reached": g["reached"]} for g in growth["goals"]],
        "tried": len(trials), "kept": len(growth["line"]) - 1,
        "effects": [{"axis": SIGNAL_AXES[p["part"]][0], "value": SIGNAL_AXES[p["part"]][1][str(p["value"])], "chosen": p["chosen"], **{w: num(p[w], 1) for w in windows}} for p in signals["parts"]],
        "bundles": [{"signals": b["signals"], **{w: num(b[w], 1) for w in windows}} for b in signals["good"]],
        "top": {w: num(signals["top"][w], 1) for w in windows},
        "strategies": [row("리포트 신호 묶음", grown["standing"], growth["key"]), *(row(spec.load(p["key"]).doc["name"], p["standing"], p["key"]) for p in growth["peers"] if (spec.FOLDER / f"{p['key']}.toml").exists())],
        "groups": [{"key": g, "name": "전체" if g == "all" else patterns["names"][g], **{era: {k: num(patterns["eras"][era]["groups"][g][k], 0) for k in ("reports", "hit", "peak", "after", "hold", "target", "trend")} for era in ("old", "new")}} for g in ("all", *patterns["names"])],
    }
