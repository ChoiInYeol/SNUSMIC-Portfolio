"""Forecasts and results from files their owner exported: what they must look like, and what was known on each evening.

    uv run va research input templates DIR     # empty files, a made-up example and a guide for Excel
    uv run va research input check FILE ...    # what can be used, and why the rest cannot; prints counts and row numbers, never values

No source open to this project keeps the forecasts of the past (docs/RESEARCH.md), so A1 and A2 wait for such files; with them
`uv run va research earnings FILE ...` runs both at once. A provider's averages answer other questions, for their window and brokers are
its own: they run as A1V and A2V. Four days are kept apart: the quarter's end, the day a broker or a company spoke, the moment a customer
of the provider could see it, and the day the file was made. Nothing is guessed: a row that does not say its unit, its time zone or
whether it is consolidated is refused, with the reason.
"""
from __future__ import annotations

import csv
import datetime as dt
import io
import re
import zipfile
from collections.abc import Iterator
from pathlib import Path
from xml.etree import ElementTree
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

from verdict import lake
from verdict.prices.indices import load_kospi
from verdict.research import filings
from verdict.research.manifest import OUT

SEOUL, CLOSE, EVENING = ZoneInfo("Asia/Seoul"), dt.time(15, 30), dt.time(19)
FRESH, BROKERS, EARLIER = 90, 3, 21  # days a forecast stays valid, brokers it takes, sessions between two looks
APART = 50  # times: a result so far from its forecasts is a slip of units until someone has looked
NEVER = pd.Timestamp("2200-01-01", tz=SEOUL)

# ── What a file must say ─────────────────────────────────────────────────────

SCALES = {"원": 1, "천원": 10**3, "백만원": 10**6, "억원": 10**8, "KRW": 1, "thousand KRW": 10**3, "million KRW": 10**6}
CHOICES = {"market": ("KR",), "period_type": ("quarter", "ytd", "year"), "scope": ("consolidated", "separate"), "currency": ("KRW",), "status": ("active", "withdrawn"),
           "vintage_status": ("point_in_time", "reconstructed"), "precision": ("time", "date"), "release_type": ("preliminary", "periodic", "correction")}
KEYS = {
    "issuer_id": ("회사를 가리키는 번호. 종목코드가 다른 회사로 넘어가도 바뀌지 않는 것", "C-0001"),
    "security_code": ("종목코드 여섯 자리. 앞의 0이 지워지지 않게 셀 서식을 '텍스트'로", "000001"),
    "market": ("KR", "KR"),
    "period_end": ("실적 기간의 마지막 날", "2025-09-30"),
    "fiscal_quarter": ("회계연도와 분기", "2025Q3"),
    "period_type": ("quarter 분기만 / ytd 연초부터 누적 / year 연간", "quarter"),
    "scope": ("consolidated 연결 / separate 별도", "consolidated"),
    "metric": ("operating_profit 영업이익. 다른 항목은 읽기만 하고 쓰지 않음", "operating_profit"),
    "currency": ("KRW", "KRW"),
    "scale": ("금액 단위: 원 / 천원 / 백만원 / 억원", "억원")}
ABOUT = {
    "provenance": ("어디서 받았는지: 제공사, 상품, 화면이나 파일 이름", "가상 예시"),
    "ingested_at": ("파일을 내려받은 시각", "2026-01-05T09:00:00+09:00"),
    "usage_scope": ("계약에서 허용한 쓰임", "개인 연구, 재배포 금지")}
