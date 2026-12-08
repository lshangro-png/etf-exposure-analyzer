# SPEC — ETF Portfolio Exposure and Concentration Risk Analyzer

Version 1.0 (2026-12-08). Every statement below describes the code in this
repository. Test files that check a statement are named in brackets, e.g.
[test_portfolio.py].

---

## 1. What the system claims to do

### Purpose
Answer one question for an investor who holds several ETFs: **does holding
more ETFs actually spread the money across more stocks, or do overlapping
holdings concentrate it in the same names?** The system looks through each
ETF to its underlying securities, adds up the investor's real exposure, and
measures overlap and concentration.

### Inputs
1. Official iShares "Detailed Holdings" CSV files for 18 U.S. equity ETFs
   (list in `data/sources.json`), downloaded by `scripts/fetch_holdings.py`.
2. A portfolio: one or more loaded ETF tickers, each with an allocation in
   percent (Streamlit sidebar, or `Portfolio.from_percent`).
3. A security ticker to look up (Stock Lookup page, `HoldingsIndex.holders`).
4. Optionally a second portfolio to compare against.

### Outputs
| Output | Where | Definition (Section 2.5) |
|---|---|---|
| Look-through exposure x(i) of every security, with per-ETF contributions | Portfolio Exposure page, `Portfolio.exposures`, `PortfolioAnalyzer.exposure_table` | total-fund basis |
| Top-1/5/10/20 exposure, HHI, effective holdings, largest sector, sector HHI and effective number, equity coverage, residual | Portfolio Exposure and Concentration & Comparison pages, `PortfolioAnalyzer.report` | |
| Side-by-side comparison of two portfolios and the largest exposure changes | Concentration & Comparison page, `compare` | |
| Pairwise ETF overlap: common / unique counts, Jaccard, weighted overlap, matrices | ETF Overlap page, `overlap`, `overlap_matrix` | |
| For one ticker: every loaded ETF holding it and its weight there, and its contribution to the user's exposure | Stock Lookup page, `HoldingsIndex.holders`, `Portfolio.contributions` | |
| Cleaning report per fund (rows read, kept, excluded by reason, coverage, weight cross-check, warnings) | Data & Method page, `scripts/load_summary.py` | |
| Timing of three lookup methods | Algorithm Benchmark page, `scripts/run_benchmark.py` → `results/` | |

### Guarantees
- G1. Every equity holding traces to one row (or merged duplicate rows) of an
  official iShares file; nothing is synthesised. Synthetic data appear only
  in `tests/` fixtures and the labelled synthetic benchmark.
- G2. Every raw row is either kept or counted under exactly one exclusion
  reason: `raw_rows = kept_source_rows + Σ excluded` [test_loader.py].
- G3. Weights are never silently renormalised. The total-fund basis is the
  default everywhere; the equity-normalised basis is used only for weighted
  overlap and HHI and is labelled where shown [test_loader.py, test_overlap.py,
  test_concentration.py].
- G4. Portfolio allocations that are negative, non-numeric, non-finite, above
  100, for unknown ETFs, or that do not sum to 100 % ± 0.01 are rejected with
  a message; they are never rescaled [test_portfolio.py, test_app.py].
- G5. x(i) = Σ_j a(j)·h(j,i) to within 1e-10 (falsification line, Section 4)
  [test_falsification.py].
- G6. The inverted index, the per-ETF probe and the full scan return identical
  `{ETF: weight}` answers for every ticker, present or absent
  [test_index.py, test_falsification.py; also checked before every benchmark].
- G7. Funds with different as-of dates are detected and shown as a warning
  (sidebar and `load_summary.py`) [test_loader.py].

### Not supported / limitations
- L1. **Snapshot, not live.** Holdings are as of one date (currently
  2026-12-07 for all 18 funds); ETFs rebalance and results go stale.
- L2. **Ticker is the only identifier.** The files carry no CUSIP/ISIN/SEDOL,
  so matching across funds is by ticker. Observed hazards and their handling
  are listed in 2.6; a ticker reused across funds for *different* securities
  with identical names would not be detected.
- L3. **Security-level, not company-level.** GOOGL and GOOG (or BRK B in
  different classes) are separate securities; the system does not merge them,
  because only name matching could, and names are not reliable.
- L4. **Derivatives are excluded.** Futures and swaps carry notional exposure
  but zero market value; their exposure is not added. IJR's 64 equity swap
  lines are the largest case (equity coverage 98.55 %).
