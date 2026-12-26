"""A strategy as a file. strategies/*.toml say what to buy, when and how much; nothing about them lives in code.

    name = "12개월 모멘텀"
    source = "Jegadeesh & Titman (1993)"
    idea = "지난 1년 많이 오른 종목이 다음 달에도 오른다"
    universe = "KOSPI200"                     # REPORTS, KOSPI200, KOSDAQ150, POOL (four indexes and the reports), US (its American shares)
    rebalance = "monthly"                     # daily, weekly, monthly, quarterly
    made = "2026-12-23"                       # only for a rule thought of after seeing results: its past is no evidence, only
                                              # the days after this one are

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
    reweight = true                           # equal parts again at every rebalance; "changes": only when it buys or sells a share

    [exit]                                    # between rebalances; leave out what is not used
    stop = 0.08
    trail = 5.0                               # ATRs under the highest close since bought
    atr = 42                                  # or the distance as a formula: trail = 0.4 of atr = "max(close, 750)"
    when = "close < mean(close, 50)"
    days = 252
    refill = true                             # an empty place is filled at once
    cooldown = 21

    [search]                                  # what a sweep tries: a parameter, or any entry above by its path
    past = [126, 252]
    "filters.trend" = [true, false]           # on and off
    "market.on" = [false, "index > mean(index, 200)"]

    [limits]
    some = ["rs", "upside"]                   # parameters of a sweep of which at least one is not 0
"""
from __future__ import annotations

import itertools
import re
import tomllib
from dataclasses import dataclass
from pathlib import Path

from verdict import lake

FOLDER = lake.ROOT / "strategies"
KNOWN = {"": {"name", "source", "idea", "note", "made", "universe", "rebalance", "after", "params", "words", "signal", "filters", "market", "portfolio", "exit", "search", "limits"},
         "signal": {"score"}, "market": {"on", "check"}, "portfolio": {"hold", "size", "keep", "weight", "parked", "reweight"},
         "exit": {"stop", "trail", "atr", "when", "days", "refill", "cooldown"}, "limits": {"some"}}
ALWAYS = 1e6  # times `hold`: more places than any list has, so that even a share without a rank stays
REBALANCE = ("daily", "weekly", "monthly", "quarterly")
PARKED = ("cash", "allweather", "four", "index")
REWEIGHT = {False: 0, True: 1, "changes": 2}  # as factory/engine.py counts them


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
    reweight: int
    stop: float
    trail: float
    atr: int | str
    when: str | None
    longest: int
    refill: bool
    cooldown: int
    after: tuple[int, ...] = (0,)  # equal parts of the money, each decided this many sessions after the period's end

    @property
    def stays(self) -> int:
        """A held share stays while its place is within this one."""
        return max(self.hold, round(self.hold * self.keep))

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

    def grid(self) -> list[tuple[int, ...]]:
        """Every setting but those with all of [limits] some at 0."""
        some = self.doc.get("limits", {}).get("some", [])
        if unknown := set(some) - set(self.axes):
            raise SpecError(f"{self.key}: [limits] some names {', '.join(sorted(unknown))}, which [search] does not list")
        allowed = [k for k, path in enumerate(self.axes) if path in some]
        zero = [values.index(0) for path, values in self.axes.items() if path in some]
        return [at for at in itertools.product(*(range(len(v)) for v in self.axes.values())) if not some or [at[k] for k in allowed] != zero]

    def base(self) -> tuple[int, ...]:
        """Where the file itself stands on each axis; a value it does not search is an error in the file."""
        at = []
        for path, values in self.axes.items():
            now = get(self.doc, path)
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
        doc = {k: dict(v) if isinstance(v, dict) else v for k, v in self.doc.items() if k != "search"}
        for (path, values), i in zip(self.axes.items(), at if at is not None else self.base(), strict=True):
            put(doc, path, values[i])
        return _plan(self.key, doc)


def _where(path: str) -> tuple[str, str]:
    """The table an entry is in, "" for the file itself, and its name there."""
    if "." in path:
        table, name = path.split(".", 1)
        return table, name
    return "" if path == "rebalance" else "params", path


def get(doc: dict, path: str):
    table, name = _where(path)
    return (doc.get(table, {}) if table else doc).get(name)


def put(doc: dict, path: str, value) -> None:
    """False takes the entry away, true leaves it as written, anything else replaces it."""
    table, name = _where(path)
    here = doc.setdefault(table, {}) if table else doc
    if value is False and name != "refill" and name != "reweight":
        here.pop(name, None)
    elif value is not True or name in ("refill", "reweight"):
        here[name] = value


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
    if (again := book.get("reweight", slow)) not in REWEIGHT:
        raise SpecError(f"{key}: reweight is true, false or \"changes\"")
    return Plan(
        universe=doc["universe"], score=_fill(signal["score"], params),
        filters=tuple(_fill(text, params) for text in doc.get("filters", {}).values()), rebalance=rebalance,
        market=_fill(market["on"], params) if market.get("on") else None, check=market.get("check", "rebalance"),
        hold=int(book.get("hold", 20)), size=float(book.get("size", 1 / int(book.get("hold", 20)))), keep=ALWAYS if book.get("keep") == "always" else float(book.get("keep", 1.0)), weight=None if weight == "equal" else _fill(weight, params), parked=parked,
        reweight=REWEIGHT[again], stop=float(leave.get("stop", 0)), trail=float(leave.get("trail", 0)), atr=_fill(leave["atr"], params) if isinstance(leave.get("atr"), str) else int(leave.get("atr", 42)),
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
