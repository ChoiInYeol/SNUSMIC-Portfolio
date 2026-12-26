"""A saver's twenty years: the chance to reach a sum with the strategy and the Nasdaq 100, with and without borrowed money, and what is
left when luck is bad.

    uv run va research goal

Months of the past are drawn in spans of 3 or 12 and joined to twenty years, the same months for every portfolio. Inside a month stand the
days of the past, and the account is the one of funding.py: units kept, interest by the night, the broker's sale; at the month's end come
the savings, the tax and the trade back to the weights. A loan is always laid on days without one: no line that already holds one is drawn.
A month begins at the same weights whoever lives it, so what it does to one won is reckoned once (`_months`) and looked up on every path.
"""
from __future__ import annotations

import argparse
import itertools
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import pandas as pd
from numba import njit

from verdict.research import curve, funding, manifest, rates
from verdict.research.funding import _account, settle

P, OUT, SEED = manifest.plan()["goal"], manifest.OUT / "goal", manifest.plan()["seed"]
S, PATHS, YEARS = P["saver"], P["paths"], P["saver"]["years"]
GOAL, THREADS = float(S["goal"]), 12
TAX = 0.22               # of a gain abroad
FUTURES_TAX = 0.11       # of what futures made in a year; a year's loss is not carried over (National Tax Service, read 2026-12-26). The 2.5 million won a year that are free are not taken off anywhere
PARTS = ["dual", "ndx", "twice", "thrice", "futures"]  # twice, thrice: reckoned day by day from the index, for funds that borrow for their holders
BOUGHT = np.array([name != "futures" for name in PARTS])  # futures are held, not paid for
CASH, LOW, HIGH, FALL, SOLD, LAST, PAID, OWN, FUNDS, FUTURES = range(len(PARTS), len(PARTS) + 10)  # columns of _months after the parts
FROM = {"2008": "2008-02", "2020": "2020-01"}  # the first month drawn from; the last is 2026-11
RETURNS = ("as they were", "half of the lead", "10% a year")
RULES = {"always": (np.inf, True), "below 1.5bn": (GOAL / 2, True), "below 1.5bn, once": (GOAL / 2, False)}  # the sum above which the loan is left, and whether it comes back


# ── The account of a saver ──────────────────────────────────────────────────

@njit(cache=True)
def _months(grow, paid, nights, carry, dollar, ends, want, fee, call):
    """What each month of the history does to one won held at `want` at the close before it: the parts and the balance at its last close, the
    lowest and the highest close, the deepest fall between two closes, the broker's sales and whether one was on the last day, the interest,
    and the gain of the strategy, of the funds and of the futures, before a loan's interest and as if nothing had been sold."""
    parts = len(want)
    out = np.empty((len(ends) - 1, parts + 10))
    for m in range(len(ends) - 1):
        a, b = ends[m], ends[m + 1] + 1
        still, never = np.ones(b - a), np.zeros(b - a, np.bool_)
        worth, interest, _, _, _, sold, broke, held, cash = _account(grow[a:b], paid, want, nights[a:b], still, carry[a:b], dollar[a:b], never, fee, call)
        if broke >= 0:
            raise ValueError("a month of the history leaves nothing: such a loan cannot be lived twenty years")
        top, fall = 1.0, 1.0
        for value in worth:
            top = max(top, value)
            fall = min(fall, value / top)
        gain = np.zeros(parts)
        for k in range(parts):
            out[m, k], before = held[k], want[k]
            for t in range(a + 1, b):
                after = before * grow[t, k]
                gain[k] += after - before * (1.0 if paid[k] else dollar[t] * (1 + carry[t]))
                before = after
        out[m, parts:] = np.array([cash, worth.min(), top, fall, sold.sum(), 1.0 * sold[-1], interest, gain[0], gain[1:-1].sum(), gain[-1]])
    return out


@njit(nogil=True, cache=True)
def _between(part, a, b):
    """A month with a part of the loan is that part of the month with all of it and the rest of the month without: units are kept and no sale is forced."""
    return a if part == 1 else b if part == 0 else part * a + (1 - part) * b


