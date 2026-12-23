"""A strategy as a file. strategies/*.toml say what to buy, when and how much; nothing about them lives in code.

    name = "12개월 모멘텀"
    source = "Jegadeesh & Titman (1993)"
    idea = "지난 1년 많이 오른 종목이 다음 달에도 오른다"
    universe = "KOSPI200"                     # REPORTS, KOSPI200, KOSDAQ150
    rebalance = "monthly"                     # daily, weekly, monthly, quarterly
    off = ["filters.calm"]                    # written below but switched off here; [search] may switch it on

    made = "2026-12-23"                       # only for a rule thought of after seeing these very results: the past cannot
                                              # judge it, so no gate is given until the days after this one are enough
    aim = "index"                             # what [search] looks for: beating the index, or "pick", choosing better than
                                              # the whole list in equal weights at the same exposure

    [params]
    past = 252

    [words]                                   # a word [params] may take, and the formula it stands for
    target = "reached"

    [signal]
    score = "change(delay(close, 21), $past - 21)"   # the highest are bought

    [filters]                                 # every one that is on must hold
    trend = "close > mean(close, 200)"

    [market]                                  # shares only while this holds; the rest of the money is parked
    on = "index > mean(index, 200)"
    check = "rebalance"                       # or daily

    [portfolio]
    hold = 20
    size = 0.05                               # money per share; 1 / hold unless given
    keep = 1.0                                # a held share stays while it ranks within hold x keep; "always": until an exit
    weight = "equal"                          # or a formula: money in proportion to it
    parked = "cash"                           # cash, allweather, four, index

    [exit]                                    # between rebalances; leave out what is not used
    stop = 0.08
    trail = 5.0                               # ATRs under the highest close since bought
    atr = 42                                  # or the distance as a formula: trail = 0.4 of atr = "max(close, 750)"
    when = "close < mean(close, 50)"
    days = 252
    refill = true                             # an empty place is filled at once
    cooldown = 21

    [search]                                  # what to try: a parameter, or any entry above by its path
    past = [126, 252]
    "filters.trend" = [true, false]           # on and off
    "market.on" = [false, "index > mean(index, 200)"]

    [limits]                                  # settings outside these are not strategies and are not counted
    filters = 3                               # filters on at once
    invested = 30                             # % of the time in shares, on average
    names = 5                                 # shares held, while any are
    some = ["rs", "upside"]                   # parameters of which at least one is not 0
"""
from __future__ import annotations

import hashlib
import itertools
import json
import math
import re
import tomllib
from dataclasses import dataclass
from pathlib import Path

from verdict import lake

FOLDER = lake.ROOT / "strategies"
KNOWN = {"": {"name", "source", "idea", "note", "made", "aim", "universe", "rebalance", "after", "params", "words", "off", "signal", "filters", "market", "portfolio", "exit", "search", "limits"},
         "signal": {"score"}, "market": {"on", "check"}, "portfolio": {"hold", "size", "keep", "weight", "parked", "reweight"},
         "exit": {"stop", "trail", "atr", "when", "days", "refill", "cooldown"}, "limits": {"filters", "invested", "names", "some"}}
ALWAYS = 1e6  # times `hold`: more places than any list has, so that even a share without a rank stays
REBALANCE = ("daily", "weekly", "monthly", "quarterly")
PARKED = ("cash", "allweather", "four", "index")


class SpecError(ValueError):
    pass


@dataclass(frozen=True)
class Plan:
    """One setting, every choice made."""
    universe: str
    score: str
    filters: tuple[str, ...]
    rebalance: str
    market: str | None
    check: str
    hold: int
    size: float
    keep: float
    weight: str | None
    parked: str
    reweight: bool
    stop: float
    trail: float
    atr: int | str
    when: str | None
    longest: int
    refill: bool
    cooldown: int
    after: tuple[int, ...] = (0,)  # equal parts of the money, each decided this many sessions after the period's end


    @property
    def distance(self) -> str:
        """The formula `trail` is counted in."""
        return self.atr if isinstance(self.atr, str) else f"atr({self.atr})"


@dataclass(frozen=True)
class Spec:
    key: str
    doc: dict

    @property
    def axes(self) -> dict[str, list]:
        return self.doc.get("search", {})

    @property
    def digest(self) -> str:
        """Changes with what the file does, not with how it is called."""
        rule = {k: v for k, v in self.doc.items() if k not in ("name", "source", "idea", "note")}
        return hashlib.sha256(json.dumps(rule, ensure_ascii=False, sort_keys=True).encode()).hexdigest()[:16]

    @property
    def size(self) -> int:
        return math.prod(len(v) for v in self.axes.values())

    @property
    def limits(self) -> dict:
        return {"filters": 99, "invested": 30, "names": 5, "some": [], **self.doc.get("limits", {})}

    def grid(self) -> list[tuple[int, ...]]:
        return [at for at in itertools.product(*(range(len(v)) for v in self.axes.values())) if self.allowed(at)]

    def allowed(self, at: tuple[int, ...]) -> bool:
        """No more filters on than the file permits, and not every signal off."""
        some = self.limits["some"]
        if some and not any(values[i] for (path, values), i in zip(self.axes.items(), at) if path in some):
            return False
        searched = {path: values[i] for (path, values), i in zip(self.axes.items(), at) if path.startswith("filters.")}
        fixed = sum(f"filters.{name}" not in searched and f"filters.{name}" not in self.doc.get("off", []) for name in self.doc.get("filters", {}))
        return fixed + sum(v is not False for v in searched.values()) <= max(self.limits["filters"], fixed)

    def base(self) -> tuple[int, ...]:
        """Where the file itself stands on each axis; a value it does not search is an error in the file."""
        at = []
        for path, values in self.axes.items():
            now = None if path in self.doc.get("off", []) else _get(self.doc, path)
            # In Python 1 == True, so a number and a switch are told apart by type as well.
            places = {(isinstance(v, bool), v): i for i, v in enumerate(values)}
            here = (False, now) if now is not None and not isinstance(now, bool) else (True, bool(now))
            if here not in places and now is not None:
                here = (True, True)
            if here not in places:
                raise SpecError(f"{self.key}: [search] {path} does not list the value in use, {now!r}")
            at.append(places[here])
        return tuple(at)

    def plan(self, at: tuple[int, ...] | None = None) -> Plan:
        doc = {k: dict(v) if isinstance(v, dict) else v for k, v in self.doc.items() if k not in ("search", "limits", "off")}
        for path in self.doc.get("off", []):
            if path not in self.axes:
                _set(doc, path, False)
        for (path, values), i in zip(self.axes.items(), at if at is not None else self.base(), strict=True):
            _set(doc, path, values[i])
        return _plan(self.key, doc)

    def say(self, at: tuple[int, ...]) -> dict:
        return {path: values[i] for (path, values), i in zip(self.axes.items(), at, strict=True)}


