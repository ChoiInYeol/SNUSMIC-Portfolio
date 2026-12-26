"""Operating profits as companies filed them, and the evening each was known.

OpenDART's bulk page has the income statements of every listed company, one zip per quarterly report. It gives no day of filing, so a
report counts from the first session after its legal deadline. The SEC's data.sec.gov has every figure with the day it was filed, and
every filing with the moment it was accepted. Both are asked once (`va research fetch`) and kept in cache/research/sources.

    fetch()       ask for what is not there yet
    korean()      one row for each company and quarter: the profit of the quarter alone, that of a year before, when it was known
    american()    the same from 10-Q and 10-K
    results()     American press releases of results (8-K, item 2.02) with the time they were accepted

A row that cannot be used stays in the table and says why.
"""
from __future__ import annotations

import csv
import datetime as dt
import functools
import json
import re
import time
import zipfile
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd

from verdict.prices.indices import load_kospi, load_sp500
from verdict.research import sources
from verdict.research.manifest import PLAN, SOURCES

DART, SEC, CIKS = SOURCES / "dart", SOURCES / "sec", PLAN.with_name("ciks.csv")
PAGE = "https://opendart.fss.or.kr/disclosureinfo/fnltt/dwld/main.do"
FACTS = "https://data.sec.gov/api/xbrl/companyconcept/CIK{:010d}/us-gaap/OperatingIncomeLoss.json"
FILED = "https://data.sec.gov/submissions/"
SINCE = "2016-01-01"


# ── Asking ───────────────────────────────────────────────────────────────────

def fetch() -> Iterator[str]:
    yield from _ask_dart()
    yield from _ask_sec()


def _ask_dart() -> Iterator[str]:
    """The page answers a browser and nothing else, so a browser presses each button once, one after the other."""
    from playwright.sync_api import sync_playwright
    DART.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_context(accept_downloads=True, locale="ko-KR").new_page()
        page.goto(PAGE, wait_until="networkidle", timeout=60_000)
        names = sorted(set(re.findall(r"\d{4}_[1-4]Q_PL_\d+\.zip", page.content())))
        lacking = [name for name in names if not any(DART.glob(f"{name[:10]}*.zip"))]
        yield f"OpenDART: {len(names)} income statement files, {len(lacking)} to fetch"
        for name in lacking:
            with page.expect_download(timeout=90_000) as got:
                page.evaluate("name => window.location.href = '/cmm/downloadFnlttZip.do?fl_nm=' + name", name)
            got.value.save_as(DART / f"{name}.part")
            (DART / f"{name}.part").rename(DART / name)
            yield f"  {name}"
            time.sleep(2)
        browser.close()


def ciks() -> dict[str, list[int]]:
    """A share's numbers at the SEC, the present one first and then those its company had before a change of its holding company. The SEC
    gives its list of tickers to no program, so ours was put together once, by its table or by the company's name, and stays beside the code."""
    with CIKS.open(encoding="utf-8") as fh:
        return {f"US_{row['ticker']}": [int(n) for n in row["cik"].split()] for row in csv.DictReader(fh)}


def _ask_sec() -> Iterator[str]:
    """Two at a time with a pause, some three questions a second; the SEC allows ten. Older filings come on further pages."""
    def one(cik: int) -> int:
        sources.get(FACTS.format(cik), f"sec/income/{cik}.json", pause=0.35)
        about = json.loads(sources.get(f"{FILED}CIK{cik:010d}.json", f"sec/filings/{cik}.json", pause=0.35) or "{}")
        for page in about.get("filings", {}).get("files", []):
            if page["filingTo"] >= SINCE:
                sources.get(FILED + page["name"], f"sec/filings/{page['name']}", pause=0.35)
        return cik
    numbers = sorted({n for own in ciks().values() for n in own})
    yield f"SEC: {len(numbers)} companies"
    with ThreadPoolExecutor(2) as pool:
        for k, _ in enumerate(pool.map(one, numbers), 1):
            if k % 50 == 0 or k == len(numbers):
                yield f"  {k}"


# ── Korea ────────────────────────────────────────────────────────────────────

