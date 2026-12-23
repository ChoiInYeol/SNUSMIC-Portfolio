"""reports.json, clubs.json and stats.json: every report, what each club's were worth, and what winners looked like."""
from __future__ import annotations

import hashlib
import re

from verdict import lake
from verdict.site.catalog import CLUBS
from verdict.site.page import median, num, pct

SCORE_ONLY = ("return_1y_pct",)
LEGAL_FORM = re.compile(r"[,\s]+(?:&\s*)?(?:inc|corp|corporation|co|company|ltd|limited|plc|n\.v)\.?$", re.I)


def written_name(r: dict) -> str:
    """What a report calls its share: Progyny for Progyny, Inc."""
    name = r["company"] if r["market"] == "US" else r["display_name"]
    if not name:
        return r["ticker"]
    while (shorter := LEGAL_FORM.sub("", name)) != name:
        name = shorter
    return name


def share_names(rs: dict, records: list[dict]) -> dict[tuple[str, str], str]:
    """One name per share for every page: the market data's, or its reports' where that has only the code."""
    names = {(r["market"], r["ticker"]): written_name(r) for r in records if r["ticker"]}
    return names | {(s["market"], s["ticker"]): s["name"] for s in (*rs["stocks"], *rs["unranked"]) if s["name"] != s["ticker"] or (s["market"], s["ticker"]) not in names}


def report_row(r: dict, names: dict[tuple[str, str], str]) -> dict:
    return {
        "id": hashlib.sha1(r["source_file"].encode("utf-8")).hexdigest()[:12],
        "club": r["school"],
        "date": r["report_date"],
        "modern": r["era"] == "modern",
        "name": names[r["market"], r["ticker"]],
        "ticker": r["ticker"],
        "market": r["market"],
        "stance": r["rating_class"],
        "target": num(r["target_price"]),
        "upside_pct": num(r["stated_upside_pct"], 1),
        "return_pct": num(r["return_latest_pct"], 1),
        "return_1y_pct": num(r["return_365d_pct"], 1),  # scorecards only; not shipped (SCORE_ONLY)
        "alpha_pct": num(r["alpha_latest_pct"], 1),
        "peak_pct": num(r["peak_return_24m_pct"], 1),
        "bucket": r["performance_bucket"],
        "bucket_peak": r["bucket_peak"],
        "target_hit": r["target_hit_until_latest"] if r["target_price"] is not None and r["return_latest_pct"] is not None else None,
        "days_to_target": r["days_to_target"],
        "issue": r["data_issue"],
        "pdf_url": r["source_pdf_url"],
        "text_path": lake.current_rel(r["source_file"]),
    }


def scorecard(rows: list[dict]) -> dict:
    """Headline numbers count modern buy calls only: archive reports and soft/sell calls are shown, not scored."""
    scored = [r for r in rows if r["modern"] and r["stance"] == "buy" and r["date"]]
    priced = [r for r in scored if r["return_pct"] is not None]
    targeted = [r for r in priced if r["target_hit"] is not None]
    return {
        "reports": len(scored),
        "with_target": len(targeted),
        "target_hits": sum(1 for r in targeted if r["target_hit"]),
        "hit_rate_pct": pct(sum(1 for r in targeted if r["target_hit"]), len(targeted)),
        "win_rate_pct": pct(sum(1 for r in priced if r["return_pct"] > 0), len(priced)),
        "median_return_pct": median(r["return_pct"] for r in priced),
        "median_alpha_pct": median(r["alpha_pct"] for r in priced),
        "median_return_1y_pct": median(r["return_1y_pct"] for r in priced),
    }


def build_reports(dataset: dict, names: dict[tuple[str, str], str]) -> tuple[dict, dict, list[dict]]:
    unknown = {r["school"] for r in dataset["records"]} - CLUBS.keys()
    if unknown:
        raise ValueError(f"clubs missing from site.catalog.CLUBS: {sorted(unknown)}")
    rows = [report_row(r, names) for r in dataset["records"] if r["report_type"] == "company"]
    rows.sort(key=lambda r: (r["date"] or "", r["id"]), reverse=True)
    if len({r["id"] for r in rows}) != len(rows):
        raise ValueError("report ids collide")
    as_of = max(r["latest_trade_date"] for r in dataset["records"] if r["latest_trade_date"])  # last priced session, not the run date
    shipped = [{k: v for k, v in r.items() if k not in SCORE_ONLY} for r in rows]
    reports = {"as_of": as_of, "reports": shipped}

    clubs = []
    for key, label in CLUBS.items():
        mine = [r for r in rows if r["club"] == key]
        dated = sorted(r["date"] for r in mine if r["date"])
        years = sorted({r["date"][:4] for r in mine if r["date"] and r["modern"]})
        clubs.append({
            "key": key, "label": label,
            "first_date": dated[0] if dated else None,
            "total_reports": len(mine), "archive_reports": sum(1 for r in mine if not r["modern"]),
            "score": scorecard(mine),
            "yearly": [{"year": int(y), **scorecard([r for r in mine if r["date"] and r["date"][:4] == y])} for y in years],
        })
    return reports, {"as_of": as_of, "all": scorecard(rows), "clubs": clubs}, rows


# ── stats ────────────────────────────────────────────────────────────────────

def build_stats(stats: dict) -> dict:
    seen, study = stats["consensus"], stats["event_study"]
    return {
        "as_of": stats["as_of"], "universe": {k: stats["universe"][k] for k in ("n_reports", "n_by_tier", "base_rate_pct")},
        "features": [{k: f[k] for k in ("key", "label", "unit", "desc")} for f in stats["features"]],
        "lift": {key: {"bins": [{k: b[k] for k in ("lo", "hi", "n", "success")} for b in table["bins"]]} for key, table in stats["lift"].items()},
        "consensus": {"window_days": seen["window_days"], "groups": [{k: g[k] for k in ("label", "n", "success_pct")} for g in seen["groups"]]},
        "event_study": {**{k: study[k] for k in ("horizon", "days", "groups", "histogram")},
                        "year": {k: study["year"][k] for k in ("n", "mean", "median", "beat_pct", "mean_without_top_decile")}},
    }