RECORDS = {
    "forecast": KEYS | {
        "broker_id": ("추정한 증권사", "가상증권A"),
        "estimate": ("추정치. 철회한 행은 비워 둠", "120"),
        "published_at": ("증권사가 발표한 때. 시각을 모르면 날짜만", "2025-09-01T08:10:00+09:00"),
        "vendor_available_at": ("제공사 고객이 볼 수 있게 된 때. 모르면 비워 둠", ""),
        "revision_id": ("같은 날 여러 번 냈을 때의 순서", "1"),
        "status": ("active 유효 / withdrawn 철회", "active")} | ABOUT,
    "consensus": KEYS | {
        "consensus_asof": ("평균을 낸 기준일", "2025-10-13"),
        "available_at": ("그 평균을 볼 수 있게 된 때", "2025-10-13T23:00:00+09:00"),
        "mean": ("평균", "118"),
        "median": ("중앙값. 없으면 비워 둠", ""),
        "n_brokers": ("추정한 증권사 수", "5"),
        "window": ("며칠 안의 추정치를 모았는지", "90"),
        "aggregation_method": ("모은 방법", "증권사별 최근 추정치의 평균"),
        "vintage_status": ("point_in_time 그날 보관한 값 / reconstructed 나중에 다시 만든 값", "point_in_time")} | ABOUT,
    "result": KEYS | {
        "actual": ("발표한 금액", "131"),
        "first_published_at": ("회사가 발표한 때. 시각을 모르면 날짜만", "2025-10-14T08:40:00+09:00"),
        "available_at": ("제공사 고객이 볼 수 있게 된 때. 모르면 비워 둠", ""),
        "precision": ("time 시각까지 앎 / date 날짜만 앎", "time"),
        "filing_id": ("공시 번호", "F-1"),
        "original_id": ("정정이면 처음 공시의 번호, 아니면 비워 둠", ""),
        "release_type": ("preliminary 잠정실적 / periodic 정기보고서 / correction 정정", "preliminary"),
        "revision_id": ("몇 번째 정정인지", "0")} | ABOUT}
MUST = {"forecast": ("broker_id", "published_at", "status"), "consensus": ("consensus_asof", "available_at", "mean", "n_brokers", "aggregation_method", "vintage_status"),
        "result": ("actual", "first_published_at", "precision", "filing_id", "release_type")}
AMOUNTS, MOMENTS = ("estimate", "mean", "median", "actual"), ("published_at", "vendor_available_at", "available_at", "first_published_at")


# ── Reading a sheet ──────────────────────────────────────────────────────────

def rows_of(path: Path) -> tuple[list[str], list[tuple[int, dict[str, str]]]]:
    """The names in the first row, then each row's number as a spreadsheet shows it and its cells by name. Every cell is text."""
    if path.suffix.lower() == ".xlsx":
        sheet = _xlsx(path)
    else:
        body = path.read_bytes()
        try:
            text = body.decode("utf-8-sig")
        except UnicodeDecodeError:
            text = body.decode("cp949")  # what Excel in Korea writes
        sheet = list(enumerate(csv.reader(io.StringIO(text)), 1))
    names = [cell.strip() for cell in sheet[0][1]] if sheet else []
    return names, [(number, dict(zip(names, [cell.strip() for cell in cells] + [""] * len(names)))) for number, cells in sheet[1:] if any(cell.strip() for cell in cells)]


def _xlsx(path: Path) -> list[tuple[int, list[str]]]:
    """The first sheet of a workbook. A number keeps the digits the file holds, so a code typed as a number has lost its zeros."""
    main, link = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}", "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
    with zipfile.ZipFile(path) as z:
        first = ElementTree.fromstring(z.read("xl/workbook.xml")).find(f"{main}sheets/{main}sheet").get(f"{link}id")
        target = next(r.get("Target") for r in ElementTree.fromstring(z.read("xl/_rels/workbook.xml.rels")) if r.get("Id") == first)
        shared = [] if "xl/sharedStrings.xml" not in z.namelist() else ["".join(t.text or "" for t in s.iter(f"{main}t")) for s in ElementTree.fromstring(z.read("xl/sharedStrings.xml")).iter(f"{main}si")]
        sheet = ElementTree.fromstring(z.read(target.lstrip("/") if target.startswith("/") else f"xl/{target}"))
    out = []
    for number, row in enumerate(sheet.iter(f"{main}row"), 1):
        cells: list[str] = []
        for c in row.iter(f"{main}c"):
            place = 0
            for letter in re.match(r"[A-Z]*", c.get("r", ""))[0]:
                place = 26 * place + ord(letter) - 64
            place = place or len(cells) + 1
            value = c.findtext(f"{main}v") or ""
            if c.get("t") == "s":
                value = shared[int(value)]
            elif c.get("t") == "inlineStr":
                value = "".join(t.text or "" for t in c.iter(f"{main}t"))
            cells += [""] * (place - 1 - len(cells)) + [value]
        out.append((int(row.get("r", number)), cells))
    return out


