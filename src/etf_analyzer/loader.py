"""Parse and clean iShares "Detailed Holdings" CSV files into ``ETF`` objects.

The iShares files are not plain tables. Each one has:

1. a metadata block (fund name, "Fund Holdings as of", shares outstanding ...),
2. a header row that starts with ``Ticker,``,
3. the holdings rows,
4. a blank line followed by legal disclaimer text.

Column layouts differ between funds (IVV/IVW have ``Type`` and
``Market Weight``; ITOT has no ``Type`` and calls the weight ``Weight (%)``),
so columns are always looked up by header name, never by position.

Cleaning rules (each removed row is counted under a reason code; see SPEC.md):

* ``non_equity_asset``      -- Asset Class is not "Equity" (cash, money market,
  collateral, futures).
* ``non_common_equity``     -- a ``Type`` column exists and is not "EQUITY"
  (e.g. warrants).
* ``missing_identifier``    -- ticker is empty or "-" (escrows, CVRs).
* ``invalid_market_value``  -- market value missing, non-numeric, non-finite
  or negative.
* ``ambiguous_identifier``  -- the same ticker appears on rows whose names
  differ after ``canonical_name`` inside one fund (two different
  securities); the largest-market-value security is kept.

Rows with the same ticker and the same canonical name are merged by summing
market value (the largest row's spelling and sector are kept). Weights are recomputed as ``market_value / total_market_value`` because
the issuer rounds its weight column to two decimals (over half of ITOT's
holdings show "0.00"); the rounded column is kept only as a cross-check.
"""

from __future__ import annotations

import csv
import json
import math
from datetime import date, datetime
from pathlib import Path

from .models import ETF, CleaningReport, Holding, canonical_name

MISSING_TOKENS = {"", "-", "--", "n/a", "N/A"}
UNKNOWN_SECTOR = "Unknown"
WEIGHT_COLUMNS = ("Market Weight", "Weight (%)")
REQUIRED_COLUMNS = ("Ticker", "Name", "Asset Class", "Market Value")
# Reported weights are rounded to 0.01 percentage points, so a correct
# recomputation can differ by at most 0.005 pp (plus float noise).
WEIGHT_CHECK_TOLERANCE_PCT = 0.0051


def parse_number(text: str | None) -> float | None:
    """Convert an iShares numeric cell to float.

    Handles thousands separators ("1,234.50"), percent signs ("8.01%") and
    missing markers ("-", ""). Returns ``None`` for missing, non-numeric or
    non-finite ("inf", "nan") values.
    """
    if text is None:
        return None
    cleaned = text.strip().replace(",", "").replace("%", "")
    if cleaned in MISSING_TOKENS:
        return None
    try:
        value = float(cleaned)
    except ValueError:
        return None
    return value if math.isfinite(value) else None


def parse_as_of(text: str) -> date:
    """Parse the "Fund Holdings as of" value ("Dec 04, 2026" or "2026-12-04")."""
    text = text.strip().strip('"')
    for fmt in ("%b %d, %Y", "%Y-%m-%d", "%m/%d/%Y"):
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    raise ValueError(f"unrecognised as-of date: {text!r}")


def _split_sections(lines: list[str]) -> tuple[list[str], int]:
    """Return (metadata lines, index of the header row)."""
    for i, line in enumerate(lines):
        if line.lstrip("﻿").startswith("Ticker,"):
            return lines[:i], i
    raise ValueError("no header row starting with 'Ticker,' was found")


