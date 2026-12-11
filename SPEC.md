# SPEC — ETF Portfolio Exposure and Concentration Risk Analyzer

Version 1.1 (2026-12-09; final review: security identity, allocation scaling, complexity and measured workloads). Every statement below describes the code in this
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
| For one ticker: every loaded ETF holding it and its weight there, and its contribution to the user's exposure | Stock Lookup page, `HoldingsIndex.resolve` / `holders`, `Portfolio.contributions` | |
| Plain-English findings filled in from the computed numbers (no AI model) | every analysis page, `insights.py` | |
| Cleaning report per fund (rows read, kept, excluded by reason, coverage, weight cross-check, warnings) | Data & Method page, `scripts/load_summary.py` | |
| Timing of three lookup methods (sidebar section *Technical evaluation*, separate from the analysis pages), with the complexity table, build cost and memory, labelled with the dataset they were measured on (E, N, U, holdings dates) and a warning if that differs from the loaded snapshot | Algorithm Benchmark page, `scripts/run_benchmark.py` → `results/`, `benchmark.dataset_differences` [test_benchmark_helpers.py] | |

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
  100, for unknown ETFs, listed twice, or that do not sum to 100 % ± 0.01 are
  rejected with a message. An accepted total (99.99–100.01 %) is divided by
  itself so the fractions sum to exactly 1 (each allocation changes by at most
  0.01 % of itself); hence the residual contains only the funds' assets that
  are not in the equity analysis (no unallocated or over-allocated sliver).
  `Portfolio` checks its invariants on construction and its allocations are
  read-only [test_portfolio.py, test_app.py].
- G5. x(i) = Σ_j a(j)·h(j,i) to within 1e-10 (falsification line, Section 4)
  [test_falsification.py].
- G6. The inverted index, the per-ETF probe and the full scan return identical
  `{ETF: weight}` answers for every security key, present or absent
  [test_index.py, test_falsification.py; also checked before every benchmark].
- G8. Securities that share a ticker but not a canonical name are never added
  together (Section 2.6); harmless spelling differences are one security
  [test_identity.py].
- G7. Funds with different as-of dates are detected and shown as a warning
  (sidebar and `load_summary.py`) [test_loader.py].

### Not supported / limitations
- L1. **Snapshot, not live.** Holdings are as of one date (currently
  2026-12-07 for all 18 funds); ETFs rebalance and results go stale.
- L2. **Ticker + name is the only identifier.** The files carry no
  CUSIP/ISIN/SEDOL. Identity uses ticker plus canonical name (2.6); a ticker
  reused for different securities whose names are identical after
  normalisation would not be detected, and two genuinely different names for
  one security would be kept apart (the safe direction). Inside one fund a
  ticker can hold only one security, so the smaller one is excluded and
  counted (`ambiguous_identifier`).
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
| `ambiguous_identifier` | the ticker appears on rows with **different canonical names** in one fund (two securities); the security of the largest-market-value row is kept, the other rows are excluded, and a warning is recorded |

Rows with the same ticker **and** canonical name are merged (market values
summed; name, sector and exchange from the largest row; `merged_duplicates`
counts them). A file that is empty, has no `Ticker,`
header, lacks a required column (`Ticker`, `Name`, `Asset Class`,
`Market Value`) or the as-of date, or has total market value ≤ 0 raises
`ValueError` and is never partially loaded [test_loader.py].

Snapshot result (2026-12-07): 13,373 raw rows → **13,171** equity holdings,
3,031 distinct tickers, **3,032** distinct securities (ADRO is split, 2.6).
No equity row has negative market value; one ITOT holding has market value 0
and is kept with weight 0 (it counts as a name in Jaccard, adds no money). Per-fund counts: `docs/load_summary_output.txt`.

### 2.5 Weight conventions
| Symbol | Definition | Sums to | Used for |
|---|---|---|---|
| h(j,i) = `Holding.weight` | market value of i in ETF j ÷ ETF j's **total** market value (sum over all rows incl. cash) | equity coverage of j (98.55–99.91 %) | everything by default |
| q(j,i) = `HoldingsIndex.normalized` | h(j,i) ÷ Σ_i h(j,i) | 1 | weighted overlap only |
| a(j) = `Portfolio.allocations` | user's allocation to ETF j, a fraction (accepted percentages ÷ their total) | exactly 1 | exposure |
| x(i) = `Portfolio.exposures` | Σ_j a(j)·h(j,i) | Σ_j a(j)·coverage(j) < 1 | exposure, top-N, sectors |
| residual | 1 − Σ_i x(i) = Σ_j a(j)·(1 − coverage(j)) | | shown as "Not in equity analysis" |
| p(i) | x(i) ÷ Σ_k x(k) | 1 | HHI, effective holdings |

