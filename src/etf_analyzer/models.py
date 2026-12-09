"""Domain objects for ETF holdings.

This module defines the two core value objects used everywhere else:

* ``Holding`` -- one equity security held by one ETF, with its weight.
* ``ETF``     -- one fund: its metadata, its cleaned equity holdings, and the
  record of what the cleaning step removed.

Weight convention (used throughout the project):
    A weight is a plain fraction of the fund's *total* market value, i.e. the
    sum of the "Market Value" column over every row of the iShares file
    (equities, cash, money-market, collateral). 0.0801 means 8.01 %.
    Equity weights are therefore NOT renormalised to sum to 1; the gap
    ``1 - ETF.equity_weight_total`` is the fund's residual: assets not included
    in the equity analysis (cash, derivatives and rows excluded by cleaning,
    which can include equity rows), not necessarily all non-equity.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date
from functools import lru_cache

# Words that change how a name is written, not which security it is.
_LEGAL_SUFFIXES = frozenset({
    "INC", "INCORPORATED", "CORP", "CORPORATION", "CO", "COMPANY", "LTD", "LIMITED",
    "PLC", "LLC", "LP", "NV", "SA", "AG", "THE",
})


@lru_cache(maxsize=None)
def canonical_name(name: str) -> str:
    """Security name with harmless spelling differences removed, used to decide
    whether two rows that share a ticker are the same security (SPEC 2.6).

    Upper-cases, drops dots, treats other punctuation as spaces, writes
    ``CLASS`` as ``CL`` and drops legal-form words (INC, CORP, CO, LTD, ...).
    Words that name a different instrument -- ``CVR``, ``RIGHTS``, ``WARRANT``,
    a different class letter -- are kept, so those names stay different.

    >>> canonical_name("Apple Inc.") == canonical_name("APPLE INC")
    True
    >>> canonical_name("CHINOOK THERAPEUTICS INC CVR")
    'CHINOOK THERAPEUTICS CVR'
    """
    text = name.upper().replace(".", "").replace("&", " AND ")
    words = ["CL" if w == "CLASS" else w for w in re.sub(r"[^A-Z0-9]+", " ", text).split()]
    kept = [w for w in words if w not in _LEGAL_SUFFIXES]
    return " ".join(kept or words)


@dataclass(frozen=True)
class Holding:
    """One equity position inside one ETF.

    Invariants:
        * ``ticker`` is a non-empty, upper-case string with surrounding
          whitespace removed; it is the security identifier (see SPEC.md,
          "Security identification").
        * ``weight`` is a fraction of the fund's total market value and
          satisfies ``0.0 <= weight <= 1.0``.
        * ``market_value`` is in USD and is ``>= 0``.
        * ``reported_weight_pct`` is the issuer's rounded percentage, kept
          only for validation; it may be ``None`` when the file shows "-".
        * ``sector`` is the issuer's sector label, or "Unknown" when the file
          leaves it blank or shows "-" (never inferred).
    """

    ticker: str
    name: str
    sector: str
    market_value: float
    weight: float
    reported_weight_pct: float | None = None
    exchange: str = ""

    def __post_init__(self) -> None:
        if not self.ticker or self.ticker != self.ticker.strip().upper():
            raise ValueError(f"ticker must be non-empty, stripped, upper-case: {self.ticker!r}")
        if not 0.0 <= self.weight <= 1.0:
            raise ValueError(f"weight must be a fraction in [0, 1], got {self.weight} for {self.ticker}")
        if self.market_value < 0:
            raise ValueError(f"market_value must be >= 0, got {self.market_value} for {self.ticker}")


@dataclass
class CleaningReport:
    """What the cleaning step kept and removed for one ETF file.

    Invariants:
        * Every raw holdings row is either kept or excluded:
          ``raw_rows == kept_source_rows + sum(excluded.values())``.
        * Exact duplicate rows are merged, so the number of holdings is
          ``kept_source_rows - merged_duplicates``.
        * Every key of ``excluded`` is a reason code listed in SPEC.md.
        * Market values are USD; ``excluded_market_value`` maps the same
          reason codes to the total market value they removed.
    """

    raw_rows: int = 0
    kept_source_rows: int = 0
    merged_duplicates: int = 0
    excluded: dict[str, int] = field(default_factory=dict)
    excluded_market_value: dict[str, float] = field(default_factory=dict)
    weight_check_max_abs_diff_pct: float | None = None
    warnings: list[str] = field(default_factory=list)

    def exclude(self, reason: str, market_value: float) -> None:
        """Record one removed row under ``reason``."""
        self.excluded[reason] = self.excluded.get(reason, 0) + 1
        self.excluded_market_value[reason] = self.excluded_market_value.get(reason, 0.0) + market_value


@dataclass
class ETF:
    """One exchange-traded fund and its cleaned equity holdings.

    Invariants:
        * ``holdings`` maps ticker -> Holding and each key equals
          ``holdings[key].ticker`` (one Holding per security per fund).
        * ``total_market_value > 0`` and is the denominator of every weight.
        * ``equity_weight_total`` (sum of holding weights) is ``<= 1`` up to
          floating-point error; the remainder is cash/derivatives/excluded rows.
    """

    ticker: str
    name: str
    as_of: date
    total_market_value: float
    holdings: dict[str, Holding]
    report: CleaningReport
    source_file: str = ""

    @property
    def equity_weight_total(self) -> float:
        """Sum of equity weights (fraction of fund total market value)."""
        return sum(h.weight for h in self.holdings.values())

    @property
    def tickers(self) -> set[str]:
        """Set of security identifiers held by this fund."""
        return set(self.holdings)

    def __len__(self) -> int:
        return len(self.holdings)
