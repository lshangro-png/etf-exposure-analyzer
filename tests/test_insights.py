"""The plain-English findings are filled in from computed numbers only."""

import pytest

from helpers import make_etf
from etf_analyzer.concentration import PortfolioAnalyzer
from etf_analyzer.index import HoldingsIndex
from etf_analyzer.insights import comparison_insight, overlap_insight, portfolio_insights
from etf_analyzer.overlap import overlap
from etf_analyzer.portfolio import Portfolio


@pytest.fixture
def broad_narrow():
    broad = make_etf("BROAD", {f"S{i}": 0.01 for i in range(100)})
    narrow = make_etf("NARROW", {"S0": 0.5, "S1": 0.5})
    return HoldingsIndex({"BROAD": broad, "NARROW": narrow})


def report(idx, alloc):
    a = PortfolioAnalyzer(idx, Portfolio.from_percent(alloc, idx))
    return a, a.report()


def test_portfolio_insights_flag_hidden_concentration(broad_narrow):
    a, r = report(broad_narrow, {"BROAD": 50, "NARROW": 50})
    text = " ".join(portfolio_insights(r, a.holders_count(r.largest_security[0])))
    assert "2 of your 102 ETF positions" in text                     # S0, S1 held twice
    assert f"{r.effective_n:.1f} equally weighted securities" in text
    assert "concentrated your money rather than diversifying" in text   # 100 -> about 7.7
    assert "held through 2 of your ETFs" in text


def test_single_fund_has_no_repeat_or_comparison_sentence(broad_narrow):
    a, r = report(broad_narrow, {"BROAD": 100})
    text = " ".join(portfolio_insights(r, 1))
    assert "positions are the same security" not in text and "spread out than" not in text
    assert "100.0 equally weighted securities" in text


def test_overlap_insight_contrasts_names_and_money():
    idx = HoldingsIndex({"A": make_etf("A", {"BIG": 0.9, "X": 0.1}),
                         "B": make_etf("B", {"BIG": 0.9, **{f"Y{i}": 0.01 for i in range(10)}})})
    text = overlap_insight(overlap(idx, "A", "B"))
    assert "share 1 security:" in text and "8.3% of all the names" in text and "90.0% of the money" in text
    assert "little diversification" in text


def test_comparison_insight_wording(broad_narrow):
    _, one = report(broad_narrow, {"BROAD": 100})
    _, two = report(broad_narrow, {"BROAD": 50, "NARROW": 50})
    assert comparison_insight(one, two) == (
        f"Both hold 100 securities; Portfolio A spreads its money more evenly "
        f"({one.effective_n:.1f} vs {two.effective_n:.1f} effective holdings).")
    _, narrow = report(broad_narrow, {"NARROW": 100})
    assert comparison_insight(narrow, one).startswith("Portfolio B holds more securities (100 vs 2) and has more")
