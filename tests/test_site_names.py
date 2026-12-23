"""One name per share on every page."""

from verdict.site.reports import share_names, written_name


def report(market, ticker, company, display_name=None):
    return {"market": market, "ticker": ticker, "company": company, "display_name": display_name or company}


def test_a_company_goes_without_its_legal_form():
    named = {ticker: written_name(report("US", ticker, company, ticker)) for ticker, company in {
        "PGNY": "Progyny, Inc.", "SDRL": "Seadrill Limited", "WFG": "West Fraser Timber Co. Ltd.", "LEVI": "Levi Strauss & Co.", "MP": "MP Materials Corp.",
        "NBIS": "Nebius Group N.V.", "DOCS": "Doximity"}.items()}
    assert named == {"PGNY": "Progyny", "SDRL": "Seadrill", "WFG": "West Fraser Timber", "LEVI": "Levi Strauss", "MP": "MP Materials", "NBIS": "Nebius Group", "DOCS": "Doximity"}
    assert written_name(report("KR", "005930", "삼성전자 주식회사", "삼성전자")) == "삼성전자"
    assert written_name(report("US", "XYZ", None)) == "XYZ"


def test_the_market_data_names_a_share_unless_it_knows_the_code_alone():
    rs = {"stocks": [{"market": "US", "ticker": "RIG", "name": "트랜스오션"}, {"market": "US", "ticker": "SDRL", "name": "SDRL"}, {"market": "US", "ticker": "IBM", "name": "IBM"}],
          "unranked": [{"market": "KR", "ticker": "381970", "name": "KG모빌리티플랫폼"}]}
    reports = [report("US", "RIG", "Transocean Ltd."), report("US", "SDRL", "Seadrill Limited"), report("KR", "381970", "케이카"), report("KR", "111111", "상장폐지")]
    assert share_names(rs, reports) == {("US", "RIG"): "트랜스오션", ("US", "SDRL"): "Seadrill", ("US", "IBM"): "IBM", ("KR", "381970"): "KG모빌리티플랫폼", ("KR", "111111"): "상장폐지"}
