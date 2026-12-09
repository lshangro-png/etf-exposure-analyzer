"""A user portfolio of ETFs and its look-through stock exposure.

Definitions (SPEC.md, section 2.5):

    allocation a_j   fraction of the portfolio invested in ETF j (sum a_j = 1)
    weight h(j,i)    fraction of ETF j's total market value in security i
    exposure x(i)    = sum_j a_j * h(j,i)   (fraction of the whole portfolio)
    residual         = 1 - sum_i x(i) = sum_j a_j * (1 - coverage_j):
                       the chosen funds' assets not included in the equity
                       analysis (cash, derivatives and rows excluded by
                       cleaning, which can include equity rows)

Allocations are entered in percent and must sum to 100 % +/- 0.01 pp; any
other input raises ``PortfolioError``. An accepted total such as 100.01 % is
then divided by itself so the stored fractions sum to exactly 1 (a change of
at most 0.01 % of each allocation). This keeps the residual equal to the
funds' assets outside the equity analysis: no unallocated or over-allocated
sliver is mixed into it.
"""

from __future__ import annotations

import math
from collections import defaultdict
from collections.abc import Mapping
from dataclasses import dataclass
from types import MappingProxyType

from .index import HoldingsIndex, normalize_ticker

SUM_TOLERANCE_PCT = 0.01  # allocations must sum to 100 % +/- 0.01 percentage points
_FLOAT_SLACK = 1e-9       # absorbs float error in sums like 33.34 + 66.67


class PortfolioError(ValueError):
    """Raised for allocations that violate the Portfolio invariants."""


@dataclass(frozen=True)
class Portfolio:
    """ETF allocations as fractions of the portfolio.

    Invariants (checked in ``__post_init__``, so they hold however the object
    is built):
        * every value is a finite fraction in (0, 1] (zero allocations are
          dropped by ``from_percent``; negative ones are rejected: no shorting
          or leverage);
        * values sum to 1 within 1e-9;
        * ``allocations`` is a read-only mapping (``MappingProxyType``), so the
          frozen dataclass is really immutable.
    Membership of each ETF in a particular ``HoldingsIndex`` is checked by
    ``from_percent`` and ``PortfolioAnalyzer``, which receive the index.
    """

    allocations: Mapping[str, float]

    def __post_init__(self) -> None:
        alloc = dict(self.allocations)
        if not alloc:
            raise PortfolioError("a portfolio needs at least one ETF")
        bad = [e for e, a in alloc.items() if not (math.isfinite(a) and 0 < a <= 1)]
        if bad:
            raise PortfolioError(f"allocations must be fractions in (0, 1]: {sorted(bad)}")
        if abs(sum(alloc.values()) - 1) > _FLOAT_SLACK:
            raise PortfolioError(f"allocations must sum to 1, got {sum(alloc.values())}")
        object.__setattr__(self, "allocations", MappingProxyType(alloc))

    @classmethod
    def from_percent(cls, percents: dict[str, float], index: HoldingsIndex) -> "Portfolio":
        """Validate percentage allocations and build a Portfolio.

        Raises:
            PortfolioError: listing every problem found (unknown ETF,
            non-numeric/NaN, negative, above 100, listed twice, nothing
            allocated, or a total outside 100 % +/- 0.01 pp).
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
            elif abs(total - 100) > SUM_TOLERANCE_PCT + _FLOAT_SLACK:
                problems.append(f"allocations sum to {total:.2f}%, not 100%")
        if problems:
            raise PortfolioError("; ".join(problems))
        return cls({etf: pct / total for etf, pct in clean.items()})

    def exposures(self, index: HoldingsIndex) -> dict[str, float]:
        """Look-through exposure x(i) for every security held by any chosen ETF.

        Uses the forward index: for each ETF j, add a_j * h(j,i) to security i.
        Time O(sum of h_j over chosen ETFs).
        """
        exposure: dict[str, float] = defaultdict(float)
        for etf, a in self.allocations.items():
            for ticker, w in index.forward[etf].items():
                exposure[ticker] += a * w
        return dict(exposure)

    def contributions(self, index: HoldingsIndex, key: str) -> dict[str, float]:
        """Per-ETF contribution a_j * h(j,i) to security i, via the inverted index.

        Only ETFs that are both in the portfolio and hold the security appear;
        they add up to x(i). Time O(1 + k).
        """
        holders = index.inverted.get(normalize_ticker(key), {})
        return {etf: self.allocations[etf] * w for etf, w in holders.items() if etf in self.allocations}

    def residual(self, index: HoldingsIndex) -> float:
        """Share of the portfolio not in any included equity holding:
        sum_j a_j * (1 - coverage_j), computed as 1 - sum_i x(i)."""
        return 1.0 - sum(self.exposures(index).values())