The **residual** is the share of the portfolio in fund assets *not included
in the equity analysis*: cash, money market, collateral, futures and swaps
(their market value; notional exposure is not counted) and every row excluded
by the cleaning rules (2.4). That includes some equity rows (no ticker,
invalid value, ambiguous identifier, warrants), so the residual is not
necessarily all non-equity.

Why recompute h: the issuer rounds weights to 0.01 percentage points (in the
ITOT file over half the holdings show `0.00`). The recomputed weight must
match the reported one within 0.0051 pp; observed maximum: 0.0050 pp for every
fund.

### 2.6 Security identification
**Terminology.** A *security* is one identified line of the holdings: a share
class (GOOGL and GOOG are two securities of one company) or another
instrument under the same ticker (ADRO shares vs ADRO CVR). Exposure,
counts (U), top-N, HHI and effective holdings are all at the security level,
not per company. The app labels counts and tables "securities"; "stock" is
used only in plain-language explanations.

The files carry no CUSIP/ISIN, so identity is **ticker + canonical name**.
`canonical_name` upper-cases, drops dots, turns other punctuation into
spaces, writes `CLASS` as `CL` and drops legal-form words (INC, CORP, CO,
LTD, PLC, NV, …). Words that mark another instrument (CVR, RIGHTS, WARRANT,
a different class letter) are kept.
- **Same canonical name** → one security under the plain ticker key, even if
  spelled differently ("Apple Inc." / "APPLE INC").
- **Different canonical names across funds** → the ticker is *split*; each
  variant gets the key `TICKER~CANONICAL NAME`, used consistently by the
  forward and inverted indexes, exposure, overlap, Stock Lookup (which offers
  each variant) and coverage counts. Variants are never added together.
- **Different canonical names inside one fund** → `ambiguous_identifier` (2.4).

Cases in the real files:
- `JPM` also names a cash-collateral line in IVW → removed by the asset-class
  filter before identity is considered.
- `SOC` in ITOT = Sable Offshore ($2.70 M) and SRAX Inc. ($654, a delisted
  company) → SRAX excluded inside ITOT; every fund then holds Sable only.
- `ADRO` = Chinook Therapeutics shares and the Chinook CVR (contingent value
  right), both unlisted. IWM/IWV list both (shares kept, CVR excluded inside
  each fund); ITOT lists only the CVR. Before this rule ITOT's CVR and
  IWM/IWV's shares were added together as one "ADRO"; now they are
  `ADRO~CHINOOK THERAPEUTICS` (IWM, IWV) and `ADRO~CHINOOK THERAPEUTICS CVR`
  (ITOT). Effect on results: tiny (≤ 0.0003 % weights), but it is the rule
  that matters.
- Share classes keep separate tickers (`GOOGL`/`GOOG`, `BRK B`) and are not
  merged (L3).

### 2.7 Assumptions
All rows are in USD (true for every row of the snapshot); equity market values
are non-negative; iShares spells the same security's ticker the same way
across its U.S. funds; a fund's sector label is used as-is, taken from the
fund holding the security at the largest weight. `ETF` objects are not
modified after loading (the index stores read-only views of them).

### 2.8 Optional source: SEC EDGAR (experimental)
- `https://www.sec.gov/files/company_tickers.json` (ticker → CIK) and
  `https://data.sec.gov/api/xbrl/companyconcept/CIK{cik}/us-gaap/{concept}.json`.
- Fields: `start`, `end`, `val`, `form`, `filed`, `accn`, `fy` for
  `Revenues` (falling back to three other revenue concepts) and `NetIncomeLoss`.
- Rules: annual = 10-K/10-K/A with 350–380-day duration; the earliest filing
  per period is kept (number as first published, with its `filed` date); YoY
  needs the adjacent prior year (330–400 days earlier) with a value > 0,
  otherwise None; net margin only for the same period with revenue > 0.
  Revenue and net income are chosen independently (latest annual value of
  each), so their fiscal years can differ, e.g. when a company stopped
  reporting the revenue concept used: the page shows each value's own fiscal
  year end and flags the row (`Fundamentals.periods_match`).
  iShares `BRK B` → SEC `BRK-B`. [test_fundamentals.py]