def moment(text: str) -> pd.Timestamp | dt.date:
    """A time with its zone, or a day alone. Excel keeps days as numbers, counted from the end of 1899."""
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}|\d{8}", text):
        return dt.date.fromisoformat(text)
    if re.fullmatch(r"\d{5}(\.0+)?", text):
        return dt.date(1899, 12, 30) + dt.timedelta(days=int(float(text)))
    try:
        when = dt.datetime.fromisoformat(text)
    except ValueError:
        raise ValueError(f"날짜나 시각으로 읽을 수 없음: 2025-10-14 또는 2025-10-14T08:40:00+09:00처럼 적어야 함{' (엑셀이 숫자로 바꾼 시각)' if re.fullmatch(r'[0-9.]+', text) else ''}") from None
    if when.tzinfo is None:
        raise ValueError("시각에 시간대가 없음: 한국 시각이면 끝에 +09:00")
    return pd.Timestamp(when).tz_convert(SEOUL)


def seen_at(when: pd.Timestamp | dt.date, sessions: pd.DatetimeIndex) -> pd.Timestamp:
    """When something could be known. A day without a time counts from the close of the next session."""
    if isinstance(when, pd.Timestamp):
        return when
    after = sessions.searchsorted(pd.Timestamp(when), side="right")
    return at(sessions[after], CLOSE) if after < len(sessions) else NEVER


def at(day: pd.Timestamp, clock: dt.time) -> pd.Timestamp:
    return pd.Timestamp(dt.datetime.combine(day.date(), clock, SEOUL))


# ── What can be used, and why the rest cannot ────────────────────────────────

def check(*paths: Path) -> tuple[dict[str, pd.DataFrame], pd.DataFrame]:
    """The rows that can be used, by kind of record, and the others: file, row, why. Together they are every row of the files."""
    sessions, found, bad = load_kospi().index, {}, []
    for path in paths:
        names, rows = rows_of(path)
        kind = min(RECORDS, key=lambda k: len(set(RECORDS[k]) - set(names)))
        if lacking := [name for name in RECORDS[kind] if name not in names]:
            raise ValueError(f"{path.name}: 양식과 맞지 않습니다. {kind} 양식이라면 빠진 열: {', '.join(lacking)}")
        for number, cells in rows:
            try:
                found.setdefault(kind, []).append({"file": path.name, "row": number, **_understood(kind, cells, sessions)})
            except ValueError as problem:
                bad.append((path.name, number, str(problem)))
    tables = {kind: pd.DataFrame(rows) for kind, rows in found.items() if rows}
    for kind, table in tables.items():
        for why, wrong in _against_each_other(kind, table):
            bad += [(file, number, why) for file, number in table.loc[wrong, ["file", "row"]].itertuples(index=False)]
            table = table[~wrong]
        tables[kind] = table.reset_index(drop=True)
    return tables, pd.DataFrame(bad, columns=["file", "row", "why"]).sort_values(["file", "row"], ignore_index=True)


