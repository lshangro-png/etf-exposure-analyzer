"""Short plain-English findings generated from computed results.

Every sentence is filled in from numbers the analysis already produced
(``ConcentrationReport``, ``OverlapResult``); nothing is estimated, and no
language model is involved. The same inputs always give the same text.
"""

from __future__ import annotations

from .concentration import ConcentrationReport
from .overlap import OverlapResult


def _pct(x: float, digits: int = 1) -> str:
    return f"{100 * x:.{digits}f}%"


def portfolio_insights(r: ConcentrationReport, largest_via: int) -> list[str]:
    """Findings for one portfolio. ``largest_via`` = number of the portfolio's
    ETFs that hold its largest security."""
    out = []
    repeats = r.position_records - r.distinct_securities
    if repeats > 0:
        out.append(f"{repeats:,} of your {r.position_records:,} ETF positions are the same security held "
                   "again through another ETF, so you own fewer different companies than the fund "
                   "count suggests.")
    out.append(f"Your money is spread like {r.effective_n:.1f} equally weighted securities "
               f"(effective holdings), even though you hold {r.distinct_securities:,}.")
    if r.best_single_fund_effective_n > 0:
        if r.effective_n < r.best_single_fund_effective_n - 0.05:
            out.append(f"That is less spread out than the most diversified single ETF in your mix "
                       f"({r.best_single_fund_effective_n:.1f}): combining these funds concentrated "
                       "your money rather than diversifying it.")
        elif r.effective_n > r.best_single_fund_effective_n + 0.05:
            out.append(f"That is more spread out than any single ETF in your mix "
                       f"(best: {r.best_single_fund_effective_n:.1f}).")
    if r.largest_security[0]:
        via = f", held through {largest_via} of your ETFs" if largest_via > 1 else ""
        out.append(f"Your 10 largest securities are {_pct(r.top[10])} of the portfolio; the largest, "
                   f"{r.largest_security[0]}, is {_pct(r.largest_security[1], 2)}{via}.")
    return out


def overlap_insight(r: OverlapResult) -> str:
    """One sentence contrasting shared names (Jaccard) with shared money."""
    a, b = r.etf_a, r.etf_b
    if r.etf_a == r.etf_b:
        return f"{a} compared with itself overlaps completely."
    if r.common == 0:
        return f"{a} and {b} have no holdings in common."
    text = (f"{a} and {b} share {r.common:,} securit{'y' if r.common == 1 else 'ies'}: {_pct(r.jaccard)} of all the names in either fund, "
            f"but {_pct(r.weighted_overlap)} of the money.")
    if r.weighted_overlap >= 0.5 > r.jaccard:
        text += " The shared securities are the big ones, so owning both adds little diversification."
    elif r.weighted_overlap < 0.2:
        text += " Most of their money is in different securities."
    return text


def comparison_insight(a: ConcentrationReport, b: ConcentrationReport) -> str:
    """One sentence comparing breadth (number of securities) with effective holdings."""
    if a.distinct_securities == b.distinct_securities:
        more, fewer, m, f = ("A", "B", a, b) if a.effective_n >= b.effective_n else ("B", "A", b, a)
        return (f"Both hold {a.distinct_securities:,} securities; Portfolio {more} spreads its money more "
                f"evenly ({m.effective_n:.1f} vs {f.effective_n:.1f} effective holdings).")
    more, fewer, m, f = ("A", "B", a, b) if a.distinct_securities > b.distinct_securities else ("B", "A", b, a)
    verdict = "but has fewer" if m.effective_n < f.effective_n else "and has more"
    return (f"Portfolio {more} holds more securities ({m.distinct_securities:,} vs {f.distinct_securities:,}) "
            f"{verdict} effective holdings ({m.effective_n:.1f} vs {f.effective_n:.1f}) "
            f"than Portfolio {fewer}.")
