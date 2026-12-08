# SPEC — ETF Portfolio Exposure and Concentration Risk Analyzer

Status: **draft v0.1 (2026-12-06), check-in stage.** Sections marked
**[implemented]** describe code that exists and is tested. Sections marked
**[planned]** describe the contract the next stage will be built and tested
against. This document will be updated so that, at final submission, every
claim matches the code.

---

## A. What the system claims to do

**Purpose.** Answer one question for an investor who holds several ETFs:
*does holding multiple ETFs actually diversify the portfolio, or does it
create hidden concentration because the funds own the same stocks?*

**Inputs.**
1. Official iShares holdings files for a set of U.S. equity ETFs
   (initially IVV, ITOT, IVW), one file per fund, as downloaded.
2. [planned] A user portfolio: a set of ETF tickers and an allocation to
   each, entered as percentages.
3. [planned] A stock ticker to search for.

**Outputs.**
1. [implemented] Per fund: cleaned equity holdings with weights, the as-of
   date, and a cleaning report (rows read, kept, excluded by reason, equity
   weight coverage, weight cross-check).
2. [planned] Look-through stock exposure of the portfolio, top-10 holdings,
   sector mix, HHI and effective number of holdings.
3. [planned] Pairwise ETF overlap: common-holding count, Jaccard similarity,
   weighted overlap, and the list of common holdings.
4. [planned] Stock search: which ETFs hold a stock, at what weight, and how
   much each ETF contributes to the user's exposure.
5. [planned] Benchmark of the inverted index against two baselines.

**Guarantees.**
- Every equity holding traces to one row (or merged duplicate rows) of an
  official iShares file; no data is synthesised.
- Weights are never silently renormalised (see Weight conventions).
- Every removed row is counted under a named reason code.
- Funds with different as-of dates are detected and reported.

**Limitations.**
- Holdings are a snapshot; ETFs rebalance, so results describe one date.
- The iShares files contain only a ticker as security identifier (no CUSIP,
  ISIN or SEDOL), so matching across funds is by ticker (see B.7).