def _understood(kind: str, cells: dict[str, str], sessions: pd.DatetimeIndex) -> dict:
    """One row in won and in Seoul's time, or a ValueError that says what is wrong with it."""
    for name in (*KEYS, *MUST[kind], *ABOUT):
        if not cells[name]:
            raise ValueError(f"{name}이 비어 있음")
    for name, allowed in CHOICES.items():
        if cells.get(name) and cells[name] not in allowed:
            raise ValueError(f"{name}에 쓸 수 있는 값은 {', '.join(allowed)}")
    if not re.fullmatch(r"[0-9][0-9A-Z]{5}", cells["security_code"]):
        raise ValueError("종목코드가 여섯 자리가 아님: 엑셀이 앞의 0을 지웠으면 셀 서식을 텍스트로 바꿔 다시 적어야 함")
    if cells["scale"] not in SCALES:
        raise ValueError(f"금액 단위를 알 수 없음: {', '.join(list(SCALES)[:4])} 가운데 하나")
    end, quarter = moment(cells["period_end"]), re.fullmatch(r"(\d{4})Q([1-4])", cells["fiscal_quarter"])
    if isinstance(end, pd.Timestamp) or (end + dt.timedelta(days=1)).day != 1:
        raise ValueError("period_end는 달의 마지막 날이어야 함")
    if not quarter:
        raise ValueError("fiscal_quarter는 2025Q3처럼 적어야 함")
    out = {"issuer": cells["issuer_id"], "share": f"{cells['market']}_{cells['security_code']}", "end": pd.Timestamp(end), "quarter": cells["fiscal_quarter"], "period": cells["period_type"],
           "scope": cells["scope"], "metric": cells["metric"], "source": cells["provenance"], "use": cells["usage_scope"]}
    for name in AMOUNTS:
        if cells.get(name):
            try:
                out[name] = float(cells[name].replace(",", "")) * SCALES[cells["scale"]]
            except ValueError:
                raise ValueError(f"{name}이 숫자가 아님") from None
    said = {name: moment(cells[name]) for name in MOMENTS if cells.get(name)}
    first = said.get("published_at", said.get("first_published_at", said.get("available_at")))
    spoke = _day(moment(cells["consensus_asof"]) if kind == "consensus" else first)
    out |= {"spoke": spoke, "timed": isinstance(first, pd.Timestamp), "order": seen_at(first, sessions), "seen": max(seen_at(when, sessions) for when in said.values())}  # a later moment that is proven counts
    if _day(moment(cells["ingested_at"])) < spoke or _day(first) < spoke:
        raise ValueError("알려지거나 내려받은 날이 발표일이나 기준일보다 이름")
    if kind == "forecast" and (cells["status"] == "active") != ("estimate" in out):
        raise ValueError("유효한 추정치에는 금액이 있어야 하고, 철회한 행에는 없어야 함")
    if kind == "result" and out["timed"] != (cells["precision"] == "time"):
        raise ValueError("precision과 first_published_at의 적은 방식이 다름")
    if kind == "result" and (cells["release_type"] == "correction") != bool(cells["original_id"]):
        raise ValueError("정정(correction)이면 original_id가 있어야 하고, 아니면 비어 있어야 함")
    if kind == "consensus":
        if not cells["n_brokers"].isdigit():
            raise ValueError("n_brokers가 정수가 아님")
        out |= {"brokers": int(cells["n_brokers"]), "middle": out.get("median", out["mean"])}
    rest = {"forecast": ("broker_id", "revision_id", "status"), "consensus": ("window", "aggregation_method", "vintage_status"), "result": ("filing_id", "original_id", "release_type", "revision_id")}[kind]
    return out | {name: cells[name] for name in rest}


def _day(when: pd.Timestamp | dt.date) -> pd.Timestamp:
    return pd.Timestamp(when.date() if isinstance(when, pd.Timestamp) else when)


def _against_each_other(kind: str, table: pd.DataFrame) -> Iterator[tuple[str, pd.Series]]:
    """Rows that are each in order and cannot stand together: why, and which. Each question is asked of what the ones before it left."""
    if (table.groupby("share")["issuer"].nunique() > 1).any():  # a code may pass to another company, but not back and forth
        spans = table.groupby(["share", "issuer"])["end"].agg(["min", "max"]).reset_index().sort_values(["share", "min"])
        wrong = table["share"].isin(spans.loc[spans["min"] <= spans.groupby("share")["max"].shift(1), "share"])
        yield "같은 기간에 한 종목코드가 두 회사(issuer_id)를 가리킴", wrong
        table = table[~wrong]
    quarter = ["share", "end", "period", "scope", "metric"]
    same = quarter + {"forecast": ["broker_id", "order", "revision_id"], "consensus": ["seen", "aggregation_method", "window"], "result": ["filing_id", "revision_id"]}[kind]
    said = [*same, *(name for name in (*AMOUNTS, "status") if name in table)]
    yield "똑같은 행이 앞에 있음", (wrong := table.duplicated(said))
    table = table[~wrong]
    yield "같은 발표에 서로 다른 금액이 있음", (wrong := table.duplicated(same, keep=False))
    table = table[~wrong]
    if kind == "forecast":
        yield "같은 날 낸 추정치 가운데 시각을 모르는 것이 있어 앞뒤를 알 수 없음", (wrong := table.groupby([*quarter, "broker_id", "spoke"])["timed"].transform("nunique") > 1)
        table = table[~wrong]
    if kind == "result":
        filed = set(zip(table["share"], table["end"], table["filing_id"]))
        yield "정정이 가리키는 처음 공시가 파일에 없음", (wrong := pd.Series([bool(o) and (s, e, o) not in filed for s, e, o in zip(table["share"], table["end"], table["original_id"])], index=table.index, dtype=bool))
        table = table[~wrong]
    yield "분기 이름과 기간의 끝이 서로 맞지 않음", (table.groupby(["share", "end"])["quarter"].transform("nunique") > 1) | (table.groupby(["share", "quarter"])["end"].transform("nunique") > 1)