- Access: SEC requires a declared contact. A generic agent got HTTP 403 from
  www.sec.gov on 2026-12-08, so live calls are disabled unless
  `SEC_USER_AGENT` is set. Responses are cached in `data/cache/sec/` (not
  committed), requests are spaced ≥ 0.17 s, 30 s timeout, 2 retries.
- Cache freshness: a cached response is **never refreshed**, so figures can
  be older than the latest filing; delete `data/cache/sec/` to fetch again.
- Status: experimental and disabled by default; not validated against live
  SEC responses (offline fixtures only).

---

## 3. DS&A decision

### 3.1 Variables
**E** ETFs loaded (18) · **N** holding records over all ETFs (13,171) ·
**U** distinct securities (3,032) · **k** ETFs holding the queried security
(0–18; AAPL: 13) · **Q** number of lookups · **h_j** holdings of ETF j ·
**U_P**, **N_P** securities and holding records of the funds in a portfolio.

### 3.2 Chosen structures
1. **Forward index** `dict[ETF → dict[security key → h]]` (`HoldingsIndex.forward`):
   exposure, overlap, normalised weights.
2. **Inverted index** `dict[security key → dict[ETF → h]]` (`HoldingsIndex.inverted`):
   Stock Lookup, per-ETF contributions (`Portfolio.contributions`), "number of
   ETFs holding" counts, security metadata.
3. **Sets** of keys per ETF (dictionary key views): common/unique holdings and Jaccard.

Both indexes are exposed as read-only views (`MappingProxyType`, inner
mappings included); only `add_etf` / `remove_etf` change them [test_index.py].

### 3.3 Alternatives (implemented, same answers)
- **B1 full scan** (`query_scan`): walk a list of N `(etf, ticker, h)` records.
- **B2 per-ETF probe** (`query_probe`): look the ticker up in each of the E
  forward dictionaries.
Both are the natural ways to answer the question without a dedicated index;
neither is artificially slowed.

### 3.4 Complexity (hash operations: average case; worst case O(n) per lookup)
| Operation | Inverted index | B2 probe | B1 scan |
|---|---|---|---|
| Build | O(N) time, O(N) extra space | none (forward index only) | O(N) list, O(N) space |
| One lookup | O(1 + k) | O(E) | O(N) |
| Q lookups, build included | O(N + Q·(1+k)) | O(Q·E) | O(N + Q·N) |
| Contributions for every security of a portfolio (lookup part of the exposure table) | O(Σ k) ≤ O(N) | O(U_P·E) | O(U_P·N) |
| Add a fund with h holdings (`add_etf`) | O(h) | O(h) (its forward dict) | O(h) append |
| Remove a fund (`remove_etf`) | O(h) | O(h) | O(N) filter |

The **complete** exposure table also needs the exposures themselves
(O(N_P), forward index), one sort (O(U_P log U_P)) and a metadata lookup per
row (O(k)): O(N_P + U_P log U_P + Σ k) with the index, plus O(U_P·E) or
O(U_P·N) instead of O(Σ k) for the baselines. The sort and the exposure pass
are the same for every method, which is why the measured gap (3.5) is smaller
than the per-lookup gap.

`add_etf` / `remove_etf` also update per-ticker name counts (O(h)). If the
change alters which tickers are split (2.6), keys of other funds change and
the whole index is rebuilt: O(N). The flat record list is kept only for
baseline B1; its O(N) filter on removal is the one cost not shared by the
index itself.

Other operations: exposure O(N_P); normalising one fund O(h); Jaccard
O(min(h_A, h_B)) on prebuilt key sets (the union size is |A| + |B| − |A ∩ B|);
weighted overlap O(min(h_A, h_B)) on already-normalised weights, O(h_A + h_B)
including normalisation; overlap matrix O(Σ_j h_j) to normalise each fund
once plus O(E²·max h) for the pairs; HHI O(U_P); top-N figures O(U_P log U_P)
for one shared sort; sector exposure O(Σ k).

### 3.5 Evidence (`results/benchmark_summary.json`, run 2026-12-09, Python 3.13.9, Apple arm64, seed 507, median of 7 repeats, 200 queries per workload, file I/O excluded)
Real snapshot, E = 18, N = 13,171, U = 3,032:

| | Inverted | B2 probe | B1 scan |
|---|---|---|---|
| per lookup, mixed workload | 0.21 µs | 1.45 µs | 400 µs |
| per lookup, missing ticker (E = 18) | 0.12 µs | 1.18 µs | 270 µs |
| build | 1.55 ms | – | – |
| retained memory (tracemalloc) | 0.76 MB | forward index 0.34 MB | records list 0.82 MB |

