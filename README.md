# ETF Portfolio Exposure and Concentration Risk Analyzer

SI 507 Fall 2026 capstone. Does holding several ETFs diversify a portfolio,
or do overlapping holdings create hidden concentration? The project loads
official iShares holdings files, cleans them, and (in progress) builds a
forward index, an inverted index (stock → ETFs) and set-based overlap
metrics behind a Streamlit dashboard.

**Status (2026-12-06):** data download, cleaning and loader tests work.
Indexes, portfolio metrics, benchmark and the Streamlit app are next.
See `SPEC.md` for the contract and `AI_LOG.md` for model use.

## Setup (Python 3.10+)

```bash
python3 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

## Get the data

```bash
python scripts/fetch_holdings.py
```

This downloads the current official holdings files for the funds in
`data/sources.json` into `data/raw/` and records the as-of date, size and
SHA-256 in `data/raw/fetch_log.json`. iShares updates holdings daily, so a
fresh download may have a later as-of date than the snapshot described in
`SPEC.md` (2026-12-04).

## Load the data and print record counts

```bash
python scripts/load_summary.py
```

## Run the tests

```bash
python -m pytest -q
```

Tests use small synthetic fixtures in `tests/fixtures/` (clearly labelled,
not real data), so they run without downloading anything.

## Layout

```
src/etf_analyzer/   models.py (Holding, ETF, CleaningReport), loader.py
scripts/            fetch_holdings.py, load_summary.py
tests/              pytest suite and synthetic fixtures
data/sources.json   official source URLs per fund
SPEC.md, AI_LOG.md
```

## Data terms

Holdings data © BlackRock, Inc. Downloaded from ishares.com for
educational, non-commercial use. Raw files are not committed to this
repository; use the fetch script above.
