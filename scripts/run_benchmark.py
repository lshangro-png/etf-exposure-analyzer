"""Run the stock-lookup benchmark and write results/.

Usage:
    python scripts/run_benchmark.py            # full run (about 1-3 minutes)
    python scripts/run_benchmark.py --quick    # fewer repeats, smaller synthetic sizes

Outputs (all timings are medians, in seconds):
    results/benchmark_results.csv   one row per measurement, with a ``data``
                                    column saying "real" or "synthetic"
    results/benchmark_summary.json  environment, data sizes, build/memory
                                    costs and break-even query counts
"""

from __future__ import annotations

import csv
import json
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from etf_analyzer import benchmark as bm  # noqa: E402
from etf_analyzer.concentration import PortfolioAnalyzer  # noqa: E402
from etf_analyzer.index import HoldingsIndex, build_inverted, build_records  # noqa: E402
from etf_analyzer.loader import load_ishares_csv  # noqa: E402
from etf_analyzer.portfolio import Portfolio  # noqa: E402

RESULTS = ROOT / "results"


def load_real() -> dict:
    manifest = json.loads((ROOT / "data" / "sources.json").read_text())
    etfs = {}
    for fund in manifest["funds"]:
        path = ROOT / "data" / "raw" / f"{fund['ticker']}_holdings.csv"
        if not path.exists():
            sys.exit(f"missing {path.relative_to(ROOT)}; run: python scripts/fetch_holdings.py")
        etfs[fund["ticker"]] = load_ishares_csv(path, fund["ticker"])
    return etfs