- L5. **Weight concentration is not risk.** HHI and top-N describe how money
  is distributed across names; they are not volatility, covariance risk
  contribution, VaR or expected shortfall. Holdings overlap is not return
  correlation.
- L6. Long-only: no shorting, leverage or derivative positions in portfolios.
- L7. Only iShares files are parsed; other issuers use other layouts.
- L8. The SEC EDGAR fundamentals page is **experimental**: its parsing rules
  are unit-tested on mocked payloads only, and live use requires the user to
  set `SEC_USER_AGENT` (Section 2.8). No LLM component exists.

---

## 2. Data contract

### 2.1 Source and date
- Provider: iShares by BlackRock. For each fund, the "Detailed Holdings and
  Analytics" download on its Holdings tab:
  `https://www.blackrock.com/varnish-api/blk-one01-product-data/product-data/api/v1/get-fund-document?appType=PRODUCT_PAGE&appSubType=ISHARES&targetSite=us-ishares&locale=en_US&portfolioId={portfolio_id}&userType=individual&component=holdings`
- Funds (product pages verified 2026-12-08; full URLs in `data/sources.json`):
  IVV, ITOT, IVW, IVE, OEF, IJH, IJR, IWB, IWF, IWD, IWR, IWM, IWV, USMV,
  QUAL, MTUM, DGRO, IYW — large/mid/small cap, growth/value, total market,
  factor, dividend and technology sector funds.
- Current snapshot: all 18 funds **as of 2026-12-07**, downloaded 2026-12-08.
  `data/raw/fetch_log.json` (committed) records URL, download time (UTC),
  bytes, SHA-256 and as-of date per file.
- Raw CSVs are **not committed** (BlackRock's site terms limit redistribution
  to personal, non-commercial use). Anyone can re-download them; a fresh
  download will usually carry a later as-of date.
- Not used: the old `…/1467271812596.ajax?fileType=csv` link (returns HTML
  now) and `latest-holdings.csv` (weights rounded to whole percent).

### 2.2 Format
Plain-text CSV in four parts: (1) metadata lines — fund name on line 1, then
`key,"value"` pairs including `Fund Holdings as of`; (2) a header row starting
`Ticker,`; (3) one row per position; (4) a blank line and disclaimer text.
Numbers use thousands separators; missing values are `-`. **Layouts differ**:
most funds have `Type` and `Market Weight`; ITOT has no `Type` and uses
`Weight (%)`. Columns are found by header name, never position.

### 2.3 Fields used
| Field | Use |
|---|---|
| `Fund Holdings as of` | as-of date (`Dec 07, 2026`, `2026-12-07` or `12/07/2026`) |
| `Ticker` | security identifier (normalised: strip, upper-case) |
| `Name` | display; detects ticker collisions |
| `Sector` | sector aggregation; blank or `-` → `Unknown` |
| `Asset Class` | equity filter |
| `Type` (if present) | excludes non-common equity (warrants, swaps) |
| `Market Value` | weight numerator and denominator (USD) |
| `Market Weight` / `Weight (%)` | cross-check only (`reported_weight_pct`) |
| `Exchange` | kept on `Holding` for display |

### 2.4 Cleaning rules (in this order, per row)
| Reason code | Rule |
|---|---|
| `non_equity_asset` | `Asset Class` ≠ `Equity` (cash, money market, collateral, futures) |
| `non_common_equity` | `Type` column exists and ≠ `EQUITY` (warrants, equity swaps) |
| `missing_identifier` | ticker empty or `-` (escrows, CVRs) |
| `invalid_market_value` | market value missing, non-numeric, non-finite (`inf`, `nan`) or negative |
| `ambiguous_identifier` | the ticker appears on rows with **different names** in one fund; the largest-market-value row is kept, the rest are excluded, and a warning is recorded |

Rows with the same ticker **and** name are merged (market values summed;
`merged_duplicates` counts them). A file that is empty, has no `Ticker,`
header, lacks a required column (`Ticker`, `Name`, `Asset Class`,
`Market Value`) or the as-of date, or has total market value ≤ 0 raises
`ValueError` and is never partially loaded [test_loader.py].

Snapshot result (2026-12-07): 13,373 raw rows → **13,171** equity holdings,
**3,031** distinct securities. Per-fund counts: `docs/load_summary_output.txt`.

