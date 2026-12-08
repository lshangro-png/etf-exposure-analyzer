# ETF Portfolio Exposure and Concentration Risk Analyzer

**Does owning more ETFs actually diversify you?** This Streamlit app looks
through a portfolio of iShares ETFs to the stocks underneath, adds up what you
really own, and shows where funds overlap and where the money is concentrated.
Built on official iShares holdings data for 18 U.S. equity ETFs, with a
forward/inverted index at its core.

*SI 507 (University of Michigan, Fall 2026) capstone.* Contract: [`SPEC.md`](SPEC.md) ·
build log: [`AI_LOG.md`](AI_LOG.md).

![Portfolio Exposure page](docs/screenshots/portfolio_exposure.png)

## What it found (snapshot of 2026-12-07)

- **More funds, more concentration.** Splitting money equally across IVV,
  ITOT and IVW instead of holding only IVV raises the number of stocks owned
  from 505 to 2,409, yet effective holdings (1/HHI) *fall* from 51.4 to 41.9
  and the top-10 share *rises* from 35.8 % to 41.8 % — IVW doubles down on the
  same mega-caps.
- **Names vs money.** IVV and ITOT share only 21 % of their names (Jaccard
  0.21) but 89 % of their equity weight (weighted overlap 0.89): ITOT's extra
  1,904 stocks are small.

## Features

| Page | What you can do |
|---|---|
| Portfolio Exposure | Pick ETFs and weights; see look-through exposure per stock, per-ETF contributions, top holdings, sectors, HHI, effective holdings, equity coverage; download the table |
| ETF Overlap | Weighted-overlap and Jaccard heatmaps for any set of funds; common and unique holdings for a pair |
| Stock Lookup | Type a ticker: every ETF holding it, its weight there, and how much each ETF adds to your exposure (inverted index) |
| Concentration & Comparison | Compare two portfolios: top-1/5/10/20, HHI, effective holdings, sector mix, biggest exposure changes |
| Algorithm Benchmark | Inverted index vs per-ETF probe vs full scan on real and (labelled) synthetic data |
| Data & Method | Sources, as-of dates, cleaning report and definitions |
| Fundamentals (experimental) | SEC EDGAR revenue / net income for top holdings; off unless you set `SEC_USER_AGENT` |

## Quick start

Requires Python 3.10 or newer and internet access for the data download.

```bash
git clone https://github.com/lshangro-png/etf-exposure-analyzer.git
cd etf-exposure-analyzer
python3 -m venv .venv
source .venv/bin/activate            # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python scripts/fetch_holdings.py     # downloads 18 official iShares files (~2.3 MB)
python scripts/load_summary.py       # prints records read / kept / excluded per ETF
python -m pytest                     # full test suite
streamlit run app.py                 # opens http://localhost:8501
```

Optional:

```bash
python scripts/run_benchmark.py      # ~40 s; rewrites results/benchmark_*.{csv,json}
python scripts/run_benchmark.py --quick
python -m pytest tests/test_falsification.py -v   # the SPEC falsification line alone
```

The tests use synthetic fixtures and run without the download; the
real-data checks (falsification on the real snapshot, app smoke tests) are
skipped until `fetch_holdings.py` has run.

## How it works

```
iShares CSVs ──loader.py──▶ ETF / Holding objects (cleaned, weights recomputed)
                                │
                          index.py: HoldingsIndex
                 forward  ETF → {ticker → weight}   inverted  ticker → {ETF → weight}
                    │                                   │
     portfolio.py: x(i) = Σ a(j)·h(j,i)     Stock Lookup, per-ETF contributions
     overlap.py:   Jaccard, weighted overlap
     concentration.py: top-N, HHI, effective N, sectors, comparison
                                │
                             app.py (Streamlit)
```

| Module | Responsibility |
|---|---|
| `src/etf_analyzer/models.py` | `Holding`, `ETF`, `CleaningReport` (invariants in docstrings) |
| `src/etf_analyzer/loader.py` | Parse iShares files by column name, clean, recompute weights |
| `src/etf_analyzer/index.py` | `HoldingsIndex` (forward + inverted, add/remove fund) and the two baselines |
| `src/etf_analyzer/portfolio.py` | `Portfolio`: allocation validation, exposure, contributions |
| `src/etf_analyzer/overlap.py` | Common/unique holdings, Jaccard, weighted overlap, matrices |
| `src/etf_analyzer/concentration.py` | `PortfolioAnalyzer`, top-N, HHI, effective N, sectors, `compare` |
| `src/etf_analyzer/benchmark.py`, `scripts/run_benchmark.py` | Reproducible timing |
| `src/etf_analyzer/fundamentals.py` | Experimental SEC EDGAR client (offline-tested) |
| `app.py` | Streamlit UI only; no calculations |

Key definitions (full contract in `SPEC.md`): h = market value ÷ the fund's
**total** market value (cash included, never renormalised); x(i) = Σ_j a(j)·h(j,i);
HHI = Σ p² with p = x ÷ Σx; effective holdings = 1/HHI; weighted overlap =
Σ min(q_A, q_B) on equity-normalised weights q.

## Benchmark in one paragraph

On the real 18-fund snapshot (13,171 records) a lookup takes 0.21 µs with the
inverted index, 1.48 µs probing each fund, and 440 µs scanning every record;
building the index costs 1.57 ms and 0.76 MB. The index pays for itself after
about 4 lookups versus scanning but about 1,235 versus probing, so for a single
search on today's data the choice barely matters. It matters for the exposure
table (one lookup per security, ≈ 3,000 per refresh) and as the fund count grows:
in a synthetic test with 1,000,000 records the probe takes 181 µs and the scan
37 ms per lookup, the index under 1 µs. Details and caveats: `SPEC.md` §3.

## Limitations

Holdings are a daily snapshot; securities are matched by ticker (the files
have no CUSIP/ISIN); exposure is security-level (GOOGL and GOOG stay
separate); futures and swaps are excluded; HHI and overlap describe weights,
not volatility, correlation or VaR. See `SPEC.md` §1.

## Optional configuration

The experimental Fundamentals page calls SEC EDGAR, which requires a contact
User-Agent (no key, no cost). See `.env.example`:

```bash
SEC_USER_AGENT="Your Name you@example.com" streamlit run app.py
```

## Data and license notes

Holdings data © BlackRock, Inc., downloaded from ishares.com for educational,
non-commercial use; raw files are not redistributed here (see `data/README.md`).
Not investment advice.

## More documentation

- [`docs/final_verification.md`](docs/final_verification.md) — fresh-clone verification log
- [`docs/video_script.md`](docs/video_script.md) — demo script for the course video
- [`docs/self_assessment.md`](docs/self_assessment.md) — rubric self-assessment
- [`docs/technical_guide_zh.md`](docs/technical_guide_zh.md) — technical walkthrough (Chinese)