ROW = re.compile(rb"^.*\t(?:dart_OperatingIncomeLoss|ifrs(?:-full)?_ProfitLossFromOperatingActivities)\t.*$", re.M)
QUARTER = {"1분기보고서": 1, "반기보고서": 2, "3분기보고서": 3, "사업보고서": 4}
DEADLINE = {1: 45, 2: 45, 3: 45, 4: 90}  # days after the period's end, by law
FINANCE = ("_금융기타", "_보험", "_은행", "_증권")
NO_GROUP, NO_YEAR_AGO, NOT_YET, TWO, SINCE_JANUARY, NO_NINE, OTHER_MONEY, SIGN = (
    "연결재무제표가 없음", "1년 전 분기 금액이 보고서에 없음", "1년 전 분기 금액이 그날까지 신고되지 않음", "한 보고서에 서로 다른 금액이 둘 이상", "누적 금액만 있음(금융업 양식)", "같은 해 3분기 보고서가 없어 4분기를 나눌 수 없음", "보고서마다 통화가 다름",
    "'영업손실'이라 적고 양수로 냄")


def dart_rows(path: Path) -> list[dict]:
    """The operating profit rows of one zip, as they stand. The file names inside and the text are in Korea's old code page."""
    out = []
    with zipfile.ZipFile(path) as z:
        for info in z.infolist():
            name = info.filename if info.flag_bits & 0x800 else info.filename.encode("cp437").decode("cp949", "replace")
            for line in ROW.findall(z.read(info)):
                c = [cell.strip() for cell in line.decode("cp949", "replace").split("\t")]
                kind, finance = QUARTER.get(c[8]), any(word in name for word in FINANCE)
                if kind is None or not re.fullmatch(r"\[\d{6}\]", c[1]):
                    continue  # a company that is not listed has no code
                cells = [int(v.replace(",", "")) if re.fullmatch(r"-?[\d,]+", v) else None for v in (*c[12:18], *[""] * 6)][:6]
                three, total, three_ago, total_ago = (None, cells[0], None, cells[1] if kind == 4 else None) if finance else (None, cells[1], None, cells[4]) if kind == 4 else cells[:4]
                out.append({"code": c[1][1:-1], "group": "연결" in name, "end": c[7], "quarter": kind, "money": c[9], "label": c[11], "finance": finance, "file": path.name,
                            "three": three, "total": total, "three_ago": three_ago, "total_ago": total_ago})
    return out


def quarters(rows: pd.DataFrame) -> pd.DataFrame:
    """From rows of reports to quarters alone. `now` and `before` in the money of the report; `why` says what keeps a quarter from being used."""
    amounts = ["three", "total", "three_ago", "total_ago"]
    rows = rows.drop_duplicates(["code", "group", "end", "quarter", "money", *amounts])
    own = rows[rows["group"]]
    one = own.drop_duplicates(["code", "end", "quarter"], keep=False).set_index(["code", "end", "quarter"])
    out = []
    for code, end, quarter in dict.fromkeys(zip(own["code"], own["end"], own["quarter"])):
        now = before = None
        if (code, end, quarter) not in one.index:
            why, about = TWO, {"file": "", "money": ""}
        else:
            about, why = one.loc[(code, end, quarter)], ""
            nine_end = f"{pd.Timestamp(end) - pd.offsets.MonthEnd(3):%Y-%m-%d}"
            if quarter == 4:
                nine = one.loc[(code, nine_end, 3)] if (code, nine_end, 3) in one.index else None
                if nine is None:
                    why = NO_NINE
                elif nine["money"] != about["money"]:
                    why = OTHER_MONEY
                else:
                    now, before = _less(about["total"], nine["total"]), _less(about["total_ago"], nine["total_ago"])
                    why = SINCE_JANUARY if before is None and nine["finance"] else ""
            else:
                now, before = (about["three"], about["three_ago"]) if quarter > 1 else (_first(about["three"], about["total"]), _first(about["three_ago"], about["total_ago"]))
                why = SINCE_JANUARY if about["finance"] else ""
            label = re.sub(r"[^가-힣]", "", about["label"])
            why = why or (NO_YEAR_AGO if now is None or before is None else SIGN if label == "영업손실" and now > 0 else "")
        out.append((code, end, quarter, now, before, about["money"], about["file"], why))
    alone = rows[~rows["group"]].drop_duplicates(["code", "end", "quarter"])
    known = set(zip(own["code"], own["end"], own["quarter"]))
    out += [(r.code, r.end, r.quarter, None, None, r.money, r.file, NO_GROUP) for r in alone.itertuples() if (r.code, r.end, r.quarter) not in known]
    return pd.DataFrame(out, columns=["code", "end", "quarter", "now", "before", "money", "file", "why"])