Three levels are kept apart below; only the first compares the methods.

1. **Controlled exposure-table workload** (`benchmark.contribution_table`,
   measured with each method): compute x(i) from the forward index, sort, then
   one holders lookup per security keeping the portfolio's ETFs. No names or
   sectors, no input validation. All three methods produce identical tables,
   checked before timing; scan median of 3.

| Portfolio | Securities | Inverted | B2 probe | B1 scan |
|---|---|---|---|---|
| IVV / ITOT / IVW (app default) | 2,409 | 2.15 ms | 6.33 ms | 968 ms |
| all 18 funds, equal weight | 3,032 | 4.62 ms | 9.04 ms | 1,227 ms |

2. **Complete production function** (index only): `Portfolio.from_percent` +
   `PortfolioAnalyzer(...).exposure_table()`, which adds validation, analyzer
   construction and a name/sector lookup per row. Median 6.2 ms and 19.4 ms
   for the same two portfolios in the full run (6.4 ms and 9.9 ms in a later
   quick run: millisecond figures vary between runs).
3. **Streamlit runtime** is **not benchmarked**. The app caches the analysis
   per distinct portfolio, so repeat visits skip level 2 entirely, and the time
   a page takes in the browser is dominated by rendering charts and tables,
   which no method choice affects.

- Break-even including build (derived: build + Q × per-lookup median): vs
  scan after **≈ 4** lookups; vs probe after **≈ 1,245** lookups.
- Adding IWV (2,573 holdings) with `add_etf`: 2.80 ms vs 11.86 ms to rebuild
  the whole `HoldingsIndex` (forward, inverted, records and name counts).
  Rebuilding the inverted index alone takes 1.55 ms.
- With E = 1 (IVV only, N = 505) the probe is 0.23 µs vs 0.15 µs for the index:
  no practical difference.
- Synthetic scale experiment (generated funds, 500 holdings each, Zipf-like
  popularity — **not real data**): at N = 10⁶ (E = 2,000), inverted 0.73 µs,
  probe 185 µs, scan 36.8 ms per lookup.

**Where the choice matters, honestly stated.** One interactive lookup takes
about a microsecond with the index or probing, so a single search feels the
same. In the controlled exposure-table workload, which needs every
security's contributions, the index saves about 4 ms against probing (2–3×)
and about a second against scanning. In the app this work runs once per new
portfolio (results are cached); a scan-based version would add about a
second each time the portfolio changes, a probe-based one a few
milliseconds. The index's advantage
over probing grows with E (synthetic: 0.35 µs at E = 2 → 185 µs at
E = 2,000, while the index stays under 1 µs). The price is O(N) extra memory
(0.76 MB), a 1.55 ms build, and keeping the indexes consistent on updates
[test_index.py, test_identity.py].

---

## 4. Falsification line

**On any valid allocation (non-negative percentages over loaded ETFs summing to 100 % ± 0.01), if the exposure engine reports a security exposure that differs by more than 1e-10 from Σ_j a(j)·h(j,i) computed independently by scanning the cleaned holdings, or if the inverted-index lookup returns a different set of ETFs or weights than that scan for any ticker, the system does not meet its spec.** (A split ticker, 2.6, is compared as the sum of its variants; the split itself is G8.)

Checked by `tests/test_falsification.py`: 25 random synthetic fund sets with
random allocations, and — when the real data are present — 11 allocations
(all 18 funds equal-weighted plus 10 random), a lookup for every one of the
3,031 real tickers plus an absent ticker, and a three-method agreement check
on all 3,032 security keys. The reference reads `ETF.holdings` directly,
keyed by ticker, and shares no code with `Portfolio.exposures` or the
indexes; it does share the cleaned `ETF` objects, so loader errors are
covered separately by the loader's own known-answer fixtures
[test_loader.py]. Run it alone with:

```bash
python -m pytest tests/test_falsification.py -v
```

`tests/test_mutants.py` shows the real tests are discriminating: it swaps one
production function at a time for a plausible wrong version (pytest
`monkeypatch`, nothing changes in `src/`) and runs the project's own
known-answer tests, which must fail. Caught: an exposure engine that
overwrites instead of adding, averages fund weights, adds allocation and
weight, keeps percent units, or renormalises away cash; an inverted index
that keeps only the last ETF or skips a fund; Jaccard with the wrong
denominator or as a raw count; weighted overlap on total-fund instead of
equity-normalised weights; HHI in percent units or unnormalised; effective
holdings without the reciprocal; and sector totals that drop `Unknown`.
