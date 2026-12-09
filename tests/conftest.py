"""Shared fixtures. Small funds below are synthetic, with hand-computed answers."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent))

from helpers import build_ab_index, build_cash_index  # noqa: E402


@pytest.fixture
def ab_index():
    """Proposal example: A = {X: 50%, Y: 50%}, B = {X: 80%, Z: 20%}."""
    return build_ab_index()


@pytest.fixture
def cash_index():
    """A = {X: 10%, Y: 85%} (5% cash), B = {X: 20%, W: 78%} (2% cash)."""
    return build_cash_index()