def _less(a, b): return None if pd.isna(a) or pd.isna(b) else a - b


def _first(a, b): return b if pd.isna(a) else a


def around(news: pd.Series, sessions: pd.DatetimeIndex) -> pd.DataFrame:
    """The last session before a day of news and the first one after it; none where that has not come yet."""
    after = sessions.searchsorted(news, side="right")
    return pd.DataFrame({"last": sessions[sessions.searchsorted(news) - 1], "known": sessions.append(pd.DatetimeIndex([pd.NaT]))[after]}, index=news.index)


def deadline(end: pd.Timestamp, quarter: int, sessions: pd.DatetimeIndex) -> pd.Timestamp:
    """The last day a report may be handed in, moved past weekends and holidays."""
    day = end + pd.Timedelta(days=DEADLINE[quarter])
    i = sessions.searchsorted(day)
    return sessions[i] if i < len(sessions) else day


@functools.cache
def korean() -> pd.DataFrame:
    """share, end, quarter, now, before, money, news (the deadline), last, known, file, why. Only after the deadline is every report
    surely out. The numbers are those the files hold today: a company that corrected a report later may show the corrected one, and
    the files do not say so."""
    rows = pd.DataFrame([row for path in sorted(DART.glob("*_PL_*.zip")) for row in dart_rows(path)])
    table, sessions = quarters(rows), load_kospi().index
    table["end"] = pd.to_datetime(table["end"])
    table["news"] = pd.to_datetime([deadline(end, quarter, sessions) for end, quarter in zip(table["end"], table["quarter"])])
    table = table.join(around(table["news"], sessions)).dropna(subset="known")
    return table.assign(share="KR_" + table["code"]).sort_values(["share", "known", "end"]).reset_index(drop=True)


# ── America ──────────────────────────────────────────────────────────────────

NEW_YORK, OPENS, CLOSES = ZoneInfo("America/New_York"), dt.time(9, 30), dt.time(16)
QUARTER_DAYS, YEAR_DAYS = (75, 125), (350, 380)  # 12 to 17 weeks, and a year of 52 or 53


def first_filed(answer: dict) -> pd.DataFrame:
    """start, end, value, filed, form: every period once, as it was first filed. Later filings repeat it, corrected or not."""
    facts = pd.DataFrame(max(answer["units"].values(), key=len)).dropna(subset="start")
    facts = facts.assign(start=pd.to_datetime(facts["start"]), end=pd.to_datetime(facts["end"]), filed=pd.to_datetime(facts["filed"]))
    return facts.sort_values(["filed", "accn"], kind="stable").drop_duplicates(["start", "end"])[["start", "end", "val", "filed", "form"]]


def alone(facts: pd.DataFrame) -> pd.DataFrame:
    """Quarters alone, as told or as one stretch since the year began less the shorter one, whichever was known first. A fourth quarter
    is usually the second kind: the year less nine months, known on the day the later of the two was filed."""
    days = (facts["end"] - facts["start"]).dt.days + 1
    told = facts[days.between(*QUARTER_DAYS)].assign(way="told")
    pairs = facts.merge(facts, on="start", suffixes=("", "_less"))
    pairs = pairs[(pairs["end"] - pairs["end_less"]).dt.days.between(*QUARTER_DAYS)]
    less = pd.DataFrame({"start": pairs["end_less"] + pd.Timedelta(days=1), "end": pairs["end"], "val": pairs["val"] - pairs["val_less"],
                         "filed": pairs[["filed", "filed_less"]].max(axis=1), "form": pairs["form"], "way": "less"})
    return pd.concat([told, less]).sort_values(["end", "filed", "way"], ascending=[True, True, False], kind="stable").drop_duplicates("end").reset_index(drop=True)


