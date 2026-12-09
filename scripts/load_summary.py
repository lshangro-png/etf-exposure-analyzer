"""Load the cleaned holdings snapshot and print record counts per ETF.

Usage:
    python scripts/load_summary.py

Reads data/raw/<TICKER>_holdings.csv for every fund in data/sources.json and
prints raw rows, kept equity holdings, excluded rows by reason, equity weight
coverage, and a warning if the funds' as-of dates differ.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from etf_analyzer.index import HoldingsIndex  # noqa: E402
from etf_analyzer.loader import as_of_dates_consistent, load_ishares_csv  # noqa: E402


def main() -> int:
    manifest = json.loads((ROOT / "data" / "sources.json").read_text())
    etfs = {}
    for fund in manifest["funds"]:
        path = ROOT / "data" / "raw" / f"{fund['ticker']}_holdings.csv"
        if not path.exists():
            print(f"missing {path.relative_to(ROOT)} -- run: python scripts/fetch_holdings.py")
            return 1
        etfs[fund["ticker"]] = load_ishares_csv(path, fund["ticker"])

    print(f"{'ETF':5s} {'as of':10s} {'raw rows':>8s} {'equities':>8s} {'excluded':>8s} {'equity wt':>9s} {'max |w-rep|':>11s}")
    for t, e in etfs.items():
        r = e.report
        print(f"{t:5s} {e.as_of.isoformat():10s} {r.raw_rows:8d} {len(e):8d} "
              f"{sum(r.excluded.values()):8d} {100 * e.equity_weight_total:8.2f}% "
              f"{r.weight_check_max_abs_diff_pct:10.4f}pp")
    print("\nExcluded rows by reason:")
    for t, e in etfs.items():
        reasons = ", ".join(f"{k}={v}" for k, v in sorted(e.report.excluded.items()))
        print(f"  {t:5s} {reasons}")
    for t, e in etfs.items():
        for w in e.report.warnings:
            print(f"  warning [{t}]: {w}")
    index = HoldingsIndex(etfs)
    for t, keys in index.split_report().items():
        print(f"  across funds: ticker {t} names different securities; kept apart as {keys}")
    tickers = set().union(*(e.tickers for e in etfs.values()))
    print(f"\nTotal equity holding records: {index.num_records} across {index.num_etfs} ETFs; "
          f"distinct tickers: {len(tickers)}; distinct securities: {index.num_securities}")
    if not as_of_dates_consistent(etfs):
        print("WARNING: holdings as-of dates differ across funds")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