def main(quick: bool) -> None:
    repeats = 3 if quick else 7
    nq = 200
    rows: list[dict] = []
    etfs = load_real()
    full_index = HoldingsIndex(etfs)
    names = list(etfs)

    # 1. Real data: grow E one fund at a time (manifest order).
    for e in range(1, len(names) + 1):
        forward = {n: dict(full_index.forward[n]) for n in names[:e]}
        wl = bm.workloads(forward, nq, random.Random(bm.SEED + e))
        bm.check_agreement(forward, [t for q in wl.values() for t in q])
        n_records = sum(len(h) for h in forward.values())
        build = bm.median_time(lambda: build_inverted(forward), repeats)
        rows.append(dict(data="real", experiment="build", E=e, N=n_records, U=len(build_inverted(forward)),
                         workload="", method="inverted_build", seconds=build))
        for name, queries in wl.items():
            for method, sec in bm.time_queries(forward, queries, repeats).items():
                rows.append(dict(data="real", experiment="query_vs_E", E=e, N=n_records,
                                 U=len(build_inverted(forward)), workload=name, method=method, seconds=sec))

    # 2. Real data, all funds: repeated-query totals including index build.
    #    DERIVED from the medians (build + Q x per-query), not measured directly;
    #    the measured controlled workload is experiment 2b.
    forward = {n: dict(h) for n, h in full_index.forward.items()}
    E, N, U = full_index.num_etfs, full_index.num_records, full_index.num_securities
    build = bm.median_time(lambda: build_inverted(forward), repeats)
    per_q = bm.time_queries(forward, bm.workloads(forward, nq, random.Random(bm.SEED))["mixed"], repeats)
    for Q in (1, 10, 100, 1_000, 10_000, 100_000):
        totals = {"inverted (build + queries)": build + Q * per_q["inverted"],
                  "probe": Q * per_q["probe"], "scan": Q * per_q["scan"]}
        for method, sec in totals.items():
            rows.append(dict(data="real", experiment="repeated_total", E=E, N=N, U=U,
                             workload=f"Q={Q}", method=method, seconds=sec))

    def break_even(t_base: float) -> float | None:
        gain = t_base - per_q["inverted"]
        return build / gain if gain > 0 else None

    # 2b. MEASURED: controlled exposure-table workload (exposures, sort, U lookups)
    #     with each method, plus the complete production exposure_table() (index only).
    inverted, records = build_inverted(forward), build_records(forward)
    portfolios = {"default IVV/ITOT/IVW": {"IVV": 33.34, "ITOT": 33.33, "IVW": 33.33},
                  "all 18 equal": {n: 100 / len(names) for n in names}}
    table = {}
    for label, pct in portfolios.items():
        alloc = dict(Portfolio.from_percent(pct, full_index).allocations)
        ref = bm.contribution_table(forward, alloc, "inverted", inverted=inverted)
        for m in ("probe", "scan"):
            assert bm.contribution_table(forward, alloc, m, records=records) == ref, f"{m} table differs"
        t = {"inverted": bm.median_time(lambda: bm.contribution_table(forward, alloc, "inverted", inverted=inverted), repeats),
             "probe": bm.median_time(lambda: bm.contribution_table(forward, alloc, "probe"), repeats),
             "scan": bm.median_time(lambda: bm.contribution_table(forward, alloc, "scan", records=records), 3)}
        analyzer_time = bm.median_time(lambda: PortfolioAnalyzer(full_index, Portfolio.from_percent(pct, full_index)).exposure_table(), repeats)
        table[label] = {"securities": len(ref), "seconds": t,
                        "inverted_including_build": t["inverted"] + build,
                        "app_exposure_table_seconds": analyzer_time}
        for method, sec in t.items():
            rows.append(dict(data="real", experiment="exposure_table", E=len(alloc), N=N, U=len(ref),
                             workload=label, method=method, seconds=sec))

    # 3. Memory and update cost (real data, all funds).
    mem = {
        "forward_index_bytes": bm.retained_bytes(lambda: {k: dict(v) for k, v in forward.items()}),
        "inverted_index_bytes": bm.retained_bytes(lambda: build_inverted(forward)),
        "flat_records_bytes": bm.retained_bytes(lambda: build_records(forward)),
    }
    largest = max(names, key=lambda n: len(etfs[n]))
    rest = {n: etfs[n] for n in names if n != largest}

    def add_largest():
        idx = HoldingsIndex(rest)
        start = bm.time.perf_counter()
        idx.add_etf(etfs[largest])
        return bm.time.perf_counter() - start

    add_times = sorted(add_largest() for _ in range(repeats))
    update = {"fund_added": largest, "holdings_added": len(etfs[largest]),
              "add_etf_seconds_median": add_times[len(add_times) // 2],
              "full_rebuild_seconds_median": bm.median_time(lambda: HoldingsIndex(etfs), repeats),
              "inverted_only_rebuild_seconds_median": build,
              "note": "add_etf and full rebuild both maintain forward, inverted and flat records"}

    # 4. Synthetic scale experiment (clearly labelled).
    sizes = (1_000, 10_000, 100_000) if quick else (1_000, 10_000, 100_000, 1_000_000)
    for n_records in sizes:
        srng = random.Random(bm.SEED + n_records)
        forward_s = bm.synthetic_forward(n_records, holdings_per_etf=500, universe=20_000, rng=srng)
        wl = bm.workloads(forward_s, nq, srng)
        bm.check_agreement(forward_s, wl["mixed"][:20] + wl["missing"][:5])
        n_actual = sum(len(h) for h in forward_s.values())
        u = len(build_inverted(forward_s))
        sb = bm.median_time(lambda: build_inverted(forward_s), max(3, repeats // 2))
        rows.append(dict(data="synthetic", experiment="build", E=len(forward_s), N=n_actual, U=u,
                         workload="", method="inverted_build", seconds=sb))
        scan_q = wl["mixed"][: (200 if n_records <= 100_000 else 20)]
        t = bm.time_queries(forward_s, wl["mixed"], max(3, repeats // 2), scan=False)
        t["scan"] = bm.time_queries(forward_s, scan_q, 3)["scan"]
        for method, sec in t.items():
            rows.append(dict(data="synthetic", experiment="query_vs_N", E=len(forward_s), N=n_actual, U=u,
                             workload="mixed", method=method, seconds=sec))

    RESULTS.mkdir(exist_ok=True)
    with open(RESULTS / "benchmark_results.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    summary = {
        "environment": bm.environment(),
        "repeats": repeats, "queries_per_workload": nq, "quick": quick,
        "real_snapshot": {"E": E, "N": N, "U": U,
                          "as_of": sorted({e.as_of.isoformat() for e in etfs.values()})},
        "real_full": {"build_seconds": build, "per_query_seconds": per_q,
                      "break_even_queries_vs_probe": break_even(per_q["probe"]),
                      "break_even_queries_vs_scan": break_even(per_q["scan"])},
        "repeated_total_is_derived": True,
        "exposure_table_real": table,
        "memory_real_full": mem,
        "update_real": update,
    }
    (RESULTS / "benchmark_summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    rf = summary["real_full"]
    print(f"Real snapshot: E={E}, N={N:,}, U={U:,}, as of {summary['real_snapshot']['as_of']}")
    print(f"  build inverted index: {build * 1e3:.2f} ms")
    for m, s in per_q.items():
        print(f"  {m:9s} per query: {s * 1e6:10.2f} us")
    print(f"  break-even vs probe: {rf['break_even_queries_vs_probe']}, vs scan: {rf['break_even_queries_vs_scan']}")
    for label, r in table.items():
        print(f"  exposure table [{label}, {r['securities']:,} securities]: "
              + ", ".join(f"{m} {v * 1e3:.2f} ms" for m, v in r["seconds"].items())
              + f"; app exposure_table() {r['app_exposure_table_seconds'] * 1e3:.2f} ms")
    print(f"  memory: {mem}")
    print(f"  update: {update}")
    for r in rows:
        if r["data"] == "synthetic" and r["experiment"] == "query_vs_N":
            print(f"  synthetic N={r['N']:>9,} E={r['E']:>5} {r['method']:9s} {r['seconds'] * 1e6:12.2f} us/query")
    print(f"wrote {RESULTS / 'benchmark_results.csv'} and benchmark_summary.json")


if __name__ == "__main__":
    main(quick="--quick" in sys.argv[1:])