### 2.5 Weight conventions
| Symbol | Definition | Sums to | Used for |
|---|---|---|---|
| h(j,i) = `Holding.weight` | market value of i in ETF j ÷ ETF j's **total** market value (sum over all rows incl. cash) | equity coverage of j (98.55–99.91 %) | everything by default |
| q(j,i) = `HoldingsIndex.normalized` | h(j,i) ÷ Σ_i h(j,i) | 1 | weighted overlap only |
| a(j) = `Portfolio.allocations` | user's allocation to ETF j, a fraction | 1 | exposure |
| x(i) = `Portfolio.exposures` | Σ_j a(j)·h(j,i) | Σ_j a(j)·coverage(j) < 1 | exposure, top-N, sectors |
| residual | 1 − Σ_i x(i) | | shown as "Non-equity / excluded" |
| p(i) | x(i) ÷ Σ_k x(k) | 1 | HHI, effective holdings |

Why recompute h: the issuer rounds weights to 0.01 percentage points (in the
ITOT file over half the holdings show `0.00`). The recomputed weight must
match the reported one within 0.0051 pp; observed maximum: 0.0050 pp for every
fund.

### 2.6 Security identification
Key = normalised ticker within kept equity rows. Hazards seen in real files:
- A ticker also used by a non-equity line (IVW: `JPM` names JPMorgan equity and
  a cash-collateral line) → the asset-class filter runs first.
- One ticker for two companies inside a fund (ITOT: `SOC` = Sable Offshore and
  SRAX Inc.; IWM/IWV: `ADRO` = Chinook Therapeutics and its CVR) →
  `ambiguous_identifier`.
- One ticker with different names across funds (`ADRO`, because IWM/IWV keep
  the company but another fund lists only the CVR) → `HoldingsIndex.name_conflicts`
  warning on the Data & Method and Stock Lookup pages.
- Share classes keep separate tickers (`GOOGL`/`GOOG`, `BRK B`) and are not
  merged (L3).

### 2.7 Assumptions
All rows are in USD (true for every row of the snapshot); equity market values
are non-negative; iShares spells the same security's ticker the same way
across its U.S. funds; a fund's sector label is used as-is, taken from the
fund holding the security at the largest weight.

### 2.8 Optional source: SEC EDGAR (experimental)
- `https://www.sec.gov/files/company_tickers.json` (ticker → CIK) and
  `https://data.sec.gov/api/xbrl/companyconcept/CIK{cik}/us-gaap/{concept}.json`.
- Fields: `start`, `end`, `val`, `form`, `filed`, `accn`, `fy` for
  `Revenues` (falling back to three other revenue concepts) and `NetIncomeLoss`.
- Rules: annual = 10-K/10-K/A with 350–380-day duration; the earliest filing
  per period is kept (number as first published, with its `filed` date); YoY
  needs the adjacent prior year (330–400 days earlier) with a value > 0,
  otherwise None; net margin only for the same period with revenue > 0.
  iShares `BRK B` → SEC `BRK-B`. [test_fundamentals.py]
- Access: SEC requires a declared contact. A generic agent got HTTP 403 from
  www.sec.gov on 2026-12-08, so live calls are disabled unless
  `SEC_USER_AGENT` is set. Responses are cached in `data/cache/sec/` (not
  committed), requests are spaced ≥ 0.17 s, 30 s timeout, 2 retries.

---

## 3. DS&A decision

### 3.1 Variables
**E** ETFs loaded (18) · **N** holding records over all ETFs (13,171) ·
**U** distinct securities (3,031) · **k** ETFs holding the queried security
(0–18; AAPL: 13) · **Q** number of lookups · **h_j** holdings of ETF j.

### 3.2 Chosen structures
1. **Forward index** `dict[ETF → dict[ticker → h]]` (`HoldingsIndex.forward`):
   exposure, overlap, normalised weights.
2. **Inverted index** `dict[ticker → dict[ETF → h]]` (`HoldingsIndex.inverted`):
   Stock Lookup, per-ETF contributions (`Portfolio.contributions`), "number of
   ETFs holding" counts, security metadata.
3. **Sets** of tickers per ETF: common/unique holdings and Jaccard.

### 3.3 Alternatives (implemented, same answers)
- **B1 full scan** (`query_scan`): walk a list of N `(etf, ticker, h)` records.
- **B2 per-ETF probe** (`query_probe`): look the ticker up in each of the E
  forward dictionaries.
Both are the natural ways to answer the question without a dedicated index;
neither is artificially slowed.

