"""Four broad groups for the shares clubs write about: bio, tech, industry, consumer.

Four, not the 79 industries Naver uses: with about 1,500 reports a finer split leaves a handful each and every pattern in
it is luck. A share's industry is today's, the only one there is. data/silver/reference/report_sectors.json holds
the industry-to-group table and, by hand, the shares without an industry (delisted, or US shares outside the list).
"""
from __future__ import annotations

import json

from verdict import lake

TABLE = lake.SILVER_REFERENCE / "report_sectors.json"
GROUPS = {"bio": "바이오·의료", "tech": "기술", "industry": "산업재·소재", "consumer": "소비·금융"}


def groups(shares: list[str]) -> dict[str, str]:
    """KR_005930 -> tech. Raises on a share nobody has placed yet."""
    table = json.loads(TABLE.read_text(encoding="utf-8"))
    out, unknown = {}, []
    industries = _industries()
    for share in shares:
        group = table["shares"].get(share) or table["industries"].get(industries.get(share, ""))
        if group is None:
            unknown.append(f"{share} ({industries.get(share, 'no industry')})")
        out[share] = group
    if unknown:
        raise ValueError(f"add to {lake.rel(TABLE)}: {', '.join(unknown)}")
    return out


def _industries() -> dict[str, str]:
    from verdict.market import naver
    listed = naver._read("""SELECT m.code, g.name FROM market_group_members m JOIN market_groups g ON g.kind = m.kind AND g.group_code = m."group"
                         WHERE m.kind = 'industry' GROUP BY m.code""")
    rated = naver.scores()["industry"]
    return {f"KR_{code}": name for code, name in listed.itertuples(index=False)} | {f"{market}_{ticker}": name for (market, ticker), name in rated.items() if name}
