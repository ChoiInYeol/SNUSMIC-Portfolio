"""One ETF for each sector: ranked on the last close, and yesterday's ranking stands when Yahoo does not answer."""

import json

import numpy as np
import pandas as pd
import pytest

from verdict import lake
from verdict.backtest.allweather import WEIGHTS
from verdict.market import sector_funds
from verdict.site import market as page
from verdict.site.catalog import SECTOR_FUNDS

DAYS = pd.bdate_range(end="2026-12-24", periods=300)
SHARES = [float(v) for v in range(-50, 50)]  # a hundred shares, evenly strong


def line(yearly: float) -> pd.Series:
    """A fund that has risen by `yearly` over any 252 sessions."""
    return pd.Series(100 * (1 + yearly) ** (np.arange(len(DAYS)) / 252), index=DAYS)


def test_funds_stand_in_order_of_strength_on_the_scale_of_the_shares():
    turned = line(-0.9).where(DAYS < DAYS[-21], line(-0.9)[DAYS[-21]] * 3)  # the weakest a month ago, tripled since
    close = pd.DataFrame({"weak": line(-0.2), "strong": line(0.4), "turned": turned, "young": line(9.0).iloc[-200:],
                          "late": line(0.1).iloc[:-2], "gone": line(5.0).iloc[:-8]})
    found = sector_funds.ranking(close, SHARES)
    rows = {row["ticker"]: row for row in found["funds"]}
    assert found["as_of"] == "2026-12-24"
    assert [row["ticker"] for row in found["funds"]] == ["turned", "strong", "late", "weak"]  # no year of prices, or none for a week: left out
    assert [row["rank"] for row in found["funds"]] == [1, 2, 3, 4]
    assert rows["turned"]["rank_month_ago"] > rows["strong"]["rank_month_ago"]
    assert rows["strong"]["return_12m"] == 40.0 and rows["strong"]["close"] == round(line(0.4).iloc[-1], 2)
    assert rows["late"]["close"] == round(line(0.1).iloc[-3], 2)  # its last price stands
    # 0.4, 0.2, 0.2 and 0.2 of what it made in 63, 126, 189 and 252 sessions, as the shares are measured
    power = 100 * sum(w * (1.4 ** (n / 252) - 1) for n, w in {63: 0.4, 126: 0.2, 189: 0.2, 252: 0.2}.items())
    assert rows["strong"]["rs"] == 1 + round(98 * sum(v < power for v in SHARES) / 100)


@pytest.fixture
def gold(tmp_path, monkeypatch):
    monkeypatch.setattr(lake, "GOLD_SECTOR_FUNDS", tmp_path / "sector_funds.json")
    monkeypatch.setattr(lake, "GOLD_MARKET_STRENGTHS", tmp_path / "strengths.json")
    lake.GOLD_MARKET_STRENGTHS.write_text(json.dumps({"strengths": {"KR": SHARES, "US": SHARES}}), encoding="utf-8")
    return lambda: json.loads(lake.GOLD_SECTOR_FUNDS.read_text(encoding="utf-8"))


def test_a_market_yahoo_is_silent_about_keeps_its_last_ranking(gold, monkeypatch, capsys):
    asked, silent = [], set()

    def fetch(symbol, name):
        asked.append(symbol)
        if name in silent:
            raise RuntimeError(f"Yahoo returned nothing for {symbol}")
        return line(0.1 + len(asked) / 1000)
    monkeypatch.setattr(sector_funds, "fetch_yahoo_index", fetch)
    silent.update(list(SECTOR_FUNDS["US"])[:9])
    with pytest.raises(KeyError):  # nothing published yet: the step fails, and the evening goes on without it
        sector_funds.main()
    silent.clear()
    assert sector_funds.main() == 0 and "140700.KS" in asked and "SMH" in asked
    before = gold()
    assert [len(before[m]["funds"]) for m in ("KR", "US")] == [len(SECTOR_FUNDS[m]) for m in ("KR", "US")]
    silent.update([*list(SECTOR_FUNDS["US"])[:9], "140700"])
    assert sector_funds.main() == 0
    assert gold()["US"] == before["US"] and "140700" not in {f["ticker"] for f in gold()["KR"]["funds"]}  # one fund gone, the others are ranked anew
    said = capsys.readouterr().out
    assert "::warning::sector fund KR 140700 left out" in said and "only 18 of 27 can be ranked, the last ranking stands" in said


def test_the_page_names_the_funds_and_each_has_a_page_of_its_own():
    assert not {t for listed in SECTOR_FUNDS.values() for t in listed} & WEIGHTS.keys()
    for listed in SECTOR_FUNDS.values():
        assert len({sector for sector, _ in listed.values()}) == len(listed)
    row = {"rank": 1, "rank_month_ago": None, "rs": 78, "return_1m": 1.0, "return_3m": 2.0, "return_12m": 3.0, "close": 18865.0}
    funds = {"KR": {"as_of": "2026-12-24", "funds": [{"ticker": "140700", **row}, {"ticker": "000000", **row}]}, "US": {"as_of": "2026-12-23", "funds": [{"ticker": "SMH", **row}]}}
    market, _ = page.build_market({"as_of": {"KR": "2026-12-24", "US": "2026-12-23"}, "stocks": [], "industries": []}, funds, {})
    assert market["funds"]["KR"] == {"as_of": "2026-12-24", "funds": [{"sector": "보험", "name": "KODEX 보험", "ticker": "140700", **row}]}  # one taken off the list is not shown
    shares = {s["ticker"]: s for s in page.build_universe({"as_of": {"KR": "2026-12-24"}, "unranked": []}, [], [], {}, {})["shares"]}
    assert (shares["140700"]["market"], shares["140700"]["name"], shares["140700"]["symbol"]) == ("KR", "KODEX 보험", "140700.KS")
    assert (shares["SMH"]["name"], shares["SMH"]["symbol"], shares["TLT"]["name"]) == ("SMH", "SMH", "미국 장기채")
