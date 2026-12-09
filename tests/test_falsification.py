"""The SPEC.md falsification line, checked directly.

    On any valid allocation, if the exposure engine reports a security
    exposure that differs by more than 1e-10 from sum_j a_j * h(j, i)
    computed independently by an exhaustive scan of the cleaned holdings, or
    if the inverted-index lookup returns a different set of ETFs or weights
    than that scan, the system does not meet its spec.

The reference implementation below reads ``ETF.holdings`` directly; it does
not use the forward index, the inverted index or ``Portfolio.exposures``.
It works per ticker, so a ticker that the index splits into several
securities (SPEC 2.6, e.g. ADRO) is compared as the sum of its variants;
the split itself is tested in test_identity.py. Runs on synthetic funds
always, and on the real snapshot when data/raw has it.
"""

import random
from collections import defaultdict
from pathlib import Path

import pytest

from helpers import random_etfs
from etf_analyzer.index import HoldingsIndex
from etf_analyzer.loader import load_directory
from etf_analyzer.portfolio import Portfolio

TOL = 1e-10
RAW = Path(__file__).resolve().parents[1] / "data" / "raw"


def reference_exposures(etfs, allocations):
    """sum_j a_j * h(j, i) by scanning every holding of every chosen fund."""
    out = defaultdict(float)
    for etf_name, a in allocations.items():
        for holding in etfs[etf_name].holdings.values():
            out[holding.ticker] += a * holding.weight
    return dict(out)


def reference_holders(etfs, ticker):
    return {name: h.weight for name, e in etfs.items() for h in e.holdings.values() if h.ticker == ticker}


def by_ticker(exposures):
    """Sum security keys back to tickers ("ADRO~X" and "ADRO~Y" -> "ADRO")."""
    out = defaultdict(float)
    for key, x in exposures.items():
        out[key.split("~")[0]] += x
    return dict(out)


def holders_by_ticker(index, ticker):
    """Union of the holders of every security key a ticker resolves to."""
    out = {}
    for key in index.resolve(ticker):
        for etf, w in index.holders(key).items():
            assert etf not in out, f"{etf} holds two variants of {ticker}"
            out[etf] = w
    return out


def assert_contract(etfs, allocations_pct):
    index = HoldingsIndex(etfs)
    portfolio = Portfolio.from_percent(allocations_pct, index)
    got = by_ticker(portfolio.exposures(index))
    want = reference_exposures(etfs, portfolio.allocations)
    assert got.keys() == want.keys()
    worst = max((abs(got[t] - want[t]) for t in want), default=0.0)
    assert worst <= TOL, f"exposure differs by {worst}"
    for t in list(want)[:500] + ["NOT_A_TICKER"]:
        assert holders_by_ticker(index, t) == reference_holders(etfs, t)


def random_allocation(rng, names):
    chosen = rng.sample(names, rng.randint(1, len(names)))
    raw = [rng.randint(1, 100) for _ in chosen]
    pct = [round(100 * r / sum(raw), 2) for r in raw]
    pct[-1] = round(100 - sum(pct[:-1]), 2)
    return dict(zip(chosen, pct))


@pytest.mark.parametrize("seed", range(25))
def test_falsification_line_on_random_synthetic_funds(seed):
    etfs = {k: v for k, v in random_etfs(seed).items() if v.holdings}
    assert_contract(etfs, random_allocation(random.Random(seed), sorted(etfs)))


@pytest.mark.skipif(not list(RAW.glob("*_holdings.csv")),
                    reason="real data not downloaded; run scripts/fetch_holdings.py")
def test_falsification_line_on_real_snapshot():
    etfs = load_directory(RAW)
    rng = random.Random(507)
    names = sorted(etfs)
    allocations = [{n: round(100 / len(names), 6) for n in names}] + [random_allocation(rng, names) for _ in range(10)]
    allocations[0][names[-1]] = 100 - sum(v for k, v in allocations[0].items() if k != names[-1])
    for alloc in allocations:
        assert_contract(etfs, alloc)
    index = HoldingsIndex(etfs)
    tickers = {t for e in etfs.values() for t in e.holdings}
    for t in tickers:  # every ticker in the snapshot
        assert holders_by_ticker(index, t) == reference_holders(etfs, t)
    for key in index.inverted:  # and the three lookup methods agree on every key
        assert index.holders(key) == index.holders_probe(key) == index.holders_scan(key)
