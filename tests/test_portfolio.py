"""Portfolio validation and look-through exposure (SPEC A, B.5)."""

import math

import pytest

from etf_analyzer.portfolio import Portfolio, PortfolioError


def test_proposal_example_exposures(ab_index):
    p = Portfolio.from_percent({"A": 50, "B": 50}, ab_index)
    x = p.exposures(ab_index)
    assert x == pytest.approx({"X": 0.65, "Y": 0.25, "Z": 0.10}, abs=1e-12)


def test_overlapping_stock_is_allocation_weighted_sum_not_average(cash_index):
    # A holds X at 10 %, B at 20 %; 60/40 split -> 0.6*0.10 + 0.4*0.20 = 0.14.
    x = Portfolio.from_percent({"A": 60, "B": 40}, cash_index).exposures(cash_index)
    assert x["X"] == pytest.approx(0.14, abs=1e-12)
    assert x["X"] != pytest.approx(0.15)   # simple average of weights
    assert x["X"] != pytest.approx(0.08)   # last ETF overwrites
    assert x["X"] != pytest.approx(0.06)   # first ETF only


def test_single_etf_portfolio_reproduces_fund_weights(cash_index):
    x = Portfolio.from_percent({"A": 100}, cash_index).exposures(cash_index)
    assert x == pytest.approx({"X": 0.10, "Y": 0.85})


def test_exposure_conservation_and_residual_is_not_renormalized(cash_index):
    p = Portfolio.from_percent({"A": 60, "B": 40}, cash_index)
    total = sum(p.exposures(cash_index).values())
    assert total == pytest.approx(0.6 * 0.95 + 0.4 * 0.98)
    assert p.residual(cash_index) == pytest.approx(1 - total)
    assert total < 1  # cash is not silently pushed into stocks


def test_contributions_via_inverted_index(cash_index):
    p = Portfolio.from_percent({"A": 60, "B": 40}, cash_index)
    assert p.contributions(cash_index, "X") == pytest.approx({"A": 0.06, "B": 0.08})
    assert p.contributions(cash_index, "W") == pytest.approx({"B": 0.312})
    assert p.contributions(cash_index, "NOPE") == {}


def test_zero_allocations_are_dropped(ab_index):
    p = Portfolio.from_percent({"A": 100, "B": 0}, ab_index)
    assert p.allocations == {"A": 1.0}
    assert "Z" not in p.exposures(ab_index)


@pytest.mark.parametrize("alloc, message", [
    ({"A": 60, "B": 30}, "sum to 90.00%"),
    ({"A": 70, "B": 40}, "sum to 110.00%"),
    ({"A": 120, "B": -20}, "negative"),
    ({"A": 150}, "exceeds 100%"),
    ({"A": math.nan, "B": 100}, "finite"),
    ({"A": "abc", "B": 100}, "not a number"),
    ({"A": 50, "QQQ": 50}, "not a loaded ETF"),
    ({"A": 0, "B": 0}, "at least one ETF"),
    ({}, "at least one ETF"),
])
def test_invalid_allocations_are_rejected_not_rescaled(ab_index, alloc, message):
    with pytest.raises(PortfolioError, match=message):
        Portfolio.from_percent(alloc, ab_index)


def test_rounding_tolerance_is_one_hundredth_of_a_point(ab_index):
    Portfolio.from_percent({"A": 33.34, "B": 66.67}, ab_index)  # 100.01 accepted
    with pytest.raises(PortfolioError):
        Portfolio.from_percent({"A": 33.34, "B": 66.68}, ab_index)  # 100.02 rejected


def test_accepted_rounding_is_divided_out_so_residual_is_only_the_funds_unanalysed_part(cash_index):
    # 60.005 + 40.004 = 100.009 % is within tolerance; stored fractions sum to exactly 1.
    p = Portfolio.from_percent({"A": 60.005, "B": 40.004}, cash_index)
    assert sum(p.allocations.values()) == pytest.approx(1.0, abs=1e-15)
    assert p.allocations["A"] == pytest.approx(60.005 / 100.009)
    a = p.allocations
    assert p.residual(cash_index) == pytest.approx(a["A"] * 0.05 + a["B"] * 0.02, abs=1e-12)


@pytest.mark.parametrize("alloc, ok", [
    ({"A": 50, "B": 49.99}, True),     # 99.99 %: lower edge accepted
    ({"A": 50, "B": 50.01}, True),     # 100.01 %: upper edge accepted
    ({"A": 50, "B": 49.98}, False),    # 99.98 % rejected
    ({"a ": 100}, True),               # tickers normalised like the loader
    ({"A": 50, "a": 50}, False),       # same ETF twice after normalisation
])
def test_tolerance_boundaries_and_duplicates(ab_index, alloc, ok):
    if ok:
        Portfolio.from_percent(alloc, ab_index)
    else:
        with pytest.raises(PortfolioError):
            Portfolio.from_percent(alloc, ab_index)


def test_portfolio_is_really_immutable_and_validated(ab_index):
    p = Portfolio.from_percent({"A": 100}, ab_index)
    with pytest.raises(TypeError):
        p.allocations["A"] = 5.0               # read-only mapping
    for bad in ({"A": 0.5}, {"A": -0.5, "B": 1.5}, {"A": math.inf}, {}):
        with pytest.raises(PortfolioError):
            Portfolio(bad)                      # direct construction is checked too
