"""Builders for small hand-made ETFs used by the algorithm tests (synthetic)."""

from __future__ import annotations

import random
from datetime import date

from etf_analyzer.index import HoldingsIndex
from etf_analyzer.models import ETF, CleaningReport, Holding


def make_etf(ticker: str, weights: dict[str, float], sectors: dict[str, str] | None = None,
             names: dict[str, str] | None = None) -> ETF:
    """ETF whose holdings have exactly the given total-fund weights (fractions).

    Market values are weight * 1,000,000 so total market value is 1,000,000;
    any weight sum below 1 is implicitly cash. Names default to "<T> CORP".
    """
    sectors, names = sectors or {}, names or {}
    holdings = {
        t: Holding(ticker=t, name=names.get(t, f"{t} CORP"), sector=sectors.get(t, "Unknown"),
                   market_value=w * 1_000_000, weight=w)
        for t, w in weights.items()
    }
    return ETF(ticker=ticker, name=f"{ticker} fixture", as_of=date(2026, 12, 7),
               total_market_value=1_000_000, holdings=holdings, report=CleaningReport())


def random_etfs(seed: int, n_etfs: int = 8, universe: int = 60, max_holdings: int = 40) -> dict[str, ETF]:
    """Random overlapping funds with a fixed seed (for agreement tests)."""
    rng = random.Random(seed)
    tickers = [f"S{i:03d}" for i in range(universe)]
    out = {}
    for e in range(n_etfs):
        chosen = rng.sample(tickers, rng.randint(0, max_holdings))
        raw = [rng.random() for _ in chosen]
        scale = rng.uniform(0.9, 1.0) / (sum(raw) or 1)
        out[f"F{e}"] = make_etf(f"F{e}", {t: r * scale for t, r in zip(chosen, raw)})
    return out


def build_ab_index() -> HoldingsIndex:
    """Proposal example: A = {X: 50%, Y: 50%}, B = {X: 80%, Z: 20%}."""
    return HoldingsIndex({
        "A": make_etf("A", {"X": 0.5, "Y": 0.5}, {"X": "Tech", "Y": "Energy"}),
        "B": make_etf("B", {"X": 0.8, "Z": 0.2}, {"X": "Tech", "Z": "Unknown"}),
    })


def build_cash_index() -> HoldingsIndex:
    """Funds that hold cash: A = {X: 10%, Y: 85%} (5% cash), B = {X: 20%, W: 78%} (2% cash)."""
    return HoldingsIndex({
        "A": make_etf("A", {"X": 0.10, "Y": 0.85}),
        "B": make_etf("B", {"X": 0.20, "W": 0.78}),
    })