def _where(doc: dict, path: str) -> tuple[dict, str]:
    if "." in path:
        table, name = path.split(".", 1)
        return doc.setdefault(table, {}), name
    return (doc, path) if path == "rebalance" else (doc.setdefault("params", {}), path)


def _get(doc: dict, path: str):
    table, name = _where(doc, path)
    return table.get(name)


def _set(doc: dict, path: str, value) -> None:
    """False takes the entry away, true leaves it as written, anything else replaces it."""
    table, name = _where(doc, path)
    if value is False and name != "refill" and name != "reweight":
        table.pop(name, None)
    elif value is not True or name in ("refill", "reweight"):
        table[name] = value


def _fill(text: str, params: dict) -> str:
    def put(found: re.Match) -> str:
        if found[1] not in params:
            raise SpecError(f"${found[1]} is not in [params]")
        return str(params[found[1]])
    text = re.sub(r"\$([a-z_][a-z0-9_]*)", put, text)
    # "$past - 21" becomes a plain number, so that it can be a window.
    return re.sub(r"(?<![\w.)\]])(\d+) ([-+]) (\d+)(?![\w.(])", lambda m: str(int(m[1]) + int(m[3]) * (1 if m[2] == "+" else -1)), text)


def _plan(key: str, doc: dict) -> Plan:
    values, signal, market, book, leave = (doc.get(t, {}) for t in ("params", "signal", "market", "portfolio", "exit"))
    params = {k: doc.get("words", {}).get(v, v) if isinstance(v, str) else v for k, v in values.items()}
    for table, names in KNOWN.items():
        extra = set(doc if table == "" else doc.get(table, {})) - names
        if extra:
            raise SpecError(f"{key}: unknown entry {', '.join(sorted(extra))} in {f'[{table}]' if table else 'the file'}")
    if doc.get("aim", "index") not in ("index", "pick"):
        raise SpecError(f"{key}: aim is index or pick")
    if "score" not in signal:
        raise SpecError(f"{key}: [signal] needs a score")
    rebalance, parked = doc.get("rebalance", "monthly"), book.get("parked", "cash")
    if rebalance not in REBALANCE or parked not in PARKED:
        raise SpecError(f"{key}: rebalance is one of {REBALANCE} and parked one of {PARKED}")
    after = tuple(doc.get("after", [0]))
    if list(after) != sorted({n for n in after if isinstance(n, int) and 0 <= n < 21}) or (after != (0,) and rebalance not in ("monthly", "quarterly")):
        raise SpecError(f"{key}: after lists different sessions from 0 to 20, first to last, for a monthly or quarterly rule")
    weight = book.get("weight", "equal")
    slow = rebalance in ("monthly", "quarterly", "weekly")
    return Plan(
        universe=doc["universe"], score=_fill(signal["score"], params),
        filters=tuple(_fill(text, params) for text in doc.get("filters", {}).values()), rebalance=rebalance,
        market=_fill(market["on"], params) if market.get("on") else None, check=market.get("check", "rebalance"),
        hold=int(book.get("hold", 20)), size=float(book.get("size", 1 / int(book.get("hold", 20)))), keep=ALWAYS if book.get("keep") == "always" else float(book.get("keep", 1.0)), weight=None if weight == "equal" else _fill(weight, params), parked=parked,
        reweight=bool(book.get("reweight", slow)), stop=float(leave.get("stop", 0)), trail=float(leave.get("trail", 0)), atr=_fill(leave["atr"], params) if isinstance(leave.get("atr"), str) else int(leave.get("atr", 42)),
        when=_fill(leave["when"], params) if leave.get("when") else None, longest=int(leave.get("days", 0)),
        refill=bool(leave.get("refill", rebalance == "daily")), cooldown=int(leave.get("cooldown", 0)), after=after)


def load(key: str) -> Spec:
    path = Path(key) if key.endswith(".toml") else FOLDER / f"{key}.toml"
    try:
        doc = tomllib.loads(path.read_text(encoding="utf-8"))
    except tomllib.TOMLDecodeError as problem:
        raise SpecError(f"{path.name}: {problem}") from None
    for need in ("name", "source", "universe", "signal"):
        if need not in doc:
            raise SpecError(f"{path.name}: {need} is missing")
    spec = Spec(path.stem, doc)
    spec.plan()
    return spec


def every() -> list[Spec]:
    return [load(str(p)) for p in sorted(FOLDER.glob("*.toml"))]


def text(at: dict) -> str:
    return json.dumps(at, ensure_ascii=False, sort_keys=True)