### 3.4 Complexity (hash operations: average case; worst case O(n) per lookup)
| Operation | Inverted index | B2 probe | B1 scan |
|---|---|---|---|
| Build | O(N) time, O(N) extra space | none (forward index only) | O(N) list |
| One lookup | O(1 + k) | O(E) | O(N) |
| Q lookups | O(N + Q·(1+k)) incl. build | O(Q·E) | O(Q·N) |
| Contributions for all U securities (exposure table) | O(N) total | O(U·E) | O(U·N) |
| Add a fund with h holdings (`add_etf`) | O(h) | O(1) | O(h) append |
| Remove a fund (`remove_etf`) | O(h) | O(1) | O(N) filter |

Other operations: exposure O(Σ_{j∈portfolio} h_j); Jaccard O(h_A + h_B);
weighted overlap O(min(h_A, h_B)); overlap matrix O(E²·max h); HHI and top-N
O(U log U) (sort) per portfolio.

### 3.5 Evidence (`results/benchmark_summary.json`, run 2026-12-08, Python 3.13.9, Apple arm64, seed 507, median of 7 repeats, 200 queries per workload, file I/O excluded)
Real snapshot, E = 18, N = 13,171, U = 3,031:

| | Inverted | B2 probe | B1 scan |
|---|---|---|---|
| per lookup, mixed workload | 0.21 µs | 1.48 µs | 440 µs |
| per lookup, missing ticker | 0.12 µs | 1.16 µs | 274 µs |
| build | 1.57 ms | – | – |
| retained memory (tracemalloc) | 0.76 MB | forward index 0.34 MB | records list 0.82 MB |

- Break-even including build: vs scan after **≈ 4** lookups; vs probe after
  **≈ 1,235** lookups.
- Adding IWV (2,573 holdings) with `add_etf`: 0.67 ms vs 1.57 ms full rebuild.
- With E = 1 (IVV only, N = 505) the probe is 0.22 µs vs 0.14 µs for the index:
  no practical difference.
- Synthetic scale experiment (generated funds, 500 holdings each, Zipf-like
  popularity — **not real data**): at N = 10⁶ (E = 2,000), inverted 0.88 µs,
  probe 181 µs, scan 36.7 ms per lookup.

**Where the choice matters, honestly stated.** One interactive lookup on the
real data takes under half a millisecond with any method, so a single search
would feel the same. The index matters for (1) the exposure table, which needs
contributions for every security: for an all-18-fund portfolio that is
U = 3,031 lookups, ≈ 0.6 ms with the index, ≈ 4.5 ms probing, ≈ 1.3 s scanning
(derived from the per-lookup medians); Streamlit recomputes on every input
change, so the scan would make the page visibly slow; and (2) growth in E,
where probe cost grows linearly (synthetic: 0.31 µs at E = 2 → 181 µs at
E = 2,000) while the index stays under 1 µs. Against B2 on today's 18 funds
the benefit is a constant factor (~7×) that only pays for the build after
~1,200 lookups. The price is O(N) extra memory (0.76 MB) and keeping the two
indexes consistent on updates [test_index.py].

---

## 4. Falsification line

**On any valid allocation (non-negative percentages over loaded ETFs summing to 100 % ± 0.01), if the exposure engine reports a security exposure that differs by more than 1e-10 from Σ_j a(j)·h(j,i) computed independently by scanning the cleaned holdings, or if the inverted-index lookup returns a different set of ETFs or weights than that scan for any ticker, the system does not meet its spec.**

Checked by `tests/test_falsification.py`: 25 random synthetic fund sets with
random allocations, and — when the real data are present — 11 allocations
(all 18 funds equal-weighted plus 10 random) and a lookup for every one of
the 3,031 real securities plus an absent ticker. The reference reads
`ETF.holdings` directly and shares no code with `Portfolio.exposures` or the
indexes. Run it alone with:

```bash
python -m pytest tests/test_falsification.py -v
```

`tests/test_mutants.py` shows the checks are discriminating: the suite's
known-answer checks reject an exposure engine that overwrites instead of adding
(gives 0.08 instead of 0.14), averages fund weights (0.15), adds allocation and
weight, keeps percent units, or renormalises away cash; an inverted index that
keeps only the last ETF or skips a fund; Jaccard with the wrong denominator;
HHI in percent units or unnormalised; "effective N" that returns the count;
and sector totals that drop `Unknown`.
