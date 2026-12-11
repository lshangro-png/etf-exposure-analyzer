"""Reproducible timing of the inverted index against the two baselines.

Measured on two kinds of input, always kept apart in the output:

* ``real``      -- the cleaned iShares snapshot, growing the fund set one ETF
  at a time in manifest order (E = 1..18).
* ``synthetic`` -- generated funds (fixed seed) to see behaviour beyond the
  real data's size. Synthetic funds are never used for portfolio analysis.

Method: data are loaded before timing (file I/O excluded); each measurement
runs a whole query workload and is repeated ``repeats`` times; the median is
reported, in seconds. Workloads use a fixed random seed. Before timing, every
workload is checked for identical answers across the three methods.
"""

from __future__ import annotations

import platform
import random
import statistics
import sys
import time
import tracemalloc
from datetime import datetime, timezone
from typing import Callable

from .index import Forward, Inverted, build_inverted, build_records, query_inverted, query_probe, query_scan

SEED = 507


def median_time(fn: Callable[[], object], repeats: int) -> float:
    """Median wall time (perf_counter) of ``fn()`` over ``repeats`` runs."""
    times = []
    for _ in range(repeats):
        start = time.perf_counter()
        fn()
        times.append(time.perf_counter() - start)
    return statistics.median(times)


def retained_bytes(builder: Callable[[], object]) -> int:
    """Bytes still allocated after ``builder()`` returns (tracemalloc), i.e.
    the memory the built structure keeps alive."""
    tracemalloc.start()
    obj = builder()
    current, _peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    del obj
    return current


def workloads(forward: Forward, n: int, rng: random.Random) -> dict[str, list[str]]:
    """Query lists: popular (held by most funds), rare (held by one fund),
    missing (not held anywhere) and mixed (uniform over held tickers)."""
    inverted = build_inverted(forward)
    by_k = sorted(inverted, key=lambda t: (-len(inverted[t]), t))
    rare = sorted(t for t, h in inverted.items() if len(h) == 1) or by_k[-n:]
    popular = by_k[: max(1, min(n, len(by_k) // 10 or 1))]
    universe = sorted(inverted)
    return {
        "popular": [rng.choice(popular) for _ in range(n)],
        "rare": [rng.choice(rare) for _ in range(n)],
        "missing": [f"ZZMISSING{i}" for i in range(n)],
        "mixed": [rng.choice(universe) for _ in range(n)],
    }


def check_agreement(forward: Forward, queries: list[str]) -> None:
    """Raise AssertionError if the three methods disagree on any query."""
    inverted, records = build_inverted(forward), build_records(forward)
    for t in queries:
        a = query_inverted(inverted, t)
        if a != query_probe(forward, t) or a != query_scan(records, t):
            raise AssertionError(f"methods disagree on {t!r}")


def time_queries(forward: Forward, queries: list[str], repeats: int, scan: bool = True) -> dict[str, float]:
    """Median seconds per query for each method over one workload."""
    inverted, records = build_inverted(forward), build_records(forward)
    n = len(queries)
    out = {
        "inverted": median_time(lambda: [query_inverted(inverted, t) for t in queries], repeats) / n,
        "probe": median_time(lambda: [query_probe(forward, t) for t in queries], repeats) / n,
    }
    if scan:
        out["scan"] = median_time(lambda: [query_scan(records, t) for t in queries], repeats) / n
    return out


def contribution_table(forward: Forward, allocations: dict[str, float], method: str,
                       inverted: Inverted | None = None, records: list | None = None) -> list[tuple]:
    """The core of the exposure table, built with one lookup method.

    Computes x(i) from the forward index, sorts securities by exposure, then
    looks up each security's holders with ``method`` ("inverted", "probe" or
    "scan") and keeps the portfolio's ETFs: U lookups in total. Returns
    (key, x, {etf: contribution}) rows, identical for every method.
    """
    exposure: dict[str, float] = {}
    for etf, a in allocations.items():
        for key, w in forward[etf].items():
            exposure[key] = exposure.get(key, 0.0) + a * w
    ranked = sorted(exposure.items(), key=lambda kv: (-kv[1], kv[0]))
    rows = []
    for key, x in ranked:
        if method == "inverted":
            holders = inverted.get(key, {})
        elif method == "probe":
            holders = query_probe(forward, key)
        else:
            holders = query_scan(records, key)
        rows.append((key, x, {e: allocations[e] * w for e, w in holders.items() if e in allocations}))
    return rows


def snapshot_description(index) -> dict:
    """The dataset a benchmark runs on: E, N, U and the holdings dates of a
    ``HoldingsIndex``. Saved with the results so the app can tell whether
    they still describe the loaded snapshot."""
    return {"E": index.num_etfs, "N": index.num_records, "U": index.num_securities,
            "as_of": sorted({e.as_of.isoformat() for e in index.etfs.values()})}


def dataset_differences(saved: dict, current: dict) -> list[str]:
    """Human-readable differences between a saved benchmark's dataset and
    the current one (both from ``snapshot_description``); [] = same."""
    labels = {"E": "ETFs", "N": "holding records", "U": "securities", "as_of": "holdings dates"}
    return [f"{labels[k]}: benchmark {saved.get(k)}, loaded {current.get(k)}"
            for k in labels if saved.get(k) != current.get(k)]


def environment() -> dict[str, str]:
    """Where and when the benchmark ran."""
    return {
        "python": sys.version.split()[0],
        "platform": platform.platform(),
        "machine": platform.machine(),
        "processor": platform.processor() or "unknown",
        "run_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "seed": str(SEED),
    }


def synthetic_forward(n_records: int, holdings_per_etf: int, universe: int, rng: random.Random) -> Forward:
    """Generated funds: each draws ``holdings_per_etf`` distinct tickers from a
    universe with Zipf-like popularity (some names in many funds, most in few),
    with random weights scaled to sum to 0.99. SYNTHETIC: scale tests only."""
    tickers = [f"SYN{i:06d}" for i in range(universe)]
    popularity = [1 / (i + 1) ** 0.8 for i in range(universe)]
    n_etfs = max(1, n_records // holdings_per_etf)
    forward: Forward = {}
    for e in range(n_etfs):
        chosen: set[str] = set()
        while len(chosen) < min(holdings_per_etf, universe):
            chosen.update(rng.choices(tickers, weights=popularity, k=holdings_per_etf - len(chosen)))
        raw = {t: rng.random() for t in chosen}
        scale = 0.99 / sum(raw.values())
        forward[f"SYNETF{e:04d}"] = {t: w * scale for t, w in raw.items()}
    return forward
