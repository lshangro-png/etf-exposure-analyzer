"""Set and weighted overlap between ETFs (SPEC A, C)."""

import pytest

from helpers import make_etf
from etf_analyzer.index import HoldingsIndex
from etf_analyzer.overlap import (common_holdings, jaccard, overlap, overlap_matrix,
                                  unique_holdings, weighted_overlap)


def test_proposal_example_jaccard_and_weighted_overlap(ab_index):
    r = overlap(ab_index, "A", "B")
    assert (r.common, r.only_a, r.only_b) == (1, 1, 1)
    assert r.jaccard == pytest.approx(1 / 3)
    assert r.weighted_overlap == pytest.approx(0.5)  # min(0.5, 0.8) on X


def test_no_common_holdings():
    idx = HoldingsIndex({"A": make_etf("A", {"X": 1.0}), "B": make_etf("B", {"Y": 1.0})})
    r = overlap(idx, "A", "B")
    assert (r.common, r.jaccard, r.weighted_overlap) == (0, 0.0, 0.0)


def test_identical_funds_overlap_fully():
    w = {"X": 0.3, "Y": 0.7}
    idx = HoldingsIndex({"A": make_etf("A", w), "B": make_etf("B", w)})
    r = overlap(idx, "A", "B")
    assert r.jaccard == 1.0 and r.weighted_overlap == pytest.approx(1.0)


def test_same_names_different_weights_jaccard_one_weighted_below_one():
    idx = HoldingsIndex({"A": make_etf("A", {"X": 0.9, "Y": 0.1}),
                         "B": make_etf("B", {"X": 0.1, "Y": 0.9})})
    r = overlap(idx, "A", "B")
    assert r.jaccard == 1.0
    assert r.weighted_overlap == pytest.approx(0.2)


def test_weighted_overlap_uses_equity_normalized_weights(cash_index):
    # q_A[X] = 0.10/0.95, q_B[X] = 0.20/0.98 -> min is q_A[X]; raw h would give 0.10.
    r = overlap(cash_index, "A", "B")
    assert r.weighted_overlap == pytest.approx(0.10 / 0.95)
    assert overlap(cash_index, "A", "A").weighted_overlap == pytest.approx(1.0)


def test_empty_sets_have_zero_jaccard():
    assert jaccard(set(), set()) == 0.0
    assert weighted_overlap({}, {}) == 0.0


def test_matrix_is_symmetric_with_unit_diagonal(ab_index, cash_index):
    m = overlap_matrix(ab_index, ["A", "B"])
    assert m[("A", "A")].jaccard == 1.0 and m[("B", "B")].weighted_overlap == pytest.approx(1.0)
    assert m[("A", "B")].jaccard == m[("B", "A")].jaccard
    assert m[("A", "B")].weighted_overlap == m[("B", "A")].weighted_overlap
    assert m[("B", "A")].only_a == m[("A", "B")].only_b


def test_common_and_unique_listings(ab_index):
    assert common_holdings(ab_index, "A", "B") == [("X", 0.5, 0.8, 0.5)]
    assert unique_holdings(ab_index, "A", "B") == [("Y", 0.5)]
    assert unique_holdings(ab_index, "B", "A") == [("Z", 0.2)]
