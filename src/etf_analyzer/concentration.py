"""Concentration metrics for a portfolio's look-through exposures.

Two weight bases, always labelled in output:

    x_i  total-fund basis: fraction of the WHOLE portfolio in security i
         (from ``Portfolio.exposures``); sum_i x_i = equity coverage < 1.
    p_i  equity-normalised basis: p_i = x_i / sum_k x_k; sum_i p_i = 1.

    Top-N exposure     sum of the N largest x_i            (total-fund basis)
    HHI                sum_i p_i^2, in [1/U, 1]             (equity-normalised)
    Effective N        1 / HHI
    Sector exposure    sum of x_i per sector               (total-fund basis);
                       securities with no sector are kept as "Unknown"
    Sector HHI         sum_s P_s^2 with P_s = sector share of the equity part

These measure how concentrated the holdings weights are. They are not
covariance-based risk, VaR or expected shortfall.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Mapping
from dataclasses import dataclass

from .index import HoldingsIndex
from .portfolio import Portfolio

TOP_NS = (1, 5, 10, 20)


def top_n(exposures: Mapping[str, float], n: int = 10) -> list[tuple[str, float]]:
    """The n largest exposures, ties broken alphabetically by key. O(U log U)."""
    return sorted(exposures.items(), key=lambda kv: (-kv[1], kv[0]))[:n]


def hhi(weights: Mapping[str, float]) -> float:
    """HHI of the input after normalising it to sum to 1 (0.0 if empty). O(U).

    Shares are fractions, so the result is in [1/len, 1]. Multiply by 10,000
    for the "points" convention used in antitrust work.
    """
    total = sum(weights.values())
    if total <= 0:
        return 0.0
    return sum((w / total) ** 2 for w in weights.values())


def effective_n_from_hhi(h: float) -> float:
    """1 / HHI, or 0.0 for an empty portfolio (HHI 0)."""
    return 1.0 / h if h > 0 else 0.0


def effective_n(weights: Mapping[str, float]) -> float:
    """1 / HHI: number of equally weighted positions with the same HHI."""
    return effective_n_from_hhi(hhi(weights))


def sector_exposure(index: HoldingsIndex, exposures: Mapping[str, float]) -> dict[str, float]:
    """Total-fund exposure summed by sector; "Unknown" is a sector like any other.
    O(sum of k over the securities), one ``security_info`` call each."""
    sectors: dict[str, float] = defaultdict(float)
    for ticker, x in exposures.items():
        sectors[index.security_info(ticker)[1] or "Unknown"] += x
    return dict(sectors)


@dataclass(frozen=True)
class ConcentrationReport:
    """Concentration summary of one portfolio.

    Invariants: ``equity_coverage + residual == 1`` (float error aside);
    ``top[1] <= top[5] <= top[10] <= top[20] <= equity_coverage``;
    ``1 <= effective_n <= distinct_securities`` when anything is held;
    ``position_records >= distinct_securities``.
    """

    distinct_securities: int
    position_records: int
    equity_coverage: float
    residual: float
    top: dict[int, float]
    largest_security: tuple[str, float]
    hhi: float
    effective_n: float
    largest_sector: tuple[str, float]
    sector_hhi: float
    sector_effective_n: float
    best_single_fund_effective_n: float


class PortfolioAnalyzer:
    """Look-through exposure and concentration for one Portfolio.

    Invariant: every ETF in the portfolio exists in the index. Exposures are
    computed once in the constructor (and their ranking once, on first use)
    and reused by every method; the index must not change afterwards.
    """

    def __init__(self, index: HoldingsIndex, portfolio: Portfolio):
        missing = set(portfolio.allocations) - set(index.forward)
        if missing:
            raise ValueError(f"portfolio uses ETFs not in the index: {sorted(missing)}")
        self.index = index
        self.portfolio = portfolio
        self.exposures = portfolio.exposures(index)
        self._ranked: list[tuple[str, float]] | None = None
        self._sectors: dict[str, float] | None = None

    def sectors(self) -> dict[str, float]:
        """Sector exposure on the total-fund basis (computed once, then reused)."""
        if self._sectors is None:
            self._sectors = sector_exposure(self.index, self.exposures)
        return dict(self._sectors)

    def report(self) -> ConcentrationReport:
        """All headline concentration figures. Sorts the exposures once
        (O(U log U)) and reuses the sort for every top-N figure."""
        x = self.exposures
        coverage = sum(x.values())
        ranked = self.ranked()
        sectors = self.sectors()
        h, sector_h = hhi(x), hhi(sectors)
        return ConcentrationReport(
            distinct_securities=len(x),
            position_records=sum(len(self.index.forward[e]) for e in self.portfolio.allocations),
            equity_coverage=coverage,
            residual=1.0 - coverage,
            top={n: sum(v for _, v in ranked[:n]) for n in TOP_NS},
            largest_security=ranked[0] if ranked else ("", 0.0),
            hhi=h,
            effective_n=effective_n_from_hhi(h),
            largest_sector=top_n(sectors, 1)[0] if sectors else ("", 0.0),
            sector_hhi=sector_h,
            sector_effective_n=effective_n_from_hhi(sector_h),
            best_single_fund_effective_n=max(effective_n(self.index.forward[e]) for e in self.portfolio.allocations),
        )

    def ranked(self) -> list[tuple[str, float]]:
        """All exposures, largest first (ties by key); computed once and cached."""
        if self._ranked is None:
            self._ranked = top_n(self.exposures, len(self.exposures))
        return list(self._ranked)

    def holders_count(self, ticker: str) -> int:
        """Number of the portfolio's ETFs that hold ``ticker`` (inverted index)."""
        return len(self.portfolio.allocations.keys() & self.index.holders(ticker).keys())

    def exposure_table(self) -> list[dict]:
        """One row per security, largest exposure first: key, name, sector,
        exposure, per-ETF contributions and number of chosen ETFs holding it.

        Cost: the sort (O(U log U), shared with ``report``) plus, per row, one
        inverted-index lookup for contributions and one for metadata, O(1 + k)
        each, so O(U log U + sum of k) in total.
        """
        rows = []
        for key, x in self.ranked():
            name, sector = self.index.security_info(key)
            contrib = self.portfolio.contributions(self.index, key)
            rows.append(dict(ticker=key, name=name, sector=sector, exposure=x,
                             n_etfs=len(contrib), contributions=contrib))
        return rows


@dataclass(frozen=True)
class Comparison:
    """Side-by-side comparison of two portfolios A and B.

    Invariants: ``common_securities <= min(a.distinct_securities,
    b.distinct_securities)``; ``changes`` is sorted by absolute change,
    largest first, and each entry is (ticker, x_A, x_B, x_B - x_A).
    """

    a: ConcentrationReport
    b: ConcentrationReport
    common_securities: int
    changes: list[tuple[str, float, float, float]]


def compare(a: PortfolioAnalyzer, b: PortfolioAnalyzer, n_changes: int = 15) -> Comparison:
    """Compare two analysed portfolios; securities missing from one side count as 0."""
    tickers = a.exposures.keys() | b.exposures.keys()
    changes = [(t, a.exposures.get(t, 0.0), b.exposures.get(t, 0.0),
                b.exposures.get(t, 0.0) - a.exposures.get(t, 0.0)) for t in tickers]
    changes.sort(key=lambda r: (-abs(r[3]), r[0]))
    return Comparison(a.report(), b.report(), len(a.exposures.keys() & b.exposures.keys()),
                      changes[:n_changes])
