"""A user portfolio of ETFs and its look-through stock exposure.

Definitions (SPEC.md, section A):

    allocation a_i   fraction of the portfolio invested in ETF i (sum a_i = 1)
    weight w_ij      fraction of ETF i's total market value in stock j
    exposure e_j     = sum_i a_i * w_ij   (fraction of the whole portfolio)
    residual         = 1 - sum_j e_j      (cash, derivatives, excluded rows)

Allocations are entered in percent. Invalid input raises
``PortfolioError``; it is never silently rescaled.
"""

from __future__ import annotations

import math
from collections import defaultdict
from dataclasses import dataclass

from .index import HoldingsIndex, normalize_ticker

SUM_TOLERANCE_PCT = 0.01  # allocations must sum to 100 % +/- 0.01 percentage points


class PortfolioError(ValueError):
    """Raised for allocations that violate the Portfolio invariants."""


@dataclass(frozen=True)
class Portfolio:
    """ETF allocations as fractions of the portfolio.

    Invariants (enforced by ``from_percent``):
        * every key is an ETF ticker present in the HoldingsIndex used;
        * every value is a finite fraction in (0, 1] (zero allocations are
          dropped, negative ones rejected: no shorting or leverage);
        * values sum to 1 within 0.0001 (i.e. 100 % +/- 0.01 pp).
    """

    allocations: dict[str, float]

    @classmethod
    def from_percent(cls, percents: dict[str, float], index: HoldingsIndex) -> "Portfolio":
        """Validate percentage allocations and build a Portfolio.

        Raises:
            PortfolioError: listing every problem found (unknown ETF,
            non-numeric/NaN, negative, above 100, nothing allocated, or a
            total that is not 100 %).
        """
        problems: list[str] = []
        clean: dict[str, float] = {}
        for raw_etf, pct in percents.items():
            etf = normalize_ticker(raw_etf)
            if etf not in index.forward:
                problems.append(f"{raw_etf}: not a loaded ETF")
                continue
            try:
                value = float(pct)
            except (TypeError, ValueError):
                problems.append(f"{etf}: allocation {pct!r} is not a number")
                continue
            if math.isnan(value) or math.isinf(value):
                problems.append(f"{etf}: allocation must be finite")
            elif value < 0:
                problems.append(f"{etf}: allocation {value}% is negative")
            elif value > 100:
                problems.append(f"{etf}: allocation {value}% exceeds 100%")
            elif value > 0:
                if etf in clean:
                    problems.append(f"{etf}: listed more than once")
                clean[etf] = value
        total = sum(clean.values())
        if not problems:
            if not clean:
                problems.append("allocate a positive percentage to at least one ETF")
            elif abs(total - 100) > SUM_TOLERANCE_PCT + 1e-9:  # 1e-9 absorbs float error
                problems.append(f"allocations sum to {total:.2f}%, not 100%")
        if problems:
            raise PortfolioError("; ".join(problems))
        return cls({etf: pct / 100 for etf, pct in clean.items()})

    def exposures(self, index: HoldingsIndex) -> dict[str, float]:
        """Look-through exposure e_j for every stock held by any chosen ETF.

        Uses the forward index: for each ETF i, add a_i * w_ij to stock j.
        Time O(sum of h_i over chosen ETFs).
        """
        exposure: dict[str, float] = defaultdict(float)
        for etf, a in self.allocations.items():
            for ticker, w in index.forward[etf].items():
                exposure[ticker] += a * w
        return dict(exposure)

    def contributions(self, index: HoldingsIndex, ticker: str) -> dict[str, float]:
        """Per-ETF contribution a_i * w_ij to stock j, via the inverted index.

        Only ETFs that are both in the portfolio and hold the stock appear.
        Time O(1 + k).
        """
        holders = index.holders(ticker)
        return {etf: self.allocations[etf] * w for etf, w in holders.items() if etf in self.allocations}

    def residual(self, index: HoldingsIndex) -> float:
        """Share of the portfolio not in any included equity holding."""
        return 1.0 - sum(self.exposures(index).values())
