"""Concentration metrics and portfolio comparison (SPEC A)."""

import pytest

from helpers import make_etf
from etf_analyzer.concentration import (PortfolioAnalyzer, compare, effective_n, hhi,
                                        sector_exposure, top_n)
from etf_analyzer.index import HoldingsIndex
from etf_analyzer.portfolio import Portfolio


def analyzer(index, alloc):
    return PortfolioAnalyzer(index, Portfolio.from_percent(alloc, index))


def test_proposal_example_hhi_and_effective_n(ab_index):
    r = analyzer(ab_index, {"A": 50, "B": 50}).report()
    assert r.hhi == pytest.approx(0.65**2 + 0.25**2 + 0.10**2)   # 0.495
    assert r.effective_n == pytest.approx(1 / 0.495)                # 2.0202
    assert r.distinct_securities == 3 and r.position_records == 4
    assert r.largest_security == ("X", pytest.approx(0.65))


def test_hhi_normalizes_to_equity_shares_and_uses_fractions():
    x = {"X": 0.30, "Y": 0.30, "Z": 0.30}           # 10 % cash
    assert hhi(x) == pytest.approx(1 / 3)            # not 0.27 (unnormalised)
    assert effective_n(x) == pytest.approx(3.0)
    assert hhi({}) == 0.0 and effective_n({}) == 0.0


def test_effective_n_differs_from_count_when_weights_unequal():
    x = {"A": 0.91, **{f"S{i}": 0.01 for i in range(9)}}
    assert len(x) == 10
    assert effective_n(x) == pytest.approx(1 / (0.91**2 + 9 * 0.0001))  # about 1.2


def test_top_n_ties_and_sums():
    x = {"B": 0.2, "A": 0.2, "C": 0.5, "D": 0.1}
    assert top_n(x, 3) == [("C", 0.5), ("A", 0.2), ("B", 0.2)]
    assert top_n(x, 20) == [("C", 0.5), ("A", 0.2), ("B", 0.2), ("D", 0.1)]   # n > len is fine


def test_sector_exposure_keeps_unknown_in_denominator(ab_index):
    a = analyzer(ab_index, {"A": 50, "B": 50})
    s = sector_exposure(ab_index, a.exposures)
    assert s == pytest.approx({"Tech": 0.65, "Energy": 0.25, "Unknown": 0.10})
    r = a.report()
    assert r.largest_sector == ("Tech", pytest.approx(0.65))
    assert r.sector_hhi == pytest.approx(0.495)


def test_report_invariants_with_cash(cash_index):
    r = analyzer(cash_index, {"A": 60, "B": 40}).report()
    assert r.equity_coverage + r.residual == pytest.approx(1.0)
    assert r.top[1] <= r.top[5] <= r.top[10] <= r.top[20] <= r.equity_coverage + 1e-12
    assert 1 <= r.effective_n <= r.distinct_securities


def test_adding_overlapping_fund_can_raise_concentration():
    broad = make_etf("BROAD", {f"S{i}": 0.01 for i in range(100)})
    narrow = make_etf("NARROW", {"S0": 0.5, "S1": 0.5})
    idx = HoldingsIndex({"BROAD": broad, "NARROW": narrow})
    one = analyzer(idx, {"BROAD": 100}).report()
    two = analyzer(idx, {"BROAD": 50, "NARROW": 50}).report()
    assert two.position_records > one.position_records
    assert two.effective_n < one.effective_n


def test_exposure_table_and_holders_count(ab_index):
    a = analyzer(ab_index, {"A": 50, "B": 50})
    rows = a.exposure_table()
    assert [r["ticker"] for r in rows] == ["X", "Y", "Z"]
    assert rows[0]["contributions"] == pytest.approx({"A": 0.25, "B": 0.40})
    assert rows[0]["n_etfs"] == 2 and a.holders_count("X") == 2 and a.holders_count("Y") == 1


def test_compare_two_portfolios(ab_index):
    c = compare(analyzer(ab_index, {"A": 100}), analyzer(ab_index, {"A": 50, "B": 50}))
    assert c.common_securities == 2
    assert c.changes[0] == ("Y", 0.5, pytest.approx(0.25), pytest.approx(-0.25))
    assert {t for t, *_ in c.changes} == {"X", "Y", "Z"}
    assert c.a.effective_n == pytest.approx(2.0) and c.b.effective_n == pytest.approx(1 / 0.495)


def test_analyzer_rejects_unknown_etf(ab_index):
    with pytest.raises(ValueError):
        PortfolioAnalyzer(ab_index, Portfolio({"QQQ": 1.0}))