@njit(nogil=True, cache=True)
def _lives(draw, table, paid, want, save, start, goal, turn, back, most, fee, tax):
    """Each path: what is left after tax, the month the goal was first reached (0: never), whether a close stood at half of an earlier one (the
    money paid in and the tax apart), the broker's sales, the interest paid, and the least that was left at a month's end. table, want: with the
    loan, and without it. most: no more than this is lent. tax: on the gain of the strategy each year, of the funds at the end, of the futures
    each year."""
    paths, months = draw.shape
    out, held, debt = np.empty((paths, 6)), np.empty(want.shape[1]), want[0][paid].sum() - 1
    for s in range(paths):
        held[:] = 0.0
        part = min(1.0, most / (start * debt)) if debt > 0 else 1.0
        worth, _ = settle(held, _between(part, want[0], want[1]), start, fee)
        unit = top = 1.0
        net = sales = interest = own = funds = futures = 0.0
        when, above, deep, least = 0, False, False, np.inf
        for t in range(months):
            row = _between(part, table[0, draw[s, t]], table[1, draw[s, t]])
            deep = deep or unit * row[LOW] <= 0.5 * top or row[FALL] <= 0.5
            top = max(top, unit * row[HIGH])
            value = row[CASH]
            for k in range(len(held)):
                held[k] = worth * row[k]
                if paid[k]:
                    value += row[k]
            sales += row[SOLD]
            interest += worth * row[PAID]
            own += worth * row[OWN]
            funds += worth * row[FUNDS]
            futures += worth * row[FUTURES]
            unit *= value
            worth = worth * value + save[t]
            if t % 12 == 11:
                worth -= tax[0] * max(own, 0.0) + tax[2] * max(futures, 0.0)
                own = futures = 0.0
            net = worth - tax[1] * max(funds, 0.0)
            least = min(least, net)
            if when == 0 and net >= goal:
                when = t + 1
            if t < months - 1:
                above = worth >= turn or (above and not back)
                if above or row[LAST] > 0:  # after a sale on the last day the loan waits for the next month's end
                    part = 0.0
                else:
                    part = min(1.0, most / (worth * debt)) if debt > 0 else 1.0
                left, _ = settle(held, _between(part, want[0], want[1]), worth, fee)
                unit *= left / worth
                worth = left
        out[s] = np.array([net, float(when), 1.0 if deep else 0.0, sales, interest, least])
    return out