# ── What was known ───────────────────────────────────────────────────────────

TOO_FEW, NO_FORECAST, NO_AVERAGE, REMADE, OTHER_BASIS, UNITS, LATER, NOT_BOTH = (
    f"유효한 추정치가 {BROKERS}곳 미만", "이 분기의 추정치가 없음", f"그때까지 나온 {FRESH}일 안의 평균이 없음", "나중에 다시 만든 평균", "추정치가 연결 분기 영업이익이 아님",
    f"발표 금액이 추정치의 {APART}배를 넘어 단위를 확인해야 함", "아직 거래할 수 있는 날이 오지 않음", f"지금과 {EARLIER}거래일 전을 견줄 수 있는 추정치가 모자람")


def usable(table: pd.DataFrame) -> pd.DataFrame:
    """Operating profit of a quarter alone, consolidated. Sums since January, whole years and separate accounts are other things."""
    return table[(table["metric"] == "operating_profit") & (table["period"] == "quarter") & (table["scope"] == "consolidated")]


def _quarters(table: pd.DataFrame) -> dict[tuple[str, pd.Timestamp], pd.DataFrame]:
    """What was said of each company's quarter, oldest first."""
    turn = table["revision_id"].str.zfill(12) if "revision_id" in table else ""
    return dict(iter(usable(table.assign(turn=turn)).sort_values(["order", "turn"], kind="stable").groupby(["share", "end"])))


def forecasts_at(own: pd.DataFrame, cutoff: pd.Timestamp) -> tuple[pd.Series, int, str]:
    """Each broker's forecast as known at `cutoff`, their number, and why they are not enough. A broker's latest word is taken first: if
    that withdrew the forecast or is older than 90 days, the broker has none, whatever it said before."""
    last = own[own["seen"] <= cutoff].drop_duplicates("broker_id", keep="last")
    last = last[(last["spoke"] >= _day(cutoff) - pd.Timedelta(days=FRESH)) & (last["status"] == "active")]
    return last.set_index("broker_id")["estimate"], len(last), "" if len(last) >= BROKERS else TOO_FEW


def averages_at(own: pd.DataFrame, cutoff: pd.Timestamp) -> tuple[pd.Series, int, str]:
    """The provider's newest average known at `cutoff`: only one kept from its own day, of three brokers or more."""
    last = own[(own["seen"] <= cutoff) & (own["spoke"] >= _day(cutoff) - pd.Timedelta(days=FRESH))].tail(1)
    why = NO_AVERAGE if last.empty else REMADE if last["vintage_status"].iat[0] != "point_in_time" else TOO_FEW if last["brokers"].iat[0] < BROKERS else ""
    last = last.iloc[:0] if why else last
    return last.set_index("aggregation_method")["middle"], int(last["brokers"].sum()), why


LOOK = {"forecast": (forecasts_at, BROKERS), "consensus": (averages_at, 1)}  # what was known, and how many voices two looks must share


def first_results(results: pd.DataFrame, sessions: pd.DatetimeIndex) -> pd.DataFrame:
    """The first figure of each quarter, never a correction: with the last close before it and the first evening that knows it."""
    first = usable(results)
    first = first[first["release_type"] != "correction"].sort_values(["seen", "order"], kind="stable").drop_duplicates(["share", "end"])
    before = np.where(first["timed"] & (first["order"].dt.time >= CLOSE), sessions.searchsorted(first["spoke"], side="right"), sessions.searchsorted(first["spoke"])) - 1
    seen = first["seen"].dt.tz_localize(None)
    evening = np.where(seen.dt.time <= EVENING, sessions.searchsorted(seen.dt.normalize()), sessions.searchsorted(seen.dt.normalize(), side="right"))
    return first.assign(last=sessions[before], known=sessions.append(pd.DatetimeIndex([pd.NaT]))[evening])