- Futures held for cash equitisation (e.g. IVV's S&P 500 E-mini position)
  are excluded; their notional exposure is not added to stock exposure.
- Holdings overlap is not return correlation. Two funds with zero common
  holdings can still move together.
- Only iShares funds are supported; other issuers use other file layouts.

---

## B. Data contract

### B.1 Source and date
- Provider: iShares by BlackRock, each fund's product page, Holdings tab,
  "Detailed Holdings and Analytics" download.
- URL template (recorded in `data/sources.json`):
  `https://www.blackrock.com/varnish-api/blk-one01-product-data/product-data/api/v1/get-fund-document?appType=PRODUCT_PAGE&appSubType=ISHARES&targetSite=us-ishares&locale=en_US&portfolioId={id}&userType=individual&component=holdings`
- Product pages: IVV `…/products/239726/…`, ITOT `…/products/239724/…`,
  IVW `…/products/239725/…` (full links in `data/sources.json`).
- Current snapshot: all three funds as of **2026-12-04**, downloaded
  2026-12-06. Download time, byte size and SHA-256 are written to
  `data/raw/fetch_log.json` by `scripts/fetch_holdings.py`.
- Note: the older `…/1467271812596.ajax?fileType=csv` link now returns an
  HTML page, and the page's `latest-holdings.csv` link rounds weights to
  whole percent; neither is used.

### B.2 Data format
A text CSV with four parts: (1) metadata lines (fund name on line 1, then
`key,"value"` pairs including `Fund Holdings as of`); (2) a header row
starting `Ticker,`; (3) one row per position; (4) a blank line and
disclaimer text. Numbers use thousands separators (`"1,234.56"`); missing
values are `-`. **Column layouts differ by fund**: IVV and IVW have a
`Type` column and `Market Weight`; ITOT has no `Type` column and uses
`Weight (%)`. The loader finds columns by name, never by position.

### B.3 Fields used
| Field | Use |
|---|---|
| `Fund Holdings as of` (metadata) | as-of date; formats `Dec 04, 2026` or `2026-12-04` |
| `Ticker` | security identifier |
| `Name` | display; detects ticker collisions |
| `Sector` | sector breakdown [planned] |
| `Asset Class` | equity vs non-equity filter |
| `Type` (if present) | excludes non-common equity such as warrants |
| `Market Value` | weight numerator and denominator (USD) |
| `Market Weight` / `Weight (%)` | cross-check only |

### B.4 Cleaning rules (applied in this order to each holdings row)
| Reason code | Rule |
|---|---|
| `non_equity_asset` | `Asset Class` ≠ `Equity` (cash, money market, collateral, futures) |
| `non_common_equity` | `Type` column present and ≠ `EQUITY` (e.g. warrants) |
| `missing_identifier` | ticker empty or `-` (escrow lines, CVRs) |
| `invalid_market_value` | market value missing, non-numeric, or negative |
| `ambiguous_identifier` | ticker appears on rows with **different** names in one fund; the largest-market-value row is kept, others excluded, a warning recorded |

Rows with the same ticker **and** the same name are duplicates: they are
merged into one holding whose market value is the sum. Tickers are
upper-cased and stripped of surrounding whitespace.

Accounting identity (tested): `raw_rows = kept_source_rows + Σ excluded`,
and `#holdings = kept_source_rows − merged_duplicates`.

### B.5 Weight conventions
- Internal weight = `market_value / total_market_value`, a fraction in
  [0, 1], where `total_market_value` is the sum of `Market Value` over
  **all** rows of the file (equity, cash, money market, collateral; futures
  rows have market value 0).
- Why recompute: the issuer's weight column is rounded to 0.01 percentage
  points; in the 2026-12-04 ITOT file 1,235 of 2,418 equity rows show
  `0.00`. The rounded column is kept as `reported_weight_pct` and the
  recomputed weight must match it within 0.0051 pp (observed maximum
  difference: 0.0050 pp for all three funds).
- Equity weights are **not** renormalised to sum to 1. The fund-level
  remainder `1 − Σ equity weights` (≈ 0.1–0.2 %) is reported as residual.
- [planned] Portfolio allocations are entered in percent and must sum to
  100 % (±0.01) with each in [0, 100]; invalid input is rejected with a
  message, never silently rescaled. Any stock-only normalised view will be
  labelled as such and shown next to the unnormalised one.

### B.6 Missing and invalid data
- Missing numbers (`-`, empty) parse to `None`.
- A file with no `Ticker,` header, no as-of date, a missing required column
  (`Ticker`, `Name`, `Asset Class`, `Market Value`), or a non-positive total
  market value raises `ValueError` — it is never partially loaded.
- If funds have different as-of dates, `as_of_dates_consistent` returns
  `False` and the summary prints a warning.

### B.7 Security identification
The iShares files expose only `Ticker`. Cross-fund matching is therefore by
normalised ticker within the equity rows. Known hazards observed in the real
data and how they are handled:
- A ticker reused by a non-equity line (IVW: `JPM` is both JPMorgan Chase
  equity and a "CASH COLLATERAL USD JPM" line) → the asset-class filter runs
  first, so only the equity row is kept.
- One ticker for two companies inside one fund (ITOT: `SOC` = Sable Offshore
  and SRAX Inc.) → `ambiguous_identifier` rule above.
- Share classes are distinct securities with distinct tickers (`GOOGL` vs
  `GOOG`, `BRK B`) and are not merged.
- [planned] A cross-fund check will warn when one ticker carries different
  names in different funds.

### B.8 Assumptions
- All three funds report in USD (`Currency` = USD for every row in the
  2026-12-04 files).
- Market value of equity rows is non-negative.
- iShares uses the same ticker spelling for the same security across its
  U.S. funds (e.g. `BRK B` in IVV, ITOT and IVW).

### B.9 Snapshot (2026-12-04 files, from `scripts/load_summary.py`)
| ETF | raw rows | equity holdings | excluded | equity weight |
|---|---|---|---|---|
| IVV | 511 | 505 | 6 | 99.82 % |
| ITOT | 2,423 | 2,408 | 15 | 99.79 % |
| IVW | 159 | 154 | 5 | 99.91 % |

3,067 equity holding records; 2,409 distinct securities.

---

## C. DS&A decision  [planned; design fixed, code next]

Variables: **E** = number of ETFs, **N** = total holding records across all
ETFs, **U** = distinct securities, **k** = number of ETFs that hold a given
stock, **Q** = number of queries, **h_i** = holdings of ETF i.

**Chosen structures.**
1. Forward index `dict[ETF → dict[ticker → weight]]` (already the shape of
   `ETF.holdings`).
2. Inverted index `dict[ticker → dict[ETF → weight]]`, built once from the
   forward index.
3. `set` of tickers per ETF for overlap (intersection/union, Jaccard).

**Alternatives (honest baselines, both returning identical results).**
- B1 Exhaustive scan: loop over all N holding records and keep rows whose
  ticker matches.
- B2 Per-ETF dictionary probe: for each of the E funds, look the ticker up
  in that fund's holdings dict.

**Expected complexity (hash operations average case).**
| Operation | Inverted index | B2 per-ETF probe | B1 full scan |
|---|---|---|---|
| Build | O(N) time, O(N) extra space | none (forward index only) | none |
| One stock query | O(1 + k) | O(E) | O(N) |
| Q queries | O(N + Q·(1+k)) | O(Q·E) | O(Q·N) |
| Overlap of two ETFs (sets) | O(min(h_a, h_b)) | — | O(h_a·h_b) with lists |
| All-pairs overlap | O(E² · min h) via sets | | |

**Where the difference shows.** B1 is O(N) per query, so with ITOT alone
N ≈ 2,400 and every query scans every record. B2 is already fast when E is
small (E = 3), so the inverted index's gain over B2 will be modest until E
grows; the final benchmark will scale E to 10–30 real funds and report the
break-even query count `Q* ≈ build_time / (t_B − t_index)` honestly,
including the case where the index does **not** pay off.

**Correctness argument.** The index changes speed, not answers: all three
methods must return the same set of (ETF, weight) pairs for every query.

---

## D. Falsification line

If, for any ticker (present or absent), the inverted-index query returns a
different set of ETFs or any holding weight different from an exhaustive
scan of the same cleaned holdings, the stock-search contract is broken.

*(The test that checks this over every ticker in the real snapshot plus
absent tickers will be added with the index implementation.)*
