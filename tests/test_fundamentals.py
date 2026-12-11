"""SEC EDGAR fundamentals extension: parsing and growth rules, with NO network.

Payloads below are small hand-made imitations of SEC companyconcept JSON.
"""

from datetime import date

import pytest

from etf_analyzer.fundamentals import (AnnualFact, FundamentalsClient, annual_facts, latest_pair,
                                       to_sec_ticker, yoy_growth)


def fact(start, end, val, form="10-K", filed=None, accn="0000000000-24-000001", fy=None):
    return {"start": start, "end": end, "val": val, "form": form, "filed": filed or end, "accn": accn, "fy": fy}


REV = {"units": {"USD": [
    fact("2022-01-01", "2022-12-31", 100.0, filed="2023-02-01", accn="A-22"),
    fact("2023-01-01", "2023-12-31", 120.0, filed="2024-02-01", accn="A-23"),
    fact("2023-01-01", "2023-12-31", 121.0, filed="2025-02-01", accn="A-24R"),   # restated later
    fact("2024-01-01", "2024-12-31", 150.0, filed="2025-02-01", accn="0000320193-25-000010"),
    fact("2024-10-01", "2024-12-31", 40.0, form="10-Q", filed="2025-02-01"),      # quarterly
    fact("2024-07-01", "2024-12-31", 80.0, form="10-K", filed="2025-02-01"),      # 6-month span
]}}
NI = {"units": {"USD": [
    fact("2023-01-01", "2023-12-31", -10.0, filed="2024-02-01"),
    fact("2024-01-01", "2024-12-31", 15.0, filed="2025-02-01"),
]}}


def test_annual_filter_keeps_only_10k_full_year_and_first_publication():
    facts = annual_facts(REV)
    assert [f.end for f in facts] == [date(2022, 12, 31), date(2023, 12, 31), date(2024, 12, 31)]
    assert facts[1].value == 120.0 and facts[1].filed == date(2024, 2, 1)  # not the restatement


def test_yoy_growth_and_non_meaningful_cases():
    cur, prev = latest_pair(annual_facts(REV))
    assert yoy_growth(cur, prev) == pytest.approx(0.25)
    ni_cur, ni_prev = latest_pair(annual_facts(NI))
    assert yoy_growth(ni_cur, ni_prev) is None          # prior loss: growth not meaningful
    zero = AnnualFact(date(2023, 1, 1), date(2023, 12, 31), 0.0, None, "10-K", date(2024, 2, 1), "x")
    assert yoy_growth(cur, zero) is None
    assert yoy_growth(None, prev) is None


def test_prior_must_be_the_adjacent_year():
    gap = {"units": {"USD": [fact("2020-01-01", "2020-12-31", 1.0), fact("2024-01-01", "2024-12-31", 2.0)]}}
    latest, prior = latest_pair(annual_facts(gap))
    assert latest.value == 2.0 and prior is None


def test_bad_rows_are_skipped():
    bad = {"units": {"USD": [{"form": "10-K", "start": "x", "end": "2024-12-31", "val": 1, "filed": "2025-01-01"},
                             {"form": "10-K", "end": "2024-12-31", "val": 1, "filed": "2025-01-01"}]}}
    assert annual_facts(bad) == [] and annual_facts({}) == []


@pytest.mark.parametrize("raw, sec", [("BRK B", "BRK-B"), ("bf.b", "BF-B"), (" aapl ", "AAPL")])
def test_ticker_mapping(raw, sec):
    assert to_sec_ticker(raw) == sec


def make_client(tmp_path, payloads):
    calls = []

    def fake(url):
        calls.append(url)
        for key, value in payloads.items():
            if key in url:
                return value
        return None  # like a 404: concept not reported

    return FundamentalsClient(tmp_path, fetch_json=fake, min_interval=0), calls


def test_client_end_to_end_with_cache_and_missing_concepts(tmp_path):
    payloads = {"company_tickers": {"0": {"cik_str": 320193, "ticker": "AAPL"}, "1": {"cik_str": 1067983, "ticker": "BRK-B"}},
                "CIK0000320193/us-gaap/Revenues.json": REV, "CIK0000320193/us-gaap/NetIncomeLoss.json": NI}
    client, calls = make_client(tmp_path, payloads)
    f = client.fundamentals("AAPL")
    assert f.cik == 320193 and f.revenue_concept == "Revenues"
    assert f.revenue.value == 150.0 and f.revenue_growth == pytest.approx(0.25)
    assert f.net_margin == pytest.approx(0.10)
    assert f.filing_url() == "https://www.sec.gov/Archives/edgar/data/320193/000032019325000010/"
    n = len(calls)
    FundamentalsClient(tmp_path, fetch_json=lambda u: pytest.fail("cache miss: " + u)).fundamentals("AAPL")
    assert len(calls) == n                                     # second client served from cache
    brk = client.fundamentals("BRK B")
    assert brk.cik == 1067983 and brk.revenue is None and "revenue" in brk.note
    unknown = client.fundamentals("NOTREAL")
    assert unknown.cik is None and unknown.net_margin is None


def test_live_client_requires_contact_user_agent(tmp_path, monkeypatch):
    monkeypatch.delenv("SEC_USER_AGENT", raising=False)
    with pytest.raises(ValueError, match="SEC_USER_AGENT"):
        FundamentalsClient(tmp_path)


def test_revenue_and_net_income_from_different_fiscal_years_are_flagged():
    from etf_analyzer.fundamentals import Fundamentals
    rev = AnnualFact(date(2018, 1, 1), date(2018, 12, 31), 100.0, 2018, "10-K", date(2019, 2, 1), "a")
    ni = AnnualFact(date(2024, 1, 1), date(2024, 12, 31), 10.0, 2024, "10-K", date(2025, 2, 1), "b")
    f = Fundamentals("X", 1, rev, None, ni, None, "Revenues")
    assert f.periods_match is False and f.net_margin is None
    same = Fundamentals("X", 1, rev, None, AnnualFact(rev.start, rev.end, 10.0, 2018, "10-K", rev.filed, "a"),
                        None, "Revenues")
    assert same.periods_match is True and same.net_margin == pytest.approx(0.1)
    assert Fundamentals("X", 1, None, None, ni, None, None).periods_match is None