def surprise(kind: str, told: pd.DataFrame, results: pd.DataFrame, worth: pd.DataFrame | None = None, sessions: pd.DatetimeIndex | None = None) -> pd.DataFrame:
    """A1 (A1V with averages) before its condition on the high: did the first figure beat the middle forecast known at the last close
    before it?"""
    sessions, by, others, out = load_kospi().index if sessions is None else sessions, _quarters(told), set(zip(told["share"], told["end"])), []
    for r in first_results(results, sessions).itertuples():
        own, n, why = LOOK[kind][0](by[r.share, r.end], at(r.last, CLOSE)) if (r.share, r.end) in by else (pd.Series(dtype=float), 0, OTHER_BASIS if (r.share, r.end) in others else NO_FORECAST)
        middle = float(own.median()) if len(own) else np.nan
        why = LATER if pd.isna(r.known) else why or (UNITS if abs(r.actual) > APART * abs(middle) else "")
        out.append((r.share, r.end, r.last, r.known, np.nan if why else float(r.actual > middle), why, n, _over(r.actual - middle, worth, r.share, r.last)))
    return pd.DataFrame(out, columns=["share", "end", "last", "known", "good", "why", "brokers", "gap over worth %"])


def revision(kind: str, told: pd.DataFrame, results: pd.DataFrame, asked: dict[pd.Timestamp, set[str]], worth: pd.DataFrame | None = None, sessions: pd.DatetimeIndex | None = None) -> pd.DataFrame:
    """A2 (A2V with averages) for the shares asked about on each evening: the nearest quarter not yet reported, and how those who spoke of
    it both now and 21 sessions ago changed their minds. The same quarter at both looks, over a year's end too. Every question has a
    row, so that no older answer stands in for one that cannot be given."""
    sessions, (look, least), quarters, out = load_kospi().index if sessions is None else sessions, LOOK[kind], {}, []
    reported = {(r.share, r.end): r.seen for r in first_results(results, sessions).itertuples()}
    for (share, end), own in _quarters(told).items():  # by the end of the quarter, the nearest first
        quarters.setdefault(share, []).append((end, filings.deadline(end, int(own["quarter"].iat[0][-1]), sessions), own))
    for day, shares in asked.items():
        now, then = at(day, EVENING), at(sessions[max(sessions.searchsorted(day) - EARLIER, 0)], EVENING)
        for share in sorted(shares):
            answer = (np.nan, NOT_BOTH, pd.NaT, 0, np.nan, 0, np.nan)
            for end, late, own in quarters.get(share, []):
                if reported.get((share, end), NEVER) <= now or late < day:  # after its deadline a quarter is reported, whether the file has the figure or not
                    continue
                (a, more, _), (b, fewer, _) = look(own, now), look(own, then)
                if len(both := a.index.intersection(b.index)) >= least:
                    change = a[both] - b[both]
                    answer = (float(change.median() > 0), "", end, len(both), float(np.sign(change).mean()), more - fewer, _over(float(change.median()), worth, share, day))
                    break
            out.append((share, day, day, day, *answer))
    return pd.DataFrame(out, columns=["share", "end", "last", "known", "good", "why", "about", "voices", "breadth", "brokers more", "gap over worth %"])


def _over(gap: float, worth: pd.DataFrame | None, share: str, day: pd.Timestamp) -> float:
    """% of the company's market value at that close; beside the sign, never instead of it."""
    if worth is None or share[3:] not in worth or not np.isfinite(gap):
        return np.nan
    known = worth[share[3:]][:day].dropna()
    return 100 * gap / float(known.iloc[-1]) if len(known) else np.nan


def events(paths: list[str], held: dict[pd.Timestamp, set[str]]) -> dict[str, pd.DataFrame]:
    """What tilt.py can test with these files. `held`: the shares A2 is asked about on each deciding evening."""
    from verdict.prices import marcap
    tables, _ = check(*map(Path, paths))
    if "result" not in tables or len(tables) < 2:
        raise SystemExit("발표된 실적(result) 파일과 추정치(forecast나 consensus) 파일이 함께 있어야 합니다")
    if "consensus" in tables and len(tables["consensus"].drop_duplicates(["aggregation_method", "window"])) > 1:
        raise SystemExit("평균을 만든 방법이나 기간이 여러 가지입니다. 한 가지씩 나누어 실행하세요")
    worth, out = marcap.worth(load_kospi().index), {}
    for kind, mark in (("forecast", ""), ("consensus", "V")):
        if kind in tables:
            out |= {f"A1{mark}-KR": surprise(kind, tables[kind], tables["result"], worth), f"A2{mark}-KR": revision(kind, tables[kind], tables["result"], held, worth)}
    return out


