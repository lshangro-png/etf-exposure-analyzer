# Final verification log

Latest run: 2026-12-09, candidate commit `538ab31` (final review). Machine:
macOS 15.6.1, Apple arm64, Python 3.13.9 (Anaconda interpreter used to create
the venv; the macOS system `python3` is 3.9.6, below the README's 3.10
minimum, and was not used). Streamlit 1.68.0 was installed by
`pip install -r requirements.txt`.

## Fresh environment (clone of the committed candidate into an empty folder)

| Step (README command) | Result |
|---|---|
| `git clone …` | `data/raw/` contains only `fetch_log.json` and the archive log — no raw CSVs |
| `python3 -m venv .venv` / `pip install -r requirements.txt` | installed without errors |
| `python -m pytest` **before** downloading | 166 passed, 18 skipped (real-data and app tests skip without data — the same run GitHub Actions does) |
| `python scripts/fetch_holdings.py` | 18 files downloaded, all as of 2026-12-07; SHA-256 of all 18 identical to the committed `fetch_log.json` |
| `python scripts/load_summary.py` | 13,171 equity holdings across 18 ETFs; 3,031 distinct tickers, 3,032 distinct securities (ADRO split into shares and CVR) |
| `python -m pytest` | **184 passed**, 0 failed, 0 skipped (22.7 s) |
| `python scripts/run_benchmark.py --quick` | ran; inverted 0.22 µs, probe 1.55 µs, scan 384 µs per lookup; build 1.55 ms; exposure table (default portfolio) 2.22 / 5.68 / 924 ms — consistent with the committed full run |
| `streamlit run app.py` (port 8502) | server healthy (`/_stcore/health` → 200); Stock Lookup with input `adro` warned that the ticker names 2 securities and offered both; other modes exercised by `tests/test_app.py` in the same clone |

## Development environment checks

- Full benchmark (`python scripts/run_benchmark.py`, 7 repeats) regenerated
  `results/`; its numbers are the ones quoted in SPEC §3.5 and README.
- All 7 pages render without exceptions (`tests/test_app.py`, Streamlit
  `AppTest`): default portfolio, invalid allocation message, empty ETF
  selection, present / absent / blank / split tickers, overlap matrix with
  fewer than two funds, Fundamentals disabled without `SEC_USER_AGENT`.
  Pages were also inspected in a browser at 1440×900, and the screenshots in
  `docs/screenshots/` were recaptured from the running app.
- `pyflakes` reports no unused imports or variables in `src/`, `app.py`,
  `scripts/` or `tests/`.
- Tracked files scanned for e-mail addresses, absolute local paths and API
  keys: none found. Raw iShares CSVs, `.env`, `.venv/` and `data/cache/` are
  git-ignored.

## Known gaps

- The SEC EDGAR page was not exercised live (needs the user's own contact
  `SEC_USER_AGENT`); its logic is covered by offline tests only.
- The GitHub Actions workflow has not run yet (it runs after the next push).
- `requirements.txt` asks for Streamlit ≥ 1.50; only 1.68 was tested.
- Not tested on Windows; Windows activation commands are documented but
  unverified.
- Timings vary between runs by roughly ±10–50 % for millisecond-scale
  measurements (e.g. `exposure_table()` for the 18-fund portfolio: 19.4 ms in
  the full run, 9.9 ms in the quick run in the clone).
- A fresh download on a later date will produce a different snapshot; counts
  in SPEC.md refer to 2026-12-07.