def year_before(quarters: pd.DataFrame) -> pd.DataFrame:
    """Each quarter with the one that ended a year earlier, both as first filed. One that was first told only later, in a recast or
    under a new tag, was not known on the day of the present one and is not used."""
    ends = quarters.set_index("end")
    out = []
    for q in quarters.itertuples():
        near = [end for end in ends.index if YEAR_DAYS[0] <= (q.end - end).days <= YEAR_DAYS[1]]
        ago = min(near, key=lambda end: abs((q.end - end).days - 364)) if near else None
        why = NO_YEAR_AGO if not near else NOT_YET if ends["filed"][ago] > q.filed else ""
        out.append((q.end, q.val, None if why else ends["val"][ago], q.filed, q.form, q.way, why))
    return pd.DataFrame(out, columns=["end", "now", "before", "news", "form", "way", "why"])


@functools.cache
def american() -> pd.DataFrame:
    """share, end, now, before, news (the day of filing), last, known, form, way, why."""
    out = []
    for share, numbers in ciks().items():
        answers = [json.loads(path.read_bytes()) for n in numbers if (path := SEC / "income" / f"{n}.json").exists()]
        if answers:
            facts = pd.concat([first_filed(a) for a in answers]).sort_values("filed", kind="stable").drop_duplicates(["start", "end"])
            out += year_before(alone(facts)).assign(share=share).to_dict("records")
    table = pd.DataFrame(out)
    table = table[table["news"] >= SINCE].reset_index(drop=True)
    table = table.join(around(table["news"], load_sp500().index)).dropna(subset="known")
    return table.sort_values(["share", "known", "end"]).reset_index(drop=True)


def _filings(number: int) -> Iterator[dict]:
    """The columns of a company's list of filings, page by page."""
    about = json.loads((SEC / "filings" / f"{number}.json").read_bytes())
    yield about["filings"]["recent"]
    for page in about["filings"]["files"]:
        if (path := SEC / "filings" / page["name"]).exists():
            yield json.loads(path.read_bytes())


def clock(accepted: dt.datetime, sessions: pd.DatetimeIndex) -> tuple[pd.Timestamp, pd.Timestamp] | None:
    """For news at this moment in New York: the last close before it, and the first close after a whole session with it."""
    day = pd.Timestamp(accepted.date())
    i = int(sessions.searchsorted(day))
    open_day = i < len(sessions) and sessions[i] == day
    last = i if open_day and accepted.time() >= CLOSES else i - 1
    whole = i if not open_day or accepted.time() < OPENS else i + 1
    return (sessions[last], sessions[whole]) if last >= 0 and whole < len(sessions) else None


@functools.cache
def results() -> pd.DataFrame:
    """share, accepted (New York's clock), last, known: each 8-K that brings results of operations (item 2.02)."""
    out, sessions = [], load_sp500().index
    for share, numbers in ciks().items():
        for number in numbers:
            for page in _filings(number):
                for form, items, moment in zip(page["form"], page["items"], page["acceptanceDateTime"]):
                    if form == "8-K" and "2.02" in items.split(",") and moment >= SINCE:
                        accepted = dt.datetime.fromisoformat(moment.replace("Z", "+00:00")).astimezone(NEW_YORK)
                        if days := clock(accepted, sessions):
                            out.append((share, accepted.replace(tzinfo=None), *days))
    return pd.DataFrame(out, columns=["share", "accepted", "last", "known"]).drop_duplicates().sort_values(["share", "accepted"]).reset_index(drop=True)


def forms(share: str) -> set[str]:
    """What kinds of papers the company behind a share has handed in lately; none if it has no number."""
    return {form for number in ciks().get(share, []) for page in _filings(number) for form in page["form"]}