# ── For the owner of a file ──────────────────────────────────────────────────

def templates(folder: Path) -> list[Path]:
    """Three empty files, the same three filled with made-up companies, and what each column means."""
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "example").mkdir(exist_ok=True)
    written = []
    for kind, fields in RECORDS.items():
        for path, rows in ((folder / f"{kind}.csv", []), (folder / "example" / f"{kind}.csv", example()[kind])):
            with path.open("w", encoding="utf-8-sig", newline="") as fh:
                out = csv.DictWriter(fh, list(fields))
                out.writeheader()
                out.writerows(rows)
            written.append(path)
    (folder / "GUIDE.md").write_text(guide(), encoding="utf-8")
    return [*written, folder / "GUIDE.md"]


def example() -> dict[str, list[dict[str, str]]]:
    """Two companies that do not exist. The first beats its middle forecast after one broker withdrew, and is corrected later."""
    base = {kind: {name: sample for name, (_, sample) in fields.items()} for kind, fields in RECORDS.items()}
    second = {"issuer_id": "C-0002", "security_code": "000002"}

    def said(broker: str, estimate: str, when: str, **change: str) -> dict[str, str]:
        return base["forecast"] | {"broker_id": f"가상증권{broker}", "estimate": estimate, "published_at": when} | change
    return {
        "forecast": [
            said("A", "110", "2025-08-20T08:05:00+09:00"), said("B", "118", "2025-08-25"), said("C", "12100", "2025-08-26T07:50:00+09:00", scale="백만원"),
            said("A", "120", "2025-10-01T08:10:00+09:00"), said("B", "125", "2025-09-15"), said("C", "12800", "2025-09-22T07:50:00+09:00", scale="백만원"),
            said("D", "150", "2025-09-03T08:00:00+09:00"), said("D", "", "2025-10-10T08:00:00+09:00", status="withdrawn"), said("E", "90", "2025-05-02"),
            *(said(broker, estimate, "2025-10-20", **second) for broker, estimate in (("A", "42"), ("B", "45")))],
        "consensus": [base["consensus"], base["consensus"] | second | {"mean": "43.5", "n_brokers": "2"}],
        "result": [base["result"], base["result"] | {"actual": "129", "first_published_at": "2025-11-14", "precision": "date", "filing_id": "F-2", "original_id": "F-1", "release_type": "correction", "revision_id": "1"},
                   base["result"] | second | {"actual": "39", "first_published_at": "2025-11-05T15:45:00+09:00", "filing_id": "F-3"}]}


