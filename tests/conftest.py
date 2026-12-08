"""Shared fixtures. Small funds below are synthetic, with hand-computed answers."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent))

from helpers import make_etf  # noqa: E402
from etf_analyzer.index import HoldingsIndex  # noqa: E402


@pytest.fixture
def ab_index():
    """Proposal example: A = {X: 50%, Y: 50%}, B = {X: 80%, Z: 20%}."""
    return HoldingsIndex({
        "A": make_etf("A", {"X": 0.5, "Y": 0.5}, {"X": "Tech", "Y": "Energy"}),
        "B": make_etf("B", {"X": 0.8, "Z": 0.2}, {"X": "Tech", "Z": "Unknown"}),
    })


@pytest.fixture
def cash_index():
    """Funds that hold cash: A = {X: 10%, Y: 85%} (5% cash), B = {X: 20%, W: 78%} (2% cash)."""
    return HoldingsIndex({
        "A": make_etf("A", {"X": 0.10, "Y": 0.85}),
        "B": make_etf("B", {"X": 0.20, "W": 0.78}),
    })