def load_ishares_csv(path: str | Path, etf_ticker: str | None = None) -> ETF:
    """Read one iShares holdings file and return a cleaned ``ETF``.

    Args:
        path: path to the CSV exactly as downloaded from iShares.
        etf_ticker: fund ticker (e.g. "IVV"); defaults to the file stem's
            first underscore-separated token.

    Raises:
        ValueError: if the header, a required column, the as-of date, or a
            positive total market value is missing.
    """
    path = Path(path)
    text = path.read_text(encoding="utf-8-sig")
    if not text.strip():
        raise ValueError(f"{path.name}: file is empty")
    lines = text.splitlines()
    meta_lines, header_idx = _split_sections(lines)

    fund_name = meta_lines[0].strip().strip('"') if meta_lines else ""
    metadata = {}
    for row in csv.reader(meta_lines[1:]):
        if len(row) >= 2:
            metadata[row[0].strip()] = row[1]
    if "Fund Holdings as of" not in metadata:
        raise ValueError(f"{path.name}: missing 'Fund Holdings as of' metadata")
    as_of = parse_as_of(metadata["Fund Holdings as of"])

    header = next(csv.reader([lines[header_idx]]))
    missing = [c for c in REQUIRED_COLUMNS if c not in header]
    if missing:
        raise ValueError(f"{path.name}: missing required columns {missing}")
    weight_col = next((c for c in WEIGHT_COLUMNS if c in header), None)

    raw_rows: list[dict[str, str]] = []
    for row in csv.reader(lines[header_idx + 1:]):
        if len(row) != len(header):  # blank line / disclaimer marks the end
            break
        raw_rows.append(dict(zip(header, row)))

    report = CleaningReport(raw_rows=len(raw_rows))
    total_mv = sum(parse_number(r["Market Value"]) or 0.0 for r in raw_rows)
    if total_mv <= 0:
        raise ValueError(f"{path.name}: total market value must be positive, got {total_mv}")

    # ticker -> list of (name, sector, market_value, reported_weight_pct, exchange)
    candidates: dict[str, list[tuple[str, str, float, float | None, str]]] = {}
    for r in raw_rows:
        mv = parse_number(r["Market Value"])
        mv_for_report = mv if mv is not None else 0.0
        if r["Asset Class"].strip() != "Equity":
            report.exclude("non_equity_asset", mv_for_report)
            continue
        if "Type" in r and r["Type"].strip().upper() != "EQUITY":
            report.exclude("non_common_equity", mv_for_report)
            continue
        ticker = r["Ticker"].strip().upper()
        if ticker in MISSING_TOKENS:
            report.exclude("missing_identifier", mv_for_report)
            continue
        if mv is None or mv < 0:
            report.exclude("invalid_market_value", mv_for_report)
            continue
        reported = parse_number(r[weight_col]) if weight_col else None
        sector = r.get("Sector", "").strip()
        if sector in MISSING_TOKENS:
            sector = UNKNOWN_SECTOR
        candidates.setdefault(ticker, []).append(
            (r["Name"].strip(), sector, mv, reported, r.get("Exchange", "").strip())
        )

    holdings: dict[str, Holding] = {}
    for ticker, rows in candidates.items():
        if len({canonical_name(name) for name, *_ in rows}) > 1:
            rows = sorted(rows, key=lambda x: x[2], reverse=True)
            kept = canonical_name(rows[0][0])
            for name, _sector, mv, _rep, _exch in rows[1:]:
                if canonical_name(name) != kept:
                    report.exclude("ambiguous_identifier", mv)
            report.warnings.append(
                f"ticker {ticker} used for different securities {sorted({x[0] for x in rows})}; "
                f"kept {rows[0][0]!r}"
            )
            rows = [x for x in rows if canonical_name(x[0]) == kept]
        report.kept_source_rows += len(rows)
        report.merged_duplicates += len(rows) - 1
        top = max(rows, key=lambda x: x[2])
        mv = sum(x[2] for x in rows)
        reported_vals = [x[3] for x in rows if x[3] is not None]
        reported = sum(reported_vals) if reported_vals else None
        holdings[ticker] = Holding(
            ticker=ticker, name=top[0], sector=top[1], market_value=mv,
            weight=mv / total_mv, reported_weight_pct=reported, exchange=top[4],
        )

    diffs = [abs(100 * h.weight - h.reported_weight_pct)
             for h in holdings.values() if h.reported_weight_pct is not None]
    if diffs:
        report.weight_check_max_abs_diff_pct = max(diffs)
        if max(diffs) > WEIGHT_CHECK_TOLERANCE_PCT:
            report.warnings.append(
                f"recomputed weights differ from reported weights by up to {max(diffs):.4f} pp"
            )

    return ETF(
        ticker=(etf_ticker or path.stem.split("_")[0]).upper(),
        name=fund_name,
        as_of=as_of,
        total_market_value=total_mv,
        holdings=holdings,
        report=report,
        source_file=path.name,
    )


def load_directory(directory: str | Path, tickers: list[str] | None = None) -> dict[str, ETF]:
    """Load every ``<TICKER>_holdings.csv`` in ``directory`` (or only ``tickers``)."""
    directory = Path(directory)
    files = sorted(directory.glob("*_holdings.csv"))
    etfs: dict[str, ETF] = {}
    for f in files:
        t = f.stem.split("_")[0].upper()
        if tickers is None or t in tickers:
            etfs[t] = load_ishares_csv(f, t)
    return etfs


def as_of_dates_consistent(etfs: dict[str, ETF]) -> bool:
    """True when every loaded fund reports the same holdings as-of date."""
    return len({e.as_of for e in etfs.values()}) <= 1


def load_snapshot(root: str | Path) -> tuple[dict[str, ETF], list[dict], dict]:
    """Load every fund listed in ``<root>/data/sources.json`` that has been
    downloaded to ``<root>/data/raw``.

    Returns (etfs in manifest order, manifest fund entries, fetch log). Funds
    not yet downloaded are skipped; the caller decides how to report that.
    """
    root = Path(root)
    manifest = json.loads((root / "data" / "sources.json").read_text())
    log_path = root / "data" / "raw" / "fetch_log.json"
    log = json.loads(log_path.read_text()) if log_path.exists() else {}
    etfs: dict[str, ETF] = {}
    for fund in manifest["funds"]:
        path = root / "data" / "raw" / f"{fund['ticker']}_holdings.csv"
        if path.exists():
            etfs[fund["ticker"]] = load_ishares_csv(path, fund["ticker"])
    return etfs, manifest["funds"], log