def savings(months: int = 12 * YEARS, smooth: bool = False) -> np.ndarray:
    """Million won paid in at each month's end, raised once a year; smooth: a little every month, as in the earlier study."""
    month = np.arange(months)
    return S["monthly"] * (1 + S["growth"]) ** (month / 12 if smooth else month // 12)


def needed(save: np.ndarray) -> float:
    """% a year, always the same, that just reaches the goal."""
    left = np.arange(len(save))[::-1] / 12
    return 100 * funding.crossing(lambda g: S["start"] * (1 + g) ** (len(save) / 12) + float((save * (1 + g) ** left).sum()) - GOAL, 0.0, 1.0)


def draws(months: int, block: int, seed: int = SEED, span: int = 12 * YEARS, paths: int = PATHS) -> np.ndarray:
    """Which month of the history each month of each path is: so many in a row, every start equally likely."""
    first = np.random.default_rng(seed).integers(0, months - block + 1, (paths, span // block))
    return (first[:, :, None] + np.arange(block)).reshape(paths, span)


def told(lives: np.ndarray, paid_in: float) -> dict:
    """Of 100 savers how many, with the error that comes from drawing only so many paths; sums in million won."""
    net, when, deep, sales, interest, _ = lives.T
    count, tenth = len(net), np.sort(net)[:len(net) // 10]
    reached, finished = float((when > 0).mean()), float((net >= GOAL).mean())
    return {"reached": 100 * reached, "reached_error": 100 * (reached * (1 - reached) / count) ** 0.5, "finished": 100 * finished, "finished_error": 100 * (finished * (1 - finished) / count) ** 0.5,
            "median": float(np.median(net)), "worst_tenth": float(np.quantile(net, 0.1)), "mean_of_worst_tenth": float(tenth.mean()), "best_tenth": float(np.quantile(net, 0.9)), "less_than_paid": 100 * float((net < paid_in).mean()),
            "halved": 100 * float(deep.mean()), "forced_sales_per_100": 100 * float(sales.mean()), "forced_ever": 100 * float((sales > 0).mean()), "counted_to_goal": float(np.minimum(net, GOAL).mean()), "interest": float(interest.mean())}


# ── The past, and what of it is assumed to go on ────────────────────────────

def kospi(days: pd.DatetimeIndex) -> pd.Series:
    with rates.as_stored():
        return rates.on(days, rates.indices.load_kospi_total_return())


def history(first: str) -> pd.DataFrame:
    """The lines from the last close before the first month to the last month's last close."""
    long = funding.since_2008()
    before = long.index[long.index < pd.Timestamp(first)][-1]
    return long[before:"2026-11-30"]


def inside_now() -> float:
    """What the money inside a fund that borrows costs a year on the plan's last day."""
    return float(rates.loans(pd.DatetimeIndex([rates.AS_OF]))["futures"].iloc[0])


def yearly(line: pd.Series) -> float:
    """Growth a year, as a logarithm."""
    return float(np.log(line.iloc[-1] / line.iloc[0]) / ((line.index[-1] - line.index[0]).days / curve.YEAR))


def flat_dollar(parts: pd.DataFrame) -> pd.DataFrame:
    """The same lines in won with a dollar that moved as it did but ended where it began: the index then earned that much more in dollars."""
    return parts.assign(won=funding.slowed(parts[["won"]], yearly(parts["won"]))["won"])


def assumed(parts: pd.DataFrame, kind: str, money: float | pd.Series) -> pd.DataFrame:
    """The parts under one assumption of the plan: each day a little less growth, the falls as they were. The daily funds are reckoned anew from the slower index;
    money: what theirs costs a year."""
    pair = parts[funding.PAIR]
    if kind == RETURNS[1]:
        index = yearly(kospi(parts.index))
        pair = pd.concat([funding.slowed(pair[[name]], (yearly(pair[name]) - index) / 2) for name in pair], axis=1)
    elif kind == RETURNS[2]:
        pair = funding.slowed(pair, funding.crossing(lambda g: curve.measure(funding.hold(funding.slowed(pair, g), (0.5, 0.5), 0.0).equity)["cagr"] - 10, -0.3, 0.3))
    return pair.assign(twice=funding.multiplied(pair["ndx"], parts["won"], 2, money), thrice=funding.multiplied(pair["ndx"], parts["won"], 3, money), futures=pair["ndx"], won=parts["won"])


def month_table(parts: pd.DataFrame, weights, rate: float, fee: float, call: float, inside: float = 0.0) -> np.ndarray:
    days, level, won = parts.index, parts[PARTS].to_numpy(float), parts["won"].to_numpy(float)
    ends = np.append(np.flatnonzero(np.diff(days.year * 12 + days.month)), len(days) - 1)
    grow, dollar = np.vstack([np.ones(len(PARTS)), level[1:] / level[:-1]]), np.append(1.0, won[1:] / won[:-1])
    return _months(grow, BOUGHT, funding.nights(days, rate), funding.nights(days, inside), dollar, ends, np.array(weights, float), fee, call)


def lives(parts: pd.DataFrame, draw: np.ndarray, weights, rate: float, rule: str = "always", taxed: bool = False, fee: float = 0.001, call: float = 1.4, save: np.ndarray | None = None, inside: float = 0.0, most: float = np.inf, start: float = float(S["start"]), goal: float = GOAL) -> np.ndarray:
    """One way of investing on every path (_lives). weights: of PARTS; what those that are paid for lack or exceed 1 by is a balance at `rate`. inside: what the money
    in the futures costs a year. Above the rule's sum, or beyond the most that is lent: the same mix, bought with one's own money."""
    without = (*funding.plain((weights[0], float(np.dot(weights[1:], (1, 2, 3, 1))))), 0.0, 0.0, 0.0)
    table, (turn, back) = np.stack([month_table(parts, w, rate, fee, call, inside) for w in (weights, without)]), RULES[rule]
    tax = np.array([TAX * funding.ABROAD, TAX, FUTURES_TAX]) * taxed
    return _lives(draw, table, BOUGHT, np.array([weights, without], float), savings() if save is None else save, start, goal, turn, back, most, fee, tax)


def choices() -> list[dict]:
    """Every portfolio of the plan with a loan at each rate and with daily funds in its place; and, added after the first tables were seen, with futures for all of the
    Nasdaq 100 or only for what the money does not pay. The rule to leave the loan is for one and a half times the money."""
    out = []
    for name, (dual, ndx) in funding.ALL.items():
        size, own = dual + ndx, (dual, ndx, 0.0, 0.0, 0.0)
        ways = [("loan", r / 100, own) for r in funding.P["fixed"]] if size > 1 else [("", 0.0, own)]
        if name in funding.P["no_loan"]:
            fund = {funding.STAND_IN.get(k, k): w for k, w in funding.P["no_loan"][name].items()}
            ways.append(("fund", rates.IDLE, tuple(fund.get(k, 0.0) for k in PARTS)))
        if size > 1 and ndx and dual < 1:  # futures need cash beside them
            ways += [("futures", rates.IDLE, (dual, 0.0, 0.0, 0.0, ndx)), ("QQQ + futures", rates.IDLE, (dual, 1 - dual - funding.SPARE, 0.0, 0.0, size - 1 + funding.SPARE))]
        for (way, rate, w), rule in itertools.product(ways, RULES if size == 1.5 else ["always"]):
            out.append({"portfolio": name, "way": way, "rate": rate, "weights": w, "rule": rule})
    return out


# ── Tables ──────────────────────────────────────────────────────────────────

def table(first: str, kinds=RETURNS, blocks=tuple(P["blocks"]), taxes=(False, True), fee: float = 0.001, call: float = 1.4, then: bool = False, flat: bool = False) -> pd.DataFrame:
    """Every choice under every assumption, on common paths. then: the funds pay what their money cost in those years, not today's rate. flat: the parts grow as much
    in won, but none of it came from a dearer dollar."""
    past, save = history(FROM[first]), savings()
    past = flat_dollar(past) if flat else past
    now = inside_now()
    worlds = {kind: assumed(past, kind, rates.loans(past.index)["futures"] if then else now) for kind in kinds}
    drawn = {block: draws(len(past.index.to_period("M").unique()) - 1, block) for block in blocks}
    jobs = [(kind, block, taxed, c) for kind, block, taxed, c in itertools.product(kinds, blocks, taxes, choices())]

    def one(job) -> dict:
        kind, block, taxed, c = job
        found = lives(worlds[kind], drawn[block], c["weights"], c["rate"], c["rule"], taxed, fee, call, inside=now)
        return {"history": first, "returns": kind, "block": block, "taxed": taxed, "portfolio": c["portfolio"], "way": c["way"], "rate": 100 * c["rate"] if c["way"] == "loan" else None, "rule": c["rule"], **told(found, S["start"] + float(save.sum()))}
    with ThreadPoolExecutor(THREADS) as pool:
        return pd.DataFrame(pool.map(one, jobs))


def like_a_loan() -> pd.DataFrame:
    """For each way without a loan in won: the rate, % a year, at which such a loan brings as many savers to the goal; from 2008, three months in a row, after tax."""
    past, now = history(FROM["2008"]), inside_now()
    draw = draws(len(past.index.to_period("M").unique()) - 1, 3)
    jobs = [(dollar, assumed(was, kind, now), kind, c) for dollar, was in (("as it was", past), ("did not rise", flat_dollar(past))) for kind in RETURNS for c in choices() if c["way"] in ("fund", "futures", "QQQ + futures") and c["rule"] == "always"]

    def one(job) -> dict:
        dollar, world, kind, c = job

        def reached(weights, rate: float) -> float:
            return float((lives(world, draw, weights, rate, taxed=True, inside=now)[:, 1] > 0).mean())
        goal, (dual, ndx), low, high = reached(c["weights"], c["rate"]), funding.ALL[c["portfolio"]], 0.0, 0.3
        for _ in range(9):  # to 0.06 points: the chance itself is only known to a third of a point
            middle = (low + high) / 2
            low, high = (middle, high) if reached((dual, ndx, 0.0, 0.0, 0.0), middle) > goal else (low, middle)
        return {"dollar": dollar, "returns": kind, "portfolio": c["portfolio"], "way": c["way"], "reached": 100 * goal, "like_a_loan_at": 50 * (low + high)}
    with ThreadPoolExecutor(THREADS) as pool:
        return pd.DataFrame(pool.map(one, jobs))


def from_a_bank(sums=(50.0, 100.0), dear=(0.045, 0.06, 0.08)) -> pd.DataFrame:
    """Added after the first tables were seen. A bank lends without security, cheaper and with no forced sale, but only so much to one person (million won). `up to`: the
    plan's loan, never more than that. `at once`: all of it on the first day and to the end, whatever the account is worth, with the interest paid out of each month's savings;
    under_water: of 100 savers how many once stood, at a month's end, with less than they owed. From 2008, after tax."""
    past, now, save = history(FROM["2008"]), inside_now(), savings()
    paid_in, drawn = S["start"] + float(save.sum()), {block: draws(len(past.index.to_period("M").unique()) - 1, block) for block in P["blocks"]}
    jobs = [(assumed(past, kind, now), kind, block, name, how, most, rate) for kind in RETURNS for block in drawn for most in sums for rate in dear
            for how, names in (("up to", ("M125", "M150", "D150", "N150", "D50N100")), ("at once", ("D100", "N100", "M100"))) for name in names]

    def one(job) -> dict:
        world, kind, block, name, how, most, rate = job
        weights, once = (*funding.ALL[name], 0.0, 0.0, 0.0), how == "at once"
        found = lives(world, drawn[block], weights, 0.0 if once else rate, taxed=True, most=most, **({"save": save - most * rate / 12, "start": S["start"] + most, "goal": GOAL + most} if once else {}))
        found[:, [0, 5]] -= most * once
        return {"returns": kind, "block": block, "portfolio": name, "loan": how, "million_won": most, "rate": 100 * rate, **told(found, paid_in), "under_water": 100 * float((found[:, 5] < 0).mean())}
    with ThreadPoolExecutor(THREADS) as pool:
        return pd.DataFrame(pool.map(one, jobs))


def in_order() -> pd.DataFrame:
    """Added with from_a_bank, to try its thought where it was not found: whole markets abroad in the real order of their months, a new saver each month, twenty years each, before
    tax. A broker asks 5 points over bills (the earlier study), a bank 2.5: what 8% and 6% are over today's base rate, about."""
    save, rows = savings(), []
    paid_in = S["start"] + float(save.sum())
    for name in rates.MARKETS:
        x, bills = (rates.market(name)[c].to_numpy() for c in ("market", "bills"))
        draw = np.arange(len(x) - len(save) + 1)[:, None] + np.arange(len(save))
        without = by_month(x, draw, save)
        for way, over, size, once in (("no loan", 0, 1, 0), ("half as much again, always", 0.05, 1.5, 0), ("twice, always", 0.05, 2, 0), ("half as much again, always", 0.025, 1.5, 0), ("at once", 0.025, 1, 50), ("at once", 0.025, 1, 100), ("at once", 0.05, 1, 100)):
            rate = bills + over / 12
            found = by_month(np.maximum(size * x - (size - 1) * rate, -0.95), draw, save - once * rate[draw] if once else save, owed=float(once))
            more = found[:, 0] - without[:, 0]
            t = told(found, paid_in)
            rows.append({"market": name, "way": way, "over_bills": 100 * over, "at_once": once, "starts": len(draw), "reached": t["reached"], "median": t["median"] / paid_in, "worst_tenth": t["worst_tenth"] / paid_in, "least": found[:, 0].min() / paid_in,
                         "less_than_paid": t["less_than_paid"], "helped": 100 * float((more > 0).mean()), "median_gain": float(np.median(more)), "worst_gain": float(more.min()), "under_water": 100 * float((found[:, 5] < 0).mean())})
    return pd.DataFrame(rows)


def growth() -> pd.DataFrame:
    """% a year of each part in the months drawn from, under each assumption."""
    rows = []
    for first, month in FROM.items():
        past = history(month)
        for kind in RETURNS:
            world = assumed(past, kind, inside_now())
            own = {name: curve.measure(world[name])["cagr"] for name in PARTS} | {"M100": curve.measure(funding.hold(world[funding.PAIR], (0.5, 0.5), 0.0).equity)["cagr"], "KOSPI": curve.measure(kospi(past.index))["cagr"]}
            rows.append({"history": first, "months": len(past.index.to_period("M").unique()) - 1, "returns": kind, **own})
    return pd.DataFrame(rows)


# The table in docs/ALPHA-FACTORY.md: of 100 savers how many in 20 and 25 years, the worst tenth and the middle in 100 million won,
# of 100 how many with less than they paid in and how many halved, the mean counted only to the goal. x: borrowed at 8%; <: only below half the sum.
KNOWN = """
deposit 0 0 8.8 8.8 0 0 8.8 | all-weather 1 23 10.2 14.1 0 0 14.8
K 29 61 8.3 18.2 5 36 19.1 | Kx1.5 35 58 5.3 15.7 18 90 17.4 | Kx2 36 54 3.3 12.1 31 99 15.1 | K<1.5 35 60 5.4 18.9 17 82 18.6
S 15 69 12.5 19.6 0 1 20.2 | Sx1.5 33 74 10.9 21.4 1 19 21.3 | Sx2 43 74 9.2 22.3 4 62 21.3 | S<1.5 27 74 11.3 21.8 1 16 21.6
N 45 88 14.6 26.7 0 2 24.3 | Nx1.5 63 89 13.3 33.3 1 37 25.0 | Nx2 68 89 11.2 38.0 3 81 24.7 | N<1.5 59 90 14.9 31.9 1 29 25.4
T 43 76 10.2 23.1 2 28 21.8 | Tx1.5 52 75 7.1 23.1 9 86 20.8 | Tx2 54 73 4.5 19.8 19 99 19.0 | T<1.5 51 76 7.4 26.0 9 75 22.0
TS 33 80 13.1 22.9 0 2 22.5 | TSx1.5 50 82 11.2 26.0 2 33 23.0 | TSx2 57 81 9.1 27.5 5 78 22.6 | TS<1.5 45 82 11.8 26.5 2 27 23.5
TN 46 87 14.2 26.7 0 3 24.2 | TNx1.5 61 88 12.4 32.3 1 41 24.6 | TNx2 67 87 10.0 35.5 4 84 24.0 | TN<1.5 59 89 14.1 31.8 1 32 25.2
"""


def by_month(x: np.ndarray, draw: np.ndarray, save: np.ndarray, end: float = 0.0, yearly: float = 0.0, calm: np.ndarray | None = None, gains: tuple[np.ndarray, np.ndarray] | None = None, owed: float = 0.0) -> np.ndarray:
    """The earlier study's way, which knows whole months only: all paths at once, a month at a time. x: what each month adds to one won. calm: the same above half the
    sum. end, yearly: the part of the whole gain that is taxed at the end and each year; with `gains`, the parts' own before interest, those are taxed instead. owed: borrowed
    on the first day and owed to the end. save: by month, or by path and month."""
    paths, months = draw.shape
    worth, unit, top, deep, when, least = np.full(paths, S["start"] + owed), np.ones(paths), np.ones(paths), np.zeros(paths, bool), np.zeros(paths, int), np.full(paths, np.inf)
    paid_in, own, index, at = S["start"] + np.cumsum(save, axis=-1), np.zeros(paths), np.zeros(paths), None
    for t in range(months):
        m = draw[:, t]
        move = x[m] if calm is None else np.where(worth < GOAL / 2, x[m], calm[m])
        own, index = own + worth * (move if gains is None else gains[0][m]), index + worth * (0 if gains is None else gains[1][m])
        worth, unit = worth * (1 + move) + save[..., t], unit * (1 + move)
        top = np.maximum(top, unit)
        if t % 12 == 11:
            worth, own = worth - yearly * TAX * np.maximum(own, 0), np.zeros(paths)
        net = worth - owed - end * TAX * np.maximum(worth - owed - paid_in[..., t] if gains is None else index, 0)
        when[(net >= GOAL) & (when == 0)] = t + 1
        least = np.minimum(least, net)
        if t < 12 * YEARS:
            deep, at = deep | (unit <= 0.5 * top), net
    return np.column_stack([at, when, deep, np.zeros((paths, 2)), least])


def month_lines() -> pd.DataFrame:
    """Logarithm of each month's growth from 2008-02 to 2026-11: the KOSPI with dividends, the S&P 500, the Nasdaq 100 and the strategy in won, its all-weather funds."""
    from verdict.factory import panel
    long, p = funding.since_2008(), panel.load("POOL")
    parked = np.asarray(p.parked["allweather"])[p.first:][:len(long)]
    lines = pd.DataFrame({"K": kospi(long.index), "S": rates.on(long.index, rates.closes()["SPY"].dropna()) * long["won"], "N": long["QQQ"], "T": long["dual"], "A": np.cumprod(1 + parked)})
    return np.log(lines.resample("ME").last()).diff().dropna()[:"2026-11"]


def half_lead(m: pd.DataFrame) -> pd.DataFrame:
    return np.expm1(m - (m.mean() - m["K"].mean()) / 2)


SHARES = {"K": (0, 0), "S": (1, 0), "N": (1, 0), "T": (0, funding.ABROAD), "TS": (0.5, funding.ABROAD / 2), "TN": (0.5, funding.ABROAD / 2)}  # of the gain: taxed at the end, each year


def borrowed(x: np.ndarray, times: float, loan: float = 0.08) -> np.ndarray:
    """The earlier study's loan: a twelfth of the yearly rate each month, set again to its size at every month's end."""
    return np.maximum(times * x - (times - 1) * loan / 12, -0.95)


def earlier() -> pd.DataFrame:
    """The documented table, reckoned its own way (seed 31, thirty years of three months each, savings that rise a little every month) from lines built anew."""
    x, save = half_lead(month_lines()), savings(360, smooth=True)
    draw, rows = draws(len(x), 3, seed=31, span=360), []
    one = {"K": x["K"], "S": x["S"], "N": x["N"], "T": x["T"], "TS": (x["T"] + x["S"]) / 2, "TN": (x["T"] + x["N"]) / 2}
    ways = {"deposit": (np.full(len(x), 1.03 ** (1 / 12) - 1) * (1 - 0.154), {}), "all-weather": (x["A"].to_numpy(), {"end": 1})}
    for name, line in one.items():
        own, (end, yearly) = line.to_numpy(), SHARES[name]
        for word, moves, calm in (("", own, None), ("x1.5", borrowed(own, 1.5), None), ("x2", borrowed(own, 2), None), ("<1.5", borrowed(own, 1.5), own)):
            ways[name + word] = (moves, {"end": end, "yearly": yearly, "calm": calm})
    known = {words[0]: [float(w) for w in words[1:]] for words in (row.split() for row in KNOWN.replace("\n", "|").split("|") if row.strip())}
    for name, (moves, how) in ways.items():
        found = by_month(moves, draw, save, **how)
        t, when = told(found, S["start"] + float(save[:12 * YEARS].sum())), found[:, 1]
        now = [100 * float(((when > 0) & (when <= 12 * y)).mean()) for y in (20, 25)] + [t["worst_tenth"] / 100, t["median"] / 100, t["less_than_paid"], t["halved"], t["counted_to_goal"] / 100]
        for what, value, before, digits in zip(("20 years", "25 years", "worst tenth", "middle", "less than paid", "halved", "counted to the goal"), now, known[name], (0, 0, 1, 1, 0, 0, 1)):
            rows.append({"portfolio": name, "what": what, "documented": before, "now": value, "same": abs(value - before) <= 0.5 * 10 ** -digits + 1e-9})
    return pd.DataFrame(rows)


def bridge() -> pd.DataFrame:
    """From the documented table to this study's, one change after another; after tax, half of the lead, a loan at 8%."""
    x, past = half_lead(month_lines()), history(FROM["2008"])
    world = assumed(past, RETURNS[1], 0.0)
    old, rows = draws(len(x), 3, seed=31, span=360)[:, :12 * YEARS], []
    for name, kind in (("D100", "T"), ("N100", "N"), ("M100", "TN"), ("D150", "T"), ("N150", "N"), ("M150", "TN"), ("D200", "T"), ("N200", "N"), ("M200", "TN")):
        weights, (end, yearly) = funding.ALL[name], SHARES[kind]
        mix = ((x["T"] + x["N"]) / 2 if kind == "TN" else x[kind]).to_numpy()
        month, gains = borrowed(mix, sum(weights)), (weights[0] * x["T"].to_numpy(), weights[1] * x["N"].to_numpy())
        own = (*weights, 0.0, 0.0, 0.0)
        steps = [("as documented", lambda: by_month(month, old, savings(smooth=True), end, yearly), True), ("savings raised once a year", lambda: by_month(month, old, savings(), end, yearly), False),
                 ("each part's own gain taxed, interest not deducted", lambda: by_month(month, old, savings(), 1.0, funding.ABROAD, gains=gains), False),
                 ("day by day: interest by the night, falls on daily closes", lambda: lives(world, old, own, 0.08, taxed=True, fee=0.0, call=0.0), False),
                 ("0.1% of purchases and sales", lambda: lives(world, old, own, 0.08, taxed=True, call=0.0), False), ("the broker sells below 140%", lambda: lives(world, old, own, 0.08, taxed=True), False),
                 ("other lots", lambda: lives(world, draws(len(x), 3), own, 0.08, taxed=True), False), ("twelve months in a row", lambda: lives(world, draws(len(x), 12), own, 0.08, taxed=True), False)]
        rows += [{"portfolio": name, "step": step, **told(run(), S["start"] + float(savings(smooth=smooth).sum()))} for step, run, smooth in steps]
    return pd.DataFrame(rows)


def main(argv: list[str]) -> int:
    argparse.ArgumentParser(prog="va research goal", description="달마다 모으는 사람이 20년 안에 30억 원에 닿을 확률과, 운이 나쁠 때 남는 돈").parse_args(argv)
    if abs(needed(savings()) - P["check"]) > 1e-4:
        raise SystemExit(f"목표에 꼭 닿는 연 수익률이 {needed(savings()):.4f}%로, 정해 둔 {P['check']}%와 다릅니다")
    every = pd.concat([table(first) for first in FROM], ignore_index=True)
    main_one = {"kinds": RETURNS[1:2], "taxes": (True,)}
    other = pd.concat([table("2008", **main_one, call=1.7).assign(changed="the broker sells below 170%"), table("2008", **main_one, fee=0.003).assign(changed="0.3% of purchases and sales"),
                       table("2008", **main_one, then=True).assign(changed="the funds' money at the rates of those years"),
                       table("2008", **main_one, flat=True).assign(changed="the same growth in won with a dollar that did not rise")], ignore_index=True)
    tables = {"earlier": earlier(), "bridge": bridge(), "growth": growth(), "before_tax": every[~every["taxed"]], "after_tax": every[every["taxed"]], "other": other, "like_a_loan": like_a_loan(), "from_a_bank": from_a_bank(), "in_order": in_order()}
    OUT.mkdir(parents=True, exist_ok=True)
    for name, found in tables.items():
        found.to_csv(OUT / f"{name}.csv", index=False, float_format="%.6f", encoding="utf-8-sig", lineterminator="\n")
    manifest.record("goal", [OUT / f"{name}.csv" for name in tables], {first: {"from": month, "to": "2026-11"} for first, month in FROM.items()},
                    ["closes only: a fall within a day is not seen", "no month worse than those since 2008 can be drawn", "2008-2019: the rule run by the factory, American shares only from 2017, 109 of 745 members without prices"])
    show(tables)
    return 0


def show(tables: dict[str, pd.DataFrame]) -> None:
    """The earlier study's setting: from 2008, half of the lead, three months in a row, after tax."""
    e, a = tables["earlier"], tables["after_tax"]
    print(f"이전 문서의 표: {len(e)}칸 가운데 {int(e['same'].sum())}칸이 반올림까지 같습니다\n")
    a = a[(a["history"] == "2008") & (a["returns"] == RETURNS[1]) & (a["block"] == 3)]
    print("3천만 원으로 시작해 매달 200만 원(해마다 3%씩 더)을 20년. 2008년부터의 달을 석 달씩 이어 붙인 2만 명, 과거에 코스피보다 더 번 몫은 절반만, 세금을 낸 뒤\n")
    print(f"{'조합':<9}{'빌리는 법':<8}{'규칙':<20}{'30억 닿음':>8}{'20년 뒤 30억 이상':>13}{'가운데':>9}{'운 나쁜 10%':>9}{'넣은 돈보다 적음':>10}{'반토막':>7}{'강제 매도/100명':>11}")
    for r in a.itertuples():
        way = {"": "", "fund": "펀드", "futures": "선물", "QQQ + futures": "QQQ+선물"}.get(r.way, f"{r.rate:g}%")
        print(f"{r.portfolio:<9}{way:<8}{r.rule:<20}{r.reached:>10.1f}%{r.finished:>15.1f}%{r.median / 100:>10.1f}억{r.worst_tenth / 100:>9.1f}억{r.less_than_paid:>13.1f}%{r.halved:>8.0f}%{r.forced_sales_per_100:>11.1f}")
    print(f"\n표 {len(tables)}개: {manifest.lake.rel(OUT)}")
