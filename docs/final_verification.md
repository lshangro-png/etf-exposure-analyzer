# Final verification log

Date: 2026-12-08. Machine: macOS 15.6.1, Apple arm64. Python 3.13.9
(Anaconda interpreter used to create the venv; the macOS system `python3` is
3.9.6, below the README's 3.10 minimum, and was not used).

## Fresh environment (clone of the committed repository into an empty folder)

| Step (README command) | Result |
|---|---|
| `git clone …` | `data/raw/` contains only `fetch_log.json` and the archive log — no raw CSVs |
| `python3 -m venv .venv` / `pip install -r requirements.txt` | installed without errors |
| `python scripts/fetch_holdings.py` | 18 files downloaded, all as of 2026-12-07; SHA-256 of all 18 identical to the committed `fetch_log.json` |
| `python scripts/load_summary.py` | 13,171 equity holdings across 18 ETFs; 3,031 distinct securities; 3 cleaning warnings (SOC, ADRO ×2) |
| `python -m pytest` | **153 passed** in 25.6 s (no skips, data present) |
| `python scripts/run_benchmark.py --quick` | ran; inverted 0.22 µs, probe 1.53 µs, scan 377 µs per lookup; build 1.52 ms (consistent with the committed full run) |
| `streamlit run app.py` | server healthy (`/_stcore/health` → 200); Stock Lookup with input `brk b` returned BRK B held by 9 of 18 ETFs; changing IVV to 50 % showed "allocations sum to 116.66%, not 100%" |

## Development environment checks

- All 7 pages rendered without exceptions (`tests/test_app.py`, Streamlit
  `AppTest`), and were inspected visually in a browser at 1440×900;
  screenshots in `docs/screenshots/` were captured from the running app.
- `tests/test_falsification.py` passes on the real snapshot (11 allocations,
  every one of 3,031 securities).
- Tracked files scanned for e-mail addresses, absolute local paths and API
  keys: none found. Raw iShares CSVs and `data/cache/` are git-ignored.

## Known gaps

- The SEC EDGAR page was not exercised live (needs the user's contact
  `SEC_USER_AGENT`); its logic is covered by offline tests only.
- Not tested on Windows; commands for Windows activation are documented but
  unverified.
- A fresh download on a later date will produce a different snapshot; counts
  in SPEC.md refer to 2026-12-07.
