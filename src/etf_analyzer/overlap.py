"""Holdings overlap between ETFs (set-based and weight-based).

For ETFs A and B with holdings sets H_A, H_B:

    common holdings    |H_A ∩ H_B|
    Jaccard            |H_A ∩ H_B| / |H_A ∪ H_B|; defined as 0.0 when both are empty
    weighted overlap   sum over t in H_A ∩ H_B of min(q_A[t], q_B[t])

where q is the EQUITY-NORMALISED weight (q = h / sum of h over the fund's
kept equity holdings), so weighted overlap lies in [0, 1] and equals 1 for a
fund compared with itself. Jaccard counts names; weighted overlap counts
money. They are different metrics and neither is return correlation.
"""

from __future__ import annotations

from dataclasses import dataclass
from itertools import combinations

from .index import HoldingsIndex


@dataclass(frozen=True)
class OverlapResult:
    """Overlap between two ETFs.

    Invariants: ``0 <= jaccard <= 1``; ``0 <= weighted_overlap <= 1``;
    ``common <= min(size_a, size_b)``; ``only_a == size_a - common`` and
    ``only_b == size_b - common``; swapping a and b swaps sizes and
    leaves ``common``, ``jaccard`` and ``weighted_overlap`` unchanged.
    """

    etf_a: str
    etf_b: str
    size_a: int
    size_b: int
    common: int
    only_a: int
    only_b: int
    jaccard: float
    weighted_overlap: float


def jaccard(a: set[str], b: set[str]) -> float:
    """|a ∩ b| / |a ∪ b|; 0.0 when both sets are empty. O(min(|a|,|b|)) for
    the intersection plus O(|a|+|b|) for the union."""
    union = len(a | b)
    return len(a & b) / union if union else 0.0


def weighted_overlap(qa: dict[str, float], qb: dict[str, float]) -> float:
    """Sum of min(q_A, q_B) over common tickers; iterates the smaller dict,
    O(min(h_a, h_b)) average time. Inputs should be equity-normalised."""
    small, large = (qa, qb) if len(qa) <= len(qb) else (qb, qa)
    return sum(min(w, large[t]) for t, w in small.items() if t in large)


def overlap(index: HoldingsIndex, etf_a: str, etf_b: str) -> OverlapResult:
    """All overlap metrics for one pair of loaded ETFs."""
    sa, sb = set(index.forward[etf_a]), set(index.forward[etf_b])
    common = len(sa & sb)
    return OverlapResult(
        etf_a, etf_b, len(sa), len(sb), common, len(sa) - common, len(sb) - common,
        jaccard(sa, sb), weighted_overlap(index.normalized(etf_a), index.normalized(etf_b)),
    )


def common_holdings(index: HoldingsIndex, etf_a: str, etf_b: str) -> list[tuple[str, float, float, float]]:
    """(ticker, q_A, q_B, min) for common holdings, largest min first then ticker."""
    qa, qb = index.normalized(etf_a), index.normalized(etf_b)
    rows = [(t, qa[t], qb[t], min(qa[t], qb[t])) for t in qa.keys() & qb.keys()]
    return sorted(rows, key=lambda r: (-r[3], r[0]))


def unique_holdings(index: HoldingsIndex, etf_a: str, etf_b: str) -> list[tuple[str, float]]:
    """(ticker, q_A) for holdings of A that B does not hold, largest first."""
    qa, fb = index.normalized(etf_a), index.forward[etf_b]
    return sorted(((t, q) for t, q in qa.items() if t not in fb), key=lambda r: (-r[1], r[0]))


def overlap_matrix(index: HoldingsIndex, etfs: list[str]) -> dict[tuple[str, str], OverlapResult]:
    """Overlap for every ordered pair including the diagonal.

    Computes E(E-1)/2 unordered pairs and mirrors them, so the matrix is
    symmetric by construction.
    """
    out: dict[tuple[str, str], OverlapResult] = {}
    for a in etfs:
        out[(a, a)] = overlap(index, a, a)
    for a, b in combinations(etfs, 2):
        r = overlap(index, a, b)
        out[(a, b)] = r
        out[(b, a)] = OverlapResult(b, a, r.size_b, r.size_a, r.common, r.only_b, r.only_a,
                                    r.jaccard, r.weighted_overlap)
    return out
