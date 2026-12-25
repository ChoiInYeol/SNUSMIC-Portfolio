"""The two factory pages: what choosing by past results has brought (factory_page), and what each combination of conditions did
(growth_page), both from the sliding windows of verdict/factory/windows.py."""
from __future__ import annotations

from verdict.factory import spec
from verdict.site.catalog import CONDITIONS, FOLLOWED, MARKET_STATES, POOLS, WAYS


def _one(value: float | None) -> float | None:
    return None if value is None else round(value, 1) + 0.0  # no minus zero


def _told(own: dict) -> dict:
    """The difference to what it is compared with, in %p: of the yearly growth, of the return in each year and of the pace in each state of
    the market."""
    return {"gap": _one(own["gap"]), "years": [_one(v) for v in own["years"]], "states": [_one(v) for v in own["states"]]}


def _lead(own: dict) -> float:
    """The difference of two growth rates as they are printed, so that a reader who subtracts them finds the same."""
    return _one(_one(own["cagr"]) - _one(own["cagr"] - own["gap"]))


def _frame(found: dict, which: str) -> dict:
    """What both pages begin with: the day, the shares chosen from, the years and the states of the market, with what the KOSPI itself did in them."""
    own = found["index"][which]
    return {"as_of": found["as_of"], "pool": POOLS[spec.load(found["sweep"]).doc["universe"]], "years": found[which], "index_years": [_one(v) for v in own["years"]],
            "states": [{"key": key, "name": MARKET_STATES[key][0], "note": MARKET_STATES[key][1], "months": n, "index": _one(pace)} for (key, n), pace in zip(found["months"][which].items(), own["states"])]}


def _called(part: str, value) -> str:
    return CONDITIONS[part][1][str(value)]


def _combination(axes: list[dict], at: list[int]) -> str:
    """A combination by what it consists of: its signals, how many shares and how often they change; which shares and when, if not all and always."""
    value = {a["part"]: a["values"][i] for a, i in zip(axes, at)}
    signals = " + ".join(CONDITIONS[a["part"]][0] for a in axes if a["signal"] and value[a["part"]])
    limits = [_called(a["part"], a["values"][i]) for a, i in zip(axes, at) if a["part"] in ("filters.pool", "filters.home_up") and i > 0]
    return ", ".join([signals, _called("portfolio.hold", value["portfolio.hold"]), f"{_called('rebalance', value['rebalance'])} 교체", *limits])


def factory_page(found: dict) -> dict:
    """If one had chosen by past results each year, what would have come of it?"""
    axes, ways = found["axes"], WAYS | {"rule": (spec.load(found["rule"]).doc["name"], FOLLOWED)}
    strategies = []
    for own in found["strategies"]:
        doc, years = spec.load(own["key"]).doc, {year: gap for year, gap in zip(found["tested"], own["years"]) if gap is not None}
        worst = min(years, key=years.get)
        strategies.append({"key": own["key"], "name": doc["name"], "source": doc["source"], "idea": doc["idea"], "pool": POOLS[doc["universe"]], "made": doc.get("made"), "of": len(years),
                           "worst": {"year": worst, "gap": _one(years[worst])}, "sure": own["sure"], "cagr": _one(own["cagr"]), "ahead": own["ahead"], **_told(own), "gap": _lead(own)})
    return {
        **_frame(found, "tested"), "tried": found["tried"], "learn_years": found["learn_years"],
        "methods": [{"key": m["key"], "name": ways[m["key"]][0], "note": ways[m["key"]][1], "cagr": _one(m["cagr"]), "mdd": _one(m["mdd"]), "ahead": m["ahead"], "sure": m["sure"], **_told(m), "gap": _lead(m)} for m in found["methods"]],
        "choice": {"gap": _lead(found["choice"])},
        "until": {"year": found["until"]["year"], "gap": _lead(found["until"]), "files": found["until"]["files"]},
        "curves": {"dates": found["curves"]["dates"], "lines": [{"key": key, "name": ways[key][0], "values": [_one(v) for v in values]} for key, values in found["curves"]["lines"].items()]},
        "picks": [{"year": p["year"], "setting": [{"name": CONDITIONS[a["part"]][0], "value": _called(a["part"], a["values"][i]), "signal": a["signal"]} for a, i in zip(axes, p["at"])],
                   "gap": _one(p["gap"]), "out": {"months": p["out"]["months"], "index": _one(p["out"]["index"])}} for p in found["picks"]],
        "strategies": sorted(strategies, key=lambda s: (s["made"] is not None, -s["gap"])),
    }


def growth_page(found: dict) -> dict:
    """Which conditions, mixed how, did what in each year?"""
    axes = found["axes"]
    signals = {a["part"] for a in axes if a["signal"]}
    return {
        **_frame(found, "years"), "settings": found["settings"], "until": found["until"]["year"],
        "all": {"beat": round(found["all"]["beat"]), "years": _told(found["all"])["years"]},
        "axes": [{"name": CONDITIONS[a["part"]][0], "note": CONDITIONS[a["part"]][2], "values": [_called(a["part"], v) for v in a["values"]]} for a in axes],
        "combos": [{"kind": c["kind"], "picked": c["picked"], "name": _combination(axes, c["at"]), "at": c["at"], **_told(c), "until": [_one(v) for v in c["until"]]} for c in found["combos"]],
        "effects": [{"axis": CONDITIONS[e["part"]][0], "value": _called(e["part"], e["value"]), "against": "모든 값의 평균" if e["against"] is None else _called(e["part"], e["against"]),
                     "signal": e["part"] in signals, "helped": e["ahead"], "sure": e["sure"], "most": {"year": e["most"]["year"], "rest": _one(e["most"]["rest"])}, **_told(e)} for e in found["effects"]],
    }