def guide() -> str:
    head = """# 실적 추정치와 발표 실적 파일 만들기

파일은 세 가지입니다. 엑셀에서 채워 CSV나 XLSX(첫 번째 시트)로 저장하면 됩니다. 첫 줄의 열 이름은 바꾸지 않습니다.

- `forecast`: 증권사 한 곳이 한 분기를 추정한 것 한 줄. 고치거나 철회할 때마다 새 줄로 적고 앞의 줄은 지우지 않습니다.
- `consensus`: 제공사가 만든 평균 한 줄. 증권사별 추정치가 없을 때만 쓰며, 결과도 따로 보여 줍니다.
- `result`: 회사가 발표한 실적 한 줄. 잠정실적이 먼저이고, 정정은 새 줄로 적습니다.

꼭 지킬 것
1. 종목코드 열의 셀 서식을 먼저 '텍스트'로 바꿉니다. 그러지 않으면 005930이 5930이 되고, 그 줄은 쓰지 않습니다.
2. 시각에는 시간대를 적습니다. 한국 시각이면 `2025-10-14T08:40:00+09:00`입니다. 시각을 모르면 `2025-10-14`처럼 날짜만 적습니다. 이때는 다음 거래일 장 마감부터 알려진 것으로 봅니다.
3. 금액 단위를 적습니다. 한 파일에 억원과 백만원이 섞여 있어도 줄마다 맞게 적으면 됩니다.
4. 분기만의 금액, 연초부터의 누적, 연간은 서로 다른 것입니다. 계산해 바꾸지 말고 있는 그대로 적습니다. 판정에는 연결 기준 분기 영업이익만 씁니다.
5. 모르는 칸은 비워 둡니다. 0을 넣지 않습니다.
6. 파일은 저장소 밖에 둡니다. 유료 자료의 숫자는 화면, 깃, 사이트로 옮기지 않습니다.

QuantiWise처럼 날짜가 가로나 세로로 펼쳐진 표는 그대로 읽지 않습니다. 화면마다 열 이름과 기준이 달라 잘못 읽을 수 있기 때문입니다. 엑셀의 [데이터 > 표에서 가져오기]에서 날짜나 증권사 열을 고르고 [열 피벗 해제]를 누르면 한 줄에 하나씩인 표가 됩니다.
그다음 아래 이름으로 열을 바꿉니다. '그날 보관한 값'인지 '지금 다시 계산한 과거 값'인지는 제공사에 확인해 `vintage_status`에 적습니다. 과거 날짜로 조회했다는 것만으로는 그날의 값이라고 할 수 없습니다.

확인: `uv run va research input check 파일이름`. 쓸 수 없는 줄은 줄 번호와 이유가 나옵니다.
"""
    parts = [f"\n## {kind}\n\n| 열 | 뜻 | 예 |\n|---|---|---|\n" + "\n".join(f"| `{name}` | {meaning} | {sample or '(비워 둠)'} |" for name, (meaning, sample) in fields.items()) + "\n" for kind, fields in RECORDS.items()]
    return head + "".join(parts)


def main(argv: list[str]) -> int:
    if argv[:1] == ["templates"] and len(argv) == 2:
        for path in templates(Path(argv[1])):
            print(path)
        return 0
    if argv[:1] != ["check"] or len(argv) < 2:
        print(__doc__)
        return 2
    paths = [Path(name) for name in argv[1:]]
    try:
        tables, refused = check(*paths)
    except (ValueError, OSError, KeyError, zipfile.BadZipFile, ElementTree.ParseError) as problem:
        print(f"읽을 수 없습니다: {problem}")
        return 1
    print(f"{len(refused) + sum(map(len, tables.values()))}줄 가운데 {sum(map(len, tables.values()))}줄을 읽었습니다")
    for (file, why), own in refused.groupby(["file", "why"]):
        print(f"  {file} {len(own)}줄 제외: {why} (줄 {', '.join(map(str, own['row'].head(8)))}{' …' if len(own) > 8 else ''})")
    for kind, table in tables.items():
        print(f"{kind}: 종목 {table['share'].nunique()}개, 분기 {table['end'].nunique()}개({table['end'].min():%Y-%m}~{table['end'].max():%Y-%m}), 판정에 쓰는 연결 분기 영업이익 {len(usable(table))}줄, 다른 기준이나 항목 {len(table) - len(usable(table))}줄")
    for kind, mark in (("forecast", ""), ("consensus", "V")):
        if kind not in tables or "result" not in tables:
            continue
        table, days = tables[kind], load_kospi().index
        months = days[(days >= table["spoke"].min()) & (days <= max(table["spoke"].max(), tables["result"]["spoke"].max()))].to_series().groupby(lambda day: (day.year, day.month)).last()
        for name, asked, found in ((f"A1{mark}", "첫 발표", surprise(kind, table, tables["result"])), (f"A2{mark}", "월말마다 물은 종목", revision(kind, table, tables["result"], dict.fromkeys(months, set(table["share"]))))):
            print(f"{name}: {asked} {len(found)}건 가운데 {int((found['why'] == '').sum())}건을 판정할 수 있습니다" + "".join(f"\n  {n}건 제외: {why}" for why, n in found.loc[found["why"] != "", "why"].value_counts().items()))
    out = OUT / "input" / "refused.csv"
    out.parent.mkdir(parents=True, exist_ok=True)
    refused.to_csv(out, index=False, encoding="utf-8-sig")
    print(f"제외한 줄: {lake.rel(out)}")
    return 0
