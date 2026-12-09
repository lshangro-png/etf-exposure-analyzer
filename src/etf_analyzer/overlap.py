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

from collections.abc import Mapping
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


def jaccard_from_counts(common: int, size_a: int, size_b: int) -> float:
    """|A ∩ B| / |A ∪ B| with |A ∪ B| = |A| + |B| - |A ∩ B|; 0.0 if both empty."""
    union = size_a + size_b - common
    return common / union if union else 0.0


def jaccard(a: set[str], b: set[str]) -> float:
    """|a ∩ b| / |a ∪ b|; 0.0 when both sets are empty. O(min(|a|, |b|)):
    only the intersection is built."""
    return jaccard_from_counts(len(a & b), len(a), len(b))


def weighted_overlap(qa: Mapping[str, float], qb: Mapping[str, float]) -> float:
    """Sum of min(q_A, q_B) over common keys. Iterates the smaller mapping:
    O(min(h_a, h_b)) average time *given* normalised inputs (normalising a
    fund first costs O(h)). Inputs should be equity-normalised."""
    small, large = (qa, qb) if len(qa) <= len(qb) else (qb, qa)
    return sum(min(w, large[t]) for t, w in small.items() if t in large)


def _result(a: str, b: str, qa: Mapping[str, float], qb: Mapping[str, float]) -> OverlapResult:
    """Overlap from two normalised weight maps (their keys are the holdings sets).
    O(min(h_a, h_b)): one intersection, sizes from len()."""
    common = len(qa.keys() & qb.keys())
    return OverlapResult(a, b, len(qa), len(qb), common, len(qa) - common, len(qb) - common,
                         jaccard_from_counts(common, len(qa), len(qb)), weighted_overlap(qa, qb))


def overlap(index: HoldingsIndex, etf_a: str, etf_b: str) -> OverlapResult:
    """All overlap metrics for one pair of loaded ETFs: O(h_a + h_b) including
    normalisation."""
    return _result(etf_a, etf_b, index.normalized(etf_a), index.normalized(etf_b))


def common_holdings(index: HoldingsIndex, etf_a: str, etf_b: str) -> list[tuple[str, float, float, float]]:
    """(key, q_A, q_B, min) for common holdings, largest min first then key.
    O(h_a + h_b + c log c) for c common holdings."""
    qa, qb = index.normalized(etf_a), index.normalized(etf_b)
    rows = [(t, qa[t], qb[t], min(qa[t], qb[t])) for t in qa.keys() & qb.keys()]
    return sorted(rows, key=lambda r: (-r[3], r[0]))


def unique_holdings(index: HoldingsIndex, etf_a: str, etf_b: str) -> list[tuple[str, float]]:
    """(key, q_A) for holdings of A that B does not hold, largest first."""
    qa, fb = index.normalized(etf_a), index.forward[etf_b]
    return sorted(((t, q) for t, q in qa.items() if t not in fb), key=lambda r: (-r[1], r[0]))


def overlap_matrix(index: HoldingsIndex, etfs: list[str]) -> dict[tuple[str, str], OverlapResult]:
    """Overlap for every ordered pair including the diagonal.

    Each fund is normalised once (O(sum of h_j)), then the E(E-1)/2 unordered
    pairs are computed (O(min(h_a, h_b)) each) and mirrored, so the matrix is
    symmetric by construction. Total O(sum h_j + E^2 * max h).
    """
    q = {e: index.normalized(e) for e in etfs}
    out: dict[tuple[str, str], OverlapResult] = {}
    for a in etfs:
        out[(a, a)] = _result(a, a, q[a], q[a])
    for a, b in combinations(etfs, 2):
        r = _result(a, b, q[a], q[b])
        out[(a, b)] = r
        out[(b, a)] = OverlapResult(b, a, r.size_b, r.size_a, r.common, r.only_b, r.only_a,
                                    r.jaccard, r.weighted_overlap)
    return out
